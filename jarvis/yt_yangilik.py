"""Yangilik kuzatuvchi: dunyoda inshoot qulasa — o'sha kuni Shorts chiqaradi.

Nega kerak. Ko'prik yoki bino qulagan kuni minglab odam aynan shuni qidiradi. Yangi kanalga
tomoshabin keladigan eng tez yo'l — shu to'lqinga vaqtida chiqish. Kunlik reja esa 2-3 kun
oldinga yozilgan, shuning uchun yangilikka alohida «tez yo'lak» kerak.

Manba — Google News tasmasi (bepul, kalitsiz, YouTube kvotasini ishlatmaydi).

HALOLLIK — bu agentning asosiy cheklovi. Yangi voqeaning sababi va qurbonlar soni birinchi
kunlarda noaniq bo'ladi, kanal qoidasi esa «tasdiqlanmagan fakt videoga kirmaydi». Shuning uchun:
1. Voqea haqida Wikipedia maqolasi allaqachon bor va yetarli bo'lsa — Shorts o'sha maqoladan yoziladi.
2. Bo'lmasa — Shorts shunga O'XSHASH, to'liq hujjatlangan ESKI falokat haqida yoziladi; yangi
   voqea faqat bir gap bilan, sarlavhalarda yozilgan darajada tilga olinadi (sababsiz, raqamsiz).
Ikkala holda ham ssenariy odatdagi fakt tekshiruvidan o'tadi.

Cheklovlar: kuniga ko'pi bilan 1 ta yangilik Shorts; voqeani kamida MIN_MANBA ta alohida nashr
yozgan bo'lishi kerak; urush zarbasi, avtohalokat va rejali buzish — muhandislik xatosi emas, olinmaydi.
Bu Shorts kunlik 3 tasiga QO'SHIMCHA chiqadi, ularning o'rnini olmaydi.
Holat: data/youtube-yangilik-<kanal>.json.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import httpx
from defusedxml import ElementTree as ET   # tashqi tasmani o'qiymiz — oddiy XML o'quvchi hujumga ochiq

from . import config

log = logging.getLogger("jarvis.yt_yangilik")

RSS = "https://news.google.com/rss/search"
TEKSHIRUV_ORALIGI = 2 * 3600   # har 2 soatda
SOAT = 48                      # shundan eski xabar — yangilik emas
MIN_MANBA = 5                  # voqeani kamida shuncha alohida nashr yozgan bo'lsin
KUNIGA = 1                     # kuniga ko'pi bilan shuncha yangilik Shorts
URINISH = 3                    # bitta voqea uchun ssenariy yozishga urinishlar

# Faqat falokat mavzusidagi kanal uchun. Boshqa kanalda (My Automation Channel) «qulash» yangiligi yo'q.
SO_ROVLAR: dict[str, list[str]] = {
    "beam": ["bridge collapse", "building collapse", "dam failure", "dam collapse", "tunnel collapse",
             "crane collapse", "roof collapse", "stadium collapse", "structural failure"],
}
# Muhandislik xatosi EMAS: urush, hujum, transport halokati, rejali buzish, film.
BEGONA = re.compile(
    r"missile|drone|airstrike|\bstrikes?\b|\bwar\b|attack|bomb|shelling|troops|ukrain|russia|crimea|gaza|"
    r"israel|iran|\bcrash|collision|truck hits|ship hits|shooting|protest|election|stock|market|prices|"
    r"anniversary|years ago|remember|demolition|demolished|implosion|final destination|movie|film\b|"
    r"lawsuit|trial|sentenced|settlement|no structural danger|inspection|repairs? (begin|start)", re.I)
TUR_SO_Z = {
    "bridge": r"bridge|viaduct|overpass|footbridge",
    "dam": r"\bdam\b|reservoir|levee|flood",
    "building": r"building|tower|store|hotel|apartment|center|centre|mall|condo|hall|point",
    "tunnel": r"tunnel|\bdig\b|subway|metro",
    "roof": r"roof|arena|stadium|civic",
    "stadium": r"stadium|arena|roof",
    "crane": r"crane|construction",
}

KLASTER = """You are given news headlines from the last 48 hours that all contain one PLACE WORD.
Decide whether they report ONE real structural failure: a bridge, building, dam, tunnel, roof, stadium, crane
or similar built structure that collapsed or failed in the last few days at that place.
It is NOT one if it is: war damage, a vehicle or ship crash, planned demolition, a sports result, politics,
a court case, an anniversary or article about an old event, or if the place word is not really a place.
Return ONLY JSON:
{"real": true|false,
 "what": "<one neutral sentence: what collapsed and where - only what the headlines state, no cause, no numbers>",
 "structure": "bridge|building|dam|tunnel|roof|stadium|crane|other"}"""
QULASH = re.compile(r"collaps|caves? in|gives way|falls? (down|apart)|fell down|crumbl|buckl|\bfail(s|ed|ure)?\b", re.I)
# Bosh harf bilan yozilgan, lekin joy nomi bo'lmagan so'zlar.
UMUMIY = {
    "bridge", "building", "collapse", "collapses", "collapsed", "tunnel", "crane", "roof", "stadium", "tower",
    "after", "before", "killed", "dead", "deadly", "injured", "workers", "worker", "people", "victims", "victim",
    "city", "county", "state", "police", "fire", "firefighters", "officials", "report", "records", "video",
    "watch", "news", "breaking", "update", "live", "what", "when", "where", "this", "that", "with", "from",
    "into", "over", "under", "near", "construction", "under-construction", "highway", "river", "road", "street",
    "school", "house", "home", "hotel", "hospital", "church", "mall", "apartment", "structural", "failure",
    "eight", "seven", "nine", "four", "five", "three", "several", "many", "least", "more", "than", "says",
    "said", "calls", "prompts", "show", "shows", "family", "families", "community", "safety", "rescue",
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "january", "february",
    "march", "april", "june", "july", "august", "september", "october", "november", "december", "north",
    "south", "east", "west", "national", "international", "world", "group", "work", "heartbroken", "damning",
}


def _holat_fayli():
    from .yt_autopilot import P

    return config.DATA / f"youtube-yangilik-{P().key}.json"


def _yukla() -> dict[str, Any]:
    try:
        return json.loads(_holat_fayli().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"ko_rilgan": {}, "kun": "", "soni": 0, "xesh": "", "oxirgi": ""}


def _saqla(st: dict[str, Any]) -> None:
    f = _holat_fayli()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")


async def sarlavhalar(so_rovlar: list[str]) -> list[dict[str, Any]]:
    """Oxirgi SOAT soat ichidagi xabar sarlavhalari (nashr nomi va vaqti bilan), begonalarisiz."""
    chegara = datetime.now(timezone.utc) - timedelta(hours=SOAT)
    ko_rilgan: set[str] = set()
    out: list[dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=25, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"}) as c:
        for s in so_rovlar:
            try:
                r = await c.get(RSS, params={"q": f"{s} when:2d", "hl": "en-US", "gl": "US", "ceid": "US:en"})
                r.raise_for_status()
                root = ET.fromstring(r.text)
            except Exception as exc:  # noqa: BLE001 — bitta so'rov chiqmasa qolganlari davom etadi
                log.debug("Yangilik tasmasi olinmadi (%s): %s", s, exc)
                continue
            for it in root.findall(".//item"):
                manba = (it.findtext("source") or "").strip()
                nom = re.sub(r"\s+-\s+[^-]+$", "", (it.findtext("title") or "").strip())
                try:
                    vaqt = parsedate_to_datetime(it.findtext("pubDate") or "")
                except (TypeError, ValueError):
                    continue
                kalit = nom.lower()[:80]
                if not nom or not manba or vaqt < chegara or kalit in ko_rilgan or BEGONA.search(nom):
                    continue
                ko_rilgan.add(kalit)
                out.append({"nom": nom, "manba": manba, "vaqt": vaqt.strftime("%Y-%m-%d %H:%M")})
            await asyncio.sleep(0.3)
    return out


def joylar(sarl: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Qaysi JOY nomi nechta alohida nashrning qulash haqidagi sarlavhasida uchraydi. Sof sanoq.

    Voqeani topish modelga emas, shu sanoqqa tayanadi: sinovda zaxira model bir xil sarlavhalardan
    bir gal voqeani topdi, ikkinchi gal topmadi. Sanoq esa har doim bir xil natija beradi."""
    nashrlar: dict[str, set[str]] = {}
    qatorlar: dict[str, list[dict[str, Any]]] = {}
    for s in sarl:
        if not QULASH.search(s["nom"]):
            continue
        for so_z in set(re.findall(r"\b[A-Z][a-z]{3,}\b", s["nom"])):
            if so_z.lower() in UMUMIY:
                continue
            nashrlar.setdefault(so_z, set()).add(s["manba"])
            qatorlar.setdefault(so_z, []).append(s)
    out = [{"qayer": j, "nashr": len(n), "sarlavhalar": qatorlar[j]} for j, n in nashrlar.items()
           if len(n) >= MIN_MANBA]
    out.sort(key=lambda x: -x["nashr"])
    # bitta voqeaning ikki so'zi («Brooklyn», «Flatbush») ikki voqea bo'lib ketmasin
    tanlangan: list[dict[str, Any]] = []
    for j in out:
        nomlar = {s["nom"] for s in j["sarlavhalar"]}
        if any(len(nomlar & {s["nom"] for s in t["sarlavhalar"]}) >= len(nomlar) * 0.5 for t in tanlangan):
            continue
        tanlangan.append(j)
    return tanlangan[:3]


async def voqealar(sarl: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
    """Sarlavhalardan haqiqiy voqealarni ajratadi.

    1) Kod joylarni sanaydi (MIN_MANBA ta alohida nashr). 2) Model har joy uchun faqat bitta savolga
    javob beradi: bu haqiqiy inshoot qulashimi va nima quladi. Model javob bermasa None qaytadi —
    chaqiruvchi buni «voqea yo'q» deb emas, «keyinroq qayta so'ra» deb tushunadi."""
    from .yt_longform import _llm

    out: list[dict[str, Any]] = []
    for j in joylar(sarl):
        matn = "\n".join(f"- [{s['manba']}] {s['nom']}" for s in j["sarlavhalar"][:14])
        hukm = None
        for _ in range(2):
            raw = await _llm(KLASTER, f"PLACE WORD: {j['qayer']}\nHEADLINES:\n{matn}", 0.0)
            m = re.search(r"\{.*\}", raw, re.S)
            try:
                hukm = json.loads(m.group(0)) if m else None
            except json.JSONDecodeError:
                hukm = None
            if isinstance(hukm, dict) and "real" in hukm:
                break
            hukm = None
        if hukm is None:
            return None
        if not hukm.get("real") or not str(hukm.get("what") or "").strip():
            continue
        out.append({"nima": str(hukm["what"]).strip()[:240], "qayer": j["qayer"],
                    "tur": str(hukm.get("structure") or "other").lower(), "nashr": j["nashr"],
                    "sarlavhalar": j["sarlavhalar"][:5]})
    return out


async def _wiki_maqola(v: dict[str, Any]) -> str:
    """Voqeaning o'zi haqida Wikipedia maqolasi bormi (yetarli hajmda va shu yilgi)."""
    from .yt_longform import wiki_get, wiki_text

    yil = f"{datetime.now():%Y}"
    try:
        data = await wiki_get({"action": "query", "format": "json", "list": "search", "srlimit": 5,
                               "srsearch": f"{yil} {v['qayer']} {v['tur']} collapse"})
    except Exception:  # noqa: BLE001
        return ""
    for r in (data.get("query") or {}).get("search") or []:
        nom = r.get("title") or ""
        if v["qayer"].lower() not in nom.lower() or yil not in nom:
            continue
        if len((await wiki_text(nom)).split()) >= 400:
            return nom
    return ""


TANLASH = """A structure failed in the news: "{nima}"
From the numbered list of documented past failures pick the ONE most similar: the same kind of structure AND
it really collapsed or failed in a comparable way (a tower that only tilted is NOT similar to a collapse).
If none is genuinely comparable answer 0. Return ONLY JSON: {{"pick": <number>}}"""


async def _o_xshash_mavzu(tur: str, nima: str) -> dict[str, Any] | None:
    """Navbatdan shu turdagi inshoot haqidagi, hali Shorts qilinmagan eng yaxshi mavzu.

    Manbasi yetarli bo'lgani olinadi: sinovda eng yuqori balli mavzuning maqolasi 269 so'z chiqdi
    va yozuvchi uni jimgina rad etdi."""
    from .yt_autopilot import P, load_bank
    from .yt_longform import _llm, _load, wiki_text

    from .yt_autopilot import load_state

    done = load_state()["done"]
    hozir = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    from .yt_shorts_writer import bankdagi

    bank = load_bank()["shorts"]

    def holat(wiki: str) -> tuple[str, dict[str, Any] | None]:
        """Shu voqea haqidagi Shorts qayerda: yoq | kutmoqda (bankda, yuklanmagan) |
        rejada (yuklangan, hali chiqmagan) | chiqqan."""
        short = bankdagi(wiki, bank)
        if not short:
            return "yoq", None
        d = done.get(short["id"])
        if not d:
            return "kutmoqda", short
        return ("rejada" if str(d.get("publish_at") or "") > hozir and d.get("id") else "chiqqan"), short

    naqsh = re.compile(TUR_SO_Z.get(tur, r"."), re.I)
    mos = [t for t in _load(P().queue, []) if t.get("wiki") and t.get("status") not in ("rejected", "duplicate")]
    # avval shu turdagi inshootlar, keyin ball bo'yicha
    mos.sort(key=lambda t: (not naqsh.search(f"{t['wiki']} {t.get('topic', '')}"), -int(t.get("score") or 0)))
    yetarli = []
    for t in mos[:16]:
        h, short = holat(t["wiki"])
        if h == "chiqqan":
            continue                  # bu voqea haqida Shorts allaqachon chiqqan — takrorlanmaydi
        try:
            # tayyor Shorts bor bo'lsa manba hajmi muhim emas; yangidan yoziladigan bo'lsa — yetarli bo'lsin
            if h != "yoq" or len((await wiki_text(t["wiki"])).split()) >= 500:
                yetarli.append({**t, "_holat": h, "_short": short})
        except Exception:  # noqa: BLE001 — Wikipedia javob bermasa keyingi mavzu
            continue
    if not yetarli:
        return None
    # Qaysi biri haqiqatan o'xshash — model tanlaydi. Sinovda so'z bo'yicha tanlov «bino quladi»
    # yangiligiga cho'kayotgan (qulamagan) minorani bergan edi.
    try:
        raw = await _llm(TANLASH.format(nima=nima),
                         "\n".join(f"{i}. {t['wiki']} - {t.get('topic', '')}" for i, t in enumerate(yetarli, 1)), 0.0)
        m = re.search(r"\{.*\}", raw, re.S)
        n = int(json.loads(m.group(0)).get("pick") or 0) if m else None
    except Exception:  # noqa: BLE001
        n = None
    if n is None:
        # Model javob bermadi (bepul modellar band bo'lishi mumkin). Zaxira qoida: shu turdagi inshoot
        # VA nomida qulash so'zi bor birinchi mavzu. «0» — modelning aniq javobi, u hurmat qilinadi.
        return next((t for t in yetarli if naqsh.search(f"{t['wiki']} {t.get('topic', '')}")
                     and re.search(r"collaps|disaster|failure|flood", f"{t['wiki']} {t.get('topic', '')}", re.I)), None)
    return yetarli[n - 1] if 0 < n <= len(yetarli) else None


async def _mavzu(v: dict[str, Any]) -> dict[str, Any] | None:
    kontekst = (f"NEWS CONTEXT - reported by {v['nashr']} news outlets in the last two days:\n"
                + "\n".join(f"- {s['manba']} ({s['vaqt']} UTC): {s['nom']}" for s in v["sarlavhalar"]))
    wiki = await _wiki_maqola(v)
    if wiki:
        return {"topic": v["nima"], "wiki": wiki, "news": kontekst, "yangilik": "voqeaning o'zi",
                "angle": "IN THE NEWS RIGHT NOW. Tell what is known from SOURCE. State no cause that SOURCE "
                         "does not state; say plainly that the investigation is not finished."}
    eski = await _o_xshash_mavzu(v["tur"], v["nima"])
    if not eski:
        return None
    return {**eski, "news": kontekst, "yangilik": "o'xshash eski voqea",
            "angle": f"TIMELY. Open with ONE sentence: {v['nima']} State only that, exactly as the NEWS CONTEXT "
                     "headlines do - no cause, no casualty figure, no blame. The second sentence only introduces "
                     f"the documented story ({eski['wiki']}) by its place and year taken from SOURCE - do NOT claim "
                     "the two events share a cause and do not say 'it has happened before'. Then tell that "
                     "documented story and why it failed. Total narration 105-130 words. "
                     + str(eski.get("angle") or "")}


async def run_once(majbur: bool = False) -> str:
    """Yangiliklarni ko'radi; katta voqea bo'lsa — Shorts yozib, darhol chiqaradi."""
    from . import sifat, yt_autopilot, yt_shorts_writer
    from .integrations import youtube

    kalit = yt_autopilot.P().key
    if kalit not in SO_ROVLAR:
        return "Yangilik kuzatuvi bu kanal uchun emas."
    if not sifat.yoqilganmi("yangilik"):
        return "Yangilik agenti o'chirilgan."
    st = _yukla()
    bugun = f"{datetime.now():%Y-%m-%d}"
    if st.get("kun") != bugun:
        st["kun"], st["soni"] = bugun, 0
    sarl = await sarlavhalar(SO_ROVLAR[kalit])
    st["oxirgi"] = f"{datetime.now():%Y-%m-%d %H:%M} — {len(sarl)} sarlavha"
    if len(sarl) < MIN_MANBA:
        _saqla(st)
        return f"Yangilik: tinch ({len(sarl)} sarlavha)."
    xesh = hashlib.md5("|".join(sorted(s["nom"] for s in sarl)).encode()).hexdigest()
    if xesh == st.get("xesh") and not majbur:   # sarlavhalar o'zgarmagan — modelni qayta bezovta qilmaymiz
        _saqla(st)
        return "Yangilik: o'zgarish yo'q."
    topilgan = await voqealar(sarl)
    if topilgan is None:        # model javob bermadi — xesh yozilmaydi, keyingi tekshiruvda qayta so'raladi
        _saqla(st)
        return "Yangilik: model javob bermadi, keyingi tekshiruvda qayta ko'riladi."
    st["xesh"] = xesh
    yangi = [v for v in topilgan
             if int((st["ko_rilgan"].get(f"{v['qayer']}|{v['tur']}".lower()) or {}).get("urinish", 0)) < URINISH
             and not (st["ko_rilgan"].get(f"{v['qayer']}|{v['tur']}".lower()) or {}).get("video")]
    if not yangi:
        _saqla(st)
        return f"Yangilik: {len(sarl)} sarlavha, katta yangi voqea yo'q."
    v = yangi[0]
    vk = f"{v['qayer']}|{v['tur']}".lower()
    yozuv = st["ko_rilgan"].setdefault(vk, {"nima": v["nima"], "nashr": v["nashr"], "sana": bugun, "urinish": 0})
    if st["soni"] >= KUNIGA:
        _saqla(st)
        return f"Yangilik: «{v['nima']}» topildi, lekin bugungi yangilik Shorts allaqachon chiqqan."
    if not youtube.connected():
        _saqla(st)
        return "Yangilik: YouTube ulanmagan."
    yozuv["urinish"] += 1
    _saqla(st)
    mavzu = await _mavzu(v)
    if not mavzu:
        return f"Yangilik: «{v['nima']}» — yozish uchun hujjatlangan manba topilmadi, o'tkazib yuborildi."
    holat, tayyor = mavzu.pop("_holat", "yoq"), mavzu.pop("_short", None)
    hozir = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if holat == "rejada" and tayyor:
        # Shu voqea haqidagi Shorts allaqachon yuklangan va keyingi kunlarga rejalangan — uni BUGUNGA suramiz.
        # Yangi video yasalmaydi; bo'shagan o'rinni avtopilot keyingi tekshiruvda o'zi to'ldiradi.
        async with yt_autopilot._lock:
            state = yt_autopilot.load_state()
            d = state["done"][tayyor["id"]]
            await youtube.publish_now(d["id"])
            d.update(publish_at=hozir, privacy="public", yangilik=True)
            yt_autopilot._save_state(state)
        short, res, asos = tayyor, {"id": d["id"], "url": d.get("url") or f"https://youtu.be/{d['id']}"}, \
            "tayyor Shorts oldinga surildi"
    else:
        bank = yt_autopilot.load_bank()
        short = None
        for _ in range(2):      # fakt tekshiruvi qattiq: odatdagi Shorts ham taxminan yarmida qayta yoziladi
            short = await yt_shorts_writer.write_short(mavzu, {s["id"] for s in bank["shorts"]})
            if short:
                break
        asos = mavzu["yangilik"]
        if not short and holat == "kutmoqda" and tayyor:
            short, asos = tayyor, "tayyor Shorts navbatsiz chiqarildi"   # yangilik gapisiz, lekin mavzusi aynan shu
        if not short:
            return f"Yangilik: «{v['nima']}» — ssenariy tekshiruvdan o'tmadi (urinish {yozuv['urinish']}/{URINISH})."
        async with yt_autopilot._lock:      # odatdagi Shorts yuklash bilan to'qnashmasin
            bank = yt_autopilot.load_bank()
            if short is not tayyor:
                short["yangilik"] = mavzu["yangilik"]
                if holat == "kutmoqda" and tayyor:   # o'sha voqeaning eski ssenariysi — ikki marta chiqmasin
                    bank["shorts"] = [s for s in bank["shorts"] if s["id"] != tayyor["id"]]
                bank["shorts"].append(short)
                yt_autopilot.P().bank.write_text(json.dumps(bank, ensure_ascii=False, indent=2), encoding="utf-8")
            res = await yt_autopilot.publish_one(short, bank, None)     # None = darhol, ochiq
            state = yt_autopilot.load_state()
            state["done"][short["id"]] = {**res, "publish_at": hozir, "yangilik": True}
            yt_autopilot._save_state(state)
    st = _yukla()
    st["kun"], st["soni"] = bugun, int(st.get("soni") or 0) + 1
    st["ko_rilgan"].setdefault(vk, yozuv).update(video=res["id"], sarlavha=short["title"], tur=asos)
    _saqla(st)
    yt_autopilot._note(f"Yangilik Shorts: {res['url']} — {v['nima']} ({v['nashr']} nashr, {asos})")
    xabar = (f"📰 Yangilik Shorts chiqdi ({yt_autopilot.P().title})\n{short['title']}\n{res['url']}\n\n"
             f"Sabab: {v['nima']} — {v['nashr']} ta nashr yozgan.\nAsos: {asos}.")
    try:
        from .integrations import telegram

        await telegram.notify_owner(xabar)
    except Exception:  # noqa: BLE001 — xabar yetmasa ham video chiqqan
        pass
    return f"Yangilik Shorts chiqdi: {short['title']} → {res['url']}"


def holat_matni() -> str:
    st = _yukla()
    qator = [f"- {k}: {d.get('nima', '')[:90]} ({d.get('nashr')} nashr, {d.get('sana')})"
             + (f" → https://youtu.be/{d['video']}" if d.get("video") else " — video chiqmadi")
             for k, d in list(st.get("ko_rilgan", {}).items())[-6:]]
    return (f"Yangilik kuzatuvi: oxirgi tekshiruv {st.get('oxirgi') or 'hali bolmagan'}; bugun {st.get('soni', 0)} ta "
            f"Shorts.\n" + ("\n".join(qator) if qator else "Hali katta voqea uchramagan."))


async def loop() -> None:
    from . import yt_autopilot, yt_channels
    from .integrations import youtube

    await asyncio.sleep(600)
    while True:
        if yt_autopilot.enabled():
            for c in yt_channels.enabled():
                if c.key not in SO_ROVLAR:
                    continue
                try:
                    with yt_autopilot.use_channel(c.key), youtube.use_role(c.role):
                        log.info("Yangilik [%s]: %s", c.title, await run_once())
                except Exception:  # noqa: BLE001
                    log.warning("Yangilik tsikli xatosi (%s)", c.title, exc_info=True)
        await asyncio.sleep(TEKSHIRUV_ORALIGI)
