"""Egamning Claude bilan yozishmalari: o'qish, qidirish va yangi buyruqlarni EGAM-BUYRUQLARI.md ga qo'shish.

Manba: C:\\Users\\<foydalanuvchi>\\.claude\\projects\\*\\*.jsonl (Claude Code suhbatlari, faqat shu kompyuterda).
Faqat matn olinadi: egamning xabarlari va Claude'ning javob matni. Vosita natijalari, kod va fayllar olinmaydi.
Indeks: data/yozishmalar.json (fayl o'zgarmasa qayta o'qilmaydi).
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from . import config

log = logging.getLogger("jarvis.yozishmalar")

MANBA = Path.home() / ".claude" / "projects"
INDEKS = config.DATA / "yozishmalar.json"
HOLAT = config.DATA / "yozishmalar_holat.json"
BUYRUQLAR = config.WORKSPACE / "EGAM-BUYRUQLARI.md"
YANGI_BOLIM = "## Yangi buyruqlar (avtomatik yig'iladi)"
MAX_YANGI = 60            # «Yangi buyruqlar» bo'limida eng ko'p qator
_MAXFIY = re.compile(r"(sk-[A-Za-z0-9_-]{12,}|AIza[0-9A-Za-z_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|"
                     r"\b\d{9,}:[A-Za-z0-9_-]{30,}\b|parol\s*[:=]\s*\S+|password\s*[:=]\s*\S+)", re.I)


def _toza(matn: str) -> str:
    matn = re.sub(r"<system-reminder>.*?</system-reminder>", "", matn, flags=re.S)
    matn = re.sub(r"<(command-[a-z-]+|local-command-[a-z]+|widget_context_hint)>.*?</\1>", "", matn, flags=re.S)
    return _MAXFIY.sub("[maxfiy]", matn).strip()


def _fayl_oqi(f: Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    loyiha = f.parent.name
    try:
        qatorlar = f.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return out
    for ln in qatorlar:
        try:
            d = json.loads(ln)
        except ValueError:
            continue
        tur = d.get("type")
        if tur not in ("user", "assistant") or d.get("isMeta") or d.get("isCompactSummary"):
            continue
        c = (d.get("message") or {}).get("content")
        if isinstance(c, list):
            c = "\n".join(b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text")
        if not isinstance(c, str):
            continue
        c = _toza(c)
        if not c or c.startswith(("This session is being continued", "[Request interrupted", "<")):
            continue
        out.append({"t": (d.get("timestamp") or "")[:16].replace("T", " "), "p": loyiha,
                    "k": "ega" if tur == "user" else "claude", "m": c[:4000]})
    return out


def _indeks_yangila() -> list[dict[str, Any]]:
    try:
        eski = json.loads(INDEKS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        eski = {"fayllar": {}}
    fayllar: dict[str, Any] = {}
    ozgardi = False
    for f in MANBA.glob("*/*.jsonl"):
        try:
            st = f.stat()
        except OSError:
            continue
        kalit, belgi = str(f), f"{st.st_mtime_ns}:{st.st_size}"
        rec = eski["fayllar"].get(kalit)
        if rec and rec.get("b") == belgi:
            fayllar[kalit] = rec
            continue
        fayllar[kalit] = {"b": belgi, "x": _fayl_oqi(f)}
        ozgardi = True
    if ozgardi or len(fayllar) != len(eski["fayllar"]):
        tmp = INDEKS.with_suffix(".tmp")
        tmp.write_text(json.dumps({"fayllar": fayllar}, ensure_ascii=False), encoding="utf-8")
        tmp.replace(INDEKS)
    hammasi = [x for r in fayllar.values() for x in r["x"]]
    hammasi.sort(key=lambda x: x["t"])
    return hammasi


async def barchasi() -> list[dict[str, Any]]:
    return await asyncio.to_thread(_indeks_yangila)


async def qidir(soz: str = "", kim: str = "", kun: str = "", soni: int = 15) -> str:
    xabarlar = await barchasi()
    if kim in ("ega", "claude"):
        xabarlar = [x for x in xabarlar if x["k"] == kim]
    if kun:
        xabarlar = [x for x in xabarlar if x["t"].startswith(kun)]
    sozlar = [s for s in re.split(r"\s+", (soz or "").lower()) if len(s) > 1]
    if sozlar:
        ball = []
        for x in xabarlar:
            low = x["m"].lower()
            b = sum(low.count(s) for s in sozlar)
            if b and all(s in low for s in sozlar[:3]):
                ball.append((b, x))
            elif b >= 2:
                ball.append((b / 2, x))
        ball.sort(key=lambda z: (-z[0], z[1]["t"]))
        topildi = [x for _b, x in ball[: max(1, min(int(soni or 15), 40))]]
        topildi.sort(key=lambda x: x["t"])
    else:
        topildi = xabarlar[-max(1, min(int(soni or 15), 40)):]
    if not topildi:
        return f"Hech narsa topilmadi. Jami xabar: {len(xabarlar)}."
    qator = [f"Jami {len(xabarlar)} xabar; ko'rsatilmoqda {len(topildi)} ta:"]
    for x in topildi:
        m = " ".join(x["m"].split())
        qator.append(f"[{x['t']}] {'EGAM' if x['k'] == 'ega' else 'CLAUDE'} ({x['p'][:20]}): "
                     f"{m[:700]}{'…' if len(m) > 700 else ''}")
    return "\n".join(qator)


def _holat() -> dict[str, Any]:
    try:
        return json.loads(HOLAT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


async def yangi_buyruqlarni_yig() -> str:
    """Oxirgi tekshiruvdan keyingi egam xabarlaridan doimiy buyruqlarni ajratib, EGAM-BUYRUQLARI.md ga qo'shadi."""
    from .llm import router

    holat = _holat()
    oxirgi = holat.get("oxirgi") or "2026-11-30 00:00"
    xabarlar = [x for x in await barchasi() if x["k"] == "ega" and x["t"] > oxirgi and len(x["m"]) > 12]
    if not xabarlar:
        return "Yangi xabar yo'q."
    yangi_oxirgi = xabarlar[-1]["t"]
    matn = "\n".join(f"[{x['t']}] {' '.join(x['m'].split())[:600]}" for x in xabarlar[-120:])
    mavjud = BUYRUQLAR.read_text(encoding="utf-8") if BUYRUQLAR.exists() else ""
    prompt = (
        "Quyida egamning Claude'ga yozgan yangi xabarlari. Ulardan faqat DOIMIY buyruq va qoidalarni "
        "ajrat: Jarvis kelajakda ham amal qilishi kerak bo'lgan talablar (masalan, «har kuni ...», «hech qachon ...», "
        "«videolar ... bo'lsin», «... qilishdan oldin so'ra»). Bir martalik ishlarni («shuni tekshir», «ha», «kirdim», "
        "savollar) OLMA. Mavjud ro'yxatda bor narsani takrorlama. Parol, kalit, telefon raqami yozma.\n"
        "Javob: har bir buyruq alohida qatorda '- ' bilan, o'zbekcha, qisqa. Yangi doimiy buyruq bo'lmasa faqat "
        "YOQ deb yoz.\n\n# MAVJUD RO'YXAT\n" + mavjud[-6000:] + "\n\n# YANGI XABARLAR\n" + matn)
    try:
        res = await router.chat([{"role": "user", "content": prompt}], fast=True, spread=True)
        javob = (res.text or "").strip()
    except Exception as exc:  # noqa: BLE001
        log.warning("buyruq yig'ish xatosi: %s", exc)
        return f"Xato: {exc}"
    qatorlar = [ln.strip() for ln in javob.splitlines() if ln.strip().startswith("- ")]
    qatorlar = [_MAXFIY.sub("[maxfiy]", q)[:300] for q in qatorlar if "YOQ" not in q.upper()[:6]]
    if qatorlar and BUYRUQLAR.exists():
        sana = datetime.now().strftime("%Y-%m-%d")
        boshi, _, oxiri = mavjud.partition(YANGI_BOLIM)
        eski = [ln for ln in oxiri.splitlines() if ln.strip().startswith("- ")]
        yangi = (eski + [f"- ({sana}) {q[2:]}" for q in qatorlar])[-MAX_YANGI:]
        BUYRUQLAR.write_text(boshi + YANGI_BOLIM + "\n" + "\n".join(yangi) + "\n", encoding="utf-8")
    holat["oxirgi"] = yangi_oxirgi
    HOLAT.write_text(json.dumps(holat, ensure_ascii=False), encoding="utf-8")
    return f"{len(xabarlar)} ta yangi xabar o'qildi, {len(qatorlar)} ta yangi buyruq qo'shildi."


def buyruqlar_matni(limit: int = 9000) -> str:
    try:
        return BUYRUQLAR.read_text(encoding="utf-8")[:limit]
    except OSError:
        return ""


async def loop() -> None:
    """Har 3 soatda yangi yozishmalarni o'qiydi."""
    await asyncio.sleep(300)
    while True:
        try:
            natija = await yangi_buyruqlarni_yig()
            log.info("Yozishmalar: %s", natija)
        except Exception:  # noqa: BLE001
            log.exception("yozishmalar loop")
        await asyncio.sleep(3 * 3600)
