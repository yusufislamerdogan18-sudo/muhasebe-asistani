"""Doğruluk ölçümü: önerileri cevap anahtarıyla karşılaştırır."""
from __future__ import annotations

import pandas as pd

from .kategoriler import kategori_adi


def degerlendir(oneriler: pd.DataFrame, anahtar: pd.DataFrame) -> dict:
    """oneriler: sira, kategori, kaynak  |  anahtar: sira, kategori"""
    m = oneriler[["sira", "kategori", "kaynak"]].merge(
        anahtar[["sira", "kategori"]], on="sira", suffixes=("", "_dogru"))
    m["dogru_mu"] = m["kategori"] == m["kategori_dogru"]
    otomatik = m[m["kaynak"] != "belirsiz"]

    kategori_tablosu = (
        m.assign(tur=m["kategori_dogru"].map(kategori_adi))
        .groupby("tur")
        .agg(hareket=("sira", "count"), dogru=("dogru_mu", "sum"))
        .assign(dogruluk=lambda d: (d["dogru"] / d["hareket"] * 100).round(0))
        .sort_values("hareket", ascending=False)
        .rename(columns={"hareket": "Hareket", "dogru": "Doğru", "dogruluk": "Doğruluk (%)"})
    )
    karisiklik = pd.crosstab(m["kategori_dogru"].map(kategori_adi), m["kategori"].map(kategori_adi),
                             rownames=["Doğru tür"], colnames=["Tahmin"])
    return {
        "toplam": len(m),
        "genel_dogruluk": float(m["dogru_mu"].mean()) if len(m) else float("nan"),
        "otomatik_sayi": len(otomatik),
        "otomatik_oran": len(otomatik) / len(m) if len(m) else float("nan"),
        "otomatik_dogruluk": float(otomatik["dogru_mu"].mean()) if len(otomatik) else float("nan"),
        "sorulacak": len(m) - len(otomatik),
        "kategori_tablosu": kategori_tablosu,
        "karisiklik": karisiklik,
        "hatalar": m[~m["dogru_mu"]],
    }
