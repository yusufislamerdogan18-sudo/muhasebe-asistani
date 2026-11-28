"""Müşteriye gönderilecek WhatsApp sorusunun metni.

KVKK gereği mesajda karşı tarafın adı, IBAN'ı ya da açıklama metni yer almaz;
yalnızca tarih, tutar ve yön bulunur.
"""
from __future__ import annotations

import pandas as pd

from .kategoriler import SORU_SECENEKLERI, yon, yon_uyumlu
from .metin import tl

# Modelin tahmini bu güvenin üstündeyse (ama otomatik karar için yetmiyorsa) butonlara eklenir.
TAHMIN_BUTONU_ESIGI = 0.40


def soru_metni(tarih, tutar: float) -> str:
    gun = pd.Timestamp(tarih).strftime("%d.%m.%Y")
    yonu = "hesabınıza gelen" if tutar > 0 else "hesabınızdan çıkan"
    return (f"Merhaba, {gun} tarihli {tl(abs(tutar))} TL tutarında {yonu} işlem hakkında "
            f"bilgi rica ediyoruz. Bu işlem neydi?")


def secenekler(tutar: float, tahmin: str | None = None, guven: float = 0.0) -> list[str]:
    """Butonlar: yöne göre en olası cevaplar, model yakın bir tahminde bulunduysa o da başta."""
    liste = list(SORU_SECENEKLERI[yon(tutar)])
    if tahmin and tahmin not in liste and guven >= TAHMIN_BUTONU_ESIGI and yon_uyumlu(tahmin, tutar):
        liste.insert(0, tahmin)
    return liste
