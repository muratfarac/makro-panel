"""Ticaret Bakanlığı istatistik sayfalarını gezip hangi verinin hangi biçimde (Excel, PDF, tablo, API) sunulduğunu çıkarır.
Çıktı: data/ticaret_kesif.txt (okunur özet) ve data/ticaret_dosyalar.csv (bulunan tüm veri dosyaları).
Sadece okur, panel verisine dokunmaz. Tarayıcı taklidi yapmaz; site engellerse bunu raporlar."""
import csv, re, sys, time
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse, unquote
import requests

TABAN = "https://ticaret.gov.tr"
BASLANGIC = [
    "/istatistikler", "/istatistikler/bakanlik-istatistikleri", "/istatistikler/dis-ticaret-istatistikleri",
    "/istatistikler/bakanlik-istatistikleri/dis-ticaret-istatistikleri", "/istatistikler/arastirma-ve-raporlar",
    "/istatistikler/istatistiki-veri-kaynaklari", "/serbest-bolgeler/serbest-bolgeler-istatistikleri",
    "/yayinlar/gecici-dis-ticaret-verileri", "/yayinlar/gecici-dis-ticaret-verileri?s=2", "/yayinlar/gecici-dis-ticaret-verileri?s=3",
    "/istatistikler/bakanlik-istatistikleri/ic-ticaret-ve-tuketici-istatistikleri",
    "/istatistikler/bakanlik-istatistikleri/gumruk-istatistikleri", "https://esnafkoop.ticaret.gov.tr/",
]
DOSYA = re.compile(r"\.(xlsx?|csv|zip|json|xml|pdf|docx?|pptx?)(\?|$)", re.I)
IPUCU = re.compile(r"powerbi|tableau|/api/|\.json|datatables|highcharts|chart\.js|iframe", re.I)
BITIS = time.time() + 1800
MAKS_SAYFA, MAKS_DERINLIK = 600, 5
HATALAR = []
CIKTI, DOSYALAR = [], {}


def yaz(s=""):
    print(s, flush=True)
    CIKTI.append(s)


class Ayikla(HTMLParser):
    def __init__(self):
        super().__init__()
        self.linkler, self.tablo, self.ipuclari, self.baslik = [], 0, set(), ""
        self._a, self._metin, self._t = None, [], False

    def handle_starttag(self, tag, a):
        a = dict(a)
        if tag == "a" and a.get("href"):
            self._a, self._metin = a["href"], []
        elif tag == "table":
            self.tablo += 1
        elif tag == "title":
            self._t = True
        for k in ("src", "data-src", "href"):
            if a.get(k) and tag in ("iframe", "script", "embed", "object") and IPUCU.search(a[k]):
                self.ipuclari.add(f"{tag}:{a[k][:120]}")

    def handle_endtag(self, tag):
        if tag == "a" and self._a:
            self.linkler.append((self._a, " ".join("".join(self._metin).split())))
            self._a = None
        elif tag == "title":
            self._t = False

    def handle_data(self, d):
        if self._a is not None:
            self._metin.append(d)
        if self._t:
            self.baslik += d


def al(url):
    kalan = BITIS - time.time()
    if kalan < 5:
        return None, "süre doldu"
    hata = ""
    for deneme in (1, 2):
        try:
            r = requests.get(url, timeout=min(45, max(5, BITIS - time.time())), headers={"User-Agent": "makro-panel-kesif/1.0 (kamu verisi arastirmasi)"})
            time.sleep(0.3)
            return r, ""
        except requests.exceptions.RequestException as ex:
            hata = type(ex).__name__
            time.sleep(2)
    return None, hata + " (2 deneme)"


def ilgili(url):
    p = urlparse(url)
    if not (p.netloc == "ticaret.gov.tr" or p.netloc.endswith(".ticaret.gov.tr")):
        return False
    y = unquote(p.path).lower()
    return any(k in y for k in ("istatistik", "gecici-dis-ticaret", "veri", "bulten", "ekonomik-gorunum", "rapor", "ihracat", "ithalat",
                                "ic-ticaret", "tuketici", "hal-", "tares", "depo", "esnaf", "kooperatif", "gumruk", "serbest-bolge",
                                "sirket", "mersis", "oda-ve-borsa", "anket", "ticaret-sicil", "sektorel", "dis-ticaret"))


def main():
    sira = [(urljoin(TABAN, u), 0) for u in BASLANGIC]
    goruldu, say = set(), 0
    yaz("=== Ticaret Bakanlığı tarama ===")
    while sira and say < MAKS_SAYFA and time.time() < BITIS:
        url, d = sira.pop(0)
        k = url.split("#")[0]
        if k in goruldu:
            continue
        goruldu.add(k)
        r, hata = al(k)
        say += 1
        if r is None:
            yaz(f"[{d}] {k}: alınamadı ({hata})")
            HATALAR.append((k, hata))
            continue
        tur = r.headers.get("Content-Type", "")
        if r.status_code != 200 or "html" not in tur:
            HATALAR.append((k, f"HTTP {r.status_code} {tur[:30]}"))
            yaz(f"[{d}] {k}: HTTP {r.status_code} {tur[:40]}" + (f" {r.text[:100]!r}" if r.status_code != 200 else ""))
            continue
        p = Ayikla()
        p.feed(r.text)
        dosyalar = []
        for href, metin in p.linkler:
            tam = urljoin(k, href)
            if DOSYA.search(tam):
                if tam not in DOSYALAR:
                    DOSYALAR[tam] = (metin, k)
                dosyalar.append(tam)
            elif d < MAKS_DERINLIK and ilgili(tam):
                sira.append((tam, d + 1))
        yaz(f"[{d}] {k} | {p.baslik.strip()[:70]} | tablo:{p.tablo} dosya:{len(dosyalar)}" + (f" ipucu:{sorted(p.ipuclari)[:3]}" if p.ipuclari else ""))
    kalan = []
    gor = set(goruldu)
    for u, d in sira:
        k = u.split("#")[0]
        if k not in gor:
            gor.add(k)
            kalan.append(k)
    yaz(f"\n=== ULAŞILAMAYAN SAYFALAR ({len(HATALAR)}) ===")
    for k, h in HATALAR:
        yaz(f"  {k} -> {h}")
    yaz(f"\n=== SINIR/SÜRE YÜZÜNDEN GEZİLMEYEN SAYFALAR ({len(kalan)}) ===")
    for k in kalan[:150]:
        yaz(f"  {k}")
    yaz(f"\n{say} sayfa gezildi, {len(DOSYALAR)} dosya bağlantısı bulundu.")
    uz = {}
    for u in DOSYALAR:
        m = DOSYA.search(u)
        uz[m.group(1).lower()] = uz.get(m.group(1).lower(), 0) + 1
    yaz("Dosya türleri: " + ", ".join(f"{k}={v}" for k, v in sorted(uz.items())))
    for u, (m, kaynak) in sorted(DOSYALAR.items()):
        yaz(f"  {unquote(u)} | {m[:70]}")
    with open("data/ticaret_dosyalar.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["url", "bağlantı_metni", "bulunduğu_sayfa"])
        for u, (m, kaynak) in sorted(DOSYALAR.items()):
            w.writerow([u, m, kaynak])
    open("data/ticaret_kesif.txt", "w", encoding="utf-8").write("\n".join(CIKTI))


main()
