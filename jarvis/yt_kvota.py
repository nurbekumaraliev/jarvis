"""YouTube kunlik kvotasi hisobchisi — muhim ishga (video chiqarish) limit yetishi uchun.

Nega kerak (2026-11-22/23): YouTube bir kunda 10 000 birlik beradi, ikkala kanal bitta hisobdan yeydi.
Ikki kun ketma-ket limit tugab qoldi: bitta videoga subtitr va pleylist qo'yilmadi. Eng qimmati —
subtitr yuklash (400 birlik). Tarjimon qo'shilgach kunlik ehtiyoj 10 000 dan oshib ketdi.

Qoida: MUHIM ishlar (video, muqova, inglizcha subtitr, pleylist) har doim ruxsat. IXTIYORIY ishlar
(tarjima subtitr, tarjima sarlavha) faqat ORTIQCHA limit bo'lsa bajariladi: kun davomida muhim ishlarga
kerak bo'ladigan zaxira olib qo'yiladi, undan ortgani ixtiyoriyga beriladi. Kun oxiriga yaqinlashgan sari
zaxira kichrayadi — ishlatilmay qolgan limit tarjimaga ketadi, kuyib ketmaydi.

Kvota kuni Tinch okeani vaqti bilan yarim tunda yangilanadi (Toshkentda taxminan soat 12:00-13:00).
Hisob taxminiy (Google aniq qoldiqni API orqali bermaydi), shuning uchun YouTube «limit tugadi» desa —
kun oxirigacha «tugagan» deb belgilanadi va ixtiyoriy ishlar to'xtaydi.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta
from typing import Any

from . import config

log = logging.getLogger(__name__)

KUNLIK = 10_000          # Google bergan kunlik limit (loyiha bo'yicha, hamma kanal birga)
MUHIM_KUNLIK = 8_000     # muhim ishlarga bir kunda kerak bo'ladigan taxminiy miqdor (2026-11-22 kuni ~9 000 ketgan)
XATO_ZAXIRA = 500        # hisob taxminiy bo'lgani uchun qo'shimcha ehtiyot

# Bir chaqiruv narxi (Google jadvali bo'yicha). Video yuklash 2025-yil oxiridan ~100 birlik.
NARX = {"o_qish": 1, "yozish": 50, "video": 100, "muqova": 50, "subtitr": 400}

FAYL = config.DATA / "youtube-kvota.json"


def _hozir_pt() -> datetime:
    try:
        from zoneinfo import ZoneInfo

        return datetime.now(ZoneInfo("America/Los_Angeles"))
    except Exception:  # noqa: BLE001 — tzdata yo'q bo'lsa: UTC-8 (yozda bir soat farq qiladi, hisobga ta'siri kichik)
        from datetime import timezone

        return datetime.now(timezone(timedelta(hours=-8)))


def _kun() -> str:
    return f"{_hozir_pt():%Y-%m-%d}"


def _yukla() -> dict[str, Any]:
    try:
        st = json.loads(FAYL.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        st = {}
    if st.get("kun") != _kun():
        st = {"kun": _kun(), "sarf": 0, "ixtiyoriy": 0, "tugadi": False, "tur": {}}
    return st


def _saqla(st: dict[str, Any]) -> None:
    try:
        FAYL.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def sarf(tur: str, ixtiyoriy: bool = False) -> None:
    """Muvaffaqiyatli chaqiruvdan keyin: sarfni yozib qo'yadi. Hech qachon xato ko'tarmaydi."""
    try:
        n = NARX.get(tur, 1)
        st = _yukla()
        st["sarf"] += n
        if ixtiyoriy:
            st["ixtiyoriy"] += n
        st["tur"][tur] = st["tur"].get(tur, 0) + n
        _saqla(st)
    except Exception:  # noqa: BLE001
        log.debug("kvota yozilmadi", exc_info=True)


def xato(matn: str) -> None:
    """YouTube xato qaytarganda chaqiriladi: «limit tugadi» bo'lsa — kun oxirigacha belgilab qo'yadi."""
    try:
        m = (matn or "").lower()
        if "quota" in m or "exceeded your" in m:
            st = _yukla()
            if not st["tugadi"]:
                st["tugadi"] = True
                _saqla(st)
                log.warning("YouTube kunlik limiti tugadi (hisob bo'yicha sarf: %s). Ixtiyoriy ishlar ertaga.",
                            st["sarf"])
    except Exception:  # noqa: BLE001
        log.debug("kvota xatosi yozilmadi", exc_info=True)


def tugadimi() -> bool:
    return bool(_yukla()["tugadi"])


def _qolgan_ulush() -> float:
    """Kvota kunining qancha qismi oldinda (1.0 = kun endi boshlandi, 0.0 = yangilanishga oz qoldi)."""
    h = _hozir_pt()
    return max(0.0, 1.0 - (h.hour * 3600 + h.minute * 60 + h.second) / 86400)


def ortiqcha_bormi(tur: str) -> bool:
    """Ixtiyoriy ish uchun: shu chaqiruvni qilsak ham muhim ishlarga limit yetadimi?"""
    try:
        st = _yukla()
        if st["tugadi"]:
            return False
        zaxira = MUHIM_KUNLIK * _qolgan_ulush() + XATO_ZAXIRA
        return st["sarf"] + NARX.get(tur, 1) <= KUNLIK - zaxira
    except Exception:  # noqa: BLE001
        return True


def holat_matni() -> str:
    st = _yukla()
    qoldi = max(0, KUNLIK - st["sarf"])
    return (f"YouTube limiti (taxminiy): bugun {st['sarf']} / {KUNLIK} birlik sarflandi, {qoldi} qoldi"
            f"{' — LIMIT TUGAGAN, ertaga tiklanadi' if st['tugadi'] else ''}. "
            f"Shundan tarjimaga: {st['ixtiyoriy']}.")
