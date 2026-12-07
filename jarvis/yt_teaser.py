"""Uzun videodan teaser Shorts: uzun hujjatli filmning kuchli boshlanishi (hook) vertikal Shorts bo'lib chiqadi
va tomoshabinni uzun videoga yo'naltiradi. Shorts tomoshabinlari → uzun video → tomosha soatlari.

Chiqish vaqti: uzun video chiqqan kuni 19:00 ET (uzun video 12:00 da chiqadi, kunlik Shorts 17:00 da).
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from . import config
from .yt_autopilot import ET, MUSIC, _note

TEASER_WORDS = 105
CTA = "The full story is on the channel. Watch it now."


SARLAVHA_QOIDA = """You write YouTube Shorts titles. You get the opening narration of a documentary Short.
Write ONE title for that Short.
Rules:
- 30 to 55 characters. Shorts titles are read on a phone in under a second.
- It must NOT be the documentary's own title and must not repeat its wording. The two videos are separate;
  if they share a title they compete with each other in search.
- One concrete, surprising fact or consequence from the narration. A number is good. No colon, no pipe,
  no subtitle, no channel name, no quotation marks.
- Never invent a fact that is not in the narration.
Return the title alone, nothing else."""


async def _teaser_sarlavha(scenes: list[dict[str, Any]], zaxira: str) -> str:
    """Teaserga o'z sarlavhasini yozadi. Model javob bermasa - uzun videoning sarlavhasi ishlatiladi."""
    from .yt_longform import _llm

    matn = " ".join(s.get("narration", "") for s in scenes[:3])[:1200]
    try:
        javob = await _llm(SARLAVHA_QOIDA, f"DOCUMENTARY TITLE (do not reuse): {zaxira}\n\nOPENING NARRATION:\n{matn}",
                           temperature=0.7)
    except Exception as exc:  # noqa: BLE001
        _note(f"Teaser sarlavhasi yozilmadi ({exc}) — uzun videoning sarlavhasi olindi.")
        javob = ""
    nom = (javob or "").strip().strip('"').splitlines()[0].strip() if javob else ""
    if not nom or len(nom) < 20 or len(nom) > 80 or nom.lower() == zaxira.lower():
        nom = zaxira[:85]
    return f"{nom} #Shorts"[:100]


def teaser_scenes(scenes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out, words = [], 0
    for s in scenes:
        n = len(s["narration"].split())
        if out and words + n > TEASER_WORDS:
            break
        out.append({"text": "", "narration": s["narration"]})
        words += n
    if out:
        out[0]["text"] = "WHAT REALLY HAPPENED?"
    out.append({"text": "FULL STORY ON THE CHANNEL", "narration": CTA})
    return out


async def make_teaser(long_id: str, meta: dict[str, Any], body: str, folder: Path, publish_long_utc: str,
                      progress=None) -> dict[str, Any]:
    from datetime import datetime

    from . import sifat, tools, yt_captions
    from .integrations import commons, youtube
    from .yt_longform import parse_scenes

    if not sifat.yoqilganmi("teaser"):   # sifat bo'limi bu agentni ishdan bo'shatgan
        raise RuntimeError("Teaserchi o'chirilgan (sifat nazorati).")
    tools.load_all()
    scenes = teaser_scenes(parse_scenes(body))
    imgs = sorted(str(p.resolve()) for p in (folder / "rasmlar").glob("img*"))
    clips = sorted(str(p.resolve()) for p in (folder / "rasmlar").glob("clip*"))
    for i, sc in enumerate(scenes):
        sc["media"] = imgs[i % len(imgs)] if imgs else ""
        sc["documentary"] = True
    if clips:  # hook — arxiv video lavhasi
        shots = commons.best_shots(clips[0]) or [(0.0, 30.0)]
        real = [s for s in shots if s[1] > 6] or shots
        a, _ = max(real, key=lambda s: s[1] - max(s[0], 5.0))
        scenes[0]["media"], scenes[0]["media_start"] = clips[0], round(max(a, 5.0) + 0.5, 2)
    from .en_speech import for_narration

    for _s in scenes:   # yilni to'g'ri aytsin (1980 = "nineteen eighty")
        if _s.get("narration"):
            _s["narration"] = for_narration(_s["narration"])
    res = await tools.REGISTRY["make_video"].func(
        title=f"teaser-{meta.get('id', long_id)}", scenes=scenes, orientation="vertical", voice="kokoro:af_heart",
        background="auto", music=str(MUSIC) if MUSIC.exists() else "", music_volume=0.09,
        ctx=tools.ToolContext(notify=progress) if progress else None)
    m = re.search(r"Video tayyor: (.+\.mp4)", res)
    if not m:
        raise RuntimeError(f"Teaser yasalmadi: {res[:200]}")
    video = Path(m.group(1).strip())
    from datetime import timezone

    long_at = datetime.strptime(publish_long_utc, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    slot = long_at.astimezone(ET).replace(hour=19, minute=0, second=0).astimezone(timezone.utc)
    from . import yt_channels

    kanal = yt_channels.get()      # teaser AYNAN uzun video qaysi kanalniki bo'lsa, o'sha kanalga
    base_title = re.sub(r"\s*\|.*$", "", str(meta.get("title") or ""))[:85]
    # Teaserga O'Z sarlavhasi kerak. Uzun videoning sarlavhasi qo'yilsa ikki video bir nom bilan
    # raqobatlashadi (qidiruvda bir-birini yeydi) va Shorts lentasida uzun sarlavha ishlamaydi.
    teaser_title = await _teaser_sarlavha(scenes, base_title)
    credits = []
    try:
        credits = json.loads((folder / "credits.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        pass
    rows = "\n".join(f"- {c['title']} — {c['author']}, {c['license']}" for c in credits[:12])
    desc = (f"Full documentary: https://youtu.be/{long_id}\n\n{kanal.tagline}\nSubscribe: {kanal.sub_link}\n"
            f"{kanal.hashtags}\n\nImage/video credits (Wikimedia Commons / Openverse):\n{rows}")[:4900]
    with youtube.use_role(kanal.role):
        up = await youtube.upload(video, teaser_title, desc,
                                  [str(t) for t in (meta.get("tags") or [])][:10] + ["Shorts"], privacy="private",
                                  synthetic=False, publish_at=slot.strftime("%Y-%m-%dT%H:%M:%SZ"))
        up["playlist"] = await youtube.file_video(up["id"], "shorts")
        up["captions"] = await yt_captions.caption_video(up["id"], video, " ".join(s["narration"] for s in scenes))
    up["publish_at"] = slot.strftime("%Y-%m-%dT%H:%M:%SZ")
    _note(f"Teaser: {up['url']} → {slot.astimezone(ET):%d.%m %H:%M} ET (uzun video: {long_id})")
    return up


_ = config
