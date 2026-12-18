"""TÜİK SDMX veri akışlarının profilini çıkarır: boyutlar, sıklık, seri ve satır sayısı, bölge (il) kırılımı, yanıt süresi.
Sadece okur, panele veri eklemez. Sonuç: data/tuik_profil.csv. Kaldığı yerden devam eder (tamamlanan akışlar atlanır).
Anahtar yalnızca TUIK_SDMX_API_KEY ortam değişkeninden okunur ve hiçbir yere yazdırılmaz."""
import csv, io, os, re, sys, time
import xml.etree.ElementTree as ET
import requests

TOKEN_URL = "https://giris.tuik.gov.tr/realms/web/protocol/openid-connect/token"
TABAN = "https://nsiws.tuik.gov.tr/rest/"
KATALOG, CIKTI = "data/tuik_katalog.csv", "data/tuik_profil.csv"
SURE = int(os.environ.get("PROFIL_SURE_DK", "50")) * 60   # toplam çalışma süresi
AKIS_ZAMAN = 90                                           # tek istek için saniye
BASLANGIC = os.environ.get("PROFIL_BASLANGIC", "2023")    # veri çekiminde ilk yıl: dönem sayısı ve boyutu sınırlı kalsın
SUTUN = ["id", "ad_tr", "durum", "boyutlar", "boyut_sayisi", "siklik", "bolge_kod_sayisi", "il_kirilimi", "seri_sayisi",
         "satir", "ilk_donem", "son_donem", "bayt", "yapi_sn", "veri_sn", "not"]
YAPI_DISI = {"STRUCTURE", "STRUCTURE_ID", "ACTION", "TIME_PERIOD", "OBS_VALUE", "UNIT_MEASURE", "OBS_STATUS", "DECIMAL",
             "TIME_FORMAT", "UNIT_MULT", "CONF_STATUS", "OBS_CONF", "OBS_PRE_BREAK"}
ad = lambda e: e.tag.split("}")[-1]


def token(oturum, anahtar):
    r = oturum.post(TOKEN_URL, data={"grant_type": "password", "client_id": "nsi-ws-consumer", "api_key": anahtar}, timeout=30)
    if r.status_code != 200:
        sys.exit(f"Token alınamadı (HTTP {r.status_code}).")
    return r.json()["access_token"]


def al(oturum, tok, yol, params=None, accept=None):
    baslik = {"Authorization": f"Bearer {tok[0]}"}
    if accept:
        baslik["Accept"] = accept
    son = "başarısız"
    for i in range(2):
        try:
            r = oturum.get(TABAN + yol, params=params, headers=baslik, timeout=(20, AKIS_ZAMAN))
        except requests.exceptions.RequestException as ex:
            son = type(ex).__name__
            time.sleep(3)
            continue
        if r.status_code == 401:
            tok[0] = token(oturum, tok[1])
            baslik["Authorization"] = f"Bearer {tok[0]}"
            continue
        if r.status_code in (429, 500, 502, 503, 504):
            son = f"HTTP {r.status_code}"
            time.sleep(5)
            continue
        return r, ("" if r.status_code == 200 else f"HTTP {r.status_code}")
    return None, son


def yapi(xml):
    kok = ET.fromstring(xml)
    sira, liste = [], {}
    for e in kok.iter():
        if ad(e) == "Dimension" and e.attrib.get("id") and e.attrib["id"] != "TIME_PERIOD":
            sira.append(e.attrib["id"])
            for x in e.iter():
                if ad(x) == "Enumeration":
                    for r in x:
                        liste[e.attrib["id"]] = r.attrib.get("id")
        elif ad(e) == "Codelist" and e.attrib.get("id"):
            liste.setdefault("_kod", {})[e.attrib["id"]] = [c.attrib.get("id", "") for c in e if ad(c) == "Code"]
    return sira, liste


def profil(oturum, tok, akis):
    s = {k: "" for k in SUTUN}
    s["id"], s["ad_tr"] = akis["id"], akis["ad_tr"]
    t0 = time.time()
    r, hata = al(oturum, tok, f"dataflow/TR/{akis['id']}/latest", params={"references": "descendants"})
    s["yapi_sn"] = round(time.time() - t0, 1)
    if r is None or hata:
        s["durum"], s["not"] = "yapı alınamadı", hata
        return s
    try:
        sira, liste = yapi(r.content)
    except ET.ParseError:
        s["durum"], s["not"] = "yapı okunamadı", ""
        return s
    s["boyutlar"] = " ".join(sira)
    s["boyut_sayisi"] = len(sira)
    kodlar = liste.get("_kod", {})
    if "REF_AREA" in liste and liste["REF_AREA"] in kodlar:
        k = kodlar[liste["REF_AREA"]]
        s["bolge_kod_sayisi"] = len(k)
        # 81 il ya da il düzeyinde bölge kodu (NUTS-3 ya da plaka) varsa harita için aday
        s["il_kirilimi"] = int(len(k) >= 70)
    t0 = time.time()
    r, hata = al(oturum, tok, f"data/{akis['id']}/all", params={"startPeriod": BASLANGIC}, accept="application/vnd.sdmx.data+csv;version=2.0")
    s["veri_sn"] = round(time.time() - t0, 1)
    if r is None or hata:
        s["durum"], s["not"] = "veri alınamadı", hata
        return s
    s["bayt"] = len(r.content)
    satir = list(csv.DictReader(io.StringIO(r.content.decode("utf-8", errors="replace"))))
    s["satir"] = len(satir)
    if not satir:
        s["durum"] = "boş"
        return s
    sut = [c for c in satir[0] if c not in YAPI_DISI]
    seriler = {tuple(x.get(c, "") for c in sut) for x in satir}
    donemler = sorted({x.get("TIME_PERIOD", "") for x in satir if x.get("TIME_PERIOD")})
    s["seri_sayisi"] = len(seriler)
    s["ilk_donem"], s["son_donem"] = (donemler[0], donemler[-1]) if donemler else ("", "")
    s["siklik"] = " ".join(sorted({x.get("FREQ", "") for x in satir if x.get("FREQ")}))
    if s["bolge_kod_sayisi"] == "" and "REF_AREA" in satir[0]:
        b = {x.get("REF_AREA", "") for x in satir}
        s["bolge_kod_sayisi"] = len(b)
        s["il_kirilimi"] = int(len(b) >= 70)
    s["durum"] = "tamam"
    return s


def main():
    anahtar = os.environ.get("TUIK_SDMX_API_KEY", "").strip()
    if not anahtar:
        sys.exit("TUIK_SDMX_API_KEY bulunamadı.")
    akislar = list(csv.DictReader(open(KATALOG, encoding="utf-8")))
    biten = {}
    if os.path.exists(CIKTI):
        for s in csv.DictReader(open(CIKTI, encoding="utf-8")):
            biten[s["id"]] = s
    oturum = requests.Session()
    tok = [token(oturum, anahtar), anahtar]
    bas, yeni = time.time(), 0
    # tamamlanmamışlar ve hatalılar yeniden denenir; tamam ve boş olanlar atlanır
    bekleyen = [a for a in akislar if biten.get(a["id"], {}).get("durum") not in ("tamam", "boş")]
    print(f"{len(akislar)} akış, {len(akislar) - len(bekleyen)} tanesi daha önce işlendi, {len(bekleyen)} bekliyor")
    for a in bekleyen:
        if time.time() - bas > SURE:
            print("Süre doldu, kalanlar sonraki çalışmada işlenecek.")
            break
        s = profil(oturum, tok, a)
        biten[a["id"]] = s
        yeni += 1
        print(f"  {a['id']}: {s['durum']} seri={s['seri_sayisi']} satir={s['satir']} il={s['il_kirilimi']} {s['veri_sn']}sn {s['not']}")
        if yeni % 10 == 0:
            yaz(akislar, biten)
    yaz(akislar, biten)
    d = [biten[a["id"]]["durum"] for a in akislar if a["id"] in biten]
    print("Özet:", {k: d.count(k) for k in sorted(set(d))}, "| il kırılımlı:", sum(1 for a in akislar if str(biten.get(a["id"], {}).get("il_kirilimi")) == "1"))


def yaz(akislar, biten):
    with open(CIKTI, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=SUTUN)
        w.writeheader()
        for a in akislar:
            if a["id"] in biten:
                w.writerow({k: biten[a["id"]].get(k, "") for k in SUTUN})


if __name__ == "__main__":
    main()
