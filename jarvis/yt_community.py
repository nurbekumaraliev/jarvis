"""Izohchi agent — kanal izohlarini o'qiydi, javob yozadi va ulardan mavzu o'rganadi.

Ofisda «Diyor — YouTube izohlar va hamjamiyat menejeri» degan agent bor edi, lekin uning
hech qanday ishi yo'q edi: izohlar umuman o'qilmasdi. Bu modul o'sha ishni bajaradi.

Nega muhim: yangi kanalda izohga javob berish eng arzon o'sish vositasi. Javob olgan odam
qaytib keladi, kanal esa YouTube uchun «jonli» ko'rinadi. Bundan tashqari izohlar -
tomoshabin O'ZI aytgan savol: keyingi video mavzusi uchun eng ishonchli manba.

Qat'iy qoidalar (buzilsa kanal zarar ko'radi):
  - Faqat O'Z kanalimiz videolari ostidagi izohlar.
  - Bitta izohga ikki marta javob yozilmaydi.
  - Spam, haqorat, havola tashlangan izohga javob berilmaydi - e'tiborsiz qoldiriladi.
  - Javob qisqa, insoniy, va'dasiz. Video mazmunidan chiqmaydi, yangi fakt o'ylab topilmaydi.
  - Hech qachon obuna so'ralmaydi, hech narsa sotilmaydi.
  - Egasi istagan payt o'chirib qo'yishi mumkin: settings integrations.youtube.izohchi = false
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any

from . import config, settings
from .yt_autopilot import P, _note

MAX_VIDEOS = 25         # bir yugurishda nechta videoning izohlari ko'riladi
MAX_REPLIES = 6         # bir yugurishda ko'pi bilan shuncha javob
MAX_LEN = 280           # javob shundan uzun bo'lmaydi

SPAM = re.compile(r"(https?://|www\.|t\.me/|@[\w.]{4,}|subscribe\s+to|sub4sub|check\s+my\s+channel"
                  r"|promo\s*code|free\s+followers|\bcrypto\b|\bbinary\s+option)", re.I)
HAQORAT = re.compile(r"\b(fuck|shit|idiot|stupid|trash|garbage|scam|fake|clickbait|bot\b|ai\s+slop)\b", re.I)

RULES = """You are the community manager of a YouTube channel, replying to a viewer's comment.

You get: the channel and what it is about, the video's title, what that video actually says, and the comment.

Write ONE reply that:
- sounds like a person who made the video, not a brand account. Short - one or two sentences.
- answers what they actually asked, using only what the video says or plain well-known fact.
  If you do not know, say so plainly and briefly. NEVER invent a number, name, date or source.
- adds one small concrete detail when you genuinely have one, so the reply is worth reading.
- never asks for a subscribe, a like or a follow. Never sells anything. No emoji spam (at most one).
- matches the comment's language.

If the comment is abusive, spam, or there is nothing useful to say, return {"skip": true}.

Return ONLY JSON: {"reply": "..."} or {"skip": true}"""

TOPIC_RULES = """From these viewer comments, find questions that would make a good future video on this channel.
Only take a question asked by a real viewer that the channel could answer honestly and that is not already covered.
Return ONLY JSON: {"ideas": ["<max 5 short topic lines, each a real viewer question>"]}"""


def yoqilganmi() -> bool:
    val = settings.get("integrations", "youtube", "izohchi")
    return True if val is None else bool(val)


def _state_file():
    return config.DATA / f"youtube-izoh-{P().key}.json"


def _load() -> dict[str, Any]:
    try:
        return json.loads(_state_file().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"replied": {}, "seen_ideas": []}


def _save(st: dict[str, Any]) -> None:
    f = _state_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def arziydimi(c: dict[str, Any], my_channel_id: str) -> bool:
    """Shu izohga javob yozish kerakmi?"""
    text = (c.get("text") or "").strip()
    if len(text) < 3 or len(text) > 1200:
        return False
    if c.get("author_id") == my_channel_id:       # o'zimizning izohimiz
        return False
    if my_channel_id in (c.get("reply_authors") or []):   # allaqachon javob berganmiz
        return False
    if SPAM.search(text) or HAQORAT.search(text):
        return False
    if not re.search(r"[A-Za-zЀ-ӿ]", text):     # faqat emoji yoki raqam
        return False
    return True


def _video_matni(video_id: str) -> str:
    """Video aslida nima deydi - o'z ssenariyimizdan. Javob uydirmaga aylanmasin."""
    try:
        done = json.loads(P().shorts_state.read_text(encoding="utf-8")).get("done", {})
        bank = json.loads(P().bank.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        done, bank = {}, {"shorts": []}
    for sid, rec in done.items():
        if rec.get("id") == video_id:
            for s in bank.get("shorts", []):
                if s["id"] == sid:
                    return " ".join(x.get("narration", "") for x in s.get("scenes", []))[:1800]
    try:
        long_done = json.loads(P().state.read_text(encoding="utf-8")).get("done", {})
    except (OSError, json.JSONDecodeError):
        long_done = {}
    for stem, rec in long_done.items():
        if rec.get("id") == video_id:
            f = P().long_dir / f"{stem}.md"
            if f.exists():
                from .yt_longform import _front, parse_scenes

                body = _front(f.read_text(encoding="utf-8"))[1]
                return " ".join(s["narration"] for s in parse_scenes(body)[:12])[:1800]
    return ""


async def _javob(video_title: str, video_text: str, comment: str) -> str:
    from .yt_longform import _llm

    user = (f"CHANNEL: {P().title} - {P().tagline}\n"
            f"VIDEO TITLE: {video_title}\n"
            f"WHAT THE VIDEO SAYS:\n{video_text or '(script not available - rely only on the title)'}\n\n"
            f"VIEWER COMMENT:\n{comment}")
    raw = await _llm(RULES, user, 0.6)
    m = re.search(r"\{.*\}", raw, re.S)
    try:
        res = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        return ""
    if res.get("skip") or not res.get("reply"):
        return ""
    reply = " ".join(str(res["reply"]).split())
    if len(reply) > MAX_LEN or SPAM.search(reply):
        return ""
    return reply


async def _mavzular(matnlar: list[str], st: dict[str, Any]) -> list[str]:
    """Izohlardan kelajakdagi video mavzularini ajratadi va navbatga eslatma qoldiradi."""
    from .yt_longform import _llm

    if len(matnlar) < 4:
        return []
    raw = await _llm(TOPIC_RULES, f"CHANNEL: {P().title} - {P().tagline}\n\nCOMMENTS:\n- " + "\n- ".join(matnlar[:60]),
                     0.4)
    m = re.search(r"\{.*\}", raw, re.S)
    try:
        ideas = (json.loads(m.group(0)) if m else {}).get("ideas") or []
    except json.JSONDecodeError:
        ideas = []
    yangi = [str(i).strip() for i in ideas if str(i).strip() and str(i).strip() not in st["seen_ideas"]]
    st["seen_ideas"] = (st["seen_ideas"] + yangi)[-80:]
    return yangi[:5]


async def run_once() -> str:
    """Bir kanal uchun: izohlarni o'qib javob yozadi, mavzu g'oyalarini yig'adi."""
    from .integrations import youtube

    if not yoqilganmi():
        return "Izohchi: o'chirilgan."
    st = _load()
    try:
        ch = await youtube.my_channel()
        vids = [v for v in await youtube.recent_videos(ch["uploads"], 50) if v["privacy"] == "public"]
    except Exception as exc:  # noqa: BLE001
        return f"Izohchi: kanal ochilmadi ({str(exc)[:90]})"
    vids = sorted(vids, key=lambda v: v["published"], reverse=True)[:MAX_VIDEOS]

    from . import yt_izoh_savol

    yozildi, hamma_matn, tanqid, soraldi = [], [], [], []
    kechikkan = await yt_izoh_savol.muddati_otganlar()
    for v in vids:
        if len(yozildi) >= MAX_REPLIES:
            break
        try:
            threads = await youtube.comment_threads(v["id"], 50)
        except Exception as exc:  # noqa: BLE001
            _note(f"Izohchi: {v['id']} izohlari olinmadi ({str(exc)[:70]})")
            continue
        # mavzu g'oyalari faqat TOMOSHABIN izohlaridan - o'z chaqiruvimiz g'oya emas
        hamma_matn += [c["text"] for c in threads if c.get("text") and c.get("author_id") != ch["id"]]
        for c in threads:   # keskin izohga javob yozilmaydi, LEKIN e'tiborsiz ham qoldirilmaydi:
            if (c.get("author_id") != ch["id"] and HAQORAT.search(c.get("text") or "")
                    and c["id"] not in st["replied"] and len(c.get("text") or "") > 8):
                tanqid.append(f"{v['title'][:45]} - «{c['text'][:160]}»")   # ko'pincha haqiqiy kamchilik aytiladi
        matn = None
        for c in threads:
            if len(yozildi) >= MAX_REPLIES:
                break
            if c["id"] in st["replied"] or yt_izoh_savol.soralganmi(c["id"]):
                continue
            # Tanqid/haqorat ham egasiga ko'rsatiladi (javob taklifisiz) - qaror egasiniki.
            tanqidiy = bool(c.get("author_id") != ch["id"] and ch["id"] not in (c.get("reply_authors") or [])
                            and HAQORAT.search(c.get("text") or "") and not SPAM.search(c.get("text") or ""))
            if not (arziydimi(c, ch["id"]) or tanqidiy):
                continue
            if matn is None:
                matn = _video_matni(v["id"])
            javob = "" if tanqidiy else await _javob(v["title"], matn, c["text"])
            # Egasi (2026-11-24): «izohni menga o'zbekchada so'rasin, javobini aytaman, o'zi yozadi».
            if await yt_izoh_savol.sora(P().key, P().title, v["title"], c["id"], c.get("author", ""),
                                        c["text"], javob):
                st["replied"][c["id"]] = {"soraldi": True, "taklif": javob, "video": v["id"],
                                          "at": f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}"}
                _save(st)
                soraldi.append(c["id"])
                continue
            if tanqidiy:   # Telegram ishlamasa - eski tartib, lekin haqoratga o'zi javob yozmaydi
                continue
            if not javob:
                st["replied"][c["id"]] = {"skip": True, "at": f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}"}
                continue
            try:
                await youtube.reply_to_comment(c["id"], javob)
            except Exception as exc:  # noqa: BLE001
                _note(f"Izohchi: javob yozilmadi ({str(exc)[:90]})")
                continue
            st["replied"][c["id"]] = {"reply": javob, "video": v["id"],
                                      "at": f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}"}
            _save(st)
            _note(f"Izohchi javob berdi ({v['title'][:34]}): «{c['text'][:48]}» -> «{javob[:60]}»")
            yozildi.append(javob)

    gaplar = [f"{len(yozildi)} ta izohga javob yozildi"] if yozildi else []
    if soraldi:
        gaplar.append(f"{len(soraldi)} ta izoh egasiga o'zbekcha so'raldi")
    gaplar += kechikkan
    gaplar = gaplar or ["yangi izoh yo'q"]
    if tanqid:
        f = config.WORKSPACE / "hisobotlar" / f"izoh-tanqid-{P().key}.md"
        f.parent.mkdir(parents=True, exist_ok=True)
        eski = f.read_text(encoding="utf-8") if f.exists() else (
            f"# Tanqidiy izohlar - {P().title}\n\nJavob yozilmaydi, lekin ko'pincha haqiqiy kamchilik "
            "ko'rsatiladi - shuning uchun yozib boriladi.\n")
        f.write_text(eski + f"\n## {datetime.now():%Y-%m-%d}\n" + "\n".join(f"- {x}" for x in tanqid),
                     encoding="utf-8")
        _note(f"Izohchi: {len(tanqid)} ta tanqidiy izoh yozib qo'yildi ({f.name})")
        gaplar.append(f"{len(tanqid)} ta tanqid qayd etildi")
    mavzular = await _mavzular(hamma_matn, st)
    if mavzular:
        f = config.WORKSPACE / "hisobotlar" / f"izohlardan-mavzular-{P().key}.md"
        f.parent.mkdir(parents=True, exist_ok=True)
        eski = f.read_text(encoding="utf-8") if f.exists() else f"# Tomoshabinlar so'ragan mavzular - {P().title}\n"
        f.write_text(eski + f"\n## {datetime.now():%Y-%m-%d}\n" + "\n".join(f"- {m}" for m in mavzular),
                     encoding="utf-8")
        gaplar.append(f"izohlardan {len(mavzular)} ta mavzu g'oyasi")
    _save(st)
    return "Izohchi: " + ", ".join(gaplar)
