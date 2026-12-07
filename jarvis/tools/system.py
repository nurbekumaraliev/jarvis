"""Kompyuterni boshqarish vositalari (Windows)."""
from __future__ import annotations

import asyncio
import os
import re
import subprocess
from datetime import datetime
from typing import Any

from .. import config
from . import P, ToolError, params, tool

SAFE_START = re.compile(
    r"^\s*(Get-|Test-Path|Select-String|Measure-Object|Resolve-Path|where(\.exe)?\s|dir\b|ls\b|"
    r"yt-dlp\b|ffprobe\b|ffmpeg\b|python(\.exe)?\s+(--version|-c\s)|node\s+--version|git\s+(status|log|diff)\b|"
    r"ipconfig\b|systeminfo\b|tasklist\b|hostname\b|whoami\b|echo\b|type\b|cat\b)",
    re.I,
)
DANGER = re.compile(
    r"(Remove-Item|\brm\b|\bdel\b|\brmdir\b|\bformat\b|shutdown|Restart-Computer|Stop-Computer|Stop-Process|"
    r"taskkill|Set-ItemProperty|New-ItemProperty|\breg\s|Set-ExecutionPolicy|Invoke-WebRequest|iwr\b|curl\b|"
    r"Start-Process|Out-File|Set-Content|Add-Content|Move-Item|Rename-Item|Copy-Item|>|pip\s+install|npm\s+i)",
    re.I,
)


def command_risk(args: dict[str, Any]) -> str:
    cmd = str(args.get("command", ""))
    if args.get("background"):
        return "ask"
    if SAFE_START.match(cmd) and not DANGER.search(cmd):
        return "safe"
    return "ask"


def _env() -> dict[str, str]:
    env = os.environ.copy()
    env["PATH"] = str(config.VENV_SCRIPTS) + os.pathsep + env.get("PATH", "")
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


def _kill_tree(pid: int) -> None:
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, check=False)  # noqa: S603,S607


async def run_powershell(command: str, timeout: float = 120, cwd: str | None = None) -> tuple[int, str]:
    script = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; $ProgressPreference='SilentlyContinue'; " + command
    proc = await asyncio.create_subprocess_exec(
        "powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, stdin=asyncio.subprocess.DEVNULL,
        cwd=cwd or str(config.WORKSPACE), env=_env(),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        await asyncio.to_thread(_kill_tree, proc.pid)
        raise ToolError(f"Buyruq {int(timeout)} soniyada tugamadi va to'xtatildi. "
                        "Uzoq ishlar uchun timeout ni oshiring yoki background=true qiling.") from None
    text = out.decode("utf-8", errors="replace").replace("\r\n", "\n").strip()
    return proc.returncode or 0, text


@tool(
    "run_command", "Buyruq",
    "Run a Windows PowerShell command on the user's PC (cwd = workspace). Use for python scripts, ffmpeg, "
    "yt-dlp, git, npm, pip install, file operations. Returns exit code and output. "
    "Set background=true for long-running servers/apps (returns immediately). timeout in seconds (max 3600).",
    params(["command"], command=P("string", "PowerShell command"), timeout=P("integer"),
           cwd=P("string", "Working folder"), background=P("boolean")),
    risk_fn=command_risk,
    timeout=3700,
)
async def run_command(command: str, timeout: int = 120, cwd: str | None = None, background: bool = False,
                      ctx=None) -> str:
    folder = cwd or str(config.WORKSPACE)
    if not os.path.isdir(folder):
        raise ToolError(f"Papka topilmadi: {folder}")
    if background:
        log_path = config.DATA / f"bg-{datetime.now():%Y%m%d-%H%M%S}.log"
        with open(log_path, "wb") as log_file:
            proc = subprocess.Popen(  # noqa: S603
                ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
                cwd=folder, env=_env(), stdout=log_file, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        await asyncio.sleep(3)
        early = log_path.read_text(encoding="utf-8", errors="replace")[-2000:]
        state = "ishlayapti" if proc.poll() is None else f"tugadi (kod {proc.returncode})"
        return f"Fonda ishga tushdi, PID {proc.pid}, holat: {state}. Jurnal: {log_path}\n{early}"
    code, out = await run_powershell(command, timeout=min(max(int(timeout or 120), 5), 3600), cwd=folder)
    return f"[chiqish kodi {code}]\n{out or '(chiqish yo‘q)'}"


@tool(
    "open_item", "Ochish",
    "Open an app (e.g. 'chrome', 'notepad', 'telegram', 'excel'), a website URL, a file or a folder on the PC.",
    params(["target"], target=P("string")),
)
async def open_item(target: str, ctx=None) -> str:
    t = target.strip()
    safe = t.replace("'", "''")
    code, out = await run_powershell(f"Start-Process '{safe}'", timeout=20)
    if code == 0:
        return f"Ochildi: {t}"
    code2, apps = await run_powershell(
        f"Get-StartApps | Where-Object {{ $_.Name -like '*{safe}*' }} | Select-Object -First 3 | "
        "ForEach-Object { $_.Name + '|' + $_.AppID }", timeout=20)
    rows = [r for r in apps.splitlines() if "|" in r]
    if rows:
        name, appid = rows[0].split("|", 1)
        await run_powershell(f"Start-Process 'shell:AppsFolder\\{appid}'", timeout=20)
        return f"Ochildi: {name}"
    raise ToolError(f"Ochib bo'lmadi: {t}. {out[:300]}")


@tool(
    "take_screenshot", "Skrinshot",
    "Take a screenshot of the main screen. Returns the PNG path; use analyze_image to see what is on it.",
)
async def take_screenshot(ctx=None) -> str:
    path = config.WORKSPACE / "yuklamalar" / f"skrinshot-{datetime.now():%Y%m%d-%H%M%S}.png"
    script = (
        "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
        "$b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds; "
        "$img=New-Object System.Drawing.Bitmap $b.Width,$b.Height; "
        "[System.Drawing.Graphics]::FromImage($img).CopyFromScreen($b.Location,[System.Drawing.Point]::Empty,$b.Size); "
        f"$img.Save('{path}')"
    )
    code, out = await run_powershell(script, timeout=30)
    if code != 0 or not path.exists():
        raise ToolError(f"Skrinshot olinmadi: {out[:300]}")
    return f"Skrinshot saqlandi: {path}"


@tool(
    "set_volume", "Ovoz balandligi",
    "Change system volume: action = up | down | mute; steps = 1..50 (each ~2%).",
    params(["action"], action=P("string", enum=["up", "down", "mute"]), steps=P("integer")),
)
async def set_volume(action: str, steps: int = 10, ctx=None) -> str:
    key = {"up": 175, "down": 174, "mute": 173}.get(action)
    if key is None:
        raise ToolError("action: up, down yoki mute")
    n = 1 if action == "mute" else max(1, min(int(steps or 10), 50))
    await run_powershell(f"$w=New-Object -ComObject WScript.Shell; 1..{n} | % {{ $w.SendKeys([char]{key}) }}", 20)
    return f"Ovoz: {action} ({n})"


QUVVAT_BELGI = config.DATA / "quvvat_buyruq.json"


@tool(
    "computer_power", "Kompyuter quvvati",
    "Restart, shut down, sleep or lock the owner's PC, or cancel a pending restart/shutdown. Use when the owner "
    "says e.g. 'kompyuterni o'chirib yoq', 'qayta yoq', 'o'chir', 'uxlat', 'qulfla', 'bekor qil' (from chat, "
    "phone app or Telegram). action = restart | shutdown | sleep | lock | cancel. delay = seconds before "
    "restart/shutdown (default 60, so the reply reaches the owner first). After a restart Jarvis starts again "
    "by itself (auto-login + watchdog) and messages the owner on Telegram. After 'shutdown' Jarvis cannot turn "
    "the PC back on — say so in the reply.",
    params(["action"], action=P("string", enum=["restart", "shutdown", "sleep", "lock", "cancel"]),
           delay=P("integer", "seconds, 10..3600")),
)
async def computer_power(action: str, delay: int = 60, ctx=None) -> str:
    import json
    import time
    act = str(action or "").strip().lower()
    wait = max(10, min(int(delay or 60), 3600))
    if act == "cancel":
        subprocess.run(["shutdown", "/a"], capture_output=True, check=False)  # noqa: S603,S607
        QUVVAT_BELGI.unlink(missing_ok=True)
        return "Rejadagi qayta yoqish/o'chirish bekor qilindi."
    if act == "lock":
        subprocess.run(["rundll32.exe", "user32.dll,LockWorkStation"], check=False)  # noqa: S603,S607
        return "Kompyuter qulflandi (ekran yopildi). Jarvis ishlashda davom etadi."
    if act == "sleep":
        # uxlaganda Jarvis ham to'xtaydi — kompyuter uyg'otilguncha javob bermaydi
        await run_powershell("Start-Sleep 15; Add-Type -AssemblyName System.Windows.Forms; "
                             "[System.Windows.Forms.Application]::SetSuspendState('Suspend', $false, $false)",
                             timeout=5)
        return ("15 soniyadan keyin kompyuter uyqu rejimiga o'tadi. Uxlab turganda Jarvis javob bermaydi — "
                "kompyuterni qo'lda uyg'otish kerak.")
    if act not in ("restart", "shutdown"):
        raise ToolError("action: restart, shutdown, sleep, lock yoki cancel")
    flag = "/r" if act == "restart" else "/s"
    sabab = "Jarvis: egasining buyrug'i"
    r = subprocess.run(["shutdown", flag, "/t", str(wait), "/c", sabab], capture_output=True, text=True,  # noqa: S603,S607
                       check=False)
    if r.returncode != 0:
        raise ToolError(f"Windows buyruqni qabul qilmadi: {(r.stderr or r.stdout).strip()[:200]}")
    if act == "restart":
        QUVVAT_BELGI.write_text(json.dumps({"vaqt": time.time()}), encoding="utf-8")
        return (f"{wait} soniyadan keyin kompyuter qayta yonadi. Yonganidan keyin Jarvis o'zi ishga tushadi va "
                "Telegramga «qayta yondim» deb yozadi (odatda 2-3 daqiqa). Bekor qilish uchun: «bekor qil».")
    return (f"{wait} soniyadan keyin kompyuter O'CHADI. O'chgandan keyin Jarvis uni qayta yoqa olmaydi — "
            "kompyuterni qo'lda yoqish kerak. Bekor qilish uchun: «bekor qil».")


async def qayta_yonganini_ayt() -> None:
    """Kompyuter egasining buyrug'i bilan qayta yongan bo'lsa — Telegramga xabar."""
    if not QUVVAT_BELGI.exists():
        return
    import ctypes
    import json
    import time
    try:
        buyruq = float(json.loads(QUVVAT_BELGI.read_text(encoding="utf-8")).get("vaqt", 0))
    except (OSError, ValueError):
        buyruq = 0.0
    yongan = time.time() - ctypes.windll.kernel32.GetTickCount64() / 1000
    if yongan < buyruq:  # kompyuter hali qayta yonmagan (faqat Jarvis qayta ishga tushdi)
        if time.time() - buyruq > 6 * 3600:
            QUVVAT_BELGI.unlink(missing_ok=True)  # bekor qilingan eski buyruq
        return
    await asyncio.sleep(40)
    try:
        from ..integrations.telegram import notify_owner
        await notify_owner("✅ Kompyuter qayta yondi, Jarvis ishlayapti.")
    except Exception:  # noqa: BLE001
        pass
    QUVVAT_BELGI.unlink(missing_ok=True)
