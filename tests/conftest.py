"""Ortak sahte API katmanı: testler hiçbir zaman gerçek ağa çıkmaz."""
import json
import re

import pytest
import requests

from radar import core, perplexity


class Yanit:
    def __init__(self, status=200, govde=None):
        self.status_code = status
        self._govde = govde if govde is not None else {}
        self.text = json.dumps(self._govde, ensure_ascii=False)
        self.ok = status < 400

    def json(self):
        return self._govde

    def raise_for_status(self):
        if not self.ok:
            raise requests.HTTPError(f"{self.status_code} hata", response=self)


class SahteAg:
    """requests.post yerine geçer. pplx/llm: istek gövdesini alıp Yanit döndüren işlevler."""

    def __init__(self):
        self.pplx_istek, self.llm_istek = [], []
        self.pplx = lambda g: Yanit(200, {"results": []})
        self.llm = lambda g: puanla(8)(g)

    def post(self, url, json=None, headers=None, timeout=None):
        if url == "https://api.perplexity.ai/search":
            self.pplx_istek.append((json, headers))
            return self.pplx(json)
        if url == "https://api.anthropic.com/v1/messages":
            self.llm_istek.append(json)
            return self.llm(json)
        raise AssertionError(f"beklenmeyen adres: {url}")


def llm_basliklari(govde) -> list[str]:
    """Modele puanlanmak üzere giden satırlar (bağlam listesi hariç)."""
    metin = govde["messages"][0]["content"].split("\nBaşlıklar:\n")[-1]
    metin = metin.split("\n\nBU HAFTA ZATEN BÜLTENDE")[0]
    return [s for s in metin.splitlines() if re.match(r"\d+\. \[", s)]


def llm_yanit(sonuclar):
    return Yanit(200, {"model": core.DEFAULT_MODEL, "usage": {"input_tokens": 1000, "output_tokens": 200},
                       "content": [{"type": "text", "text": json.dumps({"results": sonuclar})}]})


def puanla(puan):
    """puan: sayı ya da satırdan puan üreten işlev."""
    def _f(govde):
        return llm_yanit([{"i": i, "relevance": puan(s) if callable(puan) else puan, "dup_of": None,
                           "neden": None, "ozne": "diger", "ulke": None, "bolum": "bt"}
                          for i, s in enumerate(llm_basliklari(govde))])
    return _f


@pytest.fixture
def ag(monkeypatch):
    a = SahteAg()
    monkeypatch.setattr(requests, "post", a.post)
    monkeypatch.setattr(perplexity.time, "sleep", lambda s: None)
    return a


@pytest.fixture
def kosu(ag, monkeypatch, tmp_path):
    """run.main'i geçici dosyalarla çalıştırır. kosu(sonuclar) -> çıkış kodu."""
    from radar import run

    for ad, dosya in (("DATA_FILE", "items.json"), ("ELENEN_FILE", "elenenler.json"), ("KOSU_FILE", "kosu.json")):
        monkeypatch.setattr(core, ad, tmp_path / dosya)
    if hasattr(run, "sayfa"):
        monkeypatch.setattr(run.sayfa, "DOCS", tmp_path / "docs")
    monkeypatch.setenv("PERPLEXITY_API_KEY", "pplx-gizli")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "ant-gizli")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "ozet.md"))
    monkeypatch.delenv("ANTHROPIC_MODEL", raising=False)
    monkeypatch.delenv("DONEM", raising=False)

    class K:
        dizin = tmp_path

        def __call__(self, sonuclar, donem="week"):
            monkeypatch.setenv("DONEM", donem)
            ilk = {"n": 0}

            def _pplx(g):                      # bütün sonuçlar ilk sorgudan gelir
                ilk["n"] += 1
                return Yanit(200, {"results": sonuclar if ilk["n"] == 1 else []})
            ag.pplx = _pplx
            ag.llm_istek.clear()
            ag.pplx_istek.clear()
            return run.main()

        def oku(self, ad):
            return json.loads((tmp_path / ad).read_text(encoding="utf-8"))

        def ozet(self):
            return (tmp_path / "ozet.md").read_text(encoding="utf-8")
    return K()
