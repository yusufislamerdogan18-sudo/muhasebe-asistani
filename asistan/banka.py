"""Banka ekstresi (Excel/CSV) okuma.

Her banka farklı sütun adı kullanır; okuyucu "Tarih", "Açıklama", "Tutar" ya da
"Borç"/"Alacak" sütunlarını adına bakarak bulur.
"""
from __future__ import annotations

import pandas as pd

from .kategoriler import KATEGORILER
from .metin import normalize


def tutar_cevir(deger) -> float:
    """'1.234,56' / '-2.500,00 TL' / 1234.56 gibi değerleri sayıya çevirir."""
    if deger is None or (isinstance(deger, float) and pd.isna(deger)):
        return 0.0
    if isinstance(deger, (int, float)):
        return float(deger)
    s = str(deger).strip().replace("TL", "").replace("₺", "").replace(" ", "")
    if not s:
        return 0.0
    eksi = s.startswith("-") or (s.startswith("(") and s.endswith(")"))
    s = s.strip("-+()")
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    sayi = float(s)
    return -sayi if eksi else sayi


def _bul(sutunlar, adaylar) -> str | None:
    for s in sutunlar:
        n = normalize(s)
        if any(a in n for a in adaylar):
            return s
    return None


def oku(dosya, etiketli: bool = False) -> pd.DataFrame:
    """Ekstreyi standart tabloya çevirir: sira, tarih, aciklama, tutar (+giriş / -çıkış)."""
    ad = str(getattr(dosya, "name", dosya)).lower()
    if ad.endswith(".csv"):
        ham = pd.read_csv(dosya, sep=None, engine="python", dtype=str)
    else:
        ham = pd.read_excel(dosya, dtype=object)
    ham = ham.dropna(how="all")
    sutunlar = list(ham.columns)

    tarih_s = _bul(sutunlar, ["TARIH"])
    aciklama_s = _bul(sutunlar, ["ACIKLAMA"])
    tutar_s = _bul(sutunlar, ["TUTAR"])
    borc_s = _bul(sutunlar, ["BORC"])
    alacak_s = _bul(sutunlar, ["ALACAK"])
    if not tarih_s or not aciklama_s or not (tutar_s or (borc_s and alacak_s)):
        raise ValueError("Gerekli sütunlar bulunamadı. Beklenen: Tarih, Açıklama ve Tutar "
                         "(ya da Borç ve Alacak). Dosyadaki sütunlar: " + ", ".join(map(str, sutunlar)))

    if tutar_s:
        tutar = ham[tutar_s].map(tutar_cevir)
    else:  # Müşterinin ekstresinde Borç = hesaptan çıkan, Alacak = hesaba giren
        tutar = ham[alacak_s].map(tutar_cevir) - ham[borc_s].map(tutar_cevir)

    df = pd.DataFrame({
        "tarih": pd.to_datetime(ham[tarih_s], dayfirst=True, errors="coerce", format="mixed"),
        "aciklama": ham[aciklama_s].fillna("").astype(str).str.strip(),
        "tutar": tutar.astype(float).round(2),
    })
    bakiye_s = _bul(sutunlar, ["BAKIYE"])
    if bakiye_s:  # Varsa ay sonu bakiyesi nakit tahmininde başlangıç noktası olur
        df["bakiye"] = ham[bakiye_s].map(tutar_cevir).astype(float).round(2)
    if etiketli:
        kat_s = _bul(sutunlar, ["KATEGORI"])
        if not kat_s:
            raise ValueError("Etiketli dosyada 'Kategori' sütunu bulunamadı.")
        df["kategori"] = ham[kat_s].fillna("").astype(str).str.strip().str.upper()
        bilinmeyen = sorted(set(df["kategori"]) - set(KATEGORILER))
        if bilinmeyen:
            raise ValueError("Bilinmeyen kategoriler: " + ", ".join(bilinmeyen))

    df = df[df["tarih"].notna() & (df["aciklama"] != "") & (df["tutar"] != 0)].reset_index(drop=True)
    df.insert(0, "sira", range(1, len(df) + 1))
    return df
