"""
Çal MYO Port AI — Site tarayıcı ve indeksleyici
------------------------------------------------
pau.edu.tr/calmyo altındaki sayfaları, haberleri, etkinlikleri ve bu sayfalardan
bağlantı verilen PDF / Word (.docx) belgelerini okur; tekrar eden menü/altbilgi
metinlerini ayıklar; metni parçalara bölüp Gemini embedding modeliyle vektöre
çevirir ve `veri/` klasörüne kaydeder.

Kullanım (yerel bilgisayarda veya GitHub Actions'ta):
    export GEMINI_API_KEY=...
    python tarayici.py                # tam tarama + indeks
    python tarayici.py --max-sayfa 50 # hızlı deneme

Aynı fonksiyonlar app.py içindeki "Yönetici" panelinden de çağrılır.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import time
from collections import Counter, deque
from datetime import datetime, timezone
from typing import Callable
from urllib.parse import urljoin, urlparse, urlunparse
from urllib.robotparser import RobotFileParser

import numpy as np
import requests
from bs4 import BeautifulSoup

# ---------------------------------------------------------------- AYARLAR ---
BASLANGIC_URLLERI = [
    "https://www.pau.edu.tr/calmyo/tr",
    "https://www.pau.edu.tr/calmyo/tr/haberler",
    "https://www.pau.edu.tr/calmyo/tr/etkinlikTakvimi",
]
KAPSAM_ALAN = "www.pau.edu.tr"          # Sayfalar yalnızca bu alan adında...
KAPSAM_YOL = "/calmyo"                  # ...ve bu yol altında taranır
BELGE_ALANI = "pau.edu.tr"              # PDF/Word: *.pau.edu.tr (cdn dahil) kabul
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; CalMYO-Port-AI/1.0; +https://www.pau.edu.tr/calmyo)"}
BEKLEME = 0.5                           # İstekler arası saniye (sunucuyu yormamak için)
MAX_BELGE_MB = 25

FOTO_UZANTILARI = (".jpg", ".jpeg", ".png", ".webp")
ATLA_UZANTILAR = FOTO_UZANTILARI + (".gif", ".svg", ".zip", ".rar", ".mp4", ".mp3",
                                    ".xls", ".xlsx", ".ppt", ".pptx", ".doc")
GURULTU_ANAHTARLARI = ("menu", "menü", "footer", "header", "breadcrumb", "sidebar",
                       "navbar", "cookie", "social", "sosyal", "share")

VERI_KLASORU = "veri"
BILGI_BANKASI = os.path.join(VERI_KLASORU, "calmyo_bilgi_bankasi.json")
INDEKS_DOSYASI = os.path.join(VERI_KLASORU, "calmyo_indeks.npz")
PARCA_DOSYASI = os.path.join(VERI_KLASORU, "calmyo_parcalar.json")

EMBED_MODELI = os.getenv("EMBED_MODELI", "gemini-embedding-001")
EMBED_BOYUT = 768                        # 3072 yerine 768: dosya 4 kat küçük, kalite neredeyse aynı
EMBED_GRUP = 45                          # Tek istekte gönderilen parça sayısı
EMBED_DAKIKA_LIMITI = 90                 # Ücretsiz katman: dakikada 100 parça sınırı (pay bırakıldı)

Bildir = Callable[[str], None]


# ------------------------------------------------------------- YARDIMCILAR ---
def url_normallestir(url: str) -> str:
    """#çapa, sondaki / ve http/https farkını kaldırır."""
    p = urlparse(url.strip())
    p = p._replace(scheme="https", fragment="", path=p.path.rstrip("/") or "/")
    return urlunparse(p)


def sayfa_kapsamda_mi(url: str) -> bool:
    p = urlparse(url)
    if p.netloc.lower() != KAPSAM_ALAN:
        return False
    yol = p.path.lower()
    if not (yol == KAPSAM_YOL or yol.startswith(KAPSAM_YOL + "/")):
        return False
    return not yol.endswith(ATLA_UZANTILAR + (".pdf", ".docx"))


# Haber/etkinlik listeleri sayfada JavaScript ile (kaydırdıkça) yüklenir; ham HTML'de yoktur.
# Bu yüzden tam liste PAÜ'nün kendi servisinden çekilir. pWebsite=11 → Çal MYO.
LISTE_SERVISI = "https://www.pau.edu.tr/webService/SearchService.asmx/GetPostList"
WEBSITE_ID = "11"
LISTE_TURLERI = {"1": "haber", "2": "etkinlikTakvimi"}   # pPostType → URL yolu
DILLER = {"1": "tr", "2": "en"}                            # pLangId → URL dili

KISA_LINK_ALANI = "d.pau.edu.tr"         # Bukalemun CMS ekli dosyaları d.pau.edu.tr/xxxx kısa linkiyle verir


def belge_mi(url: str) -> str | None:
    """'pdf', 'word', 'bilinmiyor' (kısa link: türü içerikten anlaşılır) veya None."""
    p = urlparse(url)
    alan = p.netloc.lower()
    if not alan.endswith(BELGE_ALANI):
        return None
    yol = p.path.lower()
    if yol.endswith(".pdf"):
        return "pdf"
    if yol.endswith(".docx"):
        return "word"
    if alan == KISA_LINK_ALANI and len(yol) > 1:
        return "bilinmiyor"
    return None


def icerik_turu(icerik: bytes) -> str | None:
    """Dosya imzasına (magic bytes) bakarak PDF / DOCX ayırt eder."""
    if icerik[:5] == b"%PDF-":
        return "pdf"
    if icerik[:2] == b"PK" and b"word/" in icerik[:4000]:
        return "word"
    if icerik[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":   # eski Word .doc (OLE)
        return "doc"
    return None


def dosya_adi(url: str) -> str:
    from urllib.parse import unquote
    return unquote(urlparse(url).path.split("/")[-1]) or url


def robots_yukle(oturum: requests.Session) -> RobotFileParser | None:
    rp = RobotFileParser()
    try:
        r = oturum.get(f"https://{KAPSAM_ALAN}/robots.txt", timeout=10)
        if r.status_code == 200:
            rp.parse(r.text.splitlines())
            return rp
    except requests.RequestException:
        pass
    return None


# ------------------------------------------------------------ İÇERİK OKUMA ---
def html_metni(soup: BeautifulSoup) -> str:
    """Script/menü/altbilgi gibi gürültüyü atıp satır satır metin döndürür.
    PAÜ (Bukalemun/ASP.NET) sayfalarında asıl içerik <main> içindedir; bütün sayfa ise
    tek bir <form id="aspnetForm"> içinde durduğu için <form> etiketi ASLA silinmez."""
    kok = soup.find("main") or soup.body or soup
    for etiket in kok(["script", "style", "noscript", "nav", "footer", "header",
                       "iframe", "svg", "button", "select", "input"]):
        etiket.decompose()
    soup = kok
    for el in soup.find_all(True):
        if el.attrs is None:            # üst öğesi silinmiş alt öğeler
            continue
        kimlik = " ".join([el.get("id") or ""] + list(el.get("class") or [])).lower()
        if kimlik and any(k in kimlik for k in GURULTU_ANAHTARLARI):
            el.decompose()
    satirlar = []
    for satir in soup.get_text(separator="\n").splitlines():
        satir = " ".join(satir.split())
        if satir:
            satirlar.append(satir)
    return "\n".join(satirlar)


def pdf_oku(icerik: bytes) -> str:
    from pypdf import PdfReader
    okuyucu = PdfReader(io.BytesIO(icerik))
    return "\n".join((s.extract_text() or "") for s in okuyucu.pages)


def word_oku(icerik: bytes) -> str:
    from docx import Document
    belge = Document(io.BytesIO(icerik))
    satirlar = [p.text for p in belge.paragraphs if p.text.strip()]
    for tablo in belge.tables:
        for satir in tablo.rows:
            satirlar.append(" | ".join(h.text.strip() for h in satir.cells))
    return "\n".join(satirlar)


def doc_oku(icerik: bytes) -> str:
    """Eski .doc dosyalarını 'antiword' ile okur (Streamlit Cloud: packages.txt,
    GitHub Actions: apt-get). Araç yoksa boş döner; belge yine adıyla indekslenir."""
    import shutil
    import subprocess
    import tempfile
    if not shutil.which("antiword"):
        return ""
    with tempfile.NamedTemporaryFile(suffix=".doc", delete=False) as f:
        f.write(icerik)
        yol = f.name
    try:
        return subprocess.run(["antiword", "-w", "0", yol], capture_output=True, timeout=60,
                              text=True, encoding="utf-8", errors="ignore").stdout
    except Exception:  # noqa: BLE001
        return ""
    finally:
        os.remove(yol)


def kayit_tipi(url: str) -> str:
    yol = urlparse(url).path.lower()
    if "/haber" in yol or "duyuru" in yol:
        return "haber"
    if "etkinlik" in yol:
        return "etkinlik"
    return "sayfa"


# ------------------------------------------------------------------ TARAMA ---
def servisten_haber_linkleri(oturum: requests.Session, bildir: Bildir = print,
                             max_liste_sayfasi: int = 40) -> list[str]:
    """Tüm haber/duyuru ve etkinlik adreslerini PAÜ liste servisinden toplar."""
    linkler = []
    for tip, yol in LISTE_TURLERI.items():
        for dil_id, dil in DILLER.items():
            adet = 0
            for no in range(1, max_liste_sayfasi + 1):
                govde = (f"{{ 'pPostType': '{tip}', 'pWebsite':'{WEBSITE_ID}', "
                         f"'pLangId':'{dil_id}', 'pPageNo':'{no}' }}")
                try:
                    r = oturum.post(LISTE_SERVISI, data=govde.encode("utf-8"), timeout=20,
                                    headers={"Content-Type": "application/json; charset=utf-8"})
                    ogeler = json.loads(r.json()["d"]) if r.status_code == 200 else []
                except Exception as e:  # noqa: BLE001
                    bildir(f"  ! Liste servisi hatası ({yol}/{dil} s.{no}): {e}")
                    break
                if not ogeler:
                    break
                for o in ogeler:
                    if o.get("uri"):
                        linkler.append(f"https://{KAPSAM_ALAN}{KAPSAM_YOL}/{dil}/{yol}/{o['uri']}")
                adet += len(ogeler)
                time.sleep(BEKLEME)
            bildir(f"Liste servisi: {yol} ({dil}) → {adet} kayıt")
    return linkler


def siteyi_tara(max_sayfa: int = 900, max_belge: int = 250, bildir: Bildir = print) -> list[dict]:
    """Siteyi tarar; her sayfa/belge için {tip,url,baslik,icerik,fotolar} kaydı döndürür."""
    oturum = requests.Session()
    oturum.headers.update(HEADERS)
    robots = robots_yukle(oturum)

    kuyruk = deque(url_normallestir(u) for u in BASLANGIC_URLLERI)
    gorulen = set(kuyruk)
    for u in servisten_haber_linkleri(oturum, bildir):
        u = url_normallestir(u)
        if u not in gorulen:
            gorulen.add(u)
            kuyruk.append(u)
    belge_kuyrugu: list[tuple[str, str, str]] = []   # (url, tür, "sayfa – bağlantı metni")
    gorulen_belgeler: set[str] = set()
    kayitlar: list[dict] = []
    ziyaret = 0

    while kuyruk and ziyaret < max_sayfa:
        url = kuyruk.popleft()
        if robots and not robots.can_fetch(HEADERS["User-Agent"], url):
            continue
        try:
            r = oturum.get(url, timeout=15)
            ziyaret += 1
            if r.status_code != 200 or "text/html" not in r.headers.get("Content-Type", ""):
                continue
            son_url = url_normallestir(r.url)
            if son_url != url and not sayfa_kapsamda_mi(son_url):
                continue
            bildir(f"[{ziyaret}/{max_sayfa}] {url}")
            soup = BeautifulSoup(r.text, "html.parser")
            baslik = (soup.title.get_text(strip=True) if soup.title else "") or "Çal MYO Sayfası"

            # Bağlantılar: yeni sayfalar ve belgeler
            for a in soup.find_all("a", href=True):
                href = a["href"].strip()
                if href.startswith(("mailto:", "tel:", "javascript:", "#")):
                    continue
                href = re.sub(r"^(https?://)+", "https://", href)   # "https://https://" hatası
                link = url_normallestir(urljoin(url, href))
                tur = belge_mi(link)
                if tur and link not in gorulen_belgeler:
                    gorulen_belgeler.add(link)
                    metin_a = a.get_text(" ", strip=True)
                    sayfa_adi = baslik.split(" - ")[-1].strip()
                    belge_kuyrugu.append((link, tur, f"{sayfa_adi} – {metin_a}" if metin_a else sayfa_adi))
                elif not tur and sayfa_kapsamda_mi(link) and link not in gorulen:
                    gorulen.add(link)
                    kuyruk.append(link)

            # Fotoğraflar (logo/ikon hariç) — diske indirilmez, URL saklanır
            fotolar = []
            for img in soup.find_all("img"):
                src = img.get("data-src") or img.get("src") or ""
                foto = urljoin(url, src).split("?")[0]
                kucuk = foto.lower()
                if (kucuk.endswith(FOTO_UZANTILARI) and "pau.edu.tr" in urlparse(foto).netloc
                        and not any(k in kucuk for k in ("logo", "icon", "favicon", "sprite", "banner", "slider"))
                        and foto not in fotolar):
                    fotolar.append(foto)

            # Sayfa yolu (ör. "Personel > Akademik Personel > Gıda İşleme Bölümü") silinmeden önce alınır;
            # kadro sayfaları gibi yalnızca isim listesi içeren sayfaların bulunabilmesi için gereklidir.
            yol_satiri = " > ".join(li.get_text(" ", strip=True) for li in soup.select("ol.breadcrumb li")
                                    if li.get_text(strip=True))
            metin = html_metni(soup)
            if yol_satiri and kayit_tipi(url) == "sayfa":
                metin = f"Sayfa konumu: {yol_satiri}\n{metin}"
            if len(metin) > 40:
                kayitlar.append({"tip": kayit_tipi(url), "url": url, "baslik": baslik,
                                 "icerik": metin, "fotolar": fotolar[:4]})
            time.sleep(BEKLEME)
        except Exception as e:  # noqa: BLE001 — tek sayfa hatası taramayı durdurmasın
            bildir(f"  ! Hata ({url}): {e}")

    # Belgeleri oku (sayfalardan sonra; aynı belge bir kez)
    okunan = 0
    for i, (link, tur, baslik) in enumerate(belge_kuyrugu[:max_belge], 1):
        try:
            bildir(f"[belge {i}/{min(len(belge_kuyrugu), max_belge)}] {baslik}")
            r = oturum.get(link, timeout=30)
            if r.status_code != 200 or len(r.content) > MAX_BELGE_MB * 1024 * 1024:
                continue
            gercek_tur = icerik_turu(r.content) or (tur if tur != "bilinmiyor" else None)
            if gercek_tur is None:
                continue                      # resim, Excel vb. — atla
            okuyucu = {"pdf": pdf_oku, "word": word_oku, "doc": doc_oku}[gercek_tur]
            metin = okuyucu(r.content)
            metin = "\n".join(" ".join(s.split()) for s in metin.splitlines() if s.strip())
            etiket = {"pdf": "PDF", "word": "WORD", "doc": "WORD"}[gercek_tur]
            if len(metin) < 50:
                # İçi okunamasa da (taranmış PDF, antiword yok) belge adıyla ve linkiyle bulunabilsin
                metin = (f"{baslik}\nBu belge Çal MYO web sitesinde indirilebilir bir "
                         f"{etiket} dosyasıdır (form/dilekçe/doküman). İndirme bağlantısı: {link}")
            else:
                okunan += 1
            kayitlar.append({"tip": "pdf" if gercek_tur == "pdf" else "word", "url": link,
                             "baslik": f"{etiket}: {baslik}", "icerik": metin, "fotolar": []})
            time.sleep(BEKLEME)
        except Exception as e:  # noqa: BLE001
            bildir(f"  ! Belge hatası ({link}): {e}")
    bildir(f"Belgeler: {okunan} tanesinin içeriği okundu, diğerleri adıyla eklendi.")

    bildir(f"Tarama bitti: {ziyaret} sayfa ziyaret edildi, {len(kayitlar)} kayıt, "
           f"{len(belge_kuyrugu)} belge bağlantısı bulundu.")
    return kayitlar


def ortak_satirlari_temizle(kayitlar: list[dict], esik: float = 0.3) -> list[dict]:
    """Sayfaların %30'undan fazlasında tekrar eden satırları (menü, altbilgi) atar
    ve aynı içerikli sayfaları birleştirir. CMS'in HTML sınıflarını bilmeden çalışır."""
    html_kayitlari = [k for k in kayitlar if k["tip"] in ("sayfa", "haber", "etkinlik")]
    sayac = Counter()
    for k in html_kayitlari:
        sayac.update(set(k["icerik"].splitlines()))
    sinir = max(3, int(len(html_kayitlari) * esik))
    ortak = {s for s, n in sayac.items() if n >= sinir}

    temiz, gorulen_ozet = [], set()
    for k in kayitlar:
        if k["tip"] in ("sayfa", "haber", "etkinlik"):
            satirlar = [s for s in k["icerik"].splitlines() if s not in ortak]
            k = {**k, "icerik": "\n".join(satirlar)}
        ozet = hashlib.md5(k["icerik"].encode("utf-8")).hexdigest()
        if len(k["icerik"]) < 60 or ozet in gorulen_ozet:
            continue
        gorulen_ozet.add(ozet)
        temiz.append(k)
    return temiz


# -------------------------------------------------------------- İNDEKSLEME ---
def metni_parcala(metin: str, boyut: int = 1200, ortusme: int = 200) -> list[str]:
    """Paragraf sınırlarına saygı gösteren basit parçalama."""
    metin = metin.strip()
    if len(metin) <= boyut:
        return [metin]
    parcalar, bas = [], 0
    while bas < len(metin):
        son = min(bas + boyut, len(metin))
        if son < len(metin):
            kirilma = max(metin.rfind("\n", bas + boyut // 2, son), metin.rfind(". ", bas + boyut // 2, son))
            if kirilma > bas:
                son = kirilma + 1
        parcalar.append(metin[bas:son].strip())
        if son >= len(metin):
            break
        bas = max(son - ortusme, bas + 1)
    return [p for p in parcalar if p]


def gemini_gomucu(client, gorev: str) -> Callable[[list[str]], np.ndarray]:
    """Metin listesini normalize edilmiş vektör matrisine çeviren fonksiyon döndürür."""
    from google.genai import types

    def gom(metinler: list[str]) -> np.ndarray:
        sonuc = client.models.embed_content(
            model=EMBED_MODELI,
            contents=metinler,
            config=types.EmbedContentConfig(task_type=gorev, output_dimensionality=EMBED_BOYUT),
        )
        m = np.array([e.values for e in sonuc.embeddings], dtype=np.float32)
        return m / (np.linalg.norm(m, axis=1, keepdims=True) + 1e-10)

    return gom


def _parca_anahtari(p: dict) -> str:
    return hashlib.sha256(f"{EMBED_MODELI}|{EMBED_BOYUT}|{p['baslik']}|{p['metin']}".encode("utf-8")).hexdigest()[:24]


def _onceki_vektorler() -> dict[str, np.ndarray]:
    """Bir önceki indeksteki vektörleri anahtarlarıyla döndürür (değişmeyen parçalar yeniden gömülmez)."""
    try:
        with open(PARCA_DOSYASI, encoding="utf-8") as f:
            eski = json.load(f)["parcalar"]
        v = np.load(INDEKS_DOSYASI)["vektorler"].astype(np.float32)
        return {_parca_anahtari(p): v[i] for i, p in enumerate(eski) if i < len(v)}
    except Exception:  # noqa: BLE001 — ilk çalıştırma veya bozuk dosya
        return {}


def indeks_olustur(kayitlar: list[dict], gom: Callable[[list[str]], np.ndarray],
                   bildir: Bildir = print) -> tuple[np.ndarray, list[dict]]:
    parcalar = []
    for k in kayitlar:
        for p in metni_parcala(k["icerik"]):
            parcalar.append({"baslik": k["baslik"], "url": k["url"], "tip": k["tip"],
                             "fotolar": k.get("fotolar", []), "metin": p})
    if not parcalar:
        raise RuntimeError("İndekslenecek metin bulunamadı — tarama sonucu boş.")

    onceki = _onceki_vektorler()
    vektorler: list[np.ndarray | None] = [onceki.get(_parca_anahtari(p)) for p in parcalar]
    eksik = [i for i, v in enumerate(vektorler) if v is None]
    bildir(f"{len(parcalar)} parça: {len(parcalar) - len(eksik)} tanesi önceki indeksten alındı, "
           f"{len(eksik)} tanesi yeniden işlenecek.")

    pencere: list[tuple[float, int]] = []          # (zaman, parça sayısı) — dakikalık kota takibi
    gunluk_kota_doldu = False
    for j in range(0, len(eksik), EMBED_GRUP):
        if gunluk_kota_doldu:
            break
        idx = eksik[j:j + EMBED_GRUP]
        # Dakikalık sınırı aşmamak için gerekirse bekle
        while True:
            simdi = time.time()
            pencere = [(t, n) for t, n in pencere if simdi - t < 60]
            if sum(n for _, n in pencere) + len(idx) <= EMBED_DAKIKA_LIMITI:
                break
            time.sleep(max(1.0, 60 - (simdi - pencere[0][0]) + 0.5))
        # Başlığı da metne katmak, "staj yönergesi" gibi sorularda isabeti artırır
        girdiler = [f"{parcalar[i]['baslik']}\n{parcalar[i]['metin']}" for i in idx]
        m = None
        for deneme in range(8):
            try:
                m = gom(girdiler)
                break
            except Exception as e:  # noqa: BLE001 — 429 kota: bir dakika bekleyip tekrar dene
                kota = "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e)
                if kota and ("PerDay" in str(e) or "per day" in str(e).lower() or deneme >= 5):
                    bildir("  ! Günlük embedding kotası doldu: işlenen kısım kaydedilecek, "
                           "kalanı bir sonraki taramada tamamlanır.")
                    gunluk_kota_doldu = True
                    break
                bekle = 62 if kota else 2 ** deneme * 5
                bildir(f"  ! Embedding {'kota sınırı' if kota else 'hatası'}, {bekle} sn bekleniyor...")
                time.sleep(bekle)
        if m is None:
            if gunluk_kota_doldu:
                break
            raise RuntimeError("Embedding servisine ulaşılamadı.")
        pencere.append((time.time(), len(idx)))
        for i, v in zip(idx, m):
            vektorler[i] = v
        bildir(f"İndeksleniyor: {min(j + EMBED_GRUP, len(eksik))}/{len(eksik)} yeni parça")
    hazir = [i for i, v in enumerate(vektorler) if v is not None]
    if len(hazir) < len(parcalar):
        bildir(f"  ! {len(parcalar) - len(hazir)} parça bu sefer işlenemedi (kota); sonraki taramada eklenecek.")
    if not hazir:
        raise RuntimeError("Hiç parça işlenemedi (kota).")
    return np.vstack([vektorler[i] for i in hazir]).astype(np.float32), [parcalar[i] for i in hazir]


def yollar(klasor: str = VERI_KLASORU) -> tuple[str, str, str]:
    return (os.path.join(klasor, "calmyo_bilgi_bankasi.json"),
            os.path.join(klasor, "calmyo_indeks.npz"),
            os.path.join(klasor, "calmyo_parcalar.json"))


def kaydet(kayitlar: list[dict], vektorler: np.ndarray, parcalar: list[dict],
           klasor: str = VERI_KLASORU) -> dict:
    os.makedirs(klasor, exist_ok=True)
    BILGI_BANKASI, INDEKS_DOSYASI, PARCA_DOSYASI = yollar(klasor)
    bilgi = {"guncelleme": datetime.now(timezone.utc).isoformat(timespec="minutes"),
             "kayit": len(kayitlar), "parca": len(parcalar), "model": EMBED_MODELI}
    with open(BILGI_BANKASI, "w", encoding="utf-8") as f:
        json.dump({"bilgi": bilgi, "kayitlar": kayitlar}, f, ensure_ascii=False, indent=1)
    np.savez_compressed(INDEKS_DOSYASI, vektorler=vektorler.astype(np.float16))
    with open(PARCA_DOSYASI, "w", encoding="utf-8") as f:
        json.dump({"bilgi": bilgi, "parcalar": parcalar}, f, ensure_ascii=False)
    return bilgi


def tam_guncelleme(client, max_sayfa: int = 900, bildir: Bildir = print,
                   klasor: str = VERI_KLASORU) -> dict:
    kayitlar = ortak_satirlari_temizle(siteyi_tara(max_sayfa=max_sayfa, bildir=bildir))
    bildir(f"Temizlik sonrası {len(kayitlar)} kayıt kaldı.")
    vektorler, parcalar = indeks_olustur(kayitlar, gemini_gomucu(client, "RETRIEVAL_DOCUMENT"), bildir)
    return kaydet(kayitlar, vektorler, parcalar, klasor)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Çal MYO sitesini tara ve indeksle")
    ap.add_argument("--max-sayfa", type=int, default=900)
    arg = ap.parse_args()
    from google import genai
    anahtar = os.environ.get("GEMINI_API_KEY")
    if not anahtar:
        raise SystemExit("GEMINI_API_KEY ortam değişkeni tanımlı değil.")
    print(tam_guncelleme(genai.Client(api_key=anahtar), max_sayfa=arg.max_sayfa))
