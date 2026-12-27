# Perplexity Radarı

Perplexity Search API ile haber tarar, sonuçları haber-radar'ın LLM filtresinden geçirir ve
eşiği geçenleri tek sayfada listeler. Tarama yalnızca elle başlatılır; zamanlama ve e-posta yoktur.

Sayfa: https://umutmertun94-star.github.io/perplexity-radar/

## Kurulum

1. Settings > Secrets and variables > Actions > Secrets: `PERPLEXITY_API_KEY` ve `ANTHROPIC_API_KEY`.
2. Settings > Pages: Deploy from a branch, `main`, `/docs`.
3. İsteğe bağlı: aynı ekranın Variables sekmesinde `ANTHROPIC_MODEL`. Boşsa
   `claude-haiku-4-5-20251001` kullanılır. Yanıt üst sınırı 4000 token'dır; düşünme adımı
   olan yeni modellerde bu sınır yetmeyebilir, değiştirirseniz ilk koşunun özetine bakın.

## Taramayı başlatma

Sayfadaki "Taramayı başlat" bağlantısı ya da Actions > Perplexity taraması > Run workflow.
Dönem olarak `day`, `week` (varsayılan) ya da `month` seçilir. Koşu bitince özet tablosu
Actions sayfasında görünür, liste birkaç dakika içinde güncellenir.

Koşu kırmızı biterse:

- **LLM filtresi çalışmadı:** kredi, anahtar, kota ya da model hatası. Bulunan haberler
  yayımlanmaz, `filtre_bekliyor` işaretiyle saklanır ve sonraki koşuda puanlanır.
- **Perplexity isteklerinin tamamı başarısız:** anahtarı ve krediyi kontrol edin.
- **Anahtar tanımlı değil:** hiçbir ücretli istek atılmamıştır.

## Sorgu ekleme

`sources.yaml` içindeki `sorgular` listesine bir satır ekleyin:

```yaml
- {q: "central bank cloud outage", kategori: genel-bt}
- {q: "BDDK bulut düzenlemesi", kategori: turkiye, ulke: TR}
- {q: "artificial intelligence", kategori: merkez-bankaciligi, alanlar: [ecb.europa.eu]}
```

Kategoriler `radar/core.py` içindeki `CATEGORY_LABELS` anahtarlarıdır. Tarihi olmayan sonuçların
kabul edildiği kurumlar `sources.yaml` içindeki `resmi_alanlar` listesindedir. `tests/test_sorgular.py`
sorgu sayısını 25 olarak denetler, listeyi değiştirince oradaki sayıyı da güncelleyin.

## Maliyet (tahmini, koşu başına)

| Kalem | Tutar |
|---|---|
| Perplexity, 25 istek x 0,005 USD | 0,125 USD |
| LLM filtresi | en fazla yaklaşık 0,45 USD |

Rakamlar ilk gerçek koşudan önceki tahmindir. Her koşunun tahmini maliyeti koşu özetinde
ve `data/kosu-ozeti.json` dosyasında yazar.

## Nasıl çalışır

- `radar/perplexity.py`: arama, adres tekilleştirme, tarih süzgeci. Dönemden eski haber atılır.
  Tarihsiz sonuç yalnızca resmî kurum adresindeyse kalır ve "tarih belirsiz" etiketi alır.
- `radar/core.py`: depo, kopya ve yankı takibi, LLM filtresi (eşik 6, parti boyu 20).
- `radar/sayfa.py`: `docs/index.html` ve `docs/news.json`.
- `data/items.json`: geçen ve filtre bekleyen haberler. `data/elenenler.json`: elenenler;
  yeniden puanlanmazlar, yalnızca yankı eşiğini yeni aşarlarsa bir kez daha denenirler.
- `data/ornek-secimler.md`: filtreye verilen seçim örnekleri, kod değiştirmeden güncellenir.

## Testler

```
pip install -r requirements.txt pytest
python -m pytest
```

Testler sahte API yanıtlarıyla çalışır, ücretli istek atmaz.
