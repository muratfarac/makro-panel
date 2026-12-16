"""Seçili TÜİK veri akışlarının boyutlarını, kodlarını (Türkçe etiketleriyle) ve örnek satırlarını data/tuik_ornek.txt dosyasına yazar.
Amaç: hangi serilerin panele alınacağını görmek. tuik_kesif.py tarafından çağrılır."""
import csv, io, sys
import xml.etree.ElementTree as ET
import requests

TABAN = "https://nsiws.tuik.gov.tr/rest/"
AKISLAR = [
    "DF_ISGUCU_AYLIK_TAMAMLAYICI_GOSTERGE_C", "DF_ISGUCU_AYLIK_TEMEL_ISGUCU_C", "DF_ISGUCU_AYLIK_FIIL_CALISMA_SURE_C",
    "DF_ISGUCU_CEYREK_TAMAMLAYICI_GOSTERGE_C", "DF_ISGUCU_CEYREK_SGK_KAYIT_C", "DF_ISGUCU_CEYREK_SEKTOR_ISTIHDAM_C",
    "DF_ISGUCU_CEYREK_TEMEL_ISGUCU_C", "DF_UCRETLI_CALISAN_ISTATISTIKLERI_C",
]
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"


def _ad(d):
    return d.split("}")[-1]


def yapi_ayristir(xml_metni):
    """(boyut -> kod listesi kimliği, boyut sırası, kod listeleri {id: {kod: ad_tr}}) döndürür."""
    kok = ET.fromstring(xml_metni)
    boyutlar, kodlar = [], {}
    for e in kok.iter():
        t = _ad(e.tag)
        if t in ("Dimension", "TimeDimension") and e.attrib.get("id"):
            liste = None
            for x in e.iter():
                if _ad(x.tag) == "Enumeration":
                    for r in x:
                        liste = r.attrib.get("id")
            boyutlar.append((e.attrib["id"], liste))
        elif t == "Codelist" and e.attrib.get("id"):
            sozluk = {}
            for c in e:
                if _ad(c.tag) == "Code":
                    ad = {n.attrib.get(XML_LANG, "?"): (n.text or "").strip() for n in c if _ad(n.tag) == "Name"}
                    sozluk[c.attrib.get("id", "")] = ad.get("tr") or ad.get("en") or ""
            kodlar[e.attrib["id"]] = sozluk
    return boyutlar, kodlar


def akis_ozeti(oturum, baslik, akis, ad):
    satir = [f"=== {akis} | {ad}"]
    r = oturum.get(TABAN + f"dataflow/TR/{akis}/latest", params={"references": "descendants"}, headers=baslik, timeout=90)
    boyutlar, kodlar = ([], {}) if r.status_code != 200 else yapi_ayristir(r.content)
    satir.append(f"yapı HTTP {r.status_code}; boyutlar: " + ", ".join(f"{b}->{l}" for b, l in boyutlar))
    h = dict(baslik, Accept="application/vnd.sdmx.data+csv;version=2.0")
    r = oturum.get(TABAN + f"data/{akis}/all", params={"startPeriod": "2024-01"}, headers=h, timeout=180)
    satir.append(f"veri HTTP {r.status_code}, {len(r.content)} bayt")
    if r.status_code != 200:
        satir.append("  " + r.text[:200].replace("\n", " "))
        return satir
    metin = r.content.decode("utf-8", errors="replace")
    okuyucu = list(csv.DictReader(io.StringIO(metin)))
    satir.append(f"satır sayısı: {len(okuyucu)}; sütunlar: {list(okuyucu[0].keys()) if okuyucu else '-'}")
    if not okuyucu:
        return satir
    for sutun in okuyucu[0].keys():
        if sutun in ("OBS_VALUE",):
            continue
        degerler = sorted({s[sutun] for s in okuyucu})
        liste = dict(boyutlar).get(sutun)
        sozluk = kodlar.get(liste, {}) if liste else {}
        gosterim = [f"{v}={sozluk[v]}" if v in sozluk and sozluk[v] else v for v in degerler[:25]]
        satir.append(f"  {sutun} ({len(degerler)} değer): " + " ; ".join(gosterim) + (" ..." if len(degerler) > 25 else ""))
    satir.append("  örnek satırlar:")
    for s in okuyucu[:3] + okuyucu[-2:]:
        satir.append("   " + " | ".join(f"{k}={v}" for k, v in s.items() if v))
    return satir


def main(token):
    baslik = {"Authorization": f"Bearer {token}"}
    oturum = requests.Session()
    adlar = {}
    try:
        for s in csv.DictReader(open("data/tuik_katalog.csv", encoding="utf-8")):
            adlar[s["id"]] = s["ad_tr"]
    except Exception:
        pass
    cikti = []
    for akis in AKISLAR:
        try:
            cikti += akis_ozeti(oturum, baslik, akis, adlar.get(akis, ""))
        except Exception as ex:
            cikti.append(f"=== {akis} | hata: {type(ex).__name__}")
        cikti.append("")
    with open("data/tuik_ornek.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(cikti))
    print(f"TÜİK örnek özeti yazıldı ({len(AKISLAR)} akış).")
