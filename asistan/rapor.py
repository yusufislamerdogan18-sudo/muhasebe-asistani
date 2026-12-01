"""Müşteriye gönderilecek aylık özet rapor.

Muhasebeci aynı veriden işletme sahibine "paranız nereye gitti" özetini çıkarır.
Bu, büronun sunduğu hizmete değer katar.

Fonksiyonlar görünüm tablosunu bekler: tarih, aciklama, tutar, nihai, durum.
"""
from __future__ import annotations

import pandas as pd

from .kategoriler import kategori_adi
from .metin import donem_adi, tl

NETLESMEDI = "Henüz netleşmedi"


def _turler(df: pd.DataFrame) -> pd.Series:
    return pd.Series([NETLESMEDI if d == "Sorulacak" else kategori_adi(k)
                      for k, d in zip(df["nihai"], df["durum"])], index=df.index)


def donem(df: pd.DataFrame) -> str:
    return donem_adi(df["tarih"].dt.strftime("%Y-%m").mode().iloc[0])


def nakit_ozeti(df: pd.DataFrame) -> dict:
    giris = float(df.loc[df["tutar"] > 0, "tutar"].sum())
    cikis = float(-df.loc[df["tutar"] < 0, "tutar"].sum())
    return {"giris": giris, "cikis": cikis, "net": giris - cikis, "hareket": len(df)}


def dagilim(df: pd.DataFrame, yon: str = "cikis") -> pd.DataFrame:
    """Türlere göre toplam tutar (çıkış ya da giriş), büyükten küçüğe."""
    secili = df[df["tutar"] < 0] if yon == "cikis" else df[df["tutar"] > 0]
    tablo = secili["tutar"].abs().groupby(_turler(secili)).sum().sort_values(ascending=False)
    return tablo.rename_axis("Tür").reset_index(name="Tutar")


def gunluk_akis(df: pd.DataFrame) -> pd.DataFrame:
    gun = df.groupby(df["tarih"].dt.date)["tutar"]
    tablo = pd.DataFrame({
        "Giriş": gun.apply(lambda t: t[t > 0].sum()),
        "Çıkış": gun.apply(lambda t: -t[t < 0].sum()),
    })
    tablo["Dönem içi net"] = (tablo["Giriş"] - tablo["Çıkış"]).cumsum()
    return tablo.rename_axis("Tarih")


def en_buyuk_giderler(df: pd.DataFrame, n: int = 5) -> pd.DataFrame:
    secili = df[df["tutar"] < 0].nsmallest(n, "tutar")
    return pd.DataFrame({
        "Tarih": secili["tarih"].dt.date,
        "Tür": _turler(secili),
        "Tutar": -secili["tutar"],
    })


def ozet_metni(sirket: str, donem_adi_: str, ozet: dict, gider: pd.DataFrame,
               odenecek_kdv: float | None = None, buro: str = "Mali müşaviriniz") -> str:
    """WhatsApp ya da e-postaya yapıştırılabilir kısa özet. Karşı taraf adı içermez."""
    isaret = "+" if ozet["net"] >= 0 else "-"
    satirlar = [
        "Merhaba,",
        "",
        f"{sirket} için {donem_adi_} dönemi hesap özetiniz:",
        f"• Hesabınıza giren: {tl(ozet['giris'])} TL",
        f"• Hesabınızdan çıkan: {tl(ozet['cikis'])} TL",
        f"• Net nakit akışı: {isaret}{tl(abs(ozet['net']))} TL",
    ]
    ilk = gider[gider["Tür"] != NETLESMEDI].head(3)
    if len(ilk):
        satirlar += ["", "En büyük gider kalemleri:"]
        satirlar += [f"• {r['Tür']}: {tl(r['Tutar'])} TL" for _, r in ilk.iterrows()]
    if odenecek_kdv:
        satirlar += ["", f"Yüklenen faturalara göre ödenecek tahmini KDV: {tl(odenecek_kdv)} TL."]
    satirlar += ["", "Sorunuz olursa bize yazabilirsiniz.", buro]
    return "\n".join(satirlar)
