"""Nazoratchi — kanalni egasi o'rniga kuzatib turadi.

Egasining talabi: «YouTube kanallarni to'liq o'z nazoratiga olsin, kuniga 2-3 marta tekshirsin».

Qolgan agentlar o'z bo'lagini qiladi: yozuvchi ssenariy yozadi, montajchi video yasaydi, qayta
paketlovchi sarlavha almashtiradi, ko'rikchi chiqqan videoni baholaydi, izohchi javob beradi.
Lekin hech biri BUTUN kanalga qaramaydi — shuning uchun rejadan o'tib ketgan video, qolib ketgan
eski nusxa yoki bo'shab qolgan navbat shu kungacha faqat egasi ko'rgani uchun topilardi.

Nazoratchi aynan shuni to'g'irlaydi. Kuniga uch marta (08:00, 14:00, 20:00) har kanalni boshdan-oyoq
tekshiradi, o'zi tuzata oladiganini tuzatadi, qolganini qisqa hisobot qilib egasiga yuboradi.

Tekshiradi:
 1. Rejadan o'tib ketgan video — YouTube chiqarmay qolgan bo'lsa, o'zi ochadi.
 2. Navbat — ertangi va indingi videolar bormi.
 3. Qoldiq nusxa — montaj yangilanganda yopilib qolgan eski video.
 4. Muqovasiz chiqqan video.
 5. Maqsad raqamlari — egasi qo'ygan: kuniga 5-10 obunachi, Shorts 1500-5000, uzun video 500-2000.
 6. Javobsiz izohlar.
 7. Kunlik agentlar bugun ishladimi; kechgacha ishlamagan bo'lsa — o'zi ishga soladi.

Hech qachon o'zi video O'CHIRMAYDI: o'chirish qaytarilmaydi, shuning uchun u faqat xabar qiladi.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from . import config, yt_channels
from .yt_autopilot import P, _note, enabled, use_channel

log = logging.getLogger(__name__)

SOATLAR = (8, 14, 20)       # mahalliy vaqt bilan kunlik tekshiruvlar
NAVBAT_UZUN = 2             # kamida shuncha uzun video rejada tursin
NAVBAT_SHORTS = 3           # kamida shuncha Shorts rejada tursin
KECHIKISH_DAQ = 25          # reja vaqtidan shuncha daqiqa o'tgan bo'lsa — chiqmagan deb hisoblanadi
UZUN_SONIYA = 180           # bundan uzuni — «uzun video», qisqasi — Shorts
IZOH_SOAT = 8               # izohchini shuncha soatda bir marta qo'zg'atadi
ARXIV_SOAT = 24             # ochiq turib 0 ko'rish olgan video shuncha soatdan keyin arxivga olinadi
                            # (egasi 2026-11-23 da 5 dan 24 ga ko'tardi: video to'liq bir kun vaqt olsin)

DAVOM = re.compile(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?")


def _state_file():
    return config.DATA / f"youtube-nazorat-{P().key}.json"


def _load() -> dict[str, Any]:
    try:
        return json.loads(_state_file().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _save(st: dict[str, Any]) -> None:
    f = _state_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def _soniya(iso: str) -> int:
    m = DAVOM.fullmatch(iso or "")
    if not m:
        return 0
    h, mi, s = (int(x) if x else 0 for x in m.groups())
    return h * 3600 + mi * 60 + s


def _vaqt(iso: str) -> datetime | None:
    try:
        return datetime.strptime(iso[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None


async def videolar() -> list[dict[str, Any]]:
    """Kanaldagi oxirgi 50 video — holati, reja vaqti, ko'rishi, uzunligi bilan."""
    from .integrations import youtube

    ch = await youtube.my_channel()
    if not ch.get("uploads"):
        return []
    pl = await youtube._get(f"{youtube.API}/playlistItems", part="contentDetails",
                            playlistId=ch["uploads"], maxResults=50)
    ids = [i["contentDetails"]["videoId"] for i in pl.get("items", [])]
    out: list[dict[str, Any]] = []
    for i in range(0, len(ids), 50):
        data = await youtube._get(f"{youtube.API}/videos", part="snippet,status,statistics,contentDetails",
                                  id=",".join(ids[i:i + 50]))
        for it in data.get("items", []):
            sn, stt, stats = it["snippet"], it["status"], it.get("statistics", {})
            secs = _soniya(it.get("contentDetails", {}).get("duration", ""))
            out.append({"id": it["id"], "title": sn["title"], "privacy": stt.get("privacyStatus", ""),
                        "publish_at": stt.get("publishAt", ""), "published": sn.get("publishedAt", ""),
                        "views": int(stats.get("viewCount", 0)),
                        "comments": int(stats.get("commentCount", 0)),
                        "secs": secs, "uzun": secs >= UZUN_SONIYA})
    return out


# ---------------- 1. rejadan o'tib ketgan video ----------------
async def kechikkan(vids: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    """Reja vaqti o'tgan, lekin hali yopiq turgan video — YouTube chiqarmay qolgan. O'zi ochadi."""
    from .integrations import youtube

    chegara = datetime.now(timezone.utc) - timedelta(minutes=KECHIKISH_DAQ)
    tuzatildi, ogoh = [], []
    for v in vids:
        if v["privacy"] != "private" or not v["publish_at"]:
            continue
        t = _vaqt(v["publish_at"])
        if not t or t > chegara:
            continue
        try:
            await youtube.publish_now(v["id"])
        except Exception as exc:  # noqa: BLE001
            ogoh.append(f"Chiqmay qolgan video ochilmadi: {v['title'][:50]} ({exc})"[:180])
            continue
        tuzatildi.append(f"Rejadan o'tib ketgan video ochildi: {v['title'][:60]}")
        _note(f"Nazorat: {v['id']} reja vaqti o'tgan edi, ochildi.")
    return tuzatildi, ogoh


# ---------------- 2. navbat ----------------
def navbat(vids: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    """Oldinda nechta video turibdi. Navbat bo'shasa kanal jim qoladi — buni oldindan bilish kerak."""
    hozir = datetime.now(timezone.utc)
    kelasi = [v for v in vids if v["privacy"] == "private" and (_vaqt(v["publish_at"]) or hozir) > hozir]
    uzun = [v for v in kelasi if v["uzun"]]
    shorts = [v for v in kelasi if not v["uzun"]]
    xabar = [f"Navbatda: {len(uzun)} ta uzun video, {len(shorts)} ta Shorts."]
    ogoh = []
    if len(uzun) < NAVBAT_UZUN:
        ogoh.append(f"Navbatda atigi {len(uzun)} ta uzun video qoldi (kamida {NAVBAT_UZUN} kerak).")
    if len(shorts) < NAVBAT_SHORTS:
        ogoh.append(f"Navbatda atigi {len(shorts)} ta Shorts qoldi (kamida {NAVBAT_SHORTS} kerak).")
    return xabar, ogoh


# ---------------- 2b. bo'sh navbatni o'zi to'ldirish ----------------
_fon: dict[str, asyncio.Task] = {}   # kanal -> ishlab turgan to'ldirish vazifasi (ikki marta boshlanmasin)


async def _toldir_fon() -> None:
    """Fonda: ssenariy yetmasa yozadi, keyin tayyor ssenariydan video yasab rejaga qo'yadi.

    yt_longform._lock ostida — kunlik avtopilot bilan bir vaqtda bir ssenariyni ikki marta yasamaydi.
    publish_ready o'zi rejada yetarli video bo'lsa hech narsa qilmaydi, shuning uchun takror chaqirish xavfsiz.
    """
    from . import yt_longform

    try:
        async with yt_longform._lock:
            yozildi = await yt_longform.ensure_scripts()
            chiqdi = await yt_longform.publish_ready()
        _note(f"Nazorat [{P().title}]: navbat to'ldirildi — ssenariy +{len(yozildi)}, video +{len(chiqdi)}. "
              + "; ".join(chiqdi)[:300])
    except Exception as exc:  # noqa: BLE001
        log.exception("Nazorat: navbatni to'ldirib bo'lmadi (%s)", P().title)
        _note(f"Nazorat [{P().title}]: navbatni to'ldirib bo'lmadi — {exc}"[:300])


async def davola_uzun(st: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Uzun video navbati bo'sh — faqat yozib qo'ymay, sababini topib o'zi chora ko'radi.

    2026-11-27 saboq: nazoratchi «navbatda 0 ta uzun video» ni 3 kun davomida kuniga 3 marta yozdi,
    tayyor ssenariylar esa koddagi xato tufayli yotib qoldi va hech kim harakat qilmadi.
    Endi: sababni aniqlaydi -> o'zi tuzatadi -> bir kundan oshsa egasiga «hal qila olmadim» deydi.
    """
    from . import yt_longform

    hozir = datetime.now(timezone.utc)
    birinchi = _vaqt(st.get("uzun_bosh", "")) or hozir
    st["uzun_bosh"] = birinchi.strftime("%Y-%m-%dT%H:%M:%S")
    davom_soat = (hozir - birinchi).total_seconds() / 3600

    yst = yt_longform._state()
    tayyor = [p.stem for p in P().long_dir.glob("*.md")
              if yt_longform._front(p.read_text(encoding="utf-8"))[0].get("status") == "approved"
              and p.stem not in yst["done"]]
    navbatda = [t for t in yt_longform._load(P().queue, []) if t.get("status") == "queued"]
    if not tayyor and not navbatda:
        sabab = "tayyor ssenariy ham, navbatda mavzu ham yo'q — tahlilchi yangi mavzu topadi"
        try:
            await yt_longform.analyze_and_plan()
        except Exception as exc:  # noqa: BLE001
            sabab += f" (tahlil xatosi: {exc})"[:150]
    elif tayyor:
        sabab = f"{len(tayyor)} ta tayyor ssenariy video bo'lmay turibdi — video yasash ishga tushirildi"
    else:
        sabab = f"tayyor ssenariy yo'q, navbatda {len(navbatda)} mavzu — ssenariy yozish ishga tushirildi"

    ish = _fon.get(P().key)
    if yt_longform._lock.locked() or (ish and not ish.done()):
        harakat = "Uzun video hozir yasalmoqda — kutilyapti."
    else:
        _fon[P().key] = asyncio.create_task(_toldir_fon())   # kanal konteksti vazifaga ko'chadi
        harakat = f"O'zim chora ko'rdim: {sabab}."
    if davom_soat >= 24:
        return [], [f"Uzun video navbati {davom_soat:.0f} soatdan beri bo'sh, o'zim tuzata olmadim. "
                    f"Oxirgi holat: {sabab}. Kodni tekshirish kerak bo'lishi mumkin."]
    return [harakat], []


# ---------------- 2c. Google ruxsati muddati ----------------
RUXSAT_KUN = 7   # ilova «sinov» rejimida — Google ruxsati 7 kunda tugaydi


def ruxsat_eslatma() -> list[str]:
    """Qaysi kanal ruxsati 6 kundan oshgan — ertaga tugaydi. Egasi oldindan yangilab qo'ysin."""
    from .integrations import youtube

    out = []
    for cid, rec in (youtube._store() or {}).items():
        t = float(rec.get("granted") or 0)
        if not t:
            continue
        kun = (datetime.now(timezone.utc).timestamp() - t) / 86400
        if kun >= RUXSAT_KUN - 1:
            qoldi = "tugagan bo'lishi mumkin" if kun >= RUXSAT_KUN else "ertaga tugaydi"
            out.append(f"{rec.get('channel_title') or cid}: Google ruxsati {qoldi} ({kun:.0f} kun bo'ldi). "
                       "Claude'ga «Google ruxsatini yangila» deb yozing yoki Integratsiyalar → YouTube → "
                       "«Google bilan kirish» ni bosing.")
    return out


async def _egaga_bir_marta(kalit: str, matn: str) -> None:
    """Bir xil xabarni kuniga bir martadan ko'p yubormaydi (umumiy holat fayli)."""
    f = config.DATA / "youtube-nazorat-umumiy.json"
    try:
        st = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        st = {}
    bugun = f"{datetime.now():%Y-%m-%d}"
    if st.get(kalit) == bugun:
        return
    try:
        from .integrations import telegram

        if await telegram.notify_owner(matn[:3500]):
            st[kalit] = bugun
            f.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        log.info("Nazorat xabari yuborilmadi: %s", exc)


# ---------------- 3. qoldiq nusxalar ----------------
def qoldiq(vids: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Yopiq, reja vaqti yo'q, 0 ko'rish va shu nomli boshqa video bor — almashtirilgan eski nusxa."""
    nomlar: dict[str, int] = {}
    for v in vids:
        kalit = v["title"].strip().lower()
        nomlar[kalit] = nomlar.get(kalit, 0) + 1
    return [v for v in vids
            if v["privacy"] == "private" and not v["publish_at"] and v["views"] == 0
            and nomlar.get(v["title"].strip().lower(), 0) > 1]


# ---------------- 3b. ko'rilmagan videoni arxivga olish ----------------
def _arxiv_soat() -> float:
    """Egasi sozlamadan o'zgartira oladi: integrations.youtube.arxiv_soat. 0 = o'chirilgan."""
    from . import settings

    try:
        q = (settings.get("integrations", "youtube") or {}).get("arxiv_soat")
        return ARXIV_SOAT if q is None else max(0.0, float(q))
    except (TypeError, ValueError):
        return ARXIV_SOAT


async def arxivla(vids: list[dict[str, Any]], st: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Egasining qoidasi: ochiq turib BIRORTA ham ko'rish olmagan video bir kundan keyin
    yopiq (arxiv) holatga o'tkaziladi. O'CHIRILMAYDI — egasi istagan payt qaytara oladi.

    Bir marta arxivlangan video qayta tegilmaydi: egasi uni o'zi ochib qo'ysa, nazoratchi
    ertasi kuni yana yopib qo'ymasligi kerak.
    """
    from .integrations import youtube

    soat = _arxiv_soat()
    if not soat:
        return [], []
    tegilgan = set(st.get("arxivlangan") or [])
    hozir = datetime.now(timezone.utc)
    olindi, ogoh = [], []
    for v in vids:
        if v["privacy"] != "public" or v["views"] > 0 or v["id"] in tegilgan:
            continue
        t = _vaqt(v["published"])
        if not t or (hozir - t).total_seconds() / 3600 < soat:
            continue
        try:
            await youtube.make_private(v["id"])
        except Exception as exc:  # noqa: BLE001
            ogoh.append(f"Arxivga olinmadi: {v['title'][:45]} ({exc})"[:180])
            continue
        tegilgan.add(v["id"])
        olindi.append(f"Arxivga olindi ({soat:.0f} soatda 0 ko'rish): {v['title'][:55]}")
        _note(f"Nazorat: {v['id']} {soat:.0f} soatda 0 ko'rish — arxivga (yopiq) olindi.")
    st["arxivlangan"] = sorted(tegilgan)
    return olindi, ogoh


# ---------------- 4. maqsad raqamlari ----------------
async def maqsad(vids: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    """Egasi qo'ygan raqamlarga qarab baho: obunachi/kun, Shorts va uzun video ko'rishi."""
    from .integrations import youtube

    xabar: list[str] = []
    ogoh: list[str] = []
    end = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
    start = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%d")
    try:
        d = await youtube._get(youtube.ANALYTICS, ids="channel==MINE", startDate=start, endDate=end,
                               dimensions="day", metrics="subscribersGained,subscribersLost")
        rows = d.get("rows") or []
    except Exception as exc:  # noqa: BLE001
        rows = []
        log.info("Nazorat: analitika olinmadi (%s)", exc)
    if rows:
        kun = [int(r[1]) - int(r[2]) for r in rows]
        ort = sum(kun) / len(kun)
        xabar.append(f"Obunachi: oxirgi {len(kun)} kunda {sum(kun):+d} ta, kuniga o'rtacha {ort:.1f}.")
        if ort < 5:
            ogoh.append(f"Obunachi maqsaddan past: kuniga {ort:.1f} (kerak 5-10).")

    # Yangi chiqqan video hali ko'rish yig'magan bo'ladi - faqat bir kundan oshganini o'lchaymiz.
    yosh = datetime.now(timezone.utc) - timedelta(hours=24)
    pishgan = [v for v in vids if v["privacy"] == "public" and (_vaqt(v["published"]) or yosh) < yosh]
    sh = sorted((v for v in pishgan if not v["uzun"]), key=lambda v: -v["views"])[:5]
    uz = sorted((v for v in pishgan if v["uzun"]), key=lambda v: -v["views"])[:5]
    if sh:
        o_rta = sum(v["views"] for v in sh) // len(sh)
        xabar.append(f"Shorts (eng yaxshi 5 tasi) o'rtacha {o_rta} ko'rish.")
        if o_rta < 1500:
            ogoh.append(f"Shorts maqsaddan past: {o_rta} (kerak 1500-5000).")
    if uz:
        o_rta = sum(v["views"] for v in uz) // len(uz)
        xabar.append(f"Uzun video (eng yaxshi 5 tasi) o'rtacha {o_rta} ko'rish.")
        if o_rta < 500:
            ogoh.append(f"Uzun video maqsaddan past: {o_rta} (kerak 500-2000).")
    return xabar, ogoh


# ---------------- 5. kunlik agentlar ishladimi ----------------
async def kechikkan_agentlar(soat: int) -> list[str]:
    """Kechki tekshiruvda bugungi ko'rik va qayta paketlash qilinmagan bo'lsa — o'zi ishga soladi."""
    from . import yt_longform

    if soat < 19:
        return []
    bugun = f"{datetime.now():%Y-%m-%d}"
    st = yt_longform._state()
    out: list[str] = []
    if st.get("reviewed") != bugun:
        try:
            from . import yt_review

            out.append("Ko'rik kechikkan edi — ishga tushirildi: " + (await yt_review.run_once())[:200])
            st = yt_longform._state()
            st["reviewed"] = bugun
            yt_longform._save(P().state, st)
        except Exception as exc:  # noqa: BLE001
            out.append(f"Ko'rikni ishga tushirib bo'lmadi: {exc}"[:180])
    if st.get("repacked") != bugun:
        try:
            from . import yt_repack

            out.append("Qayta paketlash kechikkan edi — ishga tushirildi: " + (await yt_repack.run_once())[:200])
            st = yt_longform._state()
            st["repacked"] = bugun
            yt_longform._save(P().state, st)
        except Exception as exc:  # noqa: BLE001
            out.append(f"Qayta paketlashni ishga tushirib bo'lmadi: {exc}"[:180])
    return out


# ---------------- 6. izohlar ----------------
async def izohlar(vids: list[dict[str, Any]], st: dict[str, Any]) -> list[str]:
    bor = sum(v["comments"] for v in vids if v["privacy"] == "public")
    if not bor:
        return []
    oxirgi = _vaqt(st.get("izoh_vaqt", "")) or datetime(2000, 1, 1, tzinfo=timezone.utc)
    if datetime.now(timezone.utc) - oxirgi < timedelta(hours=IZOH_SOAT):
        return [f"Izoh: kanalda {bor} ta izoh, izohchi yaqinda ishlagan."]
    try:
        from . import yt_community

        res = await yt_community.run_once()
    except Exception as exc:  # noqa: BLE001
        return [f"Izohchi xatosi: {exc}"[:180]]
    st["izoh_vaqt"] = f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%S}"
    return [str(res)[:220]]


# ---------------- 6b. monetizatsiya (YPP) yo'li ----------------
YPP = {"obunachi": 1000, "soat": 4000, "shorts": 10_000_000}


async def ypp(st: dict[str, Any]) -> list[str]:
    """Monetizatsiya shartiga qancha qolganini va hozirgi tezlikda qachon yetishini hisoblaydi.

    Raqamlar YouTube Analytics'dan: uzun videoning tomosha soati (365 kun) va Shorts ko'rishi (90 kun).
    YouTube Studio faqat «mos» ko'rishni sanaydi (masalan, o'chirilgan/yopiq video hisobga kirmaydi),
    shuning uchun bu taxmin - Studio'dagi raqam biroz past bo'lishi mumkin.
    """
    from .integrations import youtube

    hozir = datetime.now(timezone.utc)
    end = hozir.strftime("%Y-%m-%d")
    ch = await youtube.my_channel()
    obun = int(ch.get("subscribers") or 0)
    qiymat: dict[str, float] = {"soat": 0.0, "shorts": 0.0}
    for kun, kalit in ((365, "soat"), (90, "shorts")):
        d = await youtube._get(youtube.ANALYTICS, ids="channel==MINE",
                               startDate=(hozir - timedelta(days=kun)).strftime("%Y-%m-%d"), endDate=end,
                               dimensions="creatorContentType", metrics="views,estimatedMinutesWatched")
        for tur, views, daq in d.get("rows") or []:
            if kalit == "soat" and tur == "videoOnDemand":
                qiymat["soat"] = int(daq) / 60
            if kalit == "shorts" and tur == "shorts":
                qiymat["shorts"] = int(views)

    tarix = st.setdefault("ypp_tarix", {})
    tarix[hozir.strftime("%Y-%m-%d")] = {"obunachi": obun, **qiymat}
    for k in sorted(tarix)[:-30]:
        tarix.pop(k)

    def suret(nom: str) -> str:
        kunlar = sorted(tarix)
        if len(kunlar) < 3:
            return "tezlik hali o'lchanmagan"
        a, b = tarix[kunlar[0]], tarix[kunlar[-1]]
        oraliq = max(1, (datetime.fromisoformat(kunlar[-1]) - datetime.fromisoformat(kunlar[0])).days)
        tez = (b[nom] - a[nom]) / oraliq
        qolgan = YPP[nom] - b[nom]
        if qolgan <= 0:
            return "bajarildi"
        if tez <= 0:
            return "o'smayapti"
        return f"kuniga {tez:,.0f} -> ~{qolgan / tez:,.0f} kunda"

    return [
        f"Monetizatsiya: obunachi {obun}/1000 ({suret('obunachi')}); "
        f"uzun video soati {qiymat['soat']:,.1f}/4000 ({suret('soat')}); "
        f"Shorts ko'rish {qiymat['shorts']:,.0f}/10 mln ({suret('shorts')})."
    ]


# ---------------- 7. boshqa kanalga adashib tushgan video ----------------
_VID = re.compile(r'"([A-Za-z0-9_-]{11})"')
QOLSIN = {"_6pSwh46cCM"}   # egasi «Qolsin» degan, boshqa kanalga tegishli ochiq video — tegilmaydi


def _boshqa_kanal_idlari() -> dict[str, str]:
    """Boshqa kanallar o'z fayllarida yozib qo'ygan video id'lari -> o'sha kanal nomi."""
    out: dict[str, str] = {}
    for c in yt_channels.enabled():
        if c.key == P().key:
            continue
        for f in (c.state, c.shorts_state, c.bank):
            try:
                for vid in _VID.findall(f.read_text(encoding="utf-8")):
                    out[vid] = c.title
            except OSError:
                continue
    return out


async def adashgan(vids: list[dict[str, Any]], st: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Boshqa kanalga tegishli video shu kanalga tushib qolganini topadi (egasi so'ralmaydi).

    Rejadagi bo'lsa — rejadan oladi (yopiq qoladi). Ochiq bo'lsa — faqat xabar qiladi.
    Butunlay o'chirish faqat egasining qarori, shuning uchun bu yerda hech qachon o'chirilmaydi.
    """
    from .integrations import youtube

    begona = _boshqa_kanal_idlari()
    satr: list[str] = []
    og: list[str] = []
    aytilgan = set(st.get("adashgan_aytildi") or [])
    for v in vids:
        egasi = begona.get(v["id"])
        if not egasi or v["id"] in QOLSIN:
            continue
        nom = v["title"][:50]
        if v["publish_at"] and v["privacy"] != "public":
            try:
                await youtube.unschedule(v["id"])
                og.append(f"Adashgan video rejadan olindi ({egasi} kanaliniki): {nom}")
            except Exception as exc:  # noqa: BLE001
                og.append(f"Adashgan videoni rejadan olib bo'lmadi: {nom} — {exc}"[:200])
        elif v["id"] not in aytilgan:
            (og if v["privacy"] == "public" else satr).append(
                f"Boshqa kanalning videosi ({egasi}) shu yerda turibdi, {v['privacy']}: {nom}")
        aytilgan.add(v["id"])
    st["adashgan_aytildi"] = sorted(aytilgan)
    return satr, og


# ---------------- to'liq tekshiruv ----------------
async def run_once(soat: int | None = None) -> str:
    from .integrations import youtube

    if not youtube.connected():
        return "YouTube ulanmagan."
    soat = datetime.now().hour if soat is None else soat
    st = _load()
    vids = await videolar()
    if not vids:
        return "Kanalda video yo'q."

    satrlar: list[str] = []
    ogohlar: list[str] = []

    tuz, og = await kechikkan(vids)
    satrlar += tuz
    ogohlar += og

    nav, og = navbat(vids)
    satrlar += nav
    if any("uzun video" in x for x in og):
        try:
            tz, og2 = await davola_uzun(st)
            satrlar += tz
            og = [x for x in og if "uzun video" not in x] + og2
        except Exception as exc:  # noqa: BLE001
            satrlar.append(f"Navbatni tuzatishda xato: {exc}"[:180])
    else:
        st.pop("uzun_bosh", None)
    ogohlar += og

    try:
        ad, og = await adashgan(vids, st)
        satrlar += ad
        ogohlar += og
    except Exception as exc:  # noqa: BLE001
        satrlar.append(f"Adashgan video tekshiruvi xatosi: {exc}"[:180])

    eski = qoldiq(vids)
    if eski:
        satr = (f"{len(eski)} ta eski nusxa yopiq turibdi (0 ko'rish): "
                + ", ".join(v["title"][:40] for v in eski[:4]))
        # Bir marta aytilgani yana aytilmaydi: nazoratchi video o'chirmaydi, shuning uchun bu
        # ro'yxat egasi qaror qilmaguncha turaveradi - kuniga uch marta eslatish bezor qiladi.
        yangi = [v["id"] for v in eski if v["id"] not in set(st.get("qoldiq_aytildi") or [])]
        (ogohlar if yangi else satrlar).append(satr)
        st["qoldiq_aytildi"] = [v["id"] for v in eski]

    arx, og = await arxivla(vids, st)
    satrlar += arx
    ogohlar += og

    try:
        from . import yt_longform

        satrlar += await yt_longform.retry_thumbnails()
    except Exception as exc:  # noqa: BLE001
        satrlar.append(f"Muqova tekshiruvi xatosi: {exc}"[:180])

    # Maqsaddan pastlik — shoshilinch emas: u kunlar davomida sekin o'zgaradi, shuning uchun
    # kuniga uch marta xabar qilinmaydi, faqat kunlik hisobotga tushadi. Shoshilinch deb
    # faqat buzilgan narsa hisoblanadi: chiqmay qolgan video, bo'shagan navbat, qoldiq nusxa.
    mq, past = await maqsad(vids)
    satrlar += mq + past
    try:
        satrlar += await ypp(st)
    except Exception as exc:  # noqa: BLE001
        satrlar.append(f"Monetizatsiya hisobi olinmadi: {exc}"[:180])

    satrlar += await izohlar(vids, st)
    satrlar += await kechikkan_agentlar(soat)

    st["oxirgi"] = f"{datetime.now():%Y-%m-%d %H:%M}"
    st["ogoh"] = ogohlar
    hisobot = _yoz(satrlar, ogohlar)
    await _egaga(satrlar, ogohlar, st)
    _save(st)
    return hisobot


def _yoz(satrlar: list[str], ogohlar: list[str]) -> str:
    matn = (f"# Nazorat — {P().title} — {datetime.now():%Y-%m-%d %H:%M}\n\n"
            + ("## Diqqat talab qiladi\n" + "\n".join(f"- {x}" for x in ogohlar) + "\n\n" if ogohlar else "")
            + "## Holat\n" + "\n".join(f"- {x}" for x in satrlar) + "\n")
    try:
        f = config.ROOT / "workspace" / "hisobotlar" / f"youtube-nazorat-{P().key}-{datetime.now():%Y-%m-%d}.md"
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open("a", encoding="utf-8") as fh:
            fh.write(matn + "\n")
    except OSError as exc:
        log.info("Nazorat hisoboti yozilmadi: %s", exc)
    return " | ".join(ogohlar + satrlar) or "Hammasi joyida."


async def _egaga(satrlar: list[str], ogohlar: list[str], st: dict[str, Any]) -> None:
    """Ogohlantirish bo'lsa — darhol xabar. Bo'lmasa — kuniga bir marta qisqa holat."""
    bugun = f"{datetime.now():%Y-%m-%d}"
    if not ogohlar and st.get("xabar_kuni") == bugun:
        return
    matn = (f"YouTube nazorat — {P().title}\n\n"
            + ("\n".join(f"- {x}" for x in ogohlar) + "\n\n" if ogohlar else "")
            + "\n".join(satrlar[:8]))
    try:
        from .integrations import telegram

        if await telegram.notify_owner(matn[:3500]):
            st["xabar_kuni"] = bugun
    except Exception as exc:  # noqa: BLE001
        log.info("Nazorat xabari yuborilmadi: %s", exc)


def _keyingi() -> float:
    """Keyingi tekshiruvgacha necha soniya qolganini hisoblaydi."""
    hozir = datetime.now()
    for s in SOATLAR:
        t = hozir.replace(hour=s, minute=0, second=0, microsecond=0)
        if t > hozir:
            return (t - hozir).total_seconds()
    ertaga = (hozir + timedelta(days=1)).replace(hour=SOATLAR[0], minute=0, second=0, microsecond=0)
    return (ertaga - hozir).total_seconds()


async def loop() -> None:
    await asyncio.sleep(900)   # Jarvis to'liq ko'tarilsin
    while True:
        await asyncio.sleep(_keyingi())
        if not enabled():
            continue
        from .integrations import youtube

        for c in yt_channels.enabled():
            try:
                with use_channel(c.key), youtube.use_role(c.role):
                    res = await run_once()
                    _note(f"Nazorat [{c.title}]: {res[:400]}")
            except Exception as exc:  # noqa: BLE001
                log.exception("Nazoratchi xatosi (%s)", c.title)
                _note(f"Nazorat [{c.title}]: XATO {exc}"[:300])
                if "ruxsati bekor" in str(exc):   # egasidan boshqa hech kim tuzata olmaydi — darhol aytiladi
                    await _egaga_bir_marta(f"ruxsat-{c.key}",
                                           f"YouTube — {c.title}: Google ruxsati tugadi, video yuklanmayapti.\n"
                                           "Claude'ga «Google ruxsatini yangila» deb yozing yoki Integratsiyalar → "
                                           "YouTube → «Google bilan kirish» ni bosing.")
        for x in ruxsat_eslatma():
            await _egaga_bir_marta("ruxsat-eslatma-" + x.split(":")[0], "YouTube eslatma: " + x)
