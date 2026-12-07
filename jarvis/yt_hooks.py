"""Hook kutubxonasi: eng ko'p ko'rilgan videolar QANDAY boshlanishini o'rganib, bizning videolarda ishlatish.

Har kuni (uzun video avtopiloti ichida):
1. Raqobatchilarning eng ko'p ko'rilgan videolari: sarlavha + birinchi ~40 soniya matni (YouTube subtitrlaridan).
2. Bizning chiqqan uzun videolar: birinchi 30 soniyadan keyin necha foiz tomoshabin qolgani (Analytics retention)
   va qaysi boshlanish ishlatilgani.
3. LLM bundan hook andozalari, kuchli so'zlar, sarlavha andozalari va «qilmaslik kerak» ro'yxatini chiqaradi.
Natija: youtube\\hooks.json va youtube-strateg skill'idagi «Hook kutubxonasi» bo'limi — ssenariy yozuvchi,
qayta yozuvchi va tahlilchi uni o'qiydi.
"""
from __future__ import annotations

import asyncio
import glob
import json
import os
import re
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from . import config

HOOKS = config.ROOT / "youtube" / "hooks.json"   # My Engineering Channel (eski nom saqlandi)


def _hooks_fayl() -> Path:
    """Har kanalga O'Z hook kutubxonasi — avval bitta fayl edi va MIRL yozuvchisi Beam qoliplarini olardi."""
    from .yt_longform import P
    k = P().key
    return HOOKS if k == "beam" else HOOKS.with_name(f"hooks-{k}.json")
SKILL = config.WORKSPACE / ".claude" / "skills" / "youtube-strateg" / "SKILL.md"
START, END = "<!-- HOOKS:START -->", "<!-- HOOKS:END -->"
OPEN_SECONDS = 40


def _vtt_opening(path: str, seconds: int = OPEN_SECONDS) -> str:
    words, last = [], ""
    t = 0.0
    for line in Path(path).read_text(encoding="utf-8", errors="ignore").splitlines():
        m = re.match(r"(\d+):(\d+):(\d+)\.\d+ -->", line)
        if m:
            t = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
            continue
        if t > seconds or not line.strip() or "-->" in line or line.startswith(("WEBVTT", "Kind:", "Language:")):
            continue
        clean = re.sub(r"<[^>]+>", "", line).strip()
        if clean and clean != last:
            words.append(clean)
            last = clean
    text = " ".join(words)
    return re.sub(r"\b(\w+(?: \w+){0,6}) \1\b", r"\1", text)[:900]  # takrorlangan bo'laklarni olib tashlash


def _opening_sync(video_id: str) -> str:
    import yt_dlp

    d = tempfile.mkdtemp(prefix="hook-")
    try:
        opts = {"quiet": True, "no_warnings": True, "skip_download": True, "ignoreerrors": True,
                "writeautomaticsub": True, "writesubtitles": True, "subtitleslangs": ["en", "en-US", "en-orig"],
                "subtitlesformat": "vtt", "outtmpl": os.path.join(d, "%(id)s.%(ext)s"), "noprogress": True}
        with yt_dlp.YoutubeDL(opts) as y:
            y.download([f"https://www.youtube.com/watch?v={video_id}"])
        files = sorted(glob.glob(os.path.join(d, "*.vtt")), key=lambda f: ("orig" in f, f))
        return _vtt_opening(files[0]) if files else ""
    finally:
        shutil.rmtree(d, ignore_errors=True)


async def competitor_openings(channels: list[str], top: int = 10) -> list[dict[str, Any]]:
    from .tools.social import _ydl_flat

    rows = []
    for url in channels:
        try:
            info = await asyncio.to_thread(_ydl_flat, url, 30)
        except Exception:  # noqa: BLE001
            continue
        for e in info.get("entries") or []:
            if e and e.get("id") and e.get("title"):
                rows.append({"channel": info.get("channel") or info.get("title"), "id": e["id"], "title": e["title"],
                             "views": e.get("view_count") or 0})
    rows.sort(key=lambda r: r["views"], reverse=True)
    out = []
    for r in rows[:top]:
        try:
            r["opening"] = await asyncio.to_thread(_opening_sync, r["id"])
        except Exception:  # noqa: BLE001
            r["opening"] = ""
        if r["opening"]:
            out.append(r)
    return out


async def our_openings() -> list[dict[str, Any]]:
    """Bizning chiqqan uzun videolar: boshlanish matni + 30 soniyadan keyin qolganlar ulushi (bo'lsa)."""
    from . import yt_longform as L
    from .integrations import youtube

    out = []
    for stem, d in L._state()["done"].items():
        p = L.LONG_DIR / f"{stem}.md"
        if not p.exists() or d.get("publish_at", "") > datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"):
            continue
        meta, body = L._front(p.read_text(encoding="utf-8"))
        scenes = L.parse_scenes(body)
        row = {"title": meta.get("title"), "opening": " ".join(s["narration"] for s in scenes[:2])[:600]}
        try:
            r = await youtube._get(youtube.ANALYTICS, ids="channel==MINE", startDate="2026-11-01",
                                   endDate=datetime.utcnow().strftime("%Y-%m-%d"), metrics="audienceWatchRatio",
                                   dimensions="elapsedVideoTimeRatio", filters=f"video=={d['id']}")
            pts = r.get("rows") or []
            minutes = sum(len(s["narration"].split()) for s in scenes) * 0.36 / 60
            at30 = 0.5 / minutes if minutes else 0.05  # 30 soniya videoning qaysi ulushi
            near = min(pts, key=lambda x: abs(x[0] - at30)) if pts else None
            row["kept_after_30s"] = round(near[1], 2) if near else None
        except Exception:  # noqa: BLE001
            row["kept_after_30s"] = None
        out.append(row)
    return out


RULES = """You study YouTube hooks for "{title}" ({tagline} English, US/UK/AU audience). From COMPETITOR TOP VIDEOS (title, views, first 40 seconds of narration) and OUR VIDEOS (opening +
share of viewers still watching after 30 seconds), extract what makes people click and stay.
Return ONLY JSON:
{"hook_formulas": [{"pattern": "<reusable opening structure>", "example": "<one example sentence for OUR topics>"}],
 "power_words": ["<words/phrases that create curiosity or stakes>"],
 "title_patterns": [{"pattern": "...", "example": "..."}],
 "avoid": ["<openings or habits that lose viewers>"],
 "our_best": "<which of our openings kept viewers best and why, or 'not enough data'>"}
Give 8 hook_formulas, 25 power_words, 8 title_patterns, 6 avoid. Never copy competitor sentences verbatim."""
RULES = RULES.replace("{", "{{").replace("}", "}}").replace("{{title}}", "{title}").replace("{{tagline}}", "{tagline}")


def _section(lib: dict[str, Any]) -> str:
    lines = [START, "## 0. Hook kutubxonasi (Jarvis har kuni yangilaydi — ssenariy va sarlavhada ISHLAT)",
             f"_Yangilandi: {lib.get('updated', '')} · manba: {lib.get('sources', '')}_", "",
             "Ochilish andozalari (birinchi 2 gap):"]
    lines += [f"- {h.get('pattern')} → «{h.get('example')}»" for h in lib.get("hook_formulas", [])[:8]]
    lines += ["", "Kuchli so'zlar: " + ", ".join(lib.get("power_words", [])[:25]), "", "Sarlavha andozalari:"]
    lines += [f"- {t.get('pattern')} → «{t.get('example')}»" for t in lib.get("title_patterns", [])[:8]]
    lines += ["", "Qilma:"] + [f"- {a}" for a in lib.get("avoid", [])[:6]]
    if lib.get("our_best"):
        lines += ["", f"Bizning eng yaxshi boshlanish: {lib['our_best']}"]
    lines.append(END)
    return "\n".join(lines)


def write_skill_section(lib: dict[str, Any]) -> None:
    text = SKILL.read_text(encoding="utf-8")
    block = _section(lib)
    if START in text and END in text:
        text = text[:text.index(START)] + block + text[text.index(END) + len(END):]
    else:  # sarlavhadan keyin, eng boshiga — ssenariy yozuvchi skill'ning boshini o'qiydi
        head, sep, rest = text.partition("\n# ")
        title_line, nl, after = rest.partition("\n")
        text = head + sep + title_line + nl + "\n" + block + "\n" + after
    SKILL.write_text(text, encoding="utf-8")


def library() -> dict[str, Any]:
    try:
        return json.loads(_hooks_fayl().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def prompt_block() -> str:
    from . import yt_ommabop

    viral = yt_ommabop.bloki()
    lib = library()
    if not lib:
        return viral
    return (viral + "\n\n" if viral else "") + ("HOOK LIBRARY (learned from top videos — use these patterns, do not copy):\n"
            + "\n".join(f"- {h.get('pattern')} e.g. {h.get('example')}" for h in lib.get("hook_formulas", [])[:8])
            + "\nPower words: " + ", ".join(lib.get("power_words", [])[:25])
            + "\nTitle patterns: " + "; ".join(t.get("pattern", "") for t in lib.get("title_patterns", [])[:8])
            + "\nAvoid: " + "; ".join(lib.get("avoid", [])[:6]))


async def update(channels: list[str]) -> str:
    from .llm import router

    comp = await competitor_openings(channels)
    ours = await our_openings()
    if not comp and not ours:
        return "Hook: ma'lumot olinmadi."
    msg = ("COMPETITOR TOP VIDEOS:\n" + "\n\n".join(
        f"[{c['views']:,} views] {c['title']}\nOPENING: {c['opening']}" for c in comp)
        + "\n\nOUR VIDEOS:\n" + (json.dumps(ours, ensure_ascii=False) if ours else "none published yet"))
    from .yt_longform import P

    sys_ = RULES.format(title=P().title, tagline=P().tagline or "engineering failure documentaries.")
    res = await router.chat([{"role": "system", "content": sys_}, {"role": "user", "content": msg}], tools=None,
                            temperature=0.4)
    m = re.search(r"\{.*\}", res.text or "", re.S)
    try:
        lib = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        lib = {}
    if not lib.get("hook_formulas"):
        return "Hook: tahlil natijasi yaroqsiz."
    lib["updated"] = f"{datetime.now():%Y-%m-%d}"
    lib["sources"] = f"{len(comp)} ta raqobatchi video, {len(ours)} ta bizning video"
    lib["examples"] = [{"title": c["title"], "views": c["views"], "opening": c["opening"][:300]} for c in comp]
    _hooks_fayl().write_text(json.dumps(lib, ensure_ascii=False, indent=1), encoding="utf-8")
    if P().key == "beam":   # youtube-strateg skill — Beam kanalining hujjati
        write_skill_section(lib)
    return f"Hook kutubxonasi yangilandi: {lib['sources']}"
