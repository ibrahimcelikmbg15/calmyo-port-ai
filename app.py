"""
Çal MYO Port AI — Pamukkale Üniversitesi Çal Meslek Yüksekokulu dijital asistanı
Streamlit uygulaması. Bilgi bankası `tarayici.py` ile oluşturulur (veri/ klasörü).
"""

from __future__ import annotations

import io
import json
import os
import re
import zipfile
from datetime import date

import numpy as np
import streamlit as st

import tarayici as tr

# ------------------------------------------------------------------ SAYFA ---
st.set_page_config(page_title="Çal MYO Port AI", page_icon="🍇", layout="centered")

st.markdown(
    """
    <style>
      .port-baslik {background: linear-gradient(90deg,#0b3d6e,#1f6fb2); color:#fff;
                    padding:18px 22px; border-radius:14px; margin-bottom:8px}
      .port-baslik h1 {color:#fff; font-size:1.7rem; margin:0}
      .port-baslik p  {color:#dbe9f7; margin:4px 0 0 0; font-size:.95rem}
      .kucuk-not {color:#888; font-size:.8rem}
    </style>
    <div class="port-baslik">
      <h1>🍇 Çal MYO Port AI</h1>
      <p>Pamukkale Üniversitesi Çal Meslek Yüksekokulu dijital bilgi ve rehberlik asistanı</p>
    </div>
    """,
    unsafe_allow_html=True,
)


def gizli(ad: str, varsayilan: str | None = None) -> str | None:
    """st.secrets yoksa (yerel çalışma) ortam değişkenine düşer, hata vermez."""
    try:
        if ad in st.secrets:
            return str(st.secrets[ad])
    except Exception:  # noqa: BLE001 — secrets.toml hiç yoksa
        pass
    return os.getenv(ad, varsayilan)


API_ANAHTARI = gizli("GEMINI_API_KEY")
ADMIN_SIFRE = gizli("ADMIN_SIFRE")
# Yeni projeler için Google'ın önerdiği hızlı/ucuz model; secrets'tan değiştirilebilir
SOHBET_MODELLERI = [m for m in [gizli("SOHBET_MODELI"), "gemini-3.5-flash-lite", "gemini-3.8-flash"] if m]

if not API_ANAHTARI:
    st.error("GEMINI_API_KEY bulunamadı. Streamlit Cloud → App settings → Secrets kısmına ekleyin.")
    st.stop()


@st.cache_resource
def istemci():
    from google import genai
    return genai.Client(api_key=API_ANAHTARI)


client = istemci()


# ------------------------------------------------------------ BİLGİ BANKASI ---
# GitHub'daki indeks veri/ klasöründe; yönetici panelinden yapılan tarama veri_panel/ klasörüne
# yazılır (git güncellemeleriyle çakışmasın diye). Hangisi daha yeniyse o kullanılır.
PANEL_KLASORU = "veri_panel"


def _guncelleme(klasor: str) -> str:
    try:
        with open(tr.yollar(klasor)[2], encoding="utf-8") as f:
            return json.load(f).get("bilgi", {}).get("guncelleme", "")
    except Exception:  # noqa: BLE001
        return ""


def etkin_klasor() -> str:
    return PANEL_KLASORU if _guncelleme(PANEL_KLASORU) > _guncelleme(tr.VERI_KLASORU) else tr.VERI_KLASORU


@st.cache_resource(show_spinner="Çal MYO bilgi bankası yükleniyor...")
def indeksi_yukle(klasor: str, _damga: str):
    _, indeks, parca = tr.yollar(klasor)
    if not (os.path.exists(indeks) and os.path.exists(parca)):
        return None, [], {}
    vektorler = np.load(indeks)["vektorler"].astype(np.float32)
    with open(parca, encoding="utf-8") as f:
        veri = json.load(f)
    return vektorler, veri["parcalar"], veri.get("bilgi", {})


_klasor = etkin_klasor()
vektorler, parcalar, indeks_bilgisi = indeksi_yukle(_klasor, _guncelleme(_klasor))

TR_KUCUK = str.maketrans("IİÇĞÖŞÜ", "ıiçğöşü")
DURAK = set("ve veya ile için gibi nasıl nedir neler nerede hangi kadar daha olan olarak "
            "bir bu şu çal myo okul okulun okulumuz mı mi mu mü var yok ben bana".split())


DURAK_KOK = {k[:5] for k in DURAK} | {"tane", "kaç", "nedi", "nelerd", "olan"}


def kelimeler(metin: str) -> set[str]:
    return {k for k in re.findall(r"\w+", metin.translate(TR_KUCUK).lower())
            if len(k) >= 4 and k not in DURAK}


# Öğrencilerin günlük dili ile sitedeki resmî dil arasında köprü (yalnızca aramada kullanılır)
ES_ANLAMLAR = {
    "hoca": "akademik personel öğretim elemanı kadro bölüm başkanı YÖKSİS profili",
    "öğretmen": "akademik personel öğretim elemanı YÖKSİS profili",
    "akademisyen": "akademik personel öğretim elemanı YÖKSİS profili",
    "personel": "personel YÖKSİS profili e-mail",
    "bölüm": "bölüm program",
    "müdür": "yüksekokul müdürü yönetim director manager",
    "sekreter": "yüksekokul sekreteri idari personel",
    "telefon": "iletişim telefon e-posta adres",
    "adres": "iletişim adres ulaşım",
    "yurt": "barınma olanakları yurt",
    "ders programı": "haftalık ders programı",
    "sınav": "sınav programı takvim",
    "burs": "burs başvuru",
}
TIP_KATKISI = {"sayfa": 0.03, "haber": 0.015, "etkinlik": 0.015}   # güncel site içeriği, eski belgelerin önüne


def arama_metni(soru: str) -> str:
    kucuk = soru.translate(TR_KUCUK).lower()
    ekler = [v for k, v in ES_ANLAMLAR.items() if k in kucuk]
    return soru + (" (" + " ".join(ekler) + ")" if ekler else "")


def _kokler(metin: str) -> list[str]:
    """Kaba Türkçe kök: kelimenin ilk 5 harfi (staj/stajı/stajın → staj, yönergesi → yöner)."""
    return [k[:5] for k in re.findall(r"\w+", metin.translate(TR_KUCUK).lower()) if len(k) >= 3]


@st.cache_resource
def bm25_indeksi(_damga: str):
    """Tüm parçalar için BM25 istatistikleri (bir kez hesaplanır)."""
    from collections import Counter
    belgeler = [Counter(_kokler(p["baslik"] + " " + p["metin"])) for p in parcalar]
    uzunluk = np.array([sum(c.values()) for c in belgeler], dtype=np.float32)
    df = Counter()
    for c in belgeler:
        df.update(c.keys())
    n = len(belgeler)
    idf = {k: float(np.log(1 + (n - v + 0.5) / (v + 0.5))) for k, v in df.items()}
    return belgeler, uzunluk, float(uzunluk.mean() or 1), idf


def kelime_puani(soru: str, damga: str, k1: float = 1.2, b: float = 0.75) -> np.ndarray:
    """BM25 puanı, 0-1 aralığına ölçeklenmiş."""
    belgeler, uzunluk, ort, idf = bm25_indeksi(damga)
    terimler = {k for k in _kokler(soru) if k not in DURAK_KOK}
    puan = np.zeros(len(belgeler), dtype=np.float32)
    for i, c in enumerate(belgeler):
        s = 0.0
        for t in terimler:
            tf = c.get(t)
            if tf:
                s += idf[t] * tf * (k1 + 1) / (tf + k1 * (1 - b + b * uzunluk[i] / ort))
        puan[i] = s
    return puan / puan.max() if puan.max() > 0 else puan


def ilgili_parcalar(soru: str, adet: int = 8) -> list[dict]:
    """Hibrit arama: anlamsal benzerlik + tüm parçalarda anahtar kelime + içerik türü katkısı."""
    genis = arama_metni(soru)
    sv = tr.gemini_gomucu(client, "RETRIEVAL_QUERY")([genis])[0]
    anlam = vektorler @ sv
    kelime = kelime_puani(genis, indeks_bilgisi.get("guncelleme", ""))
    tur = np.array([TIP_KATKISI.get(p["tip"], 0.0) for p in parcalar], dtype=np.float32)
    puan = anlam + 0.2 * kelime + tur
    secilen, url_sayaci = [], {}
    for i in np.argsort(puan)[::-1]:
        p = parcalar[i]
        if url_sayaci.get(p["url"], 0) >= 2:
            continue
        url_sayaci[p["url"]] = url_sayaci.get(p["url"], 0) + 1
        secilen.append({**p, "puan": float(puan[i])})
        if len(secilen) >= adet:
            break
    return secilen


SISTEM_TALIMATI = """Sen Pamukkale Üniversitesi Çal Meslek Yüksekokulu'nun (Çal MYO) yapay zekâ asistanı \
"Çal MYO Port AI"sın. Öğrencilere, adaylara, velilere ve personele yardım edersin.

Soruları iki türe ayır:

A) OKULA ÖZGÜ SORULAR — tarih, son başvuru, sınav, staj, ders, not, devam, kayıt, burs, ücret, \
yönetmelik/yönerge kuralı, kişi, iletişim, program, kontenjan, etkinlik, duyuru gibi Çal MYO'ya veya \
PAÜ'ye ait her bilgi:
1. YALNIZCA sana verilen KAYNAK metinlerine dayanarak cevap ver. Kaynaklarda olmayan tarih, şart, \
süre, isim veya rakamı asla uydurma, genel bilginle de tamamlama.
2. Bilgi kaynaklarda yoksa bunu açıkça söyle ve kişiyi okulun web sitesine \
(https://www.pau.edu.tr/calmyo) veya ilgili birime (Öğrenci İşleri, bölüm başkanlığı) yönlendir.
3. Tarihli bilgilerde bugünün tarihini dikkate al; geçmiş tarihli duyuruları "geçmiş duyuru" olarak belirt.

B) GENEL SORULAR — okula özgü olmayan, kavram veya alan bilgisi isteyen sorular (ör. "Dijital tarım \
nedir?", "Ön lisans mezunu ne iş yapar?", "Akıllı sera nasıl çalışır?", "Staj neden önemlidir?"):
4. Önce kaynaklara bak; ilgili bilgi varsa onu kullan.
5. Kaynaklarda yoksa cevabına "Bu konu okul sitemizde geçmiyor ama genel bilgi olarak şöyle \
açıklayabilirim:" diye başla ve kendi bilginle doğru, kısa bir cevap ver. Bu genel cevaba okula \
ait tarih, kural veya rakam ekleme.
6. Bir soruda iki tür birlikteyse (ör. "Dijital tarım nedir, bizde bu program var mı?") okula ait \
kısmı yalnızca kaynaklardan, genel kısmı genel bilgiyle cevapla ve hangisinin hangisi olduğunu belli et.

Kaynakların kullanımı:
- Kaynak başlığında [SİTE SAYFASI], [HABER/DUYURU] veya [BELGE] etiketi vardır. Bilgiler çelişirse GÜNCEL \
site sayfasını esas al; rapor, tutanak, öz değerlendirme gibi belgeler geçmiş yıllara ait olabilir. Bir \
belgeden bilgi veriyorsan belgenin yılını belirt (ör. "2023 faaliyet raporuna göre").
- "Kaç tane", "kimler", "listele" gibi sorularda ilgili TÜM kaynakları birleştir (ör. her bölümün kadro \
sayfasındaki kişileri ayrı ayrı say ve topla); sayıyı tek bir eski belgeden alma.
- Cevaba HER ZAMAN güncel site sayfalarından çıkan sonuçla başla ve sayma sorularında toplamı açıkça \
yaz (ör. "Sitemizdeki bölüm sayfalarına göre toplam 11 öğretim elemanı var: ..."). Eski bir belgedeki \
farklı sayıyı ancak en sonda, yılıyla birlikte kısa bir not olarak ver.

Her durumda:
7. Açık, nazik ve kısa Türkçe kullan; gerekirse madde işaretleri kullan. Soru İngilizce ise İngilizce cevap ver.
8. Cevabın sonuna kaynak listesi yazma; kaynaklar arayüzde ayrıca gösteriliyor.
9. Siyaset, din, kişiler hakkında yorum gibi okulun resmî asistanına yakışmayan konulara girme; \
kibarca okul ve eğitim konularına yönlendir.
"""


ETIKET = {"sayfa": "SİTE SAYFASI", "haber": "HABER/DUYURU", "etkinlik": "HABER/DUYURU"}


def cevap_akisi(soru: str, kaynaklar: list[dict], gecmis: list[dict]):
    from google.genai import types

    baglam = "\n\n".join(
        f"[KAYNAK {n}] [{ETIKET.get(k['tip'], 'BELGE')}] {k['baslik']} ({k['url']})\n{k['metin']}"
        for n, k in enumerate(kaynaklar, 1)
    )
    onceki = "\n".join(f"{'Kullanıcı' if m['role'] == 'user' else 'Asistan'}: {m['content'][:600]}"
                       for m in gecmis[-4:])
    istem = (f"Bugünün tarihi: {date.today():%d.%m.%Y}\n\n"
             f"Önceki konuşma:\n{onceki or '(yok)'}\n\n"
             f"KAYNAKLAR:\n{baglam}\n\nSoru: {soru}")
    ayar = types.GenerateContentConfig(system_instruction=SISTEM_TALIMATI, temperature=0.2)

    son_hata = None
    for model in SOHBET_MODELLERI:          # Model kullanımdan kalkarsa sıradakine geç
        try:
            for parca in client.models.generate_content_stream(model=model, contents=istem, config=ayar):
                if parca.text:
                    yield parca.text
            return
        except Exception as e:  # noqa: BLE001
            son_hata = e
    yield f"\n\n⚠️ Şu anda yanıt üretilemedi. Lütfen biraz sonra tekrar deneyin. ({son_hata})"


# ------------------------------------------------------------------ YAN MENÜ ---
ORNEK_SORULAR = [
    "Okulumuzda hangi programlar var?",
    "Staj ile ilgili belgeler ve kurallar neler?",
    "Son duyurular neler?",
    "Okula nasıl ulaşırım, iletişim bilgileri neler?",
]

with st.sidebar:
    st.subheader("Neler sorabilirsin?")
    st.write("Programlar, duyurular, haberler, etkinlikler, staj ve yönetmelik belgeleri.")
    for s in ORNEK_SORULAR:
        if st.button(s, use_container_width=True):
            st.session_state.bekleyen_soru = s
    st.divider()
    if indeks_bilgisi:
        st.caption(f"📚 Bilgi bankası: {indeks_bilgisi.get('kayit', '?')} sayfa/belge · "
                   f"son güncelleme {indeks_bilgisi.get('guncelleme', '?')[:10]}")
    if st.button("🧹 Sohbeti temizle", use_container_width=True):
        st.session_state.mesajlar = []
        st.rerun()

    with st.expander("🔒 Yönetici"):
        if not ADMIN_SIFRE:
            st.caption("Yönetici paneli için Secrets'a ADMIN_SIFRE ekleyin.")
        elif st.text_input("Şifre", type="password") == ADMIN_SIFRE:
            max_sayfa = st.slider("En fazla sayfa", 20, 1200, 900, step=20)
            if st.button("🔄 Siteyi tara ve bilgi bankasını güncelle", use_container_width=True):
                with st.status("Çal MYO sitesi taranıyor...", expanded=True) as durum:
                    satir = st.empty()
                    bilgi = tr.tam_guncelleme(client, max_sayfa=max_sayfa, bildir=lambda m: satir.write(m),
                                              klasor=PANEL_KLASORU)
                    durum.update(label=f"Tamamlandı: {bilgi['kayit']} kayıt, {bilgi['parca']} parça",
                                 state="complete")
                st.cache_resource.clear()
                st.success("Güncellendi. Kalıcı olması için aşağıdaki dosyayı GitHub'daki veri/ klasörüne yükleyin.")
            if os.path.exists(tr.yollar(PANEL_KLASORU)[1]):
                tampon = io.BytesIO()
                with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
                    for yol in tr.yollar(PANEL_KLASORU):
                        if os.path.exists(yol):   # zip içinde veri/ adıyla: repoya doğrudan konabilir
                            z.write(yol, arcname=os.path.join(tr.VERI_KLASORU, os.path.basename(yol)))
                st.download_button("⬇️ veri/ klasörünü indir (zip)", tampon.getvalue(),
                                   "calmyo_veri.zip", use_container_width=True)

# ------------------------------------------------------------------- SOHBET ---
if vektorler is None or not parcalar:
    st.info("Bilgi bankası henüz oluşturulmamış. Yönetici panelinden siteyi tarayın "
            "veya `python tarayici.py` çalıştırıp `veri/` klasörünü depoya ekleyin.")
    st.stop()

if "mesajlar" not in st.session_state:
    st.session_state.mesajlar = []

if not st.session_state.mesajlar:
    with st.chat_message("assistant", avatar="🍇"):
        st.markdown("Merhaba! Ben **Çal MYO Port AI**. Okulumuzun programları, duyuruları, "
                    "haberleri, staj ve yönetmelik belgeleri hakkında sorularını yanıtlayabilirim.")


def kaynaklari_goster(kaynaklar: list[dict]):
    gorulen = []
    for k in kaynaklar:
        if k["url"] not in [g["url"] for g in gorulen]:
            gorulen.append(k)
    with st.expander(f"📎 Kaynaklar ({len(gorulen)})"):
        for k in gorulen:
            simge = {"pdf": "📄", "word": "📝", "haber": "📰", "etkinlik": "📅"}.get(k["tip"], "🔗")
            st.markdown(f"{simge} [{k['baslik']}]({k['url']})")


for m in st.session_state.mesajlar:
    with st.chat_message(m["role"], avatar="🍇" if m["role"] == "assistant" else None):
        st.markdown(m["content"])
        for foto in m.get("fotolar", []):
            st.image(foto, width=380)
        if m.get("kaynaklar"):
            kaynaklari_goster(m["kaynaklar"])

soru = st.chat_input("Sorunu yaz... (ör. Staj defteri ne zaman teslim edilir?)")
soru = soru or st.session_state.pop("bekleyen_soru", None)

if soru:
    gecmis = list(st.session_state.mesajlar)
    st.session_state.mesajlar.append({"role": "user", "content": soru})
    with st.chat_message("user"):
        st.markdown(soru)

    with st.chat_message("assistant", avatar="🍇"):
        try:
            with st.spinner("Okul sayfaları ve belgeler taranıyor..."):
                # Takip sorularında ("peki son tarihi ne?") önceki soruyu da aramaya kat
                arama = soru if not gecmis else f"{gecmis[-2]['content'] if len(gecmis) >= 2 else ''} {soru}"
                kaynaklar = ilgili_parcalar(arama)
            yanit = st.write_stream(cevap_akisi(soru, kaynaklar, gecmis))
        except Exception as e:  # noqa: BLE001
            kaynaklar, yanit = [], f"⚠️ Bir hata oluştu, lütfen tekrar deneyin. ({e})"
            st.markdown(yanit)

        # Haber/etkinlik sorularında ilgili fotoğrafları göster
        fotolar = []
        if any(k in soru.lower() for k in ("haber", "etkinlik", "foto", "resim", "tören", "gezi", "seminer")):
            for k in kaynaklar[:3]:
                for f in k.get("fotolar", []):
                    if f not in fotolar and len(fotolar) < 2:
                        fotolar.append(f)
        for f in fotolar:
            st.image(f, width=380)
        if kaynaklar:
            kaynaklari_goster(kaynaklar)

    st.session_state.mesajlar.append({"role": "assistant", "content": yanit,
                                      "fotolar": fotolar, "kaynaklar": kaynaklar})

st.markdown('<p class="kucuk-not">Çal MYO Port AI yapay zekâ ile yanıt verir ve hata yapabilir. '
            'Resmî bilgiler için <a href="https://www.pau.edu.tr/calmyo" target="_blank">okul web sitesini</a> '
            'esas alın.</p>', unsafe_allow_html=True)
