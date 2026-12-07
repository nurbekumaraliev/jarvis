"""Har kuni chiqqan videoni O'ZI tekshiradigan agent.

Egasi aytgan narsa aynan shu: «man aytmay, ular o'zlari har kuni video qo'yilgandan keyin
Shorts va 10 daqiqalik videolarini tekshirsin, nimani o'zgartirish kerakligini aniqlasin va tuzatsin».

Ish bo'linishi:
  1. TEKSHIRADI - har chiqqan videoni o'lchanadigan mezonlar bo'yicha: sarlavha, muqova yozuvi,
     tavsif, teglar, pleylist, obuna chaqiruvi. Bular qoida, taxmin emas.
  2. DARHOL TUZATADI - chiqqan videoda nimani o'zgartirish mumkin bo'lsa (tavsif, teglar, pleylist).
     Sarlavha va muqova bilan `yt_repack` shug'ullanadi: u o'zgartiradi va natijani 4 kunda baholaydi.
  3. SABOQ YOZADI - tuzatib bo'lmaydigani (hook, temp, montaj) KELAJAKDAGI videolarga o'tadi:
     saboqlar faylga yoziladi, ssenariy yozuvchilar uni har safar o'qiydi.

Shu uchinchi qadam eng muhimi: chiqqan videoning hook'ini o'zgartirib bo'lmaydi, lekin keyingi
yigirmatasining hook'ini yaxshilash mumkin.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from . import config
from .yt_autopilot import P, _note

YANGI_KUN = 4           # oxirgi shuncha kunda chiqqan videolar tekshiriladi
SABOQ_SONI = 6          # saboqlar faylida nechta band turadi

SABOQ_RULES = """You are the growth editor of a YouTube channel. You get the channel's own videos with their
REAL numbers, and a list of mechanical problems found in them.

Write the lessons the channel's writers must apply to the NEXT videos. Base every lesson on a number you were
given - compare the best and worst performers and say what actually differed. No generic advice, no
"engage your audience", no restating YouTube basics the writers already follow.

Each lesson: one sentence, an instruction a writer can obey while writing the next script or title, and where
possible the evidence in brackets. Example of the right shape:
"Open on the human cost, not the structure: the title naming a death toll took 1,141 views, the one naming
the channel theme took 79 (14x)."

HARD RULES - a lesson that breaks one of these is worthless and must not be written:
- Compare like with like. A Short may ONLY be compared with another Short, a long video with another long
  video. Shorts always out-view long videos on a young channel; that is the format, not a lesson.
- The channel publishes BOTH Shorts and long videos every day by the owner's decision. NEVER suggest dropping,
  reducing or pausing either format. Say how to make each one better instead.
- Every video you are given is at least two days old, so judge them on their numbers; but never build a lesson
  on a single video, and never on a difference smaller than two times.
- A lesson must tell the writer what to DO next time, not describe what happened.

Return ONLY JSON: {"lessons": ["...", "..."], "stop": ["<max 2 writing habits to STOP - never a format>"]}"""


def _saboq_fayl():
    return config.DATA / f"youtube-saboq-{P().key}.md"


def saboq_bloki() -> str:
    """Ssenariy yozuvchilarga qo'shiladigan matn. Fayl bo'lmasa - bo'sh."""
    try:
        matn = _saboq_fayl().read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    return ("\n\nLESSONS FROM THIS CHANNEL'S OWN NUMBERS (obey these, they beat general advice):\n"
            + matn) if matn else ""


def _state_file():
    return config.DATA / f"youtube-review-{P().key}.json"


def _load() -> dict[str, Any]:
    try:
        return json.loads(_state_file().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"fixed": {}}


def _save(st: dict[str, Any]) -> None:
    f = _state_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


RAQAM = re.compile(r"\d")
OQIBAT = re.compile(r"(?i)\b(kill|die|died|dead|death|collaps|fail|fell|destroy|disaster|lost|trapped|"
                    r"refus|stop|break|broke|saved|never|without|instead|after|before)\w*\b")


def tekshir(v: dict[str, Any], hamma: list[dict[str, Any]]) -> list[str]:
    """Bitta videoning o'lchanadigan kamchiliklari. Taxmin emas - qoida."""
    muammo = []
    sarlavha = v.get("title", "")
    toza = re.sub(r"\s*#\w+", "", sarlavha).strip()
    if len(sarlavha) > 70:
        muammo.append(f"sarlavha uzun ({len(sarlavha)} belgi, 70 dan oshmasin)")
    if not RAQAM.search(toza) and not OQIBAT.search(toza):
        muammo.append("sarlavhada na aniq raqam, na oqibat bor")
    tavsif = v.get("description", "")
    birinchi = tavsif.split("\n", 1)[0].strip()
    if "sub_confirmation" not in birinchi:
        muammo.append("tavsifning BIRINCHI qatorida obuna havolasi yo'q")
    if len(v.get("tags") or []) < 4:
        muammo.append(f"teg kam ({len(v.get('tags') or [])} ta)")
    if v.get("is_short") and "#shorts" not in sarlavha.lower():
        muammo.append("Shorts sarlavhasida #Shorts yo'q")
    nasb = v.get("subscribersGained", 0) / max(1.0, v.get("views", 0)) * 1000
    o_rta = _median([x.get("subscribersGained", 0) / max(1.0, x.get("views", 0)) * 1000 for x in hamma])
    if v.get("views", 0) >= 200 and nasb < o_rta * 0.5:
        muammo.append(f"obunaga aylanishi past ({nasb:.1f} / 1000, kanal o'rtachasi {o_rta:.1f}) "
                      "- yakuniy sahna kuchsiz")
    return muammo


def _median(xs: list[float]) -> float:
    s = sorted(xs)
    n = len(s)
    return 0.0 if not n else (s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2)


async def _tuzat(v: dict[str, Any], muammo: list[str]) -> list[str]:
    """Chiqqan videoda DARHOL tuzatish mumkin bo'lganini tuzatadi."""
    from .integrations import youtube

    qilindi = []
    yangi_tavsif, yangi_teg = None, None
    if any("obuna havolasi" in m for m in muammo):
        havola = f"▶ New channel - subscribe for a new story every day: {P().sub_link}"
        eski = v.get("description", "")
        if P().sub_link not in eski.split("\n", 1)[0]:
            yangi_tavsif = havola + "\n\n" + re.sub(rf"^▶[^\n]*{re.escape(P().sub_link)}[^\n]*\n+", "",
                                                    eski, flags=re.M)
            qilindi.append("tavsif boshiga obuna havolasi")
    if any("teg kam" in m for m in muammo):
        asos = ["engineering", "documentary", "how things work", "failure analysis"] \
            if P().source_kind != "codebase" else ["claude code", "automation", "ai agent", "small business"]
        yangi_teg = list(dict.fromkeys((v.get("tags") or []) + asos))[:12]
        qilindi.append("teglar to'ldirildi")
    if yangi_tavsif is not None or yangi_teg is not None:
        try:
            await youtube.update_video(v["id"], description=yangi_tavsif, tags=yangi_teg)
        except Exception as exc:  # noqa: BLE001
            return [f"tuzatib bo'lmadi: {str(exc)[:70]}"]
    return qilindi


async def _saboqlar(hamma: list[dict[str, Any]], muammolar: dict[str, list[str]]) -> list[str]:
    from .yt_longform import _llm

    # Ikki kundan yosh video hali tarqalyapti - uning raqami saboq uchun yaroqsiz.
    chek = (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%Y-%m-%d")
    yetilgan = [x for x in hamma if x.get("published", "") <= chek and x.get("views", 0) > 0]
    if len(yetilgan) < 3:
        return []
    qator = [f"[{'SHORT' if x.get('is_short') else 'LONG'}] {x['title'][:56]} | {x['views']} views | "
             f"{float(x.get('averageViewPercentage') or 0):.0f}% watched | +{x.get('subscribersGained', 0)} subs"
             for x in sorted(yetilgan, key=lambda y: -y["views"])[:12]]
    nosoz = [f"{t}: {', '.join(m)}" for t, m in muammolar.items() if m][:8]
    raw = await _llm(SABOQ_RULES,
                     f"CHANNEL: {P().title} - {P().tagline}\n\nOUR VIDEOS:\n- " + "\n- ".join(qator)
                     + ("\n\nMECHANICAL PROBLEMS FOUND:\n- " + "\n- ".join(nosoz) if nosoz else ""), 0.4)
    m = re.search(r"\{.*\}", raw, re.S)
    try:
        res = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        return []
    saboq = [str(x).strip() for x in (res.get("lessons") or []) if str(x).strip()][:SABOQ_SONI]
    to_xta = [str(x).strip() for x in (res.get("stop") or []) if str(x).strip()][:2]
    if not saboq:
        return []
    matn = "\n".join(f"- {s}" for s in saboq)
    if to_xta:
        matn += "\n" + "\n".join(f"- STOP: {s}" for s in to_xta)
    f = _saboq_fayl()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(matn, encoding="utf-8")
    return saboq + [f"STOP: {s}" for s in to_xta]


async def run_once() -> str:
    """Kunlik: chiqqan videolarni tekshiradi, tuzatadi, saboq yozadi."""
    from . import sifat
    from .integrations import youtube

    if not sifat.yoqilganmi("review"):   # sifat bo'limi bu agentni ishdan bo'shatgan
        return "Ko'rikchi o'chirilgan (sifat nazorati)."
    st = _load()
    try:
        ch = await youtube.my_channel()
        vids = await youtube.recent_videos(ch["uploads"], 50)
    except Exception as exc:  # noqa: BLE001
        return f"Ko'rik: kanal ochilmadi ({str(exc)[:80]})"
    pub = [v for v in vids if v["privacy"] == "public"]
    if not pub:
        return "Ko'rik: hali ommaviy video yo'q."

    # statistika va to'liq ma'lumot (tavsif, teglar)
    try:
        from .yt_repack import _stats

        raqam = {x["id"]: x for x in await _stats()}
    except Exception:  # noqa: BLE001
        raqam = {}
    ids = [v["id"] for v in pub][:50]
    try:
        d = await youtube._get(f"{youtube.API}/videos", part="snippet,contentDetails", id=",".join(ids))
        qo_sh = {it["id"]: it for it in d.get("items") or []}
    except Exception:  # noqa: BLE001
        qo_sh = {}
    hamma = []
    for v in pub:
        sn = (qo_sh.get(v["id"]) or {}).get("snippet", {})
        dur = ((qo_sh.get(v["id"]) or {}).get("contentDetails") or {}).get("duration", "")
        hamma.append({**v, **raqam.get(v["id"], {}), "title": v["title"],
                      "description": sn.get("description", ""), "tags": sn.get("tags") or [],
                      "is_short": "M" not in dur.replace("PT", "").split("M")[0] or "#shorts" in v["title"].lower()})

    chek = (datetime.now(timezone.utc) - timedelta(days=YANGI_KUN)).strftime("%Y-%m-%d")
    yangi = [v for v in hamma if v.get("published", "") >= chek]
    muammolar, tuzatildi = {}, []
    for v in yangi:
        m = tekshir(v, hamma)
        muammolar[v["title"][:50]] = m
        kalit = v["id"]
        if m and st["fixed"].get(kalit) != sorted(m):
            natija = await _tuzat(v, m)
            if natija:
                st["fixed"][kalit] = sorted(m)
                _save(st)
                tuzatildi.append(f"{v['title'][:32]}: {', '.join(natija)}")
                _note(f"Ko'rik tuzatdi «{v['title'][:40]}»: {', '.join(natija)} (muammo: {', '.join(m)})")

    saboq = await _saboqlar(hamma, muammolar)
    nosoz = sum(1 for m in muammolar.values() if m)
    gap = [f"{len(yangi)} ta yangi video ko'rildi", f"{nosoz} tasida kamchilik"]
    if tuzatildi:
        gap.append(f"{len(tuzatildi)} tasi tuzatildi")
    if saboq:
        gap.append(f"{len(saboq)} ta saboq yozildi")
        _note("Ko'rik saboqlari: " + " | ".join(s[:70] for s in saboq[:3]))
    _save(st)
    return "Ko'rik: " + ", ".join(gap)
