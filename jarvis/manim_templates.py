"""Manim shablonlari — My Engineering Channel uslubidagi animatsion chizmalar (alohida .venv-manim muhitida ishlaydi).

Parametrlar DIAGRAM_SPEC muhit o'zgaruvchisidagi JSON fayldan o'qiladi:
  {"type": "stat"|"compare"|"timeline"|"chain", "duration": soniya, ...}
LaTeX ishlatilmaydi (faqat Text) — qo'shimcha o'rnatish kerak emas.
"""
import json
import os

from manim import (DOWN, LEFT, RIGHT, UP, Arrow, Create, FadeIn, GrowFromEdge, Line, Rectangle, RoundedRectangle,
                   Scene, Text, VGroup, Write, config, rate_functions)

NAVY, LIGHT, MUTED, RED, STEEL = "#0b1220", "#e2e8f0", "#94a3b8", "#e53935", "#3b5578"
FONT = "Bahnschrift"
SPEC = json.load(open(os.environ["DIAGRAM_SPEC"], encoding="utf-8"))
config.background_color = NAVY


def _grid(scene):
    """Muhandislik «chizma qog'ozi» foni — bo'sh qorong'i ekran o'rniga professional ko'rinish."""
    g = VGroup()
    for x in range(-8, 9):
        g.add(Line([x, -4.5, 0], [x, 4.5, 0], stroke_width=1, color=STEEL, stroke_opacity=0.18))
    for y in range(-5, 6):
        g.add(Line([-8, y * 0.9, 0], [8, y * 0.9, 0], stroke_width=1, color=STEEL, stroke_opacity=0.18))
    scene.add(g)


def _hold(scene, used):
    scene.wait(max(0.5, float(SPEC.get("duration", 8)) - used))


def _title(text):
    t = Text(text.upper(), font=FONT, weight="BOLD", color=LIGHT).scale(0.62).to_edge(UP, buff=0.55)
    bar = Line(t.get_corner(DOWN + LEFT), t.get_corner(DOWN + LEFT) + RIGHT * min(1.6, t.width), color=RED,
               stroke_width=6).shift(DOWN * 0.18)
    return VGroup(t, bar)


class StatScene(Scene):
    """Katta raqam/qiymat paydo bo'ladi + yorliq. Masalan: 114 / PEOPLE KILLED."""
    def construct(self):
        _grid(self)
        title = _title(SPEC.get("title", ""))
        value = Text(str(SPEC["value"]), font=FONT, weight="BOLD", color=LIGHT).scale(3.6)
        label = Text(SPEC.get("label", "").upper(), font=FONT, weight="BOLD", color=RED).scale(0.95).next_to(value, DOWN, buff=0.45)
        sub = Text(SPEC.get("sub", ""), font=FONT, color=MUTED).scale(0.6).next_to(label, DOWN, buff=0.4)
        VGroup(value, label, sub).move_to([0, -0.3, 0])
        self.play(FadeIn(title), run_time=0.5)
        self.play(FadeIn(value, scale=0.6), run_time=1.0, rate_func=rate_functions.ease_out_back)
        self.play(Write(label), run_time=0.8)
        if SPEC.get("sub"):
            self.play(FadeIn(sub, shift=UP * 0.2), run_time=0.6)
        _hold(self, 2.9)


class CompareScene(Scene):
    """Gorizontal ustunlar: [{"label": "Building code", "value": 100}, ...] — foiz yoki son."""
    def construct(self):
        _grid(self)
        title = _title(SPEC.get("title", ""))
        items = SPEC["items"][:4]
        top = max(float(i["value"]) for i in items) or 1
        rows = VGroup()
        for k, it in enumerate(items):
            lab = Text(it["label"], font=FONT, color=LIGHT).scale(0.62)
            width = 8.0 * float(it["value"]) / top
            bar = Rectangle(width=max(width, 0.05), height=0.7, fill_opacity=1, stroke_width=0,
                            fill_color=RED if k == len(items) - 1 else STEEL)
            val = Text(f"{it['value']}{SPEC.get('unit', '')}", font=FONT, weight="BOLD", color=LIGHT).scale(0.62)
            rows.add(VGroup(lab, bar, val))
        for k, (lab, bar, val) in enumerate(rows):
            y = 1.2 - k * 1.25
            lab.move_to([-4.6, y + 0.45, 0], aligned_edge=LEFT)
            bar.move_to([-4.6, y - 0.1, 0], aligned_edge=LEFT)
            val.next_to(bar, RIGHT, buff=0.25)
        rows.move_to([0, -0.2, 0])  # markazga
        self.play(FadeIn(title), run_time=0.5)
        used = 0.5
        for lab, bar, val in rows:
            self.play(FadeIn(lab), GrowFromEdge(bar, LEFT), run_time=0.8)
            self.play(FadeIn(val), run_time=0.3)
            used += 1.1
        _hold(self, used)


class TimelineScene(Scene):
    """Vaqt chizig'i: [{"date": "1979", "text": "Design change approved by phone"}, ...]"""
    def construct(self):
        _grid(self)
        title = _title(SPEC.get("title", ""))
        events = SPEC["events"][:5]
        line = Line([-6, -0.3, 0], [6, -0.3, 0], color=STEEL, stroke_width=6)
        self.play(FadeIn(title), Create(line), run_time=0.9)
        used = 0.9
        n = len(events)
        for k, ev in enumerate(events):
            x = -5.2 + k * (10.4 / max(n - 1, 1))
            dot = RoundedRectangle(width=0.32, height=0.32, corner_radius=0.16, fill_opacity=1, stroke_width=0,
                                   fill_color=RED if k == n - 1 else LIGHT).move_to([x, -0.3, 0])
            date = Text(str(ev["date"]), font=FONT, weight="BOLD", color=LIGHT).scale(0.75).next_to(dot, UP, buff=0.35)
            words = str(ev["text"]).split()
            lines = [" ".join(words[i:i + 3]) for i in range(0, len(words), 3)][:4]
            txt = VGroup(*[Text(ln, font=FONT, color=LIGHT).scale(0.44) for ln in lines]).arrange(DOWN, buff=0.1)
            if txt.width > 10.4 / max(n - 1, 1) * 0.95 and n > 1:
                txt.scale_to_fit_width(10.4 / (n - 1) * 0.95)
            txt.next_to(dot, DOWN, buff=0.4)
            self.play(FadeIn(dot, scale=0.5), FadeIn(date, shift=DOWN * 0.2), FadeIn(txt), run_time=0.8)
            used += 0.8
        _hold(self, used)


class ChainScene(Scene):
    """Sabab zanjiri: ["Rod design changed", "Load on connection doubled", "Walkways fell"]"""
    def construct(self):
        _grid(self)
        title = _title(SPEC.get("title", ""))
        steps = SPEC["steps"][:4]
        boxes = VGroup()
        for k, s in enumerate(steps):
            words = str(s).split()
            lines = [" ".join(words[i:i + 3]) for i in range(0, len(words), 3)][:3]
            txt = VGroup(*[Text(ln, font=FONT, weight="BOLD", color=LIGHT).scale(0.6) for ln in lines]).arrange(DOWN, buff=0.12)
            if txt.width > 3.4:
                txt.scale_to_fit_width(3.4)
            box = RoundedRectangle(width=3.8, height=2.4, corner_radius=0.18, stroke_width=4,
                                   stroke_color=RED if k == len(steps) - 1 else STEEL,
                                   fill_color="#111c30", fill_opacity=1)
            boxes.add(VGroup(box, txt))
        boxes.arrange(RIGHT, buff=0.75).move_to([0, -0.2, 0])
        if boxes.width > 13.2:
            boxes.scale_to_fit_width(13.2)
        for b in boxes:
            b[1].move_to(b[0])
        self.play(FadeIn(title), run_time=0.5)
        used = 0.5
        for k, b in enumerate(boxes):
            if k:
                arr = Arrow(boxes[k - 1].get_right(), b.get_left(), buff=0.1, color=MUTED, stroke_width=5)
                self.play(Create(arr), run_time=0.4)
                used += 0.4
            self.play(FadeIn(b, shift=RIGHT * 0.3), run_time=0.7)
            used += 0.7
        _hold(self, used)
