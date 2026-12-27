"""Depolama, kopya ve yankı takibi, Anthropic API filtre katmanı, koşu özeti."""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

import requests

from .perplexity import url_anahtari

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


# ------------------------------------------------------- yankı ve birleştirme
def yanki_ekle(kalan: dict, kopya: dict | str) -> None:
    """Aynı haberi yazan bir başka site görüldü: kalan kaydın yankı kümesine ekle."""
    site = kopya if isinstance(kopya, str) else _site(kopya)
    kume = kalan.setdefault("yanki_siteler", [])
    if not kume and _site(kalan):
        kume.append(_site(kalan))
    if site and site not in kume:
        kume.append(site)
    kalan["yanki"] = len(kume)


def merge(existing: dict[str, dict], elenenler: dict[str, dict],
          fetched: list[dict]) -> tuple[list[dict], list[dict]]:
    """Yeni haberleri depoya ekler; (yeniler, yeniden puanlanacak elenenler) döndürür.

    Hem depodaki hem elenmiş kayıtlar görülmüş sayılır; tekrar gelen haber yalnızca
    yankı skoruna işlenir. Elenen haber yankı eşiğini bu koşuda aşarsa bir kez daha puanlanır.
    """
    today = bugun().isoformat()
    esik = int(KURALLAR.get("yanki_esik", 4))
    gorulen: dict[str, str] = {}
    for depo in (elenenler, existing):         # çakışmada depodaki kayıt öncelikli
        for i in depo.values():
            gorulen.update({k: i["id"] for k in (_anahtar(i), "url:" + url_anahtari(i["url"])) if k})
    yeni: list[dict] = []
    yeniden: list[dict] = []
    for it in fetched:
        anahtarlar = [k for k in (_anahtar(it), "url:" + url_anahtari(it["url"])) if k]
        kimlik = it["id"] if it["id"] in existing or it["id"] in elenenler else next(
            (gorulen[k] for k in anahtarlar if k in gorulen), None)
        kayit = existing.get(kimlik) or elenenler.get(kimlik)
        if kayit is None:
            it["first_seen"] = today
            yanki_ekle(it, it)                 # kendi sitesi 1 sayılır
            existing[it["id"]] = it
            yeni.append(it)
            gorulen.update({k: it["id"] for k in anahtarlar})
            continue
        kayit["son_gorulme"] = today
        # kopya diye elenmişse yankı, kopyası olduğu habere yazılır
        asil = kayit.get("dup_of_id")
        hedef = existing.get(asil) or elenenler.get(asil) or kayit
        hedef["son_gorulme"] = today
        once = len(hedef.get("yanki_siteler") or [])
        yanki_ekle(hedef, it)
        if hedef["id"] in existing or hedef.get("yeniden_puanlandi") or not once < esik <= hedef["yanki"]:
            continue
        for e in (kayit, hedef):
            elenenler.pop(e["id"], None)
        it.update(first_seen=today, yanki_siteler=hedef["yanki_siteler"], yanki=hedef["yanki"],
                  yeniden_puanlandi=True)
        existing[it["id"]] = it
        gorulen.update({k: it["id"] for k in anahtarlar + [_anahtar(hedef)]})
        yeniden.append(it)
    return yeni, yeniden


def yanki_kurali(it: dict) -> None:
    """Yankı eşiğini aşan gündem haberi: buyuk_gelisme=True, puan en az 8."""
    it["yanki"] = len(it.get("yanki_siteler") or [])
    esik = int(KURALLAR.get("yanki_esik", 4))
    katlar = KURALLAR.get("gundem_kategoriler") or []
    if it.get("category") in katlar and it["yanki"] >= esik:
        it["buyuk_gelisme"] = True
        if (it.get("relevance") or 0) < 8:
            it["relevance"] = 8
    else:
        it["buyuk_gelisme"] = False


def yanki_guncelle(existing: dict[str, dict]) -> int:
    """Koşu sonunda puanlanmış kayıtlara kuralı uygular; büyük gelişme sayısını döndürür."""
    for it in existing.values():
        if not it.get("filtre_bekliyor"):
            yanki_kurali(it)
    return sum(1 for it in existing.values() if it.get("buyuk_gelisme"))


def yayinda(it: dict) -> bool:
    """Yalnızca filtreden geçmiş, eşiğin üstünde puan almış kayıt sayfaya girer."""
    return not it.get("filtre_bekliyor") and (it.get("relevance") or 0) >= THRESHOLD


# -------------------------------------------------------- elenenler ve koşu özeti
def elenen_yukle() -> dict[str, dict]:
    return {e["id"]: e for e in _json_oku(ELENEN_FILE)}


def elenen_ekle(elenenler: dict[str, dict], elenen: list[dict]) -> None:
    """Eşiği geçemeyen ve kopya sayılan haberler: bir daha puanlanmasın ve neden
    sayfada olmadıkları anlaşılsın diye izleri tutulur."""
    for it in elenen:
        kayit = {
            "id": it["id"], "title": it["title"], "url": it["url"],
            "site": it.get("site"), "source": it.get("source"), "category": it.get("category"),
            "relevance": it.get("relevance"), "dup_of_baslik": it.get("_dup_of_baslik"),
            "dup_of_id": it.get("_dup_of_id"), "first_seen": it.get("first_seen"),
            "neden": it.get("_neden") or "esik", "yanki_siteler": it.get("yanki_siteler") or [],
        }
        for alan in ("son_gorulme", "yeniden_puanlandi"):
            if it.get(alan):
                kayit[alan] = it[alan]
        elenenler[it["id"]] = kayit


def elenen_kaydet(elenenler: dict[str, dict]) -> None:
    _json_yaz(ELENEN_FILE, _sakla(elenenler.values()))


def kosu_ozeti_kaydet(kayit: dict, keep: int = 30) -> None:
    """Koşu başına sayaçlar ve maliyet; son keep koşu tutulur."""
    _json_yaz(KOSU_FILE, (_json_oku(KOSU_FILE) + [kayit])[-keep:])


# ------------------------------------------------- Anthropic API: filtre
API_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-haiku-4-5-20251001"
BATCH = 20
THRESHOLD = 6

# USD / 1M token (girdi, çıktı); model adının başına göre eşleşir, özelden genele
FIYAT = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-haiku": (1.0, 5.0),
    "claude-sonnet-4": (3.0, 15.0),
    "claude-sonnet": (2.0, 10.0),
    "claude-opus-4": (5.0, 25.0),
    "claude-opus": (4.0, 20.0),
    "claude-fable": (8.0, 40.0),
}
LLM_STATS: dict = {}


def llm_sifirla() -> None:
    LLM_STATS.update(cagri=0, girdi_token=0, cikti_token=0, model=None)


llm_sifirla()


def llm_maliyet() -> float:
    """Bu koşunun yaklaşık LLM maliyeti (USD)."""
    model = LLM_STATS.get("model") or ""
    gi, ci = next((v for k, v in FIYAT.items() if model.startswith(k)), (3.0, 15.0))
    return round(LLM_STATS["girdi_token"] / 1e6 * gi + LLM_STATS["cikti_token"] / 1e6 * ci, 4)


PROMPT_BASE = """Bir merkez bankasının Yenilikçi Teknolojiler birimi için haftalık haber taraması yapıyorsun.
Editörün seçim çizgisi (gerçek seçim geçmişinden çıkarılmıştır):

1. ÖZNE HİYERARŞİSİ belirleyicidir: haberin öznesi bir merkez bankası, finansal
   düzenleyici veya uluslararası kuruluşsa (BIS, IMF, ECB, Fed, BoE, MAS, RBI,
   FSB, EBA/ESMA, G7...) puan yüksektir.
2. centralbanking.com kaynaklı yapay zeka içeriği HER ZAMAN 8+ puan alır — editör
   bu kaynaktan AI içeriği kaçırmak istemiyor.
3. Türkiye teknoloji/kamu haberleri (yerli AI, TÜBİTAK, SSB, kuantum, siber
   düzenleme) yüksek puan alır.
4. Düzenleme/yönetişim haberleri (AI Act, çerçeveler, denetim, yasalar) yüksek puan alır.
5. Büyük teknoloji şirketi haberleri YALNIZCA kurumsal/finansal/güvenlik sonucu
   varsa girer (model güvenliği, düzenleyici etki, finans sektörü bağlantısı,
   büyük yapısal kırılma). Ürün lansmanı, tüketici özelliği, uygulama güncellemesi,
   şirket magazini DÜŞÜK puan alır.
   İSTİSNA: kurumların kendi altyapısında çalıştırabileceği modeller (açık
   ağırlıklı, kurum içi kurulabilen) ve doğrudan finans sektörüne yönelik ürün
   ya da araç duyuruları 7+ puan alır. Yapay zekâ şirketlerinin lobi, halka arz,
   yatırım turu, yönetici açıklaması ve kurum içi politika haberleri düşük kalır.
6. Siber güvenlik: finansal sisteme/kurumlara dokunan olay ve politikalar yüksek.
   İSTİSNA: internetin temel altyapısını etkileyen KRİTİK açıklar (PHP, OpenSSL,
   Apache, nginx, Linux çekirdeği, yaygın VPN/güvenlik duvarı ürünleri gibi)
   aktif istismar, acil yama, CISA/NSA/ulusal CERT uyarısı ya da kitlesel etki
   varsa 8+ puan alır. Bunlar her kurumun BT ekibini doğrudan ilgilendirir.
   Rutin CVE duyuruları, tek ürünlü sıradan yamalar ve tüketici güvenliği düşük.
7. Kuantum: politika, finans sektörü etkisi ve PQC yüksek; salt donanım/akademik
   ilerleme orta.
8. Veri merkezi: yatırım/enerji magazini düşük. Politika ve düzenleme boyutu
   varsa orta. İSTİSNA: bir merkez bankasının ya da finansal düzenleyicinin kendi
   veri merkezi, bulut ya da yapay zekâ altyapısı kararı 8+ puan alır.
9. Teknoloji dünyasının gündemini belirleyen büyük olaylar (küresel çaplı kesinti,
   büyük bulut/CDN arızası, kritik altyapı açığı, sektörü etkileyen büyük ihlal)
   finansla doğrudan bağlantısı olmasa da 8+ puan alır.
10. Bir merkez bankasının kendi içinde yapay zekâ kullanımı (iç platform, personel
    kullanımı, analiz ve denetim araçları) ve başkan ya da başkan yardımcısı
    düzeyindeki yapay zekâ, siber risk, kuantum konuşmaları 8+ puan alır. Konuşmanın
    resmî metni ve onu aktaran haber aynı olaydır, biri kopya sayılır.
11. Finans kuruluşlarına, ödeme altyapılarına ya da kamu kurumlarına yönelik yapay
    zekâ destekli saldırılar ve düzenleyicinin sektörü alarma geçirmesi 8+ puan alır.
12. Kuantuma dayanıklı şifrelemeye geçiş: düzenleyici ya da merkez bankası takvimi,
    ulusal güvenlik kurumu tavsiyesi, tarayıcı ve sertifika kararları 8+ puan alır.
13. Türkiye: yerli yapay zekâ modeli ve kamu yapay zekâ projeleri (TÜBİTAK vb.),
    SPK, BDDK, KVKK, TCMB, Siber Güvenlik Başkanlığı ve Resmî Gazete kaynaklı
    yapay zekâ, siber ve bilişim düzenlemeleri 8+ puan alır.
14. Yalnızca ödeme ürünü ya da ödeme sistemi işleyişi haberleri (anlık ödeme
    sistemi kuralları, sınır ötesi ödeme, kart ve cüzdan özellikleri) ve dijital
    merkez bankası parası haberleri en fazla 4 puan alır. Kesinti, siber olay ya da
    yapay zekâ boyutu varsa bu sınır uygulanmaz.
15. Sponsorlu içerik, ürün tanıtımı niteliğindeki danışmanlık yazıları ve
    liste/derleme haberleri en fazla 4 puan alır.

{ORNEKLER}
Aşağıdaki başlıkları değerlendir. Başlığın ardında "—" ile kaynağın kendi özeti
varsa onu da dikkate al (Google News kayıtlarında çoğu zaman yoktur).
- relevance: 0-10 (yukarıdaki çizgiye göre)
- dup_of: bu başlık AYNI OLAYI anlatan başka bir başlığın kopyasıysa onun numarası,
  değilse null. İki durumu da kontrol et:
  (a) aşağıdaki listede daha önceki bir başlık → o başlığın numarası (ör. 3)
  (b) "BU HAFTA ZATEN BÜLTENDE" listesindeki bir başlık → "E" + numara (ör. "E12")
  Aynı olayın farklı sitelerde, farklı dillerde ya da farklı günlerde çıkan
  haberleri kopyadır. Aynı konudaki FARKLI gelişmeler kopya değildir; farklı
  kurum ya da farklı ülke söz konusuysa kopya değildir. Emin değilsen null.

Başlığın yanındaki [yankı N] aynı haberi N farklı sitenin yazdığını gösterir;
yüksek yankı teknoloji gündemini belirleyen bir gelişmenin işaretidir.
- neden: relevance 8 ve üstü için tek satırlık gerekçe (en fazla 12 kelime), yoksa null.
- ozne: haberin öznesi — "merkez-bankasi" | "uluslararasi-kurulus" (BIS, IMF, FSB,
  G7, OECD...) | "duzenleyici" (FCA, SPK, EBA, NYDFS, CISA, NSA...) | "kamu" (bakanlık,
  TÜBİTAK, parlamento...) | "sirket" | "diger"
- ulke: öznenin ülkesi, ISO 3166 iki harf (TR, GB, US...); AB kurumları için "EU",
  uluslararası kuruluşsa "INT", belirsizse null
- bolum: "yz" (yapay zekâ haberi) | "bt" (yapay zekâ dışı merkez bankası, siber,
  kuantum, bilişim haberi) | "radar" (şirket ve ürün haberi)

SADECE şu JSON ile yanıt ver:
{{"results": [{{"i": 0, "relevance": 8, "dup_of": null, "neden": "...",
               "ozne": "merkez-bankasi", "ulke": "GB", "bolum": "yz"}}, ...]}}

Başlıklar:
"""

ORNEK_DOSYA = ROOT / "data" / "ornek-secimler.md"


def _prompt() -> str:
    ornek = ""
    if ORNEK_DOSYA.exists():
        ornek = ("GERÇEK ÖRNEKLER (editörün geçmiş kararları):\n"
                 + ORNEK_DOSYA.read_text(encoding="utf-8") + "\n")
    return PROMPT_BASE.format(ORNEKLER=ornek)


BAGLAM_MAX = 150   # filtreye bağlam olarak verilecek en fazla önceki başlık


def _dup_kayit(d, batch: list[dict], baglam: list[dict]) -> dict | None:
    """dup_of değerinin işaret ettiği kaydı (parti içi ya da bağlamdaki) döndürür."""
    try:
        if isinstance(d, str) and d.upper().startswith("E"):
            return baglam[-BAGLAM_MAX:][int(d[1:])]
        return batch[int(d)]
    except (ValueError, IndexError, TypeError):
        return None


OZNELER = {"merkez-bankasi", "uluslararasi-kurulus", "duzenleyici", "kamu", "sirket", "diger"}
BOLUMLER = {"yz", "bt", "radar"}


# kopya kararı için başlık benzerliği koruması
_DURAK = {
    "the", "and", "for", "with", "from", "that", "this", "after", "over", "into", "says", "said",
    "will", "could", "would", "should", "about", "amid", "than", "more", "news", "report", "reports",
    "bank", "banks", "central", "merkez", "bankası", "bankasi", "yapay", "zeka", "zekâ", "artificial",
    "intelligence", "için", "icin", "olan", "olarak", "yeni", "sonra", "karşı", "karsi", "üzerine",
    "hakkında", "hakkinda", "ile", "veya", "ancak", "ama", "gibi", "daha", "kadar", "bir",
}


def _anlamli(baslik: str) -> set[str]:
    """Başlığın ayırt edici sözcükleri: ≥4 harf, durak dışı, küçük harf; sayılar da sayılır."""
    import unicodedata
    t = unicodedata.normalize("NFKD", (baslik or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c)).replace("ı", "i")
    toks = set(re.findall(r"[a-z0-9]+", t))
    return {w for w in toks if (len(w) >= 4 or w.isdigit()) and w not in _DURAK}


def kopya_makul(a: dict | None, b: dict | None) -> bool:
    """Model 'kopya' dediğinde iki başlığın en az bir ayırt edici ortak sözcüğü
    olmalı; yoksa karar yok sayılır ve haber normal puanıyla değerlendirilir.

    Neden: ilk koşuda de Cos / Kazakistan / FSB / Georgieva haberleri alakasız
    haberlerin kopyası sayılıp silindi. Bedel: farklı dildeki gerçek kopya
    bazen iki satır olur; bu, haberi tamamen kaybetmekten ucuz.
    """
    if not a or not b or a is b:
        return False
    return bool(_anlamli(a.get("title", "")) & _anlamli(b.get("title", "")))


def _satir(j: int, it: dict) -> str:
    satir = f'{j}. [{it["category"]}] {it["title"]} ({_site(it) or it["source"]})'
    if (it.get("yanki") or 0) >= 2:
        satir += f' [yankı {it["yanki"]}]'
    if it.get("ozet_ham"):
        satir += f' — {it["ozet_ham"]}'
    return satir


def _etiketle(it: dict, s: dict) -> None:
    """Filtrenin döndürdüğü özne/ülke/bölüm alanlarını doğrulayıp kayda yazar."""
    ozne = s.get("ozne")
    it["ozne"] = ozne if ozne in OZNELER else "diger"
    ulke = s.get("ulke")
    it["ulke"] = ulke.upper() if isinstance(ulke, str) and 2 <= len(ulke) <= 3 else None
    bolum = s.get("bolum")
    it["bolum"] = bolum if bolum in BOLUMLER else ("radar" if it["ozne"] == "sirket" else "bt")


def _puan(deger) -> float | None:
    """Modelin puanı 0-10 arası bir sayı değilse haber puanlanmamış sayılır."""
    if isinstance(deger, bool) or not isinstance(deger, (int, float)) or not 0 <= deger <= 10:
        return None
    return deger


def _kalici_hata(r: requests.Response) -> bool:
    """Kredi, kimlik, kota ya da kapatılmış model: kalan partiler de aynı hatayı alır."""
    if r.status_code in (401, 402, 403, 404, 429):
        return True
    return r.status_code == 400 and bool(re.search(r"credit|billing|usage limit|spend", r.text or "", re.I))


def _parti_puanla(listing: str, model: str, key: str) -> tuple[dict | None, str, bool]:
    """Bir partiyi modele gönderir: (puanlar ya da None, hata metni, kalıcı mı)."""
    try:
        r = requests.post(API_URL, timeout=90, headers={
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }, json={
            "model": model, "max_tokens": 4000,
            "messages": [{"role": "user", "content": _prompt() + listing}],
        })
        if r.status_code >= 400:
            return None, f"HTTP {r.status_code}: {(r.text or '')[:300]}", _kalici_hata(r)
        yanit = r.json()
        kullanim = yanit.get("usage", {})
        LLM_STATS["cagri"] += 1
        LLM_STATS["girdi_token"] += kullanim.get("input_tokens", 0)
        LLM_STATS["cikti_token"] += kullanim.get("output_tokens", 0)
        LLM_STATS["model"] = yanit.get("model") or model
        text = "".join(b.get("text", "") for b in yanit["content"])
        text = text.replace("```json", "").replace("```", "").strip()
        data, _ = json.JSONDecoder().raw_decode(text[text.find("{"):])
        return {int(x["i"]): x for x in data["results"]}, "", False
    except Exception as ex:                    # ağ hatası ya da okunamayan yanıt
        return None, f"{type(ex).__name__}: {str(ex)[:200]}", False


def llm_filter(items: list[dict], onceki: list[dict], key: str,
               model: str | None = None) -> tuple[list[dict], str | None]:
    """Puanlar ve kopyaları ayıklar; (geçenler, koşuyu durduran hata) döndürür.

    Puan alamayan haber asla geçmez: `filtre_bekliyor` ile depoda kalır ve sonraki
    koşuda yeniden puanlanır. Elenenlere `_neden` yazılır. onceki: son 30 günde
    yayımlanan haberler, kopya kontrolü için her partiye bağlam olarak verilir.
    """
    model = model or DEFAULT_MODEL
    baglam: list[dict] = list(onceki)
    for it in items:
        it["filtre_bekliyor"] = True           # puan gelene kadar herkes bekliyor
    basarili, son_hata, durdu = 0, "", False
    for i in range(0, len(items), BATCH):
        batch = items[i:i + BATCH]
        listing = "\n".join(_satir(j, it) for j, it in enumerate(batch))
        if baglam:
            son = baglam[-BAGLAM_MAX:]
            listing += ("\n\nBU HAFTA ZATEN BÜLTENDE (puanlama, sadece kopya kontrolü için):\n"
                        + "\n".join(f"E{k}. {t['title']}" for k, t in enumerate(son)))
        scores, hata, kalici = _parti_puanla(listing, model, key)
        if scores is None:
            son_hata = hata
            print(f"[llm] parti {i // BATCH + 1} puanlanamadı, haberler bekletiliyor: {hata}")
            if kalici:
                durdu = True
                break
            continue
        basarili += 1
        kopya = sahte_kopya = 0
        parti_baglami = list(baglam)           # E numaraları modele giden listeye göre
        for j, it in enumerate(batch):
            s = scores.get(j, {})
            d = s.get("dup_of")
            kalan = _dup_kayit(d, batch, parti_baglami) if d is not None and d != j else None
            if d is not None and d != j and not kopya_makul(it, kalan):
                sahte_kopya += 1               # alakasız başlık: kopya kararı yok sayılır
                kalan = None
            puan = _puan(s.get("relevance"))
            if puan is None and kalan is None:
                continue                       # model bu haberi atladı: beklemede kalır
            it.pop("filtre_bekliyor", None)
            it["relevance"] = puan
            if s.get("neden"):
                it["neden"] = str(s["neden"])[:160]
            _etiketle(it, s)
            if kalan is not None:
                kopya += 1
                it["_neden"] = "kopya"
                it["_dup_of_baslik"], it["_dup_of_id"] = kalan["title"], kalan["id"]
                yanki_ekle(kalan, it)
                if not kalan.get("filtre_bekliyor"):
                    yanki_kurali(kalan)
                continue
            yanki_kurali(it)                   # yankı eşiğini aşan gündem haberi 8'e çekilir
            if it["relevance"] >= THRESHOLD:
                baglam.append(it)
        if kopya or sahte_kopya:
            print(f"[llm] parti {i // BATCH + 1}: {kopya} kopya elendi, "
                  f"{sahte_kopya} kopya kararı benzerlik koruması yüzünden yok sayıldı")
    # karar en sonda verilir: sonraki kopyalar yankıyı eşiğe taşımış olabilir
    gecen = []
    for it in items:
        if it.get("filtre_bekliyor") or it.get("_neden") == "kopya":
            continue
        if it["relevance"] >= THRESHOLD:
            gecen.append(it)
        else:
            it["_neden"] = "esik"
    print(f"[llm] {len(items)} haberden {len(gecen)} tanesi geçti")
    return gecen, son_hata if durdu or (items and not basarili) else None
