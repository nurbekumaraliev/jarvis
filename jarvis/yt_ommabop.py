"""MILLIONLIK VIDEOLARDAN O'RGANISH (egasining talabi, 2026-11-25).

Egasining so'zi: «bitta video 10 ming ko'rish olishi kerak. Shunga o'xshash kanallarni tekshirsin,
millionga chiqqan videolari bo'lishi kerak — hook'larini ol, muqovalarini ol, o'zgartir».

Nima qiladi (har kanal uchun alohida, 3 kunda bir marta):
1. YouTube qidiruvida kanal mavzusidagi iboralar bo'yicha ENG KO'P KO'RILGAN Shorts va uzun videolarni,
   raqobatchilarning eng ko'p ko'rilgan Shorts'larini topadi (yt-dlp, bepul, kvota yemaydi).
2. Million+ (Shorts) va 300 ming+ (uzun) ko'rishlilarning birinchi soniyalarini (subtitrdan) o'qiydi,
   uzun videolarning muqovasini rasm ko'ra oladigan model bilan ko'radi.
3. Model QOLIPLARNI chiqaradi: Shorts'ning birinchi 2 soniyasi, million olgan mavzu turlari va bizning yangi
   burchagimiz, sarlavha qolipi, muqova qoidalari, nimadan qochish.
4. `bloki()` — ssenariy, sarlavha va muqova yozuvchilarga (yt_hooks.prompt_block orqali), `mavzu_bloki()` —
   rejachiga beriladi.

HALOLLIK: begona videoni, muqovani, gapni yoki sarlavhani KO'CHIRMAYDI va qayta yuklamaydi. Faqat tuzilma
o'rganiladi; mavzu (tarixiy fakt) bizning o'z ssenariyimiz, o'z tasvirimiz bilan qayta yoziladi. Ko'chirma kontent
YouTube'da «reused content» — kanal monetizatsiyadan butunlay chiqariladi.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

from . import config

log = logging.getLogger(__name__)

QIDIRUV = {
    "beam": ["bridge collapse", "building collapse", "engineering disaster", "dam failure", "structural failure",
             "engineering mistakes", "why it collapsed", "construction disaster"],
    "mirl": ["ai automation", "ai agents business", "automate your business with ai", "n8n automation",
             "chatgpt for business", "ai tools small business", "ai side hustle automation", "no code automation"],
}
SP_SHORTS = "CAMSAhgB"   # ko'rish soni bo'yicha, 4 daqiqadan qisqa
SP_UZUN = "CAMSAhgD"     # ko'rish soni bo'yicha, 4-20 daqiqa
MIN_SHORTS, MIN_UZUN = 1_000_000, 300_000
KUN = 3


def _fayl(key: str) -> Path:
    return config.ROOT / "youtube" / f"ommabop-{key}.json"


def _yukla(key: str) -> dict[str, Any]:
    try:
        return json.loads(_fayl(key).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _flat(url: str, n: int) -> list[dict[str, Any]]:
    from .tools.social import _ydl_flat

    info = _ydl_flat(url, n)
    kanal = info.get("channel") or info.get("uploader") or ""
    return [{"id": e["id"], "title": e.get("title") or "", "views": int(e.get("view_count") or 0),
             "channel": e.get("channel") or kanal, "dur": e.get("duration")}
            for e in info.get("entries") or [] if e and e.get("id")]


async def topish(c) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    shorts: dict[str, dict[str, Any]] = {}
    uzun: dict[str, dict[str, Any]] = {}
    for q in QIDIRUV.get(c.key, []):
        for sp, joy in ((SP_SHORTS, shorts), (SP_UZUN, uzun)):
            url = f"https://www.youtube.com/results?search_query={quote_plus(q)}&sp={sp}"
            try:
                for r in await asyncio.to_thread(_flat, url, 15):
                    r["query"] = q
                    joy.setdefault(r["id"], r)
            except Exception as exc:  # noqa: BLE001
                log.info("Ommabop qidiruv %s: %s", q, exc)
    for u in c.competitors:   # raqobatchilarning eng ko'p ko'rilgan Shorts'lari
        try:
            for r in await asyncio.to_thread(_flat, u.replace("/videos", "/shorts"), 40):
                r["query"] = "competitor"
                shorts.setdefault(r["id"], r)
        except Exception as exc:  # noqa: BLE001
            log.info("Ommabop raqobatchi %s: %s", u, exc)
    s = sorted((r for r in shorts.values() if r["views"] >= MIN_SHORTS), key=lambda r: -r["views"])
    u = sorted((r for r in uzun.values() if r["views"] >= MIN_UZUN), key=lambda r: -r["views"])
    if len(s) < 6:   # tor mavzuda million kam bo'lsa — eng yaxshilarini olamiz
        s = sorted(shorts.values(), key=lambda r: -r["views"])[:12]
    return s[:14], u[:8]


def _boshlanish(vid: str, soniya: int) -> str:
    from . import yt_hooks

    old = yt_hooks.OPEN_SECONDS
    try:
        yt_hooks.OPEN_SECONDS = soniya
        return yt_hooks._opening_sync(vid)
    except Exception:  # noqa: BLE001
        return ""
    finally:
        yt_hooks.OPEN_SECONDS = old


async def _muqovalar(uzun: list[dict[str, Any]]) -> str:
    import httpx

    from .llm import router

    d = Path(tempfile.mkdtemp(prefix="muqova-"))
    yollar = []
    async with httpx.AsyncClient(timeout=20) as cl:
        for i, r in enumerate(uzun[:6]):
            try:
                res = await cl.get(f"https://i.ytimg.com/vi/{r['id']}/hqdefault.jpg")
                if res.status_code == 200:
                    p = d / f"{i}.jpg"
                    p.write_bytes(res.content)
                    yollar.append(str(p))
            except Exception:  # noqa: BLE001
                continue
    if not yollar:
        return ""
    savol = ("These are thumbnails of YouTube videos that got hundreds of thousands to millions of views, in order. "
             "For EACH: the words written on it (exact), text size/position, main subject, faces/emotion, arrows or "
             "circles, colours, contrast, how many elements. Then 5 shared rules that make them clickable on a phone.")
    try:
        return await router.vision(yollar, savol)
    except Exception as exc:  # noqa: BLE001
        log.info("Muqova ko'rish bo'lmadi: %s", exc)
        return ""


QOIDA = """You study VIRAL videos (1M+ views) in the niche of the YouTube channel "{title}" ({tagline}).
You get: top Shorts (views, title, first seconds of narration), top long videos (views, title, first 40 s) and a
description of the long videos' thumbnails. Some items may be off-niche (music, drama, pranks) — ignore them.
Extract REUSABLE STRUCTURES so our channel can earn 10,000+ views per video. NEVER copy their sentences, titles or
images; our videos stay original (our own script, facts from documented sources, our own visuals).
Return ONLY JSON:
{{"shorts_hooks": [{{"pattern": "<what the first 1-2 seconds do>", "example": "<new example for OUR channel>"}}],
 "long_hooks": [{{"pattern": "...", "example": "..."}}],
 "proven_topics": [{{"topic": "<topic type or specific story that got millions>", "views": "<e.g. 12M>",
                     "our_angle": "<a different, original angle we could make, documented facts only>"}}],
 "title_patterns": [{{"pattern": "...", "example": "<new title for OUR channel>"}}],
 "thumbnail_rules": ["<concrete rule: words count, text size, subject, colour, emotion>"],
 "avoid": ["<what the weak ones do / what loses viewers>"]}}
Give 8 shorts_hooks, 5 long_hooks, 10 proven_topics, 8 title_patterns, 6 thumbnail_rules, 5 avoid."""


def _json(text: str) -> dict[str, Any]:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return {}


async def _tahlil(c, msg: str) -> dict[str, Any]:
    """Har bo'limni alohida, QATOR bilan so'raymiz: zaxira model katta JSON'ni ~500 belgida uzib qo'yardi
    (2026-11-25 sinovi). Qator formatida uzilsa ham kelgan qatorlar ishlatiladi."""
    from .llm import router

    sys_ = QOIDA.split("Return ONLY JSON")[0].format(title=c.title, tagline=c.tagline or "")
    bolim = {  # kalit: (nima so'raladi, nechta, ustunlar)
        "shorts_hooks": ("what the first 1-2 seconds of the viral Shorts do", 8, ("pattern", "example")),
        "long_hooks": ("how the viral long videos open (first 40 s)", 5, ("pattern", "example")),
        "title_patterns": ("title patterns of the viral videos", 8, ("pattern", "example")),
        "proven_topics": ("topic types / stories that got millions; views like 12M; a NEW original angle for us", 10,
                          ("topic", "views", "our_angle")),
        "thumbnail_rules": ("concrete thumbnail rules (word count, text size, subject, colour, emotion)", 6, ("rule",)),
        "avoid": ("what weak videos do / what loses viewers", 5, ("rule",)),
    }
    lib: dict[str, Any] = {}
    for kalit, (nima, n, ust) in bolim.items():
        shakl = " || ".join(f"<{u}>" for u in ust)
        talab = (f"\nNow give ONLY {n} lines about: {nima}. Each line exactly: {shakl}\n"
                 "No numbering, no markdown, no other text. Examples must be NEW, for OUR channel.")
        qatorlar: list[Any] = []
        for _ in range(3):   # uzilib kelsa — yana so'rab, yangilarini qo'shamiz (yarmidan ko'p bo'lguncha)
            bor = "".join(f"\nALREADY HAVE (give different ones): {q}" for q in qatorlar)
            try:
                res = await router.chat([{"role": "system", "content": sys_ + talab + bor},
                                         {"role": "user", "content": msg[:20000]}], None, temperature=0.5)
            except Exception as exc:  # noqa: BLE001
                log.info("Ommabop tahlil: %s", exc)
                continue
            for line in (res.text or "").splitlines():
                bo = [x.strip(" -*\"`") for x in line.split("||")]
                if len(bo) == len(ust) and all(bo):
                    q = bo[0] if len(ust) == 1 else dict(zip(ust, bo))
                    if q not in qatorlar:
                        qatorlar.append(q)
            if len(qatorlar) * 2 > n:
                break
            _fayl(c.key).with_suffix(".xato.txt").write_text(res.text or "", encoding="utf-8")
        if qatorlar:
            lib[kalit] = qatorlar[:n]
    return lib


async def update(c, majburiy: bool = False) -> str:
    from .llm import router

    eski = _yukla(c.key)
    if not majburiy and eski.get("updated", "") > f"{datetime.now() - timedelta(days=KUN):%Y-%m-%d}":
        return f"Ommabop ({c.title}): yangi, {eski.get('updated')} da o'rganilgan."
    shorts, uzun = await topish(c)
    if not shorts and not uzun:
        return f"Ommabop ({c.title}): hech narsa topilmadi (internet?)."
    for r in shorts[:10]:
        r["opening"] = await asyncio.to_thread(_boshlanish, r["id"], 10)
    for r in uzun[:6]:
        r["opening"] = await asyncio.to_thread(_boshlanish, r["id"], 40)
    muqova = await _muqovalar(uzun)
    msg = ("TOP SHORTS:\n" + "\n".join(f"[{r['views']:,}] {r['channel']} — {r['title']}\nOPENING: {r.get('opening', '')}"
                                     for r in shorts)
           + "\n\nTOP LONG VIDEOS:\n" + "\n".join(f"[{r['views']:,}] {r['channel']} — {r['title']}\nOPENING: "
                                                  f"{r.get('opening', '')}" for r in uzun)
           + "\n\nTHUMBNAILS OF THE TOP LONG VIDEOS:\n" + (muqova or "not available"))
    xom = _fayl(c.key).with_suffix(".xom.txt")   # yig'ilgan material — tahlil buzilsa qayta qidirmaslik uchun
    xom.write_text(msg, encoding="utf-8")
    lib = await _tahlil(c, msg)
    if not lib.get("shorts_hooks"):
        return f"Ommabop ({c.title}): tahlil yaroqsiz chiqdi, eskisi qoldi."
    lib["updated"] = f"{datetime.now():%Y-%m-%d}"
    lib["muqova_tahlili"] = muqova[:3000]
    lib["manba"] = [{"views": r["views"], "title": r["title"], "channel": r["channel"], "id": r["id"]}
                    for r in shorts + uzun]
    _fayl(c.key).write_text(json.dumps(lib, ensure_ascii=False, indent=1), encoding="utf-8")
    eng = max(shorts + uzun, key=lambda r: r["views"])
    return (f"Ommabop ({c.title}): {len(shorts)} Shorts + {len(uzun)} uzun video o'rganildi "
            f"(eng zo'ri {eng['views']:,} ko'rish), {len(lib.get('proven_topics', []))} ta isbotlangan mavzu.")


def _key(key: str | None) -> str:
    if key:
        return key
    from .yt_longform import P
    return P().key


def bloki(key: str | None = None) -> str:
    """Yozuvchilar uchun: millionlik videolardan olingan qoliplar (ko'chirma emas)."""
    lib = _yukla(_key(key))
    if not lib:
        return ""
    q = ["VIRAL PATTERNS (learned from 1M+ view videos in our niche — use the STRUCTURE, never copy wording):",
         "Shorts first 1-2 seconds:"]
    q += [f"- {h.get('pattern')} e.g. {h.get('example')}" for h in lib.get("shorts_hooks", [])[:8]]
    q += ["Long video opening:"] + [f"- {h.get('pattern')}" for h in lib.get("long_hooks", [])[:5]]
    q += ["Title patterns:"] + [f"- {t.get('pattern')} e.g. {t.get('example')}"
                                for t in lib.get("title_patterns", [])[:8]]
    q += ["Thumbnail text/visual rules (use for thumb_text and image choice):"]
    q += [f"- {x}" for x in lib.get("thumbnail_rules", [])[:6]]
    q += ["Avoid:"] + [f"- {x}" for x in lib.get("avoid", [])[:5]]
    return "\n".join(q)


def mavzu_bloki(key: str | None = None) -> str:
    """Rejachi uchun: million olgan mavzu turlari va bizning yangi burchagimiz."""
    t = _yukla(_key(key)).get("proven_topics") or []
    if not t:
        return ""
    return ("TOPICS PROVEN BY 1M+ VIEW VIDEOS (prefer these topic types; make OUR original angle, documented facts):\n"
            + "\n".join(f"- {x.get('topic')} ({x.get('views')}) -> our angle: {x.get('our_angle')}" for x in t[:10]))


async def run_once(majburiy: bool = False) -> str:
    from . import yt_channels
    from .integrations import youtube
    from .yt_autopilot import use_channel

    out = []
    for c in yt_channels.enabled():
        with use_channel(c.key), youtube.use_role(c.role):
            try:
                out.append(await update(c, majburiy))
            except Exception as exc:  # noqa: BLE001
                out.append(f"Ommabop ({c.title}) xatosi: {exc}")
    return "\n".join(out)
