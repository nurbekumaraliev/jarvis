"""«My Automation Channel» uchun kadr: stok rasm emas, ISHLAYOTGAN KODNING O'ZI.

Muammo: bu kanal egasining haqiqiy tizimi haqida, lekin kadrlarda «red stop sign»,
«empty office desk» kabi stok suratlar turardi. Shunday kadr videoni darhol arzon va
sun'iy ko'rsatadi - tomoshabin «yana bir AI kanal» deb o'tib ketadi.

Yechim: har sahnaga o'sha sahna gapirayotgan narsaning HAQIQIY kodi chiziladi -
qora fon, dasturchi shrifti, qator raqamlari, bitta qator ajratib ko'rsatiladi.
Bunday kadr ishonch uyg'otadi, chunki u haqiqat: kod loyihadan olinadi.

Kalit, parol yoki token bo'lgan qator kadrga TUSHMAYDI.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import config

SHRIFT = r"C:\Windows\Fonts\consola.ttf"
SHRIFT_QALIN = r"C:\Windows\Fonts\consolab.ttf"
FON = (16, 18, 24)
MATN = (214, 220, 232)
XIRA = (96, 104, 122)
KALIT = (122, 162, 247)      # def, class, if, return…
SATR = (158, 206, 106)       # "matn"
IZOH = (86, 95, 115)
URG_U = (255, 92, 92)        # ajratilgan qator chizig'i

KALIT_SO_Z = re.compile(r"\b(def|class|return|if|elif|else|for|while|try|except|finally|with|import|from|"
                        r"async|await|lambda|raise|yield|not|and|or|in|is|None|True|False)\b")
MAXFIY = re.compile(r"(?i)(api[_-]?key|secret|token|password|passwd|bearer|authorization|["
                    r"A-Za-z0-9_\-]{32,})")


def _fayl(rel: str) -> Path:
    rel = str(rel).replace("/", "\\")
    p = config.ROOT / "jarvis" / rel
    return p if p.exists() else config.ROOT / rel


def parcha(fayllar: list[str], kalitlar: str, qator_soni: int = 12) -> tuple[list[str], int]:
    """Gapga eng mos kod parchasini topadi. Qaytaradi: qatorlar va ajratiladigan qator indeksi."""
    so_zlar = [w.lower() for w in re.findall(r"[a-z_]{4,}", kalitlar.lower())]
    eng_yaxshi: tuple[int, list[str], int] = (-1, [], 0)
    for rel in fayllar or []:
        f = _fayl(rel)
        try:
            barcha = f.read_text(encoding="utf-8").split("\n")
        except OSError:
            continue
        toza = ["" if MAXFIY.search(ln) else ln.rstrip() for ln in barcha]
        for i in range(0, max(1, len(toza) - qator_soni)):
            blok = toza[i:i + qator_soni]
            matn = " ".join(blok).lower()
            ball = sum(3 for w in so_zlar if w in matn)
            ball += sum(1 for ln in blok if ln.strip().startswith(("def ", "async def ", "class ")))
            ball -= sum(2 for ln in blok if not ln.strip())        # bo'sh joy ko'p blok yaxshi ko'rinmaydi
            if ball > eng_yaxshi[0]:
                # izoh yoki hujjat satri emas, HAQIQIY mantiq qatori ajratilsin
                urg_u = next((j for j, ln in enumerate(blok)
                              if any(w in ln.lower() for w in so_zlar)
                              and not ln.strip().startswith(("#", '"""', "'''", '"', "'"))),
                             len(blok) // 2)
                eng_yaxshi = (ball, blok, urg_u)
    return eng_yaxshi[1], eng_yaxshi[2]


def _bo_ya(draw, x: int, y: int, satr: str, font, kichik):
    """Oddiy ranglash: kalit so'z, matn va izoh ajralib tursin."""
    if satr.strip().startswith("#"):
        draw.text((x, y), satr, font=font, fill=IZOH)
        return
    pos = 0
    for m in re.finditer(r'"[^"]*"|\'[^\']*\'|' + KALIT_SO_Z.pattern, satr):
        if m.start() > pos:
            draw.text((x + draw.textlength(satr[:pos], font=font), y), satr[pos:m.start()], font=font, fill=MATN)
        rang = SATR if m.group(0)[0] in "\"'" else KALIT
        draw.text((x + draw.textlength(satr[:m.start()], font=font), y), m.group(0), font=font, fill=rang)
        pos = m.end()
    if pos < len(satr):
        draw.text((x + draw.textlength(satr[:pos], font=font), y), satr[pos:], font=font, fill=MATN)


def kadr(qatorlar: list[str], urg_u: int, out: Path, sarlavha: str = "", kenglik: int = 1080,
         balandlik: int = 1920) -> Path:
    """Kod kadrini chizadi va saqlaydi."""
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (kenglik, balandlik), FON)
    d = ImageDraw.Draw(img)
    # umumiy chekinishni olib tashlaymiz - kod o'ngga surilib, chetidan chiqib ketmasin
    bo_sh = min((len(ln) - len(ln.lstrip()) for ln in qatorlar if ln.strip()), default=0)
    qatorlar = [ln[bo_sh:] if len(ln) > bo_sh else ln for ln in qatorlar]
    # Bitta uzun qator butun kadrni mayda qilib yubormasin - uzunini qisqartiramiz.
    CHEK = 52
    qatorlar = [(ln[:CHEK - 1] + "…") if len(ln) > CHEK else ln for ln in qatorlar]
    eng_uzun = max((len(ln) for ln in qatorlar), default=40) + 4   # +4 = qator raqami
    joy = kenglik * 0.88
    o_lcham = max(20, min(int(kenglik / 24), int(joy / max(1, eng_uzun) / 0.6)))
    font = ImageFont.truetype(SHRIFT, o_lcham)
    qalin = ImageFont.truetype(SHRIFT_QALIN, o_lcham)
    kichik = ImageFont.truetype(SHRIFT, int(o_lcham * 0.85))

    qator_h = int(o_lcham * 1.62)
    blok_h = qator_h * len(qatorlar)
    y0 = (balandlik - blok_h) // 2
    chap = int(kenglik * 0.07)

    if sarlavha:
        d.rectangle([chap, y0 - qator_h * 2, kenglik - chap, y0 - qator_h], fill=(26, 29, 38))
        d.text((chap + 18, y0 - qator_h * 2 + 8), sarlavha[:42], font=kichik, fill=XIRA)

    for i, satr in enumerate(qatorlar):
        y = y0 + i * qator_h
        if i == urg_u:
            d.rectangle([chap - 14, y - 6, kenglik - chap + 14, y + qator_h - 6], fill=(32, 36, 48))
            d.rectangle([chap - 14, y - 6, chap - 8, y + qator_h - 6], fill=URG_U)
        d.text((chap, y), f"{i + 1:>2}", font=font, fill=XIRA)
        _bo_ya(d, chap + int(o_lcham * 2.0), y, satr, qalin if i == urg_u else font, kichik)

    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, quality=95)
    return out


def sahnaga(fayllar: list[str], matn: str, out: Path, sarlavha: str = "", kenglik: int = 1080,
            balandlik: int = 1920) -> Path | None:
    """Sahna matniga mos kod kadrini yasaydi. Kod topilmasa None."""
    qatorlar, urg_u = parcha(fayllar, matn)
    qatorlar = [ln for ln in qatorlar if ln.strip()][:12]
    if len(qatorlar) < 4:
        return None
    urg_u = min(urg_u, len(qatorlar) - 1)
    return kadr(qatorlar, urg_u, out, sarlavha, kenglik, balandlik)
