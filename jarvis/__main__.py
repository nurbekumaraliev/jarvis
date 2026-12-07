"""Ishga tushirish:  .venv\\Scripts\\python.exe -m jarvis  (yoki start.bat / ish stolidagi «Jarvis» yorlig'i)"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import socket
import subprocess
import sys
import time
import urllib.request
import warnings

import uvicorn

from . import config

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _port_busy(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def _is_jarvis(host: str, port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://{host}:{port}/api/voices", timeout=3) as r:
            return "voices" in json.loads(r.read().decode("utf-8"))
    except Exception:  # noqa: BLE001
        return False


def _listener_pids(port: int) -> set[int]:
    out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True,  # noqa: S603,S607
                         creationflags=NO_WINDOW).stdout
    pids = set()
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[1].endswith(f":{port}") and parts[3].upper() == "LISTENING":
            pids.add(int(parts[4]))
    return pids


def _command_line(pid: int) -> str:
    out = subprocess.run(  # noqa: S603
        ["powershell.exe", "-NoProfile", "-Command",
         f"(Get-CimInstance Win32_Process -Filter 'ProcessId={pid}').CommandLine"],
        capture_output=True, text=True, creationflags=NO_WINDOW)
    return out.stdout.strip()


def _parent_pid(pid: int) -> int:
    out = subprocess.run(  # noqa: S603
        ["powershell.exe", "-NoProfile", "-Command",
         f"(Get-CimInstance Win32_Process -Filter 'ProcessId={pid}').ParentProcessId"],
        capture_output=True, text=True, creationflags=NO_WINDOW)
    try:
        return int(out.stdout.strip())
    except ValueError:
        return 0


# --- Buzilgan kodni o'zi tiklash (2026-12-05) ---
# 2026-12-04 kodga kiritilgan bitta xato Jarvisni 1 kun yoqmay qo'ydi. Endi kuzatuvchi 2 daqiqa sog' ishlagan
# kodning nusxasini saqlaydi; yangi kod bilan Jarvis ketma-ket 3 marta yiqilsa — o'sha nusxani qaytaradi,
# buzilgan fayllarni data\buzilgan-kod-* ga qo'yadi va Telegram orqali egasiga xabar beradi.
YAXSHI_KOD = config.DATA / "oxirgi-yaxshi-kod"
TIKLANDI_BELGI = config.DATA / "kod-tiklandi.txt"


def _kod_fayllari(ildiz) -> dict[str, bytes]:
    out = {}
    for f in ildiz.rglob("*.py"):
        if "__pycache__" not in f.parts:
            try:
                out[f.relative_to(ildiz).as_posix()] = f.read_bytes()
            except OSError:
                pass
    return out


def _yaxshi_kodni_saqla() -> None:
    try:
        joriy = _kod_fayllari(config.ROOT / "jarvis")
        if joriy == _kod_fayllari(YAXSHI_KOD):
            return
        import shutil

        tmp = YAXSHI_KOD.with_name(YAXSHI_KOD.name + ".yangi")
        shutil.rmtree(tmp, ignore_errors=True)
        for rel, data in joriy.items():
            (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            (tmp / rel).write_bytes(data)
        shutil.rmtree(YAXSHI_KOD, ignore_errors=True)
        tmp.rename(YAXSHI_KOD)
    except OSError as exc:
        print(f"  Yaxshi kod nusxasini saqlab bo'lmadi: {exc}")


def _yaxshi_kodni_tikla() -> bool:
    """Farq qilgan .py fayllarni oxirgi ishlagan nusxaga qaytaradi. Biror narsa qaytarilgan bo'lsa — True."""
    yaxshi = _kod_fayllari(YAXSHI_KOD)
    if not yaxshi:
        return False
    ildiz = config.ROOT / "jarvis"
    joriy = _kod_fayllari(ildiz)
    ozgargan = sorted(r for r in set(yaxshi) | set(joriy) if yaxshi.get(r) != joriy.get(r))
    if not ozgargan:
        return False
    buzilgan = config.DATA / time.strftime("buzilgan-kod-%Y%m%d-%H%M%S")
    for rel in ozgargan:
        if rel in joriy:
            (buzilgan / rel).parent.mkdir(parents=True, exist_ok=True)
            (buzilgan / rel).write_bytes(joriy[rel])
        if rel in yaxshi:
            (ildiz / rel).parent.mkdir(parents=True, exist_ok=True)
            (ildiz / rel).write_bytes(yaxshi[rel])
        else:
            (ildiz / rel).unlink(missing_ok=True)  # yangi qo'shilgan fayl — buzilgan nusxada saqlanib qoldi
    TIKLANDI_BELGI.write_text(chr(10).join(ozgargan) + f"{chr(10) * 2}Buzilgan nusxa: {buzilgan}", encoding="utf-8")
    return True


def supervise() -> None:
    """Kuzatuvchi: Jarvisni alohida jarayonda ishga tushiradi va kerak bo'lsa o'zi qayta ishga tushiradi —
    kod yangilansa (3-kod) darhol, yiqilsa bir necha soniyadan keyin. Oyna yopilsa yoki Ctrl+C — to'xtaydi."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    print("\n  J.A.R.V.I.S kuzatuvchisi: Jarvis yiqilsa yoki kodi yangilansa, o'zi qayta ishga tushadi.")
    if not replace_old_instance():
        sys.exit(1)
    env = {**os.environ, "JARVIS_CHILD": "1"}
    quick_fails = 0
    while True:
        started = time.time()
        try:
            child = subprocess.Popen([sys.executable, "-m", "jarvis"], env=env, cwd=str(config.ROOT))  # noqa: S603
            saqlandi = False
            while (code := child.poll()) is None:
                time.sleep(2)
                if not saqlandi and time.time() - started > 120:
                    saqlandi = True
                    _yaxshi_kodni_saqla()  # 2 daqiqa yiqilmay ishladi — bu kod sog'
        except KeyboardInterrupt:
            return
        if code == 0:
            return
        env["JARVIS_RESTARTED"] = "1"
        if code == 3:
            quick_fails = 0
            continue
        quick_fails = quick_fails + 1 if time.time() - started < 60 else 0
        if quick_fails >= 3 and _yaxshi_kodni_tikla():
            print("  Jarvis yangi kod bilan yoqilmayapti — oxirgi ishlagan kod qaytarildi, qayta ishga tushmoqda…")
            quick_fails = 0
            continue
        if quick_fails >= 6:
            print("  Jarvis ketma-ket yiqilyapti — to'xtatildi. data\\jarvis.log faylini ko'ring.")
            sys.exit(code)
        wait = min(60, 5 * max(1, quick_fails))
        print(f"\n  Jarvis to'xtab qoldi (kod {code}) — {wait} soniyadan keyin qayta ishga tushadi…\n")
        time.sleep(wait)


def keep_awake() -> None:
    """Jarvis ishlab turganda kompyuter uyquga ketmasin (ekran o'chishi mumkin). Jarvis yopilsa — bekor bo'ladi."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)


def replace_old_instance() -> bool:
    """Port band bo'lsa: eski Jarvis bo'lsa — uni to'xtatadi; boshqa dastur bo'lsa — tushuntiradi."""
    host, port = config.HOST, config.PORT
    if not _port_busy(host, port):
        return True
    if not _is_jarvis(host, port):
        print(f"\n  {port}-portni boshqa dastur band qilgan. .env fayliga JARVIS_PORT=8770 kabi boshqa port "
              "yozing va qayta ishga tushiring.\n")
        return False
    print("  Eski Jarvis hali ishlab turibdi — yangisi bilan almashtirilmoqda…")
    me = os.getpid()
    for pid in _listener_pids(port):
        top = pid  # eski kuzatuvchini ham to'xtatamiz, aks holda u eski Jarvisni qayta tiriltiradi
        for _ in range(6):
            parent = _parent_pid(top)
            if parent and parent != me and "-m jarvis" in _command_line(parent).lower():
                top = parent
            else:
                break
        if "jarvis" in _command_line(top).lower():
            subprocess.run(["taskkill", "/PID", str(top), "/T", "/F"], capture_output=True,  # noqa: S603,S607
                           creationflags=NO_WINDOW)
    for _ in range(40):
        if not _port_busy(host, port):
            return True
        time.sleep(0.25)
    print("  Eski Jarvisni to'xtatib bo'lmadi. Kompyuterni qayta yoqing yoki Vazifalar dispetcherida "
          "python.exe ni yoping.")
    return False


def main() -> None:
    if os.environ.get("JARVIS_CHILD") != "1" and not os.environ.get("JARVIS_NO_SUPERVISOR"):
        supervise()
        return
    keep_awake()
    # Read/WebSearch kabi xavfsiz vositalar ataylab ruxsatsiz bajariladi — bu ogohlantirish kerak emas.
    warnings.filterwarnings("ignore", message="can_use_tool will not be invoked")
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
        for stream in (sys.stdout, sys.stderr):
            try:
                stream.reconfigure(encoding="utf-8")
            except (AttributeError, ValueError):
                pass
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(config.DATA / "jarvis.log", encoding="utf-8"),
        ],
    )
    # HTTP kutubxonalari so'rov manzilini yozadi — Bitrix24 webhook va Telegram bot manzillarida maxfiy kalit bor.
    for noisy in ("httpx", "httpx2", "httpcore", "telethon", "openai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    # Kokoro ovozi har gapda «words count mismatch» yozib, jurnalni ko'mib yuboradi (ovozga ta'siri yo'q)
    logging.getLogger("phonemizer").setLevel(logging.ERROR)
    print("\n  J.A.R.V.I.S ishga tushmoqda…")
    if not replace_old_instance():
        sys.exit(1)
    from . import settings
    from .server import app

    from .llm_extra import IDS as extra_ids

    free_keys = any(settings.get("llm", p, "api_key") for p in ("gemini", "groq", "openrouter", "cloudflare", "mistral",
                                                                 "nvidia", *extra_ids))
    if not free_keys and not config.has_credentials():
        print("  Hali AI ulanmagan: oynada «Integratsiyalar» → Google Gemini kalitini kiriting (bepul).")
    server = uvicorn.Server(uvicorn.Config(app, host=config.HOST, port=config.PORT, log_level="warning"))
    try:
        asyncio.run(server.serve())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
