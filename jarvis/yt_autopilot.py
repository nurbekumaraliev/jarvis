"""YouTube avtopilot: ssenariylar bankidan (youtube\\shorts_bank.json) har kuni bitta Shorts yasab,
kanalga rejalashtirilgan holda yuklaydi (YouTube o'zi belgilangan vaqtda ommaga chiqaradi).

- Ssenariylar faktlari oldindan tekshirilgan; avtopilot ularni o'zgartirmaydi.
- Rasmlar: Wikimedia Commons (erkin litsenziya, mualliflar tavsifga yoziladi).
- Kompyuter bir-ikki kun o'chiq bo'lsa ham chiqishlar to'xtamasligi uchun AHEAD_DAYS kun oldinga yuklanadi.
- Holat: data\\youtube-autopilot.json; jurnal: data\\youtube-autopilot.log.
"""
from __future__ import annotations

import asyncio
import contextlib
import contextvars
import html
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path  # noqa: TC003
from typing import Any
from zoneinfo import ZoneInfo

from . import config, settings, yt_channels

log = logging.getLogger("jarvis.yt_autopilot")

MUSIC = config.DATA / "music" / "tension_pad.m4a"
ET = ZoneInfo("America/New_York")
AHEAD_DAYS = 2
CHECK_EVERY = 3 * 3600

# Qaysi kanal ustida ishlayapmiz. ContextVar — har async vazifaning o'ziniki, shuning uchun
# ikki kanal bir vaqtda ishlasa ham fayllari va kanali aralashmaydi.
_profile = yt_channels.ACTIVE   # umumiy: barcha modullar bitta kanalni ko'radi


def P() -> yt_channels.Channel:
    return yt_channels.get(_profile.get())


@contextlib.contextmanager
def use_channel(key: str):
    """Shu blok ichida hamma narsa (bank, holat, jurnal, yuklash) aynan shu kanalniki."""
    tok = _profile.set(key)
    try:
        yield P()
    finally:
        _profile.reset(tok)


# Eski nomlar — tashqi kod va eski chaqiruvlar buzilmasin (standart kanal: My Engineering Channel)
BANK = yt_channels.BEAM.bank
STATE = yt_channels.BEAM.shorts_state
LOG = yt_channels.BEAM.shorts_log
_lock = asyncio.Lock()


def _cfg() -> dict[str, Any]:
    return settings.get("integrations", "youtube") or {}


def enabled() -> bool:
    import os

    if os.getenv("JARVIS_NO_AUTOPILOT"):  # sinov (preview) nusxasi kanalga hech narsa yuklamasin
        return False
    flag = _cfg().get("autopilot")
    if flag is None:  # sozlamalar fayli qayta yozilib ketgan bo'lsa — holat faylidagi qaror
        return bool(load_state().get("enabled"))
    return bool(flag)


def publish_hour() -> int:
    try:
        return max(0, min(int(_cfg().get("publish_hour_et") or 17), 23))
    except (TypeError, ValueError):
        return 17


def _note(text: str) -> None:
    log.info(text)
    log_file = P().shorts_log
    log_file.parent.mkdir(parents=True, exist_ok=True)
    with log_file.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M}  {text}\n")


def load_bank() -> dict[str, Any]:
    return json.loads(P().bank.read_text(encoding="utf-8"))


def load_state() -> dict[str, Any]:
    try:
        return json.loads(P().shorts_state.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"done": {}}


def _save_state(state: dict[str, Any]) -> None:
    state_file = P().shorts_state
    state_file.parent.mkdir(parents=True, exist_ok=True)
    tmp = state_file.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(state_file)


def status_text() -> str:
    try:
        bank = load_bank()["shorts"]
    except (OSError, json.JSONDecodeError, KeyError):
        return "Ssenariylar banki topilmadi"
    done = load_state()["done"]
    left = len([s for s in bank if s["id"] not in done])
    nxt = max((d.get("publish_at", "") for d in done.values()), default="")
    state = "yoqilgan" if enabled() else "o'chiq"
    return f"Avtopilot {state} · chiqdi/rejada: {len(done)} · qoldi: {left} · oxirgi reja: {nxt or '—'}"


def publish_hours() -> list[int]:
    """Kuniga nechta Shorts va qaysi soatlarda (ET). O'sish strategiyasi: kuniga 2 ta — tushlik va kechqurun."""
    raw = _cfg().get("publish_hours_et")
    try:
        hours = sorted({max(0, min(int(h), 23)) for h in raw}) if raw else []
    except (TypeError, ValueError):
        hours = []
    return hours or sorted(set(P().shorts_hours))


def _slots(now: datetime, days: int) -> list[datetime]:
    """Bugundan boshlab har kunning chiqish vaqtlari (ET), hali o'tmaganlari, UTC da."""
    out = []
    base = now.astimezone(ET)
    for d in range(days + 1):
        for h in publish_hours():
            t = (base + timedelta(days=d)).replace(hour=h, minute=0, second=0, microsecond=0)
            if t > base + timedelta(minutes=30):
                out.append(t.astimezone(timezone.utc))
    return out[:days * len(publish_hours())]


def _description(bank: dict[str, Any], short: dict[str, Any], credits: list[dict[str, Any]]) -> str:
    tags = ["#engineering", "#" + re.sub(r"\W", "", short["tags"][0]) if short.get("tags") else "", "#Shorts"]
    lines = [bank.get("cta", ""), "", short["description"], "", " ".join(t for t in tags if t)]
    seen = set()
    rows = []
    for c in credits:
        if c["title"] in seen:
            continue
        seen.add(c["title"])
        rows.append(f"- {html.unescape(c['title'])} — {c['author']}, {c['license']} ({c['page']})")
    if rows:
        lines += ["", "Image credits (Wikimedia Commons / Openverse):", *rows]
    return "\n".join(lines)[:4900]


async def produce(short: dict[str, Any], bank: dict[str, Any], progress=None) -> tuple[Path, list[dict[str, Any]]]:
    """Rasmlarni yig'ib, make_video bilan vertikal video yasaydi."""
    from . import tools
    from .integrations import commons

    tools.load_all()
    work = config.WORKSPACE / "videolar" / "_rasmlar" / short["id"]
    work.mkdir(parents=True, exist_ok=True)
    used: set[str] = set()
    credits: list[dict[str, Any]] = []
    scenes = []
    kind = "bridge" if "bridge" in short["story_query"].lower() else (
        "dam" if "dam" in short["story_query"].lower() else "building")
    generic = {"bridge": ["steel truss bridge", "bridge construction", "suspension bridge cables", "bridge girder"],
               "dam": ["concrete dam", "dam spillway", "reservoir dam", "earth dam"],
               "building": ["steel beam construction", "structural steel frame", "skyscraper construction",
                            "concrete building construction"]}[kind]
    # Kod kanali (My Automation Channel): stok surat emas, ISHLAYOTGAN KODNING O'ZI ko'rsatiladi.
    kod_fayllar = short.get("files") or []
    if not kod_fayllar and P().source_kind == "codebase":
        try:
            from .yt_longform import _load

            mavzular = _load(P().queue, [])
            kod_fayllar = next((m.get("files") or [] for m in mavzular
                                if str(m.get("topic", "")).lower()[:20]
                                in str(short.get("story_query", "")).lower()
                                or str(short.get("story_query", "")).lower()[:20]
                                in str(m.get("topic", "")).lower()), [])
        except Exception:  # noqa: BLE001
            kod_fayllar = []
        if not kod_fayllar:
            kod_fayllar = ["seller.py"]        # tizimning yuragi - har doim mavjud

    for i, sc in enumerate(short["scenes"]):
        item = None
        if kod_fayllar and 0 < i < len(short["scenes"]) - 1:   # hook va yakun - kod emas
            from . import yt_codecard

            try:
                kadr = await asyncio.to_thread(
                    yt_codecard.sahnaga, kod_fayllar, sc.get("narration", ""),
                    work / f"kod{i:02d}.jpg", kod_fayllar[0])
            except Exception:  # noqa: BLE001
                kadr = None
            if kadr:
                scenes.append({"text": sc["text"], "narration": sc["narration"],
                               "keywords": sc.get("img", ""), "media": str(kadr), "documentary": True})
                continue
        # 1) sahnaning o'z so'rovi, 2) voqea nomi, 3) mavzuga yaqin umumiy kadr (rangli fon o'rniga)
        for q in (sc.get("img"), short.get("story_query"), generic[i % len(generic)], generic[(i + 1) % len(generic)]):
            if q:
                item = await commons.fetch(q, work / f"s{i:02d}", used)
                if item:
                    break
        if item:
            used.add(item["id"])
            credits.append(item)
        scenes.append({"text": sc["text"], "narration": sc["narration"], "keywords": sc.get("img", ""),
                       "media": item["path"] if item else "", "documentary": True})
    # Hook sahnasi: haqiqiy arxiv video lavhasi bo'lsa — eng kuchli boshlanish
    clip = await commons.fetch_video(short.get("story_query", ""), work / "clip", set())
    if clip and scenes:
        shots = await asyncio.to_thread(commons.best_shots, clip["path"]) or [(0.0, clip["duration"])]
        # filmning boshidagi titr/yozuvlarni o'tkazib yuboramiz — eng uzun haqiqiy kadr
        real = [s for s in shots if s[1] > 6] or shots
        a, b = max(real, key=lambda s: s[1] - max(s[0], 5.0))
        scenes[0]["media"], scenes[0]["media_start"] = clip["path"], round(max(a, 5.0) + 0.5, 2)
        credits.append(clip)
    from .en_speech import for_narration

    for _s in scenes:   # yilni to'g'ri aytsin (1980 = "nineteen eighty")
        if _s.get("narration"):
            _s["narration"] = for_narration(_s["narration"])
    result = await tools.REGISTRY["make_video"].func(
        title=short["id"], scenes=scenes, orientation="vertical", voice=bank.get("voice", "en-US-AndrewNeural"),
        background=bank.get("background", "auto"),  # bankdan: "auto" (foto) yoki "gradient" (toza grafik)
        ctx=tools.ToolContext(notify=progress) if progress else None,
        music=str(MUSIC) if MUSIC.exists() else "", music_volume=0.09)
    m = re.search(r"Video tayyor: (.+\.mp4)", result)
    if not m:
        raise RuntimeError(f"Video yasalmadi: {result[:200]}")
    return Path(m.group(1).strip()), credits


async def publish_one(short: dict[str, Any], bank: dict[str, Any], when: datetime | None, progress=None) -> dict[str, Any]:
    from .integrations import youtube

    path, credits = await produce(short, bank, progress)
    tags = (bank.get("tags_common") or []) + (short.get("tags") or [])
    with youtube.use_role(P().role):  # shu blokdagi hamma narsa AYNAN shu profilning kanaliga ketadi
        res = await youtube.upload(path, short["title"], _description(bank, short, credits), tags,
                                   privacy="private" if when else "public", synthetic=False,
                                   publish_at=when.strftime("%Y-%m-%dT%H:%M:%SZ") if when else "")
        res["playlist"] = await youtube.file_video(res["id"], "shorts")
        from . import yt_captions

        res["captions"] = await yt_captions.caption_video(res["id"], path,
                                                          " ".join(s["narration"] for s in short["scenes"]))
    return {**res, "path": str(path), "images": len(credits),
            "uploaded": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}


async def run_once(progress=None) -> str:
    """Kelgusi AHEAD_DAYS kunning bo'sh kunlariga Shorts yuklaydi. Natija matnini qaytaradi."""
    from .integrations import youtube

    if not youtube.connected():
        return "YouTube ulanmagan."
    async with _lock:
        bank = load_bank()
        state = load_state()
        taken = {d.get("publish_at", "")[:13] for d in state["done"].values()}  # sana + soat (UTC)
        queue = [s for s in bank["shorts"] if s["id"] not in state["done"]]
        report = []
        for slot in _slots(datetime.now(timezone.utc), AHEAD_DAYS):
            if slot.strftime("%Y-%m-%dT%H") in taken:
                continue
            if not queue:
                _note("Ssenariylar tugadi — yangi ssenariy kerak.")
                report.append("Ssenariylar tugadi: youtube\\shorts_bank.json ga yangilarini qo'shish kerak.")
                break
            short = queue.pop(0)
            _note(f"Boshlandi: {short['id']} → {slot:%Y-%m-%d %H:%M} UTC")
            try:
                res = await publish_one(short, bank, slot, progress)
            except Exception as exc:  # noqa: BLE001
                _note(f"XATO {short['id']}: {exc}")
                report.append(f"{short['id']}: xato — {exc}")
                break
            state["done"][short["id"]] = {**res, "publish_at": slot.strftime("%Y-%m-%dT%H:%M:%SZ")}
            _save_state(state)
            taken.add(slot.strftime("%Y-%m-%dT%H"))
            _note(f"Yuklandi: {short['id']} {res['url']} (rasm: {res['images']}, holat: {res['privacy']}, "
                  f"chiqish: {res.get('publish_at') or 'darhol'})")
            report.append(f"{short['title']} → {res['url']} · chiqadi {slot.astimezone(ET):%d.%m %H:%M} ET")
        left = len([s for s in bank["shorts"] if s["id"] not in state["done"]])
        if left <= 5:
            report.append(f"Diqqat: bankda {left} ta ssenariy qoldi.")
        return "\n".join(report) or "Hammasi rejada, yangi yuklash kerak emas."


async def loop() -> None:
    await asyncio.sleep(120)  # Jarvis to'liq ishga tushsin
    while True:
        if enabled():
            # Har ulangan kanal ALOHIDA: biri yiqilsa ikkinchisi davom etadi.
            for c in yt_channels.enabled():
                try:
                    from .integrations import youtube

                    with use_channel(c.key), youtube.use_role(c.role):
                        res = (await run_once()).replace("\n", " | ")
                        _note(f"Tekshiruv [{c.title}]: {res}")
                except Exception:  # noqa: BLE001
                    log.exception("Avtopilot xatosi (%s)", c.title)
        await asyncio.sleep(CHECK_EVERY)
