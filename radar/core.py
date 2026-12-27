"""Depolama, kopya ve yankı takibi, Anthropic API filtre katmanı, koşu özeti."""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "data" / "items.json"
ELENEN_FILE = ROOT / "data" / "elenenler.json"
KOSU_FILE = ROOT / "data" / "kosu-ozeti.json"

TSI = dt.timezone(dt.timedelta(hours=3))      # Türkiye UTC+3, yaz saati yok
SAKLAMA_GUN = 45                              # haber ve elenen kayıtlarının ömrü


def simdi() -> dt.datetime:
    return dt.datetime.now(TSI)


def bugun() -> dt.date:
    return simdi().date()


CATEGORY_LABELS = {
    "yapay-zeka": "Yapay Zeka",
    "siber-guvenlik": "Siber Güvenlik",
    "kuantum": "Kuantum",
    "veri-merkezi": "Veri Merkezi",
    "ai-governance": "AI Governance",
    "merkez-bankaciligi": "Merkez Bankacılığı / Ödeme Sistemleri",
    "is-surekliligi": "İş Sürekliliği",
    "turkiye": "Türkiye",
    "genel-bt": "Genel BT",
    "gundem": "Teknoloji Gündemi",
}

# sources.yaml `kurallar:` bloğundan okunur (run.py doldurur); yoksa bu varsayılanlar
KURALLAR: dict = {
    "yanki_esik": 4,
    "gundem_kategoriler": ["yapay-zeka", "siber-guvenlik", "kuantum", "genel-bt", "gundem"],
}


# ------------------------------------------------------------------ depo
def _json_oku(path: Path) -> list:
    """Dosya yoksa boş liste. Bozuk dosyada hata verir: sessizce boş saymak
    bütün geçmişi silip her haberi yeniden puanlatırdı."""
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def _json_yaz(path: Path, veri: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(veri, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def _temiz(it: dict) -> dict:
    """Alt çizgiyle başlayan koşu içi alanları atar."""
    return {k: v for k, v in it.items() if not k.startswith("_")}


def _son(it: dict) -> str:
    """Kaydın en son görüldüğü gün. Tekrar tekrar gelen kayıt depodan düşüp
    yeni haber gibi yeniden puanlanmasın diye saklama süresi buna bakar."""
    return max(it.get("first_seen") or "", it.get("son_gorulme") or "") or "9999"


def _sakla(kayitlar) -> list[dict]:
    sinir = (bugun() - dt.timedelta(days=SAKLAMA_GUN)).isoformat()
    kalan = [_temiz(i) for i in kayitlar if i.get("filtre_bekliyor") or _son(i) >= sinir]
    return sorted(kalan, key=lambda x: x.get("first_seen") or "", reverse=True)


def load() -> dict[str, dict]:
    return {i["id"]: i for i in _json_oku(DATA_FILE)}


def save(items: dict[str, dict]) -> None:
    _json_yaz(DATA_FILE, _sakla(items.values()))


# --------------------------------------------------------- başlık anahtarı
_BAG = {"the", "of", "for", "and"}


def _site_adi_mi(parca: str, site: str) -> bool:
    """Başlığın son parçası, haberin geldiği alan adının yayın adı mı?
    ("Central Banking" / centralbanking.com, "Financial Times" / ft.com)"""
    sozcuk = re.findall(r"\w+", parca.lower())
    bitisik = "".join(sozcuk)
    kisaltma = {"".join(w[0] for w in sozcuk), "".join(w[0] for w in sozcuk if w not in _BAG)}
    for etiket in site.lower().split(".")[:-1]:
        etiket = etiket.replace("-", "")
        if etiket in kisaltma and len(etiket) >= 2:
            return True
        if len(etiket) >= 3 and (etiket in bitisik or (len(bitisik) >= 3 and bitisik in etiket)):
            return True
        if any(len(k) >= 3 and etiket.startswith(k) for k in kisaltma):
            return True
    return False


def _anahtar(it: dict) -> str:
    """Sondaki site adından arındırılmış, karşılaştırmaya uygun başlık."""
    t = (it.get("title") or "").strip()
    site = it.get("site") or ""
    for _ in range(2):                         # "Başlık | Bölüm | Site" için iki tur
        m = re.match(r"(.+)\s([|\-\u2013\u2014])\s+(.+)$", t)
        if not m:
            break
        bas, ayrac, son = m.groups()
        boru = ayrac == "|" and len(bas.split()) >= 4 and len(son.split()) <= 5
        if not (boru or (site and _site_adi_mi(son, site))):
            break
        t = bas.strip()
    return re.sub(r"[^\w]+", " ", t.lower()).strip()


def _site(it: dict) -> str:
    return (it.get("site") or it.get("source") or "").strip()
