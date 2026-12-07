"""Sifat nazorati bo'limi — har agent nima qilganini VA natijasini tekshiradi.

Egasining buyrug'i (2026-11-23): «addel kachistva qo'sh, u hamma ishni tekshirsin — nimalar qildi va
natijalarini tekshirsin. Programma bo'ladimi, ovoz yozishimi, YouTube videolar — hammasini. Agar kerak
bo'lsa mandan so'ramasdan agentni ishdan haydab, o'rniga yangi tajribali agent olsin.»

Ikki qavat tekshiruv:

  1-QAVAT — TEXNIK (har yugurishda, darhol javob beradi).
     Agent ishi FIZIK jihatdan yaroqlimi: video fayl ochiladimi, ovoz oqimi bormi, jim emasmi,
     qirqilmaganmi, muqova bormi va o'lchami to'g'rimi, ssenariy yetarli uzunmi, teglar joyidami,
     video TO'G'RI kanalga ketganmi, jurnalda shu agentning xatosi bormi.
     Bu yerda «buzilgan» chiqsa — agent DARHOL ishdan bo'shatiladi (o'chiriladi) va egaga xabar ketadi.

  2-QAVAT — NATIJA (kunlar davomida to'planadi).
     Agent ishi HAQIQATDA ishladimi: uning chiqargan videolari soatiga qancha ko'rish oldi, kanal
     medianasidan past emasmi. Bitta videoga qarab hukm chiqarilmaydi — kamida `MIN_NAMUNA` ta kerak.
     Ketma-ket `ZAIF_CHEGARA` marta zaif chiqsa — agentning ISH USULI almashtiriladi (variant).

«Agentni almashtirish» nima degani. Agentlar — Python modullari; ularni o'z-o'zidan qayta yozish
xavfli (kanalga video chiqaradigan kodni nazoratsiz o'zgartirish). Shuning uchun almashtirish REAL va
XAVFSIZ shaklda qilinadi: har yozuvchi agentning bir nechta ISH USULI (variant) ro'yxatga olingan;
sifat bo'limi haqiqiy YouTube raqamiga qarab yomonini tashlab, boshqasiga o'tadi. Bu — `yt_repack`
sarlavhani almashtirib, 4 kundan keyin yomonlashsa qaytargani bilan bir xil usul.
Varianti yo'q agent uchun sifat bo'limi faqat o'chira oladi va egaga aytadi — o'ylab topmaydi.

HECH QACHON o'zi: video o'chirmaydi, kanal sozlamasini o'zgartirmaydi, yangi kod yozmaydi.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import config, settings, yt_channels
from .yt_autopilot import P, use_channel

log = logging.getLogger(__name__)

YAXSHI, ZAIF, BUZILGAN = "yaxshi", "zaif", "buzilgan"

MIN_NAMUNA = 4          # natija bo'yicha hukm chiqarish uchun kamida shuncha video kerak
ZAIF_CHEGARA = 2        # ketma-ket shuncha marta zaif chiqsa — ish usuli almashtiriladi
YETUK_SOAT = 20         # bundan yosh video natija hisobiga kirmaydi
TEKSHIR_KUN = 7         # oxirgi shuncha kunlik ish tekshiriladi

# Ovoz chegaralari (dBFS). Jim ham, qirqilgan ham yaroqsiz.
OVOZ_MIN, OVOZ_MAX = -38.0, -9.0
QIRQILISH = -0.3        # max_volume shundan baland bo'lsa — ovoz qirqilgan

# ---------------------------------------------------------------- agentlar ro'yxati
# o_chirish: sozlamadagi kalit. None — bu agentni o'chirib bo'lmaydi (usiz kanal to'xtaydi),
# unday agent buzilsa sifat bo'limi faqat egaga qattiq ogohlantirish yuboradi.
AGENTLAR: dict[str, dict[str, Any]] = {
    "shorts_yozuvchi": {"nom": "Shorts ssenariy yozuvchisi", "o_chirish": None, "variantli": True},
    "uzun_yozuvchi": {"nom": "Uzun video ssenariy yozuvchisi", "o_chirish": None, "variantli": True},
    "montajchi": {"nom": "Montajchi (video yasovchi)", "o_chirish": None, "variantli": False},
    "ovozchi": {"nom": "Diktor ovozi (Kokoro)", "o_chirish": None, "variantli": False},
    "muqovachi": {"nom": "Muqova chizuvchi", "o_chirish": None, "variantli": False},
    "teaserchi": {"nom": "Teaser Shorts yasovchi", "o_chirish": "teaser", "variantli": False},
    "izohchi": {"nom": "Izohlarga javob beruvchi", "o_chirish": "izohchi", "variantli": False},
    "qayta_paketlovchi": {"nom": "Sarlavha/muqova almashtiruvchi", "o_chirish": "repack", "variantli": False},
    "ko_rikchi": {"nom": "Kunlik ko'rikchi", "o_chirish": "review", "variantli": False},
    "o_sishchi": {"nom": "O'sish agenti (ko'prik izohlari)", "o_chirish": "auto_comments", "variantli": False},
    "tarjimon": {"nom": "Tarjimon (boshqa tillar)", "o_chirish": "tarjima", "variantli": False},
    "qidiruvchi": {"nom": "Qidiruv bo'yicha mavzu topuvchi", "o_chirish": "qidiruv", "variantli": False},
    "yangilikchi": {"nom": "Yangilik kuzatuvchi (tezkor Shorts)", "o_chirish": "yangilik", "variantli": False},
    "ushlovchi": {"nom": "Tomoshabin qayerda ketishini o'lchovchi", "o_chirish": "ushlash", "variantli": False},
    "tarqatuvchi": {"nom": "Boshqa tarmoqlarga tayyorlovchi", "o_chirish": "tarqatish", "variantli": False},
}

# Yozuvchi agentlarning ISH USULLARI. Variant — ssenariy qoidasiga qo'shiladigan aniq ko'rsatma,
# kod emas. Sifat bo'limi haqiqiy ko'rish raqamiga qarab ularni almashtiradi.
VARIANTLAR: dict[str, dict[str, str]] = {
    "shorts_yozuvchi": {
        "fakt": "HOOK STYLE FOR THIS BATCH: open on the single most shocking FACT - a number, a death "
                "toll, an impossible detail - stated flatly in the first sentence, before any context.",
        "savol": "HOOK STYLE FOR THIS BATCH: open on a QUESTION the viewer cannot answer and badly wants "
                 "answered. State the question in the first sentence; give the first piece of the answer second.",
        "qarama_qarshi": "HOOK STYLE FOR THIS BATCH: open on a CONTRADICTION - two facts that cannot both be "
                         "true. Say both in the first two sentences and let the tension pull the viewer in.",
    },
    "uzun_yozuvchi": {
        "voqea": "COLD OPEN STYLE FOR THIS BATCH: begin inside the moment of failure - a specific person, "
                 "a specific second, what they saw and heard. Context comes after, never before.",
        "raqam": "COLD OPEN STYLE FOR THIS BATCH: begin with the number that makes the story impossible to "
                 "ignore, then immediately show the small decision that produced it.",
    },
}


def yoqilganmi(kalit: str) -> bool:
    """Agent ishga yoqilganmi. Sozlamada yozilmagan bo'lsa — yoqilgan hisoblanadi.

    Sifat bo'limi aynan shu kalitni false qilib agentni ishdan bo'shatadi, shuning uchun
    HAR o'chiriladigan agent o'z ishini boshlashdan oldin shuni so'rashi SHART —
    aks holda «ishdan bo'shatish» qog'ozda qoladi, agent esa ishlayveradi.
    """
    val = settings.get("integrations", "youtube", kalit)
    return True if val is None else bool(val)


@dataclass
class Hukm:
    agent: str
    baho: str = YAXSHI
    dalil: list[str] = field(default_factory=list)
    amal: str = ""
    qattiq: bool = False     # ish YAROQSIZ (ovoz yo'q, boshqa kanal, teg sizgan) — yumshoq kamchilikdan farqi

    @property
    def nom(self) -> str:
        return AGENTLAR.get(self.agent, {}).get("nom", self.agent)

    def kamchilik(self, matn: str, qattiq: bool = True) -> None:
        """Topilgan nuqsonni yozadi. Qattiq nuqson — «buzilgan», yumshog'i — «zaif»."""
        self.dalil.append(matn)
        if qattiq:
            self.qattiq = True
        elif self.baho == YAXSHI:
            self.baho = ZAIF


# ---------------------------------------------------------------- holat
def _holat_fayl():
    return config.DATA / f"sifat-{P().key}.json"


def _yukla() -> dict[str, Any]:
    try:
        return json.loads(_holat_fayl().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"agentlar": {}}


def _saqla(st: dict[str, Any]) -> None:
    f = _holat_fayl()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def _agent_holat(st: dict[str, Any], agent: str) -> dict[str, Any]:
    return st.setdefault("agentlar", {}).setdefault(
        agent, {"variant": "", "zaif_ketma_ket": 0, "tarix": {}, "o_chirilgan": False})


def variant(agent: str) -> str:
    """Shu agent hozir qaysi ish usulida ishlayapti. Yozuvchilar shuni so'raydi."""
    v = _agent_holat(_yukla(), agent).get("variant") or ""
    turlar = VARIANTLAR.get(agent) or {}
    return v if v in turlar else (next(iter(turlar), "") if turlar else "")


def variant_bloki(agent: str) -> str:
    """Ssenariy qoidasiga qo'shiladigan matn. Variant yo'q bo'lsa — bo'sh."""
    v = variant(agent)
    return (VARIANTLAR.get(agent) or {}).get(v, "")


# ---------------------------------------------------------------- texnik o'lchovlar
async def _ovoz_darajasi(path: Path) -> tuple[float, float] | None:
    """Faylning o'rtacha va eng baland ovozini (dBFS) qaytaradi. ffmpeg yo'q bo'lsa — None."""
    exe = shutil.which("ffmpeg")
    if not exe or not path.exists():
        return None
    proc = await asyncio.create_subprocess_exec(
        exe, "-nostdin", "-i", str(path), "-af", "volumedetect", "-f", "null", "-",
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        _, err = await asyncio.wait_for(proc.communicate(), timeout=180)
    except asyncio.TimeoutError:
        proc.kill()
        return None
    matn = err.decode("utf-8", errors="replace")
    o_rta = re.search(r"mean_volume:\s*(-?\d+(?:\.\d+)?) dB", matn)
    eng = re.search(r"max_volume:\s*(-?\d+(?:\.\d+)?) dB", matn)
    if not o_rta or not eng:
        return None
    return float(o_rta.group(1)), float(eng.group(1))


async def _video_tekshir(path: Path, uzunmi: bool) -> list[str]:
    """Video faylning o'zi yaroqlimi. Bo'sh ro'yxat = hammasi joyida."""
    from .tools.media import duration_of, probe

    if not path.exists():
        return [f"video fayl yo'q: {path.name}"]
    info = await probe(path)
    if not info:
        return []                      # ffprobe yo'q — tekshirib bo'lmaydi, ayblamaymiz
    turlar = {s.get("codec_type") for s in info.get("streams") or []}
    xato = []
    if "video" not in turlar:
        xato.append(f"{path.name}: video oqimi yo'q")
    if "audio" not in turlar:
        xato.append(f"{path.name}: OVOZ OQIMI YO'Q")
    davom = duration_of(info)
    if uzunmi and not (6 * 60 <= davom <= 20 * 60):
        xato.append(f"{path.name}: uzunligi {davom / 60:.1f} daqiqa (kutilgan 6-20)")
    if not uzunmi and not (10 <= davom <= 75):
        xato.append(f"{path.name}: uzunligi {davom:.0f} soniya (kutilgan 10-75)")
    kadr = next((s for s in info.get("streams") or [] if s.get("codec_type") == "video"), {})
    w, h = kadr.get("width") or 0, kadr.get("height") or 0
    if w and h:
        tik = h > w
        if uzunmi and tik:
            xato.append(f"{path.name}: uzun video TIK formatda ({w}x{h})")
        if not uzunmi and not tik:
            xato.append(f"{path.name}: Shorts YOTIQ formatda ({w}x{h})")
    return xato


def _muqova_tekshir(papka: Path) -> list[str]:
    f = papka / "thumbnail.jpg"
    if not f.exists():
        return []                       # Shorts uchun muqova shart emas
    xato = []
    o_lcham = f.stat().st_size
    if o_lcham > 2 * 1024 * 1024:
        xato.append(f"muqova juda katta ({o_lcham // 1024} KB, YouTube chegarasi 2 MB)")
    try:
        from PIL import Image

        with Image.open(f) as im:
            if im.width < 1280 or im.height < 720:
                xato.append(f"muqova kichik ({im.width}x{im.height}, kerak 1280x720)")
    except Exception:  # noqa: BLE001
        xato.append("muqova ochilmadi (fayl buzuq bo'lishi mumkin)")
    return xato


# Agentning aybi BO'LMAGAN xatolar: internet uzilishi, YouTube kunlik limiti, server band.
# Bular uchun agent ishdan bo'shatilmaydi — birinchi sinovda o'sish agenti aynan shu sabab
# (YouTube kvotasi tugagani) uchun nohaq «buzilgan» deb topilgan edi.
VAQTINCHA = ("quota", "429", "timeout", "timed out", "connecterror", "connect_tcp", "getaddrinfo",
             "temporarily", " 502", " 503", "readerror", "remoteprotocolerror", "uploadlimitexceeded",
             "exceeded the number of videos", "_connect(")

# Shu paytda yakuniy ovoz miksiga cheklagich qo'shildi (tools/media.py). Undan OLDIN yasalgan videolar
# 0 dB ga urilishi ma'lum — ular qayta-qayta ayblanmaydi, faqat yangi yasalganlari tekshiriladi.
CHEKLAGICH_VAQT = datetime(2026, 11, 23, 12, 0)


def _jurnal_xatolari(soat: int = 24) -> dict[str, int]:
    """Oxirgi sutkadagi jurnal xatolarini agentlar bo'yicha sanaydi (vaqtinchalik xatolarsiz)."""
    kalitlar = {"shorts_yozuvchi": ("Shorts yozuvchi xatosi", "Shorts yozuvchi: xato"),
                "uzun_yozuvchi": ("ssenariy xatosi",),
                "montajchi": ("Teaser yasalmadi", "Video yasalmadi", "montaj xatosi"),
                "muqovachi": ("Muqova xatosi", "muqova qo'yilmadi"),
                "teaserchi": ("Teaser qayta urinish xatosi", "Teaser xatosi"),
                "izohchi": ("Izohchi xatosi",),
                "qayta_paketlovchi": ("Qayta paketlash xatosi",),
                "ko_rikchi": ("Ko'rik xatosi",),
                "o_sishchi": ("O'sish tsikli xatosi",),
                "tarjimon": ("Tarjima xatosi",),
                "qidiruvchi": ("Qidiruv xatosi",),
                "yangilikchi": ("Yangilik tsikli xatosi",),
                "ushlovchi": ("Ushlab qolish xatosi",),
                "tarqatuvchi": ("Tarqatish xatosi",)}
    chegara = datetime.now() - timedelta(hours=soat)
    sanoq = {k: 0 for k in kalitlar}
    sanali = re.compile(r"(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2})")
    for fayl in (P().shorts_log, config.DATA / "jarvis.log"):
        try:
            satrlar = fayl.read_text(encoding="utf-8", errors="replace").splitlines()[-4000:]
        except OSError:
            continue
        for i, s in enumerate(satrlar):
            sana = sanali.match(s)
            if not sana:
                continue                # sanasiz satr — oldingi yozuvning davomi (traceback)
            try:
                if datetime.strptime(sana.group(1).replace("T", " "), "%Y-%m-%d %H:%M") < chegara:
                    continue
            except ValueError:
                continue
            for agent, belgilar in kalitlar.items():
                if not any(b.lower() in s.lower() for b in belgilar):
                    continue
                # xatoning SABABI ko'pincha keyingi satrlarda (traceback) — keyingi sanali satrgacha o'qiymiz
                davomi = [s]
                for keyingi in satrlar[i + 1:i + 80]:
                    if sanali.match(keyingi):
                        break
                    davomi.append(keyingi)
                matn = " ".join(davomi).lower()
                if any(v in matn for v in VAQTINCHA):
                    continue            # internet yoki YouTube limiti — agentning aybi emas
                # 2026-12-06: «o'chirilgan (sifat nazorati)» — agent ishlamagani, buzgani emas. Buni ayb deb sanash
                # haydalgan agentni abadiy qamab qo'yardi (teaserchi 23.11 dan beri shu tuzoqda edi).
                # Google ruxsati tugashi ham agentning aybi emas.
                if "sifat nazorati" in matn or "ruxsati bekor" in matn:
                    continue
                sanoq[agent] += 1
    return sanoq


# ---------------------------------------------------------------- 1-qavat: texnik tekshiruv
async def texnik(vids: list[dict[str, Any]]) -> dict[str, Hukm]:
    """Oxirgi kunlarda yasalgan ishlarni fizik jihatdan tekshiradi."""
    from . import yt_autopilot, yt_longform

    hukmlar = {a: Hukm(a) for a in AGENTLAR}
    chegara = datetime.now(timezone.utc) - timedelta(days=TEKSHIR_KUN)

    ishlar: list[tuple[str, Path, bool]] = []   # (stem, mp4, uzunmi)
    for st, uzunmi in ((yt_longform._state(), True), (yt_autopilot.load_state(), False)):
        for stem, rec in (st.get("done") or {}).items():
            yuklandi = rec.get("publish_at") or rec.get("uploaded") or ""
            try:
                t = datetime.strptime(yuklandi[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
            except (ValueError, TypeError):
                continue
            if t < chegara or not rec.get("path"):
                continue
            ishlar.append((stem, Path(rec["path"]), uzunmi))

    for stem, mp4, uzunmi in ishlar[-12:]:
        for x in await _video_tekshir(mp4, uzunmi):
            hukmlar["montajchi"].kamchilik(x)                       # ovozsiz / noto'g'ri format — yaroqsiz
        for x in _muqova_tekshir(mp4.parent):
            hukmlar["muqovachi"].kamchilik(x, qattiq="ochilmadi" in x)
        daraja = await _ovoz_darajasi(mp4)
        if daraja:
            o_rta, eng = daraja
            if o_rta < OVOZ_MIN:
                hukmlar["ovozchi"].kamchilik(f"{stem}: ovoz juda past ({o_rta:.1f} dB)", qattiq=o_rta < -50)
            elif o_rta > OVOZ_MAX:
                hukmlar["ovozchi"].kamchilik(f"{stem}: ovoz juda baland ({o_rta:.1f} dB)", qattiq=False)
            try:
                yangi = datetime.fromtimestamp(mp4.stat().st_mtime) > CHEKLAGICH_VAQT
            except OSError:
                yangi = False
            if eng > QIRQILISH and yangi:
                hukmlar["ovozchi"].kamchilik(f"{stem}: ovoz qirqilgan (eng balandi {eng:.1f} dB)", qattiq=False)

    # ssenariylar: uzunlik va teg sizib chiqishi
    for p in sorted(P().long_dir.glob("*.md"), key=lambda p: -p.stat().st_mtime)[:6]:
        matn = p.read_text(encoding="utf-8", errors="replace")
        tana = matn.split("## SCRIPT", 1)[-1]
        so_z = len(tana.split())
        if so_z < P().min_words * 0.7:
            hukmlar["uzun_yozuvchi"].kamchilik(f"{p.stem}: ssenariy qisqa ({so_z} so'z)", qattiq=False)
        if re.search(r"<\s*/?\s*(narration|scene|script)\b", tana, re.I):
            hukmlar["uzun_yozuvchi"].kamchilik(f"{p.stem}: ssenariyda teg sizib chiqqan")

    # Teaser TO'G'RI kanalgami va o'z sarlavhasi bormi. Faqat kanal ro'yxati qo'lda bo'lsa va faqat
    # yaqinda chiqqanlari: eskisi oxirgi 50 video oynasidan chiqib ketadi va nohaq ayblanardi.
    if vids:
        nomlar = {v["id"]: v["title"] for v in vids}
        for stem, rec in (yt_longform._state().get("done") or {}).items():
            tid = rec.get("teaser")
            try:
                t = datetime.strptime((rec.get("publish_at") or "")[:19],
                                      "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            if not tid or t < chegara:
                continue
            if tid not in nomlar:
                hukmlar["teaserchi"].kamchilik(f"{stem}: teaser BOSHQA kanalda ({tid})")
            elif rec.get("id") in nomlar and nomlar[tid].replace(" #Shorts", "").strip().lower() \
                    == nomlar[rec["id"]].strip().lower():
                hukmlar["teaserchi"].kamchilik(f"{stem}: teaser sarlavhasi uzun video bilan bir xil", qattiq=False)

    for agent, soni in _jurnal_xatolari().items():
        if soni >= 3:
            hukmlar[agent].kamchilik(f"jurnalda oxirgi sutkada {soni} ta xato (vaqtinchaliklaridan tashqari)")

    for h in hukmlar.values():
        if h.qattiq:
            h.baho = BUZILGAN
    return hukmlar


# ---------------------------------------------------------------- 2-qavat: natija tekshiruvi
def _mediana(xs: list[float]) -> float:
    s = sorted(xs)
    n = len(s)
    return 0.0 if not n else (s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2)


def _video_variantlari() -> dict[str, str]:
    """YouTube video id → u qaysi ish usulida yozilgan. Belgisiz (ilgari yozilgan) video — «eski».

    Usulni adolatli baholash uchun kerak: ish usuli almashgandan keyin ham bankda eski usulda
    yozilgan ssenariylar bir necha kun chiqib turadi — ularning natijasi yangi usulga yozilmasin.
    """
    from . import yt_autopilot, yt_longform

    out: dict[str, str] = {}
    try:
        bank = {s["id"]: s for s in yt_autopilot.load_bank().get("shorts", [])}
    except Exception:  # noqa: BLE001
        bank = {}
    for stem, rec in (yt_autopilot.load_state().get("done") or {}).items():
        if rec.get("id"):
            out[rec["id"]] = str((bank.get(stem) or {}).get("variant") or "eski")
    for stem, rec in (yt_longform._state().get("done") or {}).items():
        if not rec.get("id"):
            continue
        v = "eski"
        try:
            v = str(yt_longform._front((P().long_dir / f"{stem}.md").read_text(encoding="utf-8"))[0]
                    .get("variant") or "eski")
        except Exception:  # noqa: BLE001
            pass
        out[rec["id"]] = v
    return out


def natija(vids: list[dict[str, Any]], hukmlar: dict[str, Hukm], st: dict[str, Any]) -> None:
    """Yozuvchi agentlarning ishi HAQIQATDA qanday natija berdi — soatiga ko'rish bo'yicha.

    Hozirgi ish usulida yozilgan videolar BOSHQA usuldagilar bilan solishtiriladi. Teaserlar va
    qo'lda yuklangan videolar hisobga kirmaydi — ular yozuvchining ishi emas.
    """
    from . import yt_nazorat

    kimniki = _video_variantlari()
    hozir = datetime.now(timezone.utc)
    tezlik: dict[bool, dict[str, list[float]]] = {True: {}, False: {}}
    for v in vids:
        if v["privacy"] != "public" or v["id"] not in kimniki:
            continue
        t = yt_nazorat._vaqt(v["published"])
        soat = (hozir - t).total_seconds() / 3600 if t else 0
        if soat < YETUK_SOAT:
            continue
        tezlik[v["uzun"]].setdefault(kimniki[v["id"]], []).append(v["views"] / soat)

    for agent, uzunmi in (("shorts_yozuvchi", False), ("uzun_yozuvchi", True)):
        h = hukmlar[agent]
        ah = _agent_holat(st, agent)
        guruh = tezlik[uzunmi]
        for nom, xs in guruh.items():        # har usulning haqiqiy natijasi tarixga yoziladi
            ah["tarix"][nom] = {"n": len(xs), "tezlik": round(_mediana(xs), 2)}
        hozirgi = variant(agent)
        o_zi = guruh.get(hozirgi, [])
        qolgan = [x for nom, xs in guruh.items() if nom != hozirgi for x in xs]
        if len(o_zi) < MIN_NAMUNA:
            h.dalil.append(f"ish usuli «{hozirgi}»: hali {len(o_zi)} ta yetuk video (hukm uchun {MIN_NAMUNA} kerak)"
                           + (f"; boshqa usullar soatiga {_mediana(qolgan):.1f} ko'rish" if qolgan else ""))
            continue
        med = _mediana(o_zi)
        h.dalil.append(f"ish usuli «{hozirgi}»: {len(o_zi)} ta video, soatiga {med:.1f} ko'rish"
                       + (f" (boshqa usullar: {_mediana(qolgan):.1f})" if qolgan else ""))
        if len(qolgan) >= MIN_NAMUNA and med < _mediana(qolgan) * 0.6:
            if h.baho == YAXSHI:
                h.baho = ZAIF
            h.dalil.append(f"bu usul boshqalaridan sezilarli yomon ({med:.1f} < {_mediana(qolgan) * 0.6:.1f})")


# ---------------------------------------------------------------- qaror va amal
def _o_chir(agent: str, ah: dict[str, Any]) -> str:
    """Buzilgan agentni ishdan bo'shatadi: sozlamada o'chiriladi, sinov muddati belgilanadi.

    Har qayta buzilganda muddat ikki barobar uzayadi (1, 2, 4 … 14 kun) — buzuq agent har kuni
    qaytib kelib, yana buzib, yana haydalib yurmasin.
    """
    kalit = AGENTLAR[agent].get("o_chirish")
    if not kalit:
        return "o'chirib bo'lmaydi (usiz kanal to'xtaydi) — egaga xabar qilindi"
    if not yoqilganmi(kalit):
        if ah.get("o_chirilgan"):  # o'zimiz haydaganmiz, hali qaytmagan — muddatni qayta hisoblaymiz, qamab qo'ymaymiz
            kun = min(2 ** max(int(ah.get("haydalgan_soni") or 1) - 1, 0), 14)
            ah["qaytish"] = f"{datetime.now() + timedelta(days=kun):%Y-%m-%d}"
            return f"hali ishdan bo'shatilgan — {ah['qaytish']} da qayta sinaladi"
        return "egasi o'zi o'chirib qo'ygan — tegilmadi"
    try:
        settings.update(["integrations", "youtube"], {kalit: False})
    except Exception as exc:  # noqa: BLE001
        return f"o'chirib bo'lmadi: {exc}"[:120]
    ah["haydalgan_soni"] = int(ah.get("haydalgan_soni") or 0) + 1
    kun = min(2 ** (ah["haydalgan_soni"] - 1), 14)
    ah["qaytish"] = f"{datetime.now() + timedelta(days=kun):%Y-%m-%d}"
    ah["o_chirilgan"] = True
    return f"ISHDAN BO'SHATILDI — {kun} kundan keyin ({ah['qaytish']}) sinov tariqasida qaytariladi"


def _almashtir(agent: str, st: dict[str, Any]) -> str:
    """Zaif agentning ish usulini almashtiradi: hali sinalmagan variant, bo'lmasa eng yaxshisi."""
    turlar = VARIANTLAR.get(agent) or {}
    if len(turlar) < 2:
        return "almashtiriladigan ish usuli yo'q — hisobotga yozildi"
    ah = _agent_holat(st, agent)
    hozirgi = variant(agent)
    sinalmagan = [k for k in turlar if k not in (ah.get("tarix") or {})]
    if sinalmagan:
        yangi = sinalmagan[0]
        sabab = "hali sinalmagan"
    else:
        boshqa = {k: v.get("tezlik", 0) for k, v in ah["tarix"].items() if k != hozirgi and k in turlar}
        if not boshqa:
            return "boshqa ish usuli yo'q"
        yangi = max(boshqa, key=lambda k: boshqa[k])
        sabab = f"eng yaxshi natija bergan ({boshqa[yangi]:.1f}/soat)"
    ah["variant"] = yangi
    ah["zaif_ketma_ket"] = 0
    return f"ish usuli «{hozirgi}» → «{yangi}» ({sabab})"


def qaror(hukmlar: dict[str, Hukm], st: dict[str, Any]) -> None:
    """Sifat bo'limi o'zi harakat qiladi — egadan so'ramay."""
    for agent, h in hukmlar.items():
        ah = _agent_holat(st, agent)
        bugun = f"{datetime.now():%Y-%m-%d}"
        if ah.get("o_chirilgan") and bugun < str(ah.get("qaytish") or ""):
            h.amal = f"ishdan bo'shatilgan, {ah['qaytish']} gacha"      # sinov muddati tugamagan
            continue
        if h.baho == BUZILGAN:
            h.amal = _o_chir(agent, ah)
            ah["zaif_ketma_ket"] = 0
            continue
        if ah.get("o_chirilgan"):   # muddat tugadi va yangi nuqson yo'q — sinov tariqasida qaytaramiz
            kalit = AGENTLAR[agent].get("o_chirish")
            if kalit:
                try:
                    settings.update(["integrations", "youtube"], {kalit: True})
                    h.amal = "sinov muddati tugadi — ishga qaytarildi (yana buzsa, muddat ikki barobar)"
                except Exception:  # noqa: BLE001
                    pass
            ah["o_chirilgan"] = False
        if h.baho == ZAIF:
            ah["zaif_ketma_ket"] = int(ah.get("zaif_ketma_ket") or 0) + 1
            if ah["zaif_ketma_ket"] >= ZAIF_CHEGARA:
                h.amal = _almashtir(agent, st)
        else:
            ah["zaif_ketma_ket"] = 0


# ---------------------------------------------------------------- yugurish
async def run_once() -> str:
    from . import yt_nazorat
    from .integrations import youtube

    if not youtube.connected():
        return "YouTube ulanmagan."
    st = _yukla()
    vids = await yt_nazorat.videolar()
    hukmlar = await texnik(vids)
    natija(vids, hukmlar, st)
    qaror(hukmlar, st)
    st["oxirgi"] = f"{datetime.now():%Y-%m-%d %H:%M}"
    _saqla(st)
    await _hisobot(hukmlar)
    buzuq = [h for h in hukmlar.values() if h.baho == BUZILGAN]
    zaif = [h for h in hukmlar.values() if h.baho == ZAIF]
    return (f"Sifat nazorati: {len(hukmlar)} agent tekshirildi, {len(buzuq)} buzilgan, {len(zaif)} zaif"
            + ("; " + "; ".join(f"{h.nom}: {h.amal}" for h in buzuq + zaif if h.amal) if (buzuq or zaif) else "."))


async def _hisobot(hukmlar: dict[str, Hukm]) -> None:
    satrlar = [f"# Sifat nazorati — {P().title} — {datetime.now():%Y-%m-%d %H:%M}\n"]
    for baho, sarlavha in ((BUZILGAN, "## Buzilgan — ishdan bo'shatildi"),
                           (ZAIF, "## Zaif — natijasi past"), (YAXSHI, "## Yaxshi ishlayapti")):
        guruh = [h for h in hukmlar.values() if h.baho == baho]
        if not guruh:
            continue
        satrlar.append(sarlavha)
        for h in guruh:
            satrlar.append(f"- **{h.nom}**" + (f" — {h.amal}" if h.amal else ""))
            satrlar += [f"    - {d}" for d in h.dalil[:6]]
        satrlar.append("")
    matn = "\n".join(satrlar)
    try:
        f = config.ROOT / "workspace" / "hisobotlar" / f"sifat-{P().key}-{datetime.now():%Y-%m-%d}.md"
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open("a", encoding="utf-8") as fh:
            fh.write(matn + "\n")
    except OSError as exc:
        log.info("Sifat hisoboti yozilmadi: %s", exc)
    ogoh = [h for h in hukmlar.values() if h.baho == BUZILGAN]
    if not ogoh:
        return
    try:
        from .integrations import telegram

        await telegram.notify_owner(
            f"Sifat nazorati — {P().title}\n\n"
            + "\n".join(f"- {h.nom}: {h.amal or 'buzilgan'}\n  {h.dalil[0] if h.dalil else ''}" for h in ogoh)[:3000])
    except Exception as exc:  # noqa: BLE001
        log.info("Sifat xabari yuborilmadi: %s", exc)


async def loop() -> None:
    """Kuniga bir marta, soat 06:00 da — kunlik ish boshlanishidan oldin."""
    from . import yt_autopilot
    from .integrations import youtube

    await asyncio.sleep(1200)
    while True:
        hozir = datetime.now()
        keyingi = hozir.replace(hour=6, minute=0, second=0, microsecond=0)
        if keyingi <= hozir:
            keyingi += timedelta(days=1)
        await asyncio.sleep((keyingi - hozir).total_seconds())
        if not yt_autopilot.enabled():
            continue
        for c in yt_channels.enabled():
            try:
                with use_channel(c.key), youtube.use_role(c.role):
                    log.info("Sifat [%s]: %s", c.title, await run_once())
            except Exception:  # noqa: BLE001
                log.exception("Sifat nazorati xatosi (%s)", c.title)
