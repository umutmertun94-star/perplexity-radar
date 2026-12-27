"""Kayıt üretme ve metin temizleme yardımcıları (haber-radar'dan)."""
from __future__ import annotations

import hashlib
import html
import re

OZET_HAM_MAX = 220


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def make_item(title: str, url: str, category: str, source: str,
              published: str | None = None, site: str | None = None) -> dict | None:
    title = html.unescape(re.sub(r"<[^>]+>", "", title or ""))
    title = re.sub(r"\s+", " ", title).strip()
    url = (url or "").strip()
    if not title or not re.match(r"https?://", url, re.I):
        return None
    return {
        "id": hashlib.sha1(_norm(title).encode()).hexdigest()[:16],
        "title": title,
        "url": url,
        "category": category,
        "source": source,
        "site": site,
        "published": published,   # ISO tarih (varsa)
    }


def ozet_ham(metin: str) -> str:
    """Özeti HTML ve markdown işaretlerinden arındırıp ilk 220 karakterini döndürür."""
    metin = html.unescape(re.sub(r"<[^>]+>", " ", metin or ""))
    metin = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", metin)      # [metin](adres) -> metin
    metin = re.sub(r"[#*`|]+", " ", metin)
    metin = re.sub(r"\s+", " ", metin).strip()
    if len(metin) < 40:
        return ""
    return metin[:OZET_HAM_MAX].rstrip()
