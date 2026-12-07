"""Izohga javobni EGASI aytadi: Jarvis izohni o'zbekchaga o'girib so'raydi, javobni inglizchaga o'girib yozadi.

Egasining talabi (2026-11-24): «ikkala kanaldagi video va Shorts izohlariga javob yozmabdi. Ularni menga
o'zbekchada tarjima qilib so'rasin, javobini aytaman va o'zi javob yozadi».

Tartib:
  1. Izohchi (`yt_community`) yangi tomoshabin izohini topadi va o'zining inglizcha javob TAKLIFINI tayyorlaydi.
  2. Shu modul izohni va taklifni o'zbekchaga o'girib, egasiga Telegram bot orqali «Izoh #N» deb yuboradi.
  3. Egasi o'sha xabarga «javob berish» (reply) qilib o'zbekcha yozadi (yoki ovozli xabar) —
     yoki «#N matn» deb yozadi. «ha» — Jarvis taklifi ketadi; «o'tkaz» — javobsiz qoladi.
  4. Jarvis egasining javobini tabiiy inglizchaga o'girib, kanal nomidan izohga javob qilib yozadi
     va egasiga «yozildi» deb aytadi.
  5. 12 soatda javob kelmasa — Jarvis taklifi o'zi ketadi (izoh javobsiz qolib ketmasin). Taklif bo'lmasa
     (haqorat, tanqid) — javobsiz qoladi.

Tarjima — Jarvisning bepul modeli (router). Holat: data/youtube-izoh-savol.json.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any

from . import config

log = logging.getLogger(__name__)

KUTISH_SOAT = 12
HA = re.compile(r"^\s*(ha|xa|ok|mayli|yoz|yuboraver|jo'nat|tasdiq|👍)\W*$", re.I)
OTKAZ = re.compile(r"^\s*(o'?tkaz|yo'?q|kerak\s*emas|javob\s*berma|skip)\W*$", re.I)
RAQAM = re.compile(r"^\s*#\s*(\d+)\s*[:.\-]?\s*(.*)$", re.S)


def _fayl():
    return config.DATA / "youtube-izoh-savol.json"


def _yukla() -> dict[str, Any]:
    try:
        return json.loads(_fayl().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"n": 0, "savollar": {}, "xabar": {}}


def _saqla(st: dict[str, Any]) -> None:
    _fayl().write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def _hozir() -> str:
    return f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}"


async def _tarjima(matn: str, qaysi: str) -> str:
    """qaysi='uz' — o'zbekchaga (egasiga), 'en' — YouTube javobi uchun tabiiy inglizchaga."""
    if not matn.strip():
        return ""
    from .llm import router

    if qaysi == "uz":
        sys = ("Translate the text into natural Uzbek (Latin script). Keep names. Output only the translation.")
    else:
        sys = ("The channel owner wrote a reply to a viewer's YouTube comment in Uzbek. Turn it into a short, "
               "warm, natural English reply from the channel (max 2 sentences, no hashtags, no links, keep the "
               "owner's meaning exactly, add nothing he did not say). Output only the reply.")
    try:
        res = await router.chat([{"role": "system", "content": sys}, {"role": "user", "content": matn}],
                                None, temperature=0.2, fast=True, first_token_timeout=10)
        return (res.text or "").strip().strip('"')
    except Exception as exc:  # noqa: BLE001
        log.info("Izoh tarjimasi bo'lmadi: %s", exc)
        return ""


def soralganmi(comment_id: str) -> bool:
    return any(s["comment_id"] == comment_id for s in _yukla()["savollar"].values())


async def sora(kanal_key: str, kanal_title: str, video_title: str, comment_id: str, muallif: str,
               izoh: str, taklif_en: str) -> bool:
    """Egasiga Telegramda so'raydi. Yuborilsa True."""
    from .integrations import telegram as tg
    from .integrations import telegram_user as tu

    chat = tg.owner_chat()
    from .integrations.tg_caller import caller

    bot = tg.connected() and bool(chat)
    if not bot and not tu.connected() and not caller.connected():
        return False
    st = _yukla()
    n = st["n"] + 1
    izoh_uz = await _tarjima(izoh, "uz") or izoh
    taklif_uz = await _tarjima(taklif_en, "uz") if taklif_en else ""
    matn = (f"💬 Izoh #{n} — {kanal_title}\n"
            f"Video: {video_title.replace('#Shorts', '').strip()}\n\n"
            f"{muallif} yozdi:\n«{izoh_uz}»\n(asli: {izoh[:300]})\n\n"
            + (f"Mening taklifim: «{taklif_uz}»\n\n" if taklif_uz else
               "Bunga javob yozmaslikni taklif qilaman (tanqid yoki haqorat).\n\n")
            + "Javob: shu xabarga «Ответить» qilib o'zbekcha yozing — inglizchaga o'girib qo'yaman.\n"
              f"«ha» — taklifim ketadi, «o'tkaz» — javobsiz qoladi. Yoki: #{n} javob matni.\n"
            + (f"{KUTISH_SOAT} soatda javob bo'lmasa, taklifim o'zi ketadi." if taklif_en else ""))
    try:
        if bot:
            res = await tg.api("sendMessage", chat_id=chat, text=matn[:4000], disable_web_page_preview=True)
            mid = res.get("message_id")
        elif tu.connected():   # egasi Jarvis bilan «Saqlangan xabarlar» (Избранное) orqali gaplashadi
            m = await tu.account.client.send_message("me", tu.JARVIS_PREFIX + matn[:4000], link_preview=False)
            mid = m.id
        else:   # Jarvisning ikkinchi akkaunti egasiga yozadi; egasi shu xabarga javob qaytaradi
            m = await caller.client.send_message(await caller._owner_id(), matn[:4000], link_preview=False)
            mid = m.id
    except Exception as exc:  # noqa: BLE001
        log.warning("Izoh savoli yuborilmadi: %s", exc)
        return False
    st["n"] = n
    st["savollar"][str(n)] = {"comment_id": comment_id, "kanal": kanal_key, "video": video_title,
                              "izoh": izoh, "taklif": taklif_en, "vaqt": _hozir(), "holat": "kutilmoqda"}
    st["xabar"][str(mid)] = str(n)
    _saqla(st)
    return True


async def _yoz(s: dict[str, Any], javob_en: str) -> None:
    from . import yt_channels
    from .integrations import youtube
    from .yt_autopilot import use_channel

    c = yt_channels.get(s["kanal"])
    with use_channel(c.key), youtube.use_role(c.role):
        await youtube.reply_to_comment(s["comment_id"], javob_en)


async def egasi_javobi(matn: str, reply_to_id: int | None) -> str | None:
    """Egasining xabari izoh savoliga javobmi? Bo'lsa — bajaradi va egasiga aytiladigan gapni qaytaradi.
    Izohga tegishli bo'lmasa None (xabar odatdagidek Jarvisga ketadi)."""
    st = _yukla()
    n = st["xabar"].get(str(reply_to_id)) if reply_to_id else None
    m = RAQAM.match(matn or "")
    if not n and m and m.group(1) in st["savollar"]:
        n, matn = m.group(1), m.group(2)
    if not n:
        return None
    s = st["savollar"].get(n)
    if not s:
        return None
    if s["holat"] != "kutilmoqda":
        return f"Izoh #{n} ga allaqachon javob berilgan ({s['holat']})."
    matn = (matn or "").strip()
    if OTKAZ.match(matn):
        s["holat"] = "o'tkazildi"
        _saqla(st)
        return f"Izoh #{n} javobsiz qoldirildi."
    if HA.match(matn):
        if not s.get("taklif"):
            return f"Izoh #{n} uchun taklifim yo'q edi — javob matnini yozing yoki «o'tkaz» deng."
        javob = s["taklif"]
    else:
        javob = await _tarjima(matn, "en")
        if not javob:
            return f"Izoh #{n}: javobingizni inglizchaga o'gira olmadim, birozdan keyin qayta yozing."
    try:
        await _yoz(s, javob)
    except Exception as exc:  # noqa: BLE001
        return f"Izoh #{n}: YouTube'ga yozib bo'lmadi ({str(exc)[:120]})."
    s.update(holat="egasi javob berdi", javob=javob, javob_vaqt=_hozir())
    _saqla(st)
    return f"✅ Izoh #{n} ga javob yozildi:\n«{javob}»"


async def muddati_otganlar() -> list[str]:
    """12 soatdan beri javobsiz savollar: taklif bo'lsa — o'sha yoziladi, bo'lmasa — javobsiz yopiladi."""
    st = _yukla()
    hozir = datetime.now(timezone.utc)
    natija = []
    for n, s in st["savollar"].items():
        if s["holat"] != "kutilmoqda":
            continue
        t = datetime.strptime(s["vaqt"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        if (hozir - t).total_seconds() < KUTISH_SOAT * 3600:
            continue
        if s.get("taklif"):
            try:
                await _yoz(s, s["taklif"])
            except Exception as exc:  # noqa: BLE001
                log.info("Kechikkan izoh javobi yozilmadi: %s", exc)
                continue
            s.update(holat="Jarvis taklifi yozildi (egasi javob bermadi)", javob=s["taklif"], javob_vaqt=_hozir())
            natija.append(f"Izoh #{n}: {KUTISH_SOAT} soatda javob bo'lmadi, taklifim yozildi.")
        else:
            s["holat"] = "javobsiz yopildi"
    _saqla(st)
    return natija
