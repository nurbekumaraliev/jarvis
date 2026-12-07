"""Ushlab qolish: tomoshabin videoning QAYERIDA ketib qolyapti.

Nega kerak. Ko'rishlar soni «video yaxshimi» degan savolga javob bermaydi — YouTube videoni
ko'proq odamga ko'rsatish-ko'rsatmaslikni tomoshabin qancha qolganiga qarab hal qiladi. Ilgari
Jarvis faqat bitta raqamni ko'rardi (uzun videoda 30-soniya). Endi butun egri chiziq o'qiladi:
har video uchun 100 nuqta — videoning shu qismida tomoshabinning qancha ulushi hali qarab turibdi.

Bu yerda MODEL ISHLATILMAYDI. Hammasi o'lchov: eng yaxshi va eng yomon ushlagan ochilishlarning
aniq matni va tomoshabin eng ko'p ketgan sahnaning matni yozuvchi agentlarga beriladi.

Cheklov (halol): YouTube egri chiziqni ko'rish kam bo'lsa bermaydi. Shuning uchun 5-19 ko'rishli
uzun videolarda hozircha o'qiydigan narsa yo'q — asosan Shorts o'lchanadi.
Kvota: Analytics alohida hisoblanadi; Data API dan kuniga 2 ta o'qish so'rovi.
Holat: data/youtube-ushlash-<kanal>.json. Hisobot: workspace/hisobotlar/ushlash-<kanal>-<sana>.md.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from . import config

log = logging.getLogger("jarvis.yt_ushlash")

MIN_KORISH = 40        # shundan kam ko'rishda egri chiziq tasodifga o'xshaydi
YOSH_SOAT = 36         # shundan yosh video o'lchanmaydi — raqamlari hali yig'ilmagan
QOTGAN_KUN = 12        # shundan eski videoning egri chizig'i endi o'zgarmaydi — qayta so'ralmaydi
BIR_YURISH = 25        # bir kunda nechta video so'raladi
OYNA = 6               # eng katta tushish shuncha nuqta (videoning ~6%) ichida qidiriladi
BLOKDA = 3             # yozuvchiga nechta eng yaxshi / eng yomon misol beriladi


def _holat_fayli():
    from .yt_autopilot import P

    return config.DATA / f"youtube-ushlash-{P().key}.json"


def _yukla() -> dict[str, Any]:
    try:
        return json.loads(_holat_fayli().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"sana": "", "videolar": {}}


def _saqla(st: dict[str, Any]) -> None:
    f = _holat_fayli()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")


def _ssenariylar() -> dict[str, dict[str, Any]]:
    """video id -> {tur, sahnalar: [diktor matni]}. Shorts — bankdan, uzun video — ssenariy faylidan."""
    from . import yt_autopilot
    from . import yt_longform as L

    out: dict[str, dict[str, Any]] = {}
    done = yt_autopilot.load_state()["done"]
    for s in yt_autopilot.load_bank()["shorts"]:
        d = done.get(s["id"])
        if d and d.get("id"):
            out[d["id"]] = {"tur": "shorts", "sahnalar": [x.get("narration", "") for x in s.get("scenes") or []]}
    for stem, d in L._state()["done"].items():
        p = L.P().long_dir / f"{stem}.md"
        if not d.get("id") or not p.exists():
            continue
        try:
            sahnalar = [x["narration"] for x in L.parse_scenes(L._front(p.read_text(encoding="utf-8"))[1])]
        except Exception:  # noqa: BLE001
            continue
        out[d["id"]] = {"tur": "uzun", "sahnalar": sahnalar}
    return out


async def egri(video_id: str) -> list[tuple[float, float]]:
    """Videoning ushlab qolish egri chizig'i: (videoning ulushi 0..1, qarab turganlar ulushi)."""
    from .integrations import youtube

    r = await youtube._get(youtube.ANALYTICS, ids="channel==MINE", startDate="2026-11-01",
                           endDate=datetime.utcnow().strftime("%Y-%m-%d"), metrics="audienceWatchRatio",
                           dimensions="elapsedVideoTimeRatio", filters=f"video=={video_id}")
    return sorted((float(a), float(b)) for a, b in (r.get("rows") or []))


def _sahna(sahnalar: list[str], ulush: float) -> tuple[int, str]:
    """Videoning shu ulushida qaysi sahna ketayotgan edi (sahna uzunligi — so'zlar soni bo'yicha)."""
    soni = [max(1, len(s.split())) for s in sahnalar]
    jami, yigindi = sum(soni), 0
    for i, n in enumerate(soni):
        yigindi += n
        if yigindi / jami >= ulush:
            return i + 1, sahnalar[i]
    return len(sahnalar), sahnalar[-1] if sahnalar else ""


def tahlil(nuqtalar: list[tuple[float, float]], sahnalar: list[str], secs: int) -> dict[str, Any] | None:
    """Egri chiziqdan uchta raqam va eng katta tushish joyi. Sof hisob."""
    if len(nuqtalar) < 20:
        return None

    def qiymat(ulush: float) -> float:
        return min(nuqtalar, key=lambda p: abs(p[0] - ulush))[1]

    # «ochilishdan o'tdi» — birinchi 3 soniyadan keyin qolganlar (Shorts'da lenta shu yerda hal bo'ladi)
    uch_soniya = max(0.03, min(0.25, 3.0 / secs)) if secs else 0.07
    qiym = [w for _, w in nuqtalar]
    boshlanish = next((i for i, (u, _) in enumerate(nuqtalar) if u >= max(0.10, uch_soniya)), 0)
    eng, joy = 0.0, 0
    for i in range(boshlanish, len(qiym) - OYNA):       # ochilishdagi tabiiy tushish hisobga olinmaydi
        t = qiym[i] - qiym[i + OYNA]
        if t > eng:
            eng, joy = t, i + OYNA // 2
    natija = {"boshida": round(qiymat(uch_soniya), 2), "o_rta": round(qiymat(0.5), 2),
              "oxiri": round(qiymat(0.95), 2), "ochilish": (sahnalar[0] if sahnalar else "")[:220]}
    if eng >= 0.04 and sahnalar:
        n, matn = _sahna(sahnalar, nuqtalar[joy][0])
        natija["tushish"] = {"joy": round(nuqtalar[joy][0], 2), "yoqotish": round(eng, 2), "sahna": n,
                             "matn": matn[:220]}
    return natija


async def run_once(majbur: bool = False) -> str:
    """Kuniga bir marta: yetilgan videolarning egri chizig'ini o'qiydi va xulosani saqlaydi."""
    from . import sifat, yt_nazorat
    from .yt_autopilot import P

    if not sifat.yoqilganmi("ushlash"):
        return "Ushlab qolish o'lchovi o'chirilgan."
    st = _yukla()
    bugun = f"{datetime.now():%Y-%m-%d}"
    if st.get("sana") == bugun and not majbur:
        return f"Ushlab qolish: bugun o'lchangan ({len(st['videolar'])} video)."
    ssen = _ssenariylar()
    vids = await yt_nazorat.videolar()
    hozir = datetime.now(timezone.utc)
    yangi = 0
    for v in sorted(vids, key=lambda x: -x["views"]):
        if yangi >= BIR_YURISH:
            break
        if v["privacy"] != "public" or v["views"] < MIN_KORISH or v["id"] not in ssen:
            continue
        try:
            chiqqan = datetime.strptime(v["published"][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        yosh = hozir - chiqqan
        eski = st["videolar"].get(v["id"])
        if yosh < timedelta(hours=YOSH_SOAT) or (eski and eski.get("qotgan")):
            continue
        try:
            nuqtalar = await egri(v["id"])
        except Exception as exc:  # noqa: BLE001 — bitta video chiqmasa qolganlari davom etadi
            log.debug("Egri chiziq olinmadi (%s): %s", v["id"], exc)
            continue
        t = tahlil(nuqtalar, ssen[v["id"]]["sahnalar"], v["secs"])
        if not t:
            continue
        st["videolar"][v["id"]] = {**t, "title": v["title"], "tur": ssen[v["id"]]["tur"], "korish": v["views"],
                                   "olchangan": bugun, "qotgan": yosh > timedelta(days=QOTGAN_KUN)}
        yangi += 1
    st["sana"] = bugun
    _saqla(st)
    _hisobot(st)
    jami = len(st["videolar"])
    return (f"Ushlab qolish [{P().title}]: {yangi} video o'lchandi, jami {jami}."
            + ("" if jami else " Hali egri chiziq beradigan darajada ko'rilgan video yo'q."))


def _tartib(tur: str) -> list[dict[str, Any]]:
    v = [x for x in _yukla().get("videolar", {}).values() if x.get("tur") == tur and x.get("ochilish")]
    return sorted(v, key=lambda x: -x["boshida"])


def ushlash_bloki(tur: str) -> str:
    """Yozuvchi uchun: bizning videolarda nima tomoshabinni ushladi va nima haydadi (o'lchangan)."""
    v = _tartib(tur)
    if len(v) < 2:
        return ""          # bitta videodan qoida chiqarib bo'lmaydi
    q = [f"RETENTION EVIDENCE - measured on OUR OWN published videos ({len(v)} so far, so treat it as a strong "
         "hint, not a law). 'kept' = share of viewers still watching after the first 3 seconds; values above "
         "100% mean people replayed."]
    if len(v) >= 2 * BLOKDA:      # yaxshi va yomonni ajratish uchun yetarli video bo'lsa
        q.append("OPENINGS THAT KEPT VIEWERS (write like these):")
        q += [f'- kept {x["boshida"]:.0%}, {x["oxiri"]:.0%} reached the end: "{x["ochilish"]}"' for x in v[:BLOKDA]]
        q.append("OPENINGS THAT LOST VIEWERS (never open like these):")
        q += [f'- kept {x["boshida"]:.0%}: "{x["ochilish"]}"' for x in v[-BLOKDA:][::-1]]
    tush = sorted([x for x in v if x.get("tushish")], key=lambda x: -x["tushish"]["yoqotish"])[:BLOKDA]
    if tush:
        q.append("WHERE VIEWERS WALKED OUT MID-VIDEO (the passage playing at the sharpest drop - do not write "
                 "passages like these: find what they share - a list of numbers, background, a slow turn):")
        q += [f'- lost {x["tushish"]["yoqotish"]:.0%} of viewers at {x["tushish"]["joy"]:.0%} of the video: '
              f'"{x["tushish"]["matn"]}"' for x in tush]
    return "\n".join(q)


def _hisobot(st: dict[str, Any]) -> None:
    from .yt_autopilot import P

    v = sorted(st.get("videolar", {}).values(), key=lambda x: -x["boshida"])
    if not v:
        return
    q = [f"# Tomoshabin qayerda qolyapti, qayerda ketyapti — {P().title}", "",
         f"Sana: {st.get('sana')}. O'lchangan videolar: {len(v)} ta.", "",
         "«Boshida» — birinchi 3 soniyadan keyin qolganlar. «Oxiri» — oxirigacha ko'rganlar. "
         "100% dan yuqori — odamlar qaytadan ko'rgan.", "",
         "| Video | Turi | Ko'rish | Boshida | O'rtada | Oxiri |", "|---|---|---|---|---|---|"]
    q += [f"| {x['title'][:60]} | {x['tur']} | {x['korish']} | {x['boshida']:.0%} | {x['o_rta']:.0%} | {x['oxiri']:.0%} |"
          for x in v]
    tush = sorted([x for x in v if x.get("tushish")], key=lambda x: -x["tushish"]["yoqotish"])[:6]
    if tush:
        q += ["", "## Tomoshabin eng ko'p ketgan joylar", ""]
        q += [f"- **{x['title'][:60]}** — videoning {x['tushish']['joy']:.0%} qismida tomoshabinning "
              f"{x['tushish']['yoqotish']:.0%} i ketdi. O'sha paytda aytilgan gap: «{x['tushish']['matn'][:160]}»"
              for x in tush]
    f = config.WORKSPACE / "hisobotlar" / f"ushlash-{P().key}-{st.get('sana')}.md"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("\n".join(q) + "\n", encoding="utf-8")


def holat_matni() -> str:
    st = _yukla()
    v = sorted(st.get("videolar", {}).values(), key=lambda x: -x["boshida"])
    if not v:
        return "Ushlab qolish hali o'lchanmagan (yoki yetarli ko'rilgan video yo'q)."
    q = [f"- {x['title'][:55]}: boshida {x['boshida']:.0%}, oxirida {x['oxiri']:.0%}" for x in v[:8]]
    return f"Ushlab qolish ({st.get('sana')}, {len(v)} video):\n" + "\n".join(q)
