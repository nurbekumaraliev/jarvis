r"""Jarvis allaqachon ishlab turgan bo'lsa — faqat oynasini ochadi:  .venv\Scripts\python.exe -m jarvis.oyna

start.bat ikkinchi marta bosilganda shu chaqiriladi: yangi nusxa ishga tushmaydi (ikki nusxa bir-birini
to'xtatib, tinimsiz qayta ishga tushib yotardi), faqat ishlab turgan Jarvisning oynasi ochiladi.
Jarvis hali yuklanayotgan bo'lsa — bir daqiqagacha kutadi.
"""
from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
import webbrowser

from . import config

KUTISH = 60  # soniya


def port_ochiqmi() -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((config.HOST, config.PORT)) == 0


def och() -> None:
    try:  # oyna allaqachon ochiq bo'lsa — yangisi ochilmaydi, o'shani oldinga chiqaramiz
        from . import oynalar

        if oynalar.korsat():
            return
    except Exception:  # noqa: BLE001
        pass
    url = f"http://{config.HOST}:{config.PORT}/"
    edge = shutil.which("msedge") or next(
        (p for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                     r"C:\Program Files\Microsoft\Edge\Application\msedge.exe") if os.path.exists(p)), None)
    try:
        if edge:
            subprocess.Popen([edge, f"--app={url}", "--window-size=1200,880"])  # noqa: S603
            return
    except OSError:
        pass
    webbrowser.open(url)


def main() -> int:
    tugash = time.time() + KUTISH
    while time.time() < tugash:
        if port_ochiqmi():
            och()
            return 0
        time.sleep(1)
    print("  Jarvis javob bermayapti. Pastdagi paneldan qora «Jarvis» oynasini yoping va yorliqni qayta bosing.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
