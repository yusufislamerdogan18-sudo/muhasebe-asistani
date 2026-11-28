"""Banka hareketlerinin işlem türleri (kategoriler) ve karşılık gelen hesaplar.

Model doğrudan hesap kodu değil, önce işlem türünü tahmin eder; hesap kodu türden gelir.
"yon": hareketin yönü. "giris" = hesaba para girişi, "cikis" = hesaptan para çıkışı.
"""

KATEGORILER = {
    "TAHSILAT": {"ad": "Müşteriden tahsilat", "hesap": "120", "yon": "giris"},
    "POS": {"ad": "POS tahsilatı", "hesap": "108", "yon": "giris"},
    "FAIZ": {"ad": "Mevduat faizi", "hesap": "642", "yon": "giris"},
    "TEDARIKCI": {"ad": "Tedarikçiye ödeme", "hesap": "320", "yon": "cikis"},
    "MAAS": {"ad": "Maaş ödemesi", "hesap": "335", "yon": "cikis"},
    "KIRA": {"ad": "Kira ödemesi", "hesap": "770", "yon": "cikis"},
    "SGK": {"ad": "SGK prim ödemesi", "hesap": "361", "yon": "cikis"},
    "VERGI": {"ad": "Vergi ödemesi", "hesap": "360", "yon": "cikis"},
    "FATURA_GIDER": {"ad": "Elektrik, su, doğalgaz, telefon", "hesap": "770", "yon": "cikis"},
    "BANKA_MASRAF": {"ad": "Banka masrafı / komisyon", "hesap": "780", "yon": "cikis"},
    "KREDI": {"ad": "Kredi taksiti", "hesap": "300", "yon": "cikis"},
    "KART": {"ad": "Kredi kartı borç ödemesi", "hesap": "309", "yon": "cikis"},
    "ORTAK": {"ad": "Ortağa para aktarımı", "hesap": "131", "yon": "cikis"},
    "REKLAM": {"ad": "Reklam gideri", "hesap": "760", "yon": "cikis"},
}

# Müşteriye sorulan WhatsApp mesajındaki butonlar (en olası cevaplar).
SORU_SECENEKLERI = {
    "cikis": ["KIRA", "MAAS", "TEDARIKCI", "ORTAK"],
    "giris": ["TAHSILAT", "POS"],
}


KISA_ADLAR = {
    "TAHSILAT": "Tahsilat", "POS": "POS", "FAIZ": "Faiz", "TEDARIKCI": "Tedarikçi", "MAAS": "Maaş",
    "KIRA": "Kira", "SGK": "SGK", "VERGI": "Vergi", "FATURA_GIDER": "Fatura (elektrik vb.)",
    "BANKA_MASRAF": "Banka masrafı", "KREDI": "Kredi", "KART": "Kredi kartı", "ORTAK": "Ortağa aktarım",
    "REKLAM": "Reklam",
}


def kisa_ad(kod: str) -> str:
    return KISA_ADLAR.get(kod, kod)


def kategori_adi(kod: str) -> str:
    return KATEGORILER[kod]["ad"] if kod in KATEGORILER else kod


def yon(tutar: float) -> str:
    return "giris" if tutar > 0 else "cikis"


def yon_uyumlu(kategori: str, tutar: float) -> bool:
    return KATEGORILER[kategori]["yon"] == yon(tutar)
