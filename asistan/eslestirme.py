"""Banka hareketini e-faturayla eşleştirme.

Hesaptan çıkan bir ödeme, tutarı bir alış faturasının genel toplamına eşitse büyük
ihtimalle o faturanın ödemesidir. Açıklamada tedarikçinin adı ya da fatura numarası da
geçiyorsa neredeyse kesindir.
"""
from __future__ import annotations

import datetime as dt

from .efatura import Fatura
from .kategoriler import yon
from .metin import normalize, tl
from .oneri import Oneri

AZAMI_GUN = 90  # Fatura tarihinden sonra en fazla kaç gün içinde ödenmiş sayılır


def eslestir(aciklama: str, tutar: float, tarih, faturalar: list[Fatura],
             sirket_vkn: str, kullanilan: set[str]) -> Oneri | None:
    if not faturalar:
        return None
    gun = tarih.date() if hasattr(tarih, "date") else tarih
    n = normalize(aciklama)
    kelimeler = set(n.split())
    yonu = yon(tutar)
    adaylar = []
    for f in faturalar:
        if f.no in kullanilan:
            continue
        alis = f.alis_mi(sirket_vkn)
        if (yonu == "cikis") != alis:
            continue
        if abs(abs(tutar) - f.toplam) > 0.01:
            continue
        if gun is not None and not (f.tarih <= gun <= f.tarih + dt.timedelta(days=AZAMI_GUN)):
            continue
        karsi = f.karsi_taraf(sirket_vkn)
        ilk_kelime = normalize(karsi).split()[0] if karsi else ""
        isim_tuttu = bool(ilk_kelime and ilk_kelime in kelimeler) or f.no.upper() in aciklama.upper()
        adaylar.append((isim_tuttu, f, karsi))
    if not adaylar:
        return None

    adaylar.sort(key=lambda a: not a[0])
    isim_tuttu, f, karsi = adaylar[0]
    kullanilan.add(f.no)
    kategori = "TEDARIKCI" if yonu == "cikis" else "TAHSILAT"
    neden = (f"{f.no} no'lu {karsi} faturasıyla tutar ({tl(f.toplam)} TL)"
             f"{' ve isim' if isim_tuttu else ''} eşleşti")
    return Oneri(kategori, 0.98 if isim_tuttu else 0.85, "fatura", neden, fatura_no=f.no)
