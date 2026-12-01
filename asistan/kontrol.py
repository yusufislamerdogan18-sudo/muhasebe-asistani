"""Beyanname öncesi ön kontroller: KDV özeti, Ba-Bs listesi ve tutarsızlık bulguları.

Yalnızca yüklenen e-faturalara ve banka hareketlerine bakar; muhasebe programındaki
diğer kayıtları (kağıt faturalar, önceki aydan devreden KDV vb.) görmez.
"""
from __future__ import annotations

from collections import Counter, defaultdict

import pandas as pd

from .efatura import Fatura
from .kimlik import vkn_gecerli
from .metin import donem_adi, normalize, tl

# Ba-Bs: aynı firmayla bir ayda KDV hariç bu tutar ve üzeri alış/satış bildirilir (genel kural).
BABS_ESIGI = 5_000.0


def _ay(tarih) -> str:
    return f"{tarih.year}-{tarih.month:02d}"


def _sonraki_ay(ay: str) -> str:
    yil, no = map(int, ay.split("-"))
    return f"{yil + no // 12}-{no % 12 + 1:02d}"


def kdv_ozeti(faturalar: list[Fatura], sirket_vkn: str) -> pd.DataFrame:
    """Fatura tarihine göre aylık hesaplanan, indirilecek ve ödenecek KDV."""
    toplam = defaultdict(lambda: {"satis": 0.0, "hesaplanan": 0.0, "alis": 0.0, "indirilecek": 0.0})
    for f in faturalar:
        d = toplam[_ay(f.tarih)]
        if f.alis_mi(sirket_vkn):
            d["alis"] += f.matrah
            d["indirilecek"] += f.kdv
        elif f.satici_vkn == sirket_vkn:
            d["satis"] += f.matrah
            d["hesaplanan"] += f.kdv
    satirlar = []
    for ay in sorted(toplam):
        d = toplam[ay]
        fark = d["hesaplanan"] - d["indirilecek"]
        satirlar.append({
            "ay": ay, "Dönem": donem_adi(ay),
            "Satış matrahı": round(d["satis"], 2), "Hesaplanan KDV": round(d["hesaplanan"], 2),
            "Alış matrahı": round(d["alis"], 2), "İndirilecek KDV": round(d["indirilecek"], 2),
            "Ödenecek KDV": round(max(fark, 0), 2), "Devreden KDV": round(max(-fark, 0), 2),
        })
    return pd.DataFrame(satirlar)


def kdv_karsilastir(ozet: pd.DataFrame, hareketler: pd.DataFrame) -> pd.DataFrame:
    """Faturalardan hesaplanan KDV'yi izleyen ay bankadan ödenen KDV ile karşılaştırır.

    hareketler: tarih, aciklama, tutar, nihai sütunları.
    """
    if ozet.empty or hareketler.empty:
        return pd.DataFrame()
    kdv_mi = hareketler["aciklama"].map(lambda a: "KDV" in normalize(a).split())
    odemeler = hareketler[(hareketler["nihai"] == "VERGI") & kdv_mi]
    odenen = (-odemeler["tutar"]).groupby(odemeler["tarih"].dt.strftime("%Y-%m")).sum().to_dict()
    hareket_aylari = set(hareketler["tarih"].dt.strftime("%Y-%m"))
    satirlar = []
    for _, r in ozet.iterrows():
        sonraki = _sonraki_ay(r["ay"])
        if sonraki not in hareket_aylari:
            continue  # O ayın banka hareketleri yüklenmemiş
        banka = round(odenen.get(sonraki, 0.0), 2)
        satirlar.append({
            "KDV dönemi": r["Dönem"],
            "Faturalardan hesaplanan": r["Ödenecek KDV"],
            "Bankadan ödenen": banka,
            "Ödeme ayı": donem_adi(sonraki),
            "Fark": round(banka - r["Ödenecek KDV"], 2),
        })
    return pd.DataFrame(satirlar)


def babs_listesi(faturalar: list[Fatura], sirket_vkn: str, esik: float = BABS_ESIGI) -> pd.DataFrame:
    """Form Ba (alışlar) ve Form Bs (satışlar) için bildirilecek firmalar."""
    gruplar = defaultdict(lambda: {"adet": 0, "matrah": 0.0})
    for f in faturalar:
        if f.alis_mi(sirket_vkn):
            anahtar = (_ay(f.tarih), "Ba (alış)", f.satici_vkn, f.satici_ad)
        elif f.satici_vkn == sirket_vkn:
            anahtar = (_ay(f.tarih), "Bs (satış)", f.alici_vkn, f.alici_ad)
        else:
            continue
        gruplar[anahtar]["adet"] += 1
        gruplar[anahtar]["matrah"] += f.matrah
    sutunlar = ["Dönem", "Form", "VKN/TCKN", "Unvan", "Belge sayısı", "KDV hariç tutar", "Son gün"]
    satirlar = []
    for (ay, form, vkn, unvan), g in sorted(gruplar.items()):
        if g["matrah"] >= esik:
            satirlar.append([donem_adi(ay), form, vkn, unvan, g["adet"], round(g["matrah"], 2),
                             f"{donem_adi(_sonraki_ay(ay))} sonu"])
    return pd.DataFrame(satirlar, columns=sutunlar)


def bulgular(faturalar: list[Fatura], sirket_vkn: str, hareketler: pd.DataFrame) -> list[dict]:
    """Muhasebecinin beyannameden önce bakması gereken noktalar.

    hareketler: nihai, durum, kaynak, fatura_no, aciklama, tutar sütunları.
    seviye: "uyari" (düzeltilmeli), "bilgi" (göz atılmalı), "tamam".
    """
    sonuc: list[dict] = []

    hatali_vkn = sorted({f.no for f in faturalar
                         for v in (f.satici_vkn, f.alici_vkn) if len(v) == 10 and not vkn_gecerli(v)})
    if hatali_vkn:
        sonuc.append({"seviye": "uyari", "baslik": "Kontrol hanesi tutmayan VKN",
                      "ayrinti": "Şu faturalarda VKN hatalı olabilir: " + ", ".join(hatali_vkn)})

    mukerrer = [no for no, adet in Counter(f.no for f in faturalar).items() if adet > 1]
    if mukerrer:
        sonuc.append({"seviye": "uyari", "baslik": "Aynı numaralı birden fazla fatura",
                      "ayrinti": "Mükerrer kayıt riski: " + ", ".join(mukerrer)})

    tutarsiz = [f.no for f in faturalar if abs(f.matrah + f.kdv - f.toplam) > 0.01]
    if tutarsiz:
        sonuc.append({"seviye": "uyari", "baslik": "Matrah + KDV genel toplama eşit değil",
                      "ayrinti": ", ".join(tutarsiz) + " (tevkifatlı ya da hatalı fatura olabilir)"})

    bekleyen = int((hareketler["durum"] == "Sorulacak").sum())
    if bekleyen:
        sonuc.append({"seviye": "uyari", "baslik": f"{bekleyen} hareket müşteri cevabı bekliyor",
                      "ayrinti": "Beyannameden önce netleşmeli; bu hareketler fişlere alınmadı."})

    eslesen = set(hareketler["fatura_no"]) - {""}
    acik = [f for f in faturalar if f.no not in eslesen]
    if acik:
        sonuc.append({"seviye": "bilgi", "baslik": f"Ödemesi ya da tahsilatı görünmeyen {len(acik)} fatura",
                      "ayrinti": ", ".join(f"{f.no} ({tl(f.toplam)} TL)" for f in acik)
                      + ". Vadeli olabilir; cari hesap takibine alınmalı."})

    faturasiz = hareketler[(hareketler["nihai"] == "TEDARIKCI") & (hareketler["kaynak"] != "fatura")
                           & (hareketler["durum"] != "Sorulacak")]  # Türü henüz belli olmayanlar sayılmaz
    if len(faturasiz):
        sonuc.append({"seviye": "bilgi", "baslik": f"e-Faturası eşleşmeyen {len(faturasiz)} tedarikçi ödemesi",
                      "ayrinti": "Kısmi ödeme olabilir ya da fatura yüklenmemiş olabilir: "
                      + ", ".join(faturasiz["aciklama"].head(5))})

    if not any(b["seviye"] == "uyari" for b in sonuc):
        sonuc.insert(0, {"seviye": "tamam", "baslik": "Düzeltilmesi gereken bir sorun bulunmadı.",
                         "ayrinti": "Aşağıdaki bilgi notlarına göz atmak yeterli."})
    return sonuc
