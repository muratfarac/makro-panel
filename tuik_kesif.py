"""TÜİK SDMX servisindeki veri akışlarının (dataflow) listesini data/tuik_katalog.csv dosyasına yazar.
Anahtar ortam değişkeninden okunur (TUIK_SDMX_API_KEY), hiçbir yere yazdırılmaz."""
import csv, os, sys
import xml.etree.ElementTree as ET
import requests

TOKEN_URL = "https://giris.tuik.gov.tr/realms/web/protocol/openid-connect/token"
TABAN = "https://nsiws.tuik.gov.tr/rest/"
ANAHTAR_KELIMELER = ["işgücü", "isgucu", "atıl", "istihdam", "işsiz", "kayıt dışı", "kayitdisi", "ücret", "çalış", "labour", "labor", "employ", "unemploy", "informal"]


def token_al(anahtar):
    r = requests.post(TOKEN_URL, data={"grant_type": "password", "client_id": "nsi-ws-consumer", "api_key": anahtar}, timeout=30)
    if r.status_code != 200:
        sys.exit(f"Token alınamadı (HTTP {r.status_code}). Anahtar yanlış ya da süresi dolmuş olabilir.")
    try:
        return r.json()["access_token"]
    except Exception:
        sys.exit("Token yanıtı beklenen biçimde değil.")


def katalog_ayristir(xml_metni):
    kok = ET.fromstring(xml_metni)
    sonuc = []
    for d in kok.iter():
        if d.tag.split("}")[-1] != "Dataflow":
            continue
        ad = {}
        for c in d:
            if c.tag.split("}")[-1] == "Name":
                ad[c.attrib.get("{http://www.w3.org/XML/1998/namespace}lang", "?")] = (c.text or "").strip()
        sonuc.append(dict(id=d.attrib.get("id", ""), kurum=d.attrib.get("agencyID", ""), surum=d.attrib.get("version", ""),
                          ad_tr=ad.get("tr", ""), ad_en=ad.get("en", "")))
    return sonuc


def main():
    anahtar = os.environ.get("TUIK_SDMX_API_KEY", "").strip()
    if not anahtar:
        sys.exit("TUIK_SDMX_API_KEY bulunamadı. GitHub'da Settings > Secrets and variables > Actions altında bu adla ekleyin.")
    tok = token_al(anahtar)
    r = requests.get(TABAN + "dataflow/TR/all/latest", headers={"Authorization": f"Bearer {tok}"}, timeout=90)
    if r.status_code != 200:
        sys.exit(f"Katalog alınamadı (HTTP {r.status_code}).")
    akislar = katalog_ayristir(r.content)
    os.makedirs("data", exist_ok=True)
    with open("data/tuik_katalog.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "kurum", "surum", "ad_tr", "ad_en", "ilgili"])
        for a in sorted(akislar, key=lambda x: x["id"]):
            metin = (a["ad_tr"] + " " + a["ad_en"]).lower()
            w.writerow([a["id"], a["kurum"], a["surum"], a["ad_tr"], a["ad_en"], int(any(k in metin for k in ANAHTAR_KELIMELER))])
    ilgili = [a for a in akislar if any(k in (a["ad_tr"] + " " + a["ad_en"]).lower() for k in ANAHTAR_KELIMELER)]
    print(f"TÜİK katalog: {len(akislar)} veri akışı, {len(ilgili)} tanesi işgücü ile ilgili görünüyor.")
    for a in ilgili[:40]:
        print("  ", a["id"], "|", a["ad_tr"][:90])
    try:
        import tuik_ornek
        tuik_ornek.main(tok)
    except Exception as ex:
        print("Örnek özeti yazılamadı:", type(ex).__name__)


if __name__ == "__main__":
    main()
