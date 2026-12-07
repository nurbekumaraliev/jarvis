"""Xarita kadri (katta kanallardagidek): voqea joyiga kosmosdan yaqinlashish — uzoq xarita → yaqin xarita + qizil nuqta.

Koordinatalar Wikipedia'dan, xarita OpenStreetMap plitalaridan (bepul; plitalar diskda saqlanadi, bir videoga ~60 ta).
Tavsifda «Map data © OpenStreetMap contributors» yoziladi.
"""
from __future__ import annotations

import math
from pathlib import Path

import httpx

from . import config

TILE = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
UA = {"User-Agent": "JarvisDocMaps/1.0 (low-volume documentary map renderer; tiles cached locally)"}
CACHE = config.DATA / "osm-tiles"
CREDIT = {"title": "Map", "author": "OpenStreetMap contributors", "license": "ODbL", "page": "https://www.openstreetmap.org/copyright"}


async def coords(wiki: str) -> tuple[float, float] | None:
    from .yt_longform import wiki_get

    data = await wiki_get({"action": "query", "format": "json", "prop": "coordinates", "redirects": 1, "titles": wiki})
    for page in (data.get("query") or {}).get("pages", {}).values():
        for c in page.get("coordinates") or []:
            return float(c["lat"]), float(c["lon"])
    # zaxira: Wikidata (P625 — koordinatalar)
    data = await wiki_get({"action": "query", "format": "json", "prop": "pageprops", "redirects": 1, "titles": wiki})
    qid = next((p.get("pageprops", {}).get("wikibase_item") for p in (data.get("query") or {}).get("pages", {}).values()),
               None)
    if not qid:
        return None
    from .yt_longform import HEADERS

    async with httpx.AsyncClient(timeout=20, headers=HEADERS) as http:
        r = await http.get("https://www.wikidata.org/w/api.php",
                           params={"action": "wbgetclaims", "format": "json", "entity": qid, "property": "P625"})
    try:
        v = r.json()["claims"]["P625"][0]["mainsnak"]["datavalue"]["value"]
        return float(v["latitude"]), float(v["longitude"])
    except (KeyError, IndexError, ValueError):
        return None


def _xy(lat: float, lon: float, z: int) -> tuple[float, float]:
    n = 2 ** z
    x = (lon + 180) / 360 * n
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return x, y


async def _tile(http: httpx.AsyncClient, z: int, x: int, y: int) -> Path | None:
    n = 2 ** z
    x %= n
    if not 0 <= y < n:
        return None
    p = CACHE / str(z) / str(x) / f"{y}.png"
    if p.exists():
        return p
    try:
        r = await http.get(TILE.format(z=z, x=x, y=y))
    except httpx.HTTPError:
        return None
    if r.status_code != 200:
        return None
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(r.content)
    return p


async def render(lat: float, lon: float, z: int, out: Path, label: str, size=(2208, 1242)) -> Path | None:
    """Markazi (lat, lon) bo'lgan xarita rasmi: qorong'i uslub, qizil nuqta va nom."""
    from PIL import Image, ImageDraw, ImageFilter, ImageOps

    from .tools.media import _font

    w, h = size
    cx, cy = _xy(lat, lon, z)
    px, py = cx * 256 - w / 2, cy * 256 - h / 2  # chap-yuqori burchak (piksel)
    canvas = Image.new("RGB", (w, h), (20, 22, 28))
    got = 0
    async with httpx.AsyncClient(timeout=20, headers=UA) as http:
        for ty in range(int(py // 256), int((py + h) // 256) + 1):
            for tx in range(int(px // 256), int((px + w) // 256) + 1):
                t = await _tile(http, z, tx, ty)
                if t:
                    canvas.paste(Image.open(t).convert("RGB"), (int(tx * 256 - px), int(ty * 256 - py)))
                    got += 1
    if got < 4:
        return None
    # qorong'i «hujjatli film» xaritasi: kulrang → to'q ko'k tus
    g = ImageOps.grayscale(canvas)
    g = ImageOps.autocontrast(g, cutoff=1)  # suv — to'q, quruqlik — ochroq, yo'llar — yorug'
    img = ImageOps.colorize(g, black=(8, 12, 22), mid=(40, 50, 68), white=(120, 135, 160)).convert("RGBA")
    d = ImageDraw.Draw(img)
    r = int(min(w, h) * 0.014)
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([w / 2 - r * 4, h / 2 - r * 4, w / 2 + r * 4, h / 2 + r * 4], fill=(230, 40, 40, 120))
    img = Image.alpha_composite(img, glow.filter(ImageFilter.GaussianBlur(r * 2)))
    d = ImageDraw.Draw(img)
    d.ellipse([w / 2 - r, h / 2 - r, w / 2 + r, h / 2 + r], fill=(235, 45, 45, 255), outline=(255, 255, 255, 255), width=3)
    if label:
        font = _font(int(min(w, h) * 0.04))
        text = label.upper()
        tw = font.getlength(text)
        d.text((w / 2 - tw / 2, h / 2 + r * 3), text, font=font, fill=(255, 255, 255, 255),
               stroke_width=4, stroke_fill=(0, 0, 0, 255))
    small = _font(int(min(w, h) * 0.018))
    d.text((w * 0.09, h * 0.9), "© OpenStreetMap contributors", font=small, fill=(200, 200, 200, 200))
    out.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out, quality=92)
    return out


async def establishing(wiki: str, label: str, folder: Path) -> tuple[str, str] | None:
    """(uzoq xarita, yaqin xarita) rasm yo'llari yoki None."""
    c = await coords(wiki)
    if not c:
        return None
    wide = await render(c[0], c[1], 5, folder / "map_wide.jpg", "")
    close = await render(c[0], c[1], 13, folder / "map_close.jpg", label)
    if not wide or not close:
        return None
    return str(wide.resolve()), str(close.resolve())
