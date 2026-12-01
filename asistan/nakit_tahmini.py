"""Bir sonraki ayın nakit akışı tahmini.

Yöntem bilerek basit ve açıklanabilir tutuldu: birkaç aylık veriyle karmaşık bir zaman
serisi modeli güvenilir olmaz, muhasebecinin de "bu rakam nereden çıktı?" sorusuna
cevap verebilmesi gerekir.

1. Geçmiş ayların hareketleri işlem türüne göre aylık toplanır.
2. Son 3 ayın en az 2'sinde görülen türler "rutin" sayılır; diğerleri tahmine katılmaz.
3. Sabit giderler (kira, maaş, SGK, kredi) için son ayın tutarı, değişkenler için
   ortalama kullanılır. En düşük ve en yüksek ay, kötü ve iyi senaryoyu verir.
4. Her tür, geçmişte genelde ödendiği güne yerleştirilir; ay içinde çok sayıda olanlar
   (POS, banka masrafı) iş günlerine eşit dağıtılır. Böylece günlük bakiye eğrisi çıkar.
5. Geriye dönük test: aynı yöntemle son ay tahmin edilir ve gerçekleşenle karşılaştırılır.
"""
from __future__ import annotations

import calendar
import datetime as dt
from collections import defaultdict

import numpy as np
import pandas as pd

from .kategoriler import KATEGORILER, kategori_adi
from .metin import donem_adi, tl

SABIT_TURLER = {"KIRA", "MAAS", "SGK", "KREDI"}
PENCERE = 3        # Tahminde kullanılan en fazla ay sayısı
YAYILMA_ADEDI = 4  # Ayda ortalama bu kadar ve üzeri olan türler iş günlerine dağıtılır


def _ay(tarih) -> str:
    return pd.Timestamp(tarih).strftime("%Y-%m")


def _sonraki_ay(ay: str) -> str:
    yil, no = map(int, ay.split("-"))
    return f"{yil + no // 12}-{no % 12 + 1:02d}"


def _is_gunleri(ay: str) -> list[dt.date]:
    yil, no = map(int, ay.split("-"))
    son = calendar.monthrange(yil, no)[1]
    return [dt.date(yil, no, g) for g in range(1, son + 1) if dt.date(yil, no, g).weekday() < 5]


def birlestir(gecmis: pd.DataFrame | None, guncel: pd.DataFrame | None) -> pd.DataFrame:
    """Geçmiş etiketli hareketler + bu ayın sınıflandırılmış hareketleri.

    guncel: uygulamanın görünüm tablosu (nihai, durum). Müşteri cevabı bekleyenler alınmaz.
    """
    parcalar = []
    if gecmis is not None and len(gecmis):
        parcalar.append(gecmis[["tarih", "aciklama", "tutar", "kategori"]])
    if guncel is not None and len(guncel):
        netlesmis = guncel[guncel["durum"] != "Sorulacak"]
        parcalar.append(netlesmis[["tarih", "aciklama", "tutar"]].assign(kategori=netlesmis["nihai"]))
    if not parcalar:
        return pd.DataFrame(columns=["tarih", "aciklama", "tutar", "kategori"])
    df = pd.concat(parcalar, ignore_index=True)
    df["tarih"] = pd.to_datetime(df["tarih"])
    return df.sort_values("tarih", kind="stable").reset_index(drop=True)


def tahmin_et(df: pd.DataFrame, hedef_ay: str | None = None, pencere: int = PENCERE) -> dict:
    """df: tarih, tutar, kategori. hedef_ay verilmezse verideki son aydan sonraki ay."""
    aylar = sorted(df["tarih"].map(_ay).unique())
    if hedef_ay is None:
        hedef_ay = _sonraki_ay(aylar[-1]) if aylar else ""
    kullan = [a for a in aylar if a < hedef_ay][-pencere:]
    if len(kullan) < 2:
        raise ValueError("Tahmin için en az 2 aylık hareket gerekiyor.")

    secili = df[df["tarih"].map(_ay).isin(kullan)].assign(ay=lambda d: d["tarih"].map(_ay))
    toplam = secili.pivot_table(index="ay", columns="kategori", values="tutar", aggfunc="sum",
                                fill_value=0.0).reindex(kullan, fill_value=0.0)
    adet = secili.pivot_table(index="ay", columns="kategori", values="tutar", aggfunc="count",
                              fill_value=0).reindex(kullan, fill_value=0)

    kalemler, duzensiz = [], []
    for kat in toplam.columns:
        seri, kac_ay = toplam[kat], int((adet[kat] > 0).sum())
        if kac_ay < 2:
            duzensiz.append(kategori_adi(kat))
            continue
        if kat in SABIT_TURLER:
            tahmin = float(seri.iloc[-1])
            dayanak = f"Sabit gider: son ayın tutarı ({donem_adi(kullan[-1])})"
        else:
            tahmin = float(seri.mean())
            dayanak = f"Son {len(kullan)} ayın ortalaması; {kac_ay} ayda görüldü"
        ortalama = float(seri.mean())
        oynaklik = float(seri.std(ddof=0) / abs(ortalama)) if ortalama else 1.0
        if kac_ay == len(kullan) and oynaklik < 0.10:
            guven = "Yüksek"
        elif oynaklik < 0.35:
            guven = "Orta"
        else:
            guven = "Düşük"
        gunler = secili.loc[secili["kategori"] == kat, "tarih"].dt.day
        kalemler.append({
            "kategori": kat,
            "Tür": kategori_adi(kat),
            "Yön": "Giriş" if KATEGORILER[kat]["yon"] == "giris" else "Çıkış",
            "Tahmin": round(tahmin, 2),
            "Kötü senaryo": round(float(seri.min()), 2),   # İşaretli: en az giriş / en çok çıkış
            "İyi senaryo": round(float(seri.max()), 2),
            "Güven": guven,
            "Dayanak": dayanak,
            "gun": int(np.median(gunler)),
            "aylik_adet": float(adet[kat].mean()),
        })
    tablo = pd.DataFrame(kalemler)
    if not tablo.empty:
        tablo = tablo.reindex(tablo["Tahmin"].abs().sort_values(ascending=False).index).reset_index(drop=True)
    tahminler = tablo["Tahmin"] if not tablo.empty else pd.Series(dtype=float)
    return {
        "hedef_ay": hedef_ay,
        "kullanilan_aylar": kullan,
        "kalemler": tablo,
        "duzensiz": duzensiz,
        "giris": float(tahminler[tahminler > 0].sum()),
        "cikis": float(-tahminler[tahminler < 0].sum()),
        "net": float(tahminler.sum()),
        "net_kotu": float(tablo["Kötü senaryo"].sum()) if not tablo.empty else 0.0,
        "net_iyi": float(tablo["İyi senaryo"].sum()) if not tablo.empty else 0.0,
    }


def bakiye_egrisi(tahmin: dict, baslangic: float) -> pd.DataFrame:
    """Hedef ayın her günü için tahmini hesap bakiyesi."""
    ay = tahmin["hedef_ay"]
    is_gunleri = _is_gunleri(ay)
    yil, no = map(int, ay.split("-"))
    tum_gunler = [dt.date(yil, no, g) for g in range(1, calendar.monthrange(yil, no)[1] + 1)]
    gunluk = defaultdict(float)
    for _, k in tahmin["kalemler"].iterrows():
        if k["aylik_adet"] >= YAYILMA_ADEDI:
            for g in is_gunleri:
                gunluk[g] += k["Tahmin"] / len(is_gunleri)
        else:  # Genelde ödendiği güne, hafta sonuysa sonraki iş gününe
            hedef = min(k["gun"], tum_gunler[-1].day)
            gun = next((g for g in is_gunleri if g.day >= hedef), is_gunleri[-1])
            gunluk[gun] += k["Tahmin"]
    bakiye, satirlar = baslangic, []
    for g in tum_gunler:
        bakiye += gunluk.get(g, 0.0)
        satirlar.append({"Tarih": g, "Tahmini bakiye": round(bakiye, 2)})
    return pd.DataFrame(satirlar)


def geriye_donuk_test(df: pd.DataFrame, pencere: int = PENCERE) -> dict | None:
    """Verideki son ayı, ondan önceki aylarla tahmin edip gerçekleşenle karşılaştırır."""
    aylar = sorted(df["tarih"].map(_ay).unique())
    if len(aylar) < 3:
        return None
    hedef = aylar[-1]
    tahmin = tahmin_et(df, hedef_ay=hedef, pencere=pencere)
    gercek_df = df[df["tarih"].map(_ay) == hedef]
    gercek = gercek_df.groupby("kategori")["tutar"].sum()
    tahmin_kat = (tahmin["kalemler"].set_index("kategori")["Tahmin"]
                  if not tahmin["kalemler"].empty else pd.Series(dtype=float))
    turler = sorted(set(gercek.index) | set(tahmin_kat.index), key=lambda k: -abs(gercek.get(k, 0.0)))
    tablo = pd.DataFrame([{
        "Tür": kategori_adi(k),
        "Tahmin": round(float(tahmin_kat.get(k, 0.0)), 2),
        "Gerçekleşen": round(float(gercek.get(k, 0.0)), 2),
    } for k in turler])
    tablo["Fark"] = (tablo["Tahmin"] - tablo["Gerçekleşen"]).round(2)

    def sapma(t: float, g: float) -> float:
        return abs(t - g) / abs(g) if g else float("nan")

    gercek_giris = float(gercek_df.loc[gercek_df["tutar"] > 0, "tutar"].sum())
    gercek_cikis = float(-gercek_df.loc[gercek_df["tutar"] < 0, "tutar"].sum())
    return {
        "ay": hedef,
        "tablo": tablo,
        "tahmin": tahmin,
        "gercek_giris": gercek_giris,
        "gercek_cikis": gercek_cikis,
        "gercek_net": gercek_giris - gercek_cikis,
        "giris_sapma": sapma(tahmin["giris"], gercek_giris),
        "cikis_sapma": sapma(tahmin["cikis"], gercek_cikis),
    }


def ozet_cumlesi(tahmin: dict, baslangic: float | None, egri: pd.DataFrame | None) -> str:
    """Müşteriye söylenebilecek tek cümlelik özet."""
    donem = donem_adi(tahmin["hedef_ay"])
    cumle = (f"{donem} için tahmini giriş {tl(tahmin['giris'])} TL, çıkış {tl(tahmin['cikis'])} TL; "
             f"net akış {'+' if tahmin['net'] >= 0 else '-'}{tl(abs(tahmin['net']))} TL.")
    if baslangic is not None and egri is not None and len(egri):
        en_dusuk = egri.loc[egri["Tahmini bakiye"].idxmin()]
        if en_dusuk["Tahmini bakiye"] < 0:
            cumle += (f" Dikkat: bakiye {en_dusuk['Tarih'].day} {donem.split()[0]} civarında "
                      f"eksiye düşebilir ({tl(en_dusuk['Tahmini bakiye'])} TL).")
        else:
            cumle += f" Ay sonu tahmini bakiye {tl(egri['Tahmini bakiye'].iloc[-1])} TL."
    return cumle
