"""Gerçekçi ama tamamen uydurma (sentetik) banka hareketi ve e-fatura üretir.

Hiçbir gerçek kişi ya da şirket verisi kullanılmaz: bütün isimler, numaralar ve tutarlar
rastgele üretilir. Böylece proje KVKK açısından risk taşımadan geliştirilip paylaşılabilir.

Üretilen dosyalar:
  banka_gecmis_etiketli.xlsx  Ağustos-Ekim 2026, işlem türü (Kategori) sütunuyla -> modelin eğitimi
  banka_kasim.xlsx            Kasım 2026, etiketsiz -> asistanın kayıt önereceği ay
  kasim_cevap_anahtari.csv    Kasım hareketlerinin doğru türleri -> doğruluk ölçümü
  efatura/*.xml               UBL-TR biçiminde alış ve satış e-faturaları
"""
from __future__ import annotations

import calendar
import datetime as dt
import random
import uuid
from pathlib import Path
from xml.sax.saxutils import escape

import pandas as pd

from .kimlik import vkn_tamamla

YIL = 2026
AY_ADI = {8: "AĞUSTOS", 9: "EYLÜL", 10: "EKİM", 11: "KASIM"}
ACILIS_BAKIYESI = 350_000.0

SIRKET = {"ad": "Örnek Gıda Ticaret Ltd. Şti.", "kisa": "ÖRNEK GIDA", "vkn": vkn_tamamla("012345678")}

TEDARIKCILER = [
    {"ad": "Akdeniz Un Sanayi A.Ş.", "kisa": "AKDENİZ UN", "on": "AKD", "vkn": vkn_tamamla("102938475"),
     "kalemler": ["Buğday unu 50 kg", "Kepekli un 25 kg"], "kdv": 1},
    {"ad": "Kuzey Ambalaj Ltd. Şti.", "kisa": "KUZEY AMBALAJ", "on": "KZA", "vkn": vkn_tamamla("564738291"),
     "kalemler": ["Karton koli", "Streç film"], "kdv": 20},
    {"ad": "Ege Yağ Gıda Ltd. Şti.", "kisa": "EGE YAĞ", "on": "EGY", "vkn": vkn_tamamla("384756102"),
     "kalemler": ["Zeytinyağı 5 lt", "Ayçiçek yağı 18 lt"], "kdv": 1},
    {"ad": "Pera Reklam Ajansı Ltd. Şti.", "kisa": "PERA REKLAM", "on": "PRA", "vkn": vkn_tamamla("920384756"),
     "kalemler": ["Sosyal medya reklam hizmeti"], "kdv": 20},
    {"ad": "Parlak Temizlik Hizmetleri Ltd. Şti.", "kisa": "PARLAK TEMİZLİK", "on": "PTH", "vkn": vkn_tamamla("475610293"),
     "kalemler": ["Ofis temizlik hizmeti"], "kdv": 20},
]

MUSTERILER = [
    {"ad": "Yıldız Market Ltd. Şti.", "kisa": "YILDIZ MARKET", "vkn": vkn_tamamla("610293847")},
    {"ad": "Atlas Otel A.Ş.", "kisa": "ATLAS OTEL", "vkn": vkn_tamamla("293847561")},
    {"ad": "Deniz Kafe Gıda Ltd. Şti.", "kisa": "DENİZ KAFE", "vkn": vkn_tamamla("847561029")},
    {"ad": "Mavi Lokanta Ltd. Şti.", "kisa": "MAVİ LOKANTA", "vkn": vkn_tamamla("756102938")},
    {"ad": "Güneş Pastanesi A.Ş.", "kisa": "GÜNEŞ PASTANESİ", "vkn": vkn_tamamla("138475620")},
]

PERSONEL = ["AHMET YILMAZ", "ZEYNEP KAYA", "MEHMET DEMİR", "ELİF ŞAHİN"]
YENI_PERSONEL = "BURAK ÇELİK"   # Kasım'da işe başladı; geçmişte hiç görülmedi
EV_SAHIBI = "HÜSEYİN ÖZTÜRK"
ORTAK = "CAN ARSLAN"
YENI_KISI = "SELİN AYDIN"        # Kasım'da ilk kez para gönderilen kişi (ortağın yakını)

# Her işlem türü için açıklama kalıpları. "test" kalıpları yalnızca Kasım'da kullanılır;
# böylece model, eğitimde hiç görmediği yazımlarla da sınanır.
SABLONLAR = {
    "MAAS": {"egitim": ["MAAŞ ÖDEMESİ {per}", "EFT GİDEN {per} MAAŞ {ay}", "FAST {per}"],
             "test": ["PERSONEL ÜCRET {per}", "FAST {per}"]},
    "KIRA": {"egitim": ["EFT GİDEN {ev} KİRA {ay}", "HAVALE {ev} {ay} AYI KİRASI", "FAST {ev}"],
             "test": ["EFT {ev} İŞYERİ KİRA BEDELİ"]},
    "SGK": {"egitim": ["SGK PRİM ÖDEMESİ {ay}", "SOSYAL GÜVENLİK KURUMU PRİM TAHSİLATI"],
            "test": ["SGK 5510 PRİM BORCU {no}"]},
    "VERGI": {"egitim": ["GİB VERGİ ÖDEMESİ KDV {ay}", "VERGİ ÖDEMESİ MUHTASAR {ay}", "GİB DAMGA VERGİSİ"],
              "test": ["İNTERNET VERGİ DAİRESİ ÖDEME {no}"]},
    "FATURA_GIDER": {"egitim": ["MAVİ ENERJİ ELEKTRİK FATURA {no}", "BOĞAZ GAZ DOĞALGAZ FATURA {no}",
                                "TELEKOM FATURA ÖDEMESİ {no}", "BELEDİYE SU FATURASI {no}", "İNTERNET FATURA {no}"],
                     "test": ["MAVİ ENERJİ SATIŞ {no}"]},
    "TEDARIKCI": {"egitim": ["EFT GİDEN {ted} FT {fatno}", "HAVALE {ted} CARİ ÖDEME", "{ted} FATURA ÖDEMESİ"],
                  "test": ["FAST {ted}"]},
    "TAHSILAT": {"egitim": ["GELEN EFT {mus} FT {fatno}", "HAVALE GELEN {mus}", "{mus} CARİ TAHSİLAT"],
                 "test": ["FAST GELEN {mus}"]},
    "POS": {"egitim": ["POS GÜN SONU {tarih}", "ÜYE İŞYERİ POS ALACAK {tarih}"],
            "test": ["SANAL POS TAHSİLAT {tarih}"]},
    "BANKA_MASRAF": {"egitim": ["EFT ÜCRETİ", "HESAP İŞLETİM ÜCRETİ", "HAVALE MASRAFI BSMV", "POS KOMİSYONU"],
                     "test": ["KOMİSYON TAHSİLATI {no}"]},
    "KREDI": {"egitim": ["KREDİ TAKSİT ÖDEMESİ {no}", "TİCARİ KREDİ ANAPARA FAİZ"],
              "test": ["KREDİ TAKSİT TAHSİLATI {no}"]},
    "FAIZ": {"egitim": ["MEVDUAT FAİZ GELİRİ", "VADELİ HESAP FAİZİ"],
             "test": ["FAİZ TAHAKKUKU MEVDUAT"]},
    "KART": {"egitim": ["KREDİ KARTI BORÇ ÖDEMESİ", "ŞİRKET KARTI EKSTRE ÖDEMESİ"],
             "test": ["KART BORCU ÖDEME {no}"]},
    "ORTAK": {"egitim": ["EFT GİDEN {ortak} ŞAHSİ", "FAST {ortak}", "HAVALE {ortak} ORTAK CARİ"],
              "test": ["FAST {ortak}"]},
    "REKLAM": {"egitim": ["SOSYAL MEDYA REKLAM ÖDEMESİ", "DİJİTAL REKLAM HARCAMASI"],
               "test": ["İNTERNET REKLAM ÖDEMESİ"]},
}

_SADE = str.maketrans("İŞĞÜÖÇışğüöç", "ISGUOCisguoc")


def _gurultu(r: random.Random, metin: str) -> str:
    """Bankaların tutarsız yazımını taklit eder: Türkçe karakter kaybı, küçük harf."""
    if r.random() < 0.3:
        metin = metin.translate(_SADE)
    if r.random() < 0.1:
        metin = metin.translate(_SADE).lower()
    return metin


def _is_gunleri(ay: int) -> list[int]:
    son = calendar.monthrange(YIL, ay)[1]
    return [g for g in range(1, son + 1) if dt.date(YIL, ay, g).weekday() < 5]


def _fatura_xml(no: str, uid: str, tarih: dt.date, satici: dict, alici: dict,
                kalemler: list[tuple[str, float]], kdv_orani: int) -> tuple[str, float]:
    matrah = round(sum(t for _, t in kalemler), 2)
    kdv = round(matrah * kdv_orani / 100, 2)
    toplam = round(matrah + kdv, 2)

    def taraf(etiket: str, p: dict) -> str:
        return (f"<cac:{etiket}><cac:Party><cac:PartyIdentification><cbc:ID schemeID=\"VKN\">{p['vkn']}</cbc:ID>"
                f"</cac:PartyIdentification><cac:PartyName><cbc:Name>{escape(p['ad'])}</cbc:Name></cac:PartyName>"
                f"</cac:Party></cac:{etiket}>")

    satirlar = "".join(
        f"""
  <cac:InvoiceLine>
    <cbc:ID>{i}</cbc:ID>
    <cbc:InvoicedQuantity unitCode="C62">1</cbc:InvoicedQuantity>
    <cbc:LineExtensionAmount currencyID="TRY">{t:.2f}</cbc:LineExtensionAmount>
    <cac:Item><cbc:Name>{escape(ad)}</cbc:Name></cac:Item>
    <cac:Price><cbc:PriceAmount currencyID="TRY">{t:.2f}</cbc:PriceAmount></cac:Price>
  </cac:InvoiceLine>"""
        for i, (ad, t) in enumerate(kalemler, 1)
    )
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
         xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
         xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
  <cbc:UBLVersionID>2.1</cbc:UBLVersionID>
  <cbc:CustomizationID>TR1.2</cbc:CustomizationID>
  <cbc:ProfileID>TICARIFATURA</cbc:ProfileID>
  <cbc:ID>{no}</cbc:ID>
  <cbc:CopyIndicator>false</cbc:CopyIndicator>
  <cbc:UUID>{uid}</cbc:UUID>
  <cbc:IssueDate>{tarih.isoformat()}</cbc:IssueDate>
  <cbc:InvoiceTypeCode>SATIS</cbc:InvoiceTypeCode>
  <cbc:DocumentCurrencyCode>TRY</cbc:DocumentCurrencyCode>
  {taraf("AccountingSupplierParty", satici)}
  {taraf("AccountingCustomerParty", alici)}
  <cac:TaxTotal>
    <cbc:TaxAmount currencyID="TRY">{kdv:.2f}</cbc:TaxAmount>
    <cac:TaxSubtotal>
      <cbc:TaxableAmount currencyID="TRY">{matrah:.2f}</cbc:TaxableAmount>
      <cbc:TaxAmount currencyID="TRY">{kdv:.2f}</cbc:TaxAmount>
      <cbc:Percent>{kdv_orani}</cbc:Percent>
      <cac:TaxCategory><cac:TaxScheme><cbc:Name>KDV</cbc:Name><cbc:TaxTypeCode>0015</cbc:TaxTypeCode></cac:TaxScheme></cac:TaxCategory>
    </cac:TaxSubtotal>
  </cac:TaxTotal>
  <cac:LegalMonetaryTotal>
    <cbc:LineExtensionAmount currencyID="TRY">{matrah:.2f}</cbc:LineExtensionAmount>
    <cbc:TaxExclusiveAmount currencyID="TRY">{matrah:.2f}</cbc:TaxExclusiveAmount>
    <cbc:TaxInclusiveAmount currencyID="TRY">{toplam:.2f}</cbc:TaxInclusiveAmount>
    <cbc:PayableAmount currencyID="TRY">{toplam:.2f}</cbc:PayableAmount>
  </cac:LegalMonetaryTotal>{satirlar}
</Invoice>
"""
    return xml, toplam


def _faturalar(r: random.Random) -> tuple[list[dict], list[dict]]:
    """Kasım'da ödenecek alış faturaları ve tahsil edilecek satış faturaları."""
    alis, satis = [], []
    for t in TEDARIKCILER:
        tarih = dt.date(YIL, 10, 20) + dt.timedelta(days=r.randint(0, 20))
        kalemler = [(ad, round(r.uniform(2_000, 25_000), 2)) for ad in t["kalemler"]]
        no = f"{t['on']}{YIL}{r.randint(1, 999_999):09d}"
        uid = str(uuid.UUID(int=r.getrandbits(128), version=4))
        xml, toplam = _fatura_xml(no, uid, tarih, t, SIRKET, kalemler, t["kdv"])
        alis.append({"no": no, "tarih": tarih, "toplam": toplam, "xml": xml, "kisa": t["kisa"]})
    for m in r.sample(MUSTERILER, 5) + [r.choice(MUSTERILER)]:
        tarih = dt.date(YIL, 10, 25) + dt.timedelta(days=r.randint(0, 20))
        kalemler = [("Toptan gıda ürünleri", round(r.uniform(8_000, 60_000), 2))]
        no = f"ORN{YIL}{r.randint(1, 999_999):09d}"
        uid = str(uuid.UUID(int=r.getrandbits(128), version=4))
        xml, toplam = _fatura_xml(no, uid, tarih, SIRKET, m, kalemler, r.choice([1, 10, 20]))
        satis.append({"no": no, "tarih": tarih, "toplam": toplam, "xml": xml, "kisa": m["kisa"]})
    return alis, satis


def _ay(r: random.Random, ay: int, test: bool, alis=(), satis=()) -> list[dict]:
    gunler = _is_gunleri(ay)
    hareketler: list[dict] = []
    ayadi = AY_ADI[ay]

    def sablon(kat: str) -> str:
        s = SABLONLAR[kat]
        if test and r.random() < 0.5:
            return r.choice(s["test"])
        return r.choice(s["egitim"])

    def ekle(gun: int, kat: str, tutar: float, metin: str | None = None, **ctx) -> None:
        ctx.setdefault("ay", ayadi)
        ctx.setdefault("no", str(r.randint(100_000, 999_999)))
        ctx.setdefault("fatno", f"{r.choice(['A', 'B', 'F'])}{r.randint(1000, 9999)}")
        ctx.setdefault("tarih", f"{gun:02d}{ay:02d}")
        ctx.setdefault("per", r.choice(PERSONEL))
        ctx.setdefault("ev", EV_SAHIBI)
        ctx.setdefault("ortak", ORTAK)
        ctx.setdefault("ted", r.choice(TEDARIKCILER)["kisa"])
        ctx.setdefault("mus", r.choice(MUSTERILER)["kisa"])
        metin = (metin or sablon(kat)).format(**ctx)
        hareketler.append({"tarih": dt.date(YIL, ay, gun), "aciklama": _gurultu(r, metin),
                           "tutar": round(tutar, 2), "kategori": kat})

    # Maaşlar ayın son iş günlerinde
    for p in PERSONEL:
        ekle(r.choice(gunler[-2:]), "MAAS", -r.uniform(28_000, 45_000), per=p)
    if test:
        ekle(gunler[-1], "MAAS", -30_000, metin="FAST {per}", per=YENI_PERSONEL)

    ekle(r.choice(gunler[:5]), "KIRA", -45_000)
    ekle(r.choice(gunler[15:20]), "SGK", -r.uniform(38_000, 42_000))
    for _ in range(r.randint(2, 3)):
        ekle(r.choice(gunler[15:]), "VERGI", -r.uniform(3_000, 30_000))
    for _ in range(4):
        ekle(r.choice(gunler), "FATURA_GIDER", -r.uniform(600, 6_000))
    for _ in range(r.randint(10, 14)):
        ekle(r.choice(gunler), "BANKA_MASRAF", -r.uniform(5, 250))
    for _ in range(r.randint(10, 14)):
        ekle(r.choice(gunler), "POS", r.uniform(3_000, 15_000))
    ekle(r.choice(gunler[:10]), "KREDI", -r.uniform(18_000, 22_000))
    ekle(gunler[-1], "FAIZ", r.uniform(800, 2_500))
    ekle(r.choice(gunler[10:]), "KART", -r.uniform(5_000, 20_000))
    ekle(r.choice(gunler), "ORTAK", -r.uniform(10_000, 40_000))
    if r.random() < 0.7:
        ekle(r.choice(gunler), "REKLAM", -r.uniform(1_000, 6_000))
    if test:
        ekle(r.choice(gunler), "ORTAK", -15_000, metin="EFT GİDEN {kisi}", kisi=YENI_KISI)

    if not test:
        for _ in range(8):
            ekle(r.choice(gunler), "TEDARIKCI", -r.uniform(5_000, 60_000))
        for _ in range(12):
            ekle(r.choice(gunler), "TAHSILAT", r.uniform(8_000, 70_000))
    else:
        # Faturası olan ödemeler/tahsilatlar: tutar faturanın genel toplamına eşit
        for f in alis:
            uygun = [g for g in gunler if dt.date(YIL, ay, g) >= f["tarih"]]
            ekle(r.choice(uygun), "TEDARIKCI", -f["toplam"], ted=f["kisa"], fatno=f["no"])
        for f in satis:
            uygun = [g for g in gunler if dt.date(YIL, ay, g) >= f["tarih"]]
            ekle(r.choice(uygun), "TAHSILAT", f["toplam"], mus=f["kisa"], fatno=f["no"])
        # Faturasız kısmi ödemeler: yalnızca isimden tanınabilir
        for _ in range(2):
            ekle(r.choice(gunler), "TEDARIKCI", -r.uniform(5_000, 30_000))
        for _ in range(5):
            ekle(r.choice(gunler), "TAHSILAT", r.uniform(5_000, 40_000))
    return hareketler


def _yaz_banka(hareketler: list[dict], yol: Path, etiketli: bool) -> pd.DataFrame:
    df = pd.DataFrame(hareketler).sort_values("tarih", kind="stable").reset_index(drop=True)
    df["bakiye"] = (ACILIS_BAKIYESI + df["tutar"].cumsum()).round(2)
    cikti = pd.DataFrame({
        "Tarih": df["tarih"].map(lambda d: d.strftime("%d.%m.%Y")),
        "Açıklama": df["aciklama"],
        "Tutar": df["tutar"],
        "Bakiye": df["bakiye"],
    })
    if etiketli:
        cikti["Kategori"] = df["kategori"]
    cikti.to_excel(yol, index=False)
    return df


def uret(klasor: Path | str, tohum: int = 42) -> Path:
    """Örnek veri setini `klasor` içine yazar. Aynı tohum her zaman aynı veriyi üretir."""
    klasor = Path(klasor)
    fatura_klasoru = klasor / "efatura"
    fatura_klasoru.mkdir(parents=True, exist_ok=True)
    for eski in fatura_klasoru.glob("*.xml"):
        eski.unlink()

    r = random.Random(tohum)
    gecmis: list[dict] = []
    for ay in (8, 9, 10):
        gecmis += _ay(r, ay, test=False)
    alis, satis = _faturalar(r)
    for f in alis + satis:
        (fatura_klasoru / f"{f['no']}.xml").write_text(f["xml"], encoding="utf-8")
    kasim = _ay(r, 11, test=True, alis=alis, satis=satis)

    _yaz_banka(gecmis, klasor / "banka_gecmis_etiketli.xlsx", etiketli=True)
    df = _yaz_banka(kasim, klasor / "banka_kasim.xlsx", etiketli=False)
    pd.DataFrame({"sira": range(1, len(df) + 1), "kategori": df["kategori"]}).to_csv(
        klasor / "kasim_cevap_anahtari.csv", index=False)
    return klasor


if __name__ == "__main__":
    hedef = Path(__file__).resolve().parent.parent / "veri" / "ornek"
    uret(hedef)
    print(f"Örnek veri üretildi: {hedef}")
