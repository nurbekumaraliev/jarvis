"""Limit hisobi: katta ishdan OLDIN qancha token ketishini aytadi, juda katta bo'lsa so'raydi, keyin haqiqatini o'lchaydi.

Egasining buyrug'i (2026-11-30): «qancha limit ishlatishini oldin so'rasin yoki boshida aytsin».
Taxminlar avval qo'lda berilgan, keyin har bajarilgan ishdan o'rganiladi (data/limit_tahmin.json).
Hamma raqam TAXMINIY: ish paytida fonda boshqa agentlar ham token ishlatadi.
"""
from __future__ import annotations

import json
import time
from datetime import date, timedelta
from typing import Any

from . import config, settings, usage

FILE = config.DATA / "limit_tahmin.json"

# vosita -> (eng kam, eng ko'p) token — boshlang'ich taxmin; 2+ o'lchovdan keyin o'rtacha ishlatiladi
OGIR: dict[str, tuple[int, int]] = {
    "director_task": (200_000, 800_000),
    "team_task": (60_000, 250_000),
    "code_agent": (50_000, 400_000),
    "youtube_longform": (100_000, 600_000),
    "youtube_autopilot": (30_000, 150_000),
    "youtube_osish": (30_000, 200_000),
    "youtube_nazorat": (20_000, 120_000),
    "make_video": (20_000, 80_000),
    "tutorial_video": (40_000, 150_000),
    "remotion_video": (20_000, 100_000),
    "translate_video": (20_000, 100_000),
    "watch_video": (15_000, 60_000),
    "analyze_channel": (20_000, 80_000),
    "instagram_analysis": (20_000, 80_000),
    "ask_department": (10_000, 40_000),
    "clip_shorts": (10_000, 50_000),
    "kinocut": (5_000, 30_000),
    "sifat_nazorat": (20_000, 100_000),
}
SORASH_ULUSHI = 0.25       # qolgan kunlik limitning 25% dan ko'pi ketsa — avval so'raladi
SORASH_MIN = 400_000       # yoki 400 ming tokendan ko'p bo'lsa


def _read() -> dict[str, Any]:
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _kun_sarfi(kun: str) -> int:
    with usage._lock:  # noqa: SLF001 — o'qish uchun
        data = usage._load()  # noqa: SLF001
    return sum(int(r.get("in", 0)) + int(r.get("out", 0)) for r in data.get(kun, {}).values())


def bugun() -> int:
    return _kun_sarfi(date.today().isoformat())


def kunlik_byudjet() -> int:
    """Taxminiy kunlik bepul limit. Egasi sozlamada `limit.kunlik_token` bilan aniq qo'yishi mumkin.
    Bo'lmasa: oxirgi 14 kundagi eng katta kunlik sarf × 1.2 (shuncha ishlatilganda ham bepul modellar javob berdi)."""
    qolda = int(settings.get("limit", "kunlik_token", default=0) or 0)
    if qolda > 0:
        return qolda
    eng = max((_kun_sarfi((date.today() - timedelta(days=i)).isoformat()) for i in range(1, 15)), default=0)
    return max(4_000_000, int(eng * 1.2))


def taxmin(nom: str) -> tuple[int, int] | None:
    if nom not in OGIR:
        return None
    rec = _read().get(nom) or {}
    olchov = [int(x) for x in rec.get("olchov", []) if x > 0]
    if len(olchov) >= 2:
        ort = sum(olchov) / len(olchov)
        return int(ort * 0.6), int(max(max(olchov), ort * 1.5))
    return OGIR[nom]


def _ming(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f} mln".replace(".0 ", " ")
    return f"{round(n / 1000):,} ming".replace(",", " ")


def oldindan(nom: str) -> tuple[str, bool] | None:
    """Og'ir vosita uchun: (egaga aytiladigan matn, avval so'rash kerakmi). Yengil vosita — None."""
    t = taxmin(nom)
    if not t:
        return None
    lo, hi = t
    byudjet, ishlatildi = kunlik_byudjet(), bugun()
    qoldi = max(0, byudjet - ishlatildi)
    ulush = round(hi / byudjet * 100) if byudjet else 0
    matn = (f"Limit: bu ish taxminan {_ming(lo)}–{_ming(hi)} token oladi (kunlik bepul limitning ~{ulush}% gacha). "
            f"Bugun ishlatildi: {_ming(ishlatildi)}, taxminan qoldi: {_ming(qoldi)}.")
    sora = hi >= SORASH_MIN or (qoldi and hi > qoldi * SORASH_ULUSHI) or qoldi == 0
    return matn, bool(sora)


class Olchov:
    """`with` emas — oddiy: boshlanishda yaratiladi, oxirida tugat() chaqiriladi."""

    def __init__(self, nom: str):
        self.nom, self.boshi, self.vaqt = nom, bugun(), time.monotonic()

    def tugat(self) -> str:
        sarf = max(0, bugun() - self.boshi)
        if self.nom in OGIR and sarf > 0:
            data = _read()
            rec = data.setdefault(self.nom, {"olchov": []})
            rec["olchov"] = (rec.get("olchov", []) + [sarf])[-10:]
            try:
                FILE.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            except OSError:
                pass
        daq = round((time.monotonic() - self.vaqt) / 60, 1)
        return f"[Limit: bu ish taxminan {_ming(sarf)} token sarfladi, {daq} daqiqa. Egaga qisqa ayt.]"


def hisobot(ish: str = "") -> str:
    byudjet, ishlatildi = kunlik_byudjet(), bugun()
    qoldi = max(0, byudjet - ishlatildi)
    qator = [f"Bugun ishlatildi: {_ming(ishlatildi)} token.",
             f"Kunlik bepul limit (taxminiy): {_ming(byudjet)}; qoldi: ~{_ming(qoldi)} "
             f"({round(qoldi / byudjet * 100) if byudjet else 0}%).",
             "Oddiy savol-javob: 5–20 ming token."]
    ish = (ish or "").strip()
    if ish:
        t = taxmin(ish)
        qator.append(f"'{ish}': taxminan {_ming(t[0])}–{_ming(t[1])} token." if t
                     else f"'{ish}' — yengil ish, odatda 20 ming tokendan kam.")
    else:
        for nom in ("director_task", "team_task", "code_agent", "youtube_longform", "make_video", "watch_video"):
            lo, hi = taxmin(nom)
            qator.append(f"- {nom}: {_ming(lo)}–{_ming(hi)}")
    qator.append("Hamma raqam taxminiy: fonda YouTube agentlari ham token ishlatadi. Yangi bepul kalit ulansa "
                 "limit oshadi.")
    return "\n".join(qator)
