"""Egamning Claude bilan yozishmalarini o'qish va limit hisobi vositalari."""
from __future__ import annotations

from .. import limit, yozishmalar
from . import P, params, tool


@tool(
    "claude_yozishmalar", "Claude yozishmalari",
    "Search ALL past conversations between the owner and Claude (Claude Code chats on this computer): what the owner "
    "ordered, decided or asked, and what Claude did and answered. Use when the owner refers to something said earlier "
    "('I told Claude...', 'as we agreed', 'what did we decide about X'), before doing a task the owner already "
    "explained to Claude, or to learn how Claude solved a similar problem. who='ega' for owner messages only, "
    "'claude' for Claude's answers. day='2026-11-27' to limit to one day. Empty query = latest messages. "
    "Also action='yangila' re-reads new chats and adds new standing orders to EGAM-BUYRUQLARI.md.",
    params([], query=P("string", "words to search (any language)"),
           who=P("string", "'ega' | 'claude' | '' (both)"),
           day=P("string", "YYYY-MM-DD, optional"),
           count=P("integer", "how many results, default 15, max 40"),
           action=P("string", "'qidir' (default) | 'yangila'")),
    timeout=120,
)
async def claude_yozishmalar(query: str = "", who: str = "", day: str = "", count: int = 15,
                             action: str = "qidir", ctx=None) -> str:
    if action == "yangila":
        return await yozishmalar.yangi_buyruqlarni_yig()
    return await yozishmalar.qidir(query, who, day, count)


@tool(
    "limit_hisob", "Limit hisobi",
    "How much free AI limit (tokens) is used today, roughly how much is left, and how many tokens a given kind of job "
    "takes (job = tool name like team_task, director_task, code_agent, make_video, youtube_longform). Use BEFORE "
    "starting any big multi-step job to tell the owner the expected cost, and when the owner asks about limit.",
    params([], job=P("string", "tool/job name, optional")),
    timeout=20,
)
async def limit_hisob(job: str = "", ctx=None) -> str:
    return limit.hisobot(job)
