"""Qayta paketlash agenti — CHIQQAN videolarni haqiqiy raqamlarga qarab o'zgartiradi.

Jarvisdagi boshqa tahlilchilar faqat KELAJAKDAGI videoni rejalashtiradi: yangi mavzu, yangi hook,
sarlavha variantlarini panelda sinash. Hech biri allaqachon chiqib ketgan videoga qaytmaydi.

Bu modul aynan shuni qiladi:
  1. Har kuni har kanalning har bir ommaviy videosining haqiqiy statistikasini oladi.
  2. "Yaxshi video, yomon sarlavha" ni ajratadi: ko'rilgan foizi kanal o'rtachasidan YUQORI,
     lekin ko'rishi kanal o'rtachasidan ANCHA PAST. Bunda muammo mazmunda emas — paketda.
  3. Sarlavhani qayta yozadi (hook kutubxonasi + shu kanalning o'z g'oliblariga qarab) va
     YouTube'da almashtiradi.
  4. O'zgarish kunidagi ko'rishni yozib qo'yadi. Keyingi kunlarda o'sish bo'lmasa — ESKISINI QAYTARADI.

Shu oxirgi qadam muhim: usiz bu shunchaki sarlavha aralashtirish bo'lardi, tahlil emas.

Xavfsizlik: faqat sarlavha o'zgaradi. Video o'chirilmaydi, yopilmaydi, qayta yuklanmaydi.
Yangi sarlavha videoning O'Z mazmunidan kelib chiqadi — yolg'on va'da qo'yilmaydi.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from . import config
from .yt_autopilot import P, _note

MIN_AGE_HOURS = 48        # yangi videoga tegmaymiz — hali tarqalayotgan bo'ladi
MIN_VIEWS = 20            # shundan kam ko'rishda xulosa chiqarib bo'lmaydi
MIN_VIDEOS = 3            # shundan kam bo'lsa mediana ma'nosiz (3 tada ham signal ishonchli)
COOLDOWN_DAYS = 4         # bitta videoga tez-tez tegmaymiz
JUDGE_AFTER_DAYS = 4      # o'zgarishdan keyin shuncha kun kutib, natijaga qaraymiz
MAX_PER_RUN = 2           # bir yugurishda ko'pi bilan shuncha video

RULES = """You repackage a YouTube video that is already published and underperforming: its TITLE and the
TEXT ON ITS THUMBNAIL.

You are given: the channel, the video's current title, what the video actually contains, the channel's own
best and worst performing titles with real numbers, and a hook library learned from top videos in this niche.

The video's retention is GOOD - people who click, watch. So the content is fine and the title is the problem:
it is not making anyone click.

Write ONE new title that:
- is TRUE to the content described. Never promise anything the video does not contain. No invented numbers.
- leads with a concrete consequence, a number, or a human cost - the thing a stranger would stop scrolling for.
- is at most 60 characters including any suffix.
- keeps the " #Shorts" suffix if the current title has it.
- is clearly different from the current title, and not a title already used on this channel.
- uses plain spoken English, no colons stacking two labels, no channel name, no "How X works" shape.

Also write NEW THUMBNAIL TEXT: 2 to 4 words, SHOUTED IN CAPS, naming the mechanism or the number - the thing
that makes someone stop. It must NOT repeat a word that is already in the new title: the thumbnail and the title
are two halves of one promise, not an echo. It must be true to the content.

Return ONLY JSON: {"title": "...", "thumb_text": "...", "why": "<max 15 words: what the old packaging failed to do>"}"""


def _state_file():
    return config.DATA / f"youtube-repack-{P().key}.json"


def _load() -> dict[str, Any]:
    try:
        return json.loads(_state_file().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"changes": {}}


def _save(st: dict[str, Any]) -> None:
    f = _state_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


async def _stats() -> list[dict[str, Any]]:
    """Har video: ko'rish, ko'rilgan foiz, obunachi, sarlavha, chiqqan sana."""
    from .integrations import youtube

    end = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
    data = await youtube._get(youtube.ANALYTICS, ids="channel==MINE", startDate="2026-01-01", endDate=end,
                              dimensions="video", sort="-views", maxResults=50,
                              metrics="views,averageViewPercentage,subscribersGained")
    heads = [c["name"] for c in data.get("columnHeaders", [])]
    rows = [dict(zip(heads, r)) for r in data.get("rows") or []]
    ch = await youtube.my_channel()
    meta = {v["id"]: v for v in await youtube.recent_videos(ch["uploads"], 50)}
    out = []
    for r in rows:
        m = meta.get(r.get("video"))
        if not m or m.get("privacy") != "public":
            continue
        out.append({**r, "id": r["video"], "title": m["title"], "published": m["published"]})
    return out


def _age_hours(published: str) -> float:
    try:
        d = datetime.strptime(published[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return 9999.0
    return (datetime.now(timezone.utc) - d).total_seconds() / 3600


def _median(xs: list[float]) -> float:
    s = sorted(xs)
    n = len(s)
    return 0.0 if not n else (s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2)


def pick(vids: list[dict[str, Any]], st: dict[str, Any]) -> list[dict[str, Any]]:
    """«Yaxshi video, yomon sarlavha» larni tanlaydi: ko'rilgan foizi yuqori, ko'rishi past."""
    ok = [v for v in vids if v["views"] >= MIN_VIEWS and _age_hours(v["published"]) >= MIN_AGE_HOURS]
    if len(ok) < MIN_VIDEOS:
        return []
    med_views = _median([float(v["views"]) for v in ok])
    med_ret = _median([float(v.get("averageViewPercentage") or 0) for v in ok])
    out = []
    now = datetime.now(timezone.utc)
    for v in ok:
        prev = st["changes"].get(v["id"])
        if prev:
            when = datetime.strptime(prev["at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            if now - when < timedelta(days=COOLDOWN_DAYS):
                continue
        ret = float(v.get("averageViewPercentage") or 0)
        if ret >= med_ret and v["views"] <= med_views * 0.5:
            v["reason"] = (f"{ret:.0f}% ko'rilgan (o'rtacha {med_ret:.0f}%), lekin {v['views']} ko'rish "
                           f"(o'rtacha {med_views:.0f})")
            out.append(v)
    out.sort(key=lambda v: float(v.get("averageViewPercentage") or 0), reverse=True)
    return out[:MAX_PER_RUN]


def _content(video_id: str) -> str:
    """Video aslida nima haqida — bankdagi yoki ssenariydagi O'Z matnimizdan. Yolg'on va'daning oldini oladi."""
    st_short = {}
    try:
        st_short = json.loads(P().shorts_state.read_text(encoding="utf-8")).get("done", {})
    except (OSError, json.JSONDecodeError):
        pass
    try:
        bank = json.loads(P().bank.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        bank = {"shorts": []}
    for sid, rec in st_short.items():
        if rec.get("id") == video_id:
            for s in bank.get("shorts", []):
                if s["id"] == sid:
                    return " ".join(x.get("narration", "") for x in s.get("scenes", []))[:1500]
    try:
        long_st = json.loads(P().state.read_text(encoding="utf-8")).get("done", {})
    except (OSError, json.JSONDecodeError):
        long_st = {}
    for stem, rec in long_st.items():
        if rec.get("id") == video_id:
            f = P().long_dir / f"{stem}.md"
            if f.exists():
                from .yt_longform import parse_scenes, _front

                body = _front(f.read_text(encoding="utf-8"))[1]
                return " ".join(s["narration"] for s in parse_scenes(body)[:8])[:1500]
    return ""


async def _mazmun(video_id: str) -> str:
    """Ssenariy topilmasa (eski yoki qo'lda yuklangan video) - videoning o'z tavsifidan."""
    matn = _content(video_id)
    if len(matn.split()) >= 25:
        return matn
    from .integrations import youtube

    try:
        d = await youtube._get(f"{youtube.API}/videos", part="snippet", id=video_id)
    except Exception:  # noqa: BLE001
        return matn
    sn = (d.get("items") or [{}])[0].get("snippet", {})
    tavsif = str(sn.get("description", ""))
    tavsif = tavsif.split("Sources:")[0].split("Image credits")[0].strip()
    return tavsif[:1500] if len(tavsif.split()) >= 25 else matn


async def _rewrite(v: dict[str, Any], vids: list[dict[str, Any]]) -> dict[str, Any] | None:
    from .yt_hooks import prompt_block
    from .yt_longform import _llm

    body = await _mazmun(v["id"])
    if len(body.split()) < 25:        # nima haqida ekanini bilmasak — tegmaymiz
        return None
    best = sorted(vids, key=lambda x: -x["views"])[:3]
    worst = sorted(vids, key=lambda x: x["views"])[:3]
    used = [x["title"] for x in vids]
    user = (f"CHANNEL: {P().title} - {P().tagline}\n"
            f"CURRENT TITLE: {v['title']}\n"
            f"ITS NUMBERS: {v['views']} views, {float(v.get('averageViewPercentage') or 0):.0f}% watched, "
            f"+{v.get('subscribersGained', 0)} subscribers\n\n"
            f"BEST ON THIS CHANNEL: " + "; ".join(f"{b['title']} ({b['views']})" for b in best) + "\n"
            f"WORST ON THIS CHANNEL: " + "; ".join(f"{b['title']} ({b['views']})" for b in worst) + "\n"
            f"ALREADY USED TITLES: {used}\n\n"
            f"WHAT THE VIDEO ACTUALLY SAYS:\n{body}")
    from . import yt_qidiruv, yt_qoida

    ibora = yt_qidiruv.video_iborasi(v["id"])
    if ibora:   # yangi sarlavha qidiruv iborasini yo'qotmasin — video aynan shu ibora bilan topiladi
        user += (f'\n\nSEARCH PHRASE TO KEEP: "{ibora}" - people find this video by typing it. '
                 "The new title must still contain its key words.")
    raw = await _llm(RULES + "\n\n" + prompt_block() + "\n\n" + yt_qoida.paket_bloki(), user, 0.6)
    m = re.search(r"\{.*\}", raw, re.S)
    try:
        res = json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        res = None
    if not res or not res.get("title"):
        return None
    title = str(res["title"]).strip()
    shorts_mi = "#shorts" in v["title"].lower()
    if shorts_mi and "#shorts" not in title.lower():
        title = f"{title[:52].rstrip()} #Shorts"
    if not shorts_mi:          # uzun videoga «#Shorts» yopishtirilmasin - model uni boshqa sarlavhalardan ko'chiradi
        title = re.sub(r"\s*#shorts\b", "", title, flags=re.I).strip()
    if len(title) > 60 or title.lower().strip() == v["title"].lower().strip():
        return None
    if any(title.lower().strip() == u.lower().strip() for u in used):
        return None
    thumb = " ".join(str(res.get("thumb_text") or "").split()).upper()[:28]
    sarlavha_so_zlar = {w.strip(".,!?:'\"").lower() for w in title.split() if len(w) > 3}
    if thumb and any(w.strip(".,!?").lower() in sarlavha_so_zlar for w in thumb.split() if len(w) > 3):
        thumb = ""        # muqova sarlavhani takrorlasa - foydasi yo'q, eskisi qoladi
    return {"title": title, "thumb_text": thumb, "why": str(res.get("why", ""))[:120]}


async def _muqova_almashtir(video_id: str, matn: str) -> str:
    """Muqovani yangi matn bilan qayta chizadi va YouTube'ga qo'yadi. Rasm - o'sha videoning o'z rasmi."""
    import asyncio
    from pathlib import Path

    from .integrations import youtube
    from .yt_longform import _thumbnail

    try:
        done = json.loads(P().state.read_text(encoding="utf-8")).get("done", {})
    except (OSError, json.JSONDecodeError):
        return "holat fayli yo'q"
    yozuv = next((r for r in done.values() if r.get("id") == video_id), None)
    if not yozuv or not yozuv.get("path"):
        return "uzun video emas - muqova almashtirilmaydi"
    papka = Path(yozuv["path"]).parent
    rasmlar = sorted((papka / "rasmlar").glob("img*.jpg"))
    if not rasmlar:
        return "manba rasm topilmadi"
    yangi = papka / "thumbnail-v2.jpg"
    await asyncio.to_thread(_thumbnail, str(rasmlar[0]), matn, yangi)
    return await youtube.set_thumbnail(video_id, yangi)


async def judge(st: dict[str, Any], vids: list[dict[str, Any]]) -> list[str]:
    """O'zgartirilgan videolar yaxshilandimi? Yo'q bo'lsa eski sarlavha qaytariladi."""
    from .integrations import youtube

    out, now = [], datetime.now(timezone.utc)
    by_id = {v["id"]: v for v in vids}
    for vid, rec in list(st["changes"].items()):
        if rec.get("judged") or vid not in by_id:
            continue
        when = datetime.strptime(rec["at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        if now - when < timedelta(days=JUDGE_AFTER_DAYS):
            continue
        gained = by_id[vid]["views"] - rec["views_at_change"]
        days = max(1.0, (now - when).total_seconds() / 86400)
        before = rec["views_at_change"] / max(1.0, rec.get("age_days") or 1)
        after = gained / days
        rec["judged"] = f"{datetime.now():%Y-%m-%d}"
        rec["per_day_before"], rec["per_day_after"] = round(before, 1), round(after, 1)
        if after >= before:
            rec["verdict"] = "yaxshilandi"
            out.append(f"«{rec['new']}» ishladi: kuniga {before:.1f} → {after:.1f} ko'rish")
        else:
            rec["verdict"] = "qaytarildi"
            try:
                await youtube.update_video(vid, title=rec["old"])
                out.append(f"«{rec['new']}» ishlamadi (kuniga {before:.1f} → {after:.1f}) — eskisi qaytarildi")
            except Exception as exc:  # noqa: BLE001
                out.append(f"Qaytarib bo'lmadi {vid}: {str(exc)[:80]}")
    return out


async def run_once() -> str:
    """Bir kanal uchun: natijani baholash + zaif paketli videolarni qayta nomlash."""
    from . import sifat
    from .integrations import youtube

    if not sifat.yoqilganmi("repack"):   # sifat bo'limi bu agentni ishdan bo'shatgan
        return "Qayta paketlovchi o'chirilgan (sifat nazorati)."
    st = _load()
    try:
        vids = await _stats()
    except Exception as exc:  # noqa: BLE001
        return f"Qayta paketlash: statistika olinmadi ({str(exc)[:100]})"
    if not vids:
        return "Qayta paketlash: hali ommaviy video yo'q."

    report = await judge(st, vids)
    for v in pick(vids, st):
        new = await _rewrite(v, vids)
        if not new:
            continue
        try:
            await youtube.update_video(v["id"], title=new["title"])
        except Exception as exc:  # noqa: BLE001
            report.append(f"O'zgartirib bo'lmadi {v['id']}: {str(exc)[:80]}")
            continue
        muqova = ""
        if new.get("thumb_text"):
            try:
                muqova = await _muqova_almashtir(v["id"], new["thumb_text"])
            except Exception as exc:  # noqa: BLE001
                muqova = f"xato: {str(exc)[:60]}"
        st["changes"][v["id"]] = {"old": v["title"], "new": new["title"], "why": new["why"],
                                  "thumb_text": new.get("thumb_text", ""), "thumb": muqova,
                                  "views_at_change": v["views"],
                                  "age_days": round(max(1.0, _age_hours(v["published"]) / 24), 1),
                                  "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
        _save(st)
        _note(f"Qayta paketlandi: «{v['title']}» → «{new['title']}»"
              + (f" + muqova «{new['thumb_text']}» ({muqova})" if muqova else "")
              + f" ({v['reason']}; {new['why']})")
        report.append(f"«{v['title'][:40]}» → «{new['title']}»" + (" + yangi muqova" if muqova == "ok" else ""))
    _save(st)
    return " | ".join(report) or "Qayta paketlash: o'zgartirish kerak bo'lgan video yo'q."
