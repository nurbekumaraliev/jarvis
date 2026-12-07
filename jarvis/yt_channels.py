"""Kanal profillari — har YouTube kanali o'z fayllari, jadvali va qoidalari bilan.

Nega kerak: yt_longform va yt_autopilot ilgari BITTA kanalga qurilgan edi (yo'llar,
jadval, obuna havolasi, ssenariy qoidalari — hammasi modul o'zgarmaslari ichida).
Ikkinchi kanal qo'shilgach ular aralashib ketmasligi uchun hammasi shu yerga yig'ildi.

Qo'shimcha kanal qo'shish = shu faylga bitta Channel yozish. Pipeline kodiga tegilmaydi.
"""
from __future__ import annotations

import contextvars
from dataclasses import dataclass, field
from pathlib import Path

from . import config


@dataclass(frozen=True)
class Channel:
    key: str                      # ichki nom: "beam" | "mirl"
    role: str                     # youtube.role_channel() uchun kalit
    title: str
    handle: str
    # --- uzun video ---
    long_dir: Path
    queue: Path
    state: Path
    publish_hour: int             # ET
    # --- Shorts ---
    bank: Path
    shorts_state: Path
    shorts_log: Path
    shorts_hours: tuple[int, ...]  # ET
    # --- matn ---
    sub_link: str
    tagline: str
    cta_mid: str
    cta_end: str
    competitors: list[str] = field(default_factory=list)
    # --- manba va uslub ---
    min_words: int = 1300          # shundan qisqa ssenariy qabul qilinmaydi
    target_words: str = "1,800-2,000"  # kengaytirishda so'raladigan hajm
    source_kind: str = "wikipedia"  # "wikipedia" | "codebase"
    script_rules: str = ""          # bo'sh = yt_longform dagi standart (My Engineering Channel)
    plan_rules: str = ""
    hashtags: str = "#Shorts"       # teaser va Shorts tavsifiga qo'yiladigan heshteglar
    shorts_rules: str = ""          # bo'sh = yt_shorts_writer dagi standart (My Engineering Channel)
    shorts_min_words: int = 90      # Shorts ssenariysi shundan qisqa bo'lsa qabul qilinmaydi
    series: dict[str, tuple[str, str]] = field(default_factory=dict)

    @property
    def user_agent(self) -> str:
        return f"JarvisShorts/1.0 (https://www.youtube.com/{self.handle}) httpx"


# ---------------------------------------------------------------- My Engineering Channel
BEAM = Channel(
    key="beam", role="longform", title="My Engineering Channel", handle="@YourChannel",
    # 2026-12-06: 90 da 70-88 so'zli yaxshi ssenariylar rad etilib, bank 0 ga tushdi (kuniga 3 ta Shorts chiqadi).
    shorts_min_words=70,
    long_dir=config.ROOT / "youtube" / "long",
    queue=config.ROOT / "youtube" / "long_queue.json",
    state=config.DATA / "youtube-long.json",
    publish_hour=12,
    bank=config.ROOT / "youtube" / "shorts_bank.json",
    shorts_state=config.DATA / "youtube-autopilot.json",
    shorts_log=config.DATA / "youtube-autopilot.log",
    shorts_hours=(12, 17, 21),   # Shorts yagona ishlayotgan kanal (ko'rishning 98% i) - kuniga 3 ta
    sub_link="https://www.youtube.com/@YourChannel?sub_confirmation=1",
    tagline="My Engineering Channel explains why structures fail - real events, real engineering lessons.",
    hashtags="#engineering #disaster #Shorts",
    cta_mid=("Quick pause. This channel is brand new, and every subscriber genuinely helps us make more stories like "
             "this one. If you are learning something, consider subscribing."),
    cta_end=("If this story taught you something, subscribe to My Engineering Channel. We're a new channel, and a new "
             "subscriber means a lot."),
    competitors=["https://www.youtube.com/@PracticalEngineeringChannel/videos",
                 "https://www.youtube.com/@TheB1M/videos",
                 "https://www.youtube.com/@PlainlyDifficult/videos",
                 "https://www.youtube.com/@fascinatinghorror/videos"],
    source_kind="wikipedia",
)

# ---------------------------------------------------------------- My Automation Channel
MIRL_SCRIPT_RULES = """You write narration for "My Automation Channel", a faceless English YouTube channel for small
business owners in the US, UK, Australia and Canada. Each episode takes ONE job a business still does by hand and
shows how it was turned into software that does it alone. Write ONE script of 1,500-1,800 words (10-12 minutes).

THE SOURCE IS A REAL, RUNNING SYSTEM — the owner's own assistant, "Jarvis". You will be given its actual source
code and behaviour as SOURCE.
HARD RULES:
- Use ONLY what is in SOURCE. Every capability you describe must exist in that code. If SOURCE does not show it,
  it does not go in the script. NEVER invent a feature, a result, a customer, a revenue number or a time saved.
- No income claims. No "$10k a month". No "this will change your life". The channel's credibility is the product.
- Never read out an API key, token, password, phone number or a customer's personal data, even if it is in SOURCE.
- The channel's through-line, in every episode: WHEN THE SYSTEM IS NOT SURE, IT ASKS OR IT REFUSES — IT NEVER
  GUESSES AND CONTINUES. Find the place in SOURCE where that happens (a validation, a retry, a fallback) and make
  it the heart of the episode.
STRUCTURE:
- Cold open: the manual job, described concretely enough that the viewer recognises their own week in it.
- Then show the finished thing working, before explaining how it was built.
- Then build it: receive -> decide -> act -> the guard that stops bad data -> where the result goes.
- Then the honest reckoning: what it actually cost, what it did not solve, what still needs a human.
WRITE LIKE A PERSON, NOT LIKE A MACHINE:
- Vary sentence length hard. A long sentence that carries a whole idea, then three words. Fragments are fine.
- Do not end every section the same way. No visible formula.
- First person. "I built", "I was typing this by hand", "I got it wrong the first time."
- Admit a limitation in every episode. A narrator who admits nothing sounds synthetic and sells nothing.
- BANNED: "But here's the thing", "Let's dive in", "It's important to note", "In conclusion", "game changer",
  "unlock", "supercharge", "a testament to", and any sentence of the shape "It's not just X, it's Y".
FORMAT (markdown, nothing else):
---
id: <kebab-case-id>
title: <YouTube title, max 70 chars, first person + a concrete result>
thumb_text: <2-4 WORDS, CAPS - the MECHANISM or a number, never a word already in the title>
source: <which part of the system this episode is about>
image_queries: [<6 short English queries for supporting visuals>]
tags: [<8 tags, include "claude code" and "automation">]
status: draft
---
## SCRIPT
### [0:00] COLD OPEN
Plain narration text only. Never write tags, labels, speaker names or anything in angle brackets in the body.
### [m:ss] ACT ONE - <TITLE>
...
## SOURCES
"""

MIRL_SHORTS_RULES = """You write ONE YouTube Short (40-50 seconds) for "My Automation Channel" (English, US/UK/AU
small business owners). SOURCE is the owner's OWN working source code. Use ONLY what the code actually does: every
number, name, limit and rule must be visible in SOURCE. Never invent a feature. Never show or mention a key, token,
password, phone number or customer name.
Structure: 6 scenes. Scene 1 = hook, one surprising sentence about what the software does without a human (max 14
words). Scenes 2-5 = how it actually works, one concrete mechanism per scene. Scene 6 = the lesson + "One manual job
turned into software - subscribe."
Title: max 50 chars, first person and a concrete result or number ("My CRM Refuses Bad Numbers", "My Bot Waits 8
Seconds Before Replying"). Never a generic phrase like "AI automation".
Total narration 105-135 words. Each scene: "text" = on-screen headline (2-6 words), "narration" = 1-2 short spoken
sentences, "img" = short English image search query (workspace, code, terminal, phone - no real people's faces).
Return ONLY JSON: {"id": "<kebab-case>", "title": "<max 60 chars> #Shorts", "story_query": "<what this is about>",
"description": "<2 factual sentences>", "tags": ["...4 tags"], "scenes": [{"text": "...", "narration": "...",
"img": "..."}]}"""


MIRL_PLAN_RULES = """You are the head of growth for "My Automation Channel" (English, US/UK/AU small business owners).
The channel shows one manual business job per episode being turned into working software, built on the owner's
real system. Propose topics that (a) name a job the viewer does by hand every week, (b) exist in the SOURCE code,
(c) can be shown end to end in 10-12 minutes. Research shows "Claude Code" is one of the strongest search terms in
this niche, so it belongs in titles and tags where it is honest - but the channel is NOT a beginner course: the
proven comparable format is first person, "I built X, here is what it actually did".
"""

MIRL = Channel(
    key="mirl", role="mirl", title="My Automation Channel", handle="@YourSecondChannel",
    long_dir=config.ROOT / "youtube" / "mirl-long",
    queue=config.ROOT / "youtube" / "mirl_queue.json",
    state=config.DATA / "youtube-long-mirl.json",
    publish_hour=15,                     # Beam 12:00 ET — to'qnashmasin
    bank=config.ROOT / "youtube" / "mirl_shorts_bank.json",
    shorts_state=config.DATA / "youtube-autopilot-mirl.json",
    shorts_log=config.DATA / "youtube-autopilot-mirl.log",
    shorts_hours=(9, 14, 19),            # Beam bilan TENG: kuniga 3 ta Shorts                # Beam 12 va 17 — to'qnashmasin
    sub_link="https://www.youtube.com/@YourSecondChannel?sub_confirmation=1",
    tagline="My Automation Channel takes one job a business does by hand and turns it into software that does it alone.",
    hashtags="#ai #automation #smallbusiness #Shorts",
    cta_mid=("One quick thing. This channel is new. If you are getting something out of this, subscribing genuinely "
             "helps it reach other people who are still doing this by hand."),
    cta_end=("If this was useful, subscribe to My Automation Channel. One manual job turned into software, every week."),
    competitors=["https://www.youtube.com/@NateHerk/videos",
                 "https://www.youtube.com/@aimastery/videos",
                 "https://www.youtube.com/@TechWithTim/videos"],
    min_words=1250,
    target_words="1,500-1,700",
    source_kind="codebase",
    shorts_rules=MIRL_SHORTS_RULES,
    shorts_min_words=75,
    script_rules=MIRL_SCRIPT_RULES,
    plan_rules=MIRL_PLAN_RULES,
    series={"automation": ("Automations That Run Themselves",
                           "One job a small business does by hand, turned into software that does it alone."),
            "shorts": ("One Automation a Day",
                       "A small business job you can stop doing by hand, in under a minute.")},
)

ALL: dict[str, Channel] = {c.key: c for c in (BEAM, MIRL)}
DEFAULT = BEAM


# Qaysi kanal ustida ishlayapmiz - BITTA joyda. Ilgari yt_autopilot va yt_longform
# har biri o'z xotirasini yuritardi: biri "mirl" da, ikkinchisi standart (Beam) da
# qolib ketib, bir kanalning ishi ikkinchisining fayliga yozilishi mumkin edi.
# Ikkala kanalga ham birday: birinchi soniyalar. Tomoshabin shu yerda qoladi yoki ketadi.
# Egasi qo'ygan aniq mo'ljal. Har ssenariy, sarlavha va muqova shu raqamlarga qarab yoziladi.
MAQSAD = """TARGETS the owner set - every title, thumbnail and script is written to hit these:
- One Short: 1,500 to 5,000 views. Today the best one does about 1,200, so the gap is the first 2 seconds
  and the title, not the volume of uploads.
- One long video: 500 to 2,000 views. Today they do under 20, because nothing sends a Shorts viewer to them.
  Every Short must therefore end on a reason to watch the long one, and every long video must be findable by
  search: put the structure or product name and the year in the title exactly as a person would type it.
- 5 to 10 new subscribers a day. Today the channel converts about 2 subscribers per 1,000 views; it needs
  about 10. The last three seconds of a Short decide this: end on a promise of the NEXT specific story,
  never on a generic "subscribe"."""

HOOK_QOIDA = """FIRST SECONDS - this decides everything, apply it to every script:
- Sentence 1 is at most 12 words and lands a consequence, a number, or a contradiction. Not a subject,
  not a setting, not "today we look at". The viewer must feel they walked in on something already wrong.
- Never open with the channel name, a greeting, a definition, or a date on its own.
- Sentence 2 opens a loop the viewer needs closed, and does NOT answer sentence 1.
- Name the stakes before the subject: "Fourteen seconds later, 114 people were dead" beats
  "The Hyatt Regency was a hotel in Kansas City".
- Scene 1 on-screen image must show the thing itself at its most dramatic, never a logo, title card,
  empty desk, or generic stock photo. If the best image is a document, pick a different scene to open on.
- Write like a person telling one specific story out loud: vary sentence length, let a short sentence land
  alone, use concrete nouns. No "in this video", no "let us dive in", no three-item lists of adjectives,
  no sentence of the shape "it is not X, it is Y".
THE SECOND SCENE - measured on our own Shorts: on every one of them 21-39% of viewers left at 13-18% of the
video, each time on a background sentence like "Ronan Point was a new 22 storey tower in London, built from
precast concrete panels" or "It was meant to be the longest cantilever bridge in the world". So:
- Scene 2 (and in long videos the minute after the hook) NEVER introduces the structure, its size, date,
  builder or purpose. It shows the next moment of the event: what someone saw, heard or did, in present tense.
- Background is allowed only as half a sentence folded into action: "The panels were stacked like cards -
  and nothing tied them together."
- Every scene ends on something unresolved. Something new (a number, a turn, a person, a sound) every 6-8 s.
- Sound alive, not read aloud: short punchy lines, then one longer one; concrete verbs (snapped, buckled,
  slid); no textbook phrases ("was constructed", "it is important to note", "located in").
- Shorts: the last line should lead back into the first, so a replay feels natural."""

ACTIVE: contextvars.ContextVar[str] = contextvars.ContextVar("yt_channel", default="")


def get(key: str | None = None) -> Channel:
    """Profil: kalit bo'yicha; kalitsiz - HOZIR ISHLANAYOTGAN kanal (ACTIVE), u ham bo'lmasa standart.

    Ilgari kalitsiz chaqiruv har doim standart kanalni (Beam) qaytarardi. Shu sababli
    `yt_channels.get()` deb yozilgan har joy MIRL ustida ishlayotganda ham Beam profilini olardi."""
    key = key or ACTIVE.get()
    if not key:
        return DEFAULT
    try:
        return ALL[key]
    except KeyError:
        raise KeyError(f"Bunday kanal profili yo'q: {key}. Bor: {', '.join(ALL)}") from None


def channel_id(c: Channel) -> str:
    """Shu profil AYNAN qaysi YouTube kanaliga tegishli.

    QAT'IY: rol sozlamada ANIQ yozilgan bo'lishi shart. role_channel() roli topilmasa
    standart kanalga qaytaradi — bu yerda unday qaytish XAVFLI bo'lardi: bir kanalning
    videosi ikkinchisiga chiqib ketishi mumkin. Shuning uchun fallback qabul qilinmaydi.
    """
    from . import settings
    from .integrations import youtube as yt

    roles = settings.get("integrations", "youtube", "roles") or {}
    cid = (roles.get(c.role) or "").strip() if isinstance(roles, dict) else ""
    if not cid:
        return ""
    return cid if any(ch["id"] == cid for ch in yt.channels()) else ""


def enabled() -> list[Channel]:
    """Jarvisga ulangan VA roli aniq yozilgan kanallar."""
    return [c for c in ALL.values() if channel_id(c)]
