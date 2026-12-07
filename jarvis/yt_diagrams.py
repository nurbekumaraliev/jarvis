"""Animatsion chizmalar (Manim): ssenariydagi raqam, taqqoslash, sana va sabablarni harakatli grafikaga aylantiradi.

1. LLM ssenariy + manbadan 3–5 ta chizma rejasini tuzadi (faqat manbadagi raqamlar — tekshiriladi).
2. Har biri .venv-manim muhitida Manim bilan mp4 qilib chiziladi (sahna uzunligiga moslab).
3. Uzun video zavodi bu kliplarni tegishli sahnalarga qo'yadi.
"""
from __future__ import annotations

import asyncio
import json
import re
import subprocess
from pathlib import Path
from typing import Any

from . import config

MANIM_PY = config.ROOT / ".venv-manim" / "Scripts" / "python.exe"
TEMPLATES = Path(__file__).with_name("manim_templates.py")
CLASSES = {"stat": "StatScene", "compare": "CompareScene", "timeline": "TimelineScene", "chain": "ChainScene"}
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def available() -> bool:
    return MANIM_PY.exists() and TEMPLATES.exists()


PLAN_RULES = """You design animated explainer graphics for an engineering documentary. From the SCENES (numbered)
and the SOURCE, choose 3-5 moments where a graphic makes the story clearer. Allowed types:
- stat: {"value": "114", "label": "people killed", "sub": "Kansas City, July 17, 1981"}
- compare: {"items": [{"label": "Building code", "value": 100}, {"label": "Original design", "value": 60}], "unit": "%"}
- timeline: {"events": [{"date": "1979", "text": "short event"}, ...]} (3-5 events)
- chain: {"steps": ["cause", "effect", "result"]} (3-4 short steps, max 9 words each)
Every number and date MUST appear in the SOURCE. Short English labels. Each has a "title" (2-5 words).
Return ONLY JSON: {"diagrams": [{"scene": <scene number>, "type": "...", "title": "...", ...params}]}"""


def _numbers_ok(spec: dict[str, Any], source: str) -> bool:
    src = {n.replace(",", "").rstrip(".") for n in re.findall(r"\d[\d,.]*", source)}
    for n in re.findall(r"\d[\d,.]*", json.dumps(spec, ensure_ascii=False)):
        n = n.replace(",", "").rstrip(".")
        if n and n not in src and not any(x.startswith(n + ".") for x in src):
            return False
    return True


async def plan(scenes: list[dict[str, Any]], source: str) -> list[dict[str, Any]]:
    from .llm import router

    listing = "\n".join(f"{i}: {s['narration'][:300]}" for i, s in enumerate(scenes))
    res = await router.chat([{"role": "system", "content": PLAN_RULES},
                             {"role": "user", "content": f"SCENES:\n{listing}\n\nSOURCE:\n{source[:30_000]}"}],
                            tools=None, temperature=0.3)
    m = re.search(r"\{.*\}", res.text or "", re.S)
    try:
        items = json.loads(m.group(0)).get("diagrams", []) if m else []
    except json.JSONDecodeError:
        items = []
    out, seen = [], set()
    for d in items:
        try:
            idx = int(d.get("scene"))
        except (TypeError, ValueError):
            continue
        params = {k: v for k, v in d.items() if k not in ("scene", "type", "title")}
        if (d.get("type") in CLASSES and 0 < idx < len(scenes) and idx not in seen
                and not scenes[idx].get("chapter") and not scenes[idx].get("no_diagram")  # xarita/bob/obuna sahnasi emas
                and all(abs(idx - j) >= 4 for j in seen)  # chizmalar bir-biriga yopishmasin
                and _numbers_ok(params, source)):
            seen.add(idx)
            out.append(d)
    return out[:max(2, min(5, len(scenes) // 8))]


def _render_sync(spec: dict[str, Any], out_dir: Path, name: str, size: tuple[int, int]) -> Path | None:
    out_dir.mkdir(parents=True, exist_ok=True)
    spec_file = out_dir / f"{name}.json"
    spec_file.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    cmd = [str(MANIM_PY), "-m", "manim", "render", "-q", "h", "--fps", "30", "-r", f"{size[0]},{size[1]}",
           "--media_dir", str(out_dir / "manim"), "-o", f"{name}.mp4", "--disable_caching",
           str(TEMPLATES), CLASSES[spec["type"]]]
    env = {**__import__("os").environ, "DIAGRAM_SPEC": str(spec_file), "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=600, creationflags=NO_WINDOW)  # noqa: S603
    found = list((out_dir / "manim").rglob(f"{name}.mp4"))
    if r.returncode != 0 or not found:
        (out_dir / f"{name}.log").write_text((r.stdout or "") + (r.stderr or ""), encoding="utf-8")
        return None
    return found[0]


async def render_all(scenes: list[dict[str, Any]], source: str, out_dir: Path,
                     size: tuple[int, int] = (1920, 1080)) -> dict[int, str]:
    """{sahna raqami: mp4 yo'li}. Manim yo'q bo'lsa yoki xato bo'lsa — bo'sh (video baribir yasaladi)."""
    if not available():
        return {}
    result: dict[int, str] = {}
    for k, d in enumerate(await plan(scenes, source)):
        idx = int(d["scene"])
        spec = {**d, "duration": round(len(scenes[idx]["narration"].split()) * 0.36 + 0.8, 1)}
        try:
            path = await asyncio.to_thread(_render_sync, spec, out_dir, f"diagram{k:02d}", size)
        except Exception:  # noqa: BLE001
            path = None
        if path:
            result[idx] = str(Path(path).resolve())
    return result
