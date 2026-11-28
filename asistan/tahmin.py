"""Kayıt önerisi motoru.

Her banka hareketi için dört adım sırayla denenir; ilk sonuç veren kazanır:
  1. e-Fatura eşleşmesi  (tutar + isim)          -> en güvenilir
  2. Kurallar            (SGK, MAAŞ, KİRA ...)
  3. Öğrenilen cevaplar  (müşavir düzeltmesi, müşteri cevabı)
  4. Makine öğrenmesi    (geçmiş kayıtlardan öğrenen model)
Model emin değilse (güven < ESIK) hareket "belirsiz" işaretlenir ve müşteriye sorulur.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion

from . import eslestirme, kurallar
from .kategoriler import KATEGORILER, kategori_adi, yon, yon_uyumlu
from .metin import normalize
from .oneri import Oneri

ESIK = 0.55

_ONEKLER = ["GELEN EFT", "EFT GIDEN", "GIDEN EFT", "HAVALE GELEN", "FAST GELEN", "HAVALE", "FAST", "EFT"]

# Para transfer kanalı kelimeleri her türde geçer ve tür hakkında bilgi taşımaz.
# Model bunlara dayanırsa hiç görmediği bir kişiye giden "EFT GİDEN ..." ödemesini bile
# emin bir şekilde "tedarikçi" sanar. Bu yüzden modele verilmezler; yön ayrıca eklenir.
_KANAL_KELIMELERI = {"EFT", "HAVALE", "FAST", "GELEN", "GIDEN", "0"}


def _tutar_kelimesi(tutar: float) -> str:
    """Tutarın büyüklük sınıfı: banka masrafı 50 TL olur, 22.000 TL olmaz."""
    x = abs(tutar)
    if x < 100:
        return "TUTARCOKKUCUK"
    if x < 1_000:
        return "TUTARKUCUK"
    if x < 10_000:
        return "TUTARORTA"
    return "TUTARBUYUK"


def _girdi(aciklama: str, tutar: float) -> str:
    """Modele verilen metin: kanal kelimeleri atılmış açıklama + yön + tutar büyüklüğü."""
    kelimeler = [k for k in normalize(aciklama).split() if k not in _KANAL_KELIMELERI]
    yon_kelimesi = "YONGIRIS" if tutar > 0 else "YONCIKIS"
    return " ".join(kelimeler + [yon_kelimesi, _tutar_kelimesi(tutar)])


def karsi_taraf(aciklama: str) -> str:
    """'EFT GIDEN BURAK CELIK MAAS' -> 'BURAK CELIK' (öğrenilen cevaplar için anahtar)."""
    n = normalize(aciklama)
    for onek in _ONEKLER:
        if n.startswith(onek + " "):
            n = n[len(onek) + 1:]
            break
    kelimeler = [k for k in n.split() if k != "0" and len(k) > 1]
    return " ".join(kelimeler[:2])


class Siniflandirici:
    def __init__(self) -> None:
        self.metinler: list[str] = []
        self.etiketler: list[str] = []
        self.hafiza: dict[str, str] = {}   # karşı taraf -> kategori
        self.vec: FeatureUnion | None = None
        self.model: LogisticRegression | None = None
        self._kelimeler: np.ndarray = np.array([])

    # ---------- Eğitim ----------
    def egit(self, df: pd.DataFrame) -> None:
        """df: aciklama, tutar, kategori sütunları olan geçmiş (etiketli) hareketler."""
        self.metinler = [_girdi(a, t) for a, t in zip(df["aciklama"], df["tutar"])]
        self.etiketler = list(df["kategori"])
        self._fit()

    def _fit(self) -> None:
        if len(set(self.etiketler)) < 2:
            self.model = None
            return
        self.vec = FeatureUnion([
            ("kelime", TfidfVectorizer(ngram_range=(1, 2))),
            ("harf", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5))),
        ])
        X = self.vec.fit_transform(self.metinler)
        self.model = LogisticRegression(max_iter=3000, C=8)
        self.model.fit(X, self.etiketler)
        self._kelimeler = self.vec.transformer_list[0][1].get_feature_names_out()

    def ogren(self, ornekler: list[tuple[str, float, str]]) -> None:
        """Müşavir düzeltmelerini ya da müşteri cevaplarını öğrenir ve modeli yeniden eğitir."""
        for aciklama, tutar, kategori in ornekler:
            self.metinler.append(_girdi(aciklama, tutar))
            self.etiketler.append(kategori)
            kt = karsi_taraf(aciklama)
            if kt:
                self.hafiza[kt] = kategori
        if ornekler:
            self._fit()

    # ---------- Tahmin ----------
    def _hafizadan(self, aciklama: str, tutar: float) -> Oneri | None:
        kt = karsi_taraf(aciklama)
        kat = self.hafiza.get(kt)
        if kat and yon_uyumlu(kat, tutar):
            return Oneri(kat, 0.9, "ogrenilen", f"'{kt.title()}' için daha önce '{kategori_adi(kat)}' seçildi")
        return None

    def _acikla(self, satir, sinif_index: int, kategori: str) -> str:
        """Modelin kararında en çok etkili olan kelimeleri bulur."""
        n_kelime = len(self._kelimeler)
        katsayi = self.model.coef_[sinif_index]
        katkilar = []
        for j, deger in zip(satir.indices, satir.data):
            if j < n_kelime:
                kelime = self._kelimeler[j]
                if kelime.startswith(("yon", "tutar")) or " yon" in kelime or " tutar" in kelime or kelime == "0":
                    continue
                katkilar.append((katsayi[j] * deger, kelime))
        katkilar = [k for k in sorted(katkilar, reverse=True) if k[0] > 0][:2]
        if not katkilar:
            return f"Geçmiş kayıtlara benzerliğe göre '{kategori_adi(kategori)}'"
        ifadeler = ", ".join(f"'{k}'" for _, k in katkilar)
        return f"Açıklamadaki {ifadeler} ifadesi geçmişte '{kategori_adi(kategori)}' olarak kaydedilmiş"

    def oner_toplu(self, df: pd.DataFrame, faturalar=(), sirket_vkn: str = "") -> list[Oneri]:
        """df: sira, tarih, aciklama, tutar. Her satır için bir Oneri döndürür."""
        sonuc: list[Oneri | None] = [None] * len(df)
        kullanilan_faturalar: set[str] = set()
        kalan: list[int] = []
        for i, (tarih, aciklama, tutar) in enumerate(zip(df["tarih"], df["aciklama"], df["tutar"])):
            oneri = (eslestirme.eslestir(aciklama, tutar, tarih, list(faturalar), sirket_vkn, kullanilan_faturalar)
                     or kurallar.uygula(aciklama, tutar)
                     or self._hafizadan(aciklama, tutar))
            if oneri:
                sonuc[i] = oneri
            else:
                kalan.append(i)

        if kalan and self.model is not None:
            X = self.vec.transform([_girdi(df["aciklama"].iloc[i], df["tutar"].iloc[i]) for i in kalan])
            olasiliklar = self.model.predict_proba(X)
            siniflar = list(self.model.classes_)
            for j, i in enumerate(kalan):
                tutar = df["tutar"].iloc[i]
                p = olasiliklar[j].copy()
                # Yönü uymayan türleri ele: giriş hareketi "maaş ödemesi" olamaz
                p *= np.array([KATEGORILER[c]["yon"] == yon(tutar) for c in siniflar], dtype=float)
                if p.sum() > 0:
                    p /= p.sum()
                k = int(p.argmax())
                kategori, guven = siniflar[k], float(p[k])
                if guven >= ESIK:
                    sonuc[i] = Oneri(kategori, guven, "model", self._acikla(X[j], k, kategori))
                else:
                    sonuc[i] = Oneri(kategori, guven, "belirsiz",
                                     f"Emin değil (%{guven * 100:.0f}). En yakın tahmin: "
                                     f"'{kategori_adi(kategori)}'. Müşteriye sorulmalı")
        for i in kalan:
            if sonuc[i] is None:  # Model hiç eğitilmemişse
                varsayilan = "TAHSILAT" if df["tutar"].iloc[i] > 0 else "TEDARIKCI"
                sonuc[i] = Oneri(varsayilan, 0.0, "belirsiz", "Geçmiş kayıt yok. Müşteriye sorulmalı")
        return sonuc
