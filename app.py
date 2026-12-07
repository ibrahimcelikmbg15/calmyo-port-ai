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
st.set_page_config(page_title="Çal MYO Port AI", page_icon=":material/school:", layout="centered")

TASARIM = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');
.stApp, p, li, h1, h2, h3, a, label, textarea, input, button,
.hero, .yan-kart, .yan-baslik, .cip, .kucuk-not {font-family:'Plus Jakarta Sans',system-ui,sans-serif !important}
#MainMenu, footer, [data-testid="stToolbar"] {visibility:hidden}
[data-testid="stHeader"] {background:transparent}
[data-testid="stBottom"], [data-testid="stBottom"] > div, [data-testid="stBottomBlockContainer"] {background:transparent !important}
[data-testid="stAppViewContainer"] {
  background:
    radial-gradient(900px 420px at 0% -10%, rgba(31,111,178,.16), transparent 60%),
    radial-gradient(700px 380px at 110% 0%, rgba(24,179,199,.14), transparent 60%),
    #f6f8fc;
}
.block-container {padding-top:2.2rem; max-width:820px}

/* ---------- Karşılama alanı ---------- */
.hero {position:relative; overflow:hidden; border-radius:24px; padding:30px 30px 26px;
  background:linear-gradient(135deg,#0a2350 0%,#123f86 45%,#1679b8 80%,#18b3c7 100%);
  color:#fff; box-shadow:0 24px 60px -28px rgba(10,35,80,.65); margin-bottom:18px}
.hero::before {content:""; position:absolute; inset:0;
  background-image:linear-gradient(rgba(255,255,255,.07) 1px,transparent 1px),
                   linear-gradient(90deg,rgba(255,255,255,.07) 1px,transparent 1px);
  background-size:28px 28px;
  -webkit-mask-image:linear-gradient(180deg,#000 10%,transparent 95%);
  mask-image:linear-gradient(180deg,#000 10%,transparent 95%)}
.hero::after {content:""; position:absolute; width:260px; height:260px; right:-70px; top:-90px;
  border-radius:50%; background:radial-gradient(circle,rgba(255,255,255,.28),transparent 65%)}
.hero > * {position:relative; z-index:1}
.ust-satir {display:flex; align-items:center; gap:14px}
.rozet {width:52px; height:52px; border-radius:16px; display:grid; place-items:center;
  font-weight:800; font-size:1.05rem; letter-spacing:.5px; color:#0a2350;
  background:linear-gradient(135deg,#ffffff,#cfeaf7); box-shadow:0 8px 20px -8px rgba(0,0,0,.45)}
.hero h1 {color:#fff !important; font-size:1.9rem; font-weight:800; margin:0; padding:0; line-height:1.1; letter-spacing:-.5px}
.hero .alt {color:#cfe3f7; font-size:.92rem; margin-top:4px; font-weight:500}
.hero .aciklama {color:#eaf3fc; font-size:.98rem; line-height:1.6; margin:18px 0 16px; max-width:640px}
.cipler {display:flex; flex-wrap:wrap; gap:8px}
.cip {display:inline-flex; align-items:center; gap:6px; padding:6px 12px; border-radius:999px;
  font-size:.8rem; font-weight:600; color:#fff; background:rgba(255,255,255,.14);
  border:1px solid rgba(255,255,255,.22); backdrop-filter:blur(6px)}
.cip b {color:#9ff3ff}
.nokta {width:7px; height:7px; border-radius:50%; background:#5df2a5; box-shadow:0 0 0 4px rgba(93,242,165,.25)}

/* ---------- Sohbet ---------- */
[data-testid="stChatMessage"] {background:#fff; border:1px solid #e6ebf3; border-radius:18px;
  padding:14px 16px; box-shadow:0 6px 20px -14px rgba(16,40,90,.35); margin-bottom:10px}
[data-testid="stChatMessageAvatarCustom"] {background:linear-gradient(135deg,#123f86,#18b3c7) !important;
  border:none !important; border-radius:12px !important; width:2.1rem; height:2.1rem}
[data-testid="stChatMessageAvatarCustom"] span {color:#fff !important}
[data-testid="stChatMessage"]:has(.kullanici) {background:linear-gradient(135deg,#eef5ff,#e6fafc);
  border-color:#d3e5fa; width:88%; margin-left:auto}
[data-testid="stChatMessage"] [data-testid="stElementContainer"]:has(.kullanici) {display:none}
[data-testid="stChatMessage"]:has(.kullanici) [data-testid="stChatMessageAvatarCustom"] {background:#0a2350 !important}
.kullanici {display:none}
[data-testid="stExpander"] details {border-radius:12px; border-color:#e3e9f2}
[data-testid="stExpander"] summary {font-size:.85rem}
[data-testid="stChatInput"] > div {border-radius:18px !important; border:1.5px solid #c9d8ee !important;
  box-shadow:0 10px 30px -18px rgba(18,63,134,.55)}
[data-testid="stChatInput"] > div:focus-within {border-color:#1679b8 !important}

/* ---------- Yan menü ---------- */
[data-testid="stSidebar"] {background:linear-gradient(180deg,#0a2350,#0f3470)}
[data-testid="stSidebar"] p, [data-testid="stSidebar"] span, [data-testid="stSidebar"] label,
[data-testid="stSidebar"] summary {color:#dfeaf8}
[data-testid="stSidebar"] .stButton button {background:rgba(255,255,255,.08); border:1px solid rgba(255,255,255,.18);
  border-radius:12px; color:#fff}
[data-testid="stSidebar"] .stButton button:hover {background:rgba(255,255,255,.16); border-color:#9ff3ff}
[data-testid="stSidebar"] input {color:#0a2350 !important}
.yan-baslik {font-weight:800; font-size:1.05rem; color:#fff !important; margin-bottom:8px}
.yan-kart {background:rgba(255,255,255,.07); border:1px solid rgba(255,255,255,.14); border-radius:14px;
  padding:12px 14px; font-size:.85rem; line-height:1.55; margin-bottom:12px; color:#dfeaf8}
.yan-kart b {color:#9ff3ff}
.kucuk-not {color:#7a869a; font-size:.78rem; text-align:center; margin-top:14px}
.kucuk-not a {color:#1679b8}
</style>
"""
st.markdown(TASARIM, unsafe_allow_html=True)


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
    from google.genai import types
    # Zaman sınırı ve sınırlı tekrar: kota dolduğunda uygulama kilitlenmesin
    return genai.Client(api_key=API_ANAHTARI, http_options=types.HttpOptions(
        timeout=30_000, retry_options=types.HttpRetryOptions(attempts=2, max_delay=4)))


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


@st.cache_data(max_entries=1000, show_spinner=False)
def _soru_vektoru(metin: str) -> np.ndarray:
    return tr.gemini_gomucu(client, "RETRIEVAL_QUERY")([metin])[0]


def soru_vektoru(metin: str) -> np.ndarray | None:
    try:
        return _soru_vektoru(metin)
    except Exception:  # noqa: BLE001 — kota/zaman aşımı: anlamsal arama atlanır
        return None


def ilgili_parcalar(soru: str, adet: int = 8) -> list[dict]:
    """Hibrit arama: anlamsal benzerlik + tüm parçalarda anahtar kelime + içerik türü katkısı."""
    genis = arama_metni(soru)
    sv = soru_vektoru(genis)
    # Kota dolduysa ya da servis yanıt vermiyorsa yalnızca anahtar kelime (BM25) araması kullanılır
    anlam = vektorler @ sv if sv is not None else np.zeros(len(parcalar), dtype=np.float32)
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
    if son_hata and ("429" in str(son_hata) or "RESOURCE_EXHAUSTED" in str(son_hata)):
        yield ("\n\nŞu anda yapay zekâ servisinin kullanım sınırına ulaşıldı. "
               "Lütfen birkaç dakika sonra tekrar deneyin.")
    else:
        yield "\n\nŞu anda yanıt üretilemedi. Lütfen biraz sonra tekrar deneyin."


# ------------------------------------------------------------------ YAN MENÜ ---
KAYIT_SAYISI = indeks_bilgisi.get("kayit", 0) if indeks_bilgisi else 0
SON_GUNCELLEME = (indeks_bilgisi.get("guncelleme", "") if indeks_bilgisi else "")[:10]
if SON_GUNCELLEME.count("-") == 2:
    _y, _a, _g = SON_GUNCELLEME.split("-")
    SON_GUNCELLEME = f"{_g}.{_a}.{_y}"

with st.sidebar:
    st.markdown('<div class="yan-baslik">Port AI hakkında</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="yan-kart">Çal MYO Port AI, okulumuzun web sitesindeki sayfaları, haberleri, '
        'etkinlikleri ve indirilebilir belgeleri okuyarak sorularını yanıtlar. Her cevabın altında '
        'kullandığı kaynakları görebilirsin.</div>'
        f'<div class="yan-kart"><b>{KAYIT_SAYISI}</b> sayfa ve belge<br>'
        f'Son güncelleme: <b>{SON_GUNCELLEME or "-"}</b><br>Her pazartesi otomatik güncellenir.</div>',
        unsafe_allow_html=True)
    if st.button("Sohbeti temizle", icon=":material/refresh:", use_container_width=True):
        st.session_state.mesajlar = []
        st.rerun()

    with st.expander("Yönetici", icon=":material/lock:"):
        if not ADMIN_SIFRE:
            st.caption("Yönetici paneli için Secrets'a ADMIN_SIFRE ekleyin.")
        elif st.text_input("Şifre", type="password") == ADMIN_SIFRE:
            max_sayfa = st.slider("En fazla sayfa", 20, 1200, 900, step=20)
            if st.button("Siteyi tara ve bilgi bankasını güncelle", use_container_width=True):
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
                st.download_button("veri/ klasörünü indir (zip)", tampon.getvalue(),
                                   "calmyo_veri.zip", use_container_width=True)

# ------------------------------------------------------------------- SOHBET ---
if vektorler is None or not parcalar:
    st.info("Bilgi bankası henüz oluşturulmamış. Yönetici panelinden siteyi tarayın "
            "veya `python tarayici.py` çalıştırıp `veri/` klasörünü depoya ekleyin.")
    st.stop()

if "mesajlar" not in st.session_state:
    st.session_state.mesajlar = []

st.markdown(f"""
<div class="hero">
  <div class="ust-satir">
    <div class="rozet">ÇM</div>
    <div><h1>Çal MYO Port AI</h1>
    <div class="alt">Pamukkale Üniversitesi · Çal Meslek Yüksekokulu</div></div>
  </div>
  <div class="aciklama">Okulumuzun yapay zekâ destekli bilgi asistanı. Programlar, akademik kadro,
  duyurular, sınav programları, staj, formlar ve dilekçeler hakkında merak ettiğini yaz; cevabı okulun
  kendi sayfalarından bulup kaynağıyla birlikte getirsin.</div>
  <div class="cipler">
    <span class="cip"><span class="nokta"></span>Çevrimiçi</span>
    <span class="cip"><b>{KAYIT_SAYISI}</b> sayfa ve belge</span>
    <span class="cip">Kaynak gösterir</span>
    <span class="cip">Haftalık güncellenir</span>
  </div>
</div>
""", unsafe_allow_html=True)

AVATAR = {"assistant": ":material/school:", "user": ":material/person:"}


def kaynaklari_goster(kaynaklar: list[dict]):
    gorulen = []
    for k in kaynaklar:
        if k["url"] not in [g["url"] for g in gorulen]:
            gorulen.append(k)
    with st.expander(f"Kaynaklar ({len(gorulen)})", icon=":material/link:"):
        for k in gorulen:
            simge = {"pdf": ":material/picture_as_pdf:", "word": ":material/description:",
                     "haber": ":material/newspaper:", "etkinlik": ":material/event:"}.get(
                         k["tip"], ":material/language:")
            st.markdown(f"{simge} [{k['baslik']}]({k['url']})")


for m in st.session_state.mesajlar:
    with st.chat_message(m["role"], avatar=AVATAR[m["role"]]):
        if m["role"] == "user":
            st.markdown('<span class="kullanici"></span>', unsafe_allow_html=True)
        st.markdown(m["content"])
        for foto in m.get("fotolar", []):
            st.image(foto, width=380)
        if m.get("kaynaklar"):
            kaynaklari_goster(m["kaynaklar"])

soru = st.chat_input("Bir soru yaz… örneğin: Staj defteri ne zaman teslim edilir?")

if soru:
    gecmis = list(st.session_state.mesajlar)
    st.session_state.mesajlar.append({"role": "user", "content": soru})
    with st.chat_message("user", avatar=AVATAR["user"]):
        st.markdown('<span class="kullanici"></span>', unsafe_allow_html=True)
        st.markdown(soru)

    with st.chat_message("assistant", avatar=AVATAR["assistant"]):
        try:
            with st.spinner("Okulun sayfaları ve belgeleri inceleniyor…"):
                # Takip sorularında ("peki son tarihi ne?") önceki soruyu da aramaya kat
                arama = soru if not gecmis else f"{gecmis[-2]['content'] if len(gecmis) >= 2 else ''} {soru}"
                kaynaklar = ilgili_parcalar(arama)
            yanit = st.write_stream(cevap_akisi(soru, kaynaklar, gecmis))
        except Exception as e:  # noqa: BLE001
            kaynaklar, yanit = [], "Bir sorun oluştu, lütfen biraz sonra tekrar deneyin."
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

st.markdown('<p class="kucuk-not">Port AI yapay zekâ ile yanıt verir ve hata yapabilir. '
            'Resmî bilgiler için <a href="https://www.pau.edu.tr/calmyo" target="_blank">okul web sitesini</a> '
            'esas alın.</p>', unsafe_allow_html=True)
