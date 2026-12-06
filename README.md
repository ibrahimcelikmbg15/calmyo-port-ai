# 🍇 Çal MYO Port AI

Pamukkale Üniversitesi Çal Meslek Yüksekokulu'nun web sitesindeki sayfalar, haberler, etkinlikler,
PDF ve Word belgeleri üzerinden soruları yanıtlayan RAG tabanlı dijital asistan (Gene-A(L)İ ailesinden).

## Dosyalar

| Dosya | Görevi |
|---|---|
| `app.py` | Streamlit sohbet arayüzü |
| `tarayici.py` | Siteyi tarar (sayfa + haber + etkinlik + PDF + DOCX), menü tekrarlarını temizler, indeks üretir |
| `veri/` | Bilgi bankası ve vektör indeksi (tarayıcı oluşturur, GitHub'a eklenir) |
| `.github/workflows/haftalik_guncelle.yml` | Her pazartesi siteyi otomatik tarayıp `veri/`yi günceller |

## Kurulum (bir kez)

1. **API anahtarı:** [Google AI Studio](https://aistudio.google.com/apikey) → *Create API key* → **"Create API key in new project"**
   (Gene-A(L)İ ile kotası karışmasın diye ayrı proje).
2. **GitHub:** Bu klasörü yeni bir repoya yükleyin (ör. `calmyo-port-ai`).
3. **İlk bilgi bankası** — iki yoldan biri:
   - *Bilgisayardan (önerilen):* `pip install -r requirements.txt`, sonra
     `GEMINI_API_KEY=... python tarayici.py` (Windows: `set GEMINI_API_KEY=...`). Oluşan `veri/` klasörünü repoya yükleyin.
   - *Uygulamadan:* Yayına aldıktan sonra yan menü → 🔒 Yönetici → şifre → "Siteyi tara". Bittiğinde
     "veri/ klasörünü indir" ile zip'i alıp içindekileri repodaki `veri/` klasörüne yükleyin
     (Streamlit Cloud diski uyku modunda sıfırlanır; kalıcı olan GitHub'daki kopyadır).
4. **Streamlit Cloud:** share.streamlit.io → *New app* → repo, `app.py` → *Advanced settings → Secrets*:
   ```toml
   GEMINI_API_KEY = "..."
   ADMIN_SIFRE = "..."
   ```
5. **Haftalık otomatik güncelleme:** GitHub repo → *Settings → Secrets and variables → Actions* →
   `GEMINI_API_KEY` ekleyin. Actions sekmesinden "Haftalık bilgi bankası güncellemesi"ni bir kez elle
   çalıştırıp deneyin. Her güncelleme commit'i Streamlit'i kendiliğinden yeniler.

> Not: GitHub sunucuları yurt dışında. pau.edu.tr yurt dışı erişimi engellerse Actions taraması boş döner;
> o durumda taramayı bilgisayardan (adım 3) yapmak yeterli.

## Ayarlar

- Sohbet modeli varsayılan `gemini-3.5-flash-lite`; kapanırsa otomatik `gemini-3.8-flash`'a geçer.
  Secrets'a `SOHBET_MODELI = "..."` yazarak değiştirilebilir.
- Embedding: `gemini-embedding-001` (768 boyut). Model değişirse `veri/` yeniden oluşturulmalıdır.
- Tarama kapsamı `tarayici.py` başındaki `BASLANGIC_URLLERI`, `KAPSAM_YOL` ayarlarıyla değiştirilir.
- Taranmış (resim) PDF'lerden metin çıkmaz; tarayıcı bunları uyarı olarak listeler.

## Siteye ekleme

Streamlit adresi (ör. `https://calmyo-port-ai.streamlit.app`) okul sitesine menü bağlantısı veya
"🍇 Çal MYO Port AI'ya sor" butonu olarak eklenebilir.
