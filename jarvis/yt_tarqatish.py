"""Tarqatish: chiqqan Shorts'ni TikTok, Instagram va Facebook uchun tayyorlab qo'yadi.

Nega kerak. Bitta Shorts — tayyor tik video. Uni boshqa tarmoqlarga ham qo'yish qo'shimcha
tomoshabin beradi va qo'shimcha video yasashni talab qilmaydi.

Jarvis nima qiladi: har chiqqan Shorts uchun papka ochadi — ichida videoning o'zi va har tarmoq
uchun tayyor matn (sarlavha, izoh, heshteglar).

Jarvis nima QILMAYDI (halol): TikTok/Instagram/Facebook'ga o'zi yuklamaydi. Buning uchun o'sha
tarmoqlarda akkaunt va ularning dasturchi ruxsati kerak — akkauntni egasi o'zi ochadi (telefon
raqami va parol kiritiladi, buni Jarvis qilmaydi). Akkaunt ochilgach yuklash qo'lda: papkadagi
videoni tanlab, matnni nusxalab qo'yish — bir video uchun bir daqiqacha.

Ixtiyoriy: sozlamada integrations.youtube.tarqatish_telegram = true bo'lsa, har yangi video egasiga
Telegram orqali ham yuboriladi (telefondan to'g'ridan-to'g'ri yuklash uchun). Standart — o'chiq.
Video nusxalanmaydi (qattiq havola), shuning uchun diskda qo'shimcha joy olmaydi.
Holat: data/youtube-tarqatish-<kanal>.json.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import config

log = logging.getLogger("jarvis.yt_tarqatish")

ILDIZ = config.WORKSPACE / "tarqatish"
ORQAGA_KUN = 4            # shundan eski Shorts tayyorlanmaydi (yangi tarmoqqa eski video kerak emas)
NUSXA_CHEGARA = 80 * 1024 * 1024   # qattiq havola chiqmasa, shundan kichik fayl nusxalanadi
TELEGRAM_CHEGARA = 48 * 1024 * 1024

HESHTEG = {
    "beam": {"tiktok": "#engineering #engineeringfails #disaster #history #architecture",
             "instagram": "#engineering #civilengineering #disaster #history #architecture #engineeringfails",
             "facebook": "#engineering #disaster #history"},
    "mirl": {"tiktok": "#ai #automation #smallbusiness #aitools #claudecode",
             "instagram": "#ai #automation #smallbusiness #aitools #entrepreneur #claudecode",
             "facebook": "#ai #automation #smallbusiness"},
}

YO_RIQNOMA = """BU PAPKA NIMA

Jarvis YouTube'ga chiqqan har Shorts'ni shu yerga boshqa tarmoqlar uchun tayyorlab qo'yadi.
Har papkada:
  - video.mp4  — tayyor tik video (YouTube'dagi bilan bir xil)
  - matn.txt   — TikTok, Instagram va Facebook uchun tayyor sarlavha va heshteglar

QANDAY QO'YILADI (bir video — bir daqiqa)
  1. Tarmoq ilovasini oching (TikTok / Instagram / Facebook), "+" ni bosing.
  2. video.mp4 ni tanlang.
  3. matn.txt dan o'sha tarmoq bo'limidagi matnni nusxalab, izoh joyiga qo'ying.
  4. Chiqaring.

MUHIM
  - Akkauntni o'zingiz ochasiz: telefon raqami va parolni Jarvis kiritmaydi.
  - Jarvis bu tarmoqlarga o'zi yuklay olmaydi (ularning ruxsati kerak). Qo'ymasangiz hech narsa
    buzilmaydi — YouTube ishi o'z yo'lida davom etadi.
  - Videolarni telefonga Telegram orqali olishni istasangiz, Jarvisga ayting:
    "tarqatish videolarini Telegramga yubor".
  - Bir kunda bir tarmoqqa 1-3 ta video yetarli. Eskilarini qo'yish shart emas.
"""


def _holat_fayli():
    from .yt_autopilot import P

    return config.DATA / f"youtube-tarqatish-{P().key}.json"


def _yukla() -> dict[str, Any]:
    try:
        return json.loads(_holat_fayli().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"tayyor": {}}


def _saqla(st: dict[str, Any]) -> None:
    f = _holat_fayli()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")


def matn(short: dict[str, Any], kanal) -> str:
    """Uch tarmoq uchun tayyor matn. Model ishlatilmaydi — Shorts'ning o'z sarlavhasi va tavsifidan."""
    sarlavha = re.sub(r"\s*#shorts\b", "", str(short.get("title") or ""), flags=re.I).strip()
    tavsif = re.sub(r"\s+", " ", str(short.get("description") or "")).strip()
    birinchi = re.split(r"(?<=[.!?])\s", tavsif)[0][:180] if tavsif else ""
    h = HESHTEG.get(kanal.key, {"tiktok": "", "instagram": "", "facebook": ""})
    yt = f"Full story on YouTube: {kanal.title}"
    return (f"=== TikTok ===\n{sarlavha}\n{h['tiktok']}\n\n"
            f"=== Instagram (Reels) ===\n{sarlavha}\n\n{birinchi}\n{yt}\n\n{h['instagram']}\n\n"
            f"=== Facebook (Reels) ===\n{sarlavha}\n{birinchi}\n{yt}\n{h['facebook']}\n")


def _video_qo_y(manba: Path, joy: Path) -> str:
    """Videoni papkaga qo'yadi: avval qattiq havola (joy olmaydi), bo'lmasa kichik faylni nusxalaydi."""
    if joy.exists():
        return "bor"
    try:
        os.link(manba, joy)
        return "havola"
    except OSError:
        if manba.stat().st_size <= NUSXA_CHEGARA:
            shutil.copy2(manba, joy)
            return "nusxa"
    return ""


async def run_once() -> str:
    """Yaqinda CHIQQAN (ochiq) Shorts'lar uchun papka tayyorlaydi."""
    from . import settings, sifat, yt_autopilot

    if not sifat.yoqilganmi("tarqatish"):
        return "Tarqatish o'chirilgan."
    kanal = yt_autopilot.P()
    st = _yukla()
    done = yt_autopilot.load_state()["done"]
    hozir = datetime.now(timezone.utc)
    chegara = (hozir - timedelta(days=ORQAGA_KUN)).strftime("%Y-%m-%dT%H:%M:%SZ")
    hozir_s = hozir.strftime("%Y-%m-%dT%H:%M:%SZ")
    telegramga = bool(settings.get("integrations", "youtube", "tarqatish_telegram"))
    yangi: list[str] = []
    for s in yt_autopilot.load_bank()["shorts"]:
        d = done.get(s["id"])
        if not d or s["id"] in st["tayyor"]:
            continue
        chiqish = str(d.get("publish_at") or "")
        if not chegara <= chiqish <= hozir_s:        # hali chiqmagan yoki juda eski
            continue
        manba = Path(str(d.get("path") or ""))
        if manba.suffix.lower() != ".mp4" or not manba.exists():
            continue
        papka = ILDIZ / re.sub(r'[<>:"/\\|?*]', "", kanal.title) / f"{chiqish[:10]} {s['id'][:50]}"
        papka.mkdir(parents=True, exist_ok=True)
        usul = _video_qo_y(manba, papka / "video.mp4")
        if not usul:
            continue
        (papka / "matn.txt").write_text(matn(s, kanal), encoding="utf-8")
        st["tayyor"][s["id"]] = {"papka": str(papka), "sana": chiqish[:10]}
        yangi.append(s["title"])
        if telegramga and manba.stat().st_size <= TELEGRAM_CHEGARA:
            try:
                from .integrations import telegram

                chat = telegram.owner_chat()
                if telegram.connected() and chat:
                    await telegram.send_file(chat, str(papka / "video.mp4"),
                                             (papka / "matn.txt").read_text(encoding="utf-8")[:900])
            except Exception as exc:  # noqa: BLE001 — Telegram yetmasa ham papka tayyor
                log.debug("Tarqatish: Telegramga yuborilmadi: %s", exc)
    if yangi:
        ILDIZ.mkdir(parents=True, exist_ok=True)
        (ILDIZ / "QANDAY-QOYISH.txt").write_text(YO_RIQNOMA, encoding="utf-8")
        _saqla(st)
    return (f"Tarqatish [{kanal.title}]: {len(yangi)} ta yangi Shorts boshqa tarmoqlar uchun tayyorlandi "
            f"(workspace/tarqatish)." if yangi else f"Tarqatish [{kanal.title}]: yangi Shorts yo'q.")


def holat_matni() -> str:
    st = _yukla()
    t = st.get("tayyor") or {}
    if not t:
        return "Boshqa tarmoqlar uchun hali hech narsa tayyorlanmagan."
    oxirgi = sorted(t.values(), key=lambda x: x.get("sana", ""))[-5:]
    return (f"Boshqa tarmoqlar uchun {len(t)} ta Shorts tayyor (workspace/tarqatish papkasida). Oxirgilari:\n"
            + "\n".join(f"- {x['sana']}: {Path(x['papka']).name}" for x in oxirgi))
