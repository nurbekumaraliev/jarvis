"""Face ID davomat tizimi (egasining biznesi) — FAQAT O'QISH.

Jarvis Supabase'dagi `public.ten_jarvis(p_key)` funksiyasini chaqiradi. Funksiya hech narsa yozmaydi;
Jarvisning maxfiy kaliti bilan himoyalangan (bazada faqat kalitning sha256 izi saqlanadi).
Uzaytirish, kun qo'shish, bloklash — Ega kabinetida, egasining o'zi.
"""
from __future__ import annotations

import hashlib
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from .. import settings

LINKS = {
    "ega": ("Ega kabineti", "https://faceid-davomad.vercel.app/?ega"),
    "sayt": ("Face ID sayti", "https://faceid-davomad.vercel.app"),
    "reklama": ("Reklama sahifasi", "https://faceid-davomad.vercel.app/?sayt"),
    "rb": ("Real Biznes sayti", "https://fesaydi-davomat.vercel.app"),
}


class FaceIdError(Exception):
    pass


def cfg() -> dict[str, Any]:
    return settings.get("integrations", "faceid") or {}


def connected() -> bool:
    c = cfg()
    return bool(c.get("url") and c.get("public_key") and c.get("jarvis_key"))


def key_hash() -> str:
    return hashlib.sha256((cfg().get("jarvis_key") or "").encode()).hexdigest()


_cache: tuple[float, dict[str, Any]] = (0.0, {})


async def raw_stats(force: bool = False) -> dict[str, Any]:
    global _cache
    if not force and time.monotonic() - _cache[0] < 60 and _cache[1]:
        return _cache[1]
    c = cfg()
    if not connected():
        raise FaceIdError("Face ID ulanmagan.")
    url = c["url"].rstrip("/") + "/rest/v1/rpc/ten_jarvis"
    headers = {"apikey": c["public_key"], "Content-Type": "application/json"}
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.post(url, json={"p_key": c["jarvis_key"]}, headers=headers)
    except httpx.HTTPError as exc:
        raise FaceIdError(f"Face ID serveriga ulanib bo'lmadi: {exc}") from exc
    if r.status_code == 404:
        raise FaceIdError("Bazada Jarvis uchun hisobot funksiyasi hali qo'shilmagan.")
    if r.status_code >= 400:
        msg = ""
        try:
            msg = r.json().get("message", "")
        except ValueError:
            pass
        if "AUTH" in msg:
            raise FaceIdError("Jarvis kaliti bazadagisiga mos emas.")
        raise FaceIdError(f"Face ID xatosi {r.status_code}: {msg[:200]}")
    data = r.json()
    _cache = (time.monotonic(), data)
    return data


def _dt(v: str | None) -> datetime | None:
    if not v:
        return None
    try:
        return datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return None


def summarize(data: dict[str, Any]) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    rows = []
    s = {"total": 0, "active": 0, "trial": 0, "expired": 0, "blocked": 0, "new_7d": 0, "expiring_3d": 0,
         "employees": 0}
    for c in data.get("companies") or []:
        paid = _dt(c.get("paid_until"))
        created = _dt(c.get("created"))
        last = _dt(c.get("last_seen"))
        days_left = (paid - now).total_seconds() / 86400 if paid else None
        if c.get("blocked"):
            status = "bloklangan"
        elif days_left is None or days_left < 0:
            status = "muddati o'tgan"
        elif c.get("trial"):
            status = "sinovda"
        else:
            status = "faol"
        s["total"] += 1
        s[{"bloklangan": "blocked", "muddati o'tgan": "expired", "sinovda": "trial", "faol": "active"}[status]] += 1
        if created and (now - created).days < 7:
            s["new_7d"] += 1
        if days_left is not None and 0 <= days_left <= 3 and not c.get("blocked"):
            s["expiring_3d"] += 1
        s["employees"] += int(c.get("emps") or 0)
        rows.append({
            "name": c.get("name") or c.get("code"), "code": c.get("code"), "status": status,
            "days_left": None if days_left is None else round(days_left, 1),
            "paid_until": paid.strftime("%Y-%m-%d") if paid else "",
            "created": created.strftime("%Y-%m-%d") if created else "",
            "last_seen": last.strftime("%Y-%m-%d %H:%M") if last else "",
            "emps": c.get("emps"), "price": c.get("price"), "paid_sum": c.get("paid_sum") or 0,
        })
    return {"summary": s, "companies": rows, "paid_month": data.get("paid_month") or 0,
            "paid_total": data.get("paid_total") or 0, "failed_logins_24h": data.get("failed_logins_24h") or 0,
            "price_usd": data.get("price_usd"), "usd_rate": data.get("usd_rate")}


async def stats(force: bool = False) -> dict[str, Any]:
    return summarize(await raw_stats(force))


def docs() -> dict[str, Any]:
    """Loyiha hujjatlari: papka va eng oxirgi holat fayli."""
    folder = Path(cfg().get("docs_folder") or "")
    holat = folder / "1_holat"
    files = sorted(holat.glob("*HOLAT*.md")) if holat.exists() else []
    latest = files[-1] if files else None
    headline = ""
    if latest:
        for line in latest.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("#"):
                headline = re.sub(r"^#+\s*", "", line).strip()
                break
    return {"folder": str(folder), "exists": folder.exists(), "latest": latest.name if latest else "",
            "headline": headline}


async def test() -> str:
    d = await stats(force=True)
    s = d["summary"]
    return (f"Ulandi: {s['total']} ta mijoz kompaniya (faol {s['active']}, sinovda {s['trial']}, "
            f"muddati o'tgan {s['expired']}), xodimlar {s['employees']}")
