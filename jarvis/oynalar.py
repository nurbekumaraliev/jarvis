"""Jarvis oynalarini tartibda saqlash: ortiqcha (takror) oynalar o'zi yopiladi, bittasi qoladi.

Egasining buyrug'i (2026-11-23): «oynalar juda ko'payib ketsa, ishlatilmasa — keraksizlari o'zi yopilsin».
Jarvis har ishga tushganda yangi oyna ochardi; qayta-qayta ishga tushsa, ekranda o'nlab bir xil oyna yig'ilardi.

Qoida:
  - Yangi oyna ochishdan oldin: Jarvis oynasi allaqachon bo'lsa — yangisi ochilmaydi, borining o'zi oldinga chiqadi.
  - Har daqiqada tekshiruv: Jarvis oynasi bittadan ko'p bo'lsa, eng oxirgi ishlatilgani qoladi, qolganlari yopiladi.
    Yangi ochilgan oyna darhol yopilmaydi — ikki tekshiruv ketma-ket (kamida bir daqiqa) ortiqcha turgani yopiladi.
Faqat Jarvisning O'Z ilova oynalari hisobga olinadi (sarlavhasi aynan «Jarvis» yoki «Jarvis — kirish»).
Oddiy brauzer oynalari, boshqa dasturlar va boshqa Jarvislar (Video Jarvis, RBA Biznes...) ga tegilmaydi.
O'chirish: .env fayliga JARVIS_TIDY_WINDOWS=0.
"""
from __future__ import annotations

import asyncio
import logging
import os
import sys

log = logging.getLogger(__name__)

SARLAVHALAR = {"Jarvis", "Jarvis — kirish"}
OYNA_SINFI = "Chrome_WidgetWin_1"   # Edge/Chrome ilova oynasi
ORALIQ = 60                          # soniya
WM_CLOSE = 0x0010
SW_RESTORE = 9

_oldingi_ortiqcha: set[int] = set()


def yoqilganmi() -> bool:
    return sys.platform == "win32" and os.getenv("JARVIS_TIDY_WINDOWS", "1") != "0"


def oynalar() -> list[int]:
    """Jarvis ilova oynalari, ekrandagi tartibda: birinchisi — eng oxirgi ishlatilgani."""
    if sys.platform != "win32":
        return []
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    topildi: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _har_biri(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        sinf = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, sinf, 64)
        if sinf.value != OYNA_SINFI:
            return True
        uzunlik = user32.GetWindowTextLengthW(hwnd)
        if not 0 < uzunlik < 40:
            return True
        nom = ctypes.create_unicode_buffer(uzunlik + 1)
        user32.GetWindowTextW(hwnd, nom, uzunlik + 1)
        if nom.value.strip() in SARLAVHALAR:
            topildi.append(int(hwnd))
        return True

    user32.EnumWindows(_har_biri, 0)
    return topildi


def korsat() -> bool:
    """Jarvis oynasi bor bo'lsa — oldinga chiqaradi va True qaytaradi (yangi oyna ochish shart emas)."""
    if not yoqilganmi():
        return False
    try:
        bor = oynalar()
        if not bor:
            return False
        import ctypes

        user32 = ctypes.windll.user32
        if user32.IsIconic(bor[0]):
            user32.ShowWindow(bor[0], SW_RESTORE)
        user32.SetForegroundWindow(bor[0])
        return True
    except Exception:  # noqa: BLE001
        log.debug("oynani ko'rsatib bo'lmadi", exc_info=True)
        return False


def tartibla(darhol: bool = False) -> int:
    """Ortiqcha Jarvis oynalarini yopadi, eng oxirgi ishlatilganini qoldiradi. Nechta yopilganini qaytaradi.
    darhol=False: faqat oldingi tekshiruvda ham ortiqcha bo'lgan oynalar yopiladi (yangi ochilganiga tegilmaydi)."""
    global _oldingi_ortiqcha
    if not yoqilganmi():
        return 0
    import ctypes

    bor = oynalar()
    ortiqcha = bor[1:]
    yopiladigan = ortiqcha if darhol else [h for h in ortiqcha if h in _oldingi_ortiqcha]
    for hwnd in yopiladigan:
        ctypes.windll.user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
    _oldingi_ortiqcha = set(ortiqcha) - set(yopiladigan)
    if yopiladigan:
        log.info("Ortiqcha Jarvis oynalari yopildi: %d ta (bittasi qoldi)", len(yopiladigan))
    return len(yopiladigan)


async def loop() -> None:
    """Fonda: har daqiqada ortiqcha oynalarni yopadi."""
    if not yoqilganmi():
        return
    while True:
        await asyncio.sleep(ORALIQ)
        try:
            await asyncio.to_thread(tartibla)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            log.debug("oynalarni tartiblashda xato", exc_info=True)
