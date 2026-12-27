import json
import re

from conftest import Yanit, puanla
from test_filtre import KREDI, haber


def html(kosu):
    return (kosu.dizin / "docs" / "index.html").read_text(encoding="utf-8")


def gomulu(kosu):
    return json.loads(re.search(r"^const ITEMS=(.*);$", html(kosu), re.M).group(1))


def test_sayfada_yalniz_gecenler_var_ve_news_json_ayni(kosu, ag):
    ag.llm = puanla(lambda s: 8 if "Kanada" in s else 3)
    kosu([haber(1), haber(2)])
    assert [i["relevance"] for i in gomulu(kosu)] == [8]
    assert kosu.oku("docs/news.json") == gomulu(kosu)


def test_filtre_calismazsa_haber_sayfaya_girmez(kosu, ag):
    ag.llm = lambda g: KREDI
    assert kosu([haber(1), haber(2)]) != 0
    assert gomulu(kosu) == [] and kosu.oku("docs/news.json") == []
    assert "Kanada" not in html(kosu)
    assert "2 haber filtre bekliyor" in html(kosu)


def test_baslik_betikten_kacamaz(kosu, ag):
    kosu([haber(1, baslik="Kanada &lt;/script&gt;&lt;script&gt;alert(1)&lt;/script&gt; haberi")])
    assert "<script>alert" not in html(kosu)
    assert "</script><script>" in gomulu(kosu)[0]["title"]


def test_son_tarama_ve_donem_yazar(kosu, ag):
    kosu([haber(1)], donem="month")
    s = html(kosu)
    assert re.search(r"son tarama: \d{4}-\d\d-\d\d \d\d:\d\d · dönem: son 1 ay", s)
    assert "otomatik tarama" not in s


def test_tarama_yoksa_bos_sayfa(kosu, ag):
    from radar import sayfa
    sayfa.write_dashboard({}, None)
    assert "Henüz tarama yapılmadı" in html(kosu)


def test_baslat_baglantisi_ve_depo_anahtari(kosu, ag):
    kosu([haber(1)])
    s = html(kosu)
    assert ('href="https://github.com/umutmertun94-star/perplexity-radar/actions/workflows/tara.yml" '
            'target="_blank" rel="noopener"') in s
    assert '"perplexity-radar-kapali"' in s and "haber-radar-kapali" not in s
    assert "\u2014" not in s


def test_belirsiz_tarih_sayfaya_tasinir(kosu, ag):
    kosu([{"title": "Kanada raporu", "url": "https://www.bis.org/r", "snippet": ""}])
    assert gomulu(kosu)[0]["tarih_belirsiz"] is True
