"""VIP Signature print artwork. All coordinates are in points from the top left.

Keep the four motifs in one vector renderer so that the preview, front cover,
enclosures and spine never require independent style choices. The canvas and
all customer text belong to the caller, never to a process-wide template.
"""

import random
from contextlib import contextmanager
from functools import lru_cache
from math import cos, exp, pi, radians, sin
from threading import Lock

from reportlab.lib.colors import CMYKColor, HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics as pm
from reportlab.pdfbase.ttfonts import TTFont

from modules.shared.paths import PROJECT_ROOT
from modules.shared.report_fonts import coverage_fonts, customer_pdf_fonts

DESIGNS = {"A": "은행잎", "B": "아르데코", "C": "올리브 화관", "D": "동백꽃"}
DEFAULT_DESIGN = "C"
WIDTHS = (20, 25, 30, 35, 40, 50, 60, 70)
LENGTHS = (230, 240, 250)
_font_lock = Lock()


@lru_cache(maxsize=1)
def _fonts():
    with _font_lock:
        body, bold = coverage_fonts()
        fonts = {"K": body, "B": bold, "M": customer_pdf_fonts()[0]}
        for key in "DFSJT":
            font_name = "WorkspaceSignature" + key
            if font_name not in pm.getRegisteredFontNames():
                path = PROJECT_ROOT / "assets" / "fonts" / "signature" / (key + ".ttf")
                pm.registerFont(TTFont(font_name, str(path)))
            fonts[key] = font_name
        return fonts


W, H = A4
L, R = 56, W - 44
X = (L + R) / 2
ink = "#183854"
clay = "#9A6D32"
paper = "#FFFFFF"


# Delicate neutrals use only the black plate.
# Use separated inks for the fine engraved strokes, keeping the large light areas unprinted.
def print_mix(a, b, d, e):
    return CMYKColor(a, b, d, e)


navycover = print_mix(0.82, 0.48, 0.20, 0.60)
gold = print_mix(0.04, 0.29, 0.60, 0.21)
rich = print_mix(0.04, 0.34, 0.65, 0.32)
glint = print_mix(0.02, 0.21, 0.53, 0.17)
pale = print_mix(0.02, 0.12, 0.33, 0.10)
foil = {
    "#CEA961": (0.01, 0.21, 0.52, 0.15),
    "#B28442": (0.015, 0.31, 0.61, 0.22),
    "#E2CD9B": (0, 0.106, 0.282, 0.07),
    "#956C32": (0.09, 0.38, 0.68, 0.28),
    "#A88753": (0.065, 0.28, 0.535, 0.25),
    "#DABB79": (0.01, 0.16, 0.40, 0.112),
    "#C29A58": (0.02, 0.24, 0.53, 0.165),
    "#E0C992": (0.01, 0.13, 0.32, 0.05),
    "#A1753B": (0.05, 0.34, 0.64, 0.31),
    "#A57737": (0.035, 0.33, 0.64, 0.29),
    "#C09D5F": (0.01, 0.22, 0.52, 0.20),
    "#AE8341": (0.025, 0.306, 0.582, 0.22),
    "#D7BF8F": (0.01, 0.135, 0.33, 0.108),
    "#8E6025": (0.07, 0.39, 0.69, 0.33),
}

slate = "#506175"
note = "#59646F"
rule = print_mix(0.195, 0.14, 0.11, 0.025)
thin = print_mix(0.162, 0.115, 0.092, 0.025)
teal = "#196658"


@lru_cache(None)
def col(k):
    return print_mix(*foil[k]) if isinstance(k, str) and k in foil else (HexColor(k) if isinstance(k, str) else k)


x0 = W / 2
y0 = H / 2
LENGTH = 250
K = navycover
pg = CMYKColor(0, 0, 0, 0.50)
cr = CMYKColor(0, 0, 0, 0.45)
champ = print_mix(0.015, 0.172, 0.373, 0.12)


class SignatureArt:
    def __init__(self, canvas, design):
        if design not in DESIGNS:
            raise ValueError("사용할 수 없는 표지 디자인입니다.")
        self.c = canvas
        self.theme = tuple(DESIGNS).index(design)
        self.design = design
        self.fonts = _fonts()

    def pen(self, k, w):
        self.c.setStrokeColor(col(k))
        self.c.setLineWidth(w)

    def fill(self, k):
        self.c.setFillColor(col(k))

    def line(self, x, y, u, v, k=rule, w=0.48):
        self.pen(k, w)
        self.c.line(x, H - y, u, H - v)

    def hr(self, y, x=L, u=R, k=rule, w=0.48):
        self.line(x, y, u, y, k, w)

    def dot(self, x, y, r, k=gold, bg=None, w=0.65):
        self.pen(k, w)
        if bg:
            self.fill(bg)
        self.c.circle(x, H - y, r, fill=bool(bg), stroke=1)

    def rect(self, x, y, ww, hh, k=gold, w=0.65, bg=None, r=0):
        self.pen(k, w)
        if bg:
            self.fill(bg)
        self.c.roundRect(x, H - y - hh, ww, hh, r, fill=bool(bg), stroke=1)

    def stroke(self, pp, k=gold, w=0.65, bg=None):
        if k is not None:
            self.pen(k, w)
        if bg:
            self.fill(bg)
        self.c.drawPath(pp, stroke=k is not None, fill=bg is not None)

    def path(self, segs, k=gold, w=0.65, bg=None, close=False):
        pp = self.c.beginPath()
        a, b = segs[0]
        pp.moveTo(a, H - b)
        for seg in segs[1:]:
            if len(seg) == 2:
                a, b = seg
                pp.lineTo(a, H - b)
            else:
                a, b, e, f, g, h = seg
                pp.curveTo(a, H - b, e, H - f, g, H - h)
        if close:
            pp.close()
        self.stroke(pp, k, w, bg)

    def dia(self, x, y, r=2.5, k=gold, closed=True, q=1, ww=0.48):
        self.path([(x, y - r), (x + r * q, y), (x, y + r), (x - r * q, y)], k, ww, k if closed else None, True)

    def gleam(self, x, y, r=4, k=gold, q=0.69):
        u = r * q
        self.path(
            [
                (x, y - r),
                (x + 0.11 * u, y - 0.25 * r, x + 0.24 * u, y - 0.08 * r, x + u, y),
                (x + 0.25 * u, y + 0.09 * r, x + 0.12 * u, y + 0.24 * r, x, y + r),
                (x - 0.12 * u, y + 0.24 * r, x - 0.25 * u, y + 0.09 * r, x - u, y),
                (x - 0.24 * u, y - 0.08 * r, x - 0.11 * u, y - 0.25 * r, x, y - r),
            ],
            None,
            0,
            k,
            True,
        )

    def tw(self, s, f="K", z=11, t=0):
        return pm.stringWidth(s, self.fonts[f], z) + t * max(0, len(s) - 1)

    def txt(self, x, y, s, z=11, f="K", k=ink, align="l", t=0, mw=0, sw=0):
        if not s:
            return 0
        ww = self.tw(s, f, z, t)
        if mw and ww > mw:
            z, t = z * mw / ww, t * mw / ww
            ww = mw
        if align == "r":
            x -= ww
        if align == "c":
            x -= ww / 2
        self.c.saveState()
        self.fill(k)
        if sw:
            self.pen(k, sw)
        p = self.c.beginText(x, H - y)
        p.setFont(self.fonts[f], z)
        p.setCharSpace(t)
        if sw:
            p.setTextRenderMode(2)
        p.textOut(s)
        p.setCharSpace(0)
        if sw:
            p.setTextRenderMode(0)
        self.c.drawText(p)
        self.c.restoreState()
        return ww

    def mid(self, y, s, z=11, f="K", k=ink, t=0, x=X, **kwargs):
        return self.txt(x, y, s, z, f, k, "c", t, **kwargs)

    def rt(self, y, s, z=11, f="K", k=ink, t=0, x=R, **kwargs):
        return self.txt(x, y, s, z, f, k, "r", t, **kwargs)

    def short_ornament(self, x, y, w=116):
        for s in [-1, 1]:
            self.hr(y, x + s * 14, x + s * w / 2, pale, 0.55)
            self.dia(x + 10 * s, y, 1.4, gold, True, 0.92, 0.3)
        self.dia(x, y, 5.4, gold, False, 0.94, 0.65)
        self.gleam(x, y, 3, rich, 0.84)

    def _pt(self, origin, angle, x, y):
        a = radians(angle)
        return (origin[0] + x * cos(a) - y * sin(a), origin[1] + x * sin(a) + y * cos(a))

    def _bez(self, a, b, e, d, t):
        s = 1 - t
        return tuple(
            s * s * s * a[i] + 3 * s * s * t * b[i] + 3 * s * t * t * e[i] + t * t * t * d[i] for i in [0, 1]
        )

    def _curve(self, a, b, d, e):
        return (*b, *d, *e)

    def leaf(self, o, h, angle=0, fan=60, seed=0, warp=0.06, notch=0.20, style=0, dens=1, blade=1):
        # Radial fan ribs split along the cadenced top edge. Opaque paper in front masks lower veins.
        rng = random.Random(seed)
        face = [
            [rich, "#CEA961", "#B28442", "#E2CD9B", "#956C32"],
            ["#A88753", "#DABB79", "#C29A58", "#E0C992", "#A1753B"],
            ["#6C7C83", "#98A5A5", "#697C81", "#C5C6B8", "#374F5B"],
            ["#A57737", "#C09D5F", "#AE8341", "#D7BF8F", "#8E6025"],
        ][style]
        outer, vein, deep, light, shadow = face
        f = radians(fan)
        ph = 2 * pi * rng.random()
        cut = (
            0.43 + 0.13 * rng.random(),
            -0.44 - 0.22 * rng.random(),
            0.79 + 0.08 * rng.random(),
            -0.84 - 0.07 * rng.random(),
        )

        def top(t):
            # Irregular lobes and small clefts within the principal cleft.
            theta = t * f + 0.05 * sin(t * pi + ph) * sin(t * pi)
            rad = (
                1
                - 0.095 * t**2
                + 0.038 * sin(4.6 * t + ph)
                + 0.012 * sin(39 * t + ph)
                + 0.008 * sin(75 * t + ph)
                + 0.009 * sin(23 * t - ph)
            )
            rad -= notch * exp(-abs(t / 0.05)) + 0.045 * exp(-((t / 0.19) ** 2))
            rad -= sum((0.077 if i < 2 else 0.040) * exp(-abs((t - v) / 0.018)) for i, v in enumerate(cut))
            return (h * (rad * sin(theta) * blade + warp * 0.30), -h * rad * cos(theta))

        def pt(x, y):
            return self._pt(o, angle, x, y)

        def guide(t):
            xx, yy = top(t)
            wobble = warp * h * 1.28
            cp1 = pt(xx * 0.15 - wobble * 0.38, -h * (0.31 - 0.07 * abs(t)))
            cp2 = pt(xx * 0.73 - wobble * 0.75, yy * 0.88 + 0.075 * abs(t) * h)
            return o, cp1, cp2, pt(xx, yy)

        n = max(88, int(h * 3.4))
        segs = [o, (*guide(-1)[1], *guide(-1)[2], *guide(-1)[3])]
        for i in range(1, n + 1):
            segs.append(pt(*top(i * 2 / n - 1)))
        segs.append((*guide(1)[2], *guide(1)[1], *o))
        self.path(segs, None, 0, paper, True)
        nveins = 2 * round(h * 0.24 * fan / 60 * dens)
        nveins = max(10, nveins)
        for j in range(1, nveins):
            t = 2 * j / nveins - 1
            g = guide(t)
            # fine secondary veins near edge only
            xl = 0.29 if h < 32 else 0.34
            if j % 4 == 0:
                cc = deep
                ww = xl + 0.085
            elif j % 3 == 0:
                cc = light
                ww = xl + 0.02
            else:
                cc = vein
                ww = xl + 0.015
            p0 = self._bez(*g, 0.04 + 0.13 * (j % 4))
            if j % 3 == 0 or j % 4 == 0 or j == nveins // 2:
                p0 = o
            self.path([p0, (*g[1], *g[2], *g[3])], cc, ww)
            if h >= 30 and j < nveins - 1:
                a = 0.48 + 0.12 * sin(2 * j)
                b = self._bez(*g, a)
                g2 = guide(t + 0.95 / nveins)
                d = self._bez(*g2, a + 0.16)
                e = self._bez(*g2, 0.93)
                self.path([b, (*d, *e, *g2[-1])], light if j % 2 else vein, 0.285)
        self.path(segs, outer, 0.46 if h < 34 else 0.53, None, True)
        for t in (-1, 0, 1):
            g = guide(t)
            self.path([o, (*g[1], *g[2], *g[3])], shadow, 0.42)

    def sprig_corner(self, x, y, sx=1, sy=1, scale=1, variant=1):
        # At (0,0) is the top right corner. All local points extend left and down.
        def pos(p):
            a, b = p
            return x - a * sx * scale, y + b * sy * scale

        def cv(a, b, d, e, ww=1, k=gold):
            self.path([pos(a), (*pos(b), *pos(d), *pos(e))], k, ww)

        def lf(u, v, r, a, fan, seed, curve, notch, style=0):
            origin = pos((u, v))
            aa = -a if sx < 0 else a
            if sy < 0:
                aa = 180 - aa
            self.leaf(origin, r * scale, aa, fan, seed, curve * sx * sy, notch, style)

        cv((6, 9), (17, 54), (42, 63), (100, 99), 1.04, rich)
        cv((6.8, 13), (18, 56), (52, 73), (84, 90), 0.47, glint)
        cv((10, 19), (26, 44), (72, 46), (99, 44), 0.83)
        cv((17, 40), (15, 66), (13, 82), (31, 115), 0.84)
        cv((18, 36), (29, 59), (49, 63), (57, 60), 0.64, glint)
        cv((50, 65), (68, 81), (74, 97), (71, 122), 0.78, rich)
        cv((65, 78), (93, 94), (104, 86), (135, 88), 0.62, glint)
        lf(98, 44, 52, -94, 57, 12, 0.08, 0.165, 1)
        lf(31, 115, 49, -179, 53, 6, -0.05, 0.23, 1)
        lf(135, 88, 39, -108, 47, 9, 0.07, 0.19, 0)
        lf(71, 122, 33, -148, 58, 2, -0.08, 0.18, 0)
        lf(95, 96, 49, -128, 54, 3, 0.10, 0.15, 3)
        lf(53, 61, 47, -66, 50, 28, -0.015, 0.14, 0)
        lf(24, 63, 38, -166, 56, 7, 0.07, 0.23, 3)
        lf(53, 68, 35, -123, 63, 1, -0.05, 0.24, 1)
        for a, b, r in [
            (169, 44, 3.9),
            (125, 59, 2.7),
            (55, 164, 4.1),
            (88, 163, 2.4),
            (131, 142, 4.9),
            (65, 11, 2.8),
            (156, 123, 1.7),
            (8, 116, 2.1),
        ]:
            self.gleam(*pos((a, b)), r * scale, gold)

    def seal(self, x, y, scale=1):
        def a(u, v):
            return (x + scale * u, y + scale * v)

        def pol(rr, de):
            return a(rr * cos(radians(de)), rr * sin(radians(de)))

        for r, aa, bb, k, w in [
            (33, -152, -28, gold, 0.6),
            (33, -22, 79, gold, 0.58),
            (33, 101, 202, gold, 0.58),
            (36.5, -152, -28, pale, 0.44),
            (36.5, 14, 71, pale, 0.46),
            (36.5, 109, 166, pale, 0.46),
        ]:
            self.path([pol(r, i) for i in range(aa, bb + 1)], k, w)
        for s in [-1, 1]:
            self.gleam(*a(s * 30, -14.2), 3.7 * scale, rich)
            self.path([a(0, 28), (*a(0, 16), *a(3 * s, 11), *a(10 * s, 3))], rich, 0.64 * scale)
            self.leaf(a(7 * s, 8), 19 * scale, 66 * s, 49, 9, 0.05 * s, 0.13, 1)
        self.line(*a(0, 24), *a(0, -2), rich, 0.68 * scale)
        self.leaf(a(0, 4), 29 * scale, 0, 58, 4, 0.012, 0.21, 0, dens=0.92)
        self.gleam(*a(0, 33), 4 * scale, rich)
        for j in [-1, 1]:
            self.dot(*a(j * 9, 35.4), 0.57 * scale, gold, gold, 0.3)

    def branch(self, x, y, sx=1, sy=1, scale=1, variant=0):
        def p(u, v):
            return (x - sx * u * scale, y + sy * v * scale)

        def arc(a, b, e, d, w, k):
            self.path([p(*a), (*p(*b), *p(*e), *p(*d))], k, w)

        def lf(u, v, h, ang, f, se, warp, n, style):
            if sx < 0:
                ang = -ang
            if sy < 0:
                ang = 180 - ang
            self.leaf(p(u, v), h * scale, ang, f, se, warp * sy * sx, n, style, dens=0.9)

        arc((0, 0), (24, 24), (39, 14), (76, 31), 1.02, rich)
        arc((6, 6), (19, 16), (40, 20), (50, 22), 0.43, glint)
        arc((9, 8), (16, 30), (44, 39), (41, 60), 0.77, rich)
        arc((5, 5), (13, 21), (4, 42), (16, 54), 0.65, gold)
        arc((42, 20), (58, 24), (80, 15), (91, 11), 0.64, gold)
        arc((66, 27), (80, 34), (85, 50), (96, 53), 0.61, glint)
        lf(90, 11, 26, -87, 44, 5, 0.02, 0.19, 1)
        lf(96, 53, 31, -99, 48, 5, -0.09, 0.19, 0)
        lf(41, 60, 32, -157, 56, 9, 0.025, 0.14, 0)
        lf(16, 54, 32, -177, 52, 2, -0.065, 0.22, 1)
        lf(75, 31, 43, -116, 61, 16, 0.09, 0.24, 3)
        lf(31, 23, 31, -130, 56, 1, -0.09, 0.18, 1)
        for u, v, r in [(34, 9, 3.1), (133, 35, 2.25), (85, 78, 3.7), (57, 57, 1.9), (5, 30, 1.7)]:
            self.gleam(*p(u, v), r * scale, gold)

    def section(self, y, s, aside="", x=L, r=R):
        self.gleam(x + 4, y - 5.6, 6.25, rich, 0.73)
        a = self.txt(x + 17, y, s, 14.8, "B", ink, t=-0.27)
        if aside:
            self.rt(y, aside, 10.1, "K", slate, -0.12, r)
        return x + 17 + a

    def footnote(self, y, s):
        self.dia(L + 3, y - 3.35, 1.8, gold, True, 1, 0.35)
        self.txt(L + 13.5, y, s, 9.5, "K", note, t=-0.15, mw=R - L - 14)

    def check(self, x, y, label):
        self.rect(x, y - 9.1, 10.4, 10.4, rich, 0.75, r=1.4)
        self.txt(x + 19, y, label, 11.55, "K", ink, t=-0.17)

    def penny(self, x, y, status, color, i):
        # Shape cues keep each payment state identifiable without color.
        v = y - 3.9
        if i == 0:
            self.dot(x, v, 4.4, color, None, 0.8)
            self.dot(x, v, 1.45, color, color, 0.28)
        elif i == 1:
            self.dot(x, v, 4.6, color, None, 0.8)
            self.path([(x - 2.25, v), (x - 0.64, v + 1.62), (x + 2.5, v - 1.62)], color, 1.05)
        elif i == 2:
            self.dia(x, v, 5.15, color, False, 0.92, 0.8)
            self.line(x, v - 2.05, x, v + 0.05, color, 0.98)
            self.dot(x, v + 1.72, 0.43, color, color, 0.2)
        else:
            self.dot(x, v, 4.6, color, None, 0.8)
            self.path([(x, v - 2.55), (x, v + 0.15), (x + 2.02, v + 1.16)], color, 0.89)
        self.txt(x + 10, y, status, 10.85, "B", color, t=-0.15)

    def pict(self, x, y, what, scale=1, halo=False):
        def a(i, j):
            return x + scale * i, y + scale * j

        def stroke1(P, k=ink, w=1.28):
            p = [tuple(v for b in range(0, len(row), 2) for v in a(*row[b : b + 2])) for row in P]
            self.path(p, k, w * scale)

        def l(i, j, u, v, k=ink, w=1.28):
            self.line(*a(i, j), *a(u, v), k, w * scale)

        def circ(i, j, d, k=ink, bg=None, w=1.22):
            self.dot(*a(i, j), d * scale, k, bg, w * scale)

        def box(i, j, w, h, k=ink, rad=1.6, ww=1.26):
            self.rect(*a(i, j), w * scale, h * scale, k, ww * scale, r=rad * scale)

        if halo:
            for starta, enda in [(9, 161), (175, 334)]:
                self.path(
                    [a(24.3 * cos(radians(de)), 24.3 * sin(radians(de))) for de in range(starta, enda + 1)],
                    glint,
                    0.55 * scale,
                )
            self.gleam(*a(23.9, -3.5), 3.15 * scale, gold)
            self.gleam(*a(-23.7, 5.1), 1.85 * scale, gold)
        if what == "ribbon":
            stroke1([(-2.3, 4.8), (-7.25, 11.3), (-11, 8.1), (-4.1, -0.52)], ink, 1.4)
            stroke1(
                [
                    (3.62, 0.6),
                    (11.6, -10.6, 5.7, -14, 0, -14),
                    (-6.1, -14, -11, -9.7, -3.4, 0.72),
                    (7.8, 14.1),
                    (11.2, 9.2),
                    (0, -3.8),
                    (-3.8, -9.3, -4.1, -11.3, -5.15, -12.55),
                ],
                ink,
                1.44,
            )
            stroke1([(0, -3.8), (3.7, -8.5, 4.1, -11.4, 5.25, -12.55)], ink, 1.4)
            stroke1([(-6.9, -8.1), (-3.3, -11.1, 3.25, -11.1, 6.9, -8.1)], gold, 1.15)
            stroke1([(-6.1, -8.5), (-6, -1.7, 2.1, 3.18, 7.75, 11.15)], gold, 1.02)
        if what == "brain":
            for sd in (-1, 1):

                def half(ps, k=ink, w=1.25, sd=sd):
                    stroke1([tuple(v * sd if j % 2 == 0 else v for j, v in enumerate(row)) for row in ps], k, w)

                half(
                    [
                        (0.1, -9.5),
                        (0.4, -14, 6.6, -15.2, 8, -9.88),
                        (11.25, -9.8, 13.55, -7.1, 12.6, -3.82),
                        (17.14, -0.3, 14.75, 5.1, 12.7, 6.34),
                        (13, 9.74, 10.85, 12.2, 7.45, 11.6),
                        (5.5, 15.15, 0.09, 14.07, 0.09, 9.67),
                        (0.09, -9.5),
                    ]
                )
                half([(7.99, -9.88), (6.8, -9.9, 5.72, -9.42, 5.3, -8.43)])
                half([(12.6, -3.82), (12, -2.25, 10.2, -1.8, 9.25, -2.05)])
                half([(7.45, 11.6), (8.57, 8.8, 7.2, 7.35, 5.88, 7.2)])
                half([(0.3, 2.99), (3.74, 2.65, 4.9, 0.12, 4.28, -3.9)], gold, 1.1)
                half([(4.43, 0.42), (5.6, 1.04, 9.5, 1.1, 9.57, 4.35)], gold, 1.1)
                circ(4.25 * sd, -4, 0.98, gold, gold, 0.5)
        if what == "heart":
            stroke1(
                [(-11.6, 1.3), (-20.5, -11.1, -6.2, -16.1, 0, -7.36), (6.7, -16.29, 19.96, -10.45, 11.89, 0.66)],
                ink,
                1.53,
            )
            stroke1(
                [(-9.5, 4.7), (-6.95, 7.94, -2.67, 11.4, 0, 13.4), (2.82, 11.3, 6.1, 8.4, 9.65, 4.4)], ink, 1.5
            )
            stroke1(
                [(-15.9, 2), (-6.65, 2), (-4.26, -1.92), (-1.08, 6.9), (2, -5.06), (4.54, 2), (15.3, 2)],
                gold,
                1.52,
            )
        if what == "medical":
            box(-13, -9.2, 26, 20, rad=2.45, ww=1.43)
            stroke1(
                [
                    (-5, -9.3),
                    (-5, -12.25),
                    (-5, -14, -4, -14, -3, -14),
                    (3, -14),
                    (4.2, -14, 5, -14, 5, -12.8),
                    (5, -9.3),
                ]
            )
            stroke1(
                [
                    (-2.15, -5.2),
                    (2.15, -5.2),
                    (2.15, -1.38),
                    (5.8, -1.38),
                    (5.8, 2.72),
                    (2.15, 2.72),
                    (2.15, 6.51),
                    (-2.15, 6.51),
                    (-2.15, 2.72),
                    (-5.8, 2.72),
                    (-5.8, -1.38),
                    (-2.15, -1.38),
                    (-2.15, -5.2),
                ],
                gold,
                1.44,
            )
        if what == "inspect":
            stroke1([(-2.1, 13.3), (-10.2, 13.3), (-10.2, -13.4), (4.8, -13.4), (10.2, -8.1), (10.2, -3.5)])
            stroke1([(4.8, -13.4), (4.8, -8.1), (10.2, -8.1)])
            l(-5.85, -6, 1.1, -6)
            l(-5.85, -1.45, -0.55, -1.45)
            l(-5.85, 3.15, -3.82, 3.15)
            circ(5.4, 5.2, 6.57, rich, w=1.68)
            l(10.1, 10.01, 14.1, 14.02, rich, 1.8)
        if what == "submit":
            stroke1([(-9.3, 0.8), (-9.3, -12.7), (4.35, -12.7), (9.3, -7.8), (9.3, 0.8)])
            l(-5.4, -6.1, 2.36, -6.1, gold)
            l(-5.4, -1.64, 5.3, -1.64, gold)
            stroke1([(-9.3, -3.2), (-14, 0.88), (-14, 12.6), (14, 12.6), (14, 0.88), (9.3, -3.2)])
            stroke1([(-13.9, 0.7), (0, 7.18), (14, 0.7)])
            l(-13.7, 12.2, -5.16, 4.92)
            l(13.7, 12.2, 5.16, 4.92)
        if what == "confirm":
            stroke1(
                [
                    (0, -14.5),
                    (-4.81, -11.2, -9.44, -10.5, -12.1, -10.1),
                    (-12.1, -1.3),
                    (-12.1, 6.2, -7.2, 11, 0, 14.4),
                    (7.2, 11, 12.1, 6.2, 12.1, -1.3),
                    (12.1, -10.1),
                    (9.44, -10.5, 4.81, -11.2, 0, -14.5),
                ],
                ink,
                1.45,
            )
            stroke1([(-5.11, -0.12), (-1.4, 3.8), (5.74, -4.21)], gold, 1.92)
        if what == "calendar":
            box(-13, -10.3, 26, 23, rad=2.7)
            l(-13, -3.6, 12.6, -3.6)
            l(-6.7, -14, -6.7, -6.88, gold, 1.7)
            l(6.7, -14, 6.7, -6.88, gold, 1.7)
            stroke1([(-5, 4.2), (-1.45, 7.4), (5.2, 0.85)], gold, 1.62)
        if what == "pencil":
            stroke1([(-12.8, 12.45), (-11.1, 5.44), (6.71, -12.2), (12.5, -6.47), (-5.35, 11.14), (-12.8, 12.45)])
            l(-11.1, 5.45, -5.35, 11.14)
            l(3.68, -9.05, 9.49, -3.37, gold, 1.75)
            l(-8.2, 8.4, 6.3, -6.14, gold, 1.14)
        if what == "phone":
            stroke1(
                [
                    (-11, -12),
                    (-8.4, -13.05),
                    (-6.8, -12.4, -4.3, -8.7, -4.46, -7.1),
                    (-7.8, -3.6),
                    (-7, 1.1, -1.3, 6.9, 3.54, 7.7),
                    (6.95, 4.24),
                    (8.5, 4.27, 12.8, 6.86, 13.03, 8.02),
                    (11.94, 11.1),
                    (2.81, 19.9, -20.2, -3.2, -11, -12),
                ],
                ink,
                1.36,
            )
            stroke1([(1.13, -8.1), (5.35, -8, 7.91, -5.04, 8.11, -1.16)], rich, 1.26)
            stroke1([(1.1, -13.1), (8.55, -13.12, 13.1, -8.42, 13.1, -1.16)], rich, 1.26)

    def grid(self, top, cuts, labels, rows, step=36, head=33, idx=None):
        edges = [L] + cuts + [R]
        self.hr(top, L, R, glint, 0.68)
        for a, b, s in zip(edges, edges[1:], labels):
            self.mid(top + head * 0.5 + 3.9, s, 10.55, "B", ink, -0.15, (a + b) / 2)
        start = top + head
        self.hr(start, L, R, pale, 0.62)
        for i in range(rows):
            a = start + i * step
            b = a + step
            for xx in cuts:
                self.line(xx, a + 4, xx, b - 4, thin, 0.46)
            self.hr(b, L, R, rule if i + 1 < rows else glint, 0.44 if i + 1 < rows else 0.60)
        return b

    @contextmanager
    def space(self, x=0, y=0, sx=1, sy=None, a=0):
        self.c.saveState()
        self.c.translate(x, H - y)
        if a:
            self.c.rotate(-a)
        self.c.scale(sx, sx if sy is None else sy)
        self.c.translate(0, -H)
        try:
            yield
        finally:
            self.c.restoreState()

    def polar(self, r, a):
        a = radians(a)
        return (r * cos(a), r * sin(a))

    def ring_arc(self, x, y, r, a1, a2, color=gold, w=0.6):
        n = max(9, round(abs(a2 - a1) / 2))
        self.path(
            [(x + u, y + v) for u, v in [self.polar(r, a1 + j * (a2 - a1) / n) for j in range(n + 1)]], color, w
        )

    def br(self, x, y, r=4, clr=gold):
        self.gleam(x, y, r, clr, 0.82)

    def standardframe(self):
        for x, sx in [(37, 1), (W - 37, -1)]:
            for y, sy in [(35, 1), (H - 35, -1)]:
                with self.space(x, y, sx, sy):
                    for a, k, w in [(0, glint, 0.60), (4, pale, 0.42)]:
                        r = 14 - a * 0.66
                        self.path([(a, a + r), (a + r * 0.58, a + r, a + r, a + r * 0.58, a + r, a)], k, w)
                        self.line(a + r, a, x0 - 37, a, k, w)
                        self.line(a, a + r, a, y0 - 35, k, w)
                    self.br(4, 4, 4.6, rich)
            self.dia(x, y0, 10, gold, False, 0.38, 0.65)
            self.dia(x, y0, 5.2, rich, True, 0.36, 0.35)
            for s in [-1, 1]:
                self.dia(x, y0 + s * 17, 2, rich, True, 0.72, 0.3)

    def d_frame(self):
        a, b0 = 39, 35
        for x, sx in [(a, 1), (W - a, -1)]:
            for y, sy in [(b0, 1), (H - b0, -1)]:
                with self.space(x, y, sx, sy):
                    for offset, cut, color, wt in [
                        (0, 17, gold, 0.76),
                        (4.8, 16, glint, 0.42),
                        (11, 27, pale, 0.44),
                    ]:
                        e = offset
                        d = cut
                        self.path([(x0 - a, e), (d + e, e), (e, d + e), (e, y0 - b0)], color, wt)
                    self.path([(0, 38), (38, 38), (38, 0)], gold, 0.69)
                    self.path([(4.8, 45), (45, 45), (45, 4.8)], glint, 0.42)
                    self.path([(11, 52), (52, 52), (52, 11)], gold, 0.52)
                    self.path([(22, 31), (22, 22), (31, 22)], rich, 0.85)
                    self.path([(14, 14), (34, 34)], rich, 0.55)
                    self.dia(5, 5, 4, rich, False, 1, 0.69)
                    # Corner fan engraving
                    with self.space(52, 52, 1, 1, 45):
                        for r, hw, wt, col in [
                            (35, 45, 0.63, gold),
                            (39, 45, 0.38, pale),
                            (68, 36, 0.61, glint),
                            (72, 35, 0.51, gold),
                            (78, 30, 0.37, pale),
                        ]:
                            self.ring_arc(0, 0, r, -hw, hw, col, wt)
                        for j in range(-10, 11):
                            a1 = 3.5 * j
                            r0 = 8 + abs(j) * 1.37
                            r2 = 70 if j % 2 == 0 else 66
                            if j == 0:
                                r2 = 84
                            self.line(
                                *self.polar(r0, a1),
                                *self.polar(r2, a1),
                                gold if j % 2 == 0 else glint,
                                0.56 if j % 2 == 0 else 0.36,
                            )
                        self.dia(0, 0, 4.8, rich, True, 1, 0.47)
                        self.dia(89, 0, 3.1, rich, True, 1.9, 0.45)
                        for n in [-1, 1]:
                            self.path([self.polar(56, n * 40), self.polar(82, n * 41), (66, n * 61)], glint, 0.61)
                    for d in [0, 1]:
                        with self.space(0, 0, 1, 1, 0):

                            def q(a, b, d=d):
                                return (a, b) if d == 0 else (b, a)

                            self.path([q(58, 26), q(108, 26), q(116, 18), q(149, 18)], glint, 0.45)
                            self.path([q(106, 11), q(116, 21), q(140, 21)], gold, 0.48)
                            self.line(*q(164, 11), *q(213, 11), rich, 1.3)
            for sign in [-1, 1]:
                with self.space(x, y0, sx, sign):
                    self.path([(11, 46), (23, 20), (23, 0)], glint, 0.45)
            self.dia(x + sx * 11, y0, 19, gold, False, 0.445, 0.66)
            self.dia(x + sx * 11, y0, 10, rich, True, 0.35, 0.54)
        for y, sign in [(b0, 1), (H - b0, -1)]:
            with self.space(x0, y, 1, sign):
                self.path([(-66, 11), (-17, 11), (0, 27), (17, 11), (66, 11)], glint, 0.6)
                self.path([(-13, 5), (0, 18), (13, 5)], rich, 0.76)
                self.dia(0, 7, 3.7, rich, True, 1, 0.3)

    def deco_seal(self, x, y, s=1, simple=False):
        with self.space(x, y, s):
            for r, a1, a2, co, wt in [
                (36, -174, 1, gold, 0.84),
                (32.6, -174, 1, pale, 0.5),
                (27, -174, -5, gold, 0.75),
            ]:
                self.ring_arc(0, 3, r, a1, 2 * (-90) - a1, co, wt)
            for j in range(-8, 9):
                ang = -90 + j * 9.75
                start = 6 + abs(j) * 1.3
                stop = 33 if (j % 2 == 0) else 26
                x1, y1 = self.polar(start, ang)
                x2, y2 = self.polar(stop, ang)
                self.line(x1, y1 + 3, x2, y2 + 3, rich if j % 2 == 0 else glint, 0.70 if j % 2 == 0 else 0.45)
            for si in [-1, 1]:
                with self.space(0, 0, si, 1):
                    self.path([(0, 36), (0, 30), (24, 6), (42, 6)], rich, 1.04)
                    self.path([(0, 24), (21, 3), (34, 3)], glint, 0.53)
                    self.path([(0, 17), (17, 0), (28, 0)], gold, 0.84)
                    self.path([(0, 36), (13, 23), (13, 21), (24, 10), (33, 10)], gold, 0.58)
                    self.path([(0, 12), (15, -3), (20, -3)], rich, 0.68)
                    self.dia(39, 2, 2, gold, True, 1, 0.35)
                    if not simple:
                        self.line(41, 0, 106, 0, glint, 0.62)
                        self.line(51, -4, 94, -4, pale, 0.5)
                        self.line(50, 4, 83, 4, gold, 0.62)
                        self.dia(111, 0, 2.2, rich, True, 1.7, 0.34)
                        self.dia(51, 0, 2.6, gold, False, 1, 0.58)
            self.dia(0, 1.6, 8.1, rich, False, 0.61, 0.9)
            self.dia(0, 1.6, 4.45, gold, True, 0.47, 0.45)
            self.br(0, -37, 3.45, rich)

    def olive(self, x, y, h, ang, bend=1, scale=1, style=0, mini=False):
        with self.space(x, y, h / 30, None, ang):
            # Long taper and counter-curved central vein
            w = 6.8 * scale
            co = rich if style == 0 else gold
            skew = bend * 3.15
            self.path(
                [
                    (0, 0),
                    (-w + skew * 0.1, -10, -w + skew * 0.6, -19, skew, -30),
                    (w + skew * 0.90, -21, w + skew * 0.3, -9, 0, 0),
                ],
                co,
                0.71,
                paper,
                True,
            )
            self.path([(0, 0), (skew * 0.43, -8, skew * 0.77, -18, skew, -29.7)], gold, 0.64)
            if not mini:
                for i in (1, -1):
                    self.path(
                        [(0, 0), (skew * 0.1 + w * 0.40 * i, -10, skew * 0.69 + w * 0.45 * i, -21, skew, -29.9)],
                        glint,
                        0.45,
                    )
            if h > 27:
                for i in (1, -1):
                    self.path(
                        [(0, 0), (skew * 0.1 + w * 0.73 * i, -10, skew * 0.68 + w * 0.78 * i, -21, skew, -29.9)],
                        champ,
                        0.39,
                    )

    def olive_berry(self, x, y, sz=1):
        with self.space(x, y, sz, None, 24):
            self.path([(0, -4), (-4, -3.6, -4, 3.9, 0, 4.3), (4.2, 4.1, 4, -3.7, 0, -4)], rich, 0.61, paper, True)
            self.path([(0, -2.5), (-1.9, -2.0, -1.8, 0.9, -1.2, 2)], gold, 0.71)
            self.line(0, 4, 0, 5, rich, 0.8)

    def wreath(self, x, y, s=1, mini=False):
        with self.space(x, y, s):
            for side in [-1, 1]:
                with self.space(0, 0, side, 1):
                    self.path([(-14, 37), (33, 23, 35, -3, 18, -25)], rich, 1.08)
                    for i, (a, y_, size, angle) in enumerate(
                        [
                            (7, 29, 12, -22),
                            (14, 23.5, 12, -21),
                            (19.7, 17.5, 11, -27),
                            (23, 10.5, 11, -17),
                            (25, 3, 10.2, -20),
                            (25, -4.5, 10, -30),
                            (23, -12, 11, -31),
                        ]
                    ):
                        self.olive(a, y_, size, angle, 0.62, 1.25, 0, True)
                        self.olive(a, y_, size + 2, angle + 88 - i * 7.1, -0.40, 1.25, 1, True)
                    self.olive(20.8, -19, 15, -39, -0.25, 1.15, 0, True)
                    for i, j in [(5.6, 22), (17, 11), (18.5, -5), (32, 8), (26, -18)]:
                        self.dot(i, j, 1.18, gold, gold, 0.4)
                    if not mini:
                        self.hr(1, 45, 77, gold, 0.60)
                        self.hr(4.5, 48, 70, pale, 0.50)
                        self.br(82, 1, 2.8, gold)
            self.ring_arc(0, -1, 14.8, 205, 335, glint, 0.51)
            self.ring_arc(0, -1, 14.8, 25, 155, glint, 0.51)
            self.br(0, -1, 11, rich)
            for i in [-1, 1]:
                self.dia(i * 10, -1, 1.85, gold, True, 0.95, 0.31)
            self.dia(0, 32, 3.6, gold, False, 0.99, 0.77)
            self.br(0, -26, 3.2, gold)

    def vine(self, x, y, sz, side=1):
        with self.space(x, y, sz, sz):
            self.path([(0, 0), (18, 45, 83, 41, 146, 20)], rich, 1.09)
            self.path([(4, 7), (41, 41, 19, 97, 26, 145)], rich, 1.03)
            self.path([(19, 21), (34, 40, 49, 48, 84, 76)], gold, 0.91)
            self.path([(16, 20), (29, 46, 24, 54, 51, 97)], glint, 0.75)
            for i, (x1, y1, h, a) in enumerate(
                [
                    (29, 24, 31, 58),
                    (45, 29, 35, 54),
                    (66, 33, 38, 60),
                    (85, 33, 39, 55),
                    (109, 29, 31, 49),
                    (138, 22, 43, 73),
                    (113, 28, 38, 111),
                    (85, 33, 41, 113),
                    (66, 32, 34, 102),
                    (16, 24, 29, 204),
                    (22, 43, 35, 213),
                    (24, 66, 34, 213),
                    (24, 88, 35, 210),
                    (24, 108, 35, 204),
                    (25, 137, 43, 172),
                    (24, 119, 39, 140),
                    (24, 93, 37, 151),
                    (26, 73, 32, 142),
                    (40, 42, 38, 98),
                    (49, 49, 38, 145),
                    (64, 61, 36, 95),
                    (78, 71, 45, 118),
                    (70, 65, 32, 163),
                    (46, 90, 31, 163),
                ]
            ):
                self.olive(x1, y1, h, a, -0.84 if i % 2 else 0.72, 1 if i % 3 else 0.94, i % 2)
            for x1, y1, x2, y2 in [
                (73, 33, 94, 20),
                (120, 26, 150, 37),
                (58, 54, 71, 83),
                (24, 98, 12, 123),
                (25, 120, 38, 151),
                (33, 40, 15, 57),
            ]:
                self.line(x1, y1, x2, y2, glint, 0.64)
                self.olive_berry(x2, y2)
                self.olive_berry(x2 + 6, y2 - 4, 0.86)
            for a, v, h in [(166, 38, 3.5), (94, 94, 3.8), (37, 171, 3.2), (116, 67, 2.7), (59, 125, 3.1)]:
                self.br(a, v, h)

    def blossom(self, x, y, r, a=0, mini=False):
        with self.space(x, y, r / 40, None, a):
            for level, (n, R, offset) in enumerate([(8, 39, 17), (7, 27, 31), (5, 17, 10)]):
                for i in range(n):
                    with self.space(0, 0, 1, 1, 360 * i / n + offset + 2.5 * sin(i * 4)):
                        h = R * (1 - 0.042 * cos(i * 2 + level))
                        w = h * (0.58 if level == 0 else 0.66)
                        self.path(
                            [
                                (-1, -h * 0.16),
                                (-0.40 * w, -h * 0.45, -1.10 * w, -0.62 * h, -0.66 * w, -0.94 * h),
                                (-0.41 * w, -1.08 * h, -0.17 * w, -0.968 * h, 0.04 * w, -0.97 * h),
                                (0.34 * w, -0.98 * h, 0.71 * w, -0.944 * h, 0.72 * w, -0.80 * h),
                                (0.99 * w, -h * 0.42, 0.33 * w, -0.27 * h, -1, -0.16 * h),
                            ],
                            [gold, rich, rich][level],
                            0.72 if level != 0 else 0.65,
                            paper,
                            True,
                        )
                        if not mini:
                            for t in [-0.81, -0.52, -0.24, 0.14, 0.57]:
                                off = 0.71 + 0.11 * sin(i * 2 + t * 4.23)
                                self.path(
                                    [
                                        (-0.02 * w, -0.22 * h),
                                        (-0.08 * w, -0.41 * h, t * w * 0.81, -0.41 * h, t * w * 0.69, -h * off),
                                    ],
                                    champ if t < 0 else glint,
                                    0.37,
                                )
                            self.path(
                                [
                                    (-w * 0.65, -h * 0.83),
                                    (-w * 0.47, -0.99 * h, -0.28 * w, -0.96 * h, 0.07 * w, -0.916 * h),
                                ],
                                glint,
                                0.41,
                            )
            for i in range(19):
                th = (360 / 19) * i
                xx, yy = self.polar(7.1 + 1.36 * sin(i * 5), th)
                self.line(0, 0, xx, yy, rich, 0.45)
                self.dot(xx, yy, 0.92, rich, gold, 0.3)
            self.dot(0, 0, 3.1, gold, paper, 0.72)
            self.br(0, 0, 2.25, rich)

    def cleaf(self, x, y, l, ang, fl=1):
        with self.space(x, y, l / 44, None, ang):
            self.path([(0, 0), (-16, -11, -18, -29, 0, -44), (15, -31, 17, -12, 0, 0)], gold, 0.65, paper, True)
            self.path([(0, 0), (fl * 2, -18, fl * 3, -31, 0, -44)], rich, 0.64)
            for t in [-1, 1]:
                for j in range(8):
                    u = j * 4.15 + 2.1
                    m = fl * 1.67 * sin(pi * u / 44)
                    d = 12.1 * t * sin(pi * (u + 8) / 44) ** 0.72
                    self.path(
                        [(m, -u), (m * 0.65 + d * 0.23, -u - 3, d * 0.69, -u - 3.5, d * 0.96, -u - 8.8)],
                        glint,
                        0.43,
                    )

    def flower_corner(self, x, y, scale=1):
        with self.space(x, y, scale):
            self.path([(0, 0), (34, 52, 85, 58, 141, 40)], gold, 1.14)
            self.path([(4, 4), (54, 41, 51, 86, 39, 152)], rich, 1.05)
            self.path([(16, 9), (49, 34, 82, 19, 117, 25)], gold, 0.74)
            for vals in [
                (54, 41, 48, 27),
                (66, 43, 49, 49),
                (89, 46, 55, 77),
                (125, 42, 48, 59),
                (82, 56, 52, 103),
                (90, 68, 45, 122),
                (78, 82, 39, 170),
                (35, 47, 44, 224),
                (42, 81, 50, 200),
                (50, 98, 42, 145),
                (39, 133, 42, 194),
                (59, 112, 46, 154),
                (109, 32, 51, 112),
                (35, 48, 40, 259),
                (54, 39, 44, 118),
                (44, 57, 42, 182),
            ]:
                self.cleaf(*vals)
            self.blossom(129, 43, 23, 13)
            self.blossom(43, 128, 27, 41)
            self.blossom(87, 82, 34, -7)
            self.blossom(41, 43, 40, 12)
            for a, v, h in [
                (33, 176, 3.5),
                (70, 161, 3.2),
                (111, 117, 4.7),
                (165, 66, 3.9),
                (172, 37, 2.8),
                (123, 99, 2.8),
                (98, 127, 1.9),
            ]:
                self.br(a, v, h)

    def flower_seal(self, x, y, s=1, mini=False):
        with self.space(x, y, s):
            for side in [-1, 1]:
                with self.space(0, 0, side, 1):
                    if not mini:
                        self.cleaf(14, 0, 41, 72)
                        self.cleaf(13, 6, 37, 121)
                        self.cleaf(12, -8, 33, 48)
                        self.path([(20, 0), (41, -3, 63, -1, 83, 0)], gold, 0.53)
                        self.br(88, 0, 3.8)
                    else:
                        self.ring_arc(0, 0, 34.2, -72, 71, glint, 0.88)
                        self.br(0, 34, 3.1)
            self.blossom(0, 0, 27.3 if mini else 32.5, 25, mini)

    def logo(self, n, x, y, s, mini=False):
        if n == 0:
            self.seal(x, y, s)
        elif n == 1:
            self.deco_seal(x, y, s, mini)
        elif n == 2:
            self.wreath(x, y, s, mini)
        else:
            self.flower_seal(x, y, s, mini)

    def frame(self, n):
        if n == 1:
            self.d_frame()
        else:
            self.standardframe()
            if n == 0:
                self.sprig_corner(W - 40, 38, 1, 1, 0.90)
                self.sprig_corner(40, H - 38, -1, -1, 0.81)
            else:
                for dx, dy, sx, sy, scale in [(W - 44, 42, -1, 1, 0.96), (44, H - 42, 1, -1, 0.85)]:
                    with self.space(dx, dy, sx, sy):
                        if n == 2:
                            self.vine(0, 0, scale)
                        if n == 3:
                            self.flower_corner(0, 0, scale)

    def front(self, staff, phone):
        n = self.theme
        xx = x0
        self.frame(n)
        self.logo(n, xx, 171, [1.37, 1.28, 1.42, 1.31][n])
        self.mid(260, "VIP SIGNATURE EDITION", 11, "S", clay, 2.69, xx)
        self.mid(351, "나의 보험관리", 46.8, "M", K, -1.15, xx, sw=0.29)
        self.mid(416, "포트폴리오", 51.6, "M", K, -0.85, xx, sw=0.30)
        self.mid(463, "Personal Insurance Portfolio", 22.5, "F", rich, 0.09, xx)
        self.short_ornament(xx, 520, 146)
        self.mid(567, "보험증권  ·  보장 내역  ·  청구 기록", 12.45, "M", ink, 0.30, xx)

        if staff:
            width = min(self.tw(staff, "M", 17.25, 0.32), 206)
            self.txt(xx - width / 2 + 5, 670, "담당자", 10.75, "K", slate, "r", 0.16)
            self.txt(xx - width / 2 + 17, 670, staff, 17.25, "M", K, t=0.32, mw=206)
        else:
            self.txt(xx - 96, 670, "담당자", 10.8, "K", slate)
            self.hr(673, xx - 47, xx + 102, gold, 0.61)
        self.txt(xx - 96, 719, "연락처", 10.8, "K", slate, t=0.20)
        self.mid(717, phone, 13.2, "K", ink, 0.22, xx + 27, mw=148)
        self.hr(722, xx - 47, xx + 102, gold, 0.61)

    def spine(self, n, mmw):
        # Origin at the top left of a finished 250 mm strip.
        full = mmw * mm
        height = LENGTH * mm
        x = full / 2
        y = height / 2
        gap = max(2.6, mmw * 0.089) * mm
        dd = x - gap
        shift = 13.15 * mm
        for sign in [-1, 1]:
            with self.space(x, (height if sign < 0 else 0), 1, sign):
                for side in [-1, 1]:
                    with self.space(0, 0, side, 1):
                        # set upper and lower frame inside the shortest cut option
                        corner = min(6.4, dd * 0.25)
                        if n == 1:
                            self.path(
                                [(0, shift), (dd - corner * 1.24, shift), (dd, shift + corner * 1.24), (dd, y)],
                                gold,
                                0.65,
                            )
                            self.path(
                                [
                                    (0, shift + 4.3),
                                    (dd - 4.4 - corner, shift + 4.3),
                                    (dd - 4.4, shift + 4.3 + corner),
                                    (dd - 4.4, shift + 16),
                                ],
                                glint,
                                0.53,
                            )
                            self.path([(dd - 4.4, shift + 16), (dd - 4.4, shift + 28)], glint, 0.47)
                            self.line(dd - 4.4, y, dd - 4.4, y - 134, pale, 0.53)
                            self.dia(dd - 4.4, y - 139, 3.8, rich, True, 0.45, 0.31)
                        else:
                            self.path(
                                [
                                    (0, shift),
                                    (dd - corner, shift),
                                    (
                                        dd - corner,
                                        shift + corner * 0.65,
                                        dd - corner * 0.65,
                                        shift + corner,
                                        dd,
                                        shift + corner,
                                    ),
                                    (dd, y),
                                ],
                                glint,
                                0.65,
                            )
                            if mmw >= 35:
                                self.path(
                                    [
                                        (0, shift + 4),
                                        (dd - corner - 4, shift + 4),
                                        (dd - 4, shift + 4 + corner),
                                        (dd - 4, y),
                                    ],
                                    pale,
                                    0.48,
                                )
                            self.dia(dd, y - 100, 3.9, gold, True, 0.47, 0.37)
                self.br(0, shift, 4.2, rich)
                span = min(24.4, dd * 0.72)
                for k in [-1, 1]:
                    self.hr(54.8 * mm, k * 7, k * span, gold, 0.5)
                self.dia(0, 54.8 * mm, 3.1, rich, False, 0.81, 0.6)
                self.dia(0, 54.8 * mm, 1.03, gold, True, 1, 0.52)
        ss = min(1.25, (dd - 5) / [36.5, 42, 36, 35][n])
        self.logo(n, x, 34.7 * mm, ss, True)
        z = min(27.7, 14.5 + mmw * 0.26)
        dy = 24.65 + min(7.0, (mmw - 20) * 0.195)
        words = ["나의", "보험관리", "포트폴리오"]
        lineoff = 0.54 * dy
        yy = y - (10 * dy + 2 * lineoff) / 2
        for word in words:
            for ch in word:
                self.mid(yy + 0.36 * z, ch, z, "M", K, 0, x, sw=0.15 if mmw < 45 else 0.19)
                yy += dy
            yy += lineoff
        z2 = min(18.65, 7.3 + mmw * 0.19)
        self.mid(218.5 * mm, "VIP", z2, "D", rich, 1.0 if mmw < 30 else 1.9, x)
        if mmw >= 35:
            self.mid(225.45 * mm, "Signature", min(13, 8.75 + mmw * 0.069), "F", clay, 0.13, x)
        else:
            self.br(x, 224.2 * mm, 3.8, rich)

    def ruler(self, x, y):
        self.hr(y, x, x + 50 * mm, slate, 0.64)
        for j in range(11):
            xx = x + j * 5 * mm
            hh = [4.4, 2.3][j % 2] if j not in (0, 10) else 6.2
            self.line(xx, y - hh, xx, y + 1, slate, 0.59)
        self.mid(y - 10, "50 mm", 8.8, "T", slate, 0.12, x + 25 * mm)

    def label(self, width, length):
        """One print, one pair of cut marks per corner. Keep the artwork at 1:1."""
        if width not in WIDTHS or length not in LENGTHS:
            raise ValueError("선택할 수 없는 측면 라벨 크기입니다.")
        x, y = (W - width * mm) / 2, (H - length * mm) / 2
        with self.space(x, (H - LENGTH * mm) / 2):
            self.spine(self.theme, width)
        for xx, sx in ((x, -1), (W - x, 1)):
            for yy, sy in ((y, -1), (H - y, 1)):
                self.line(xx, yy + sy, xx, yy + sy * 9, pg, 0.55)
                self.hr(yy, xx + sx, xx + sx * 9, pg, 0.55)
        self.mid(y - 15, f"{width} x {length} mm", 10.15, "T", ink, 0.20, x0)
        self.txt(39, H - 34.6, self.design, 12.7, "D", rich)
        self.txt(57, H - 34.8, DESIGNS[self.design], 10.25, "B", ink)
        self.txt(135, H - 34.8, "A4 실제 크기 100%   ·   재단선에 맞춰 잘라 주세요.", 9.9, "K", slate)
        self.ruler(W - 39 - 50 * mm, H - 34.1)

    def corner(self, x, y, sx=1, sy=1, scale=1, variant=1):
        if self.theme == 0:
            self.branch(x, y, sx, sy, scale, variant)
            return
        with self.space(x, y, -sx * scale, sy * scale):
            if self.theme == 1:
                self.deco_seal(43, 40, 0.76, True)
            elif self.theme == 2:
                self.vine(0, 0, 0.52)
            else:
                self.flower_corner(0, 0, 0.49)

    def tailpiece(self):
        if self.theme == 0:
            self.leaf((X, 787.5), 12.5, 0, 66, 4, 0.006, 0.22, 0, dens=0.85)
            self.line(X, 787, X, 790, rich, 0.55)
        elif self.theme == 1:
            self.dia(X, 783, 6.3, gold, False, 0.94, 0.65)
            self.gleam(X, 783, 4, rich)
        elif self.theme == 2:
            for sx in (1, -1):
                with self.space(X, 784, sx, 1):
                    self.olive(0, 0, 10, 62, 1, 1)
            self.olive_berry(X, 785, 0.8)
        else:
            self.blossom(X, 783, 6.4, 25, True)
