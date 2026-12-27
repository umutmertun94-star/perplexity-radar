from radar import core
from radar.fetchers import make_item, ozet_ham


def kayit(baslik, site):
    return make_item(baslik, f"https://{site}/x", "genel-bt", "perplexity", None, site)


def test_make_item_etiketleri_atar_ve_varliklari_cozer():
    it = make_item("<b>AT&amp;T</b> hit", "https://a.com/x", "genel-bt", "perplexity", "2026-12-20", "a.com")
    assert it["title"] == "AT&T hit"
    assert it["published"] == "2026-12-20"


def test_make_item_yalniz_http_baglanti_kabul_eder():
    assert make_item("Başlık", "javascript:alert(1)", "genel-bt", "perplexity") is None
    assert make_item("Başlık", "https://a.com", "genel-bt", "perplexity") is not None


def test_ozet_220_karakter_ve_isaretlemesiz():
    o = ozet_ham("## Başlık\n\n**kalın** [bağlantı](https://a.com/uzun) <i>x</i> " + "kelime " * 80)
    assert len(o) <= 220
    assert o.startswith("Başlık kalın bağlantı x kelime")


def test_sondaki_site_adi_karsilastirmada_atilir():
    beklenen = core._anahtar(kayit("ECB warns banks on AI risks", "ecb.europa.eu"))
    for baslik, site in [("ECB warns banks on AI risks | Reuters", "reuters.com"),
                         ("ECB warns banks on AI risks - Central Banking", "centralbanking.com"),
                         ("ECB warns banks on AI risks - Financial Times", "ft.com"),
                         ("ECB warns banks on AI risks - The New York Times", "nytimes.com"),
                         ("ECB warns banks on AI risks - BBC News", "bbc.co.uk")]:
        assert core._anahtar(kayit(baslik, site)) == beklenen, baslik


def test_site_adi_olmayan_son_parca_korunur():
    a = core._anahtar(kayit("Post-quantum roadmap for banks - part two", "a.com"))
    assert a.endswith("part two")
    # kısa genel başlıkta boru işaretinden sonrası ayırt edicidir
    assert core._anahtar(kayit("Press release | IMF board", "a.com")) != core._anahtar(kayit("Press release", "a.com"))
