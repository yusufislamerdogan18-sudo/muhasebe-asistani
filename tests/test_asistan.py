import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from asistan import banka, efatura, fis, olcum, sentetik  # noqa: E402
from asistan.kimlik import vkn_gecerli, vkn_tamamla  # noqa: E402
from asistan.metin import normalize, tl  # noqa: E402
from asistan.tahmin import Siniflandirici, karsi_taraf  # noqa: E402


@pytest.fixture(scope="module")
def veri(tmp_path_factory):
    klasor = sentetik.uret(tmp_path_factory.mktemp("ornek"))
    gecmis = banka.oku(klasor / "banka_gecmis_etiketli.xlsx", etiketli=True)
    hareketler = banka.oku(klasor / "banka_kasim.xlsx")
    faturalar = [efatura.oku(p) for p in sorted((klasor / "efatura").glob("*.xml"))]
    anahtar = pd.read_csv(klasor / "kasim_cevap_anahtari.csv")
    return gecmis, hareketler, faturalar, anahtar


def test_vkn_kontrol_hanesi():
    assert vkn_gecerli("0145728392")
    assert not vkn_gecerli("0145728393")
    assert vkn_gecerli(vkn_tamamla("123456789"))


def test_metin_ve_sayi_bicimi():
    assert normalize("Eft Gİden Kuzey Ambalaj FT 123") == "EFT GIDEN KUZEY AMBALAJ FT 0"
    assert normalize("maaş ödemesi") == "MAAS ODEMESI"
    assert tl(1234.5) == "1.234,50"
    assert karsi_taraf("FAST BURAK ÇELİK") == "BURAK CELIK"


@pytest.mark.parametrize("girdi,beklenen", [
    ("1.234,56", 1234.56), ("-2.500,00 TL", -2500.0), ("1,234.56", 1234.56), (15.5, 15.5), ("", 0.0),
])
def test_tutar_cevir(girdi, beklenen):
    assert banka.tutar_cevir(girdi) == pytest.approx(beklenen)


def test_borc_alacak_sutunlu_ekstre(tmp_path):
    yol = tmp_path / "ekstre.csv"
    yol.write_text("İşlem Tarihi;Açıklama;Borç;Alacak\n05.11.2026;EFT ÜCRETİ;12,50;\n"
                   "06.11.2026;HAVALE GELEN;;1.000,00\n", encoding="utf-8")
    df = banka.oku(yol)
    assert list(df["tutar"]) == [-12.5, 1000.0]


def test_efatura_okuma(veri):
    _, _, faturalar, _ = veri
    assert len(faturalar) == 11
    for f in faturalar:
        assert f.toplam == pytest.approx(f.matrah + f.kdv)
        assert vkn_gecerli(f.satici_vkn) and vkn_gecerli(f.alici_vkn)


def test_fisler_dengeli(veri):
    _, hareketler, faturalar, anahtar = veri
    for i, f in enumerate(faturalar, 1):
        assert fis.dengeli(fis.fatura_fisi(i, f, sentetik.SIRKET["vkn"]))
    r = hareketler.iloc[0]
    assert fis.dengeli(fis.banka_fisi(1, r["tarih"], r["aciklama"], r["tutar"], anahtar["kategori"].iloc[0]))


def test_tahmin_dogrulugu(veri):
    gecmis, hareketler, faturalar, anahtar = veri
    sinif = Siniflandirici()
    sinif.egit(gecmis)
    oneriler = sinif.oner_toplu(hareketler, faturalar, sentetik.SIRKET["vkn"])
    df = hareketler.assign(kategori=[o.kategori for o in oneriler], kaynak=[o.kaynak for o in oneriler])
    sonuc = olcum.degerlendir(df, anahtar)
    assert sonuc["otomatik_dogruluk"] >= 0.9
    assert sonuc["otomatik_oran"] >= 0.8
    assert sonuc["sorulacak"] >= 1  # Yeni personel gibi hiç görülmemiş hareketler sorulmalı
    # Faturalı ödemelerin hepsi faturayla eşleşmeli
    assert sum(o.kaynak == "fatura" for o in oneriler) == len(faturalar)


def test_soru_butonlari():
    from asistan import soru
    # Model %49 emin olduğu "elektrik faturası" tahminini butonlara eklemeli
    assert soru.secenekler(-1500, "FATURA_GIDER", 0.49)[0] == "FATURA_GIDER"
    # Çok zayıf tahmin butona eklenmemeli
    assert "BANKA_MASRAF" not in soru.secenekler(-15000, "BANKA_MASRAF", 0.34)
    # Mesajda karşı tarafın adı olmamalı
    assert "BURAK" not in soru.soru_metni(pd.Timestamp("2026-11-30"), -30000).upper()


def test_cevaptan_ogrenme(veri):
    gecmis, hareketler, faturalar, _ = veri
    sinif = Siniflandirici()
    sinif.egit(gecmis)
    sinif.ogren([("FAST BURAK ÇELİK", -30_000, "MAAS")])
    yeni = pd.DataFrame({"sira": [1], "tarih": [pd.Timestamp("2026-12-31")],
                         "aciklama": ["FAST BURAK CELIK"], "tutar": [-31_000.0]})
    oneri = sinif.oner_toplu(yeni)[0]
    assert oneri.kategori == "MAAS" and oneri.kaynak == "ogrenilen"
