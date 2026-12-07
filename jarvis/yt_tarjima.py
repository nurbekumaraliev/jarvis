"""Tarjimon — videoni eng ko'p to'laydigan davlatlar tiliga o'giradi.

Egasining buyrug'i (2026-11-23): «eng ko'p to'laydigan davlatlarga, ular uchun o'sha tilida videoni
tarjimali qilsin». Reklama eng qimmat davlatlar: Avstraliya, AQSh, Kanada, Buyuk Britaniya, Yangi Zelandiya
(inglizcha — video o'zi shu tilda), Norvegiya, Shveytsariya, Germaniya, Niderlandiya, Daniya, Shvetsiya.
Shuning uchun inglizchadan tashqari tillar: nemis (Germaniya, Shveytsariya, Avstriya), norveg, golland,
fransuz (Shveytsariya, Kanada, Fransiya, Belgiya), shved, dan, yapon.

Nima qiladi (YouTube rasmiy API ruxsat bergan ikki narsa):
  1. SARLAVHA va TAVSIF tarjimasi — YouTube uni tomoshabinning tiliga qarab o'zi ko'rsatadi
     (nemis tomoshabin nemischa sarlavhani ko'radi). Bitta so'rov, hamma til birga.
  2. SUBTITR tarjimasi — uzun videolar uchun, har til alohida subtitr yo'lakchasi.

Nima QILMAYDI va nega:
  - Ovozni boshqa tilda qayta yozib (dublyaj) yuklamaydi: YouTube API qo'shimcha ovoz yo'lakchasi
    yuklashga ruxsat bermaydi (faqat Studio'da qo'lda), alohida video qilib yuklash esa bitta kanalni
    bir necha tilga bo'lib yuboradi — YouTube kanal kim uchunligini tushunmay qoladi.

Kvota: subtitr yuklash qimmat (har biri 400 birlik, kunlik umumiy 10 000). Shuning uchun subtitr faqat
uzun videolarga va kuniga cheklangan miqdorda; Shorts va teaserlarga faqat sarlavha/tavsif tarjimasi.

Manba g'oya: pyvideotrans (github.com/jianchang512/pyvideotrans) — egasi yuborgan Instagram rolikdagi dastur.
U o'rnatilmadi: nutqni tanib-tarjima qilishi bizga kerak emas (ssenariy matni va aniq subtitr o'zimizda bor),
shuning uchun tarjima Jarvisning o'z modeli bilan, tashqi dastursiz qilinadi.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import config, settings
from .yt_autopilot import P, _note

log = logging.getLogger(__name__)

# Sarlavha + tavsif tarjima qilinadigan tillar (arzon: bitta so'rov).
LOKAL_TILLAR = {"de": "German", "no": "Norwegian (Bokmal)", "nl": "Dutch", "fr": "French",
                "sv": "Swedish", "da": "Danish", "ja": "Japanese"}
# Subtitr yo'lakchasi qo'shiladigan tillar (qimmat: har biri 400 birlik) — eng ko'p to'laydiganlari.
SUBTITR_TILLARI = {"de": "Deutsch", "no": "Norsk", "nl": "Nederlands", "fr": "Français"}

LOKAL_BIR_YURISH = 4        # bir tekshiruvda nechta videoning sarlavha/tavsifi tarjima qilinadi
SUBTITR_KUNLIK = 4          # bir kanalda kuniga nechta subtitr yo'lakchasi yuklanadi (4 x 400 = 1600 birlik)
OLDINGA_SOAT = 30           # shuncha soat ichida chiqadigan videolar tarjima qilinadi
ORQAGA_KUN = 3              # va oxirgi shuncha kunda chiqqanlari
BO_LAK = 50                 # subtitr bir so'rovda shuncha qatordan tarjima qilinadi
SRT_BIR_YURISH = 4          # bir tekshiruvda nechta tarjima subtitr FAYLI tayyorlanadi (kvota sarflanmaydi)
DUBLYAJ_BIR_YURISH = 2      # bir tekshiruvda nechta ovoz yo'lakchasi yasaladi (har biri ~2 daqiqa)

LOKAL_QOIDA = """You are a professional YouTube localizer. Translate the TITLE and the DESCRIPTION into every
target language listed.
Rules:
- Natural, native phrasing a local creator would use. Not word-for-word.
- Keep proper names, numbers and units exactly as given. Add nothing that is not in the original.
- Keep every URL, @handle and #hashtag exactly as it is and in the same place.
- Title: at most 95 characters and it must keep its hook. If the original ends with #Shorts, the
  translation ends with #Shorts too.
- Keep the description's line breaks.
Return ONLY JSON, one object per language code:
{"<code>": {"title": "...", "description": "..."}, ...}"""

SUBTITR_QOIDA = """You translate subtitles from English into {til}.
Input: a JSON object of numbered subtitle lines ("1", "2", ...), in order. They are fragments of one
continuous narration.
Output: a JSON object with EXACTLY the same keys; the value of key N is the translation of line N.
Translate so the fragments read naturally one after another, but NEVER merge, split, drop or reorder lines:
every key must be present and every value non-empty.
Keep names and numbers. Keep each line short enough to read as a subtitle.
Return ONLY the JSON object."""


def yoqilganmi() -> bool:
    from . import sifat

    return sifat.yoqilganmi("tarjima")


def _tillar(kalit: str, standart: dict[str, str]) -> dict[str, str]:
    """Egasi sozlamadan o'zgartira oladi: integrations.youtube.tarjima_tillari / tarjima_subtitr."""
    q = (settings.get("integrations", "youtube") or {}).get(kalit)
    if isinstance(q, list) and q:
        return {str(k): standart.get(str(k), LOKAL_TILLAR.get(str(k), str(k))) for k in q}
    return standart


def _holat_fayl():
    return config.DATA / f"youtube-tarjima-{P().key}.json"


def _yukla() -> dict[str, Any]:
    try:
        return json.loads(_holat_fayl().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"lokal": {}, "subtitr": {}, "kun": {}}


def _saqla(st: dict[str, Any]) -> None:
    f = _holat_fayl()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def _json(matn: str, ochuvchi: str) -> Any:
    yopuvchi = "}" if ochuvchi == "{" else "]"
    a, b = matn.find(ochuvchi), matn.rfind(yopuvchi)
    if a < 0 or b <= a:
        return None
    try:
        return json.loads(matn[a:b + 1])
    except json.JSONDecodeError:
        return None


# ---------------------------------------------------------------- qaysi videolar
def nomzodlar() -> list[dict[str, Any]]:
    """Yaqinda chiqqan yoki tez orada chiqadigan videolar: {id, uzun, srt}."""
    from . import yt_autopilot, yt_longform

    hozir = datetime.now(timezone.utc)
    lo, hi = hozir - timedelta(days=ORQAGA_KUN), hozir + timedelta(hours=OLDINGA_SOAT)

    def ichida(iso: str) -> bool:
        try:
            t = datetime.strptime((iso or "")[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
        except ValueError:
            return False
        return lo <= t <= hi

    out: list[dict[str, Any]] = []
    for stem, rec in (yt_longform._state().get("done") or {}).items():
        if not rec.get("id") or not ichida(rec.get("publish_at", "")):
            continue
        srt = None
        if rec.get("path"):
            nom = Path(rec["path"]).with_suffix(".en.srt")
            srt = nom if nom.exists() else None
        out.append({"id": rec["id"], "uzun": True, "srt": srt, "vaqt": rec.get("publish_at", ""),
                    "video": Path(rec["path"]) if rec.get("path") else None, "nom": stem})
        if rec.get("teaser"):
            out.append({"id": rec["teaser"], "uzun": False, "srt": None, "vaqt": rec.get("publish_at", "")})
    for stem, rec in (yt_autopilot.load_state().get("done") or {}).items():
        if rec.get("id") and ichida(rec.get("publish_at") or rec.get("uploaded") or ""):
            out.append({"id": rec["id"], "uzun": False, "srt": None, "vaqt": rec.get("publish_at", "")})
    out.sort(key=lambda v: v["vaqt"])        # eng yaqin chiqadigani birinchi
    return out


# ---------------------------------------------------------------- 1. sarlavha va tavsif
def _bo_l(tavsif: str) -> tuple[str, str]:
    """Tavsifni ikkiga bo'ladi: tarjima qilinadigan boshi va o'zgarmaydigan oxiri (manbalar, mualliflar)."""
    m = re.search(r"(?im)^.*(image/video credits|credits \(|sources:|^sources\b|kod manbasi).*$", tavsif)
    bosh, oxir = (tavsif[:m.start()], tavsif[m.start():]) if m else (tavsif, "")
    if len(bosh) > 1200:
        kes = bosh.rfind("\n\n", 0, 1200)
        kes = kes if kes > 200 else 1200
        bosh, oxir = bosh[:kes], bosh[kes:] + oxir
    return bosh.rstrip(), oxir


def _yaroqli(asl_nom: str, asl_bosh: str, t: dict[str, Any]) -> bool:
    """Tarjima yuklashga yaroqlimi: bo'sh emas, uzun emas, havolalar yo'qolmagan, inglizchaning o'zi emas."""
    nom, tav = str(t.get("title") or "").strip(), str(t.get("description") or "").strip()
    if not nom or len(nom) > 100 or nom.lower() == asl_nom.lower():
        return False
    if asl_nom.lower().rstrip().endswith("#shorts") and "#shorts" not in nom.lower():
        return False
    return tav.count("http") == asl_bosh.count("http") and bool(tav)


async def lokal_tarjima(nom: str, tavsif: str) -> dict[str, dict[str, str]]:
    """Sarlavha va tavsifni hamma tilga o'giradi. Qaytaradi: {til: {title, description}} — faqat yaroqlilari."""
    from .yt_longform import _llm

    tillar = _tillar("tarjima_tillari", LOKAL_TILLAR)
    bosh, oxir = _bo_l(tavsif)
    user = ("TARGET LANGUAGES: " + ", ".join(f"{k} = {v}" for k, v in tillar.items())
            + f"\n\nTITLE:\n{nom}\n\nDESCRIPTION:\n{bosh}")
    data = _json(await _llm(LOKAL_QOIDA, user, 0.3), "{")
    if not isinstance(data, dict):
        return {}
    out = {}
    for til in tillar:
        t = data.get(til)
        if isinstance(t, dict) and _yaroqli(nom, bosh, t):
            out[til] = {"title": str(t["title"]).strip()[:100],
                        "description": (str(t["description"]).strip() + ("\n\n" + oxir.strip() if oxir.strip() else ""))[:5000]}
    return out


# ---------------------------------------------------------------- 2. subtitr
def srt_o_qi(matn: str) -> list[tuple[str, str]]:
    """SRT → [(vaqt qatori, matn)]."""
    out = []
    for blok in re.split(r"\n\s*\n", matn.strip()):
        qator = [q for q in blok.splitlines() if q.strip()]
        if len(qator) >= 3 and "-->" in qator[1]:
            out.append((qator[1].strip(), " ".join(q.strip() for q in qator[2:])))
        elif len(qator) >= 2 and "-->" in qator[0]:
            out.append((qator[0].strip(), " ".join(q.strip() for q in qator[1:])))
    return out


def _o_ra(matn: str, eni: int = 42) -> str:
    """Uzun qatorni ikki qatorga bo'ladi (subtitr ekranga sig'sin)."""
    if len(matn) <= eni or " " not in matn:
        return matn
    kes = matn.rfind(" ", 0, len(matn) // 2 + 8)
    return matn if kes <= 0 else matn[:kes] + "\n" + matn[kes + 1:]


async def _bo_lak_tarjima(bo_lak: list[str], til_nomi: str) -> list[str] | None:
    """Bir bo'lak qatorni tarjima qiladi. Qatorlar RAQAMLANGAN holda yuboriladi va raqami bilan qaytadi —
    shunda model ikki qatorni qo'shib yuborsa yoki birini tashlab ketsa darhol bilinadi.
    Baribir buzsa, bo'lak ikkiga bo'linib qayta uriniladi: zaxira (kuchsizroq) model 50 qatorda adashadi,
    25 yoki 12 qatorda esa to'g'ri ishlaydi. (Birinchi haqiqiy yugurishda golland va fransuz aynan
    shu sabab chiqmagan edi.)"""
    from .yt_longform import _llm

    kirish = json.dumps({str(n): m for n, m in enumerate(bo_lak, 1)}, ensure_ascii=False)
    for _urinish in range(2):
        javob = _json(await _llm(SUBTITR_QOIDA.format(til=til_nomi), kirish, 0.2), "{")
        if isinstance(javob, dict):
            qator = [str(javob.get(str(n)) or "").strip() for n in range(1, len(bo_lak) + 1)]
            if all(qator):
                return qator
    if len(bo_lak) < 12:
        return None
    yarim = len(bo_lak) // 2
    chap = await _bo_lak_tarjima(bo_lak[:yarim], til_nomi)
    o_ng = await _bo_lak_tarjima(bo_lak[yarim:], til_nomi) if chap is not None else None
    return None if chap is None or o_ng is None else chap + o_ng


async def srt_tarjima(srt: Path, til: str, til_nomi: str) -> Path | None:
    """Inglizcha SRT ni tarjima qiladi. Qatorlar soni bir xil chiqmasa — None (qiyshiq subtitr yuklanmaydi)."""
    qatorlar = srt_o_qi(srt.read_text(encoding="utf-8", errors="replace"))
    if len(qatorlar) < 5:
        return None
    tayyor = srt.with_name(srt.name.replace(".en.srt", f".{til}.srt"))
    if tayyor.exists():      # oldin tarjima qilingan (masalan yuklash kvota tufayli qolgan) — qayta so'ramaymiz
        try:
            if len(srt_o_qi(tayyor.read_text(encoding="utf-8", errors="replace"))) == len(qatorlar):
                return tayyor
        except OSError:
            pass
    tarjima: list[str] = []
    for i in range(0, len(qatorlar), BO_LAK):
        natija = await _bo_lak_tarjima([m for _, m in qatorlar[i:i + BO_LAK]], til_nomi)
        if natija is None:
            _note(f"Tarjima: {srt.stem} → {til}: qatorlar soni mos kelmadi, bu til o'tkazib yuborildi.")
            return None
        tarjima += natija
    bloklar = [f"{n}\n{vaqt}\n{_o_ra(matn)}\n" for n, ((vaqt, _), matn) in enumerate(zip(qatorlar, tarjima), 1)]
    out = srt.with_name(srt.name.replace(".en.srt", f".{til}.srt"))
    out.write_text("\n".join(bloklar), encoding="utf-8")
    return out


# ---------------------------------------------------------------- yugurish
async def run_once() -> str:
    from . import yt_captions
    from .integrations import youtube

    if not yoqilganmi():
        return "Tarjimon o'chirilgan (sifat nazorati)."
    if not youtube.connected():
        return "YouTube ulanmagan."
    st = _yukla()
    st.setdefault("lokal", {})
    st.setdefault("subtitr", {})
    bugun = f"{datetime.now():%Y-%m-%d}"
    if (st.get("kun") or {}).get("sana") != bugun:
        st["kun"] = {"sana": bugun, "subtitr": 0}
    vids = nomzodlar()
    hisob = {"lokal": 0, "subtitr": 0}
    xabar: list[str] = []

    # Kunlik limit: tarjima — ixtiyoriy ish. Video chiqarishga kerak bo'ladigan zaxiradan ORTGAN limit
    # bo'lsagina YouTube'ga yuklaydi (jarvis/yt_kvota.py). Fayl tayyorlash va dublyaj limit yemaydi.
    from . import yt_kvota

    # 1) sarlavha + tavsif
    kerak = [v for v in vids if v["id"] not in st["lokal"]][:LOKAL_BIR_YURISH]
    if kerak and not yt_kvota.ortiqcha_bormi("yozish"):
        xabar.append("sarlavha tarjimasi kutmoqda (limit video chiqarishga saqlandi)")
        kerak = []
    if kerak:
        try:
            data = await youtube._get(f"{youtube.API}/videos", part="snippet", id=",".join(v["id"] for v in kerak))
        except Exception as exc:  # noqa: BLE001
            # YouTube javob bermasa (masalan kunlik limit) — faqat shu qadam qoladi; subtitr fayli va
            # dublyaj YouTube'siz ham tayyorlanaveradi
            xabar.append(f"video ma'lumoti olinmadi ({exc})"[:120])
            data = {}
        for it in data.get("items", []):
            sn = it["snippet"]
            try:
                lok = await lokal_tarjima(sn.get("title", ""), sn.get("description", ""))
            except Exception as exc:  # noqa: BLE001
                xabar.append(f"Tarjima xatosi (sarlavha {it['id']}): {exc}"[:160])
                continue
            if len(lok) < 2:            # model javob bermadi — keyingi tekshiruvda qayta urinadi
                continue
            if not yt_kvota.ortiqcha_bormi("yozish"):
                break
            try:
                await youtube._send("PUT", f"{youtube.API}/videos", {"part": "localizations"},
                                    {"id": it["id"], "localizations": lok})
            except Exception as exc:  # noqa: BLE001
                xabar.append(f"Tarjima xatosi (yuklash {it['id']}): {exc}"[:160])
                if "quota" in str(exc).lower():
                    break
                continue
            st["lokal"][it["id"]] = {"sana": bugun, "tillar": sorted(lok)}
            hisob["lokal"] += 1
            _saqla(st)

    # 2a) tarjima subtitr FAYLLARI — YouTube kvotasi kerak emas, dublyaj ham shulardan yasaladi
    sub_tillar = _tillar("tarjima_subtitr", SUBTITR_TILLARI)
    tayyorlandi = 0
    for v in vids:
        if not v["uzun"] or not v["srt"]:
            continue
        for til, nomi in sub_tillar.items():
            if tayyorlandi >= SRT_BIR_YURISH:
                break
            if v["srt"].with_name(v["srt"].name.replace(".en.srt", f".{til}.srt")).exists():
                continue
            try:
                if await srt_tarjima(v["srt"], til, LOKAL_TILLAR.get(til, nomi)):
                    tayyorlandi += 1
            except Exception as exc:  # noqa: BLE001
                xabar.append(f"Tarjima xatosi (subtitr fayli {til}): {exc}"[:160])

    # 2) subtitr — faqat uzun videolar, kunlik chegara bilan
    to_xta = False
    for v in vids:
        if to_xta or not v["uzun"] or not v["srt"]:
            continue
        bor = st["subtitr"].setdefault(v["id"], {})
        for til, nomi in sub_tillar.items():
            if til in bor:
                continue
            if st["kun"]["subtitr"] >= SUBTITR_KUNLIK:
                to_xta = True
                break
            if not yt_kvota.ortiqcha_bormi("subtitr"):
                xabar.append("tarjima subtitr kutmoqda (limit video chiqarishga saqlandi)")
                to_xta = True
                break
            try:
                fayl = await srt_tarjima(v["srt"], til, LOKAL_TILLAR.get(til, nomi))
            except Exception as exc:  # noqa: BLE001
                xabar.append(f"Tarjima xatosi (subtitr {til}): {exc}"[:160])
                continue
            if not fayl:
                continue
            res = await yt_captions.upload(v["id"], fayl, name=nomi, language=til)
            if res != "ok":
                xabar.append(f"Subtitr {til} yuklanmadi: {res}"[:160])
                if "quota" in res.lower():
                    to_xta = True
                    break
                continue
            bor[til] = bugun
            st["kun"]["subtitr"] += 1
            hisob["subtitr"] += 1
            _saqla(st)
    # 3) dublyaj — boshqa tildagi ovoz fayli. YouTube'ga yuklanmaydi (API ruxsat bermaydi):
    #    egasi Studio'da qo'lda qo'yishi uchun workspace\dublyaj papkasiga yig'iladi.
    from . import yt_dublyaj

    st.setdefault("dublyaj", {})
    hisob["dublyaj"] = 0
    for v in vids:
        if not v["uzun"] or not v["srt"] or not v.get("video") or not v["video"].exists():
            continue
        bor = st["dublyaj"].setdefault(v["id"], {})
        for til in sub_tillar:
            if hisob["dublyaj"] >= DUBLYAJ_BIR_YURISH:
                break
            tsrt = v["srt"].with_name(v["srt"].name.replace(".en.srt", f".{til}.srt"))
            if til in bor or til not in yt_dublyaj.OVOZLAR or not tsrt.exists():
                continue
            out = yt_dublyaj.joy(P().title, v.get("nom") or v["video"].stem, til)
            try:
                res = await yt_dublyaj.yasash(v["video"], tsrt, til, out)
            except Exception as exc:  # noqa: BLE001
                xabar.append(f"Tarjima xatosi (dublyaj {til}): {exc}"[:160])
                continue
            if not res.get("ok"):
                xabar.append(f"Dublyaj {til} chiqmadi: {res.get('sabab')}"[:160])
                continue
            bor[til] = {"fayl": str(out), "sana": bugun, "tezlik": res.get("tezlik_o_rta")}
            hisob["dublyaj"] += 1
            _saqla(st)
    _saqla(st)
    if hisob["lokal"] or hisob["subtitr"] or hisob["dublyaj"]:
        _note(f"Tarjima: {hisob['lokal']} ta videoning sarlavha/tavsifi, {hisob['subtitr']} ta subtitr yo'lakchasi, "
              f"{hisob['dublyaj']} ta dublyaj fayli.")
    return (f"Tarjima: sarlavha/tavsif {hisob['lokal']} ta video, subtitr {hisob['subtitr']} ta yo'lakcha, "
            f"dublyaj {hisob['dublyaj']} ta fayl"
            + ("; " + "; ".join(xabar[:3]) if xabar else "."))


def holat_matni() -> str:
    st = _yukla()
    return (f"Tarjima qilingan: {len(st.get('lokal') or {})} ta videoning sarlavha/tavsifi, "
            f"{sum(len(v) for v in (st.get('subtitr') or {}).values())} ta subtitr yo'lakchasi, "
            f"{sum(len(v) for v in (st.get('dublyaj') or {}).values())} ta dublyaj fayli (workspace/dublyaj papkasida). "
            f"Tillar: {', '.join(_tillar('tarjima_tillari', LOKAL_TILLAR))}; subtitr: "
            f"{', '.join(_tillar('tarjima_subtitr', SUBTITR_TILLARI))}. " + _kvota_matni())


def _kvota_matni() -> str:
    try:
        from . import yt_kvota

        return yt_kvota.holat_matni()
    except Exception:  # noqa: BLE001
        return ""
