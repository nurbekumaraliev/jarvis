"""Dublyaj — uzun videoning boshqa tildagi OVOZ yo'lakchasini tayyorlaydi.

Egasi so'radi (2026-11-23): boshqa tillardagi ovoz fayllari ham tayyorlansin.

Nega fayl, nega to'g'ridan-to'g'ri YouTube'ga emas: YouTube API qo'shimcha ovoz yo'lakchasi yuklashga
ruxsat bermaydi. Uni faqat egasi YouTube Studio'da qo'lda qo'ya oladi (video → «Tillar» → til qo'shish →
«Dublyaj»). Jarvis faylni tayyorlab, bitta papkaga yig'ib qo'yadi: workspace\\dublyaj\\<kanal>\\<video>\\.

Qanday yasaladi:
  1. Tarjimon yozgan tarjima subtitr (.de.srt va h.k.) olinadi — matn ham, vaqtlar ham o'shanda.
  2. Subtitr ~20 soniyalik bo'laklarga yig'iladi (gap o'rtasida uzilmaydi) va har bo'lak edge-tts ning
     o'sha tildagi neyron ovozi bilan o'qitiladi. Bepul, kalit kerak emas.
  3. Har bo'lak asl videodagi O'Z vaqtiga qo'yiladi. Tarjima inglizchadan uzun chiqsa, bo'lak biroz
     tezlashtiriladi (ko'pi bilan 1.3 barobar) — ovoz kadrdan ortda qolmasin.
  4. Ostiga o'zimizning fon musiqa qo'yiladi (diktor gapirganda o'zi pasayadi), balandlik YouTube
     me'yoriga keltiriladi, uzunlik videoning o'ziga teng qilinadi.
  5. Tayyor fayl tekshiriladi: uzunligi videoga tengmi, jim emasmi. Yaroqsiz bo'lsa — o'chiriladi.
"""
from __future__ import annotations

import asyncio
import logging
import re
import shutil
from pathlib import Path
from typing import Any

from . import config

log = logging.getLogger(__name__)

# Har til uchun ovoz: birinchisi ishlamasa ikkinchisi. Ayol ovozi — inglizcha diktor (af_heart) bilan bir xil.
OVOZLAR: dict[str, tuple[str, ...]] = {
    "de": ("de-DE-SeraphinaMultilingualNeural", "de-DE-KatjaNeural"),
    "no": ("nb-NO-PernilleNeural", "nb-NO-FinnNeural"),
    "nl": ("nl-NL-ColetteNeural", "nl-NL-FennaNeural"),
    "fr": ("fr-FR-VivienneMultilingualNeural", "fr-FR-DeniseNeural"),
    "sv": ("sv-SE-SofieNeural", "sv-SE-MattiasNeural"),
    "da": ("da-DK-ChristelNeural", "da-DK-JeppeNeural"),
    "ja": ("ja-JP-NanamiNeural", "ja-JP-KeitaNeural"),
}
TIL_NOMI = {"de": "Deutsch (nemischa)", "no": "Norsk (norvegcha)", "nl": "Nederlands (gollandcha)",
            "fr": "Francais (fransuzcha)", "sv": "Svenska (shvedcha)", "da": "Dansk (dancha)",
            "ja": "Nihongo (yaponcha)"}

BO_LAK_SONIYA = 16      # bo'lak shundan uzun bo'lsa va gap tugasa — yopiladi
BO_LAK_MAX = 32         # gap tugamasa ham shundan oshmaydi
MAX_TEZLIK = 1.3        # bo'lak odatda ko'pi bilan shuncha tezlashtiriladi
ENG_TEZLIK = 1.6        # oxirgi gap kesilib qolmasligi uchun ruxsat etilgan eng yuqori chegara
O_QISH_SUR_ATI = "+10%" # diktor boshidanoq biroz tezroq o'qiydi: tarjima inglizchadan uzun chiqadi
PAPKA = config.WORKSPACE / "dublyaj"

YO_RIQNOMA = """BOSHQA TILDAGI OVOZNI VIDEOGA QANDAY QO'YISH

Bu papkadagi fayllarni Jarvis tayyorladi. Har video uchun alohida papka, ichida har til uchun bitta ovoz fayli.
YouTube dasturlarga ovoz yo'lakchasi qo'yishga ruxsat bermaydi, shuning uchun buni faqat siz qo'ya olasiz.

1. Kompyuterda studio.youtube.com ni oching, kerakli kanalni tanlang.
2. Chapda «Kontent» → kerakli videoni bosing.
3. Chapdagi menyuda «Tillar» (yoki «Subtitrlar») bo'limini oching.
4. «Til qo'shish» ni bosib tilni tanlang (masalan Nemis).
5. O'sha til qatorida «Dublyaj» ustunidagi «Qo'shish» ni bosing va shu papkadagi mos faylni yuklang.
6. «Nashr qilish» ni bosing.

Agar «Dublyaj» ustuni ko'rinmasa — bu imkoniyat kanalingizga hali ochilmagan. Bu holda fayllar keraksiz
emas: imkoniyat ochilganda qo'yasiz. Subtitr va sarlavha tarjimasini Jarvis baribir o'zi qo'yib boradi.

Bu ish MAJBURIY EMAS. Qo'ymasangiz ham video oddiy ishlayveradi.
"""


def _soniya(vaqt: str) -> float:
    m = re.match(r"(\d+):(\d+):(\d+)[,.](\d+)", vaqt.strip())
    if not m:
        return 0.0
    h, mi, s, ms = (int(x) for x in m.groups())
    return h * 3600 + mi * 60 + s + ms / 1000


def bloklar(srt_matn: str) -> list[tuple[float, float, str]]:
    """Tarjima subtitrni ovoz uchun bo'laklarga yig'adi: (boshlanish, tugash, matn)."""
    from .yt_tarjima import srt_o_qi

    qator = []
    for vaqt, matn in srt_o_qi(srt_matn):
        a, _, b = vaqt.partition("-->")
        qator.append((_soniya(a), _soniya(b), matn.strip()))
    out: list[tuple[float, float, str]] = []
    cur: list[tuple[float, float, str]] = []
    for q in qator:
        cur.append(q)
        uzun = cur[-1][1] - cur[0][0]
        gap_tugadi = q[2].rstrip().endswith((".", "?", "!", "。", "！", "？", "…", "»", "\""))
        if (uzun >= BO_LAK_SONIYA and gap_tugadi) or uzun >= BO_LAK_MAX:
            out.append((cur[0][0], cur[-1][1], " ".join(x[2] for x in cur)))
            cur = []
    if cur:
        out.append((cur[0][0], cur[-1][1], " ".join(x[2] for x in cur)))
    return out


async def _o_qit(matn: str, til: str, out: Path) -> bool:
    """Bitta bo'lakni edge-tts bilan o'qitadi. Birinchi ovoz ishlamasa — zaxirasi."""
    import edge_tts

    for ovoz in OVOZLAR.get(til, ()):
        for _urinish in range(2):
            try:
                await asyncio.wait_for(edge_tts.Communicate(matn, ovoz, rate=O_QISH_SUR_ATI,
                                                             receive_timeout=60).save(str(out)), 120)
                if out.exists() and out.stat().st_size > 2000:
                    return True
            except Exception as exc:  # noqa: BLE001
                log.info("Dublyaj: %s ovozi javob bermadi (%s)", ovoz, exc)
                await asyncio.sleep(1.5)
    return False


async def yasash(video: Path, srt: Path, til: str, out: Path) -> dict[str, Any]:
    """Bitta til uchun ovoz yo'lakchasini yasaydi. Qaytaradi: {ok, sabab, bo'lak, tezlashgan, kechikish}."""
    from .tools.media import duration_of, music_bed, probe, run_ffmpeg

    if til not in OVOZLAR:
        return {"ok": False, "sabab": f"{til} uchun ovoz yo'q"}
    video_uzun = duration_of(await probe(video))
    bl = bloklar(srt.read_text(encoding="utf-8", errors="replace"))
    if video_uzun < 30 or len(bl) < 3:
        return {"ok": False, "sabab": "video yoki subtitr juda qisqa"}

    ish = out.parent / f"_ish_{til}"
    try:        # ikki jarayon bir faylni baravar yasamasin (Jarvis va qo'lda ishga tushirilgan sinov)
        import time

        if ish.exists() and time.time() - ish.stat().st_mtime < 900:
            return {"ok": False, "sabab": "boshqa jarayon shu faylni hozir yasayapti"}
    except OSError:
        pass
    shutil.rmtree(ish, ignore_errors=True)
    ish.mkdir(parents=True, exist_ok=True)
    try:
        sem = asyncio.Semaphore(3)

        async def bitta(i: int, matn: str) -> bool:
            async with sem:
                return await _o_qit(matn, til, ish / f"b{i:03d}.mp3")

        natija = await asyncio.gather(*(bitta(i, b[2]) for i, b in enumerate(bl)))
        if not all(natija):
            return {"ok": False, "sabab": f"{natija.count(False)} ta bo'lak o'qilmadi (ovoz xizmati javob bermadi)"}

        # Har bo'lakni o'z vaqtiga joylaymiz; sig'masa tezlashtiramiz. Chegara asta ko'tariladi:
        # oxirgi gap video tugashidan oldin tugaydigan ENG PAST tezlik tanlanadi (birinchi sinovda
        # 1.3 chegarasi bilan oxirgi gap 2.7 soniyaga kesilib qolgan edi).
        uzunlik = [duration_of(await probe(ish / f"b{i:03d}.mp3")) for i in range(len(bl))]

        def joylash(chegara: float) -> tuple[list[tuple[float, float]], float, float]:
            kursor, kech, joylar = 0.0, 0.0, []
            for i, (boshi, _, _) in enumerate(bl):
                keyingi = bl[i + 1][0] if i + 1 < len(bl) else video_uzun - 0.3
                joy_boshi = max(boshi, kursor + 0.05)
                kech = max(kech, joy_boshi - boshi)
                # oxirgi ikki bo'lakka yuqoriroq chegara: video tugashiga sig'ishi shart, o'rtadagilar esa
                # shoshilmasin — ular 2-3 soniya kechiksa ham hujjatli filmda sezilmaydi
                ruxsat = ENG_TEZLIK if i >= len(bl) - 2 else chegara
                tezlik = min(max(uzunlik[i] / max(keyingi - joy_boshi, 1.0), 1.0), ruxsat)  # sekinlashtirilmaydi
                kursor = joy_boshi + uzunlik[i] / tezlik
                joylar.append((joy_boshi, tezlik))
            return joylar, kech, kursor - video_uzun

        chegara = MAX_TEZLIK
        joylar, kechikish, oxiri = joylash(chegara)
        while (oxiri > 0 or kechikish > 2.5) and chegara < ENG_TEZLIK:
            chegara = round(chegara + 0.05, 2)
            joylar, kechikish, oxiri = joylash(chegara)
        tezlashgan = sum(1 for _, t in joylar if t > 1.02)
        kursor = video_uzun + oxiri
        zanjir, kirish = [], []
        for i, (joy_boshi, tezlik) in enumerate(joylar):
            kirish += ["-i", str(ish / f"b{i:03d}.mp3")]
            zanjir.append(f"[{i}:a]atempo={tezlik:.4f},aresample=44100,adelay={int(joy_boshi * 1000)}:all=1[b{i}]")
        n = len(bl)
        musiqa = music_bed("calm")
        filtr = (";".join(zanjir) + ";" + "".join(f"[b{i}]" for i in range(n))
                 + f"amix=inputs={n}:normalize=0:dropout_transition=0[vo];"
                 "[vo]asplit=2[v1][sc];"
                 f"[{n}:a]atrim=0:{video_uzun + 1:.2f},afade=t=in:d=1.5,"
                 f"afade=t=out:st={max(0.0, video_uzun - 2.5):.2f}:d=2.5,volume=0.16[m0];"
                 "[m0][sc]sidechaincompress=threshold=0.015:ratio=7:attack=40:release=600:makeup=1[m];"
                 "[v1][m]amix=inputs=2:duration=longest:dropout_transition=2:normalize=0,"
                 "loudnorm=I=-14:TP=-1.5:LRA=11,alimiter=limit=0.794:level=0,"
                 f"apad,atrim=0:{video_uzun:.2f},aresample=44100[a]")
        await run_ffmpeg([*kirish, "-stream_loop", "-1", "-i", str(musiqa), "-filter_complex", filtr,
                          "-map", "[a]", "-c:a", "aac", "-b:a", "160k", str(out)], 900)
    finally:
        shutil.rmtree(ish, ignore_errors=True)

    # o'zini tekshiradi: uzunlik videoga tengmi, jim emasmi
    from .sifat import _ovoz_darajasi

    chiqdi = duration_of(await probe(out)) if out.exists() else 0.0
    daraja = await _ovoz_darajasi(out)
    if abs(chiqdi - video_uzun) > 2.0 or not daraja or daraja[0] < -40:
        out.unlink(missing_ok=True)
        return {"ok": False, "sabab": f"fayl yaroqsiz chiqdi (uzunlik {chiqdi:.0f}/{video_uzun:.0f} s, ovoz {daraja})"}
    return {"ok": True, "bo_lak": n, "tezlashgan": tezlashgan, "kechikish": round(kechikish, 1),
            "oxiri": round(oxiri, 1), "chegara": chegara,
            "tezlik_o_rta": round(sorted(t for _, t in joylar)[len(joylar) // 2], 2),
            "tezlik_max": round(max(t for _, t in joylar), 2),
            "uzunlik": round(chiqdi, 1), "daraja": daraja}


def joy(kanal: str, video_nomi: str, til: str) -> Path:
    """Egasi oson topadigan joy: workspace\\dublyaj\\<kanal>\\<video>\\<Til>.m4a"""
    toza = re.sub(r"[^\w\- ]", "", video_nomi).strip()[:70] or "video"
    p = PAPKA / kanal / toza
    p.mkdir(parents=True, exist_ok=True)
    yo_riq = PAPKA / "QANDAY-QOYISH.txt"
    if not yo_riq.exists():
        yo_riq.write_text(YO_RIQNOMA, encoding="utf-8")
    return p / f"{TIL_NOMI.get(til, til)}.m4a"
