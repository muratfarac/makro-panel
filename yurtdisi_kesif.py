"""Eurostat veri setlerinin yapısını (boyutlar, kodlar, Türkiye'nin bulunup bulunmadığı) data/yurtdisi_ornek.txt dosyasına yazar.
Anahtar gerekmez. Amaç: panele hangi serilerin alınacağını görmek."""
import json, sys, time
import requests

TABAN = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
ULKELER = ["TR", "DE", "FR", "IT", "ES", "PL", "HU", "RO", "EU27_2020", "EA21", "US", "CN", "IN", "BR", "MX", "ZA", "ID", "KR"]
SETLER = [  # (kod, açıklama)
    ("prc_hicp_minr", "TÜFE (ECOICOP 2), aylık endeks ve değişim oranları"),
    ("prc_ipc_g20", "G20 ülkeleri TÜFE (genel)"),
    ("une_rt_m", "Aylık işsizlik oranı"),
    ("namq_10_gdp", "Çeyreklik GSYH"),
    ("sts_inpr_m", "Sanayi üretim endeksi"),
    ("ei_bssi_m_r2", "Güven göstergeleri (sanayi, hizmet, perakende, inşaat, tüketici, ekonomik)"),
    ("lfsi_sla_q", "İşgücü atıl kapasite (çeyreklik) - kod tahmin"),
    ("lfsq_urgan", "Çeyreklik işsizlik oranı"),
]
BITIS = time.time() + 480


def al(kod, ulkeler):
    params = [("format", "JSON"), ("lang", "EN"), ("lastTimePeriod", "2")] + [("geo", u) for u in ulkeler]
    for deneme in range(2):
        kalan = BITIS - time.time()
        if kalan < 10:
            return None, "süre doldu"
        try:
            r = requests.get(TABAN + kod, params=params, timeout=min(60, kalan))
        except requests.exceptions.RequestException as ex:
            time.sleep(3)
            son = type(ex).__name__
            continue
        if r.status_code == 200:
            return r.json(), ""
        try:
            etiket = r.json().get("error", {}).get("label", "")[:160]
        except Exception:
            etiket = r.text[:160]
        return None, f"HTTP {r.status_code} {etiket}"
    return None, son


def ozet(kod, ad, js):
    """JSON-stat 2.0 yanıtından boyutları ve geo başına gözlem sayısını özetler."""
    satir = [f"=== {kod} | {ad}"]
    ids, boyut = js.get("id", []), js.get("size", [])
    satir.append("boyutlar: " + ", ".join(f"{i}({n})" for i, n in zip(ids, boyut)) + f" | güncelleme: {js.get('updated', '')}")
    degerler = js.get("value", {})
    if isinstance(degerler, list):
        degerler = {str(i): v for i, v in enumerate(degerler) if v is not None}
    for i in ids:
        kat = js["dimension"][i]["category"]
        idx = kat.get("index", {})
        if isinstance(idx, list):
            idx = {k: n for n, k in enumerate(idx)}
        et = kat.get("label", {})
        kodlar = sorted(idx, key=lambda k: idx[k])
        if i == "time":
            satir.append(f"  {i}: {kodlar}")
        elif i != "geo":
            satir.append(f"  {i} ({len(kodlar)}): " + " ; ".join(f"{k}={et.get(k, '')[:48]}" for k in kodlar[:30]) + (" ..." if len(kodlar) > 30 else ""))
    if "geo" in ids:
        adim, say = {}, 1
        for i, n in reversed(list(zip(ids, boyut))):
            adim[i] = say
            say *= n
        gi = js["dimension"]["geo"]["category"]["index"]
        if isinstance(gi, list):
            gi = {k: n for n, k in enumerate(gi)}
        sayac = {g: 0 for g in gi}
        for anahtar in degerler:
            konum = (int(anahtar) // adim["geo"]) % dict(zip(ids, boyut))["geo"]
            for g, n in gi.items():
                if n == konum:
                    sayac[g] += 1
        satir.append("  geo başına gözlem sayısı (son 2 dönem): " + ", ".join(f"{g}={n}" for g, n in sayac.items()))
    return satir


ANAHTAR = ["hicp", "consumer price", "inflation", "harmonised"]


def katalog_yaz():
    """Eurostat veri seti içindekiler listesinden (TOC) TÜFE ile ilgili olanları data/yurtdisi_katalog.csv dosyasına yazar."""
    import csv, io
    url = "https://ec.europa.eu/eurostat/api/dissemination/catalogue/toc/txt?lang=en"
    try:
        r = requests.get(url, timeout=90)
    except requests.exceptions.RequestException as ex:
        print("Katalog alınamadı:", type(ex).__name__)
        return
    if r.status_code != 200:
        print("Katalog HTTP", r.status_code)
        return
    satirlar = list(csv.reader(io.StringIO(r.content.decode("utf-8", errors="replace")), delimiter="\t"))
    if not satirlar:
        return
    baslik = [h.strip().lower() for h in satirlar[0]]
    def sut(ad, varsayilan):
        return baslik.index(ad) if ad in baslik else varsayilan
    i_baslik, i_kod, i_tur = sut("title", 0), sut("code", 1), sut("type", 2)
    i_son, i_bas, i_bit = sut("last update of data", 3), sut("data start", 5), sut("data end", 6)
    secilen = []
    for s in satirlar[1:]:
        if len(s) <= i_bit:
            continue
        metin = (s[i_baslik] + " " + s[i_kod]).lower()
        if any(k in metin for k in ANAHTAR) and s[i_tur].strip().lower() == "dataset":
            secilen.append([s[i_kod].strip(), s[i_baslik].strip(), s[i_son].strip(), s[i_bas].strip(), s[i_bit].strip()])
    with open("data/yurtdisi_katalog.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["kod", "baslik", "son_guncelleme", "veri_baslangic", "veri_bitis"])
        w.writerows(sorted(secilen))
    print(f"Katalog: {len(satirlar) - 1} satır tarandı, {len(secilen)} TÜFE veri seti")


def main():
    cikti = []
    for kod, ad in SETLER:
        js, hata = al(kod, ULKELER)
        if js is None and hata.startswith("HTTP 4"):
            js, hata2 = al(kod, ["TR"])  # geçersiz ülke kodu olabilir, yalnızca Türkiye ile dene
            hata = hata if js is None else "(yalnızca TR ile alındı) " + hata
        if js is None:
            cikti.append(f"=== {kod} | {ad} | alınamadı: {hata}")
        else:
            try:
                cikti += ozet(kod, ad, js)
            except Exception as ex:
                cikti.append(f"=== {kod} | özet hatası: {type(ex).__name__} {str(ex)[:80]}")
        cikti.append("")
    import os
    os.makedirs("data", exist_ok=True)
    with open("data/yurtdisi_ornek.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(cikti))
    print("\n".join(cikti)[:1500])
    katalog_yaz()


if __name__ == "__main__":
    main()
