"""Pure drawing maths for the half-block orb, ported from orby.py.

This module has no Textual, Rich, terminal or I/O code so the animation can
be tested and previewed without any UI. Adding a new orb mode only needs one
new ``@orb_mode`` function containing its maths.
"""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Callable

#: Default visual scale, matching ``python orby.py`` (68%).
ORB_DEFAULT_SCALE = 0.68

#: Black background fallback; the app passes its own surface colour.
ORB_FALLBACK_BG = (11, 13, 16)
ORBY_CYAN = (0, 200, 255)
ORBY_MINT = (46, 232, 180)
ORBY_RING = (48, 86, 112)
ORBY_HUD = (140, 165, 190)
ORB_PALETTE = (
    ORB_FALLBACK_BG,
    ORBY_CYAN,
    ORBY_MINT,
    ORBY_RING,
    ORBY_HUD,
)

clamp = lambda v: 0 if v < 0 else (255 if v > 255 else int(v))
ease = lambda x: x * x * (3.0 - 2.0 * x)


def smooth(d, hw, f=0.40):
    return 1.0 if d <= hw - f else (
        0.0 if d >= hw + f else (hw + f - d) / (2.0 * f)
    )


def blend(c1, c2, a):
    k = 1.0 - a
    return (c1[0] * k + c2[0] * a, c1[1] * k + c2[1] * a,
            c1[2] * k + c2[2] * a)


def seg_d(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    ls = dx * dx + dy * dy
    u = 0.0 if ls == 0.0 else max(
        0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / ls)
    )
    return math.hypot(px - (x1 + u * dx), py - (y1 + u * dy))


def fold(px, py, ca, sa):
    ax, ay = abs(px * ca + py * sa), abs(-px * sa + py * ca)
    return (ay, ax) if ay > ax else (ax, ay)


def hex_to_rgb(color: str) -> tuple[int, int, int]:
    """Convert ``#rrggbb`` to an RGB tuple."""
    value = color.lstrip("#")
    return (
        int(value[0:2], 16),
        int(value[2:4], 16),
        int(value[4:6], 16),
    )


def orb_palette(background: str | tuple[int, int, int] = ORB_FALLBACK_BG):
    """Return the dark orby palette using the app's background colour."""
    if isinstance(background, str):
        bg = hex_to_rgb(background)
    else:
        bg = tuple(background)
    return (bg, ORBY_CYAN, ORBY_MINT, ORBY_RING, ORBY_HUD)


_ORB_MODE_FUNCS: dict[str, Callable] = {}


def orb_mode(name: str):
    """Register one orb animation mode (name + maths in one place)."""
    def decorator(func: Callable) -> Callable:
        _ORB_MODE_FUNCS[name] = func
        return func

    return decorator


ORB_MODE_WARMUP_SECONDS = 6.5
ORB_MODE_SAMPLES = 160


def _base_state(s: float) -> dict:
    return {
        "ox": 0.0, "oy": 0.0, "sq": s, "sq_a": 0.0,
        "td": s * 1.52, "th": s * 0.90, "tb_a": 0.0,
        "cd": s * 2.12, "arm": s * 0.88, "ar_a": 0.0,
        "ring_r": 0.0, "radar_a": None, "rip_r": 0.0, "rip_a": 0.0,
        "sw": max(0.38, s * 0.092), "pulse_arr": False,
    }


@orb_mode("Breathe")
def _mode_breathe(st, t, s, gw, gh):
    st["sq"] = s * (1.0 + 0.09 * math.sin(t * 2.2))
    st["td"] = s * (1.52 + 0.16 * math.sin(t * 2.2 + 0.9))
    st["cd"] = s * (2.12 + 0.24 * math.sin(t * 2.2 - 0.5))
    st["th"] = st["td"] * 0.60


@orb_mode("Orbit")
def _mode_orbit(st, t, s, gw, gh):
    st["sq_a"] = st["tb_a"] = st["ar_a"] = t * 0.9
    st["cd"] = s * (2.06 + 0.10 * math.sin(t * 2.0))
    st["ring_r"] = s * 3.22


@orb_mode("Counter")
def _mode_counter(st, t, s, gw, gh):
    st["sq_a"], st["tb_a"], st["ar_a"] = t * 1.0, -t * 1.2, t * 0.45
    st["td"] = s * (1.60 + 0.10 * math.sin(t * 2.2))
    st["th"] = s * 0.72
    st["cd"] = s * 2.24


@orb_mode("Pendulum")
def _mode_pendulum(st, t, s, gw, gh):
    st["sq_a"] = 0.52 * math.sin(t * 2.1)
    st["tb_a"] = 0.60 * math.sin(t * 2.1 - 0.45)
    st["ar_a"] = 0.68 * math.sin(t * 2.1 - 0.90)
    st["oy"] = math.sin(t * 2.1) * s * 0.18


@orb_mode("Snap")
def _mode_snap(st, t, s, gw, gh):
    cyc = t * 1.1
    step, frac = int(cyc), cyc - int(cyc)
    st["sq_a"] = st["tb_a"] = (
        step + ease(min(1.0, frac / 0.34))
    ) * (math.pi * 0.5)
    st["ar_a"] = (
        step + ease(min(1.0, max(0.0, (frac - 0.08) / 0.36)))
    ) * (math.pi * 0.5)
    st["cd"] = s * (2.08 + 0.28 * math.sin(min(1.0, frac / 0.34) * math.pi))


@orb_mode("Radar")
def _mode_radar(st, t, s, gw, gh):
    st["ring_r"], st["radar_a"], st["pulse_arr"] = s * 3.35, t * 2.5, True
    st["sq"] = s * (0.96 + 0.05 * math.sin(t * 3.0))


@orb_mode("Ripple")
def _mode_ripple(st, t, s, gw, gh):
    p = (t * 0.68) % 1.0
    st["rip_r"], st["rip_a"] = s * (2.15 + p * 1.75), (1.0 - p) ** 1.3
    st["sq"] = s * (0.95 + 0.15 * math.exp(-p * 5.0))
    st["td"] = s * (1.46 + 0.20 * math.sin(p * math.pi))
    st["th"] = st["td"] * 0.60


@orb_mode("Morph")
def _mode_morph(st, t, s, gw, gh):
    w = 0.5 - 0.5 * math.cos(t * 1.4)
    st["sq_a"] = st["tb_a"] = w * (math.pi * 0.25)
    st["td"], st["th"] = s * (1.38 + 0.90 * w), s * (0.94 - 0.36 * w)
    st["cd"], st["arm"] = s * (2.28 - 0.44 * w), s * (0.88 - 0.18 * w)


@orb_mode("Glitch")
def _mode_glitch(st, t, s, gw, gh):
    tick = int(t * 11)
    r = (math.sin(tick * 12.9898) * 43758.5453) % 1.0
    if r > 0.74:
        r2 = (math.sin((tick + 7) * 78.233) * 43758.5453) % 1.0
        st["ox"], st["oy"] = (r - 0.87) * s * 4.2, (r2 - 0.5) * s * 0.7
        st["ar_a"] = (math.pi * 0.25) if r > 0.89 else 0.0
        st["cd"], st["tb_a"] = (
            s * (2.36 if r > 0.82 else 1.88),
            0.26 * (r2 - 0.5),
        )
    else:
        st["sq"] = s * (1.0 + 0.03 * math.sin(t * 8.0))


@orb_mode("Float")
def _mode_float(st, t, s, gw, gh):
    st["ox"] = math.sin(t * 1.05) * min(
        max(0.0, gw * 0.5 - s * 2.55), s * 1.45
    )
    st["oy"] = math.sin(t * 2.10) * min(
        max(0.0, gh * 0.5 - s * 2.55), s * 0.70
    )
    st["sq_a"] = st["tb_a"] = st["ar_a"] = 0.22 * math.sin(t * 0.8)
    st["sq"] = s * (0.96 + 0.06 * math.sin(t * 1.8))
    st["cd"] = s * (2.00 + 0.14 * math.sin(t * 1.8 + 0.6))
    st["td"] = s * (1.46 + 0.10 * math.sin(t * 1.8 - 0.6))
    st["th"] = st["td"] * 0.60


ORB_MODES: tuple[str, ...] = tuple(_ORB_MODE_FUNCS)
DEFAULT_ORB_MODE = ORB_MODES[0]


def normalize_orb_mode(value: object) -> str:
    """Return a known orb mode name, falling back to Breathe."""
    if isinstance(value, str) and value in _ORB_MODE_FUNCS:
        return value
    return DEFAULT_ORB_MODE


def mode_index(mode: str | int) -> int:
    """Resolve a mode name or index to an index (fallback: 0)."""
    if isinstance(mode, int) and not isinstance(mode, bool):
        if 0 <= mode < len(ORB_MODES):
            return mode
        return 0
    try:
        return ORB_MODES.index(str(mode))
    except ValueError:
        return 0


def mode_state(mode, t, s, gw, gh):
    """Return the animation state for ``mode`` (name or index) at time t."""
    if isinstance(mode, int) and not isinstance(mode, bool):
        name = ORB_MODES[mode] if 0 <= mode < len(ORB_MODES) else DEFAULT_ORB_MODE
    else:
        name = str(mode) if str(mode) in _ORB_MODE_FUNCS else DEFAULT_ORB_MODE
    st = _base_state(s)
    _ORB_MODE_FUNCS[name](st, t, s, gw, gh)
    return st


def render_px(px, py, st, tr, bound, core_b, pal):
    """Return the 24-bit colour of one pixel of the orb."""
    bg, c_col, m_col, r_col, _ = pal
    x, y = px - st["ox"], py - st["oy"]
    if abs(x) > bound or abs(y) > bound:
        return bg
    r, g, b = float(bg[0]), float(bg[1]), float(bg[2])

    if st["ring_r"] > 0.0:
        dr = abs(math.hypot(x, y) - st["ring_r"])
        if dr < 0.72:
            a = smooth(dr, 0.25, 0.42)
            if st["radar_a"] is not None:
                fade = 1.0 - ((math.atan2(y, x) - st["radar_a"]) % math.tau) / math.tau
                r, g, b = blend(
                    (r, g, b),
                    m_col if fade > 0.84 else r_col,
                    a * (0.18 + 0.82 * fade ** 3),
                )
            else:
                r, g, b = blend((r, g, b), r_col, a * 0.65)

    if st["rip_a"] > 0.02:
        dr = abs(max(abs(x), abs(y)) - st["rip_r"])
        if dr < 0.75:
            r, g, b = blend(
                (r, g, b), m_col, smooth(dr, 0.26, 0.44) * st["rip_a"] * 0.90
            )

    if abs(x) <= core_b and abs(y) <= core_b:
        tx, ty = fold(x, y, tr[2], tr[3])
        at = smooth(
            min(
                seg_d(tx, ty, st["sq"] * 0.88, 0.0, st["td"], 0.0),
                seg_d(tx, ty, st["td"], 0.0, st["td"], st["th"]),
            ),
            st["sw"],
            0.38,
        )
        if at > 0.0:
            r, g, b = blend((r, g, b), m_col, at)

        ax, ay = fold(x, y, tr[4], tr[5])
        cd = st["cd"]
        if st["pulse_arr"]:
            cd += st["sq"] * 0.24 * math.exp(
                -((math.atan2(y, x) - st["radar_a"]) % math.tau) * 2.4
            )
        aa = smooth(
            min(
                seg_d(ax, ay, st["sq"] * 0.84, st["sq"] * 0.84, cd, cd),
                seg_d(ax, ay, cd, cd, cd, cd - st["arm"]),
            ),
            st["sw"],
            0.38,
        )
        if aa > 0.0:
            r, g, b = blend((r, g, b), c_col, aa)

        sx, sy = fold(x, y, tr[0], tr[1])
        asq = smooth(max(sx - st["sq"], sy - st["sq"]), 0.0, 0.40)
        if asq > 0.0:
            r, g, b = blend((r, g, b), c_col, asq)
    return (clamp(r), clamp(g), clamp(b))


def orb_state_transform(st: dict) -> tuple[float, ...]:
    return (
        math.cos(st["sq_a"]), math.sin(st["sq_a"]),
        math.cos(st["tb_a"]), math.sin(st["tb_a"]),
        math.cos(st["ar_a"]), math.sin(st["ar_a"]),
    )


def orb_bounds(st: dict) -> tuple[float, float]:
    """Return ``(bound, core_b)`` exactly as orby.py computes them."""
    core_b = (
        st["cd"] + (st["sq"] * 0.25 if st["pulse_arr"] else 0.0)
    ) * 1.48 + 1.2
    bound = max(
        core_b,
        st["td"] * 1.48 + 1.2,
        st["ring_r"] + 1.2,
        st["rip_r"] + 1.2,
    )
    return bound, core_b


def render_orb_grid(
    mode,
    t: float,
    s: float,
    cols: int,
    rows: int,
    pal=ORB_PALETTE,
) -> list[list[tuple[str, tuple[int, int, int], tuple[int, int, int]]]]:
    """Render half-block cells as ``(char, fg_rgb, bg_rgb)`` rows.

    This is a hot path (every orb frame re-renders the whole canvas), so the
    pixel maths is kept inline with local variables and early bounding-box
    rejects.  The result matches :func:`render_px` exactly.
    """
    cols = max(1, int(cols))
    rows = max(1, int(rows))
    gw, gh = cols, rows * 2
    st = mode_state(mode, t, s, gw, gh)
    tr0, tr1 = math.cos(st["sq_a"]), math.sin(st["sq_a"])
    tr2, tr3 = math.cos(st["tb_a"]), math.sin(st["tb_a"])
    tr4, tr5 = math.cos(st["ar_a"]), math.sin(st["ar_a"])
    ox, oy = st["ox"], st["oy"]
    sq = st["sq"]
    td = st["td"]
    th = st["th"]
    sw = st["sw"]
    cd0 = st["cd"]
    arm = st["arm"]
    pulse = st["pulse_arr"]
    radar_a = st["radar_a"]
    ring_r = st["ring_r"]
    rip_r = st["rip_r"]
    rip_a = st["rip_a"]
    core_b = (cd0 + (sq * 0.25 if pulse else 0.0)) * 1.48 + 1.2
    bound = max(core_b, td * 1.48 + 1.2, ring_r + 1.2, rip_r + 1.2)
    bg, c_col, m_col, r_col, _ = pal
    bgr, bgg, bgb = float(bg[0]), float(bg[1]), float(bg[2])
    cr, cg, cb = c_col
    mr, mg, mb = m_col
    rr, rg, rb = r_col
    cx, cy = (gw - 1) * 0.5, (gh - 1) * 0.5
    hypot = math.hypot
    atan2 = math.atan2
    exp = math.exp
    sqrt = math.sqrt
    tau = math.tau

    thr_tb = sw + 0.38
    tb1x1 = sq * 0.88
    tb1x2 = td
    tb2y2 = th
    ax1 = sq * 0.84
    sq_thr = 0.40

    def near_alpha(px, py, x1, y1, x2, y2, hw, f, thr):
        if px < x1 - thr and px < x2 - thr:
            return 0.0
        if px > x1 + thr and px > x2 + thr:
            return 0.0
        if py < y1 - thr and py < y2 - thr:
            return 0.0
        if py > y1 + thr and py > y2 + thr:
            return 0.0
        dx = x2 - x1
        dy = y2 - y1
        ls = dx * dx + dy * dy
        if ls == 0.0:
            u = 0.0
        else:
            u = ((px - x1) * dx + (py - y1) * dy) / ls
            if u < 0.0:
                u = 0.0
            elif u > 1.0:
                u = 1.0
        ex = px - (x1 + u * dx)
        ey = py - (y1 + u * dy)
        d2 = ex * ex + ey * ey
        if d2 >= thr * thr:
            return 0.0
        d = sqrt(d2)
        if d <= hw - f:
            return 1.0
        return (hw + f - d) / (2.0 * f)

    def px_at(px, py):
        x = px - ox
        y = py - oy
        if x > bound or x < -bound or y > bound or y < -bound:
            return bg
        r, g, b = bgr, bgg, bgb
        if ring_r > 0.0:
            dr = abs(hypot(x, y) - ring_r)
            if dr < 0.72:
                if dr <= 0.25 - 0.42:
                    a = 1.0
                elif dr >= 0.25 + 0.42:
                    a = 0.0
                else:
                    a = (0.25 + 0.42 - dr) / 0.84
                if radar_a is not None:
                    fade = 1.0 - ((atan2(y, x) - radar_a) % tau) / tau
                    k = a * (0.18 + 0.82 * fade * fade * fade)
                    if fade > 0.84:
                        r += (mr - r) * k
                        g += (mg - g) * k
                        b += (mb - b) * k
                    else:
                        r += (rr - r) * k
                        g += (rg - g) * k
                        b += (rb - b) * k
                else:
                    k = a * 0.65
                    r += (rr - r) * k
                    g += (rg - g) * k
                    b += (rb - b) * k
        if rip_a > 0.02:
            axv = x if x >= 0 else -x
            ayv = y if y >= 0 else -y
            dr = abs((axv if axv > ayv else ayv) - rip_r)
            if dr < 0.75:
                if dr <= 0.26 - 0.44:
                    a = 1.0
                elif dr >= 0.26 + 0.44:
                    a = 0.0
                else:
                    a = (0.26 + 0.44 - dr) / 0.88
                k = a * rip_a * 0.90
                r += (mr - r) * k
                g += (mg - g) * k
                b += (mb - b) * k
        if -core_b <= x <= core_b and -core_b <= y <= core_b:
            p1 = x * tr2 + y * tr3
            p2 = -x * tr3 + y * tr2
            if p1 < 0:
                p1 = -p1
            if p2 < 0:
                p2 = -p2
            if p2 > p1:
                tx, ty = p2, p1
            else:
                tx, ty = p1, p2
            at = near_alpha(tx, ty, tb1x1, 0.0, tb1x2, 0.0, sw, 0.38, thr_tb)
            at2 = near_alpha(
                tx, ty, tb1x2, 0.0, tb1x2, tb2y2, sw, 0.38, thr_tb
            )
            if at2 > at:
                at = at2
            if at > 0.0:
                r += (mr - r) * at
                g += (mg - g) * at
                b += (mb - b) * at
            p1 = x * tr4 + y * tr5
            p2 = -x * tr5 + y * tr4
            if p1 < 0:
                p1 = -p1
            if p2 < 0:
                p2 = -p2
            if p2 > p1:
                ax, ay = p2, p1
            else:
                ax, ay = p1, p2
            cd = cd0
            if pulse:
                cd += sq * 0.24 * exp(
                    -((atan2(y, x) - radar_a) % tau) * 2.4
                )
            aa = near_alpha(ax, ay, ax1, ax1, cd, cd, sw, 0.38, thr_tb)
            aa2 = near_alpha(
                ax, ay, cd, cd, cd, cd - arm, sw, 0.38, thr_tb
            )
            if aa2 > aa:
                aa = aa2
            if aa > 0.0:
                r += (cr - r) * aa
                g += (cg - g) * aa
                b += (cb - b) * aa
            p1 = x * tr0 + y * tr1
            p2 = -x * tr1 + y * tr0
            if p1 < 0:
                p1 = -p1
            if p2 < 0:
                p2 = -p2
            if p2 > p1:
                sx, sy = p2, p1
            else:
                sx, sy = p1, p2
            d = sx - sq
            d2 = sy - sq
            if d2 > d:
                d = d2
            if d < sq_thr:
                if d <= -sq_thr:
                    asq = 1.0
                else:
                    asq = (sq_thr - d) / (2.0 * sq_thr)
                r += (cr - r) * asq
                g += (cg - g) * asq
                b += (cb - b) * asq
        ri = int(r)
        gi = int(g)
        bi = int(b)
        if ri > 255:
            ri = 255
        elif ri < 0:
            ri = 0
        if gi > 255:
            gi = 255
        elif gi < 0:
            gi = 0
        if bi > 255:
            bi = 255
        elif bi < 0:
            bi = 0
        return (ri, gi, bi)

    grid = []
    for row in range(rows):
        yt, yb = row * 2 - cy, row * 2 + 1 - cy
        cells = []
        for col in range(cols):
            px = col - cx
            cells.append(("▀", px_at(px, yt), px_at(px, yb)))
        grid.append(cells)
    return grid


@lru_cache(maxsize=256)
def orb_extent(mode: str, s: float) -> tuple[float, float]:
    """Maximum horizontal and vertical pixel extent for a mode at scale s."""
    mode = normalize_orb_mode(mode)
    max_x = max_y = 0.0
    for index in range(ORB_MODE_SAMPLES):
        t = ORB_MODE_WARMUP_SECONDS * index / ORB_MODE_SAMPLES
        st = mode_state(mode, t, s, 10000.0, 10000.0)
        bound, _core_b = orb_bounds(st)
        max_x = max(max_x, abs(st["ox"]) + bound)
        max_y = max(max_y, abs(st["oy"]) + bound)
    return max_x, max_y


def orb_preferred_scale(
    cols: int, rows: int, scale: float = ORB_DEFAULT_SCALE
) -> float:
    """Scale from orby.py for a screen of ``cols`` x ``rows`` cells."""
    gw = max(20, min(int(cols), 96))
    gh = max(4, int(rows) - 1) * 2
    return min(gw, gh) * 0.145 * scale


def fit_orb_canvas(
    mode: str,
    preferred_s: float,
    max_cols: int,
    max_rows: int,
) -> tuple[float, int, int]:
    """Find scale and canvas size so the mode is never clipped."""
    mode = normalize_orb_mode(mode)
    max_cols = max(4, int(max_cols))
    max_rows = max(1, int(max_rows))
    minimum_s = 0.10
    highest_s = max(minimum_s, float(preferred_s))

    def canvas_for(scale: float) -> tuple[int, int]:
        max_x, max_y = orb_extent(mode, round(scale, 5))
        # Add a little safety margin for rare glitch frames.
        max_x += 1.0
        max_y += 1.0
        cols = max(1, int(math.ceil(2.0 * max_x)) + 1)
        rows = max(1, int(math.ceil(max_y + 0.5)))
        return cols, rows

    cols, rows = canvas_for(highest_s)
    if cols <= max_cols and rows <= max_rows:
        return highest_s, cols, rows

    low_s, high_s = minimum_s, highest_s
    cols, rows = canvas_for(low_s)
    if cols > max_cols or rows > max_rows:
        # Even the minimum scale is larger than the screen: clip the canvas
        # to the available cells so callers still get a usable frame.
        return low_s, min(max_cols, cols), min(max_rows, rows)

    # Find the largest scale that still fits.  The iterative shrink used to
    # stop at a slightly conservative scale whose canvas was a cell narrower
    # than the available width allowed.
    for _ in range(32):
        mid_s = (low_s + high_s) / 2.0
        mid_cols, mid_rows = canvas_for(mid_s)
        if mid_cols <= max_cols and mid_rows <= max_rows:
            low_s = mid_s
        else:
            high_s = mid_s
    s = max(minimum_s, round(low_s, 5))
    cols, rows = canvas_for(s)
    return s, cols, rows


__all__ = [
    "DEFAULT_ORB_MODE",
    "ORB_DEFAULT_SCALE",
    "ORB_FALLBACK_BG",
    "ORB_MODES",
    "ORB_PALETTE",
    "ORBY_CYAN",
    "ORBY_HUD",
    "ORBY_MINT",
    "ORBY_RING",
    "blend",
    "clamp",
    "ease",
    "fit_orb_canvas",
    "fold",
    "hex_to_rgb",
    "mode_index",
    "mode_state",
    "normalize_orb_mode",
    "orb_bounds",
    "orb_extent",
    "orb_mode",
    "orb_palette",
    "orb_preferred_scale",
    "orb_state_transform",
    "render_orb_grid",
    "render_px",
    "seg_d",
    "smooth",
]
