"""Uzun video zavodi (4000 soat tomosha vaqti uchun): My Engineering Channel kanali.

Oqim:  mavzu navbati (youtube\\long_queue.json)
       → manba (Wikipedia maqolasi, to'liq matn)
       → ssenariy (bepul LLM, FAQAT manbadagi faktlardan)
       → fakt tekshiruvi (ikkinchi LLM o'tishi; manbada yo'q da'volar olib tashlanadi, ko'p bo'lsa rad etiladi)
       → video (Kokoro ovozi, Wikimedia tarixiy suratlari, 1920x1080, subtitr) + muqova
       → YouTube'ga rejalashtirilgan yuklash (haftasiga 3 marta)
Har kuni tahlilchi (analyze_and_plan) kanal statistikasi va raqobatchilarni ko'rib, navbatni yangilaydi.
Holat: data\\youtube-long.json; jurnal: data\\youtube-autopilot.log; hisobotlar: workspace\\hisobotlar\\.
"""
from __future__ import annotations

import asyncio
import contextlib
import contextvars
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

from . import config, yt_channels
from .yt_autopilot import ET, _note, enabled

log = logging.getLogger("jarvis.yt_longform")

LONG_DIR = config.ROOT / "youtube" / "long"
QUEUE = config.ROOT / "youtube" / "long_queue.json"
STATE = config.DATA / "youtube-long.json"
SKILL = config.WORKSPACE / ".claude" / "skills" / "youtube-strateg" / "SKILL.md"
WIKI = "https://en.wikipedia.org/w/api.php"
HEADERS = {"User-Agent": "JarvisShorts/1.0 (https://www.youtube.com/@YourChannel) httpx"}
PUBLISH_DAYS = (0, 1, 2, 3, 4, 5, 6)  # har kuni (ET) - 1000 obuna / 4000 soatga tezroq
PUBLISH_HOUR = 12
AHEAD = 3  # nechta uzun video oldindan rejada tursin
MONTAGE_VERSION = 5  # montaj yangilansa oshiriladi — hali chiqmagan eski videolar yangi montaj bilan qayta yasaladi
SCENE_WORDS = 32  # ~11 soniyada yangi kadr — video jonliroq
MUSIC = config.DATA / "music" / "tension_pad.m4a"  # o'zimiz yasagan fon (mualliflik muammosi yo'q)
SUB_LINK = "https://www.youtube.com/@YourChannel?sub_confirmation=1"
CTA_MID = ("Quick pause. This channel is brand new, and every subscriber genuinely helps us make more stories like "
           "this one. If you're enjoying it, tap subscribe. Now, back to the story.")
CTA_END = ("If this story taught you something, subscribe to My Engineering Channel. We're a new channel, and a new "
           "engineering disaster story comes out every day. Tell us in the comments which failure we should cover next.")
COMPETITORS = ["https://www.youtube.com/@PracticalEngineeringChannel/videos",
               "https://www.youtube.com/@TheB1M/videos",
               "https://www.youtube.com/@PlainlyDifficult/videos",
               "https://www.youtube.com/@FascinatingHorror/videos"]
_lock = asyncio.Lock()

# ---------------- Kanal profili ----------------
# Yuqoridagi o'zgarmaslar endi faqat My Engineering Channel uchun standart qiymat. Haqiqiy
# qiymat profildan olinadi, profil esa ContextVar da — har async vazifaning o'ziniki,
# shuning uchun ikki kanal bir vaqtda ishlasa ham fayllari va kanali aralashmaydi.
_profile = yt_channels.ACTIVE   # umumiy: barcha modullar bitta kanalni ko'radi


def P() -> yt_channels.Channel:
    return yt_channels.get(_profile.get())


@contextlib.contextmanager
def use_channel(key: str):
    """Shu blok ichida hamma narsa (ssenariy, navbat, holat, yuklash) aynan shu kanalniki."""
    tok = _profile.set(key)
    try:
        yield P()
    finally:
        _profile.reset(tok)


def _script_rules() -> str:
    """Ssenariy qoidalari: profilniki bo'lsa o'shaniki, bo'lmasa standart (Beam)."""
    from . import sifat, yt_growth, yt_kunlik, yt_qoida, yt_review, yt_ushlash

    # Uzun video yozuvchisi ham o'z kanalining g'oliblarini va ko'rish qayerdan kelishini bilsin -
    # ilgari bu faqat Shorts yozuvchisiga berilardi.
    return ((P().script_rules or SCRIPT_RULES) + "\n\n" + yt_channels.HOOK_QOIDA + yt_channels.MAQSAD
            + yt_review.saboq_bloki() + "\n\n" + yt_growth.growth_block() + "\n\n" + yt_qoida.uzun_bloki()
            + "\n\n" + sifat.variant_bloki("uzun_yozuvchi") + "\n\n" + yt_ushlash.ushlash_bloki("uzun")
            + "\n\n" + yt_kunlik.tahlil_bloki())


def _plan_rules() -> str:
    return P().plan_rules or PLAN_RULES


def _series_key(meta: dict) -> str:
    """Video qaysi turkum pleylistiga tushadi.

    Beam da turkum mavzudan aniqlanadi (ko'prik / to'g'on / bino). Boshqa kanalda
    profilning o'z turkumi ishlatiladi; turkumi bo'lmasa — pleylistsiz qoladi
    (youtube.file_video bo'sh kalitda hech narsa qilmaydi).
    """
    from .integrations import youtube

    c = P()
    if c.key == "beam":
        return youtube.series_of(f"{meta.get('wiki', '')} {meta.get('title', '')}")
    keys = [k for k in c.series if k != "shorts"]
    return keys[0] if keys else ""


# ---------------- holat ----------------
def _load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def _save(path: Path, data) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def _state() -> dict[str, Any]:
    st = _load(P().state, {})
    st.setdefault("done", {})
    return st


def status_text() -> str:
    q = _load(P().queue, [])
    st = _state()
    ready = [p.stem for p in P().long_dir.glob("*.md") if _front(p.read_text(encoding="utf-8"))[0].get("status") == "approved"
             and p.stem not in st["done"]]
    return (f"Uzun videolar: chiqdi/rejada {len(st['done'])} · tayyor ssenariy {len(ready)} · "
            f"navbatda mavzu {len([t for t in q if t.get('status') == 'queued'])}")


# ---------------- ssenariy fayli ----------------
def _front(text: str) -> tuple[dict[str, Any], str]:
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) < 3:  # model front matter'ni tugatmagan: qulab tushmaymiz, shunchaki meta yo'q
        return {}, text   # chaqiruvchi meta["id"] yo'qligini ko'rib qayta urinadi
    _, head, body = parts
    import yaml

    try:
        return yaml.safe_load(head) or {}, body
    except yaml.YAMLError:  # model sarlavhada ":" ni qo'shtirnoqsiz yozgan bo'lsa — qo'lda o'qiymiz
        meta: dict[str, Any] = {}
        key = None
        for line in head.splitlines():
            if re.match(r"^\s*-\s", line) and key:
                meta.setdefault(key, [])
                if isinstance(meta[key], list):
                    meta[key].append(line.split("-", 1)[1].strip().strip("'\""))
                continue
            k, sep, v = line.partition(":")
            if sep and re.match(r"^[a-z_]+$", k.strip()):
                key, v = k.strip(), v.strip()
                if v.startswith("[") and v.endswith("]"):
                    meta[key] = [x.strip().strip("'\"") for x in v[1:-1].split(",") if x.strip()]
                else:
                    meta[key] = v.strip("'\"") if v else []
        return meta, body


def parse_scenes(body: str) -> list[dict[str, Any]]:
    """Markdown ssenariy → sahnalar. [VISUAL] qatorlari, sarlavhalar va manbalar ovozga kirmaydi."""
    body = body.split("## SOURCES")[0].split("## SCRIPT", 1)[-1]
    scenes: list[dict[str, Any]] = []
    section, buf, first = "", [], True

    def flush():
        nonlocal buf, first
        if buf:
            scenes.append({"text": section if first else "", "narration": " ".join(buf)})
            buf, first = [], False

    for line in body.splitlines():
        s = line.strip()
        s = re.sub(r"</?[A-Za-z][^>]*>", "", s).strip()  # <narration> kabi teglar diktorga ham o'qilmasin
        if s.startswith("### "):
            flush()
            section = re.sub(r"^\[[^\]]*\]\s*", "", s[4:]).split("—")[-1].strip().upper()
            first = True
            continue
        if not s or s.startswith(("[", "---", "#", "**", "- ")):
            continue
        for sent in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'“])", s):  # uzun xatboshi → gaplar; kadr ~11 s da almashadi
            if sent.strip():
                buf.append(sent.strip())
            if sum(len(x.split()) for x in buf) >= SCENE_WORDS:
                flush()
        if sum(len(x.split()) for x in buf) >= SCENE_WORDS * 0.6:  # xatboshi tugadi — yangi fikr, yangi kadr
            flush()
    flush()
    return scenes


# ---------------- manba ----------------
_wiki_cache: dict[str, str] = {}


async def wiki_get(params: dict) -> dict:
    """Wikipedia API: «juda ko'p so'rov» (429) bo'lsa kutib qayta urinadi; so'rovlar orasida kichik pauza."""
    async with httpx.AsyncClient(timeout=40, headers={"User-Agent": P().user_agent}) as http:
        for attempt in range(6):
            r = await http.get(WIKI, params=params)
            if r.status_code == 429:
                await asyncio.sleep(float(r.headers.get("retry-after") or 3) + attempt * 2)
                continue
            r.raise_for_status()
            await asyncio.sleep(1.0)
            return r.json()
        r.raise_for_status()
    return {}


async def wiki_text(title: str) -> str:
    if title in _wiki_cache:
        return _wiki_cache[title]
    params = {"action": "query", "format": "json", "prop": "extracts", "explaintext": 1, "redirects": 1,
              "titles": title}
    data = await wiki_get(params)
    pages = (data.get("query") or {}).get("pages") or {}
    text = next(iter(pages.values()), {}).get("extract", "")
    text = re.split(r"\n== (See also|References|External links|Notes|Further reading) ==", text)[0].strip()
    if text:
        _wiki_cache[title] = text
    return text


# ---------------- LLM ----------------
async def _llm(system: str, user: str, temperature: float = 0.4) -> str:
    from .llm import router

    res = await router.chat([{"role": "system", "content": system}, {"role": "user", "content": user}],
                            tools=None, temperature=temperature)
    return (res.text or "").strip()


def _skill() -> str:
    try:
        return SKILL.read_text(encoding="utf-8").split("---", 2)[-1][:9000]
    except OSError:
        return ""


SCRIPT_RULES = """You write narration for "My Engineering Channel", a faceless English YouTube documentary channel about
why structures fail. Write ONE long-form script of 1,800-2,100 words (12-14 minutes when read aloud).
HARD RULES:
- Use ONLY facts found in the SOURCE text. Every name, date, number and cause must appear in SOURCE.
  If SOURCE is unclear, leave it out. Never invent quotes, numbers or people.
- Respectful tone: real people died. No gore, no "you won't believe".
- Structure: cold open hook (first 2 sentences create a question the viewer needs answered), then 6-9 acts.
  Close with the lesson + the line "That is where it gave way."
WRITE LIKE A PERSON, NOT LIKE A MACHINE. This is the difference between a channel people trust and one they
scroll past. The audience is practising engineers; they notice.
- VARY THE RHYTHM. Never write paragraph after paragraph of same-length sentences. Put a long, winding sentence
  that carries a full idea next to a sentence of three words. Then stop. Sentence fragments are allowed and
  wanted. If every line is the same length the narration sounds like a machine reading a list, because it is.
- Do NOT end every act the same way. Some acts end on a question, some on a flat fact, some mid-thought, some
  on a number that needs no comment. A visible formula is the loudest tell of all.
- Prefer one concrete small detail to any general statement: the weld that was ground flush, the time on the
  clock, the thing an engineer said he thought at that moment (only if it is in SOURCE). Specific nouns beat
  categories. "A box beam" beats "a structural element".
- Take a position where the facts support one. A narrator with no judgement sounds synthetic. "This was not bad
  luck. Somebody decided this, on a Tuesday, to save money." That is allowed, when SOURCE carries it.
- BANNED, every one of them an AI fingerprint: "But here's the thing", "Let's dive in", "It's important to note",
  "In conclusion", "Little did they know", "The rest is history", "a stark reminder", "a testament to",
  "nothing short of", "the perfect storm", and any sentence of the shape "It's not just X, it's Y".
- Allow silence. Mark a deliberate beat with a paragraph break after a short line. Wall-to-wall talking is
  what AI narration sounds like; real documentaries breathe.
FORMAT (markdown, nothing else):
---
id: <kebab-case-id>
title: <YouTube title, max 70 chars, curiosity + the structure name>
thumb_text: <2-4 WORDS FOR THUMBNAIL, CAPS>
wiki: <the source article title>
image_queries: [<8 short English image search queries: structure name, place, year, parts, aftermath>]
tags: [<8 tags>]
status: draft
---
## SCRIPT
### [0:00] COLD OPEN
<narration paragraphs>
### [m:ss] ACT ONE — <TITLE>
...
## SOURCES
- Wikipedia, "<article title>"
"""

CHECK_RULES = """You are a strict fact-checker. Compare the SCRIPT with the SOURCE. List every sentence of the
SCRIPT narration that states a fact (name, date, number, cause, quote, consequence) which is NOT supported by
the SOURCE. Answer ONLY with JSON: {"unsupported": ["exact sentence 1", ...], "verdict": "ok" | "reject"}.
Use "reject" if more than 6 sentences are unsupported or if the main cause/event is wrong."""


def _unsupported_numbers(body: str, source: str) -> list[str]:
    """Raqamli gaplar: har bir raqam (yil, son, summa) manbada bo'lishi shart. Bo'lmaganlar ro'yxati."""
    src_nums = {n.replace(",", "").rstrip(".") for n in re.findall(r"\d[\d,.]*", source)}
    out = []
    narration = " ".join(s["narration"] for s in parse_scenes(body))
    for sent in re.split(r"(?<=[.!?])\s+", narration):
        for n in re.findall(r"\d[\d,.]*", sent):
            n = n.replace(",", "").rstrip(".")
            if n and n not in src_nums and not any(x.startswith(n + ".") for x in src_nums):
                out.append(sent.strip())
                break
    return out


_SECRET = re.compile(
    r"(?i)^\s*[\w\.\[\]\"']*(token|secret|password|parol|api_?key|client_secret|refresh_token|webhook|session)"
    r"[\w\.\[\]\"']*\s*[:=].*$|[A-Za-z0-9_\-]{32,}")


def code_source(topic: dict[str, Any]) -> str:
    """Manba = egamizning O'Z kodi (Wikipedia emas).

    My Automation Channel kanali real ishlayotgan tizim haqida — shuning uchun ssenariy
    manbasi ham o'sha tizimning kodi. Mavzuda qaysi fayllar kerakligi yoziladi.

    Kalit, token, parol yoki uzun tasodifiy satr ko'rinishidagi har qanday qator
    manbaga TUSHMAYDI — ssenariyga ham, ekranga ham chiqmasligi uchun.
    """
    parts: list[str] = []
    for rel in topic.get("files") or []:
        f = config.ROOT / "jarvis" / rel if not str(rel).startswith("jarvis") else config.ROOT / rel
        try:
            text = f.read_text(encoding="utf-8")
        except OSError:
            _note(f"Uzun: manba fayl topilmadi — {rel}")
            continue
        clean = "\n".join("" if _SECRET.search(ln) else ln for ln in text.split("\n"))
        parts.append(f"=== FILE: {rel} ===\n{clean}")
    return "\n\n".join(parts)


async def write_script(topic: dict[str, Any]) -> Path | None:
    """Manba asosida ssenariy yozadi va tekshiradi. Natija: <long_dir>\\<id>.md (approved) yoki None."""
    if P().source_kind == "codebase":
        source = code_source(topic)
        min_words = 400  # kod so'zga kambag'al, lekin faktga boy
        label = ", ".join(topic.get("files") or []) or topic.get("topic", "")
    else:
        source = await wiki_text(topic["wiki"])
        min_words = 900
        label = topic.get("wiki", "")
    if len(source.split()) < min_words:
        _note(f"Uzun: manba juda qisqa ({label}) — mavzu o'tkazib yuborildi.")
        return None
    source = source[:60_000]
    guide = _skill()
    from . import yt_qidiruv

    for attempt in range(2):
        from .yt_hooks import prompt_block

        draft = await _llm(_script_rules() + "\n\n" + prompt_block()
                           + ("\n\nCHANNEL STRATEGY NOTES:\n" + guide[:4000] if guide else ""),
                           f"TOPIC: {topic['topic']}\nANGLE: {topic.get('angle', '')}"
                           f"{yt_qidiruv.ibora_qatori(topic)}\n\nSOURCE:\n{source}", 0.6)
        draft = re.sub(r"^```(?:markdown)?\s*|\s*```$", "", draft.strip())
        meta, body = _front(draft)
        scenes = parse_scenes(body)
        words = sum(len(s["narration"].split()) for s in scenes)
        if meta.get("id") and 600 <= words < P().min_words:  # qisqa chiqdi — manbadan qo'shimcha tafsilot bilan kengaytiramiz
            longer = await _llm(_script_rules(), f"This draft is too short. Expand it to {P().target_words} words by adding "
                                "more detail, context and human stories FROM THE SOURCE ONLY. Keep the same format, "
                                f"title and structure.\n\nDRAFT:\n{draft}\n\nSOURCE:\n{source}", 0.5)
            longer = re.sub(r"^```(?:markdown)?\s*|\s*```$", "", longer.strip())
            m2, b2 = _front(longer)
            w2 = sum(len(s["narration"].split()) for s in parse_scenes(b2))
            if m2.get("id") and w2 > words:
                draft, meta, body, words = longer, m2, b2, w2
        if not meta.get("id") or words < P().min_words:
            _note(f"Uzun: ssenariy yaroqsiz ({topic['topic']}, {words} so'z) — qayta urinish.")
            continue
        check_raw = await _llm(CHECK_RULES, f"SOURCE:\n{source}\n\nSCRIPT:\n{body}", 0.0)
        m = re.search(r"\{.*\}", check_raw, re.S)
        try:
            check = json.loads(m.group(0)) if m else {"verdict": "reject", "unsupported": []}
        except json.JSONDecodeError:
            check = {"verdict": "reject", "unsupported": []}
        bad = [s.strip() for s in check.get("unsupported") or [] if s.strip()]
        if check.get("verdict") == "reject":
            _note(f"Uzun: fakt tekshiruvi rad etdi ({topic['topic']}, {len(bad)} ta asossiz da'vo).")
            continue
        bad += _unsupported_numbers(body, source)  # raqam manbada aynan bo'lmasa — gap olib tashlanadi
        for s in bad:  # asossiz gaplarni olib tashlaymiz
            body = body.replace(s, "")
        from . import sifat

        meta.update(status="approved", wiki=topic.get("wiki", ""), source_files=topic.get("files") or [],
                    checked_by=f"Jarvis fakt tekshiruvi {datetime.now():%Y-%m-%d}, olib tashlandi: {len(bad)}",
                    variant=sifat.variant("uzun_yozuvchi"),   # qaysi ish usulida yozilgan (sifat nazorati uchun)
                    search=str(topic.get("search") or ""))    # odamlar yozadigan ibora — sarlavhada saqlanadi
        import yaml

        path = P().long_dir / f"{re.sub(r'[^a-z0-9-]', '', str(meta['id']).lower())[:60] or topic['topic']}.md"
        path.write_text("---\n" + yaml.safe_dump(meta, allow_unicode=True, sort_keys=False) + "---\n" + body,
                        encoding="utf-8")
        _note(f"Uzun: ssenariy tayyor {path.name} ({words} so'z, olib tashlandi {len(bad)}).")
        return path
    return None


# ---------------- video ----------------
async def _images(meta: dict[str, Any], work: Path, need: int,
                  extra: list[str] | None = None) -> tuple[list[str], list[dict[str, Any]]]:
    from .integrations import commons

    paths, credits, used = [], [], set()
    if meta.get("wiki"):  # avval maqolaning o'z rasmlari — eng mos
        try:
            for item in await commons.article_images(str(meta["wiki"])):
                if len(paths) >= need:
                    break
                got = await commons.download(item, work / f"img{len(paths):02d}")
                if got:
                    used.add(got["id"])
                    paths.append(got["path"])
                    credits.append(got)
        except Exception as exc:  # noqa: BLE001
            _note(f"Maqola rasmlari xatosi: {exc}"[:200])
    queries = list(meta.get("image_queries") or []) + [meta.get("wiki", "")] + list(extra or [])
    rounds = 0
    while len(paths) < need and rounds < 5:
        rounds += 1
        for q in queries:
            if len(paths) >= need or not q:
                break
            item = await commons.fetch(q, work / f"img{len(paths):02d}", used)
            if item:
                used.add(item["id"])
                paths.append(item["path"])
                credits.append(item)
    return paths, credits


def _name_queries(scenes: list[dict[str, Any]], limit: int = 10) -> list[str]:
    """Ssenariydagi atoqli otlar (odamlar, joylar, kompaniyalar) — qo'shimcha rasm qidiruvlari."""
    text = " ".join(s.get("narration", "") for s in scenes)
    found: dict[str, int] = {}
    for m in re.finditer(r"\b([A-Z][a-z]+(?:\s+(?:[A-Z]\.|[A-Z][a-z]+|of|de|St\.)){1,3})", text):
        name = m.group(1).strip()
        if name.split()[0] in {"The", "This", "That", "But", "And", "When", "In", "On", "It", "He", "She", "They", "Now"}:
            continue
        found[name] = found.get(name, 0) + 1
    return [n for n, _ in sorted(found.items(), key=lambda x: -x[1])][:limit]


SCREEN_Q = """This is a contact sheet of numbered photos found for a documentary about "{topic}".
For EVERY number write a short description (max 10 words: what/who/where) and mark bad=true if the photo is:
a scanned document, table or page of text; text in a non-English script; a logo, icon or unrelated drawing;
clearly a different place, structure or event than "{topic}"; or too blurry/tiny to use.
Return ONLY JSON like {{"1": {{"d": "steel truss bridge wreckage in river", "bad": false}}, "2": ...}}"""


async def _screen_images(paths: list[str], topic: str, folder: Path) -> dict[int, dict[str, Any]]:
    """Rasmlarni ko'rib chiqish (bepul vision model, bitta varaqda 30 tagacha): tavsif + yaroqsizlarini belgilash."""
    from PIL import Image, ImageDraw

    from .llm import router
    from .tools.media import _font

    out: dict[int, dict[str, Any]] = {}
    tw, th, cols = 384, 216, 6
    font = _font(40)
    for start in range(0, len(paths), 30):
        chunk = paths[start:start + 30]
        rows = (len(chunk) + cols - 1) // cols
        sheet = Image.new("RGB", (tw * cols, th * rows), (0, 0, 0))
        d = ImageDraw.Draw(sheet)
        for k, p in enumerate(chunk):
            try:
                im = Image.open(p).convert("RGB")
                im.thumbnail((tw - 6, th - 6))
                x, y = (k % cols) * tw, (k // cols) * th
                sheet.paste(im, (x + (tw - im.width) // 2, y + (th - im.height) // 2))
                d.text((x + 8, y + 4), str(start + k + 1), font=font, fill=(255, 230, 0), stroke_width=4,
                       stroke_fill=(0, 0, 0))
            except OSError:
                continue
        sp = folder / f"_varaq{start // 30}.jpg"
        sheet.save(sp, quality=88)
        try:
            raw = await router.describe_image(str(sp), SCREEN_Q.format(topic=topic))
            m = re.search(r"\{.*\}", raw, re.S)
            for key, v in (json.loads(m.group(0)) if m else {}).items():
                if str(key).isdigit() and isinstance(v, dict):
                    out[int(key) - 1] = {"d": str(v.get("d", ""))[:90], "bad": bool(v.get("bad"))}
        except Exception as exc:  # noqa: BLE001 — vision bo'lmasa, sarlavhalar bilan davom etamiz
            _note(f"Rasm ko'rigi o'tkazib yuborildi: {exc}"[:200])
    return out


VISUAL_RULES = """You are the picture editor of a top documentary YouTube channel (style of The B1M, LEMMiNO).
Match photos to narration so the viewer always SEES what the narrator is talking about at that moment.
You get numbered scenes (narration) and numbered photos (descriptions). For EVERY scene pick 1-3 photo numbers in the
order they should appear (long scenes get 3). Rules:
- Scene 0 is the hook: start with the most dramatic photo of the failure / wreckage itself.
- A portrait of a person ONLY while that person is being talked about.
- Never reuse a photo within 6 scenes; use each photo at most 3 times in the whole film; spread them out.
- Prefer variety: wide shot, then detail, then people/aftermath.
Return ONLY JSON: {"scenes": {"0": [3, 7, 1], "1": [12], ...}}"""


async def _match_visuals(scenes: list[dict[str, Any]], paths: list[str], items: list[dict[str, Any]],
                         topic: str, folder: Path) -> dict[int, list[str]]:
    """Har sahnaga gapga mos rasmlar (montajchi kabi). Yaroqsiz rasmlar chiqarib tashlanadi."""
    seen = await _screen_images(paths, topic, folder)
    good = [k for k in range(len(paths)) if not seen.get(k, {}).get("bad")]
    if len(good) < 4:  # ko'rik juda qattiq bo'lsa — hammasi
        good = list(range(len(paths)))
    bad = len(paths) - len(good)
    if bad:
        _note(f"Rasm ko'rigi: {bad} ta mos kelmagan rasm chiqarildi")
    plist = "\n".join(f"{k}: {seen.get(k, {}).get('d') or items[k].get('title', '')}" for k in good)
    slist = "\n".join(f"{i}: {s.get('narration', '')[:260]}" for i, s in enumerate(scenes))
    assign: dict[int, list[str]] = {}
    try:
        raw = await _llm(VISUAL_RULES, f"PHOTOS:\n{plist}\n\nSCENES:\n{slist}", 0.2)
        m = re.search(r"\{.*\}", raw, re.S)
        data = (json.loads(m.group(0)) if m else {}).get("scenes") or {}
    except Exception as exc:  # noqa: BLE001
        _note(f"Rasm moslash xatosi: {exc}"[:200])
        data = {}
    last_use: dict[int, int] = {}
    count: dict[int, int] = {}

    def ok(k: int, i: int) -> bool:
        return k in good and i - last_use.get(k, -99) >= 5 and count.get(k, 0) < 3

    def take(k: int, i: int, picks: list[int]) -> None:
        picks.append(k)
        last_use[k] = i
        count[k] = count.get(k, 0) + 1

    for i in range(len(scenes)):
        picks: list[int] = []
        for k in data.get(str(i)) or data.get(i) or []:
            try:
                k = int(k)
            except (TypeError, ValueError):
                continue
            if len(picks) < 3 and k not in picks and ok(k, i):
                take(k, i, picks)
        target = 2 if picks else 3
        while len(picks) < target:  # yetmasa — eng uzoq ishlatilmagan yaroqli rasm
            cand = [k for k in good if k not in picks and ok(k, i)]
            if not cand:
                break
            take(min(cand, key=lambda k: (count.get(k, 0), last_use.get(k, -99))), i, picks)
        assign[i] = [paths[k] for k in picks] or [paths[good[i % len(good)]]]
    return assign


async def _clips(meta: dict[str, Any], work: Path, max_videos: int = 3) -> tuple[list[tuple[str, float]], list[dict]]:
    """Arxiv videolari (Wikimedia) → PySceneDetect bilan kadrlar → 8 soniyalik lavhalar ro'yxati."""
    from .integrations import commons

    segs: list[tuple[str, float]] = []
    credits, used = [], set()
    for q in [meta.get("wiki", "")] + list(meta.get("image_queries") or [])[:3]:
        if len(credits) >= max_videos or not q:
            continue
        item = await commons.fetch_video(q, work / f"clip{len(credits):02d}", used)
        if not item:
            continue
        used.add(item["id"])
        credits.append(item)
        shots = await asyncio.to_thread(commons.best_shots, item["path"]) or [(0.0, item["duration"])]
        for a, b in shots:
            t = max(a, 5.0) + 0.5  # boshidagi titr yozuvlarini o'tkazamiz
            while t + 6 <= b:
                segs.append((item["path"], round(t, 2)))
                t += 8
    # turli videolar aralashsin
    segs.sort(key=lambda s: (s[1], s[0]))
    return segs[:40], credits


def _thumbnail(img: str | None, text: str, out: Path) -> Path:
    from PIL import Image, ImageDraw, ImageEnhance, ImageFont

    w, h = 1280, 720
    if img:
        base = Image.open(img).convert("RGB")
        r = max(w / base.width, h / base.height)
        base = base.resize((int(base.width * r) + 1, int(base.height * r) + 1))
        base = base.crop(((base.width - w) // 2, (base.height - h) // 2, (base.width - w) // 2 + w,
                          (base.height - h) // 2 + h))
        base = ImageEnhance.Brightness(ImageEnhance.Contrast(base).enhance(1.25)).enhance(0.55)
    else:
        base = Image.new("RGB", (w, h), (11, 18, 32))
    d = ImageDraw.Draw(base)
    font = ImageFont.truetype(r"C:\Windows\Fonts\impact.ttf", 150)
    words = text.upper().split()
    lines = [" ".join(words[:2]), " ".join(words[2:])] if len(words) > 2 else [" ".join(words)]
    y = h - 60 - 160 * len(lines)
    for ln in lines:
        d.text((60, y), ln, font=font, fill=(255, 255, 255), stroke_width=8, stroke_fill=(0, 0, 0))
        y += 160
    d.rectangle([60, h - 50, 60 + 420, h - 34], fill=(229, 57, 53))
    base.save(out, quality=92)
    return out


async def produce(path: Path, progress=None) -> tuple[Path, Path, dict[str, Any], list[dict[str, Any]]]:
    from . import tools
    from .tools.media import run_ffmpeg

    tools.load_all()
    meta, body = _front(path.read_text(encoding="utf-8"))
    scenes = add_cta(parse_scenes(body))
    folder = config.WORKSPACE / "videolar" / f"uzun-{meta.get('id', path.stem)}"
    work = folder / "rasmlar"
    work.mkdir(parents=True, exist_ok=True)
    imgs, credits = await _images(meta, work, min(60, len(scenes) * 3 // 2), _name_queries(scenes))
    assign = await _match_visuals(scenes, imgs, credits, str(meta.get("wiki") or meta.get("title") or ""), work)         if imgs else {}
    used_imgs = {p for v in assign.values() for p in v}
    credits = [c for c in credits if c.get("path") in used_imgs] or credits  # tavsifda faqat ishlatilgan rasmlar
    clips, clip_credits = await _clips(meta, work)
    credits += clip_credits
    (folder / "credits.json").write_text(json.dumps(credits, ensure_ascii=False, indent=1), encoding="utf-8")
    k = 0
    sources = {c[0] for c in clips}
    max_clip_uses = 2 * len(sources)  # bitta arxiv video butun filmda takrorlanib ketmasin
    for i, sc in enumerate(scenes):
        picks = assign.get(i) or ([imgs[i % len(imgs)]] if imgs else [""])
        sc["media"] = picks[0]  # gapga mos rasm(lar) — montajchi tanlovi; 2-3 kadr ~4 s dan
        for key, extra in zip(("media2", "media3"), picks[1:]):
            sc[key] = extra
        if clips and k < min(len(clips), max_clip_uses) and i % 4 == 2:  # har 4-sahnada arxiv lavha; hook — eng mos rasm
            sc["media"], sc["media_start"] = clips[k]
            sc.pop("media2", None)
            sc.pop("media3", None)
            k += 1
        sc["documentary"] = True
        sc["subtitles"] = False  # top hujjatli kanallar subtitrni ekranga yozmaydi — aniq CC alohida yuklanadi
        if sc.get("narration") in (P().cta_mid, P().cta_end):
            sc["no_diagram"] = True
        elif i and sc.get("text"):
            sc["chapter"] = True  # yangi bob — butun ekran karta
    try:  # xarita: voqea joyiga yaqinlashish (2-sahna)
        from . import yt_maps

        mp = await yt_maps.establishing(str(meta.get("wiki", "")), str(meta.get("wiki", "")).split("(")[0].strip(), work)
        if mp and len(scenes) > 3 and not str(scenes[1].get("media", "")).endswith((".webm", ".mp4")):
            scenes[1].update(media=mp[0], media2=mp[1], media3="", motion=0, no_diagram=True)
            credits.append(yt_maps.CREDIT)
            (folder / "credits.json").write_text(json.dumps(credits, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        _note(f"Xarita xatosi: {exc}"[:200])
    try:  # animatsion chizmalar (Manim): raqam, taqqoslash, vaqt chizig'i, sabab zanjiri
        from . import yt_diagrams

        source = await wiki_text(meta.get("wiki", "")) if meta.get("wiki") else ""
        diagrams = await yt_diagrams.render_all(scenes, source, folder / "chizmalar") if source else {}
    except Exception as exc:  # noqa: BLE001
        _note(f"Chizma xatosi: {exc}")
        diagrams = {}
    for idx, dpath in diagrams.items():
        scenes[idx].update(media=dpath, media_start=0, documentary=False, hold_last=True, media2="", media3="")
    if diagrams:
        _note(f"Chizmalar: {len(diagrams)} ta ({', '.join(str(i) for i in sorted(diagrams))}-sahnalar)")
    from . import settings

    try:  # joy/sana/ism yozuvlari (hujjatli filmdagidek)
        for idx, label in (await _lower_thirds(scenes)).items():
            if not scenes[idx].get("hold_last"):  # chizma sahnasida yozuv sarlavhaga tegmasin
                scenes[idx]["lower"] = label
    except Exception as exc:  # noqa: BLE001
        _note(f"Yozuvlar xatosi: {exc}")
    from .tools.media import music_bed

    voice = (settings.get("integrations", "youtube", "video_voice") or "kokoro:af_heart+5%").strip()
    from .en_speech import for_narration

    for s in scenes:   # yil to'g'ri aytilsin: 1980 -> "nineteen eighty", "nineteen hundred eighty" emas
        if s.get("narration"):
            s["narration"] = for_narration(s["narration"])
    parts: list[Path] = []
    make = tools.REGISTRY["make_video"].func
    ctx = tools.ToolContext(notify=progress) if progress else None
    starts = list(range(0, len(scenes), 25))
    for n, k in enumerate(starts):  # make_video bir martada 30 sahnagacha — bo'laklab
        mood = "tension" if n == 0 else ("somber" if n == len(starts) - 1 else "calm")  # boshi keskin, oxiri og'ir
        res = await make(title=f"{meta.get('id', path.stem)}-{k // 25}", scenes=scenes[k:k + 25],
                         orientation="horizontal", voice=voice, background="auto", ctx=ctx,
                         music=str(music_bed(mood)), music_volume=0.10)
        m = re.search(r"Video tayyor: (.+\.mp4)", res)
        if not m:
            raise RuntimeError(f"Video bo'lagi yasalmadi: {res[:200]}")
        parts.append(Path(m.group(1).strip()))
    listing = folder / "parts.txt"
    listing.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    final = folder / f"{meta.get('id', path.stem)}.mp4"
    await run_ffmpeg(["-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(final)], 1800)
    thumb = await asyncio.to_thread(_thumbnail, imgs[0] if imgs else None, str(meta.get("thumb_text") or "WHY IT FELL"),
                                    folder / "thumbnail.jpg")
    return final, thumb, meta, credits


LOWER_RULES = """You add documentary lower-third labels (on-screen location/date/name stamps) to a narrated video.
Pick at most 6 scenes where a NEW place, date or key person is introduced. Label = 2-5 words, e.g.
"SAN FRANCISCO, 2009" or "JACK GILLUM - ENGINEER". Every word and number in a label MUST appear in that scene's
narration. Return ONLY JSON: {"labels": [{"scene": <number>, "label": "..."}]}"""


async def _lower_thirds(scenes: list[dict[str, Any]]) -> dict[int, str]:
    listing = "\n".join(f"{i}: {s.get('narration', '')[:300]}" for i, s in enumerate(scenes))
    raw = await _llm(LOWER_RULES, listing, 0.2)
    m = re.search(r"\{.*\}", raw, re.S)
    data = json.loads(m.group(0)) if m else {}
    out: dict[int, str] = {}
    for it in data.get("labels") or []:
        try:
            i, label = int(it["scene"]), str(it["label"]).strip()
        except (KeyError, TypeError, ValueError):
            continue
        if not 0 <= i < len(scenes) or not label or len(label) > 38 or i in out:
            continue
        text = scenes[i].get("narration", "").lower()
        tokens = [t for t in re.findall(r"[a-z0-9]+", label.lower()) if t not in {"the", "of", "and", "a"}]
        if tokens and all(t in text for t in tokens):  # faqat ssenariyda bor so'zlar — to'qima yozuv yo'q
            out[i] = label
        if len(out) >= 6:
            break
    return out


def add_cta(scenes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Obunaga chaqiruv: ~30% joyida qisqa pauza va oxirida. Yangi kanal ekanini halol aytadi."""
    if not scenes or any("subscribe" in s.get("narration", "").lower() for s in scenes):
        return scenes
    out = list(scenes)
    mid = max(3, len(out) * 3 // 10)
    if mid < len(out) - 2:
        out.insert(mid, {"text": "NEW CHANNEL - SUBSCRIBE", "narration": P().cta_mid})
    out.append({"text": "SUBSCRIBE FOR DAILY STORIES", "narration": P().cta_end})
    return out


def _description(meta: dict[str, Any], body: str, credits: list[dict[str, Any]]) -> str:
    hook = " ".join(parse_scenes(body)[0]["narration"].split()[:45]) if parse_scenes(body) else ""
    src_lines = [ln.strip().replace("*", "") for ln in (body.split("## SOURCES", 1)[1] if "## SOURCES" in body else "").splitlines()
                 if ln.strip().startswith("- ")]  # faqat manba qatorlari; ichki eslatmalar ommaga chiqmaydi
    src = chr(10).join(src_lines) or f"- Wikipedia, \"{meta.get('wiki', '')}\""
    rows, seen = [], set()
    for c in credits:
        if c["title"] not in seen:
            seen.add(c["title"])
            rows.append(f"- {c['title']} — {c['author']}, {c['license']} ({c['page']})")
    text = (f"{hook}…\n\n▶ New channel - subscribe for a new story every day: {P().sub_link}\n\n{P().tagline}\n"
            f"New documentaries and short engineering stories every day.\n\n"
            f"Sources:\n{src}\n\nImage credits (Wikimedia Commons / Openverse):\n" + "\n".join(rows) +
            "\n\nNarration: AI voice. Script fact-checked against the sources above.\n#engineering #documentary")
    return text[:4900].replace("<", "").replace(">", "")  # YouTube tavsifda < > ni rad etadi (400)


def _next_slots(taken: set[str], n: int) -> list[datetime]:
    out, now = [], datetime.now(ET)
    for i in range(21):  # bugun ham - chiqishgacha kamida 3 soat (yasash + yuklash) qolgan bo'lsa
        day = (now + timedelta(days=i)).replace(hour=P().publish_hour, minute=0, second=0, microsecond=0)
        if day < now + timedelta(hours=3):
            continue
        if day.weekday() in PUBLISH_DAYS and day.strftime("%Y-%m-%d") not in taken:
            out.append(day.astimezone(timezone.utc))
            if len(out) >= n:
                break
    return out


async def publish_ready(progress=None) -> list[str]:
    """Rejada AHEAD tadan kam uzun video bo'lsa, tayyor ssenariydan yasab yuklaydi."""
    from .integrations import youtube

    st = _state()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    upcoming = [d for d in st["done"].values() if d.get("publish_at", "") > now]
    report = []
    if len(upcoming) >= AHEAD:
        return report
    ready = sorted(p for p in P().long_dir.glob("*.md")
                   if _front(p.read_text(encoding="utf-8"))[0].get("status") == "approved" and p.stem not in st["done"])
    done_wikis = {str(_front(p.read_text(encoding="utf-8"))[0].get("wiki", "")).strip().lower()
                  for p in P().long_dir.glob("*.md") if p.stem in st["done"]} - {""}
    # Shu voqea allaqachon video bo'lgan — takror yasamaymiz. Bo'sh wiki (kod asosidagi kanal) hisobga olinmaydi:
    # 2026-11-27 gacha "" ham "allaqachon bor" deb sanalib, My Automation Channel'ning tayyor ssenariylari 3 kun yotib qoldi.
    ready = [p for p in ready if str(_front(p.read_text(encoding="utf-8"))[0].get("wiki", "")).strip().lower()
             not in done_wikis]
    taken = {d.get("publish_at", "")[:10] for d in st["done"].values()}
    for path, slot in zip(ready[:AHEAD - len(upcoming)], _next_slots(taken, AHEAD - len(upcoming))):
        _note(f"Uzun: yasalmoqda {path.name} → {slot:%Y-%m-%d %H:%M} UTC")
        video, thumb, meta, credits = await produce(path, progress)
        body = _front(path.read_text(encoding="utf-8"))[1]
        with youtube.use_role(P().role):  # shu blokdagi hamma narsa AYNAN shu profilning kanaliga ketadi
            res = await youtube.upload(video, str(meta.get("title") or path.stem)[:100], _description(meta, body, credits),
                                       [str(t) for t in meta.get("tags") or []][:15], privacy="private", synthetic=False,
                                       publish_at=slot.strftime("%Y-%m-%dT%H:%M:%SZ"), progress=progress)
            thumb_ok = await youtube.set_thumbnail(res["id"], thumb)
            res["playlist"] = await youtube.file_video(res["id"], _series_key(meta))
            from . import yt_captions

            res["captions"] = await yt_captions.caption_video(res["id"], video, " ".join(s["narration"] for s in add_cta(parse_scenes(body))))
        st["done"][path.stem] = {**res, "publish_at": slot.strftime("%Y-%m-%dT%H:%M:%SZ"), "path": str(video),
                                 "thumbnail": thumb_ok, "montage": MONTAGE_VERSION}
        try:  # uzun videoning hook'idan teaser Shorts — Shorts tomoshabinini uzun videoga olib keladi
            from . import yt_teaser

            tz = await yt_teaser.make_teaser(res["id"], meta, body, video.parent,
                                             slot.strftime("%Y-%m-%dT%H:%M:%SZ"), progress)
            st["done"][path.stem]["teaser"] = tz["id"]
        except Exception as exc:  # noqa: BLE001
            _note(f"Teaser xatosi {path.stem}: {exc}")
        _save(P().state, st)
        _note(f"Uzun: yuklandi {path.stem} {res['url']} (muqova: {thumb_ok})")
        report.append(f"{meta.get('title')} → {res['url']} · chiqadi {slot.astimezone(ET):%d.%m %H:%M} ET")
    return report


# ---------------- tahlilchi ----------------
async def _competitors() -> list[dict[str, Any]]:
    from .tools.social import _ydl_flat

    rows = []
    for url in P().competitors:
        try:
            info = await asyncio.to_thread(_ydl_flat, url, 30)
        except Exception:  # noqa: BLE001
            continue
        for e in info.get("entries") or []:
            if e and e.get("title"):
                rows.append({"channel": info.get("channel") or info.get("title"), "title": e["title"],
                             "views": e.get("view_count") or 0})
    rows.sort(key=lambda r: r["views"], reverse=True)
    return rows[:40]


async def _my_videos() -> list[dict[str, Any]]:
    from .integrations import youtube

    end = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    try:
        data = await youtube._get(youtube.ANALYTICS, ids="channel==MINE", startDate="2026-11-01", endDate=end,
                                  dimensions="video", sort="-views", maxResults=50,
                                  metrics="views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,"
                                          "subscribersGained,likes")
    except Exception as exc:  # noqa: BLE001
        return [{"error": str(exc)[:200]}]
    heads = [c["name"] for c in data.get("columnHeaders", [])]
    vids = [dict(zip(heads, r)) for r in data.get("rows") or []]
    titles = {}
    try:
        ch = await youtube.my_channel()
        titles = {v["id"]: v["title"] for v in await youtube.recent_videos(ch["uploads"], 50)}
    except Exception:  # noqa: BLE001
        pass
    for v in vids:
        v["title"] = titles.get(v.get("video"), v.get("video"))
    return vids


PLAN_RULES = """You are the head of growth for "My Engineering Channel" (English, US audience, engineering failures).
GOAL: reach 1,000 subscribers and 4,000 public watch hours as fast as possible with long videos (12-14 min),
while daily Shorts bring subscribers. Use the CHANNEL STRATEGY skill, OUR STATS and COMPETITOR TOP VIDEOS.
Return ONLY JSON:
{"insights": ["max 6 short findings about what works"],
 "new_topics": [{"topic": "...", "wiki": "<exact English Wikipedia article title>", "angle": "<hook angle>",
                 "score": 1-10}],
 "shorts_ideas": ["..."]}
Rules for new_topics: 5 items, real well-documented engineering failures or near-failures with a long Wikipedia
article; prefer topics similar to competitor videos with the most views; do not repeat KNOWN TOPICS."""


# Kod asosidagi kanal (My Automation Channel) uchun reja shakli. Ilgari bu kanalga yangi mavzu UMUMAN
# qo'shilmasdi: rejalashtiruvchi faqat Wikipedia maqolasi bor mavzuni qabul qilardi, navbat esa
# qo'lda to'ldirilgan 10 ta mavzudan iborat edi va tugab qolayotgan edi.
KOD_REJA = """Return ONLY JSON, with "new_topics" FIRST and everything short:
{"new_topics": [{"topic": "<episode title, first person>", "files": ["<1-3 paths from AVAILABLE SOURCE FILES>"],
                 "angle": "<one sentence: what the viewer sees happen>", "score": 1-10}],
 "insights": ["max 3 short findings"]}
Rules for new_topics: 4 items. Each must be one concrete job the listed files really do - the script is written
ONLY from those files, so a topic the code cannot show is useless. Use the exact paths given. Do not repeat
KNOWN TOPICS."""
_KOD_TASHLAB = re.compile(r"^(yt_|sifat|selfcheck|config|settings|__|server|github_export|saas)")


def _kod_fayllari() -> str:
    """Rejalashtiruvchi uchun: qaysi kod fayllari bor va har biri nima qiladi (birinchi izoh qatori)."""
    rows = []
    for f in sorted((config.ROOT / "jarvis").glob("*.py")) + sorted((config.ROOT / "jarvis" / "integrations").glob("*.py")):
        rel = f.name if f.parent.name == "jarvis" else f"integrations/{f.name}"
        if _KOD_TASHLAB.match(f.name):
            continue      # kanalning o'zini yurituvchi va ichki fayllar — tomoshabin ishi emas
        try:
            text = f.read_text(encoding="utf-8")
        except OSError:
            continue
        if len(text.split()) < 400:
            continue
        m = re.search(r'"""(.+?)(?:\n|""")', text, re.S)
        rows.append(f"- {rel}: {(m.group(1).strip() if m else '')[:110]}")
    return "AVAILABLE SOURCE FILES (paths relative to the code folder):\n" + "\n".join(rows[:70])


def _used_wikis(exclude: Path | None = None) -> set[str]:
    """Ssenariysi allaqachon yozilgan (yoki chiqqan) mavzular — bitta voqea ikki marta video bo'lmasin."""
    out = set()
    for p in P().long_dir.glob("*.md"):
        if exclude is not None and p == exclude:
            continue
        meta = _front(p.read_text(encoding="utf-8"))[0]
        if meta.get("wiki") and meta.get("status") != "duplicate":
            out.add(str(meta["wiki"]).strip().lower())
    return out


async def analyze_and_plan() -> str:
    q = _load(P().queue, [])
    mine, comp = await _my_videos(), await _competitors()
    known = [t["topic"] for t in q] + [p.stem for p in P().long_dir.glob("*.md")]
    from . import yt_qidiruv

    kod = P().source_kind == "codebase"
    # Odamlar hozir nima qidiryapti — mavzu shundan tanlanadi (yangi kanalga tomoshabin qidiruvdan keladi).
    talab = yt_qidiruv.qidiruv_bloki()
    from . import yt_ommabop

    viral = yt_ommabop.mavzu_bloki()   # millionlik videolar mavzusi + bizning yangi burchagimiz
    raw = await _llm(_plan_rules() + ("\n\n" + KOD_REJA if kod else "") + "\n\nCHANNEL STRATEGY:\n" + _skill()[:5000],
                     f"OUR STATS (per video since launch):\n{json.dumps(mine, ensure_ascii=False)[:6000]}\n\n"
                     f"COMPETITOR TOP VIDEOS:\n{json.dumps(comp, ensure_ascii=False)[:6000]}\n\n"
                     + (talab + "\n\n" if talab else "")
                     + (viral + "\n\n" if viral else "")
                     + (_kod_fayllari() + "\n\n" if kod else "")
                     + f"KNOWN TOPICS: {known}", 0.5)
    m = re.search(r"\{.*\}", raw, re.S)
    try:
        plan = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        plan = {}
    if not plan.get("new_topics"):
        # Zaxira model javobni yarmida uzib qo'yadi (sinovda 2 100 belgida kesildi) va butun reja
        # yo'qolardi. To'liq yozilib ulgurgan mavzularni alohida ajratib olamiz.
        butun = []
        for mm in re.finditer(r'\{[^{}]*"topic"[^{}]*\}', raw, re.S):
            try:
                butun.append(json.loads(mm.group(0)))
            except json.JSONDecodeError:
                continue
        if butun:
            plan = {**plan, "new_topics": butun}
    added = 0
    bor_iboralar ={x["ibora"] for x in (yt_qidiruv._yukla().get("iboralar") or [])}
    for t in plan.get("new_topics") or []:
        if not isinstance(t, dict) or not t.get("topic") or t["topic"] in known:
            continue
        # ibora faqat o'lchangan ro'yxatdan bo'lsa qabul qilinadi — model o'ylab topgani emas
        ibora = str(t.get("search") or "").strip().lower()
        yangi = {"topic": t["topic"], "angle": t.get("angle", ""), "score": int(t.get("score") or 5),
                 "status": "queued", "added": f"{datetime.now():%Y-%m-%d}"}
        if ibora in bor_iboralar:
            yangi["search"] = ibora
        if kod:
            # Kod asosidagi kanal: mavzu manbasi — fayllar. Fayl yo'q yoki manba kam bo'lsa mavzu olinmaydi.
            fayllar = [str(f) for f in (t.get("files") or []) if isinstance(f, str)][:4]
            if not fayllar or len(code_source({"files": fayllar}).split()) < 400:
                continue
            q.append({**yangi, "files": fayllar})
            known.append(t["topic"])
            added += 1
            continue
        wikis = {str(x.get("wiki", "")).lower() for x in q} | _used_wikis()
        if t.get("wiki") and t["wiki"].lower() not in wikis:
            q.append({**yangi, "wiki": t["wiki"]})
            added += 1
    q.sort(key=lambda t: (t.get("status") != "queued", -int(t.get("score") or 0)))
    _save(P().queue, q)
    rep = config.WORKSPACE / "hisobotlar" / f"youtube-tahlil-{datetime.now():%Y-%m-%d}.md"
    rep.parent.mkdir(parents=True, exist_ok=True)
    rep.write_text("# YouTube kunlik tahlil\n\n## Xulosalar\n" + "\n".join(f"- {i}" for i in plan.get("insights") or [])
                   + "\n\n## Yangi mavzular\n" + "\n".join(f"- {t.get('topic')} ({t.get('score')}) — {t.get('angle')}"
                                                         for t in plan.get("new_topics") or [])
                   + "\n\n## Shorts g'oyalari\n" + "\n".join(f"- {s}" for s in plan.get("shorts_ideas") or [])
                   + "\n\n## Bizning videolar\n" + "\n".join(f"- {v.get('title')}: {v.get('views')} ko'rish, "
                                                           f"{v.get('averageViewPercentage')}% ko'rildi, "
                                                           f"+{v.get('subscribersGained')} obunachi" for v in mine
                                                           if "error" not in v), encoding="utf-8")
    _note(f"Tahlil: {len(mine)} video, {len(comp)} raqobatchi video, +{added} mavzu → {rep.name}")
    return f"Tahlil tayyor: {rep} (+{added} yangi mavzu)"


async def ensure_scripts(n: int = 3) -> list[str]:
    """Tayyor (approved, chiqmagan) ssenariylar n tadan kam bo'lsa — navbatdagi mavzulardan yozadi."""
    st = _state()
    ready = [p for p in P().long_dir.glob("*.md")
             if _front(p.read_text(encoding="utf-8"))[0].get("status") == "approved" and p.stem not in st["done"]]
    out = []
    q = _load(P().queue, [])
    for t in q:
        if len(ready) + len(out) >= n:
            break
        if t.get("status") != "queued":
            continue
        if str(t.get("wiki", "")).strip().lower() in _used_wikis():
            t["status"] = "duplicate"
            _save(P().queue, q)
            continue
        try:
            p = await write_script(t)
        except Exception as exc:  # noqa: BLE001
            _note(f"Uzun: ssenariy xatosi {t['topic']}: {exc}")
            if "429" in str(exc) or "Timeout" in type(exc).__name__:
                continue  # vaqtinchalik xato (Wikipedia band) — mavzu navbatda qoladi, keyingi safar yoziladi
            p = None
        t["status"] = "scripted" if p else "rejected"
        _save(P().queue, q)
        if p:
            out.append(p.name)
    return out


async def run_daily(progress=None) -> str:
    from .integrations import youtube

    if not youtube.connected():
        return "YouTube ulanmagan."
    async with _lock:
        parts = []
        st = _state()
        today = f"{datetime.now():%Y-%m-%d}"
        if st.get("hooks") != today:  # hook kutubxonasi: raqobatchilar va bizning videolar boshlanishi
            from . import yt_hooks

            try:
                parts.append(await yt_hooks.update(P().competitors))
                from . import yt_ommabop

                parts.append(await yt_ommabop.update(P()))   # o'zi 3 kunda bir marta ishlaydi
            except Exception as exc:  # noqa: BLE001
                parts.append(f"Hook xatosi: {exc}")
            st = _state()
            st["hooks"] = today
            _save(P().state, st)
        try:   # odamlar nima qidiryapti — rejadan OLDIN, reja shunga qarab tuziladi (kuniga 1 marta, kvotasiz)
            from . import yt_qidiruv

            parts.append(await yt_qidiruv.run_once())
        except Exception as exc:  # noqa: BLE001
            parts.append(f"Qidiruv xatosi: {exc}")
        try:   # tomoshabin videoning qayerida ketyapti — yozuvchilar yangi ssenariyni shunga qarab yozadi
            from . import yt_ushlash

            parts.append(await yt_ushlash.run_once())
        except Exception as exc:  # noqa: BLE001
            parts.append(f"Ushlab qolish xatosi: {exc}")
        if st.get("analyzed") != today:
            parts.append(await analyze_and_plan())
            st = _state()
            st["analyzed"] = today
            _save(P().state, st)
        if st.get("repacked") != today:   # chiqqan videolarni haqiqiy raqamga qarab qayta nomlash
            try:
                from . import yt_repack

                parts.append(await yt_repack.run_once())
            except Exception as exc:  # noqa: BLE001
                parts.append(f"Qayta paketlash xatosi: {exc}")
            st = _state()
            st["repacked"] = today
            _save(P().state, st)
        parts += [f"Yangi ssenariy: {n}" for n in await ensure_scripts()]
        try:  # Shorts banki tugab qolmasin — kam qolsa yangilarini o'zi yozadi
            from . import yt_shorts_writer

            parts.append(await yt_shorts_writer.refill())
        except Exception as exc:  # noqa: BLE001
            parts.append(f"Shorts yozuvchi xatosi: {exc}")
        parts += await remake_old(progress)
        parts += await publish_ready(progress)
        if st.get("reviewed") != today:   # chiqqan videoni o'zi ko'rib chiqadi va tuzatadi
            try:
                from . import yt_review

                parts.append(await yt_review.run_once())
            except Exception as exc:  # noqa: BLE001
                parts.append(f"Ko'rik xatosi: {exc}")
            st = _state()
            st["reviewed"] = today
            _save(P().state, st)
        try:          # izohchi agent: izohlarga javob + izohlardan mavzu
            from . import yt_community

            parts.append(await yt_community.run_once())
        except Exception as exc:  # noqa: BLE001
            parts.append(f"Izohchi xatosi: {exc}")
        parts += await retry_thumbnails()
        parts += await retry_teasers(progress)
        try:          # tarjimon: sarlavha/tavsif va subtitr eng ko'p to'laydigan davlatlar tilida
            from . import yt_tarjima

            parts.append(await yt_tarjima.run_once())
        except Exception as exc:  # noqa: BLE001
            parts.append(f"Tarjima xatosi: {exc}")
        try:          # chiqqan Shorts'larni TikTok/Instagram/Facebook uchun papkaga tayyorlab qo'yadi
            from . import yt_tarqatish

            parts.append(await yt_tarqatish.run_once())
        except Exception as exc:  # noqa: BLE001
            parts.append(f"Tarqatish xatosi: {exc}")
        return "\n".join(parts) or "Uzun videolar rejada."


async def retry_thumbnails() -> list[str]:
    """Muqovasi qo'yilmay qolgan videolarga qayta urinadi.

    Kanal telefon orqali tasdiqlanmagan bo'lsa YouTube muqovani 403 bilan rad etadi va video
    tasodifiy kadr bilan qoladi. Tasdiq kelganda hammasi o'z-o'zidan tuzalsin - qo'lda emas.
    """
    from .integrations import youtube

    st, out = _state(), []
    for stem, rec in st["done"].items():
        if rec.get("thumbnail") == "ok" or not rec.get("path"):
            continue
        thumb = Path(rec["path"]).parent / "thumbnail.jpg"
        if not thumb.exists():
            continue
        res = await youtube.set_thumbnail(rec["id"], thumb)
        if res == "ok":
            rec["thumbnail"] = "ok"
            _save(P().state, st)
            _note(f"Muqova qo'yildi (kechikib): {stem}")
            out.append(f"Muqova qo'yildi: {stem}")
    return out


async def remake_old(progress=None) -> list[str]:
    """Hali chiqmagan, eski montajli uzun videoni yangi montaj bilan qayta yasaydi va almashtiradi: yangisi o'sha
    vaqtga rejalanadi, eskisi rejadan olinib yopiq qoladi (o'chirilmaydi). Bir tekshiruvda bittadan (yuklash limiti)."""
    from .integrations import youtube

    st = _state()
    soon = (datetime.now(timezone.utc) + timedelta(hours=1, minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    todo = sorted(((d["publish_at"], stem) for stem, d in st["done"].items()
                   if d.get("montage", 1) < MONTAGE_VERSION and d.get("publish_at", "") > soon), key=lambda x: x[0])
    for publish_at, stem in todo[:1]:
        path = P().long_dir / f"{stem}.md"
        if not path.exists():
            continue
        old = st["done"][stem]
        body = _front(path.read_text(encoding="utf-8"))[1]
        ready = old.get("remade_path")
        if ready and Path(ready).exists() and old.get("remade_version") == MONTAGE_VERSION:  # avval yasalgan, faqat yuklash qolgan (masalan, limit tufayli)
            video = Path(ready)
            meta = _front(path.read_text(encoding="utf-8"))[0]
            thumb = video.parent / "thumbnail.jpg"
            try:
                credits = json.loads((video.parent / "credits.json").read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                credits = []
        else:
            _note(f"Qayta montaj: {stem} yangi montaj bilan yasalmoqda (chiqish {publish_at})")
            video, thumb, meta, credits = await produce(path, progress)
            remade = video.with_name(video.stem + "-v2.mp4")
            video.replace(remade)
            video = remade
            st = _state()
            st["done"][stem].update(remade_path=str(video), remade_version=MONTAGE_VERSION)
            _save(P().state, st)
        with youtube.use_role(P().role):  # qayta montaj ham AYNAN o'sha kanalga
            try:
                res = await youtube.upload(video, str(meta.get("title") or stem)[:100], _description(meta, body, credits),
                                           [str(t) for t in meta.get("tags") or []][:15], privacy="private",
                                           synthetic=False, publish_at=publish_at, progress=progress)
            except Exception as exc:  # noqa: BLE001
                _note(f"Qayta montaj yuklanmadi ({stem}): {exc}"[:300] + " — eski video o'z vaqtida chiqadi")
                return [f"Qayta montaj kutmoqda: {stem}"]
            await youtube.unschedule(old["id"])  # eski video yopiq qoladi, ochilmaydi
            res["thumbnail"] = await youtube.set_thumbnail(res["id"], thumb)
            res["playlist"] = await youtube.file_video(res["id"], _series_key(meta))
            from . import yt_captions

            res["captions"] = await yt_captions.caption_video(res["id"], video, " ".join(s["narration"] for s in add_cta(parse_scenes(body))))
            if old.get("teaser"):  # teaser endi yangi videoga yo'naltiradi
                try:
                    cur = await youtube._get(f"{youtube.API}/videos", part="snippet", id=old["teaser"])
                    desc = cur["items"][0]["snippet"]["description"].replace(old["id"], res["id"])
                    await youtube.update_video(old["teaser"], description=desc)
                except Exception as exc:  # noqa: BLE001
                    _note(f"Teaser havolasi yangilanmadi: {exc}"[:200])
            st = _state()
            st["done"][stem] = {**res, "publish_at": publish_at, "path": str(video), "montage": MONTAGE_VERSION,
                                "teaser": old.get("teaser"), "replaced": old["id"]}
            _save(P().state, st)
            _note(f"Qayta montaj: {stem} almashtirildi → {res['url']} (eski {old['id']} yopiq qoldi)")
            return [f"Yangi montaj: {meta.get('title')} → {res['url']}"]
    return []


async def retry_teasers(progress=None) -> list[str]:
    """Teaser yuklanmay qolgan bo'lsa (masalan, YouTube kunlik yuklash limiti) — keyingi tekshiruvda qayta urinadi."""
    from . import yt_teaser

    st = _state()
    now = datetime.now(timezone.utc)
    out = []
    for stem, d in st["done"].items():
        if d.get("teaser") or not d.get("publish_at"):
            continue
        teaser_at = datetime.strptime(d["publish_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        if teaser_at + timedelta(hours=7) < now + timedelta(minutes=30):
            continue  # teaser vaqti (uzun video kuni 19:00 ET) o'tib ketgan
        path = P().long_dir / f"{stem}.md"
        if not path.exists() or not d.get("path"):
            continue
        meta, body = _front(path.read_text(encoding="utf-8"))
        try:
            tz = await yt_teaser.make_teaser(d["id"], meta, body, Path(d["path"]).parent, d["publish_at"], progress)
        except Exception as exc:  # noqa: BLE001
            if "uploadLimitExceeded" in str(exc) or "exceeded the number of videos" in str(exc):
                _note("Teaser: YouTube kunlik yuklash limiti — keyinroq qayta uriniladi (telefon tasdig'i limitni oshiradi)")
                break
            _note(f"Teaser qayta urinish xatosi {stem}: {exc}"[:300])
            continue
        st = _state()
        st["done"][stem]["teaser"] = tz["id"]
        _save(P().state, st)
        out.append(f"Teaser: {tz['url']}")
    return out


async def loop() -> None:
    await asyncio.sleep(600)
    while True:
        if enabled():
            # Har ulangan kanal ALOHIDA aylanadi: biri xato bersa ikkinchisi to'xtamaydi.
            for c in yt_channels.enabled():
                try:
                    from .integrations import youtube

                    with use_channel(c.key), youtube.use_role(c.role):
                        res = (await run_daily()).replace("\n", " | ")
                        _note(f"Uzun tekshiruv [{c.title}]: {res}")
                except Exception as exc:  # noqa: BLE001
                    log.exception("Uzun video avtopiloti xatosi (%s)", c.title)
                    _note(f"Uzun [{c.title}]: XATO {exc}")
        await asyncio.sleep(3 * 3600)


