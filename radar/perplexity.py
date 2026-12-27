"""Perplexity Search API taraması: tek haber kaynağı.

Belge: https://docs.perplexity.ai/api-reference/search-post
"""
from __future__ import annotations

import datetime as dt
import re
import time
from urllib.parse import parse_qsl, urlencode, urlsplit

import requests

from .fetchers import make_item, ozet_ham

API_URL = "https://api.perplexity.ai/search"
ISTEK_UCRETI = 0.005                      # USD, başarılı istek başına (search_type: web)
DONEM_GUN = {"day": 2, "week": 8, "month": 32}
BEKLEME = (2, 8)                          # 429 ve 5xx sonrası beklemeler (sn); en fazla 2 tekrar

# gov.tr, gov.uk, gouv.fr, gob.mx, govt.nz ... ile yalın .gov
_GOV = re.compile(r"(^|\.)(gov|(gov|gouv|gob|govt|gv)\.[a-z]{2}|go\.(jp|kr|th|id|ke|tz|ug))$")


class PerplexityHatasi(RuntimeError):
    """Taramadan hiçbir sonuç alınamadı; koşu kırmızı bitmeli."""


def alan_adi(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower().removeprefix("www.")
    except ValueError:                        # bozuk adres
        return ""


def resmi_mi(alan: str, resmi_alanlar: list[str]) -> bool:
    return bool(_GOV.search(alan)) or any(alan == d or alan.endswith("." + d) for d in resmi_alanlar)


def url_anahtari(url: str) -> str:
    """Aynı sayfanın farklı yazılışlarını eşler: www, sondaki /, #, izleme parametreleri."""
    p = urlsplit(url)
    sorgu = urlencode([(k, v) for k, v in parse_qsl(p.query)
                       if not k.lower().startswith("utm_") and k.lower() not in ("gclid", "fbclid")])
    return alan_adi(url) + p.path.rstrip("/") + ("?" + sorgu if sorgu else "")


def _tarih(deger, bugun: dt.date) -> dt.date | None:
    try:
        t = dt.date.fromisoformat(str(deger or "")[:10])
    except ValueError:
        return None
    # ileri tarih yayın tarihi olamaz (etkinlik ya da yürürlük günü); bilinmiyor sayılır
    return t if t <= bugun + dt.timedelta(days=1) else None


def _ara(sorgu: dict, donem: str, key: str, stat: dict) -> list[dict]:
    govde = {"query": sorgu["q"], "max_results": 20, "max_tokens_per_page": 256,
             "search_type": "web", "search_recency_filter": donem}
    if sorgu.get("ulke"):
        govde["country"] = sorgu["ulke"]
    if sorgu.get("alanlar"):
        govde["search_domain_filter"] = sorgu["alanlar"]
    for deneme in range(len(BEKLEME) + 1):
        stat["istek"] += 1
        r = requests.post(API_URL, json=govde, timeout=60, headers={"Authorization": f"Bearer {key}"})
        if (r.status_code == 429 or r.status_code >= 500) and deneme < len(BEKLEME):
            time.sleep(BEKLEME[deneme])
            continue
        r.raise_for_status()
        stat["basarili"] += 1
        return r.json().get("results") or []
    return []


def tara(cfg: dict, donem: str, key: str, bugun: dt.date) -> tuple[list[dict], dict]:
    """Bütün sorguları çalıştırır; (tarih süzgecinden geçen kayıtlar, sayaçlar) döndürür."""
    sinir = bugun - dt.timedelta(days=DONEM_GUN[donem])
    resmi = cfg.get("resmi_alanlar") or []
    stat = {"istek": 0, "basarili": 0, "taranan": 0, "tekrar": 0, "tarihten_dusen": 0, "gecersiz": 0,
            "basarisiz_sorgular": [], "sorgular": {}}
    items: list[dict] = []
    gorulen: set[str] = set()
    son_hata = "sorgu tanımlı değil"
    for sorgu in cfg["sorgular"]:
        ad = sorgu["q"] + (f" [{', '.join(sorgu['alanlar'])}]" if sorgu.get("alanlar") else "")
        try:
            sonuclar = _ara(sorgu, donem, key, stat)
        except (requests.RequestException, ValueError) as ex:
            kod = getattr(getattr(ex, "response", None), "status_code", None)
            son_hata = f"HTTP {kod}" if kod else type(ex).__name__
            stat["basarisiz_sorgular"].append(ad)
            print(f"[perplexity] {ad}: başarısız ({son_hata})")
            if kod in (401, 403):             # anahtar reddedildi, kalan sorgular da geçmez
                break
            continue
        once = len(items)
        for x in sonuclar:
            stat["taranan"] += 1
            url = x.get("url") or ""
            alan = alan_adi(url)
            it = make_item(x.get("title"), url, sorgu["kategori"], "perplexity", None, alan)
            if not it or not alan:
                stat["gecersiz"] += 1
                continue
            k = url_anahtari(url)
            if k in gorulen:
                stat["tekrar"] += 1
                continue
            gorulen.add(k)
            # last_updated bilerek kullanılmaz: eski sayfalar yeni güncellenmiş görünüyor
            tarih = _tarih(x.get("date"), bugun)
            if tarih:
                if tarih < sinir:
                    stat["tarihten_dusen"] += 1
                    continue
                it["published"] = tarih.isoformat()
            elif resmi_mi(alan, resmi):
                it["tarih_belirsiz"] = True
            else:
                stat["tarihten_dusen"] += 1
                continue
            ozet = ozet_ham(x.get("snippet"))
            if ozet:
                it["ozet_ham"] = ozet
            items.append(it)
        stat["sorgular"][ad] = {"taranan": len(sonuclar), "kalan": len(items) - once}
        print(f"[perplexity] {ad}: {len(sonuclar)} sonuç, {len(items) - once} yeni ve güncel")
    if not stat["basarili"]:
        raise PerplexityHatasi(f"Perplexity isteklerinin tamamı başarısız oldu (son hata: {son_hata})")
    return items, stat
