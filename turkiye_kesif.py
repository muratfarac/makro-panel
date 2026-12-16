"""BIS ve OECD'de Türkiye'ye ait hangi serilerin bulunduğunu data/turkiye_kesif.txt dosyasına yazar.
Anahtar gerekmez. Sadece okuma yapar, panel verisine dokunmaz."""
import csv, io, json, re, time
import requests

BITIS = time.time() + 600
CIKTI = []


def yaz(s=""):
    print(s, flush=True)
    CIKTI.append(s)


def al(url, params=None, headers=None, zaman=60):
    for deneme in range(2):
        kalan = BITIS - time.time()
        if kalan < 10:
            return None, "süre doldu"
        try:
            r = requests.get(url, params=params, headers=headers, timeout=min(zaman, kalan))
        except requests.exceptions.RequestException as ex:
            son = type(ex).__name__
            time.sleep(3)
            continue
        return r, ""
    return None, son


def bis():
    yaz("=== BIS ===")
    BIS = "https://stats.bis.org/api/v2/"
    r, hata = al(BIS + "structure/dataflow/BIS/*/*", headers={"Accept": "application/vnd.sdmx.structure+json;version=2.0.0"})
    if r is None or r.status_code != 200:
        yaz(f"Veri seti listesi alınamadı: {hata or r.status_code} {(r.text[:200] if r is not None else '')}")
        return
    ids = []
    try:
        for d in r.json()["data"]["dataflows"]:
            ad = d.get("name") or (d.get("names") or {}).get("en", "")
            ids.append((d["id"], ad))
    except Exception as ex:
        yaz(f"Liste çözülemedi: {ex}; ilk 300 karakter: {r.text[:300]}")
        return
    yaz(f"{len(ids)} veri seti")
    for i, a in ids:
        yaz(f"  {i}: {a}")
    adaylar = [i for i, _ in ids if i in ("WS_EER", "WS_CBPOL", "WS_TC", "WS_SPP", "WS_CPP", "WS_XRU", "WS_CREDIT_GAP", "WS_DSR", "WS_LONG_CPI")]
    for kod in adaylar:
        yaz(f"\n--- BIS {kod}: Türkiye satırları (her serinin son gözlemi) ---")
        r, hata = al(BIS + f"data/dataflow/BIS/{kod}/1.0/*", params={"format": "csv", "lastNObservations": "1"}, zaman=90)
        if r is None or r.status_code != 200:
            yaz(f"  alınamadı: {hata or r.status_code} {(r.text[:160] if r is not None else '')}")
            continue
        okuyucu = csv.DictReader(io.StringIO(r.text))
        sutunlar = okuyucu.fieldnames or []
        yaz(f"  sütunlar: {', '.join(sutunlar)}")
        sayac = 0
        for s in okuyucu:
            alan = s.get("REF_AREA") or s.get("BORROWERS_CTY") or s.get("L_REP_CTY") or ""
            if alan.split(":")[0].strip() == "TR":
                sayac += 1
                if sayac <= 25:
                    yaz("  " + " | ".join(f"{k}={v}" for k, v in s.items() if v and k not in ("DATAFLOW",))[:400])
        yaz(f"  Türkiye için {sayac} seri")


def oecd():
    yaz("\n=== OECD ===")
    OECD = "https://sdmx.oecd.org/public/rest/"
    r, hata = al(OECD + "dataflow/all", headers={"Accept": "application/vnd.sdmx.structure+json;version=1.0"}, zaman=90)
    if r is None or r.status_code != 200:
        yaz(f"Veri seti listesi alınamadı: {hata or r.status_code} {(r.text[:200] if r is not None else '')}")
        return
    try:
        akislar = r.json()["data"]["dataflows"]
    except Exception as ex:
        yaz(f"Liste çözülemedi: {ex}; {r.text[:300]}")
        return
    yaz(f"{len(akislar)} veri seti")
    anahtar = re.compile(r"leading|composite|key economic|unit labour|house price|interest rate|wage|earnings|employment|unemployment|"
                         r"consumer price|industrial production|business|confidence|trade|balance of payments|productivity", re.I)
    secilen = []
    for d in akislar:
        ad = d.get("name") or ""
        if anahtar.search(ad):
            secilen.append((d.get("agencyID", ""), d["id"], d.get("version", ""), ad))
            yaz(f"  {d.get('agencyID','')},{d['id']},{d.get('version','')}: {ad}")
    HEDEF = ["DF_CLI", "DF_BTS", "DF_HOUSE_PRICES", "DF_RHPI_TARGET", "DF_BOP", "DF_PRICES_C2018_ALL", "DF_QNA_BY_ACTIVITY_EMPDC", "DF_LFS_INDIC"]
    for ajans, kod, surum, ad in [s for s in secilen if s[1].split("@")[-1] in HEDEF]:
        yaz(f"\n--- OECD {kod}: {ad} (Türkiye, son gözlem) ---")
        boyut = 11
        for deneme in range(3):
            anahtar_ = ".".join(["TUR"] + [""] * (boyut - 1)) if kod.startswith("DSD_STES") is False else "TUR" + "." * (boyut - 1)
            r, hata = al(OECD + f"data/{ajans},{kod},{surum}/{anahtar_}", params={"lastNObservations": "1", "format": "csvfile"}, zaman=90)
            if r is not None and r.status_code == 403:
                m = re.search(r"expecting (\d+) got", r.text)
                if m and int(m.group(1)) != boyut:
                    boyut = int(m.group(1))
                    continue
            break
        if r is None or r.status_code != 200:
            yaz(f"  alınamadı: {hata or r.status_code} {(r.text[:160] if r is not None else '')}")
            continue
        satirlar = r.text.splitlines()
        yaz(f"  {len(satirlar) - 1} satır; başlık: {satirlar[0][:300] if satirlar else ''}")
        for s in satirlar[1:40]:
            yaz("  " + s[:300])


for f in (bis, oecd):
    try:
        f()
    except Exception as ex:
        yaz(f"{f.__name__} hata: {type(ex).__name__}: {ex}")
open("data/turkiye_kesif.txt", "w", encoding="utf-8").write("\n".join(CIKTI))
