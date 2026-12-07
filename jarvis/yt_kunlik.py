"""Kunlik analitika (18:00) va kechki qo'ng'iroq (22:00).

Egasining talabi (2026-11-24): «YouTube analitikasida Obzor, Kontent, Auditoriyani tekshirib chiqsin va
o'zi unga qarab yaxshilasin — har kuni 18:00 da. 22:00 da Telegramdan menga telefon qilib, hammasi
bo'yicha xabar bersin».

18:00 — har kanal uchun YouTube Analytics o'qiladi (model ishlatilmaydi, faqat o'lchov):
  Obzor      — oxirgi 7 kun va undan oldingi 7 kun: ko'rish, tomosha soati, obunachi, o'rtacha ko'rilgan %.
  Kontent    — eng yaxshi va eng zaif videolar, Shorts va uzun video ulushi.
  Auditoriya — mamlakat, yosh/jins, qurilma, ko'rish qayerdan kelyapti, obunachilar ulushi.
Raqamlardan qat'iy qoidalar bilan QARORLAR chiqariladi va `tahlil_bloki()` orqali ikkala yozuvchiga
(Shorts va uzun video) beriladi — keyingi ssenariylar shunga qarab yoziladi. Jarvis o'zi yaxshilaydigan
yo'l shu: yozuvchi, sarlavha va mavzu tanlash har kuni yangi raqamga moslashadi.

22:00 — ikkala kanal bo'yicha qisqa o'zbekcha hisobot tuzilib, `tg_caller.report` orqali egasiga
qo'ng'iroq qilinadi (ko'tarilmasa — matn bo'lib Telegramga boradi).

Halol cheklov: YouTube Analytics raqamlari 2-3 kun kechikib keladi — hisobotda shunday aytiladi.
Holat: data/youtube-kunlik-<kanal>.json.
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import date, datetime, timedelta
from typing import Any

from . import config, yt_channels
from .yt_autopilot import P, _note, enabled, use_channel

log = logging.getLogger(__name__)

TAHLIL_SOAT = 18
QONGIROQ_SOAT = 22
KUN = 7                 # oyna: oxirgi 7 kun, solishtirish — undan oldingi 7 kun
SAQLASH = 14            # nechta kunlik tahlil saqlanadi
HOZIR = config.DATA / "yt_kunlik_hozir.txt"   # sinov yoki egasi «hozir ayt» desa


def _fayl(key: str = ""):
    return config.DATA / f"youtube-kunlik-{key or P().key}.json"


def _yukla(key: str = "") -> dict[str, Any]:
    try:
        return json.loads(_fayl(key).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _saqla(st: dict[str, Any]) -> None:
    _fayl().write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


async def _q(boshi: date, oxiri: date, **k: Any) -> list[dict[str, Any]]:
    """Analytics so'rovi -> qatorlar lug'at ko'rinishida. Xato bo'lsa — bo'sh ro'yxat."""
    from .integrations import youtube

    try:
        r = await youtube._get(youtube.ANALYTICS, ids="channel==MINE", startDate=str(boshi),
                               endDate=str(oxiri), **k)
    except Exception as exc:  # noqa: BLE001
        log.info("Analytics so'rovi bo'lmadi (%s): %s", k.get("dimensions"), exc)
        return []
    nom = [h["name"] for h in r.get("columnHeaders", [])]
    return [dict(zip(nom, row)) for row in r.get("rows", []) or []]


def _jam(rows: list[dict[str, Any]]) -> dict[str, float]:
    v = sum(r.get("views", 0) for r in rows)
    m = sum(r.get("estimatedMinutesWatched", 0) for r in rows)
    pct = sum(r.get("averageViewPercentage", 0) * r.get("views", 0) for r in rows) / v if v else 0.0
    return {"korish": v, "soat": round(m / 60, 1), "obunachi": sum(r.get("subscribersGained", 0) for r in rows)
            - sum(r.get("subscribersLost", 0) for r in rows), "foiz": round(pct, 1),
            "layk": sum(r.get("likes", 0) for r in rows), "izoh": sum(r.get("comments", 0) for r in rows)}


def _ulush(rows: list[dict[str, Any]], kalit: str, metr: str = "views", n: int = 5) -> list[list[Any]]:
    jami = sum(r.get(metr, 0) for r in rows) or 1
    rows = sorted(rows, key=lambda r: -r.get(metr, 0))[:n]
    return [[r[kalit], round(100 * r.get(metr, 0) / jami)] for r in rows if r.get(metr, 0) > 0]


async def tahlil() -> dict[str, Any]:
    """Hozirgi kanal uchun bitta to'liq tahlil (Obzor + Kontent + Auditoriya + qarorlar)."""
    from . import yt_nazorat

    bugun = date.today()
    b1 = bugun - timedelta(days=KUN)
    b0 = b1 - timedelta(days=KUN)
    kunlik = "views,estimatedMinutesWatched,averageViewPercentage,subscribersGained,subscribersLost,likes,comments"
    hozir, oldin = await asyncio.gather(_q(b1, bugun, dimensions="day", metrics=kunlik),
                                        _q(b0, b1 - timedelta(days=1), dimensions="day", metrics=kunlik))
    vid, fmt, mam, yosh, qur, man, obu = await asyncio.gather(
        _q(b1, bugun, dimensions="video", metrics="views,averageViewPercentage,subscribersGained",
           sort="-views", maxResults=25),
        _q(b1, bugun, dimensions="creatorContentType", metrics="views,estimatedMinutesWatched"),
        _q(b1, bugun, dimensions="country", metrics="views", sort="-views", maxResults=10),
        _q(b1, bugun, dimensions="ageGroup,gender", metrics="viewerPercentage"),
        _q(b1, bugun, dimensions="deviceType", metrics="views"),
        _q(b1, bugun, dimensions="insightTrafficSourceType", metrics="views"),
        _q(b1, bugun, dimensions="subscribedStatus", metrics="views"))
    try:
        nomlar = {v["id"]: v for v in await yt_nazorat.videolar()}
    except Exception:  # noqa: BLE001
        nomlar = {}
    videolar = [{"id": r["video"], "title": (nomlar.get(r["video"]) or {}).get("title", r["video"]),
                 "uzun": (nomlar.get(r["video"]) or {}).get("uzun", False), "korish": r["views"],
                 "foiz": round(r["averageViewPercentage"], 1), "obunachi": r["subscribersGained"]}
                for r in vid]
    yosh = sorted(yosh, key=lambda r: -r["viewerPercentage"])[:3]
    natija = {
        "sana": str(bugun), "oxirgi_kun": max((r["day"] for r in hozir), default=""),
        "obzor": _jam(hozir), "oldingi": _jam(oldin),
        "format": {r["creatorContentType"]: {"korish": r["views"], "soat": round(r["estimatedMinutesWatched"] / 60, 1)}
                   for r in fmt},
        "eng_yaxshi": sorted(videolar, key=lambda x: (-x["obunachi"], -x["korish"]))[:3],
        "zaif": sorted([x for x in videolar if x["korish"] >= 100], key=lambda x: x["foiz"])[:2],
        "mamlakat": _ulush(mam, "country"), "qurilma": _ulush(qur, "deviceType", n=4),
        "manba": _ulush(man, "insightTrafficSourceType", n=5), "obunachilar": _ulush(obu, "subscribedStatus"),
        "yosh": [[f'{r["ageGroup"].replace("age", "").replace("65-", "65+")} {r["gender"]}', round(r["viewerPercentage"])] for r in yosh],
    }
    natija["qarorlar"] = _qarorlar(natija)
    return natija


def _foiz(ro: list[list[Any]], nom: str) -> int:
    return next((p for k, p in ro if k == nom), 0)


def _qarorlar(n: dict[str, Any]) -> list[dict[str, str]]:
    """Raqamdan qaror: 'en' — yozuvchiga, 'uz' — egasiga. Faqat o'lchangan narsa, taxmin yo'q."""
    q: list[dict[str, str]] = []
    if n["eng_yaxshi"]:
        t = "; ".join(f'"{x["title"]}"' for x in n["eng_yaxshi"])
        q.append({"en": f"These brought the most subscribers and views this week - pick topics and title "
                        f"shapes close to them (new structure, new angle, never a copy): {t}",
                  "uz": f"Eng yaxshi ishlagan video: «{n['eng_yaxshi'][0]['title'][:70]}». Shunga yaqin mavzular ko'paytiriladi."})
    for x in n["zaif"]:
        if x["foiz"] < 45:
            q.append({"en": f'"{x["title"]}" kept only {x["foiz"]:.0f}% on average - do not repeat its opening '
                            "or pacing; get to the event faster.",
                      "uz": f"«{x['title'][:60]}» zaif ushladi ({x['foiz']:.0f}%) — bunday boshlanish takrorlanmaydi."})
    mob = _foiz(n["qurilma"], "MOBILE")
    if mob >= 75:
        q.append({"en": f"{mob}% watch on phones: big on-screen words (max 4), close-up images, no small text "
                        "or wide shots where the detail is tiny.",
                  "uz": f"Tomoshabinning {mob}% i telefonda ko'radi — ekrandagi yozuv katta, rasmlar yaqin plan qilinadi."})
    shorts, qidiruv = _foiz(n["manba"], "SHORTS"), _foiz(n["manba"], "YT_SEARCH")
    if shorts >= 70 and qidiruv < 10:
        q.append({"en": f"{shorts}% of views come from the Shorts feed and only {qidiruv}% from search: long-video "
                        "titles must contain the exact phrase a viewer would type into YouTube search for this topic.",
                  "uz": f"Ko'rishlarning {shorts}% i Shorts lentasidan, qidiruvdan faqat {qidiruv}%. "
                        "Uzun video sarlavhalari odamlar qidiradigan so'zlar bilan yoziladi."})
    obu = _foiz(n["obunachilar"], "SUBSCRIBED")
    if obu < 5:
        q.append({"en": f"Only {obu}% of views are from subscribers - almost every viewer is new. Every video must "
                        "make sense on its own and end by pointing to one specific next video.",
                  "uz": "Deyarli barcha tomoshabin yangi odam — har video oxirida keyingi aniq videoga yo'naltiriladi."})
    xorij = 100 - _foiz(n["mamlakat"], "US")
    if n["obzor"]["korish"] >= 300 and xorij >= 40:
        ml = ", ".join(f"{k} {p}%" for k, p in n["mamlakat"][:5])
        q.append({"en": f"Audience is international ({ml}): plain English, give metric next to feet/miles, "
                        "no US-only slang.",
                  "uz": f"Tomoshabin ko'p davlatdan ({ml}) — sodda ingliz tili, o'lchovlar metrda ham aytiladi."})
    a, b = n["obzor"]["korish"], n["oldingi"]["korish"]
    if b >= 200 and a < 0.7 * b:
        q.append({"en": "Views fell more than 30% week over week - favour the topic types of the best videos above "
                        "and make the first 2 seconds sharper.",
                  "uz": f"Ko'rish o'tgan haftaga nisbatan kamaydi ({b:,} → {a:,}). Eng yaxshi mavzu turiga qaytiladi."})
    return q


def tahlil_bloki() -> str:
    """Yozuvchilar uchun: oxirgi kunlik tahlil xulosasi (hozirgi kanal)."""
    st = _yukla()
    so = st.get(max(st, default=""), {}) if st else {}
    if not so.get("qarorlar"):
        return ""
    yosh = ", ".join(f"{k} {p}%" for k, p in so.get("yosh", []))
    return ("CHANNEL ANALYTICS (measured on our channel, last 7 days; audience: " + (yosh or "unknown")
            + "). Apply these decisions:\n" + "\n".join(f"- {d['en']}" for d in so["qarorlar"]))


async def run_once() -> str:
    """Hozirgi kanal: tahlil qilib saqlaydi."""
    n = await tahlil()
    st = _yukla()
    st[n["sana"]] = n
    for k in sorted(st)[:-SAQLASH]:
        st.pop(k, None)
    _saqla(st)
    return f"{n['obzor']['korish']} ko'rish, {len(n['qarorlar'])} qaror"


def _ypp(key: str) -> str:
    try:
        st = json.loads((config.DATA / f"youtube-nazorat-{key}.json").read_text(encoding="utf-8"))
        t = st.get("ypp_tarix") or {}
        s = t[max(t)]
        return (f"Monetizatsiyagacha: obunachi {s['obunachi']} / 1000, uzun video soati {s['soat']:.1f} / 4000, "
                f"Shorts ko'rish {s['shorts']:,.0f} / 10 million.")
    except Exception:  # noqa: BLE001
        return ""


def _ypp_son(key: str) -> dict[str, Any]:
    try:
        st = json.loads((config.DATA / f"youtube-nazorat-{key}.json").read_text(encoding="utf-8"))
        t = st.get("ypp_tarix") or {}
        return t[max(t)]
    except Exception:  # noqa: BLE001
        return {}


# Kanal nomlari o'zbek ovozida to'g'ri eshitilsin (inglizcha yozuvni u harfma-harf o'qiydi).
AYTILISHI = {"beam": "Uikest Bim", "mirl": "Meykit Ran Itself"}


def _yaxlit(n: float) -> str:
    """Odam aytgandek: 4466 -> «4 ming 500 ga yaqin», 55 -> «55»."""
    n = int(n)
    if n < 1000:
        return str(n)
    ming, yuz = divmod(round(n, -2), 1000)
    return f"{ming} ming {yuz} taga yaqin" if yuz else f"{ming} ming taga yaqin"


def kanal_hisoboti(c: yt_channels.Channel, nomer: str = "", tarjima: dict[str, str] | None = None) -> str:
    """Telefonda aytiladigan, odamning gapiga o'xshash qisqa hisobot. Sarlavhalar yo'q — ovoz ularni buzadi."""
    nom = AYTILISHI.get(c.key, c.title)
    st = _yukla(c.key)
    if not st:
        return f"{nomer} kanal, {nom}. Bugun uning raqamlarini ololmadim, ertaga yana urinaman."
    n = st[max(st)]
    o, ol = n["obzor"], n["oldingi"]
    g = [f"{nomer} kanal, {nom}."]
    gap = f"Oxirgi bir haftada {_yaxlit(o['korish'])} ko'rish bo'ldi"
    if ol["korish"] >= 50:
        d = round(100 * (o["korish"] - ol["korish"]) / ol["korish"])
        gap += (f", bu o'tgan haftadan {abs(d)}% {'ko‘p' if d > 0 else 'kam'}" if abs(d) >= 5
                else ", o'tgan hafta bilan deyarli bir xil")
    g.append(gap + ".")
    ob = o["obunachi"]
    g.append(("Yangi obunachi bitta." if ob == 1 else f"Yangi obunachi {ob} ta.") if ob > 0 else "Bu hafta yangi obunachi bo'lmadi.")
    if o["korish"] >= 100:
        g.append("Odamlar videoning o'rtacha yarmidan ko'pini ko'ryapti." if o["foiz"] >= 50
                 else f"Odamlar videoning o'rtacha {o['foiz']:.0f}% ini ko'ryapti, buni oshirish ustida ishlayapman.")
    tarjima = tarjima or {}
    yax = [tarjima[x["title"]] for x in n.get("eng_yaxshi", [])[:2] if tarjima.get(x["title"])]
    if yax:
        g.append(("Eng ko'p ko'rilgan videolar: " if len(yax) > 1 else "Eng ko'p ko'rilgan video: ")
                 + "; ikkinchisi: ".join(f"«{s}»" for s in yax) + ".")
    zf = [tarjima[x["title"]] for x in n.get("zaif", []) if x["foiz"] < 45 and tarjima.get(x["title"])][:1]
    if zf:
        g.append(f"Eng zaif ushlagani: «{zf[0]}».")
    ish = []
    if n.get("eng_yaxshi") and o["korish"] >= 100:
        ish.append("eng yaxshi ishlagan mavzularga o'xshash videolarni ko'paytiryapman")
    if [x for x in n.get("zaif", []) if x["foiz"] < 45]:
        ish.append("yomon ushlagan videolarning boshlanishini endi takrorlamayman")
    if _foiz(n.get("manba", []), "SHORTS") >= 70 and _foiz(n.get("manba", []), "YT_SEARCH") < 10:
        ish.append("uzun video sarlavhalarini qidiruvga moslayapman, chunki hozir ko'rish deyarli faqat Shorts'dan keladi")
    if ish:
        g.append("Shunga qarab " + ", ".join(ish[:2]) + ".")
    y = _ypp_son(c.key)
    if y:
        g.append(f"YouTube pul to'lay boshlashi uchun ming obunachi kerak, hozir {y['obunachi']} ta bor.")
    return " ".join(g)


async def _uzbekcha(sarlavhalar: list[str]) -> dict[str, str]:
    """Video sarlavhalarini o'zbekchaga (egasi: «mavzularni inglizcha emas, o'zbekcha ayt»).
    Jarvisning bepul modeli bilan, bitta so'rovda. Bo'lmasa — bo'sh: hisobot sarlavhasiz aytiladi."""
    if not sarlavhalar:
        return {}
    from .llm import router

    toza = [s.replace("#Shorts", "").strip() for s in sarlavhalar]
    try:
        res = await router.chat([{"role": "system", "content":
                                  "Translate each YouTube video title into short, natural spoken Uzbek (Latin script). "
                                  "Keep names of people and places. Return ONLY a JSON array of strings, same order."},
                                 {"role": "user", "content": json.dumps(toza, ensure_ascii=False)}],
                                None, temperature=0.2, fast=True, first_token_timeout=10)
        raw = (res.text or "").strip()
        royxat = json.loads(raw[raw.find("["):raw.rfind("]") + 1])
        return {s: str(u).strip() for s, u in zip(sarlavhalar, royxat) if str(u).strip()}
    except Exception as exc:  # noqa: BLE001
        log.info("Sarlavha tarjimasi bo'lmadi: %s", exc)
        return {}


async def _tarjimalar() -> dict[str, str]:
    s: list[str] = []
    for c in yt_channels.enabled():
        st = _yukla(c.key)
        if st:
            n = st[max(st)]
            s += [x["title"] for x in n.get("eng_yaxshi", [])[:2] + n.get("zaif", [])]
    return await _uzbekcha(list(dict.fromkeys(s)))


def hisobot_matni(tarjima: dict[str, str] | None = None) -> str:
    kanallar = yt_channels.enabled()
    nomerlar = ["Birinchi", "Ikkinchi", "Uchinchi", "To'rtinchi"]
    return ("Assalomu alaykum, Jarvis gapiryapti. Kechki YouTube hisobotini aytaman.\n\n"
            + "\n\n".join(kanal_hisoboti(c, nomerlar[i] if i < 4 else "Keyingi", tarjima) for i, c in enumerate(kanallar))
            + "\n\nYouTube raqamlari ikki-uch kun kechikib keladi. Hammasi shu. Savolingiz bo'lsa, ayting.")


async def tayyorla() -> str:
    """Qo'ng'iroqdan 10 daqiqa oldin: hisobot ovozini shoshilmasdan, bittalab yasab keshga qo'yadi.
    Qo'ng'iroq paytida 12 ta bo'lak bir vaqtda so'ralsa, bepul ovoz serveri sekinlashib, sifatsiz Windows
    ovoziga o'tib ketardi (2026-11-24 sinovida shunday bo'ldi). Keshda bo'lsa, qo'ng'iroqda darhol olinadi."""
    from .integrations import tg_caller

    matn = hisobot_matni(await _tarjimalar())
    _HOLAT["matn"] = matn
    bo_lak = tg_caller._bo_laklar(matn, tg_caller.TTS_BO_LAK)
    tmp = config.DATA / "kunlik-ovoz.mp3"
    tayyor = 0
    for urinish in range(3):
        tayyor = 0
        for b in bo_lak:
            try:
                await tg_caller._tts(b, tg_caller.VOICES["uz"], tmp)
                tayyor += 1
            except Exception as exc:  # noqa: BLE001
                log.info("Ovoz bo'lagi tayyor bo'lmadi: %s", exc)
            await asyncio.sleep(1)
        if tayyor == len(bo_lak):
            break
        await asyncio.sleep(30)
    tmp.unlink(missing_ok=True)
    return f"{tayyor}/{len(bo_lak)} bo'lak tayyor"


_HOLAT: dict[str, str] = {}


async def qongiroq() -> str:
    from .integrations import tg_caller

    return await tg_caller.report(_HOLAT.pop("matn", "") or hisobot_matni())


ISHLAR = ((TAHLIL_SOAT, 0, "tahlil"), (QONGIROQ_SOAT - 1, 50, "tayyorla"), (QONGIROQ_SOAT, 0, "qongiroq"))


def _keyingi() -> tuple[float, str]:
    hozir = datetime.now()
    variant = []
    for soat, daq, ish in ISHLAR:
        t = hozir.replace(hour=soat, minute=daq, second=0, microsecond=0)
        if t <= hozir:
            t += timedelta(days=1)
        variant.append(((t - hozir).total_seconds(), ish))
    return min(variant)


async def loop() -> None:
    from .integrations import youtube

    while True:
        kut, ish = _keyingi()
        while kut > 0:   # «hozir» belgisi: data/yt_kunlik_hozir.txt ichida "tahlil", "tayyorla" yoki "qongiroq"
            if HOZIR.exists():
                ish = HOZIR.read_text(encoding="utf-8").strip() or "qongiroq"
                HOZIR.unlink(missing_ok=True)
                break
            await asyncio.sleep(min(20, kut))
            kut -= 20
        if not enabled():
            continue
        try:
            if ish == "tahlil":
                for c in yt_channels.enabled():
                    try:
                        with use_channel(c.key), youtube.use_role(c.role):
                            _note(f"Kunlik analitika [{c.title}]: {await run_once()}")
                    except Exception as exc:  # noqa: BLE001
                        log.exception("Kunlik analitika xatosi (%s)", c.title)
                        _note(f"Kunlik analitika [{c.title}]: XATO {exc}"[:300])
            elif ish == "izoh":   # sinov: izohchini hozir ishga sol (egasiga savol yuborilsin)
                from . import yt_community

                for c in yt_channels.enabled():
                    with use_channel(c.key), youtube.use_role(c.role):
                        _note(f"Izohchi [{c.title}]: {await yt_community.run_once()}")
            elif ish == "ommabop":   # millionlik videolarni hozir qayta o'rgan (odatda 3 kunda bir marta o'zi)
                from . import yt_ommabop

                _note(f"Ommabop: {await yt_ommabop.run_once(majburiy=True)}"[:600])
            elif ish == "tayyorla":
                _note(f"Kechki qo'ng'iroq ovozi: {await tayyorla()}")
            else:
                if "matn" not in _HOLAT:          # tayyorlanmagan bo'lsa (masalan, sinov) — avval tayyorla
                    await tayyorla()
                _note(f"Kechki qo'ng'iroq: {(await qongiroq())[:200]}")
        except Exception as exc:  # noqa: BLE001
            log.exception("yt_kunlik xatosi")
            _note(f"yt_kunlik: XATO {exc}"[:300])
        await asyncio.sleep(60)
