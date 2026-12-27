import re
from pathlib import Path

import yaml

from radar import core

CFG = yaml.safe_load((Path(__file__).parent.parent / "sources.yaml").read_text(encoding="utf-8"))


def test_25_sorgu_gecerli_kategori_ve_ulkeyle():
    s = CFG["sorgular"]
    assert len(s) == 25 and len({(x["q"], str(x.get("alanlar"))) for x in s}) == 25
    assert {x["kategori"] for x in s} <= set(core.CATEGORY_LABELS)
    assert sum(x.get("ulke") == "TR" for x in s) == 6
    assert [x["alanlar"] for x in s if x.get("alanlar")] == [["centralbanking.com"], ["bis.org"], ["imf.org"]]


def test_google_news_isleci_yok():
    assert not [x["q"] for x in CFG["sorgular"] if re.search(r"site:|\bOR\b", x["q"])]
