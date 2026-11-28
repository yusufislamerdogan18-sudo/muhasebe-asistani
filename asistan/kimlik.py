"""Vergi Kimlik Numarası (VKN) kontrol hanesi hesabı."""


def _kontrol_hanesi(ilk9: str) -> int:
    toplam = 0
    for i in range(9):
        tmp = (int(ilk9[i]) + (9 - i)) % 10
        deger = (tmp * 2 ** (9 - i)) % 9
        if tmp != 0 and deger == 0:
            deger = 9
        toplam += deger
    return (10 - toplam % 10) % 10


def vkn_gecerli(vkn: str) -> bool:
    vkn = str(vkn).strip()
    return len(vkn) == 10 and vkn.isdigit() and _kontrol_hanesi(vkn[:9]) == int(vkn[9])


def vkn_tamamla(ilk9: str) -> str:
    """İlk 9 haneye doğru kontrol hanesini ekler (sentetik veri üretmek için)."""
    return ilk9 + str(_kontrol_hanesi(ilk9))
