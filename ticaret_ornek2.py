"""Ticaret Bakanlığı ikinci örnek okuma: esnaf/kooperatif bültenleri, tüketici Excel'leri, gümrük ve iç ticaret PDF'leri, sayfa içi tablolar.
Çıktı: data/ticaret_ornek2.txt. Sadece okur ve yazar; panel verisine dokunmaz."""
import csv, re
from html.parser import HTMLParser
from urllib.parse import unquote
import requests
import ticaret_ornek as t

EXCEL = ["Tüm Veriler-2024/1-REKLAM", "Tüm Veriler-2024/10-THH KONULARA", "Tüm Veriler-2024/4-TİCARET İL", "Tüm Veriler-2024/5-BELGELENDİRME",
         "Tüm Veriler-2024/6- ALO 175 CEVAPLANAN", "2019 Yılı PGD Raporu Verileri"]
PDF = ["Esnaf ve Sanatkârlar Bülteni 2026 Ekim", "Esnaf ve Sanatkârlar Bülteni 2026 Ocak", "Kooperatif Bülteni 2026 Ekim",
       "Akaryakıt Yakalamaları", "Yıllara Göre Ticari Eşya ve Uyuşturucu", "Gumruk Kapilarina Gore Yolcu", "ANTREPO SAYILARI",
       "Sektörel Ticaret Verileri", "MERSİS Verileri", "Elektronik Genel Kurul Verileri", "Lisanslı Depoculuk Verileri", "Rehin Sicil Sistemi (TARES)"]
SAYFALAR = ["/istatistikler/bakanlik-istatistikleri/ic-ticaret-ve-tuketici-istatistikleri/sirket-bilgileri",
            "/istatistikler/bakanlik-istatistikleri/ic-ticaret-ve-tuketici-istatistikleri/oda-ve-borsa-sayilari",
            "/istatistikler/bakanlik-istatistikleri/ic-ticaret-ve-tuketici-istatistikleri/rehinli-tasinir-sicili-verileri",
            "/istatistikler/bakanlik-istatistikleri/ic-ticaret-ve-tuketici-istatistikleri/lisansli-depoculuk-verileri",
            "/istatistikler/bakanlik-istatistikleri/ic-ticaret-ve-tuketici-istatistikleri/sektorel-ticaret-verileri",
            "/istatistikler/bakanlik-istatistikleri/gumruk-istatistikleri/Kaçakçılıkla-Mücadele-Verileri",
            "/yayinlar/gecici-dis-ticaret-verileri/kasim-ayi-gecici-dis-ticaret-esnaf-ve-sirket-verileri"]


class Tablolar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tablolar, self._t, self._s, self._h, self._metin = [], None, None, False, []

    def handle_starttag(self, tag, a):
        if tag == "table":
            self._t = []
        elif tag == "tr" and self._t is not None:
            self._s = []
        elif tag in ("td", "th") and self._s is not None:
            self._h, self._metin = True, []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._h:
            self._s.append(" ".join("".join(self._metin).split()))
            self._h = False
        elif tag == "tr" and self._s is not None and self._t is not None:
            self._t.append(self._s)
            self._s = None
        elif tag == "table" and self._t is not None:
            self.tablolar.append(self._t)
            self._t = None

    def handle_data(self, d):
        if self._h:
            self._metin.append(d)


def sayfa_tablolari(yol):
    url = "https://ticaret.gov.tr" + yol
    t.yaz(f"\n* SAYFA {unquote(url)}")
    try:
        r = requests.get(url, timeout=45, headers=t.UA)
    except requests.exceptions.RequestException as ex:
        t.yaz(f"    alınamadı ({type(ex).__name__})")
        return
    if r.status_code != 200:
        t.yaz(f"    HTTP {r.status_code}")
        return
    p = Tablolar()
    p.feed(r.text)
    t.yaz(f"    {len(p.tablolar)} tablo")
    for n, tb in enumerate(p.tablolar[:3]):
        t.yaz(f"    -- tablo {n + 1}: {len(tb)} satır")
        for s in tb[:15]:
            t.yaz("      " + " | ".join(h[:30] for h in s[:9]))


def main():
    rows = list(csv.DictReader(open("data/ticaret_dosyalar.csv", encoding="utf-8")))
    urller = [r["url"] for r in rows]
    yillar = sorted({m.group(1) for u in urller for m in [re.search(r"Tüm Veriler-(\d{4})", unquote(u))] if m})
    t.yaz(f"Tüketici 'Tüm Veriler' klasörleri: {yillar}")
    for baslik, parcalar, ozet, uz in (("EXCEL", EXCEL, t.excel_ozet, r"\.xlsx?$"), ("PDF", PDF, t.pdf_ozet, r"\.pdf$")):
        t.yaz(f"\n=== {baslik} ===")
        secilen = []
        for p in parcalar:
            for u in urller:
                if p in unquote(u) and re.search(uz, u, re.I) and u not in secilen:
                    secilen.append(u)
                    break
        t.yaz(f"{len(secilen)} dosya seçildi")
        for u in secilen:
            t.yaz(f"\n* {unquote(u)}")
            veri, hata = t.indir(u)
            if veri is None:
                t.yaz(f"    alınamadı ({hata})")
                continue
            try:
                ozet(veri)
            except Exception as ex:
                t.yaz(f"    okunamadı ({type(ex).__name__}: {str(ex)[:100]})")
    t.yaz("\n=== SAYFA İÇİ TABLOLAR ===")
    for y in SAYFALAR:
        sayfa_tablolari(y)
    open("data/ticaret_ornek2.txt", "w", encoding="utf-8").write("\n".join(t.CIKTI) + "\n")


if __name__ == "__main__":
    main()
