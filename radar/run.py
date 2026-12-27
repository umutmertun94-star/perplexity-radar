"""Ana orkestratör. Kullanım: python -m radar.run  (dönem: DONEM ortam değişkeni)"""
from __future__ import annotations

import datetime as dt
import os
import sys

import yaml

from . import core, perplexity, sayfa
from .sayfa import DONEM_AD

KOPYA_GUN = 30          # kopya kontrolünün baktığı süre; koşular arasında haftalar geçebilir


def ayarlar() -> dict:
    return yaml.safe_load((core.ROOT / "sources.yaml").read_text(encoding="utf-8"))


def ozete_yaz(metin: str) -> None:
    """GitHub Actions koşu özetine ekler; yerelde bir şey yapmaz."""
    yol = os.environ.get("GITHUB_STEP_SUMMARY")
    if yol:
        with open(yol, "a", encoding="utf-8") as f:
            f.write(metin + "\n")


def hata(mesaj: str) -> int:
    satir = " ".join(mesaj.split())
    print(f"::error::{satir}" if os.environ.get("GITHUB_ACTIONS") else f"HATA: {satir}")
    ozete_yaz(f"**HATA:** {satir}\n")
    return 1


def _usd(x: float) -> str:
    return f"{x:.3f}".replace(".", ",") + " USD"


def ozet_tablosu(k: dict) -> str:
    t = k["toplam"]
    satirlar = [
        ("Dönem", DONEM_AD[k["donem"]]), ("Taranan", t["taranan"]), ("Tekrar eden adres", t["tekrar"]),
        ("Tarihten düşen", t["tarihten_dusen"]), ("Yeni", t["yeni"]), ("Geçen", t["gecen"]),
        ("Elenen", t["elenen"]), ("Filtre bekleyen", t["bekleyen"]),
        ("Perplexity isteği", k["perplexity"]["istek"]), ("LLM çağrısı", k["llm"]["cagri"]),
        ("Tahmini toplam maliyet", f"{_usd(k['maliyet_usd'])} (Perplexity {_usd(k['perplexity']['maliyet_usd'])}, "
                                   f"LLM {_usd(k['llm']['maliyet_usd'])})")]
    metin = "## Perplexity taraması\n\n| | |\n|---|---|\n" + "\n".join(f"| {a} | {d} |" for a, d in satirlar) + "\n"
    if k["perplexity"]["basarisiz_sorgular"]:
        metin += "\nBaşarısız sorgular: " + "; ".join(k["perplexity"]["basarisiz_sorgular"]) + "\n"
    return metin


def main() -> int:
    donem = os.environ.get("DONEM") or "week"
    if donem not in DONEM_AD:
        return hata(f"Geçersiz dönem: {donem} (day, week ya da month olmalı)")
    llm_key = os.environ.get("ANTHROPIC_API_KEY")
    if not llm_key:
        return hata("ANTHROPIC_API_KEY tanımlı değil. Filtresiz liste yayımlanmaz, tarama başlatılmadı.")
    pplx_key = os.environ.get("PERPLEXITY_API_KEY")
    if not pplx_key:
        return hata("PERPLEXITY_API_KEY tanımlı değil, tarama başlatılmadı.")
    core.llm_sifirla()
    cfg = ayarlar()
    core.KURALLAR.update(cfg.get("kurallar") or {})
    existing, elenenler = core.load(), core.elenen_yukle()
    try:
        fetched, stat = perplexity.tara(cfg, donem, pplx_key, core.bugun())
    except perplexity.PerplexityHatasi as ex:
        return hata(str(ex))

    bekleyen = [i for i in existing.values() if i.get("filtre_bekliyor")]
    yeni, yeniden = core.merge(existing, elenenler, fetched)
    puanlanacak = bekleyen + yeni + yeniden
    kimlikler = {i["id"] for i in puanlanacak}
    sinir = (core.bugun() - dt.timedelta(days=KOPYA_GUN)).isoformat()
    onceki = [i for i in sorted(existing.values(), key=lambda x: x.get("first_seen") or "")
              if i["id"] not in kimlikler and core.yayinda(i) and (i.get("first_seen") or "") >= sinir]
    gecen, llm_hatasi = core.llm_filter(puanlanacak, onceki, llm_key, os.environ.get("ANTHROPIC_MODEL"))

    for i in gecen:                            # bekleyen haber sayfaya bugün giriyor
        i["first_seen"] = core.bugun().isoformat()
    elenen = [i for i in puanlanacak if i.get("_neden")]
    for i in elenen:
        existing.pop(i["id"], None)
    core.elenen_ekle(elenenler, elenen)
    n_buyuk = core.yanki_guncelle(existing)
    core.save(existing)
    core.elenen_kaydet(elenenler)

    pplx_maliyet = round(stat["basarili"] * perplexity.ISTEK_UCRETI, 4)
    llm_maliyet = core.llm_maliyet()
    kayit = {
        "tarih": core.simdi().strftime("%Y-%m-%dT%H:%M"),
        "donem": donem,
        "toplam": {"taranan": stat["taranan"], "tekrar": stat["tekrar"], "tarihten_dusen": stat["tarihten_dusen"],
                   "yeni": len(yeni), "yeniden_puanlanan": len(bekleyen) + len(yeniden), "gecen": len(gecen),
                   "elenen": len(elenen), "bekleyen": sum(bool(i.get("filtre_bekliyor")) for i in puanlanacak)},
        "perplexity": {"istek": stat["istek"], "basarili": stat["basarili"], "maliyet_usd": pplx_maliyet,
                       "basarisiz_sorgular": stat["basarisiz_sorgular"]},
        "llm": {**core.LLM_STATS, "maliyet_usd": llm_maliyet, "hata": bool(llm_hatasi)},
        "maliyet_usd": round(pplx_maliyet + llm_maliyet, 4),
        "sorgular": stat["sorgular"],
    }
    core.kosu_ozeti_kaydet(kayit)
    sayfa.write_dashboard(existing, kayit)
    tablo = ozet_tablosu(kayit)
    print(tablo + f"\nDepoda {n_buyuk} büyük gelişme")
    ozete_yaz(tablo)
    if llm_hatasi:
        return hata(f"LLM filtresi çalışmadı. {kayit['toplam']['bekleyen']} haber yayımlanmadı, "
                    f"sonraki koşuda yeniden puanlanacak. Ayrıntı: {llm_hatasi}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
