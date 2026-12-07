"""YouTube o'sish dvigateli: strategiyani skill'ga yozadi, eng yaxshi videolardan o'rganadi, izohlar bilan
tomoshabinni uzun videoga olib o'tadi.

- Har 3 soatda: kanal statistikasi → «g'olib» videolar (eng ko'p ko'rilgan Shorts/uzun) → youtube\\growth.json va
  youtube-strateg skill'idagi «O'SISH STRATEGIYASI» bo'limi (ssenariy va reja yozuvchilar shu bo'limni o'qiydi).
- Yangi ochiq videoga bir marta kanal nomidan izoh: Shorts'da — to'liq (uzun) videoga havola, uzunda — savol
  (izohlar va javoblar algoritm uchun signal). Bir xil matn takrorlanmasin — bir nechta variant.
- Haftalik «o'sish kengashi» (Direktor + marketing) xulosasi ham shu bo'limga yoziladi.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import date, datetime
from typing import Any

from . import config

log = logging.getLogger("jarvis.yt_growth")
STATE = config.ROOT / "youtube" / "growth.json"
SKILL = config.WORKSPACE / ".claude" / "skills" / "youtube-strateg" / "SKILL.md"
DEADLINE = date(2027, 1, 31)   # 2027-02-01 dan yangi kanallar uchun talab 2 baravar oshadi
CHECK_EVERY = 3 * 3600

STRATEGY = """Maqsad (YouTube Partner Program): 1 000 obunachi + 4 000 soat uzun-video tomosha (12 oy) YOKI
1 000 obunachi + 10 mln Shorts ko'rish (90 kun). 2027-yil 1-fevraldan yangi kanallar uchun talab 2 baravar
oshadi (8 000 soat / 20 mln) — shuning uchun 2027-01-31 gacha ulgurish kerak.
Qoidalar (har ssenariy, sarlavha va rejada QO'LLA):
1. Shorts = obunachi dvigateli (kuniga 2 ta). G'olib Shorts formulasini takrorla (pastdagi ro'yxat: mavzu turi,
   sarlavha shakli, hook), lekin har gal yangi inshoot va yangi burchak — bir xil shablon «inauthentic/repetitive
   content» deb monetizatsiyadan chiqaradi.
2. Shorts oxirgi sahnasi: dars + "Full story is on the channel — subscribe for one engineering failure every day."
3. Uzun video = soat: 12-14 daqiqa; birinchi 30 soniyada eng dahshatli lahza + savol; har 2-3 daqiqada yangi ochiq
   savol (open loop); o'rtada qisqa obuna chaqiruvi; oxirida keyingi videoga ishora.
4. Packaging: sarlavha <= 60 belgi, aniq raqam yoki inson taqdiri ("The Phone Call That Killed 114 People");
   muqovada 2-3 katta so'z + bitta aniq tasvir. Yolg'on va'da yo'q.
5. Originallik: har videoda o'z tahlilimiz (nega aynan shunday bo'ldi, qaysi muhandislik qarori, qanday saboq),
   diagramma/xarita, tekshirilgan faktlar. AI ovoz mumkin — lekin "stok rasm + o'qib berish" emas, hikoya va tahlil.
6. Seriyalar: yaxshi ishlagan mavzu turini (ko'priklar, binolar, to'g'onlar) 2-3 marta davom ettir; pleylistlarga joyla.
7. Haftalik tahlil: CTR < 4% → sarlavha/muqova almashtir; o'rtacha ko'rish < 40% → hook va tempni kuchaytir;
   eng ko'p obunachi olib kelgan mavzuni seriya qil; 0 natijali turini to'xtat."""

COMMENT_SHORT_LINK = [
    "🎬 The full story (with the engineering details) is here: {url}\nWhat do you think was the real cause? 👇",
    "Want the whole investigation? Full documentary: {url}\nWhich failure should we cover next?",
    "This was just 50 seconds — the complete breakdown is here: {url} 🔧",
]
COMMENT_SHORT_CHANNEL = [
    "More engineering failure investigations on the channel — our latest full documentary: {url}",
    "If you like these stories, our full-length engineering documentaries go deeper — latest: {url} 🔧",
    "Which failure should we cover next? Full-length investigations are on the channel, latest: {url}",
]
COMMENT_SHORT = [
    "Which engineering failure should we cover next? Drop it below 👇",
    "Would you have spotted this flaw before it happened? 🤔",
    "A new engineering failure every day — which one shocked you most so far?",
]
COMMENT_LONG = [
    "Which detail surprised you the most? And which collapse should we investigate next? 👇",
    "Engineers in the comments — what would you have done differently? 🔧",
    "Thanks for watching! Tell us which disaster you want explained next.",
]


def _state_file():
    """Har kanalning O'Z o'sish fayli. Avval bitta umumiy fayl edi - shuning uchun MIRL ning Shorts
    yozuvchisi Beam ning muhandislik sarlavhalarini «bizning g'oliblarimiz» deb o'qirdi."""
    from . import yt_channels

    key = yt_channels.ACTIVE.get() or "beam"
    return STATE if key == "beam" else config.ROOT / "youtube" / f"growth-{key}.json"


def _skill_file():
    """Kanalning strategiya faylini qaytaradi; yo'q bo'lsa None (hamma kanalda ham bo'lishi shart emas)."""
    from . import yt_channels

    key = yt_channels.ACTIVE.get() or "beam"
    return SKILL if key == "beam" else None


def _load() -> dict[str, Any]:
    try:
        return json.loads(_state_file().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"commented": {}, "winners": {}, "council": "", "stats": {}}


def _save(s: dict[str, Any]) -> None:
    f = _state_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")


def is_short(v: dict[str, Any]) -> bool:
    return "#shorts" in (v.get("title") or "").lower()


def growth_block() -> str:
    """Ssenariy/sarlavha yozuvchilar uchun: bizning g'olib videolarimiz."""
    w = _load().get("winners") or {}

    def satr(x, old=""):
        tez = f", {x['tezlik']}/hour" if x.get("tezlik") is not None else ""
        return f"- {old}{x['title']} — {x['views']} views{tez}"

    rows = [satr(x) for x in (w.get("shorts") or [])[:4]]
    rows += [satr(x, "(long) ") for x in (w.get("long") or [])[:2]]
    if not rows:
        return ""
    return ("OUR BEST-PERFORMING VIDEOS, ranked by views PER HOUR since publishing (a new video with a high rate "
            "beats an old video with more total views — copy the fast one):\n" + "\n".join(rows)
            + "\nReplicate their topic type, title shape and hook — with a NEW structure and a NEW angle each time."
            + ("\n\n" + manba_bloki() if manba_bloki() else ""))


def write_skill_section() -> None:
    s = _load()
    st, w = s.get("stats") or {}, s.get("winners") or {}
    days = (DEADLINE - date.today()).days
    winners = "\n".join(f"- {x['title']} — {x['views']} ko'rish" for x in (w.get("shorts") or [])[:5]) or "- hali ma'lumot yo'q"
    block = ("<!-- GROWTH:START -->\n## 0.5 O'SISH STRATEGIYASI (Jarvis har 3 soatda yangilaydi — ssenariy, sarlavha va "
             f"rejada QO'LLA)\n_Yangilandi: {datetime.now():%Y-%m-%d %H:%M} · obunachi: {st.get('subs', '?')} · "
             f"muddatgacha {days} kun_\n\n{STRATEGY}\n\nG'olib videolarimiz (shu shaklni takrorla):\n{winners}\n"
             + (f"\nHaftalik o'sish kengashi xulosasi:\n{s['council'][:1800]}\n" if s.get("council") else "")
             + "<!-- GROWTH:END -->")
    skill = _skill_file()
    if skill is None:
        return
    try:
        text = skill.read_text(encoding="utf-8")
    except OSError:
        return
    if "<!-- GROWTH:START -->" in text:
        text = re.sub(r"<!-- GROWTH:START -->.*?<!-- GROWTH:END -->", lambda _m: block, text, flags=re.S)
    elif "<!-- HOOKS:END -->" in text:  # hook kutubxonasidan keyin — yozuvchilar skill boshini o'qiydi
        text = text.replace("<!-- HOOKS:END -->", "<!-- HOOKS:END -->\n\n" + block, 1)
    else:
        head, sep, body = text.partition("---\n")
        text = text + "\n\n" + block
    skill.write_text(text, encoding="utf-8")


def save_council(text: str) -> None:
    s = _load()
    s["council"] = (text or "").strip()
    s["council_at"] = datetime.now().isoformat(timespec="minutes")
    _save(s)
    write_skill_section()


async def _descriptions(ids: list[str]) -> dict[str, str]:
    from .integrations import youtube

    out: dict[str, str] = {}
    for i in range(0, len(ids), 50):
        data = await youtube._get(f"{youtube.API}/videos", part="snippet", id=",".join(ids[i:i + 50]))
        for v in data.get("items", []):
            out[v["id"]] = v["snippet"].get("description", "")
    return out


async def post_comment(video_id: str, text: str) -> None:
    from .integrations import youtube

    await youtube._send("POST", f"{youtube.API}/commentThreads", {"part": "snippet"},
                         {"snippet": {"videoId": video_id, "topLevelComment": {"snippet": {"textOriginal": text}}}})


_STOP = {"the", "that", "this", "with", "from", "why", "how", "what", "shorts", "into", "after", "about", "killed",
         "collapse", "collapsed", "failure", "disaster", "bridge", "building", "tower", "people", "one", "tiny", "change"}


def _words(t: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9']+", (t or "").lower()) if len(w) > 3 and w not in _STOP} |            set(re.findall(r"\d{3,4}", t or ""))


def _same_topic(short: dict[str, Any], longs: list[dict[str, Any]]) -> str:
    """Shorts bilan bir voqea haqidagi ochiq uzun video (sarlavhadagi nom/yil/raqam mos kelsa)."""
    ws = _words(short.get("title", ""))
    best = max(longs, key=lambda l: len(ws & _words(l.get("title", ""))), default=None)
    return best["url"] if best and len(ws & _words(best.get("title", ""))) >= 1 else ""


YETUK_SOAT = 20          # shundan yosh video baholanmaydi - hali ko'rish yig'ib ulgurmagan


async def _goliblar(yt_nazorat) -> dict[str, list[dict[str, Any]]]:
    """G'olib videolar - SOATIGA necha ko'rish olgani bo'yicha, umumiy ko'rish bo'yicha emas.

    Umumiy ko'rish bo'yicha saralansa eski videolar doim yuqorida turadi va yangi topilgan
    ishlaydigan shakl yozuvchiga hech qachon yetib bormaydi. Soatiga ko'rish - adolatli o'lchov.
    """
    from datetime import timezone

    vids = [v for v in await yt_nazorat.videolar() if v["privacy"] == "public"]
    hozir = datetime.now(timezone.utc)
    rows = []
    for v in vids:
        t = yt_nazorat._vaqt(v["published"])
        soat = (hozir - t).total_seconds() / 3600 if t else 0
        if soat < YETUK_SOAT:
            continue
        rows.append({"title": v["title"], "views": v["views"], "uzun": v["uzun"],
                     "tezlik": round(v["views"] / soat, 1)})
    return {"shorts": sorted([r for r in rows if not r["uzun"]], key=lambda x: -x["tezlik"])[:6],
            "long": sorted([r for r in rows if r["uzun"]], key=lambda x: -x["tezlik"])[:4]}


MANBA_NOM = {"SHORTS": "the Shorts feed", "YT_SEARCH": "YouTube search", "BROWSE_FEATURES": "the home feed",
             "RELATED_VIDEO": "suggested next to other videos", "YT_CHANNEL": "the channel page",
             "SUBSCRIBER": "the subscriptions feed", "PLAYLIST": "playlists", "EXT_URL": "links outside YouTube",
             "NOTIFICATION": "notifications", "YT_OTHER_PAGE": "other YouTube pages"}


async def _manbalar() -> list[list[Any]]:
    """Ko'rish ASLIDA qayerdan kelyapti. Yozuvchi buni bilmasa, hech qachon ko'rilmaydigan
    joy uchun yozadi - masalan qidiruv uchun sarlavha qiladi, qidiruv esa 1% ni beradi."""
    from datetime import timedelta, timezone

    from .integrations import youtube

    end = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
    start = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%d")
    try:
        d = await youtube._get(youtube.ANALYTICS, ids="channel==MINE", startDate=start, endDate=end,
                               dimensions="insightTrafficSourceType", sort="-views", metrics="views")
    except Exception as exc:  # noqa: BLE001
        log.info("Trafik manbasi olinmadi: %s", exc)
        return []
    return [[r[0], int(r[1])] for r in (d.get("rows") or [])]


def manba_bloki() -> str:
    rows = _load().get("manbalar") or []
    jami = sum(r[1] for r in rows)
    if not jami:
        return ""
    qism = "; ".join(f"{MANBA_NOM.get(r[0], r[0])} {r[1] * 100 // jami}%" for r in rows[:4])
    return ("WHERE THIS CHANNEL'S VIEWS ACTUALLY COME FROM (last 30 days): " + qism
            + ".\nWrite for the place that actually delivers views. If the Shorts feed is where the audience is, "
            "the first second and the on-screen hook decide everything, and a search-optimised title is wasted.")


async def run_once() -> str:
    from .integrations import youtube

    if not youtube.connected():
        return "YouTube ulanmagan."
    from . import yt_nazorat

    ch = await youtube.my_channel()
    vids = await youtube.recent_videos(ch.get("uploads", ""), 50)
    s = _load()
    public = [v for v in vids if v.get("privacy") == "public"]
    s["stats"] = {"subs": ch.get("subscribers"), "views": ch.get("views"), "videos": len(vids), "at": datetime.now().isoformat(timespec="minutes")}
    s["winners"] = await _goliblar(yt_nazorat)
    s["manbalar"] = await _manbalar()
    # yangi ochiq videolarga bir martalik izoh (Shorts → uzun videoga ko'prik)
    from . import settings

    # izoh — ommaviy post: faqat egasi yoqqan bo'lsa (integrations.youtube.auto_comments)
    allowed = bool((settings.get("integrations", "youtube") or {}).get("auto_comments"))
    new = [v for v in public if v["id"] not in s["commented"]][:6] if allowed else []
    done = []
    if new:
        desc = await _descriptions([v["id"] for v in new])
        longs = [v for v in public if not is_short(v)]
        for v in new:
            n = sum(map(ord, v["id"]))  # har videoga boshqa variant
            if is_short(v):
                m = re.search(r"(?:youtu\.be/|watch\?v=)([\w-]{11})", desc.get(v["id"], ""))
                same = m.group(1) if m and m.group(1) != v["id"] else _same_topic(v, longs)
                if same:   # aynan shu voqea haqidagi to'liq video
                    text = COMMENT_SHORT_LINK[n % 3].format(url=same if same.startswith("http") else f"https://youtu.be/{same}")
                elif longs:  # boshqa mavzu — rostini aytamiz: kanalning so'nggi to'liq videosi
                    text = COMMENT_SHORT_CHANNEL[n % 3].format(url=longs[0]["url"])
                else:
                    text = COMMENT_SHORT[n % 3]
            else:
                text = COMMENT_LONG[n % 3]
            try:
                await post_comment(v["id"], text)
                s["commented"][v["id"]] = datetime.now().isoformat(timespec="minutes")
                done.append(v["title"][:50])
            except Exception as exc:  # noqa: BLE001
                log.warning("Izoh yozilmadi %s: %s", v["id"], exc)
                if "disabled" in str(exc).lower() or "403" in str(exc):
                    s["commented"][v["id"]] = "skip"
    _save(s)
    write_skill_section()
    return (f"Obunachi {ch.get('subscribers')}, ochiq video {len(public)}. "
            + (f"Izoh yozildi: {', '.join(done)}" if done else "Yangi izoh kerak emas."))


async def loop() -> None:
    """Har ulangan kanal ALOHIDA aylanadi. Avval faqat standart kanal (Beam) tekshirilardi,
    shuning uchun MIRL hech qachon ko'prik izohini olmagan va o'z g'oliblarini bilmagan."""
    from . import yt_autopilot, yt_channels
    from .integrations import youtube

    await asyncio.sleep(300)
    while True:
        if yt_autopilot.enabled():
            for c in yt_channels.enabled():
                try:
                    with yt_autopilot.use_channel(c.key), youtube.use_role(c.role):
                        log.info("O'sish [%s]: %s", c.title, await run_once())
                except Exception:  # noqa: BLE001
                    log.warning("O'sish tsikli xatosi (%s)", c.title, exc_info=True)
        await asyncio.sleep(CHECK_EVERY)
