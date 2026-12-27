import datetime as dt
import json

import pytest

from conftest import Yanit, llm_basliklari, llm_yanit, puanla
from radar import core

DUN = (core.bugun() - dt.timedelta(days=1)).isoformat()
KREDI = Yanit(400, {"type": "error", "error": {
    "type": "invalid_request_error", "message": "Your credit balance is too low to access the Anthropic API."}})
SOZCUK = ["Avrupa", "Kanada", "Japonya", "Brezilya", "Norveç", "Hindistan", "Meksika", "İsviçre", "Singapur", "Kenya"]


def haber(n, site="a.com", baslik=None):
    return {"title": baslik or f"{SOZCUK[n % 10]} haberi numara {n}", "url": f"https://{site}/{n}",
            "snippet": "özet " * 20, "date": DUN}


def test_anthropic_400_puansiz_haber_yayimlanmaz_ve_kosu_hatayla_biter(kosu, ag, capsys):
    ag.llm = lambda g: KREDI
    assert kosu([haber(i) for i in range(45)]) != 0
    assert len(ag.llm_istek) == 1                       # kalan partiler denenmedi
    kayitlar = kosu.oku("items.json")
    assert len(kayitlar) == 45
    assert all(k["filtre_bekliyor"] is True and k.get("relevance") is None for k in kayitlar)
    assert "LLM filtresi çalışmadı" in capsys.readouterr().out
    assert "LLM filtresi çalışmadı" in kosu.ozet()


@pytest.mark.parametrize("kod", [401, 402, 403, 404, 429])
def test_kimlik_ve_kota_hatasinda_kalan_partiler_denenmez(kosu, ag, kod):
    ag.llm = lambda g: Yanit(kod, {"error": {"message": "x"}})
    assert kosu([haber(i) for i in range(45)]) != 0
    assert len(ag.llm_istek) == 1


def test_gecici_hata_yalniz_o_partiyi_bekletir(kosu, ag):
    def _llm(g):
        return Yanit(529) if len(ag.llm_istek) == 1 else puanla(8)(g)
    ag.llm = _llm
    assert kosu([haber(i) for i in range(30)]) == 0
    kayitlar = kosu.oku("items.json")
    assert sum(bool(k.get("filtre_bekliyor")) for k in kayitlar) == 20
    assert sum(k.get("relevance") == 8 for k in kayitlar) == 10


def test_butun_partiler_gecici_hata_alirsa_kosu_kirmizi(kosu, ag):
    ag.llm = lambda g: Yanit(500)
    assert kosu([haber(1)]) != 0


def test_modelin_atladigi_ya_da_gecersiz_puanladigi_haber_bekler(kosu, ag):
    ag.llm = lambda g: llm_yanit([{"i": 0, "relevance": 8, "dup_of": None}, {"i": 1, "relevance": None}])
    assert kosu([haber(i) for i in range(3)]) == 0
    k = {x["url"]: x for x in kosu.oku("items.json")}
    assert k["https://a.com/0"]["relevance"] == 8
    assert k["https://a.com/1"]["filtre_bekliyor"] and k["https://a.com/2"]["filtre_bekliyor"]


def test_bekleyen_sonraki_kosuda_puanlanir_ve_bayrak_kalkar(kosu, ag):
    ag.llm = lambda g: KREDI
    kosu([haber(1), haber(2)])
    ag.llm = puanla(lambda s: 9 if "Kanada" in s else 2)
    assert kosu([]) == 0
    kayitlar = kosu.oku("items.json")
    assert [k["relevance"] for k in kayitlar] == [9] and "filtre_bekliyor" not in kayitlar[0]
    assert [e["relevance"] for e in kosu.oku("elenenler.json")] == [2]


def test_ikinci_kosuda_elenenler_ve_gecenler_llme_gitmez(kosu, ag):
    ag.llm = puanla(lambda s: 8 if "Kanada" in s else 3)
    veri = [haber(1), haber(2), haber(3)]
    assert kosu(veri) == 0
    assert len(ag.llm_istek) == 1
    assert kosu(veri) == 0
    assert ag.llm_istek == []
    assert len(kosu.oku("items.json")) == 1 and len(kosu.oku("elenenler.json")) == 2


def test_ayni_adres_baslik_degisse_de_gorulmus_sayilir(kosu, ag):
    ag.llm = puanla(3)
    kosu([haber(1)])
    kosu([{**haber(1), "title": "Bambaşka bir başlık oldu"}])
    assert ag.llm_istek == []


def test_elenen_yanki_esigini_asinca_yalniz_bir_kez_daha_puanlanir(kosu, ag):
    ag.llm = puanla(3)
    b = "Kanada küresel ölçekte uzun süre kesinti yaşadı"
    kosu([haber(1, "a.com", b)])
    kosu([haber(1, "b.com", b), haber(1, "c.com", b)])
    assert ag.llm_istek == []                           # 3 site, eşik 4
    kosu([haber(1, "d.com", b)])
    assert len(ag.llm_istek) == 1 and "[yankı 4]" in llm_basliklari(ag.llm_istek[0])[0]
    kosu([haber(1, "e.com", b)])
    assert ag.llm_istek == []


def test_yanki_esigi_partide_asilirsa_haber_gecer(kosu, ag):
    """İlk başlık düşük puan alsa da aynı partideki kopyalar yankıyı eşiğe taşırsa kalan kayıt girer."""
    def _llm(g):
        return llm_yanit([{"i": i, "relevance": 4, "dup_of": 0 if i else None} for i in range(4)])
    ag.llm = _llm
    # gündem kategorisinden bir sorgu (yankı kuralı yalnızca bunlarda geçerli)
    from radar import run
    cfg = run.ayarlar()
    cfg["sorgular"] = [{"q": "x", "kategori": "genel-bt"}]
    run_ayar, run.ayarlar = run.ayarlar, lambda: cfg
    try:
        kosu([haber(i, f"s{i}.com", f"Cloudflare kesintisi anlatım {SOZCUK[i]}") for i in range(4)])
    finally:
        run.ayarlar = run_ayar
    kayitlar = kosu.oku("items.json")
    assert len(kayitlar) == 1
    assert (kayitlar[0]["yanki"], kayitlar[0]["relevance"], kayitlar[0]["buyuk_gelisme"]) == (4, 8, True)


def test_alakasiz_basliga_kopya_karari_yok_sayilir(kosu, ag):
    ag.llm = lambda g: llm_yanit([{"i": 0, "relevance": 8, "dup_of": None}, {"i": 1, "relevance": 8, "dup_of": 0}])
    kosu([haber(1, baslik="Kanada kuantum takvimi"), haber(2, baslik="Norges yatırım raporu")])
    assert len(kosu.oku("items.json")) == 2


def test_kopya_baglami_30_gun(kosu, ag):
    gun = lambda n: (core.bugun() - dt.timedelta(days=n)).isoformat()
    core.save({str(n): {"id": str(n), "title": f"Eski haber {n}", "url": f"https://e.com/{n}", "category": "gundem",
                        "source": "perplexity", "site": "e.com", "relevance": 8, "first_seen": gun(n)}
               for n in (29, 31)})
    kosu([haber(1)])
    metin = ag.llm_istek[0]["messages"][0]["content"]
    assert "Eski haber 29" in metin and "Eski haber 31" not in metin


def test_istek_modeli_ve_parti_boyu(kosu, ag):
    kosu([haber(i) for i in range(21)])
    assert [len(llm_basliklari(g)) for g in ag.llm_istek] == [20, 1]
    assert ag.llm_istek[0]["model"] == "claude-haiku-4-5-20251001"
    assert "RBI governor tells Indian banks" in ag.llm_istek[0]["messages"][0]["content"]


def test_anthropic_anahtari_yoksa_perplexityye_istek_atilmaz(kosu, ag, monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    assert kosu([haber(1)]) != 0
    assert ag.pplx_istek == [] and "ANTHROPIC_API_KEY" in capsys.readouterr().out
    assert not (kosu.dizin / "items.json").exists()


def test_perplexity_anahtari_yoksa_ya_da_istekler_basarisizsa_kirmizi(kosu, ag, monkeypatch, capsys):
    from radar import run
    monkeypatch.setenv("PERPLEXITY_API_KEY", "")
    assert kosu([haber(1)]) != 0 and ag.pplx_istek == []
    assert "PERPLEXITY_API_KEY" in capsys.readouterr().out
    monkeypatch.setenv("PERPLEXITY_API_KEY", "x")
    ag.pplx = lambda g: Yanit(500)
    assert run.main() != 0
    assert "Perplexity isteklerinin tamamı başarısız" in capsys.readouterr().out


def test_gecersiz_donem_reddedilir(kosu, ag):
    assert kosu([haber(1)], donem="year") != 0
    assert ag.pplx_istek == []


def test_kosu_ozeti_sayaclari_ve_maliyet(kosu, ag, capsys):
    ag.llm = puanla(lambda s: 8 if "Kanada" in s else 3)
    kosu([haber(1), haber(2), {**haber(3), "date": "2020-01-01"}], donem="month")
    k = kosu.oku("kosu.json")[-1]
    assert k["donem"] == "month"
    assert {a: k["toplam"][a] for a in ("taranan", "tarihten_dusen", "yeni", "gecen", "elenen")} == {
        "taranan": 3, "tarihten_dusen": 1, "yeni": 2, "gecen": 1, "elenen": 1}
    assert k["perplexity"]["istek"] == 25
    # 25 x 0,005 + (1000 x 1 + 200 x 5) / 1M
    assert k["maliyet_usd"] == pytest.approx(0.127)
    for satir in ("Taranan | 3", "Tarihten düşen | 1", "Yeni | 2", "Geçen | 1", "Elenen | 1",
                  "Perplexity isteği | 25", "0,127 USD"):
        assert satir in kosu.ozet(), satir
    cikti = capsys.readouterr().out + kosu.ozet() + json.dumps(k)
    assert "gizli" not in cikti


def test_tekrar_gorulen_elenen_saklama_suresinde_kalir():
    eski = (core.bugun() - dt.timedelta(days=60)).isoformat()
    a = {"id": "a", "first_seen": eski, "son_gorulme": core.bugun().isoformat()}
    b = {"id": "b", "first_seen": eski}
    assert [x["id"] for x in core._sakla([a, b])] == ["a"]
