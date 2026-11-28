"""UBL-TR (GİB e-Fatura) XML dosyalarını okuma."""
from __future__ import annotations

import datetime as dt
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

NS = {
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
}


@dataclass
class Fatura:
    no: str
    uuid: str
    tarih: dt.date
    satici_vkn: str
    satici_ad: str
    alici_vkn: str
    alici_ad: str
    matrah: float
    kdv: float
    toplam: float
    kalemler: list[tuple[str, float]] = field(default_factory=list)

    def alis_mi(self, sirket_vkn: str) -> bool:
        """Şirket faturada alıcıysa alış faturasıdır."""
        return self.alici_vkn == sirket_vkn

    def karsi_taraf(self, sirket_vkn: str) -> str:
        return self.satici_ad if self.alis_mi(sirket_vkn) else self.alici_ad


def _metin(kok, yol: str) -> str:
    el = kok.find(yol, NS)
    return el.text.strip() if el is not None and el.text else ""


def _sayi(kok, yol: str) -> float:
    m = _metin(kok, yol)
    return float(m) if m else 0.0


def _taraf(kok, etiket: str) -> tuple[str, str]:
    parti = kok.find(f"cac:{etiket}/cac:Party", NS)
    if parti is None:
        return "", ""
    kimlik = ""
    for pid in parti.findall("cac:PartyIdentification/cbc:ID", NS):
        if pid.get("schemeID") in ("VKN", "TCKN"):
            kimlik = (pid.text or "").strip()
            break
    ad = _metin(parti, "cac:PartyName/cbc:Name")
    if not ad:  # Şahıslarda ad soyad ayrı alanlarda olabilir
        ad = f"{_metin(parti, 'cac:Person/cbc:FirstName')} {_metin(parti, 'cac:Person/cbc:FamilyName')}".strip()
    return kimlik, ad


def oku(kaynak) -> Fatura:
    """Dosya yolu, dosya nesnesi ya da bytes kabul eder."""
    if isinstance(kaynak, (bytes, bytearray)):
        kok = ET.fromstring(kaynak)
    elif hasattr(kaynak, "read"):
        kok = ET.fromstring(kaynak.read())
    else:
        kok = ET.parse(kaynak).getroot()

    satici_vkn, satici_ad = _taraf(kok, "AccountingSupplierParty")
    alici_vkn, alici_ad = _taraf(kok, "AccountingCustomerParty")
    kalemler = [
        (_metin(satir, "cac:Item/cbc:Name"), _sayi(satir, "cbc:LineExtensionAmount"))
        for satir in kok.findall("cac:InvoiceLine", NS)
    ]
    return Fatura(
        no=_metin(kok, "cbc:ID"),
        uuid=_metin(kok, "cbc:UUID"),
        tarih=dt.date.fromisoformat(_metin(kok, "cbc:IssueDate")),
        satici_vkn=satici_vkn,
        satici_ad=satici_ad,
        alici_vkn=alici_vkn,
        alici_ad=alici_ad,
        matrah=_sayi(kok, "cac:LegalMonetaryTotal/cbc:TaxExclusiveAmount"),
        kdv=_sayi(kok, "cac:TaxTotal/cbc:TaxAmount"),
        toplam=_sayi(kok, "cac:LegalMonetaryTotal/cbc:PayableAmount"),
        kalemler=kalemler,
    )
