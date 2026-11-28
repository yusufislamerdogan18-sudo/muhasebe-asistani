"""Yevmiye fişi (çift taraflı kayıt) üretimi.

Her fişte borç toplamı alacak toplamına eşit olmalıdır.
"""
from __future__ import annotations

import re

from .efatura import Fatura
from .hesap_plani import hesap_adi
from .kategoriler import KATEGORILER
from .metin import normalize


def _satir(fis_no: int, tarih, hesap: str, aciklama: str, borc: float = 0.0, alacak: float = 0.0) -> dict:
    gun = tarih.date() if hasattr(tarih, "date") else tarih
    return {"Fiş No": fis_no, "Tarih": gun, "Hesap Kodu": hesap, "Hesap Adı": hesap_adi(hesap),
            "Açıklama": aciklama, "Borç": round(borc, 2), "Alacak": round(alacak, 2)}


def banka_fisi(fis_no: int, tarih, aciklama: str, tutar: float, kategori: str) -> list[dict]:
    hesap = KATEGORILER[kategori]["hesap"]
    x = abs(tutar)
    if tutar > 0:  # Bankaya para girdi: 102 borçlanır
        return [_satir(fis_no, tarih, "102", aciklama, borc=x), _satir(fis_no, tarih, hesap, aciklama, alacak=x)]
    return [_satir(fis_no, tarih, hesap, aciklama, borc=x), _satir(fis_no, tarih, "102", aciklama, alacak=x)]


def gider_hesabi(f: Fatura) -> tuple[str, str]:
    """Alış faturasının kalem adlarından hangi gider/varlık hesabına gideceğini tahmin eder."""
    metin = normalize(" ".join(ad for ad, _ in f.kalemler))
    if re.search(r"REKLAM|TANITIM", metin):
        return "760", "Kalemde reklam/tanıtım hizmeti var"
    if re.search(r"HIZMET|DANISMANLIK|TEMIZLIK|BAKIM|ONARIM", metin):
        return "770", "Kalemde hizmet alımı var"
    return "153", "Kalemler ticari mal görünüyor"


def fatura_fisi(fis_no: int, f: Fatura, sirket_vkn: str) -> list[dict]:
    if f.alis_mi(sirket_vkn):
        hesap, _ = gider_hesabi(f)
        aciklama = f"{f.no} {f.satici_ad} alış faturası"
        satirlar = [_satir(fis_no, f.tarih, hesap, aciklama, borc=f.matrah)]
        if f.kdv:
            satirlar.append(_satir(fis_no, f.tarih, "191", aciklama, borc=f.kdv))
        satirlar.append(_satir(fis_no, f.tarih, "320", aciklama, alacak=f.toplam))
        return satirlar
    aciklama = f"{f.no} {f.alici_ad} satış faturası"
    satirlar = [_satir(fis_no, f.tarih, "120", aciklama, borc=f.toplam),
                _satir(fis_no, f.tarih, "600", aciklama, alacak=f.matrah)]
    if f.kdv:
        satirlar.append(_satir(fis_no, f.tarih, "391", aciklama, alacak=f.kdv))
    return satirlar


def dengeli(satirlar: list[dict]) -> bool:
    return abs(sum(s["Borç"] for s in satirlar) - sum(s["Alacak"] for s in satirlar)) < 0.01
