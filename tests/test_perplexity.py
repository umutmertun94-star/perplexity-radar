import datetime as dt

import pytest

from conftest import Yanit
from radar import perplexity

BUGUN = dt.date(2026, 12, 27)
RESMI = ["europa.eu", "bis.org", "bankofengland.co.uk"]


def cfg(*sorgular):
    return {"resmi_alanlar": RESMI, "sorgular": list(sorgular) or [{"q": "ai", "kategori": "genel-bt"}]}


def sonuc(url, title=None, **ek):
    return {"title": title or f"Haber {url}", "url": url, "snippet": "özet " * 20, **ek}


def tara(ag, sonuclar, donem="week", c=None):
    ag.pplx = lambda g: Yanit(200, {"results": sonuclar})
    return perplexity.tara(c or cfg(), donem, "anahtar", BUGUN)


def test_istek_govdesi_ve_basligi(ag):
    tara(ag, [], "month", cfg({"q": "yapay zekâ", "kategori": "turkiye", "ulke": "TR", "alanlar": ["bis.org"]}))
    govde, baslik = ag.pplx_istek[0]
    assert govde == {"query": "yapay zekâ", "max_results": 20, "max_tokens_per_page": 256, "search_type": "web",
                     "search_recency_filter": "month", "country": "TR", "search_domain_filter": ["bis.org"]}
    assert baslik["Authorization"] == "Bearer anahtar"


def test_kayit_alanlari(ag):
    items, _ = tara(ag, [sonuc("https://www.reuters.com/a", date="2026-12-26", last_updated="2026-12-27")])
    it = items[0]
    assert (it["source"], it["site"], it["published"]) == ("perplexity", "reuters.com", "2026-12-26")
    assert it["ozet_ham"].startswith("özet özet")
    assert "tarih_belirsiz" not in it


@pytest.mark.parametrize("donem,gun", [("day", 2), ("week", 8), ("month", 32)])
def test_eski_tarihli_kayit_atilir(ag, donem, gun):
    sinir = BUGUN - dt.timedelta(days=gun)
    items, st = tara(ag, [sonuc("https://a.com/sinirda", date=sinir.isoformat()),
                          sonuc("https://a.com/eski", date=(sinir - dt.timedelta(days=1)).isoformat(),
                                last_updated="2026-12-27")], donem)
    assert [i["url"] for i in items] == ["https://a.com/sinirda"]
    assert st["tarihten_dusen"] == 1


def test_tarihsiz_kayit_yalniz_resmi_alanda_kalir(ag):
    resmi = ["https://www.ecb.europa.eu/x", "https://bis.org/x", "https://www.bankofengland.co.uk/x",
             "https://www.gov.uk/x", "https://www.cisa.gov/x", "https://www.tcmb.gov.tr/x", "https://www.boj.go.jp/x"]
    degil = ["https://blog.com/x", "https://notbis.org/x", "https://bis.org.evil.com/x", "https://abcnews.go.com/x",
             "https://gov.example.com/x"]
    items, st = tara(ag, [sonuc(u, last_updated="2026-12-27") for u in resmi + degil])
    assert [i["url"] for i in items] == resmi
    assert all(i["tarih_belirsiz"] is True and i["published"] is None for i in items)
    assert st["tarihten_dusen"] == len(degil)


def test_ayni_url_tek_kayit(ag):
    items, st = tara(ag, [sonuc("https://www.a.com/x?utm_source=q", "Bir", date="2026-12-26"),
                          sonuc("https://a.com/x/#ust", "Bir | A", date="2026-12-26")],
                     c=cfg({"q": "1", "kategori": "kuantum"}, {"q": "2", "kategori": "gundem"}))
    assert len(items) == 1 and items[0]["category"] == "kuantum"
    assert (st["taranan"], st["tekrar"], st["istek"], st["basarili"]) == (4, 3, 2, 2)


def test_429_ve_5xx_en_fazla_iki_tekrar(ag):
    kodlar = iter([429, 503, 200])
    ag.pplx = lambda g: Yanit(next(kodlar), {"results": [sonuc("https://a.com/x", date="2026-12-26")]})
    items, st = perplexity.tara(cfg(), "week", "k", BUGUN)
    assert len(items) == 1 and st["istek"] == 3 and st["basarili"] == 1

    ag.pplx_istek.clear()
    ag.pplx = lambda g: Yanit(500)
    with pytest.raises(perplexity.PerplexityHatasi):
        perplexity.tara(cfg(), "week", "k", BUGUN)
    assert len(ag.pplx_istek) == 3


def test_bir_sorgu_basarisizsa_digerleri_surer(ag):
    ag.pplx = lambda g: Yanit(400) if g["query"] == "1" else Yanit(
        200, {"results": [sonuc("https://a.com/x", date="2026-12-26")]})
    items, st = perplexity.tara(cfg({"q": "1", "kategori": "gundem"}, {"q": "2", "kategori": "gundem"}),
                                "week", "k", BUGUN)
    assert len(items) == 1 and st["basarisiz_sorgular"] == ["1"]


def test_kimlik_hatasinda_kalan_sorgular_denenmez(ag):
    ag.pplx = lambda g: Yanit(401)
    with pytest.raises(perplexity.PerplexityHatasi, match="401"):
        perplexity.tara(cfg(*[{"q": str(i), "kategori": "gundem"} for i in range(5)]), "week", "k", BUGUN)
    assert len(ag.pplx_istek) == 1


def test_bozuk_adres_kosuyu_dusurmez(ag):
    items, st = tara(ag, [sonuc("http://[bozuk", date="2026-12-26"), sonuc("https://a.com/x", date="2026-12-26")])
    assert len(items) == 1 and st["gecersiz"] == 1
