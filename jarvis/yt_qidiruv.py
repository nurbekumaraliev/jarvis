"""Qidiruv talabi: odamlar YouTube qidiruviga AYNAN nima yozyapti.

Nega kerak. Yangi kanalni YouTube hali tavsiya qilmaydi (bosh sahifadan 0 ko'rish), Shorts
tomoshabini esa uzun videoga o'tmayapti. Kichik kanalga birinchi tomoshabin qidiruvdan keladi.
Shuning uchun mavzu «raqobatchida mashhur bo'lgan» degan taxmindan emas, odamlar hozir
yozayotgan iboradan tanlanadi.

Ikki bepul manba, ikkalasi ham YouTube kvotasini ISHLATMAYDI:
1. YouTube qidiruv qatori takliflari (autocomplete) — odamlar haqiqatan yozadigan iboralar.
2. Shu ibora bo'yicha qidiruv natijalari (yt-dlp) — hozir kim chiqyapti va qancha ko'rilyapti.

Natija uch joyda ishlatiladi:
- rejalashtiruvchi (yt_longform.analyze_and_plan) yangi mavzuni shu ro'yxatdan tanlaydi;
- navbatdagi har mavzuga «search» iborasi yoziladi;
- yozuvchilar sarlavhaga o'sha iborani odam yozgandek qo'yadi.

«imkon» bahosi — TAXMIN: u natijalar sahifasidagi ko'rish soniga qaraydi, haqiqiy qidiruvlar
sonini YouTube hech kimga bermaydi. Holat: data/youtube-qidiruv-<kanal>.json.
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import statistics
from datetime import datetime
from typing import Any

import httpx

from . import config

log = logging.getLogger("jarvis.yt_qidiruv")

SUGGEST = "https://suggestqueries.google.com/complete/search"
HARFLAR = "abcdefghijklmnoprstw"   # ochiq urug'ni kengaytirish: «why did the a…», «why did the b…»
TEKSHIRISH = 22                    # shuncha ibora bo'yicha natijalar sahifasi ko'riladi
NATIJA = 8                         # har iboradan nechta natija olinadi
UZUN_SONIYA = 240                  # shundan uzun video — bizning uzun videomizga raqobatchi
KUCHLI_KORISH = 300_000            # shuncha ko'rilgan uzun video — o'rnashib olgan raqobatchi
BLOKDA = 14                        # rejalashtiruvchiga nechta ibora beriladi

# urug' — qidiruvni boshlash so'zi; ochiq — oxiri ochiq urug' (harf qo'shib kengaytiriladi);
# tegishli — ibora kanal mavzusiga tegishli ekanini bildiradigan so'zlar.
KANAL: dict[str, dict[str, Any]] = {
    "beam": {
        "urug": ["bridge collapse", "dam failure", "dam collapse", "building collapse", "tunnel collapse",
                 "tower collapse", "stadium collapse", "roof collapse", "crane collapse", "skyscraper flaw",
                 "engineering disaster", "engineering failure", "structural failure explained",
                 "worst engineering mistakes", "why buildings collapse"],
        "ochiq": ["why did the ", "what caused the "],
        # Faqat INSHOOT nomi bor iboralar. «collapse», «fail» kabi umumiy so'zlar yetarli emas:
        # sinovda «why did the roman empire collapse» va «articles of confederation fail» o'tib ketgan.
        "tegishli": r"bridge|\bdams?\b|building|tower|tunnel|skyscraper|stadium|\broof|crane|reactor|"
                    r"nuclear|pipeline|levee|\bmine\b|engineering|structural|walkway|hotel|\bmall\b|condo|"
                    r"viaduct|overpass|oil rig|reservoir|titanic|challenger|hindenburg|chernobyl",
    },
    "mirl": {
        "urug": ["claude code", "claude code for business", "ai agent for small business",
                 "ai automation for small business", "automate my business with ai", "ai employee",
                 "ai sales agent", "ai customer service bot", "telegram ai bot", "whatsapp ai bot",
                 "ai crm automation", "ai phone call agent", "build ai agent"],
        "ochiq": ["ai agent that ", "i built an ai "],
        "tegishli": r"\bai\b|agent|automat|\bbot\b|claude|chatgpt|\bgpt\b|n8n|\bcrm\b|workflow|business|"
                    r"invoice|\blead|customer|whatsapp|telegram|sales|assistant",
    },
}

# Qidiruv qatori film, o'yin va qo'shiq iboralarini ham beradi — ular bizning tomoshabin emas.
SHOVQIN = re.compile(
    r"movie|film\b|trailer|\bgame|minecraft|roblox|\bgta\b|\bsong|lyrics|\blego|simulator|animation|meme|funny|"
    r"reaction|fortnite|\bscene|final destination|netflix|episode|\bcast\b|tiktok|sound effect|drawing|"
    r"#?shorts|full movie|ost\b|remix|\bedit\b|chicken|joke|fallout|\btour\b|vlog|\b4k\b|asmr|siren|"
    r"teardown|\blive\b|today|yesterday|last night|review|hotel room|ticket|bjs|walmart|redstone|esp32|"
    r"robot|trading|\bae2\b|footage", re.I)
# Navbatdagi mavzuga ibora tanlashda shu so'zlar bor taklif afzal: odam AYNAN falokat haqida qidiryapti.
FALOKAT = re.compile(r"collaps|disaster|failure|\bfail|explained|\bwhy\b|documentary|flaw|crisis|sinking|"
                     r"leaning|flood|accident|what happened", re.I)
_BOSH = {"the", "a", "an", "of", "in", "on", "to", "and", "for", "why", "did", "what", "caused", "how", "is",
         "was", "with", "by", "at", "from", "that", "this", "my", "i"}


def _holat_fayli(kalit: str | None = None):
    from . import yt_channels

    return config.DATA / f"youtube-qidiruv-{kalit or yt_channels.get().key}.json"


def _yukla(kalit: str | None = None) -> dict[str, Any]:
    try:
        return json.loads(_holat_fayli(kalit).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"sana": "", "iboralar": []}


def _saqla(st: dict[str, Any]) -> None:
    f = _holat_fayli()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")


def _so_zlar(matn: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", matn.lower()) if w not in _BOSH and len(w) > 2}


async def takliflar(client: httpx.AsyncClient, so_z: str) -> list[str]:
    """YouTube qidiruv qatori shu so'zga nima taklif qiladi (mashhurlik tartibida)."""
    try:
        r = await client.get(SUGGEST, params={"client": "firefox", "ds": "yt", "q": so_z, "hl": "en", "gl": "US"})
        r.raise_for_status()
        data = json.loads(r.text)
        return [str(x).strip().lower() for x in (data[1] if len(data) > 1 else []) if isinstance(x, str)]
    except Exception as exc:  # noqa: BLE001 — bitta so'z chiqmasa qolganlari davom etadi
        log.debug("Taklif olinmadi (%s): %s", so_z, exc)
        return []


async def nomzodlar(kalit: str) -> list[dict[str, Any]]:
    """Urug'lardan iboralar yig'adi. Ball = qidiruv qatoridagi o'rni (yuqori = ko'proq yoziladi)."""
    k = KANAL.get(kalit)
    if not k:
        return []
    tegishli = re.compile(k["tegishli"], re.I)
    so_rovlar = list(k["urug"]) + [o + h for o in k["ochiq"] for h in HARFLAR]
    ball: dict[str, float] = {}
    async with httpx.AsyncClient(timeout=15, headers={"User-Agent": "Mozilla/5.0"}) as client:
        for s in so_rovlar:
            for o_rin, ibora in enumerate(await takliflar(client, s)):
                if len(ibora.split()) < 3 or len(ibora) > 70:      # juda umumiy yoki juda uzun
                    continue
                if SHOVQIN.search(ibora) or not tegishli.search(ibora):
                    continue
                ball[ibora] = ball.get(ibora, 0) + (10 - o_rin)
            await asyncio.sleep(0.12)                              # xizmatni bezovta qilmaslik uchun
    # bir xil ma'noli iboralardan bittasi qolsin («x collapse» va «x collapse explained»)
    tartib = sorted(ball.items(), key=lambda kv: -kv[1])
    tanlangan: list[dict[str, Any]] = []
    for ibora, b in tartib:
        s = _so_zlar(ibora)
        if not s or any(len(s & _so_zlar(t["ibora"])) >= max(2, len(s) - 1) for t in tanlangan):
            continue
        tanlangan.append({"ibora": ibora, "ball": round(b, 1)})
    return tanlangan


SARALASH = """You filter YouTube search phrases for the channel "{kanal}" - {tagline}
Below are phrases from YouTube autocomplete. Keep ONLY phrases typed by a person who wants what this channel
makes. Drop: video games and mods, films and TV, music, toys, unrelated software tutorials, shopping, local
traffic news, history or politics that is not about the channel's subject.
Return ONLY JSON: {{"keep": [<numbers of the phrases to keep>]}}"""


async def _saralash(nomz: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """So'z ro'yxati bilan o'yin/film iboralarini ushlab bo'lmaydi («tunnel collapse erlc», «automate
    furnaces rust» o'tib ketgan) — shuning uchun nomzodlarni bir marta model saralaydi.
    Model javob bermasa yoki hammasini o'chirsa — ro'yxat saralanmagan holda qoladi."""
    from .yt_autopilot import P
    from .yt_longform import _llm

    if not nomz:
        return nomz
    try:
        raw = await _llm(SARALASH.format(kanal=P().title, tagline=P().tagline),
                         "\n".join(f"{i}. {n['ibora']}" for i, n in enumerate(nomz, 1)), 0.0)
        m = re.search(r"\{.*\}", raw, re.S)
        keep = {int(x) for x in (json.loads(m.group(0)).get("keep") or [])} if m else set()
    except Exception as exc:  # noqa: BLE001
        log.debug("Saralash chiqmadi: %s", exc)
        return nomz
    qolgan = [n for i, n in enumerate(nomz, 1) if i in keep]
    return qolgan if len(qolgan) >= 6 else nomz


def _natijalar_sync(ibora: str) -> list[dict[str, Any]]:
    import yt_dlp

    opts = {"quiet": True, "no_warnings": True, "extract_flat": "in_playlist", "skip_download": True,
            "playlistend": NATIJA}
    with yt_dlp.YoutubeDL(opts) as y:
        info = y.extract_info(f"ytsearch{NATIJA}:{ibora}", download=False)
    return [{"title": e.get("title") or "", "views": int(e.get("view_count") or 0),
             "secs": int(e.get("duration") or 0), "channel": e.get("channel") or "",
             "tasdiqlangan": bool(e.get("channel_is_verified"))}
            for e in (info.get("entries") or []) if e and e.get("id")]


def baho(ibora: str, natijalar: list[dict[str, Any]]) -> dict[str, Any]:
    """Natijalar sahifasidan talab va raqobatni o'lchaydi. Sof hisob, model ishlatilmaydi.

    talab   — natijalarning o'rtacha (median) ko'rishi: odamlar bu mavzuni tomosha qiladimi.
    kuchli  — ko'p ko'rilgan uzun videolar soni: o'rnashib olgan raqobatchilar.
    aniq    — sarlavhasida iboraning deyarli hamma so'zi bor videolar: aynan shu savolga javoblar.
    kichik  — tasdiqlanmagan (kichik) kanallarning 50 mingdan ko'p ko'rilgan videolari: kichik kanal
              ham bu yerda chiqa oladi degan dalil.
    imkon   — 0..10, TAXMIN. Talab baland, kuchli raqobatchi kam bo'lsa — baland.
    """
    korish = [n["views"] for n in natijalar if n["views"]]
    if len(korish) < 3:
        return {"ibora": ibora, "talab": 0, "kuchli": 0, "aniq": 0, "kichik": 0, "imkon": 0.0, "eng": []}
    talab = int(statistics.median(korish))
    s = _so_zlar(ibora)
    kuchli = len([n for n in natijalar if n["secs"] >= UZUN_SONIYA and n["views"] >= KUCHLI_KORISH])
    aniq = len([n for n in natijalar if s and len(s & _so_zlar(n["title"])) >= max(1, len(s) - 1)])
    kichik = len([n for n in natijalar if not n["tasdiqlangan"] and n["views"] >= 50_000])
    imkon = math.log10(talab + 1) * 1.6 - kuchli * 0.7 - aniq * 0.25 + min(kichik, 3) * 0.5
    eng = sorted(natijalar, key=lambda n: -n["views"])[:3]
    return {"ibora": ibora, "talab": talab, "kuchli": kuchli, "aniq": aniq, "kichik": kichik,
            "imkon": round(max(0.0, min(10.0, imkon)), 1),
            "eng": [f"{n['title'][:70]} ({n['views']:,}, {n['secs'] // 60} min)" for n in eng]}


async def navbatga_ibora(client: httpx.AsyncClient | None = None) -> int:
    """Navbatdagi har mavzuga odamlar yozadigan iborani topib qo'yadi (bo'lmasa).

    Mavzu nomini qidiruv qatoriga beradi va mavzuning asosiy so'zlarini saqlagan birinchi
    taklifni oladi. Hech narsa mos kelmasa — ibora qo'yilmaydi (uydirma ibora foydasiz)."""
    from .yt_autopilot import P
    from .yt_longform import _load, _save

    if P().source_kind != "wikipedia":
        return 0     # kod asosidagi kanalda mavzu nomi ijodiy sarlavha — qidiruv qatori unga ibora bermaydi
    q = _load(P().queue, [])
    o_zgardi = 0
    yopish = client is None
    client = client or httpx.AsyncClient(timeout=15, headers={"User-Agent": "Mozilla/5.0"})
    try:
        for t in q:
            if t.get("status") != "queued" or t.get("search") is not None:
                continue
            asos = str(t.get("wiki") or t.get("topic") or "")
            s = _so_zlar(asos)
            mos = [i for i in await takliflar(client, asos.lower()[:60])
                   if not SHOVQIN.search(i) and s and len(s & _so_zlar(i)) >= max(1, math.ceil(len(s) * 0.6))]
            # avval falokat so'zi bor taklif («teton dam collapse»), bo'lmasa — mavzuning o'z nomi
            topildi = next((i for i in mos if FALOKAT.search(i)), mos[0] if mos else "")
            t["search"] = topildi            # bo'sh satr = «qidirildi, topilmadi» (qayta so'ralmaydi)
            o_zgardi += 1 if topildi else 0
            await asyncio.sleep(0.12)
        _save(P().queue, q)
    finally:
        if yopish:
            await client.aclose()
    return o_zgardi


async def run_once(majbur: bool = False) -> str:
    """Kuniga bir marta: iboralarni yig'adi, raqobatni o'lchaydi, navbatga iboralarni qo'yadi."""
    from . import sifat, yt_channels

    if not sifat.yoqilganmi("qidiruv"):
        return "Qidiruv agenti o'chirilgan."
    kalit = yt_channels.get().key
    st = _yukla()
    bugun = f"{datetime.now():%Y-%m-%d}"
    if st.get("sana") == bugun and not majbur:
        return f"Qidiruv: bugun ko'rilgan ({len(st.get('iboralar') or [])} ibora)."
    nomz = await nomzodlar(kalit)
    if not nomz:
        return "Qidiruv: taklif olinmadi (internet yoki xizmat javob bermadi) — eski ro'yxat qoldi."
    nomz = await _saralash(nomz[:TEKSHIRISH * 3])
    iboralar: list[dict[str, Any]] = []
    for n in nomz[:TEKSHIRISH]:
        try:
            natija = await asyncio.wait_for(asyncio.to_thread(_natijalar_sync, n["ibora"]), timeout=60)
        except Exception as exc:  # noqa: BLE001 — bitta ibora chiqmasa qolganlari davom etadi
            log.debug("Qidiruv natijasi olinmadi (%s): %s", n["ibora"], exc)
            continue
        b = baho(n["ibora"], natija)
        if b["talab"]:
            iboralar.append({**b, "ball": n["ball"]})
    if len(iboralar) < 4:
        return "Qidiruv: natijalar sahifasi ochilmadi — eski ro'yxat qoldi."
    iboralar.sort(key=lambda x: -x["imkon"])
    _saqla({"sana": bugun, "iboralar": iboralar})
    qo_yildi = await navbatga_ibora()
    eng = iboralar[0]
    return (f"Qidiruv: {len(iboralar)} ibora o'lchandi, eng ochig'i «{eng['ibora']}» (imkon {eng['imkon']}); "
            f"navbatdagi {qo_yildi} mavzuga ibora qo'yildi.")


def qidiruv_bloki() -> str:
    """Rejalashtiruvchi uchun: odamlar nima qidiryapti va u yerda kim turibdi."""
    ib = (_yukla().get("iboralar") or [])[:BLOKDA]
    if not ib:
        return ""
    qator = [f'- "{x["ibora"]}" | top results get {x["talab"]:,} views (median) | established long videos: '
             f'{x["kuchli"]} | titles already answering it: {x["aniq"]} | opening {x["imkon"]}/10'
             for x in ib]
    return ("SEARCH DEMAND - phrases real people type into YouTube search right now (YouTube autocomplete), "
            "and what already ranks for each. A new channel gets its first viewers from search, not from "
            "recommendations, so this list outranks 'what competitors made'.\n" + "\n".join(qator) +
            "\nRULE: at least 3 of your new topics must directly answer one of these phrases. For each such "
            'topic add "search": "<the exact phrase>". Prefer a high opening score. Never invent a phrase. '
            "Skip any phrase that is not about something this channel can honestly cover, and any phrase "
            "about a terrorist attack or war damage - those are not engineering failures.")


def ibora_qatori(topic: dict[str, Any]) -> str:
    """Yozuvchi uchun: shu mavzuning qidiruv iborasi (bo'lsa)."""
    ibora = str(topic.get("search") or "").strip()
    if not ibora:
        return ""
    return (f'\nSEARCH PHRASE: "{ibora}" - real people type exactly this into YouTube. The title must contain '
            "its key words in a natural order (a person, not a keyword list), and the first sentence of the "
            "description must use the phrase once.")


def video_iborasi(video_id: str) -> str:
    """Chiqqan videoning qidiruv iborasi — sarlavha almashtiruvchi uni yo'qotib qo'ymasligi uchun."""
    from . import yt_autopilot
    from . import yt_longform as L

    try:
        for stem, d in L._state()["done"].items():
            if d.get("id") == video_id:
                p = L.P().long_dir / f"{stem}.md"
                return str(L._front(p.read_text(encoding="utf-8"))[0].get("search") or "")
        done = yt_autopilot.load_state()["done"]
        for s in yt_autopilot.load_bank()["shorts"]:
            if (done.get(s["id"]) or {}).get("id") == video_id:
                return str(s.get("search") or "")
    except Exception:  # noqa: BLE001 — ibora topilmasa sarlavha odatdagidek yoziladi
        pass
    return ""


def holat_matni() -> str:
    st = _yukla()
    ib = st.get("iboralar") or []
    if not ib:
        return "Qidiruv ro'yxati hali yo'q."
    qator = [f"- «{x['ibora']}» — natijalar o'rtacha {x['talab']:,} ko'rish, kuchli raqobatchi {x['kuchli']} ta, "
             f"imkon {x['imkon']}/10" for x in ib[:12]]
    return f"Odamlar YouTube'da qidirayotgan iboralar ({st.get('sana')}):\n" + "\n".join(qator)
