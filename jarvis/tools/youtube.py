"""Egasining o'z YouTube kanali: statistika (rasmiy API) va video yuklash."""
from __future__ import annotations

from . import P, ToolError, params, tool
from .files import resolve


def _yt():
    from ..integrations import youtube

    return youtube


@tool(
    "youtube_my_channel", "Mening YouTube kanalim",
    "The owner's own connected YouTube channel via the official API: subscribers, total views, video count, "
    "the last 28 days (views, watch hours, average view duration, subscribers gained/lost) and recent videos "
    "with their privacy status. Includes private and unlisted videos. Use for 'my channel' questions. "
    "The owner may have SEVERAL channels connected (for example 'My Engineering Channel' — engineering failures, and "
    "'My Automation Channel' — AI/business automation). Pass channel to pick one by name; leave it empty to get the "
    "default channel and a list of every connected channel, which is how you discover the exact names.",
    params([], days=P("integer", "Analytics period in days, default 28"), limit=P("integer", "Recent videos, default 10"),
           channel=P("string", "Channel name or id, e.g. 'My Automation Channel'. Empty = the default channel")),
    timeout=90,
    available=lambda: _yt().connected(),
)
async def youtube_my_channel(days: int = 28, limit: int = 10, channel: str = "", ctx=None) -> str:
    """Kanal bo'yicha hisobot. Kanal aytilmasa - ULANGAN HAMMA kanal bo'yicha.

    Ilgari kanal aytilmasa faqat standart kanal ko'rsatilardi, shuning uchun Jarvis
    «bitta kanal ulangan» deb noto'g'ri javob berib qo'yardi.
    """
    yt = _yt()
    try:
        if channel:
            with yt.use(yt.find_channel(channel)):
                return await _one_channel(yt, days, limit)
        chans = yt.channels()
        if len(chans) <= 1:
            with yt.use(yt.default_channel()):
                return await _one_channel(yt, days, limit)
        parts = [f"ULANGAN KANALLAR: {len(chans)} ta - " + ", ".join(c.get("title") or c["id"] for c in chans)]
        for c in chans:
            with yt.use(c["id"]):
                parts.append(await _one_channel(yt, days, limit))
        return ("\n\n").join(parts)
    except yt.YouTubeError as exc:
        raise ToolError(str(exc)) from exc


async def _one_channel(yt, days: int, limit: int) -> str:
    try:
        ch = await yt.my_channel()
        vids = await yt.recent_videos(ch["uploads"], max(1, min(int(limit or 10), 50)))
        try:
            a = await yt.analytics(max(1, min(int(days or 28), 365)))
            stats = (f"{a['start']}…{a['end']}: ko'rish {a['views']}, tomosha {a['watch_hours']} soat, o'rtacha "
                     f"{a['avg_view_seconds']} s, obunachi +{a['subs_gained']} / -{a['subs_lost']}")
        except yt.YouTubeError as exc:
            stats = f"Analytics olinmadi: {exc}"
    except yt.YouTubeError as exc:
        raise ToolError(str(exc)) from exc
    subs = "yashirin" if ch["subscribers"] is None else ch["subscribers"]
    lines = [f"Kanal: {ch['title']} ({ch['url']})", f"Obunachi: {subs} · jami ko'rish: {ch['views']} · video: {ch['videos']}",
             stats]
    if vids:
        lines.append("Oxirgi videolar:")
        lines += [f"- {v['published']} [{v['privacy']}] {v['title']} — {v['views']} ko'rish, {v['likes']} layk, "
                  f"{v['comments']} izoh · {v['url']}" for v in vids]
    else:
        lines.append("Kanalda hali video yo'q.")
    all_ch = yt.channels()
    if len(all_ch) > 1:  # agent qaysi nomlarni berishi mumkinligini shu yerdan biladi
        lines.append("Ulangan kanallar (channel= parametriga shu nomlarni bering): "
                     + ", ".join(c["title"] for c in all_ch))
    return "\n".join(lines)


@tool(
    "youtube_upload", "YouTube'ga video yuklash",
    "Upload a video file to one of the owner's connected YouTube channels. Default privacy is 'private' so the "
    "owner can review it in YouTube Studio first; use 'public' or 'unlisted' ONLY if the owner explicitly asked. "
    "The owner may have SEVERAL channels, each with its own subject and audience — for example 'My Engineering Channel' "
    "(engineering failures) and 'My Automation Channel' (AI and business automation). ALWAYS pass channel when more "
    "than one is connected; run youtube_my_channel with no channel first if you are unsure of the exact names. "
    "Write the title/description/tags in that channel's language (both of the above: English). ai_content=true "
    "marks AI voice or AI-generated visuals (YouTube requires this disclosure for realistic AI content).",
    params(["path", "title"], path=P("string", "Video file path"), title=P("string", "Title, max 100 chars"),
           description=P("string"), tags=P("array", "Tags", items={"type": "string"}),
           privacy=P("string", "private | unlisted | public", enum=["private", "unlisted", "public"]),
           ai_content=P("boolean", "Contains AI voice/visuals, default true"),
           channel=P("string", "Which channel to upload to, by name or id, e.g. 'My Automation Channel'")),
    risk="ask", timeout=3600,
    available=lambda: _yt().connected(),
)
async def youtube_upload(path: str, title: str, description: str = "", tags: list[str] | None = None,
                         privacy: str = "private", ai_content: bool = True, channel: str = "", ctx=None) -> str:
    yt = _yt()
    file = resolve(path)
    if not file.is_file():
        raise ToolError(f"Fayl topilmadi: {file}")
    if privacy not in ("private", "unlisted", "public"):
        privacy = "private"
    try:
        target = yt.find_channel(channel) if channel else yt.default_channel()
    except yt.YouTubeError as exc:
        raise ToolError(str(exc)) from exc
    where = next((c["title"] for c in yt.channels() if c["id"] == target), target)
    if ctx:
        await ctx.progress(f"«{where}» kanaliga yuklanmoqda: {file.name} ({file.stat().st_size // 1_048_576} MB)")
    try:
        res = await yt.upload(file, title, description, tags, privacy, synthetic=bool(ai_content),
                              progress=ctx.progress if ctx else None, channel=target)
    except yt.YouTubeError as exc:
        raise ToolError(str(exc)) from exc
    note = ""
    if res["privacy"] == "private" and privacy != "private":
        note = (" YouTube tasdiqlanmagan ilovadan yuklangan videoni yopiq qoldirdi — Studio'da o'zingiz "
                "«Public» qilasiz.")
    return (f"«{where}» kanaliga yuklandi ({res['privacy']}): {res['url']} · tahrirlash: {res['studio']}.{note} "
            "Muqova (thumbnail) va ommaga chiqarishni Studio'da tekshiring.")


@tool(
    "youtube_autopilot", "YouTube avtopilot",
    "Daily Shorts autopilot for the owner's channel (My Engineering Channel): each day one fact-checked Short from "
    "youtube/shorts_bank.json is rendered with free-licensed photos and scheduled to publish automatically. "
    "action=status shows progress and the log; action=run fills any empty day in the next 2 days now.",
    params(["action"], action=P("string", enum=["status", "run"])),
    timeout=1800,
    available=lambda: _yt().connected(),
)
async def youtube_autopilot(action: str = "status", ctx=None) -> str:
    from .. import yt_autopilot as ap

    if action == "run":
        return await ap.run_once(progress=ctx.progress if ctx else None)
    tail = ""
    try:
        tail = "\n".join(ap.LOG.read_text(encoding="utf-8").splitlines()[-8:])
    except OSError:
        pass
    return ap.status_text() + ("\nOxirgi yozuvlar:\n" + tail if tail else "")


@tool(
    "youtube_longform", "Uzun YouTube videolar",
    "Long-form documentary autopilot for the owner's channel (goal: 1,000 subscribers + 4,000 watch hours). "
    "action=status: progress and recent log; analyze: daily analytics of our videos + competitor top videos -> "
    "insights report and new topics in the queue; scripts: write fact-checked scripts from Wikipedia for queued "
    "topics; run: full daily cycle (analyze, scripts, render and schedule upload). Rendering takes 10-20 minutes.",
    params(["action"], action=P("string", enum=["status", "analyze", "scripts", "run"])),
    timeout=3600,
    available=lambda: _yt().connected(),
)
async def youtube_longform(action: str = "status", ctx=None) -> str:
    from .. import yt_autopilot as ap
    from .. import yt_longform as lf

    if action == "analyze":
        return await lf.analyze_and_plan()
    if action == "scripts":
        made = await lf.ensure_scripts()
        return "Yangi ssenariylar: " + (", ".join(made) or "kerak emas yoki yozilmadi (jurnalni ko'ring)")
    if action == "run":
        return await lf.run_daily(progress=ctx.progress if ctx else None)
    lines = []
    try:
        lines = [x for x in ap.LOG.read_text(encoding="utf-8").splitlines() if "Uzun" in x or "Tahlil" in x][-8:]
    except OSError:
        pass
    nl = chr(10)
    return lf.status_text() + (nl + "Oxirgi yozuvlar:" + nl + nl.join(lines) if lines else "")


@tool(
    "youtube_edit_video", "YouTube videoni tahrirlash",
    "Change the title, description or tags of a video on one of the owner's channels (video id or youtu.be link). "
    "Only fields you pass are changed. Use for fixing descriptions, better titles after analysis, adding links. "
    "If the owner has several channels connected (for example 'My Engineering Channel' and 'My Automation Channel'), pass "
    "channel — the one that OWNS the video, otherwise the edit is rejected as not yours.",
    params(["video"], video=P("string", "Video id or URL"), title=P("string"), description=P("string"),
           tags=P("array", items={"type": "string"}),
           channel=P("string", "Channel that owns the video, by name or id, e.g. 'My Automation Channel'")),
    risk="ask", timeout=60,
    available=lambda: _yt().connected(),
)
async def youtube_edit_video(video: str, title: str = "", description: str = "", tags: list[str] | None = None,
                             channel: str = "", ctx=None) -> str:
    import re as _re

    yt = _yt()
    m = _re.search(r"(?:v=|youtu\.be/|shorts/|video/)([\w-]{11})", video)
    vid = m.group(1) if m else video.strip()
    try:
        with yt.use(yt.find_channel(channel) if channel else yt.default_channel()):
            await yt.update_video(vid, title or None, description or None, tags)
    except yt.YouTubeError as exc:
        raise ToolError(str(exc)) from exc
    return f"Yangilandi: https://youtu.be/{vid}"


@tool(
    "youtube_nazorat", "YouTube nazorat",
    "Full supervisory check of every connected YouTube channel, the same one that runs by itself three times "
    "a day (08:00, 14:00, 20:00). Checks: videos whose scheduled time passed but never went public (it opens "
    "them), how many videos are still queued ahead, leftover private duplicate copies, missing thumbnails, "
    "the owner's targets (5-10 subscribers a day, Shorts 1,500-5,000 views, long videos 500-2,000), unanswered "
    "comments, and whether today's review and repackaging agents ran. Use it when the owner asks how the "
    "channels are doing or to check them now.",
    params([]),
    timeout=1800,
    available=lambda: _yt().connected(),
)
async def youtube_nazorat(ctx=None) -> str:
    from .. import yt_channels, yt_nazorat
    from ..yt_autopilot import use_channel

    yt = _yt()
    out = []
    for c in yt_channels.enabled():
        try:
            with use_channel(c.key), yt.use_role(c.role):
                out.append(f"=== {c.title} ===\n" + await yt_nazorat.run_once())
        except Exception as exc:
            out.append(f"=== {c.title} ===\nXATO: {exc}")
    return "\n\n".join(out) or "Ulangan kanal yo'q."


@tool(
    "sifat_nazorat", "Sifat nazorati bo'limi",
    "Quality-control department for the YouTube agents, the same check that runs by itself every day at 06:00. "
    "For every agent (script writers, editor, narrator voice, thumbnail maker, teaser maker, comment replier, "
    "repackager, reviewer, growth agent) it checks the work itself - video file opens, has sound, sound is not "
    "silent or clipped, right orientation and length, thumbnail size, script length, no leaked tags, teaser on "
    "the right channel, errors in the log - and the real result (views per hour of what the agent produced). "
    "A broken agent is switched off on the spot and put on probation; a weak writer has its working method "
    "replaced with a better one. It never deletes videos and never writes new code. Use it when the owner asks "
    "how the agents are working, whether quality is fine, or which agent was fired or replaced.",
    params([]),
    timeout=1800,
    available=lambda: _yt().connected(),
)
async def sifat_nazorat(ctx=None) -> str:
    from .. import sifat, yt_channels
    from ..yt_autopilot import use_channel

    yt = _yt()
    out = []
    for c in yt_channels.enabled():
        try:
            with use_channel(c.key), yt.use_role(c.role):
                out.append(f"=== {c.title} ===\n" + await sifat.run_once())
        except Exception as exc:
            out.append(f"=== {c.title} ===\nXATO: {exc}")
    return "\n\n".join(out) or "Ulangan kanal yo'q."


@tool(
    "youtube_osish", "YouTube o'sish agentlari",
    "Four growth agents for the YouTube channels. part=qidiruv: what people type into YouTube search right now "
    "and how crowded each phrase is (topics and titles are chosen from this). part=yangilik: the news watcher "
    "- when a bridge/building/dam collapses somewhere it publishes a timely Short the same day. part=ushlash: "
    "where viewers stop watching, measured per video (the writers get the exact passages that lost viewers). "
    "part=tarqatish: published Shorts prepared for TikTok/Instagram/Facebook in workspace/tarqatish (video + "
    "ready captions; uploading there is manual). action=status shows the current state, action=run runs that "
    "agent now. All four run by themselves in the daily cycle.",
    params(["part"], part=P("string", enum=["qidiruv", "yangilik", "ushlash", "tarqatish"]),
           action=P("string", enum=["status", "run"])),
    timeout=1800,
    available=lambda: _yt().connected(),
)
async def youtube_osish(part: str, action: str = "status", ctx=None) -> str:
    from .. import yt_channels, yt_qidiruv, yt_tarqatish, yt_ushlash, yt_yangilik
    from ..yt_autopilot import use_channel

    modul = {"qidiruv": yt_qidiruv, "yangilik": yt_yangilik, "ushlash": yt_ushlash, "tarqatish": yt_tarqatish}.get(part)
    if not modul:
        raise ToolError("part: qidiruv | yangilik | ushlash | tarqatish")
    yt = _yt()
    out = []
    for c in yt_channels.enabled():
        try:
            with use_channel(c.key), yt.use_role(c.role):
                out.append(f"=== {c.title} ===\n" + (await modul.run_once() if action == "run" else modul.holat_matni()))
        except Exception as exc:
            out.append(f"=== {c.title} ===\nXATO: {exc}")
    return "\n\n".join(out) or "Ulangan kanal yo'q."


@tool(
    "youtube_tarjima", "YouTube tarjimon",
    "Translator for the YouTube channels, for the highest-paying countries. It translates each video's title "
    "and description into German, Norwegian, Dutch, French, Swedish, Danish and Japanese (YouTube then shows "
    "the viewer the version in their own language) and adds translated subtitle tracks (German, Norwegian, "
    "Dutch, French) to long videos. It runs by itself in the daily cycle. action=status: what has been "
    "translated so far; action=run: translate the next batch now. It does not dub the audio - the YouTube API "
    "does not allow uploading extra audio tracks.",
    params(["action"], action=P("string", enum=["status", "run"])),
    timeout=1800,
    available=lambda: _yt().connected(),
)
async def youtube_tarjima(action: str = "status", ctx=None) -> str:
    from .. import yt_channels, yt_tarjima
    from ..yt_autopilot import use_channel

    yt = _yt()
    out = []
    for c in yt_channels.enabled():
        try:
            with use_channel(c.key), yt.use_role(c.role):
                out.append(f"=== {c.title} ===\n"
                           + (await yt_tarjima.run_once() if action == "run" else yt_tarjima.holat_matni()))
        except Exception as exc:
            out.append(f"=== {c.title} ===\nXATO: {exc}")
    return "\n\n".join(out) or "Ulangan kanal yo'q."
