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


def tl(tutar: float) -> str:
    """1234.5 -> '1.234,50' (Türkçe sayı biçimi)."""
    s = f"{tutar:,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")
