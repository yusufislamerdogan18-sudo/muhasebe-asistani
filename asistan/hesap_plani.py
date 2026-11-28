"""Tekdüzen Hesap Planı'ndan bu projede kullanılan hesaplar.

Gerçek planda yüzlerce hesap var; prototip için en sık kullanılan ana hesaplar yeterli.
"""

HESAPLAR = {
    "102": "Bankalar",
    "108": "Diğer Hazır Değerler",
    "120": "Alıcılar",
    "131": "Ortaklardan Alacaklar",
    "153": "Ticari Mallar",
    "191": "İndirilecek KDV",
    "300": "Banka Kredileri",
    "309": "Diğer Mali Borçlar",
    "320": "Satıcılar",
    "335": "Personele Borçlar",
    "360": "Ödenecek Vergi ve Fonlar",
    "361": "Ödenecek Sosyal Güvenlik Kesintileri",
    "391": "Hesaplanan KDV",
    "600": "Yurt İçi Satışlar",
    "642": "Faiz Gelirleri",
    "760": "Pazarlama Satış ve Dağıtım Giderleri",
    "770": "Genel Yönetim Giderleri",
    "780": "Finansman Giderleri",
}


def hesap_adi(kod: str) -> str:
    return HESAPLAR.get(kod, "Bilinmeyen hesap")


def etiket(kod: str) -> str:
    return f"{kod} {hesap_adi(kod)}"
