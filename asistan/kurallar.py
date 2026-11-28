"""Kesin ifadelere dayanan kurallar.

Bir muhasebecinin bir bakışta tanıdığı açıklamalar (SGK, MAAŞ, KİRA ...) için model
çalıştırmaya gerek yok. Sıra önemlidir: "KREDİ KARTI" kuralı "KREDİ" kuralından önce gelir.
"""
from __future__ import annotations

import re

from .kategoriler import yon_uyumlu
from .metin import normalize
from .oneri import Oneri

KURALLAR = [
    ("SGK", r"\bSGK\b|SOSYAL GUVENLIK", "Açıklamada SGK ifadesi var"),
    ("VERGI", r"\bGIB\b|\bVERGI|VERGI DAIRESI", "Açıklamada vergi ödemesi ifadesi var"),
    ("KART", r"KREDI KARTI|KARTI EKSTRE|KART BORC", "Açıklamada kredi kartı borcu ifadesi var"),
    ("KREDI", r"KREDI TAKSIT|TICARI KREDI|KREDI ANAPARA", "Açıklamada kredi taksiti ifadesi var"),
    ("MAAS", r"\bMAAS\b|PERSONEL UCRET", "Açıklamada maaş ifadesi var"),
    ("BANKA_MASRAF", r"\bUCRETI?\b|MASRAF|KOMISYON|\bBSMV\b", "Açıklamada banka masrafı ifadesi var"),
    ("FAIZ", r"\bFAIZ", "Açıklamada faiz ifadesi var"),
    ("POS", r"\bPOS\b|UYE ISYERI", "Açıklamada POS ifadesi var"),
    ("KIRA", r"\bKIRA", "Açıklamada kira ifadesi var"),
    ("FATURA_GIDER", r"ELEKTRIK|DOGALGAZ|\bSU FATURA|TELEKOM|INTERNET FATURA",
     "Açıklamada elektrik, su, doğalgaz ya da telefon faturası ifadesi var"),
    ("REKLAM", r"REKLAM (ODEMESI|HARCAMA)", "Açıklamada reklam ödemesi ifadesi var"),
]

_DERLENMIS = [(kat, re.compile(desen), neden) for kat, desen, neden in KURALLAR]


def uygula(aciklama: str, tutar: float) -> Oneri | None:
    n = normalize(aciklama)
    for kat, desen, neden in _DERLENMIS:
        if desen.search(n) and yon_uyumlu(kat, tutar):
            return Oneri(kat, 0.95, "kural", neden)
    return None
