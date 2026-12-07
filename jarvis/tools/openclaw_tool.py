"""OpenClaw — Jarvis ichidagi ikkinchi agent.

Jarvis bitta kirish nuqtasi bo'lib qoladi (kompyuter va telefondagi Telegram). Kerak bo'lganda vazifani
OpenClaw agentiga (`openclaw agent --local`) beradi va uning javobini qaytaradi.

Kalit: OpenClaw o'zida kalit saqlamaydi. Har chaqiruvda Jarvis sozlamalaridagi Gemini kaliti faqat shu
jarayonning muhitiga (GEMINI_API_KEY) beriladi.

Xavfsizlik: OpenClaw kompyuterga to'liq kira oladi, shuning uchun vosita risk="ask": kompyuterda ruxsat
so'raydi, telefondan kelgan buyruqda Jarvisning umumiy qoidasi bo'yicha bloklanadi (Avto rejim bundan mustasno).
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import uuid
from pathlib import Path

from .. import config, settings
from . import P, ToolError, params, tool

# gemini-3-flash-preview bepul tarifda OpenClaw'ning katta so'rovida qotib qolardi (2026-11-30 sinovi)
DEFAULT_MODEL = "gemini-3.5-flash-lite"
IDLE_TIMEOUT_TEXT = "did not produce a response before the model idle timeout"
SESSION_FILE = config.DATA / "openclaw_session.txt"


def _openclaw_cmd() -> str | None:
    found = shutil.which("openclaw.cmd") or shutil.which("openclaw")
    if found:
        return found
    appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    candidate = Path(appdata) / "npm" / "openclaw.cmd"
    return str(candidate) if candidate.exists() else None


def _available() -> bool:
    return _openclaw_cmd() is not None


def _session_id(new: bool) -> str:
    if not new and SESSION_FILE.exists():
        sid = SESSION_FILE.read_text(encoding="utf-8").strip()
        if sid:
            return sid
    sid = f"jarvis-{uuid.uuid4().hex[:12]}"
    SESSION_FILE.parent.mkdir(parents=True, exist_ok=True)
    SESSION_FILE.write_text(sid, encoding="utf-8")
    return sid


def _model_ref(model: str | None) -> str:
    name = (model or DEFAULT_MODEL).strip()
    return name if "/" in name else f"google/{name}"


def _reply_text(raw: str) -> str:
    """`--json` chiqishidan agent javobini ajratadi; tushunmasa, xom matnni qaytaradi."""
    start = raw.find("{")
    if start >= 0:
        try:
            data = json.loads(raw[start:])
        except json.JSONDecodeError:
            data = None
        if isinstance(data, dict):
            if data.get("ok") is False:
                err = data.get("error")
                msg = err.get("message") if isinstance(err, dict) else err
                raise ToolError(f"OpenClaw xatosi: {msg or raw[-800:]}")
            for key in ("reply", "text", "output", "message", "result"):
                val = data.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()
                if isinstance(val, dict):
                    inner = val.get("text") or val.get("content")
                    if isinstance(inner, str) and inner.strip():
                        return inner.strip()
            result = data.get("result")
            payloads = data.get("payloads") or (result.get("payloads") if isinstance(result, dict) else None)
            if isinstance(payloads, list):
                texts = [p.get("text", "") for p in payloads if isinstance(p, dict) and p.get("text")]
                if texts:
                    return "\n\n".join(texts).strip()
            return json.dumps(data, ensure_ascii=False)[:6000]
    return raw.strip()


@tool(
    "openclaw_vazifa", "OpenClaw",
    "Delegate a task to the OpenClaw agent (a second, fully capable AI agent on this PC with its own tools, "
    "skills, browser and shell). Use it when the user says 'OpenClaw' / 'openclaw orqali', or when Jarvis's own "
    "tools cannot do the task. Write the task as a complete, self-contained instruction (OpenClaw does not see "
    "this chat). The conversation with OpenClaw continues between calls; set new_session=true to start fresh.",
    params(["task"],
           task=P("string", "Full instruction for OpenClaw"),
           new_session=P("boolean", "Start a new OpenClaw conversation"),
           model=P("string", "Optional Gemini model id, e.g. gemini-3.5-flash"),
           thinking=P("string", "off|low|medium|high", enum=["off", "low", "medium", "high"])),
    risk="ask",
    timeout=900,
    available=_available,
)
async def openclaw_vazifa(task: str, new_session: bool = False, model: str | None = None,
                          thinking: str | None = None, ctx=None) -> str:
    cmd = _openclaw_cmd()
    if not cmd:
        raise ToolError("OpenClaw topilmadi. Uni o'rnating: https://docs.openclaw.ai/install")
    key = (settings.get("llm", "gemini", "api_key") or "").strip()
    if not key:
        raise ToolError("Gemini kaliti yo'q: Integratsiyalar → Google Gemini bo'limida kalitni saqlang.")
    text = (task or "").strip()
    if not text:
        raise ToolError("Vazifa matni bo'sh.")

    msg_file = config.DATA / f"openclaw-task-{uuid.uuid4().hex[:8]}.md"
    msg_file.write_text(text, encoding="utf-8")
    args = [cmd, "agent", "--local", "--agent", "main", "--session-id", _session_id(bool(new_session)),
            "--model", _model_ref(model), "--message-file", str(msg_file), "--timeout", "840", "--json"]
    if thinking:
        args += ["--thinking", thinking]

    env = os.environ.copy()
    env["GEMINI_API_KEY"] = key
    env["OPENCLAW_NO_BANNER"] = "1"
    env["NO_COLOR"] = "1"
    if ctx is not None:
        await ctx.progress("OpenClaw ishlayapti…")
    proc = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, stdin=asyncio.subprocess.DEVNULL,
        cwd=str(config.WORKSPACE), env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        out, err = await asyncio.wait_for(proc.communicate(), timeout=870)
    except asyncio.TimeoutError:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, check=False)  # noqa: S603,S607
        raise ToolError("OpenClaw 14 daqiqada tugatmadi va to'xtatildi.") from None
    finally:
        msg_file.unlink(missing_ok=True)

    stdout = out.decode("utf-8", errors="replace")
    stderr = err.decode("utf-8", errors="replace")
    if proc.returncode not in (0, None) and "{" not in stdout:
        tail = "\n".join(line for line in stderr.splitlines() if "WSL" not in line)[-1500:]
        raise ToolError(f"OpenClaw xato bilan tugadi (kod {proc.returncode}): {tail or stdout[-1500:]}")
    reply = _reply_text(stdout)
    if IDLE_TIMEOUT_TEXT in reply:
        raise ToolError("OpenClaw modeli (Gemini) javob bermadi — bepul limit yoki tarmoq band. "
                        "Birozdan keyin qayta urinib ko'ring yoki boshqa model bering (model parametri).")
    return reply
