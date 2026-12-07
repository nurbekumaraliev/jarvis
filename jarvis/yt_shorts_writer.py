"""Shorts ssenariylarini o'zi yozish: bankda 7 tadan kam ssenariy qolsa, Wikipedia asosida yangilarini yozadi.

Qat'iy qoidalar: faqat manbadagi faktlar; har bir raqam manbada bo'lishi shart; fakt tekshiruvi bitta ham asossiz
gap topsa — ssenariy rad etiladi (Shorts qisqa, xatoga o'rin yo'q). Hook kutubxonasi ishlatiladi.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any

from .yt_autopilot import _note, load_bank, load_state

MIN_LEFT = 10
PER_DAY = 4

RULES = """You write ONE YouTube Short (40-50 seconds) for "My Engineering Channel" (English, US audience, engineering
failures). Use ONLY facts from SOURCE: every name, date, number and cause must appear in SOURCE.
Structure: 6 scenes. Scene 1 = hook (a surprising claim or question, max 14 words). Scenes 2-5 = the story with
rising tension. Scene 6 = the lesson + "Full story is on the channel — subscribe for one engineering failure every day."
Title: max 50 chars, a concrete number or human cost when the source has one (like "One Tiny Change Killed 114 People").
Total narration 105-135 words. Each scene: "text" = on-screen headline (2-6 words), "narration" = 1-2 short spoken
sentences, "img" = short English image search query for this scene (structure name + detail).
Return ONLY JSON: {"id": "<kebab-case>", "title": "<max 60 chars> #Shorts", "story_query": "<structure name + year>",
"description": "<2 factual sentences>", "tags": ["...4 tags"], "scenes": [{"text": "...", "narration": "...",
"img": "..."}]}"""


def _bad_numbers(text: str, source: str) -> list[str]:
    src = {n.replace(",", "").rstrip(".") for n in re.findall(r"\d[\d,.]*", source)}
    bad = []
    for n in re.findall(r"\d[\d,.]*", text):
        n = n.replace(",", "").rstrip(".")
        if n and n not in src and not any(x.startswith(n + ".") for x in src):
            bad.append(n)
    return bad


def _rules() -> str:
    """Shorts qoidalari: kanal profilida bo'lsa o'shaniki, bo'lmasa standart (My Engineering Channel)."""
    from .yt_autopilot import P

    from . import yt_channels

    from . import yt_review

    from . import sifat, yt_kunlik, yt_qoida, yt_ushlash

    # Ish usuli (variant) — sifat nazorati natijaga qarab almashtiradigan hook uslubi.
    # Ushlab qolish bloki — o'z videolarimizda tomoshabin qayerda ketgani (o'lchov, taxmin emas).
    return ((P().shorts_rules or RULES) + "\n\n" + yt_channels.HOOK_QOIDA + yt_channels.MAQSAD
            + yt_review.saboq_bloki() + "\n\n" + yt_qoida.shorts_bloki()
            + "\n\n" + sifat.variant_bloki("shorts_yozuvchi") + "\n\n" + yt_ushlash.ushlash_bloki("shorts")
            + "\n\n" + yt_kunlik.tahlil_bloki())


async def write_short(topic: dict[str, Any], used_ids: set[str]) -> dict[str, Any] | None:
    from .yt_autopilot import P
    from .yt_hooks import prompt_block
    from .yt_longform import CHECK_RULES, _llm, code_source, wiki_text

    if P().source_kind == "codebase":          # My Automation Channel - manba o'z kodimiz
        source = code_source(topic)[:40_000]
        if len(source.split()) < 200:
            return None
    else:
        source = (await wiki_text(topic["wiki"]))[:40_000]
        if len(source.split()) < 400:
            return None
    from .yt_growth import growth_block

    from . import yt_qidiruv

    yangilik = str(topic.get("news") or "").strip()
    if yangilik:   # yangilik sarlavhalari ham manba: fakt tekshiruvi shu gapni «manbada yo'q» deb o'chirmasin
        source = f"{yangilik}\n\n{source}"
    raw = await _llm(_rules() + "\n\n" + prompt_block() + "\n\n" + growth_block(), f"TOPIC: {topic['topic']}\nANGLE: {topic.get('angle', '')}"
                     f"{yt_qidiruv.ibora_qatori(topic)}\n\nSOURCE:\n{source}", 0.6)
    m = re.search(r"\{.*\}", raw, re.S)
    try:
        short = json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        short = None
    if not short or len(short.get("scenes") or []) < 5:
        return None
    narration = " ".join(s.get("narration", "") for s in short["scenes"])
    words = len(narration.split())
    if not P().shorts_min_words <= words <= 160:
        _note(f"Shorts yozuvchi: {topic['topic']} — uzunlik mos emas ({words} so'z)")
        return None
    if _bad_numbers(narration, source):
        _note(f"Shorts yozuvchi: {topic['topic']} — manbada yo'q raqam, rad etildi")
        return None
    check = await _llm(CHECK_RULES, f"SOURCE:\n{source}\n\nSCRIPT:\n{narration}", 0.0)
    cm = re.search(r"\{.*\}", check, re.S)
    try:
        verdict = json.loads(cm.group(0)) if cm else {"unsupported": ["?"]}
    except json.JSONDecodeError:
        verdict = {"unsupported": ["?"]}
    bad = [str(s).strip() for s in verdict.get("unsupported") or [] if str(s).strip()]
    # 2026-11-30: 1-3 ta asossiz gap bo'lsa ssenariy tashlanmaydi — faqat o'sha gaplar manbaga moslab tuzatiladi va
    # qayta tekshiriladi. Ilgari har yiqilishda butun ssenariy qaytadan yozilardi (MIRL: 51 rad, 27 o'tdi — limit isrofi).
    if bad and verdict.get("verdict") != "reject" and len(bad) <= 3:
        fixed = await _tuzat(short, bad, source)
        if fixed:
            narration2 = " ".join(s.get("narration", "") for s in fixed["scenes"])
            if (P().shorts_min_words <= len(narration2.split()) <= 160 and not _bad_numbers(narration2, source)):
                check2 = await _llm(CHECK_RULES, f"SOURCE:\n{source}\n\nSCRIPT:\n{narration2}", 0.0)
                cm2 = re.search(r"\{.*\}", check2, re.S)
                try:
                    v2 = json.loads(cm2.group(0)) if cm2 else {"unsupported": ["?"]}
                except json.JSONDecodeError:
                    v2 = {"unsupported": ["?"]}
                if not v2.get("unsupported") and v2.get("verdict") != "reject":
                    _note(f"Shorts yozuvchi: {topic['topic']} — {len(bad)} ta asossiz gap tuzatildi, tekshiruvdan o'tdi")
                    short, bad, verdict = fixed, [], v2
    if bad or verdict.get("verdict") == "reject":
        _note(f"Shorts yozuvchi: {topic['topic']} — fakt tekshiruvi rad etdi ({len(bad)})")
        return None
    sid = re.sub(r"[^a-z0-9-]", "", str(short.get("id") or topic["topic"]).lower().replace(" ", "-"))[:50]
    if sid in used_ids:
        sid = f"{sid}-2"
    title = str(short.get("title") or topic["topic"])
    if "#shorts" not in title.lower():
        title = title[:60] + " #Shorts"
    return {"id": sid, "title": title, "story_query": short.get("story_query") or topic["wiki"],
            "description": short.get("description", ""), "tags": (short.get("tags") or [])[:6],
            "scenes": [{"text": s.get("text", ""), "narration": s.get("narration", ""), "img": s.get("img", "")}
                       for s in short["scenes"][:7]],
            "auto": True, "wiki": topic.get("wiki", ""), "files": topic.get("files") or [], "checked": f"{datetime.now():%Y-%m-%d}",
            # qaysi ish usulida yozilgan — sifat nazorati usulni AYNAN shu usulda yozilgan videolar natijasi bilan baholaydi
            "variant": _variant(), "search": str(topic.get("search") or "")}


async def _tuzat(short: dict[str, Any], bad: list[str], source: str) -> dict[str, Any] | None:
    """Faqat asossiz gaplarni manbaga moslab qayta yozadi (yoki olib tashlaydi); qolgan ssenariy o'zgarmaydi."""
    from .yt_longform import _llm

    tizim = ("You fix a YouTube Shorts script. Some narration sentences are NOT supported by the SOURCE. Rewrite ONLY "
             "those sentences so every fact is supported by the SOURCE (or replace them with a short supported fact). "
             "Keep every other sentence, the hook, the scene count, the tone and the JSON format exactly. "
             "Answer ONLY with the full corrected JSON object.")
    raw = await _llm(tizim, "UNSUPPORTED SENTENCES:\n" + "\n".join(f"- {b}" for b in bad)
                     + f"\n\nSCRIPT JSON:\n{json.dumps(short, ensure_ascii=False)}\n\nSOURCE:\n{source[:20_000]}", 0.2)
    m = re.search(r"\{.*\}", raw or "", re.S)
    try:
        fixed = json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        return None
    if not isinstance(fixed, dict) or len(fixed.get("scenes") or []) < 5:
        return None
    return fixed


_BOSH_SO_Z = {"the", "and", "for", "collapse", "disaster", "failure", "engineering", "crisis"}


def bankdagi(wiki: str, shorts: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Shu VOQEA haqidagi Shorts bankda bormi — bo'lsa o'shani qaytaradi.

    Ilgari takror faqat `wiki` maydoni aynan teng bo'lsa aniqlanardi. Eski ssenariylarda bu maydon
    yo'q, Wikipedia esa bitta inshootni ikki nom bilan beradi («Millennium Footbridge» va
    «Millennium Bridge, London»). Natijada bankda bitta ko'prik haqida 3 ta, I-35W haqida 2 ta
    ssenariy yig'ilgan edi. Endi voqea nomining asosiy so'zlari bo'yicha solishtiriladi."""
    s = [w for w in re.findall(r"[a-z0-9]+", str(wiki).lower()) if len(w) > 2 and w not in _BOSH_SO_Z]
    if not s:
        return None
    for sh in shorts:
        matn = f"{sh.get('wiki', '')} {sh.get('story_query', '')} {sh.get('title', '')} {sh.get('id', '')}".lower()
        if sum(w in matn for w in s) >= min(2, len(s)):
            return sh
    return None


def sarlavha_takror(title: str, shorts: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Bankda deyarli shu sarlavhali Shorts bormi. Kod asosidagi kanalda bitta ish haqida uch marta
    yozilgan («My CRM Refuses Bad Numbers» uch xil ssenariyda) — bir xil sarlavha ikki marta chiqmasin."""
    def so_z(t: str) -> set[str]:
        return {w for w in re.findall(r"[a-z0-9]+", t.lower().replace("#shorts", "")) if len(w) > 2} - {"the", "and"}

    yangi = so_z(title)
    if len(yangi) < 2:
        return None
    for sh in shorts:
        eski = so_z(str(sh.get("title", "")))
        if eski and len(yangi & eski) >= 0.75 * min(len(yangi), len(eski)):
            return sh
    return None


def _variant() -> str:
    from . import sifat

    return sifat.variant("shorts_yozuvchi")


async def refill() -> str:
    """Bankni to'ldiradi. HAR KANAL O'ZINIKIGA: bank ham, navbat ham P() dan olinadi,
    aks holda bir kanalning ssenariysi ikkinchisining bankiga yozilib ketardi."""
    from .yt_autopilot import P
    from .yt_longform import _load

    bank_file, queue_file = P().bank, P().queue
    bank = load_bank()
    done = load_state()["done"]
    left = [s for s in bank["shorts"] if s["id"] not in done]
    if len(left) >= MIN_LEFT:
        return f"Shorts banki yetarli ({len(left)} ta qoldi)."
    used_ids = {s["id"] for s in bank["shorts"]}
    if P().source_kind == "codebase":   # mavzu = kod fayllari, Wikipedia emas
        used_keys = {str(s.get("story_query", "")).lower() for s in bank["shorts"]}
        topics = [t for t in _load(queue_file, []) if t.get("files")
                  and str(t.get("topic", "")).lower() not in used_keys]
    else:
        topics = [t for t in _load(queue_file, []) if t.get("wiki") and t.get("status") != "duplicate"
                  and not bankdagi(t["wiki"], bank["shorts"])]
    added = []
    for t in topics:
        if len(added) >= PER_DAY:
            break
        try:
            s = await write_short(t, used_ids)
        except Exception as exc:  # noqa: BLE001
            _note(f"Shorts yozuvchi xatosi {t['topic']}: {exc}")
            s = None
        if s and sarlavha_takror(s["title"], load_bank()["shorts"]):
            _note(f"Shorts yozuvchi: «{s['title']}» — bankda deyarli shu sarlavha bor, takror olinmadi")
            s = None
        if s:
            bank = load_bank()
            bank["shorts"].append(s)
            bank_file.write_text(json.dumps(bank, ensure_ascii=False, indent=2), encoding="utf-8")
            used_ids.add(s["id"])
            added.append(s["title"])
            _note(f"Shorts yozuvchi: yangi ssenariy «{s['title']}»")
    return f"Shorts banki: {len(left)} ta qolgan edi, +{len(added)} yangi: " + "; ".join(added)
