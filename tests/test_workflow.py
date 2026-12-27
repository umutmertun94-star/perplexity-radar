import re
from pathlib import Path

import yaml

DOSYALAR = list((Path(__file__).parent.parent / ".github" / "workflows").glob("*.y*ml"))


def _yukle():
    assert [d.name for d in DOSYALAR] == ["tara.yml"]
    return yaml.safe_load(DOSYALAR[0].read_text(encoding="utf-8"))


def test_tek_tetikleyici_workflow_dispatch():
    w = _yukle()
    tetik = w.get("on", w.get(True))           # YAML 1.1 `on` anahtarını True okur
    assert set(tetik) == {"workflow_dispatch"}
    d = tetik["workflow_dispatch"]["inputs"]["donem"]
    assert (d["type"], d["options"], d["default"]) == ("choice", ["day", "week", "month"], "week")


def test_izin_eszamanlilik_ve_ortam():
    w = _yukle()
    assert w["name"] == "Perplexity taraması"
    assert w["permissions"] == {"contents": "write"}
    assert w["concurrency"]["cancel-in-progress"] is False
    adimlar = w["jobs"]["tara"]["steps"]
    env = next(a for a in adimlar if a.get("id") == "tara")["env"]
    assert set(env) == {"DONEM", "PERPLEXITY_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_MODEL"}
    # koşu hata verse de eldeki veri commit'lenir
    assert "failure" in adimlar[-1]["if"] and "git add data/ docs/" in adimlar[-1]["run"]


def test_girdi_kabuk_komutuna_gomulmez():
    for a in _yukle()["jobs"]["tara"]["steps"]:
        assert not re.search(r"\$\{\{", a.get("run", ""))
