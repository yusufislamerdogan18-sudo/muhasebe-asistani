"""Öğrenilenlerin kalıcı kaydı.

Müşavir düzeltmeleri ve müşteri cevapları bir JSON dosyasına yazılır. Uygulama
yeniden açıldığında model önce geçmiş verilerle eğitilir, sonra bu cevaplarla
güncellenir; böylece kapanıp açılınca öğrendiklerini unutmaz.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from .kategoriler import KATEGORILER

Ornek = tuple[str, float, str]  # (açıklama, tutar, kategori)


def yukle(yol: Path | str) -> list[Ornek]:
    yol = Path(yol)
    if not yol.exists():
        return []
    try:
        veri = json.loads(yol.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []  # Bozuk dosya uygulamayı durdurmasın
    return [(o["aciklama"], float(o["tutar"]), o["kategori"])
            for o in veri.get("ornekler", [])
            if o.get("kategori") in KATEGORILER]


def ekle(yol: Path | str, yeni: list[Ornek]) -> None:
    """Yeni örnekleri ekler. Aynı açıklama için son verilen cevap geçerlidir."""
    yol = Path(yol)
    birlesik = {(a, round(float(t), 2)): k for a, t, k in yukle(yol)}
    for a, t, k in yeni:
        birlesik[(str(a), round(float(t), 2))] = k
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(json.dumps({
        "surum": 1,
        "guncelleme": dt.datetime.now().isoformat(timespec="seconds"),
        "ornekler": [{"aciklama": a, "tutar": t, "kategori": k} for (a, t), k in birlesik.items()],
    }, ensure_ascii=False, indent=1), encoding="utf-8")


def sifirla(yol: Path | str) -> None:
    Path(yol).unlink(missing_ok=True)
