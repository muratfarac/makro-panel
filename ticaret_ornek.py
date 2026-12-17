"""Ticaret Bakanlığı dosyalarından örnek içerik çıkarır (hangi sayfa/başlık/sütun var, ilk satırlar).
Girdi: data/ticaret_dosyalar.csv (keşif çıktısı). Çıktı: data/ticaret_ornek.txt.
Sadece okur ve yazar; panel verisine dokunmaz. Tarayıcı taklidi yapmaz."""
import csv, io, re, sys, time
from urllib.parse import unquote
import requests
from openpyxl import load_workbook
from pypdf import PdfReader

UA = {"User-Agent": "makro-panel-kesif/1.0 (kamu verisi arastirmasi)"}
BITIS = time.time() + 600
CIKTI = []

# (etiket, url içinde aranacak parça) — Excel
EXCEL = ["67dd5d1713b8760450674227/", "Tablo 1 - Cinsiyete", "Tablo 2 - Kad", "FAALİYET İLLERİ 81 İL"]
# PDF
PDF = ["Aylık Dış Ticaret Veri Bülteni_Kasım", "Ekonomik Görünüm 2026 Kasım", "6ac633a7269de1c030e9a32c/a1.", "6ac633a7269de1c030e9a32c/a3.",
       "6ac633a7269de1c030e9a32c/a4.", "tablo_1_faaliyet", "tablo_2_serbest", "tablo_6_serbest", "Oda ve Borsa", "MERS"]
ANAHTAR = re.compile(r"kapan|kurulan|kuruluş|esnaf|şirket|sirket|kooperatif|endeks", re.I)


def yaz(s=""):
    print(s, flush=True)
    CIKTI.append(s)


def indir(url):
    kalan = BITIS - time.time()
    if kalan < 5:
        return None, "süre doldu"
    try:
        r = requests.get(url, timeout=min(60, kalan), headers=UA)
        return (r.content, "") if r.status_code == 200 else (None, f"HTTP {r.status_code}")
    except requests.exceptions.RequestException as ex:
        return None, type(ex).__name__


def hucre(v):
    return "" if v is None else str(v).replace("\n", " ")[:28]


def excel_ozet(veri):
    wb = load_workbook(io.BytesIO(veri), read_only=True, data_only=True)
    for ws in wb.worksheets:
        yaz(f"    sayfa: {ws.title} ({ws.max_row}x{ws.max_column})")
        for i, satir in enumerate(ws.iter_rows(values_only=True)):
            if i >= 10:
                break
            if any(v is not None for v in satir):
                yaz("      " + " | ".join(hucre(v) for v in satir[:8]))


def pdf_ozet(veri):
    okuyucu = PdfReader(io.BytesIO(veri))
    n = len(okuyucu.pages)
    yaz(f"    {n} sayfa")
    for i in range(min(n, 3)):
        metin = okuyucu.pages[i].extract_text() or ""
        satirlar = [s.strip() for s in metin.splitlines() if s.strip()]
        yaz(f"    -- sayfa {i + 1}: {len(satirlar)} satır" + (" (metin yok, taranmış olabilir)" if not satirlar else ""))
        for s in satirlar[:25]:
            yaz("      " + s[:130])
    bulunan = set()
    for i in range(n):
        for s in (okuyucu.pages[i].extract_text() or "").splitlines():
            if ANAHTAR.search(s):
                bulunan.add(f"s{i + 1}: {s.strip()[:110]}")
    if bulunan:
        yaz("    anahtar sözcüklü satırlar (ilk 15):")
        for b in sorted(bulunan)[:15]:
            yaz("      " + b)


def main():
    rows = list(csv.DictReader(open("data/ticaret_dosyalar.csv", encoding="utf-8")))
    urller = [r["url"] for r in rows]
    for baslik, parcalar, ozet, uz in (("EXCEL", EXCEL, excel_ozet, r"\.xlsx$"), ("PDF", PDF, pdf_ozet, r"\.pdf$")):
        yaz(f"=== {baslik} ===")
        secilen = []
        for p in parcalar:
            for u in urller:
                if p in unquote(u) and re.search(uz, u, re.I) and u not in secilen:
                    secilen.append(u)
        yaz(f"{len(secilen)} dosya seçildi")
        for u in secilen:
            yaz(f"\n* {unquote(u)}")
            veri, hata = indir(u)
            if veri is None:
                yaz(f"    alınamadı ({hata})")
                continue
            try:
                ozet(veri)
            except Exception as ex:
                yaz(f"    okunamadı ({type(ex).__name__}: {str(ex)[:100]})")
    with open("data/ticaret_ornek.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(CIKTI) + "\n")


if __name__ == "__main__":
    main()
