"""Metin ve sayı biçimlendirme yardımcıları."""
import re

_KUCUK_I = str.maketrans({"i": "İ", "ı": "I"})
_ASCII = str.maketrans("ÇĞİÖŞÜ", "CGIOSU")


def normalize(metin) -> str:
    """Banka açıklamasını karşılaştırılabilir hale getirir.

    "Eft Gİden Kuzey Ambalaj FT 123" -> "EFT GIDEN KUZEY AMBALAJ FT 0"
    Türkçe harfler sadeleşir, rakamlar 0 olur, noktalama silinir.
    """
    s = str(metin or "").replace("̇", "")
    s = s.translate(_KUCUK_I).upper().translate(_ASCII)
    s = re.sub(r"\d+", " 0 ", s)
    s = re.sub(r"[^A-Z0 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim",
         "Kasım", "Aralık"]


def donem_adi(ay: str) -> str:
    """'2026-11' -> 'Kasım 2026'"""
    yil, no = ay.split("-")
    return f"{AYLAR[int(no) - 1]} {yil}"


def tl_kisa(tutar: float) -> str:
    """Dar alanlar için: 433812.5 -> '433,8 bin', 1250000 -> '1,25 milyon'."""
    x = abs(tutar)
    isaret = "-" if tutar < 0 else ""
    if x >= 1_000_000:
        return f"{isaret}{x / 1_000_000:.2f} milyon".replace(".", ",")
    if x >= 1_000:
        return f"{isaret}{x / 1_000:.1f} bin".replace(".", ",")
    return isaret + tl(x)


def tl(tutar: float) -> str:
    """1234.5 -> '1.234,50' (Türkçe sayı biçimi)."""
    s = f"{tutar:,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")
