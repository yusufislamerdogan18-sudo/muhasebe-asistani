"""Bir banka hareketi için üretilen kayıt önerisi."""
from dataclasses import dataclass

from .kategoriler import KATEGORILER

# Önerinin nereden geldiği:
#   fatura    -> e-faturayla tutar (ve isim) eşleşmesi
#   kural     -> açıklamadaki kesin ifade (SGK, MAAŞ, KİRA ...)
#   ogrenilen -> müşavirin ya da müşterinin daha önce verdiği cevap
#   model     -> geçmiş kayıtlardan öğrenen makine öğrenmesi modeli
#   belirsiz  -> model emin değil, müşteriye sorulmalı
KAYNAK_ADLARI = {
    "fatura": "Fatura eşleşmesi",
    "kural": "Kural",
    "ogrenilen": "Önceki cevap",
    "model": "Model",
    "belirsiz": "Emin değil",
}


@dataclass
class Oneri:
    kategori: str
    guven: float
    kaynak: str
    neden: str
    fatura_no: str = ""

    @property
    def hesap(self) -> str:
        return KATEGORILER[self.kategori]["hesap"]
