#!/usr/bin/env python3
"""Build a deterministic, editable SVG from a validated graph JSON (stdlib only).

Design goals
------------
* The graph is the scientific source of truth; the SVG is its projection.
* No layout operation may add, drop, reverse or merge a biological edge.
* Compartment stacking follows the graph declaration (or an explicit ``order``),
  never dictionary order: a wrong vertical order silently misplaces a receptor
  or a nuclear event.
* Labels are measured and wrapped, never silently truncated; overflow is
  recorded in the build report and printed as a warning.
* Optional ``legend`` entries are drawn only when they correspond to an
  encoding that is actually used; ``validate_svg.py`` re-checks that mapping.
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from xml.etree.ElementTree import Element, SubElement, ElementTree, register_namespace

from validate_graph import validate_graph

SVG = "http://www.w3.org/2000/svg"
# Emit a plain <svg> root instead of <ns0:svg>: several editors and web viewers
# treat a prefixed root element as a foreign document.
register_namespace("", SVG)

NODE_W = 200          # preferred node width
NODE_MIN_W = 112      # floor that still fits a 6-character gene symbol
TARGET_CANVAS_W = 1520  # keeps long cascades inside a printable width
GAP_X = 96
GAP_Y = 30
MARGIN = 44
LABEL_SIZE = 13
TYPE_SIZE = 10
EDGE_LABEL_SIZE = 11
LANE_PAD_TOP = 52
MAX_LINES = 3
FONT_STACK = "DejaVu Sans, Noto Sans CJK SC, Microsoft YaHei, Arial, Helvetica, sans-serif"
# cairosvg/cairo resolves only the first available family of a font stack and
# does no per-glyph fallback, so a stack starting with DejaVu Sans silently
# drops CJK labels. Text containing CJK must therefore use a CJK-first stack.
CJK_FONT_STACK = ("Noto Sans CJK SC, Source Han Sans SC, Microsoft YaHei, "
                  "WenQuanYi Zen Hei, PingFang SC, DejaVu Sans, sans-serif")
CJK_MIN = 0x2E80


def font_stack_for(text: str) -> str:
    return CJK_FONT_STACK if any(ord(c) >= CJK_MIN for c in text) else FONT_STACK


def tag(name: str) -> str:
    return f"{{{SVG}}}{name}"


def safe_id(prefix: str, value) -> str:
    cleaned = "".join(c if c.isalnum() or c in "-_." else "_" for c in str(value))
    return f"{prefix}-{cleaned}"


# ---------------------------------------------------------------- text metrics
def char_em(ch: str) -> float:
    """Approximate advance width in em for a single character."""
    if ord(ch) >= CJK_MIN:
        return 1.0
    if ch in "iljI.,:;'|!":
        return 0.30
    if ch.isupper() or ch in "mwMW@%":
        return 0.68
    return 0.53


def text_width(text: str, size: float) -> float:
    return sum(char_em(c) for c in text) * size


def _tokens(text: str):
    buf = ""
    for ch in text:
        if ch == " ":
            if buf:
                yield buf
                buf = ""
            yield " "
        elif ord(ch) >= CJK_MIN:
            if buf:
                yield buf
                buf = ""
            yield ch
        else:
            buf += ch
    if buf:
        yield buf


NO_LINE_START = "）】」』，。、；：？！%”’,.;:?!)]}"
NO_LINE_END = "（【「『“‘([{"


def _fix_cjk_breaks(lines):
    """Basic CJK line-breaking rules (禁则处理): a line must not begin with a
    closing bracket/punctuation and must not end with an opening one."""
    for i in range(len(lines) - 1):
        while lines[i + 1] and lines[i + 1][0] in NO_LINE_START:
            lines[i] += lines[i + 1][0]
            lines[i + 1] = lines[i + 1][1:]
        while lines[i] and lines[i][-1] in NO_LINE_END:
            lines[i + 1] = lines[i][-1] + lines[i + 1]
            lines[i] = lines[i][:-1]
    return [ln for ln in lines if ln] or [""]


def text_on(fill: str) -> str:
    """Pick a legible foreground for a hex fill (WCAG relative luminance)."""
    try:
        h = fill.lstrip("#")
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
        def lin(c):
            return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
        lum = 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)
        return "#ffffff" if lum < 0.45 else "#1d2939"
    except Exception:
        return "#1d2939"


def wrap_text(text: str, max_w: float, size: float, max_lines: int = MAX_LINES):
    """Greedy measured wrap. Returns (lines, truncated)."""
    lines, cur = [], ""
    for tk in _tokens(text):
        if tk == " ":
            if cur and not cur.endswith(" "):
                cur += " "
            continue
        cand = cur + tk
        if not cur.strip() or text_width(cand, size) <= max_w:
            cur = cand
        else:
            lines.append(cur.rstrip())
            cur = tk
    if cur.strip():
        lines.append(cur.rstrip())
    if not lines:
        lines = [""]
    lines = _fix_cjk_breaks(lines)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1] + "\u2026"
        return lines, True
    return lines, False


# ---------------------------------------------------------------- graph layout
def compute_ranks(entity_ids, interactions):
    """Layered ranks on a DAG obtained by removing DFS back edges.

    Compressing a feedback loop into one column (SCC condensation) keeps the
    cycle but stacks its members in a single lane, which crowds labels and hides
    the loop. Removing only the back edges keeps the flow readable and the
    feedback relationship is still drawn as a backward curve.
    """
    adj = {n: [] for n in entity_ids}
    for e in interactions:
        if e.get("directionality") == "directed" and e.get("resolution_status", "resolved") == "resolved":
            a, b = e["subject_id"], e["object_id"]
            if a in adj and b in adj:
                adj[a].append(b)

    WHITE, GRAY, BLACK = 0, 1, 2
    color = {n: WHITE for n in entity_ids}
    back_edges = set()

    def dfs(u):
        color[u] = GRAY
        for v in adj[u]:
            if color[v] == GRAY:
                back_edges.add((u, v))
            elif color[v] == WHITE:
                dfs(v)
        color[u] = BLACK

    for n in entity_ids:
        if color[n] == WHITE:
            dfs(n)

    dag = {n: [v for v in adj[n] if (n, v) not in back_edges] for n in entity_ids}
    indeg = {n: 0 for n in entity_ids}
    for _u, outs in dag.items():
        for v in outs:
            indeg[v] += 1
    queue = [n for n in entity_ids if indeg[n] == 0]
    rank = {n: 0 for n in queue}
    while queue:
        u = queue.pop(0)
        for v in dag[u]:
            rank[v] = max(rank.get(v, 0), rank[u] + 1)
            indeg[v] -= 1
            if indeg[v] == 0:
                queue.append(v)
    for n in entity_ids:
        rank.setdefault(n, 0)
    return rank, {"back_edges": sorted(f"{a}->{b}" for a, b in back_edges)}


def ordered_lanes(graph, entities):
    """Declared compartment order first (optional integer ``order``), then lanes
    that only appear through entities.

    ``not_specified`` is placed **above** the stack, never below it: a band at
    the bottom would silently claim that an unlocalized upstream ligand sits
    under the nucleus, which reads as a reversed pathway. Declared compartments
    with no member are dropped instead of drawn as empty boxes.
    """
    declared = graph.get("compartments") or []
    indexed = list(enumerate(declared))
    indexed.sort(key=lambda p: (p[1].get("order") if isinstance(p[1].get("order"), int) else 10 ** 6, p[0]))
    used = {}
    for e in entities:
        key = e.get("compartment_id") or "not_specified"
        used[key] = used.get(key, 0) + 1
    lanes, empty = [], []
    for _, c in indexed:
        cid = c["compartment_id"]
        if cid in used:
            lanes.append(cid)
        else:
            empty.append(cid)
    for key in used:
        if key not in lanes and key != "not_specified":
            lanes.append(key)
    if "not_specified" in used:
        lanes.insert(0, "not_specified")
    return lanes, empty


def anchor(cx, cy, w, h, tx, ty, pad=3.0, lateral=0.0):
    """Point where the center->target ray leaves the box (plus a small gap).

    ``lateral`` slides the point along that boundary so several edges sharing one
    target do not all terminate on the same pixel, which would merge an arrowhead
    and a T-bar into one unreadable mark.
    """
    dx, dy = tx - cx, ty - cy
    if dx == 0 and dy == 0:
        return cx, cy
    sx = (w / 2 + pad) / abs(dx) if dx else float("inf")
    sy = (h / 2 + pad) / abs(dy) if dy else float("inf")
    s = min(sx, sy)
    px, py = cx + dx * s, cy + dy * s
    if lateral:
        if abs(abs(px - cx) - (w / 2 + pad)) < 1.0:      # left/right edge
            py = min(max(py + lateral, cy - h / 2 + 9), cy + h / 2 - 9)
        else:                                             # top/bottom edge
            px = min(max(px + lateral, cx - w / 2 + 9), cx + w / 2 - 9)
    return px, py


def _bezier_mid_and_normal(p0, p1, p2, p3):
    """Midpoint of a cubic Bezier plus a unit normal for label placement."""
    x = (p0[0] + 3 * p1[0] + 3 * p2[0] + p3[0]) / 8
    y = (p0[1] + 3 * p1[1] + 3 * p2[1] + p3[1]) / 8
    tx, ty = p3[0] - p0[0], p3[1] - p0[1]
    norm = (tx * tx + ty * ty) ** 0.5 or 1.0
    nx, ny = -ty / norm, tx / norm
    if ny > 0:  # prefer placing the label above/left of the stroke
        nx, ny = -nx, -ny
    return (x, y), (nx, ny)


MODIFICATION_TYPES = {"phosphorylation", "dephosphorylation", "ubiquitination", "cleavage"}


def inflate(rect, pad):
    x, y, w, h = rect
    return (x - pad, y - pad, w + 2 * pad, h + 2 * pad)


def seg_hits_rect(p, q, rect):
    """Liang-Barsky: does the segment p->q touch the rectangle?"""
    x0, y0, w, h = rect
    x1, y1 = x0 + w, y0 + h
    dx, dy = q[0] - p[0], q[1] - p[1]
    t0, t1 = 0.0, 1.0
    for denom, numer in ((-dx, p[0] - x0), (dx, x1 - p[0]),
                         (-dy, p[1] - y0), (dy, y1 - p[1])):
        if denom == 0:
            if numer < 0:
                return False
        else:
            t = numer / denom
            if denom < 0:
                if t > t1:
                    return False
                t0 = max(t0, t)
            else:
                if t < t0:
                    return False
                t1 = min(t1, t)
    return True


def polyline_hits(points, rects):
    for i in range(len(points) - 1):
        for r in rects:
            if seg_hits_rect(points[i], points[i + 1], r):
                return True
    return False


def bezier_points(p0, p1, p2, p3, n=28):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        pts.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    return pts


def free_corridors(rects, axis):
    """Mid-lines of the empty gaps between boxes, plus one outside each extreme.

    Edges are only ever routed inside these gaps, so a long connector cannot
    cut through an unrelated node.
    """
    if not rects:
        return []
    spans = sorted((r[0], r[0] + r[2]) if axis == 0 else (r[1], r[1] + r[3]) for r in rects)
    merged = []
    for a, b in spans:
        if merged and a <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    out = []
    for i in range(len(merged) - 1):
        gap0, gap1 = merged[i][1], merged[i + 1][0]
        if gap1 - gap0 >= 16:
            out.append((gap0 + gap1) / 2.0)
    out.append(merged[0][0] - 14.0)
    out.append(merged[-1][1] + 14.0)
    return out


def _dedupe(points, eps=0.6):
    out = [points[0]]
    for p in points[1:]:
        if abs(p[0] - out[-1][0]) > eps or abs(p[1] - out[-1][1]) > eps:
            out.append(p)
    return out


def rounded_polyline(points, radius=14.0):
    """Orthogonal polyline -> path with rounded corners and true tangents."""
    pts = _dedupe(points)
    if len(pts) == 1:
        return f"M{pts[0][0]:.1f},{pts[0][1]:.1f}", (pts[0][0], pts[0][1] - 13, "middle")
    d = f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"
    for i in range(1, len(pts) - 1):
        p0, p1, p2 = pts[i - 1], pts[i], pts[i + 1]
        l1 = ((p1[0] - p0[0]) ** 2 + (p1[1] - p0[1]) ** 2) ** 0.5
        l2 = ((p2[0] - p1[0]) ** 2 + (p2[1] - p1[1]) ** 2) ** 0.5
        r = min(radius, l1 / 2, l2 / 2)
        a = (p1[0] + (p0[0] - p1[0]) / l1 * r, p1[1] + (p0[1] - p1[1]) / l1 * r)
        b = (p1[0] + (p2[0] - p1[0]) / l2 * r, p1[1] + (p2[1] - p1[1]) / l2 * r)
        d += f" L{a[0]:.1f},{a[1]:.1f} Q{p1[0]:.1f},{p1[1]:.1f} {b[0]:.1f},{b[1]:.1f}"
    d += f" L{pts[-1][0]:.1f},{pts[-1][1]:.1f}"
    # label on the longest horizontal run (vertical runs sit in tight corridors)
    best, lab = -1.0, None
    for i in range(len(pts) - 1):
        (ax, ay), (bx, by) = pts[i], pts[i + 1]
        length = ((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5
        horizontal = abs(by - ay) < 0.5
        score = length * (1.0 if horizontal else 0.55)
        if score > best:
            best = score
            mx, my = (ax + bx) / 2, (ay + by) / 2
            lab = (mx, my - 13, "middle") if horizontal else (mx + 15, my + 4, "start")
    return d, lab


def route_clear(points, s_rect, t_rect, obstacles, pad=5):
    """A route may leave its own two boxes, but must not re-enter them or any
    third box. Checking the first/last segment against their own box would
    reject every route, because its port sits exactly on that boundary."""
    third = [inflate(b, pad) for b in obstacles if b is not s_rect and b is not t_rect]
    own_s, own_t = inflate(s_rect, pad), inflate(t_rect, pad)
    last = len(points) - 2
    for i in range(len(points) - 1):
        boxes = list(third)
        if i > 0:
            boxes.append(own_s)
        if i < last:
            boxes.append(own_t)
        for b in boxes:
            if seg_hits_rect(points[i], points[i + 1], b):
                return False
    return True


def orthogonal_route(s_rect, t_rect, obstacles, parallel=0, parallel_count=1,
                     src_lateral=0.0, tgt_lateral=0.0):
    """Shortest clean Z-shaped connector that stays in the free gaps."""
    sx, sy, sw, sh = s_rect
    tx, ty, tw, th = t_rect
    scx, scy = sx + sw / 2, sy + sh / 2
    tcx, tcy = tx + tw / 2, ty + th / 2
    off = (parallel - (parallel_count - 1) / 2.0) * 16.0 if parallel_count > 1 else 0.0
    # ports leave the box through the side that faces the target
    right = tcx > scx
    sx_port = ((sx + sw + 5) if right else (sx - 5),
               min(max(scy + src_lateral, sy + 9), sy + sh - 9))
    tx_port = ((tx - 5) if right else (tx + tw + 5),
               min(max(tcy + tgt_lateral, ty + 9), ty + th - 9))
    down = tcy > scy
    sy_port = (min(max(scx + src_lateral, sx + 9), sx + sw - 9),
               (sy + sh + 5) if down else (sy - 5))
    ty_port = (min(max(tcx + tgt_lateral, tx + 9), tx + tw - 9),
               (ty - 5) if down else (ty + th + 5))

    cands = []
    # No monotonicity filter: for a same-row edge the only clean route is a U
    # shape whose corridor lies outside the span, and route_clear() already
    # rejects every candidate that would cut through a box.
    for xc in free_corridors(obstacles, 0):
        cands.append([sx_port, (xc + off, scy), (xc + off, tcy), tx_port])
    for yc in free_corridors(obstacles, 1):
        cands.append([sy_port, (scx, yc + off), (tcx, yc + off), ty_port])

    best, best_len = None, float("inf")
    for pts in cands:
        pts = _dedupe(pts)
        if len(pts) < 2:
            continue
        length = sum(((pts[i + 1][0] - pts[i][0]) ** 2 + (pts[i + 1][1] - pts[i][1]) ** 2) ** 0.5
                     for i in range(len(pts) - 1))
        if length < best_len and route_clear(pts, s_rect, t_rect, obstacles):
            best, best_len = pts, length
    return best


def edge_path(s_rect, t_rect, loop_index=0, parallel=0, parallel_count=1, back_bow=0.0,
              obstacles=None, src_lateral=0.0, tgt_lateral=0.0):
    """Boundary-to-boundary connector.

    Endpoints always sit on the box boundary (plus a small gap) so an arrowhead
    visually terminates at its target. When the direct curve would run through a
    third node, the edge is re-routed through the free gaps instead: a stroke
    that disappears behind an unrelated box reads as an edge to that box.
    """
    sx, sy, sw, sh = s_rect
    tx0, ty0, tw, th = t_rect
    scx, scy = sx + sw / 2, sy + sh / 2
    tcx, tcy = tx0 + tw / 2, ty0 + th / 2
    if s_rect == t_rect:  # self-loop
        right = (sx + sw + 2, scy)
        top = (scx, sy - 2)
        c = 46 + loop_index * 18
        d = f"M{right[0]},{right[1]} C{right[0] + c},{right[1] - c} {top[0] + c},{top[1] - c} {top[0]},{top[1]}"
        return d, (top[0] + 24, top[1] - 24, "middle"), right, top, "self_loop"

    x1, y1 = anchor(scx, scy, sw, sh, tcx, tcy, lateral=src_lateral)
    x2, y2 = anchor(tcx, tcy, tw, th, scx, scy, lateral=tgt_lateral)
    # separation between parallel relationships (-1, 0, +1 ... lanes)
    step = 26.0
    off = (parallel - (parallel_count - 1) / 2.0) * step if parallel_count > 1 else 0.0
    dx, dy = x2 - x1, y2 - y1

    if abs(dy) < 4:  # same row -> bow vertically
        cx_off = max(30.0, abs(dx) / 2)
        if dx < 0 and back_bow:
            # a feedback edge that runs straight back would cross the boxes
            # sitting between its ends, so it arcs over the row instead
            p0, p1 = (x1, y1), (x1 + cx_off * 0.15, y1 - back_bow + off)
            p2, p3 = (x2 - cx_off * 0.15, y2 - back_bow + off), (x2, y2)
        else:
            p0, p1 = (x1, y1), (x1 + cx_off, y1 + off)
            p2, p3 = (x2 - cx_off, y2 + off), (x2, y2)
    elif abs(dx) < 6:  # vertical -> bow sideways
        cy_off = max(28.0, abs(dy) / 2)
        p0, p1 = (x1, y1), (x1 + off, y1 + cy_off)
        p2, p3 = (x2 + off, y2 - cy_off), (x2, y2)
    else:
        if dx > 0:
            p0, p1 = (x1, y1), (x1 + dx * 0.45, y1 + off)
            p2, p3 = (x2 - dx * 0.45, y2 + off), (x2, y2)
        else:
            bulge = min(130.0, max(60.0, abs(dy) * 0.6))
            p0, p1 = (x1, y1), (x1 - bulge, y1 + off)
            p2, p3 = (x2 + bulge, y2 + off), (x2, y2)

    d = (f"M{p0[0]:.1f},{p0[1]:.1f} C{p1[0]:.1f},{p1[1]:.1f} "
         f"{p2[0]:.1f},{p2[1]:.1f} {p3[0]:.1f},{p3[1]:.1f}")
    (mx, my), (nx, ny) = _bezier_mid_and_normal(p0, p1, p2, p3)
    lab = (mx + nx * 13, my + ny * 13, "middle")

    if obstacles:
        third = [b for b in obstacles if b != s_rect and b != t_rect]
        if third and polyline_hits(bezier_points(p0, p1, p2, p3), [inflate(b, 2) for b in third]):
            alt = orthogonal_route(s_rect, t_rect, obstacles, parallel, parallel_count,
                                   src_lateral, tgt_lateral)
            if alt:
                d, lab = rounded_polyline(alt)
                return d, lab, (x1, y1), (x2, y2), "rerouted"
            return d, lab, (x1, y1), (x2, y2), "crossing"
    return d, lab, (x1, y1), (x2, y2), "direct"


RELATION_LABEL = {
    "phosphorylation": "P",
    "dephosphorylation": "\u2212P",
    "ubiquitination": "Ub",
    "cleavage": "cleavage",
    "degradation": "degradation",
    "binding": "binding",
    "association": "association",
    "dependency": "required for",
    "catalysis": "catalysis",
    "recruitment": "recruitment",
    "transcriptional_activation": "transcriptional activation",
    "transcriptional_repression": "transcriptional repression",
    "transport": "transport",
    "translocation": "translocation",
    "secretion": "secretion",
    "uptake": "uptake",
    "internalization": "internalization",
}


EDGE_CLASS_ORDER = ["activation", "inhibition", "modification", "binding"]
EDGE_CLASS_KEY = {
    "activation": ("activation / positive regulation", None, "arrowhead"),
    "inhibition": ("inhibition / repression", None, "tbar"),
    "modification": ("modification (P, Ub, -P): dashed", "6 4", "openarrow"),
    "binding": ("binding / association (undirected)", "2 4", None),
}


def edge_class(edge):
    rtype = edge.get("relation_type")
    if rtype in {"inhibition", "transcriptional_repression"}:
        return "inhibition"
    if rtype in MODIFICATION_TYPES:
        return "modification"
    if rtype in {"binding", "association"}:
        return "binding"
    return "activation"


def edge_visual(edge):
    """(marker, dasharray) so a negative modification never looks like activation.

    A modification only carries positive/negative weight when the graph also
    records ``functional_effect_evidence``; otherwise it is drawn as a pure
    modification (open arrowhead + dashed stroke) and claims no regulation.
    """
    rtype = edge.get("relation_type")
    sign = edge.get("regulatory_sign")
    functional = bool(str(edge.get("functional_effect_evidence") or "").strip())
    if rtype in {"inhibition", "transcriptional_repression"}:
        return "tbar", None
    if rtype in MODIFICATION_TYPES:
        if sign == "negative" and functional:
            marker = "tbar"
        elif sign == "positive" and functional:
            marker = "arrowhead"
        else:
            marker = "openarrow"
        return marker, "6 4"
    if edge.get("directionality") == "undirected":
        return None, ("7 5" if rtype == "association" else "2 4")
    return ("arrowhead" if edge.get("directionality") == "directed" else None), None


def _rects_overlap(a, b, pad=1.5):
    return not (a[2] + pad < b[0] or b[2] + pad < a[0] or a[3] + pad < b[1] or b[3] + pad < a[1])


def path_points_dense(d, per_curve=34):
    """Sample an absolute M/L/C/Q path so labels can avoid other strokes."""
    import re
    toks = re.findall(r"[MLCQ]|-?\d+(?:\.\d+)?", d or "")
    pts, cur, i = [], None, 0
    while i < len(toks):
        c = toks[i]
        i += 1
        try:
            if c in {"M", "L"}:
                cur = (float(toks[i]), float(toks[i + 1]))
                i += 2
                pts.append(cur)
            elif c == "C":
                p1 = (float(toks[i]), float(toks[i + 1]))
                p2 = (float(toks[i + 2]), float(toks[i + 3]))
                p3 = (float(toks[i + 4]), float(toks[i + 5]))
                i += 6
                pts.extend(bezier_points(cur, p1, p2, p3, per_curve))
                cur = p3
            elif c == "Q":
                p1 = (float(toks[i]), float(toks[i + 1]))
                p2 = (float(toks[i + 2]), float(toks[i + 3]))
                i += 4
                for k in range(1, per_curve + 1):
                    t = k / per_curve
                    u = 1 - t
                    pts.append((u * u * cur[0] + 2 * u * t * p1[0] + t * t * p2[0],
                                u * u * cur[1] + 2 * u * t * p1[1] + t * t * p2[1]))
                cur = p2
            else:
                break
        except (IndexError, ValueError):
            break
    return pts


def place_labels(jobs, node_rects, foreign_ink=None, size=EDGE_LABEL_SIZE):
    """Nudge edge labels off each other, off the node boxes and off other edges.

    Two labels printed on top of each other are unreadable, and a label sitting
    on an unrelated stroke reads as that stroke's annotation. Candidate offsets
    are deterministic so the same graph always produces the same figure. A label
    is allowed to cross its *own* stroke: the white halo keeps it legible.
    """
    offsets = [(0, 0), (0, -15), (0, 16), (20, -4), (-20, -4), (0, -31), (0, 32),
               (42, -4), (-42, -4), (0, -47), (0, 48), (62, -4), (-62, -4)]
    placed, out, moved, unresolved = [], [], [], []
    foreign_ink = foreign_ink or {}
    for iid, text, (x, y, anchor) in jobs:
        w = text_width(text, size)
        h = size * 1.2
        others = [p for j, pts in foreign_ink.items() if j != iid for p in pts]

        def box(nx, ny):
            x0 = nx - w / 2 if anchor == "middle" else (nx if anchor == "start" else nx - w)
            return (x0, ny - h * 0.78, x0 + w, ny + h * 0.22)

        pick = None
        for dx, dy in offsets:
            r = box(x + dx, y + dy)
            if any(_rects_overlap(r, p) for p in placed):
                continue
            if any(_rects_overlap(r, (b[0], b[1], b[0] + b[2], b[1] + b[3])) for b in node_rects):
                continue
            if any(r[0] - 3 <= px <= r[2] + 3 and r[1] - 3 <= py <= r[3] + 3 for px, py in others):
                continue
            pick = (x + dx, y + dy, r)
            break
        if pick is None:
            pick = (x, y, box(x, y))
            unresolved.append(iid)
        elif (pick[0], pick[1]) != (x, y):
            moved.append(iid)
        placed.append(pick[2])
        out.append((iid, text, pick[0], pick[1], anchor))
    return out, moved, unresolved


def build_svg(graph):
    entities = graph["entities"]
    interactions = graph["interactions"]
    entity_map = {e["entity_id"]: e for e in entities}
    resolved_edges = [
        e for e in interactions
        if e.get("directionality") != "unresolved" and e.get("resolution_status", "resolved") == "resolved"
    ]
    drawn_ids = {e["interaction_id"] for e in resolved_edges}
    skipped_edges = [e["interaction_id"] for e in interactions if e["interaction_id"] not in drawn_ids]

    ranks, _ = compute_ranks(list(entity_map), resolved_edges)
    lanes, empty_compartments = ordered_lanes(graph, entities)
    lane_members = {k: [] for k in lanes}
    order_index = {eid: i for i, eid in enumerate(entity_map)}
    for e in entities:
        lane_members[e.get("compartment_id") or "not_specified"].append(e)
    for k in lane_members:
        lane_members[k].sort(key=lambda e: (ranks[e["entity_id"]], order_index[e["entity_id"]]))

    comp_labels = {c["compartment_id"]: c.get("label") or c["compartment_id"]
                   for c in (graph.get("compartments") or [])}

    max_rank = max(ranks.values(), default=0)
    back_lanes = set()
    for e in resolved_edges:
        a, b = e["subject_id"], e["object_id"]
        if (e.get("directionality") == "directed" and a in ranks and b in ranks
                and ranks[a] > ranks[b]
                and (entity_map[a].get("compartment_id") or "not_specified")
                == (entity_map[b].get("compartment_id") or "not_specified")):
            back_lanes.add(entity_map[a].get("compartment_id") or "not_specified")

    # ---- node geometry from measured text (no silent truncation)
    columns = max_rank + 1
    node_w = NODE_W
    if columns > 1:
        node_w = int(max(NODE_MIN_W, min(NODE_W, (TARGET_CANVAS_W - 2 * MARGIN - GAP_X * (columns - 1)) / columns)))
    geom, truncated = {}, []
    for e in entities:
        lines, cut = wrap_text(e["label"], node_w - 22, LABEL_SIZE)
        if cut:
            truncated.append(e["entity_id"])
        h = 28 + len(lines) * (LABEL_SIZE + 5) + 16
        geom[e["entity_id"]] = {"lines": lines, "w": node_w, "h": max(56, h)}

    title = graph.get("figure_title")
    top = MARGIN + (34 if title else 0)
    lane_x0 = MARGIN + 16
    lane_y, lane_h = {}, {}
    for lane in lanes:
        buckets = {}
        for e in lane_members[lane]:
            buckets.setdefault(ranks[e["entity_id"]], []).append(e)
        content = 0
        for r in sorted(buckets):
            content += max(geom[e["entity_id"]]["h"] for e in buckets[r]) + GAP_Y
        pad_top = LANE_PAD_TOP + (64 if lane in back_lanes else 0)
        lane_h[lane] = max(96 if lane == "not_specified" else 128, content + pad_top + 20)
        lane_y[lane] = top
        top += lane_h[lane] + 14
    diagram_h = top
    width = max(900, lane_x0 + columns * (node_w + GAP_X) - GAP_X + MARGIN + 24)

    positions = {}
    for lane in lanes:
        buckets = {}
        for e in lane_members[lane]:
            buckets.setdefault(ranks[e["entity_id"]], []).append(e)
        for r, bucket in buckets.items():
            pad_top = LANE_PAD_TOP + (64 if lane in back_lanes else 0)
            total = sum(geom[e["entity_id"]]["h"] for e in bucket) + GAP_Y * (len(bucket) - 1)
            y = lane_y[lane] + pad_top + max(0.0, (lane_h[lane] - pad_top - 16 - total) / 2)
            for e in bucket:
                x = lane_x0 + r * (node_w + GAP_X)
                positions[e["entity_id"]] = (x, y, geom[e["entity_id"]]["w"], geom[e["entity_id"]]["h"])
                y += geom[e["entity_id"]]["h"] + GAP_Y

    # ---- optional legend (drawn below the diagram, never over the nodes)
    legend = graph.get("legend")
    entries, legend_title = [], None
    if isinstance(legend, dict):
        entries = legend.get("entries") or []
        legend_title = legend.get("title")
    elif isinstance(legend, list):
        entries = legend
    legend_h = (40 + (24 if legend_title else 0) + len(entries) * 22) if entries else 0
    # Edge semantics key: only the classes actually drawn, never a fixed list.
    used_classes = [c for c in EDGE_CLASS_ORDER
                    if any(edge_class(e) == c for e in resolved_edges)]
    key_entries = used_classes if len(used_classes) >= 2 else []
    key_h = (36 + len(key_entries) * 22) if key_entries else 0
    key_y = diagram_h + (legend_h + 8 if legend_h else 4)
    if key_h:
        height = key_y + key_h + 6
    else:
        height = diagram_h + legend_h + (14 if legend_h else 0)

    root = Element(tag("svg"), {
        "width": str(width), "height": str(height),
        "viewBox": f"0 0 {width} {height}", "role": "img",
        "aria-label": "Evidence-backed biological pathway diagram",
    })
    t = SubElement(root, tag("title"))
    t.text = f"Pathway graph: {graph.get('case_id', '')}"
    d = SubElement(root, tag("desc"))
    d.text = ("Generated from a validated intermediate graph. "
              "Unresolved interactions are omitted and listed in the build report.")
    defs = SubElement(root, tag("defs"))
    arrow = SubElement(defs, tag("marker"), {
        "id": "arrowhead", "markerWidth": "10", "markerHeight": "8", "refX": "9", "refY": "4",
        "orient": "auto", "markerUnits": "strokeWidth"})
    SubElement(arrow, tag("path"), {"d": "M0,0 L9,4 L0,8 z", "fill": "#344054"})
    tee = SubElement(defs, tag("marker"), {
        "id": "tbar", "markerWidth": "10", "markerHeight": "12", "refX": "4", "refY": "6",
        "orient": "auto", "markerUnits": "strokeWidth"})
    SubElement(tee, tag("path"), {"d": "M4,1 L4,11", "stroke": "#344054", "stroke-width": "2.4", "fill": "none"})
    # open arrowhead: a modification points at its target without asserting
    # activation (SBGN draws modification arcs this way)
    open_arrow = SubElement(defs, tag("marker"), {
        "id": "openarrow", "markerWidth": "11", "markerHeight": "9", "refX": "9.5", "refY": "4.5",
        "orient": "auto", "markerUnits": "strokeWidth"})
    SubElement(open_arrow, tag("path"), {"d": "M1,1 L9.5,4.5 L1,8", "fill": "none",
                                         "stroke": "#344054", "stroke-width": "1.8",
                                         "stroke-linecap": "round", "stroke-linejoin": "round"})

    SubElement(root, tag("rect"), {"id": "background", "x": "0", "y": "0",
                                  "width": str(width), "height": str(height), "fill": "#ffffff"})
    if title:
        tx = SubElement(root, tag("text"), {"id": "figure-title", "x": str(MARGIN), "y": str(MARGIN + 4),
                                           "font-size": "18", "font-weight": "700",
                                           "font-family": font_stack_for(title), "fill": "#101828"})
        tx.text = title

    lanes_g = SubElement(root, tag("g"), {"id": "compartments"})
    for lane in lanes:
        y = lane_y[lane]
        unspecified = lane == "not_specified"
        label = comp_labels.get(lane) or ("Localization not specified" if unspecified else lane)
        band = {
            "id": safe_id("compartment", lane), "data-compartment-id": lane,
            "data-compartment-kind": "unspecified" if unspecified else "declared",
            "x": str(MARGIN), "y": str(y), "width": str(width - 2 * MARGIN),
            "height": str(lane_h[lane]), "rx": "14",
            "fill": "#fffbf2" if unspecified else "#f8fafc",
            "stroke": "#d0d5dd", "stroke-width": "1"}
        if unspecified:
            # a dashed band states "this is not a cellular address" instead of
            # pretending the entities sit below the nucleus
            band["stroke-dasharray"] = "8 5"
            label += " (not a cellular position)"
        SubElement(lanes_g, tag("rect"), band)
        # Right-aligned in the right-hand gutter: inter-lane connectors run in the
        # left columns, so a top-left band name would be crossed by every one of
        # them. The halo keeps the name readable if an arrow does pass nearby.
        lt = SubElement(lanes_g, tag("text"), {
            "id": safe_id("compartment-label", lane),
            "x": str(width - MARGIN - 12), "y": str(y + 24),
            "font-size": "15", "font-family": font_stack_for(label), "font-weight": "600",
            "fill": "#344054", "text-anchor": "end",
            "stroke": "#f8fafc", "stroke-width": "4", "paint-order": "stroke"})
        lt.text = label

    edge_g = SubElement(root, tag("g"), {
        "id": "interactions", "fill": "none", "stroke": "#344054", "stroke-width": "2.2",
        "stroke-linecap": "round", "stroke-linejoin": "round"})
    node_g = SubElement(root, tag("g"), {"id": "entities"})
    label_g = SubElement(root, tag("g"), {"id": "edge-labels"})

    loops, pair_seen, pair_total = {}, {}, {}
    all_rects = list(positions.values())
    rerouted, crossing, label_jobs, ink = [], [], [], {}
    fans_in, fans_out = {}, {}
    for edge in resolved_edges:
        fans_in.setdefault(edge["object_id"], []).append(edge["interaction_id"])
        fans_out.setdefault(edge["subject_id"], []).append(edge["interaction_id"])
    lateral = {}
    for group, k in ((fans_out, "s"), (fans_in, "t")):
        for _owner, ids in group.items():
            n = len(ids)
            for i, iid in enumerate(sorted(ids)):
                lateral.setdefault(iid, {"s": 0.0, "t": 0.0})[k] = (i - (n - 1) / 2.0) * 17.0
    for edge in resolved_edges:
        key = frozenset((edge["subject_id"], edge["object_id"]))
        pair_total[key] = pair_total.get(key, 0) + 1
    for edge in resolved_edges:
        sid, tid = edge["subject_id"], edge["object_id"]
        if sid not in positions or tid not in positions:
            continue
        if sid == tid:
            loops[sid] = loops.get(sid, 0) + 1
        pair = frozenset((sid, tid))
        pidx = pair_seen.get(pair, 0)
        pair_seen[pair] = pidx + 1
        feedback = (ranks.get(sid, 0) > ranks.get(tid, 0)
                    and (entity_map[sid].get("compartment_id") or "not_specified")
                    == (entity_map[tid].get("compartment_id") or "not_specified"))
        lat = lateral.get(edge["interaction_id"], {})
        use_lat = pair_total.get(pair, 1) == 1
        path_d, lab_pos, _start, _end, route = edge_path(
            positions[sid], positions[tid], loops.get(sid, 1) - 1,
            parallel=pidx, parallel_count=pair_total.get(pair, 1),
            back_bow=92.0 if feedback else 0.0, obstacles=all_rects,
            src_lateral=lat.get("s", 0.0) if use_lat else 0.0,
            tgt_lateral=lat.get("t", 0.0) if use_lat else 0.0)
        if route == "rerouted":
            rerouted.append(edge["interaction_id"])
        elif route == "crossing":
            crossing.append(edge["interaction_id"])
        attrs = {
            "id": safe_id("edge", edge["interaction_id"]),
            "data-interaction-id": edge["interaction_id"],
            "data-source-id": sid, "data-target-id": tid,
            "data-relation-type": edge["relation_type"],
            "data-edge-class": edge_class(edge),
            "d": path_d,
        }
        marker, dash = edge_visual(edge)
        if marker:
            attrs["marker-end"] = f"url(#{marker})"
        if dash:
            attrs["stroke-dasharray"] = dash
        SubElement(edge_g, tag("path"), attrs)

        lab = edge.get("label") or RELATION_LABEL.get(edge.get("relation_type"), "")
        ink[edge["interaction_id"]] = path_points_dense(path_d)
        if lab:
            label_jobs.append((edge["interaction_id"], lab, lab_pos))

    drawn_labels, moved_labels, unresolved_labels = place_labels(label_jobs, all_rects, ink)
    for iid, text, lx, ly, text_anchor in drawn_labels:
        lt = SubElement(label_g, tag("text"), {
            "id": safe_id("edge-label", iid),
            "x": f"{lx:.1f}", "y": f"{ly:.1f}", "fill": "#475467",
            "stroke": "#ffffff", "stroke-width": "3.4", "paint-order": "stroke",
            "font-size": str(EDGE_LABEL_SIZE), "font-family": font_stack_for(text),
            "text-anchor": text_anchor})
        lt.text = text

    for ent in entities:
        x, y, w, h = positions[ent["entity_id"]]
        eid = ent["entity_id"]
        status = ent.get("resolution_status", "resolved")
        style = ent.get("style") or {}
        # With a colour legend in the figure, an unstyled node must be neutral:
        # a blue-tinted default would read as a third encoding that the legend
        # never explains (the classic "legend contradicts the picture").
        legend_mode = bool(entries)
        fill = style.get("fill") or ("#f2f4f7" if legend_mode else "#eef4ff")
        stroke = style.get("stroke") or ("#b54708" if status != "resolved"
                                         else ("#98a2b3" if legend_mode else "#6172f3"))
        ink = text_on(fill) if (style.get("fill")) else "#1d2939"
        ink_soft = "#e4e7ec" if ink == "#ffffff" else "#475467"
        group = SubElement(node_g, tag("g"), {
            "id": safe_id("entity", eid), "data-entity-id": eid,
            "data-entity-type": ent.get("entity_type", ""),
            "data-resolution-status": status})
        rect_attrs = {"x": str(x), "y": str(y), "width": str(w), "height": str(h),
                      "rx": "10", "fill": fill, "stroke": stroke, "stroke-width": "1.5"}
        if status != "resolved":
            rect_attrs["stroke-dasharray"] = "6 4"
        SubElement(group, tag("rect"), rect_attrs)
        lines = geom[eid]["lines"]
        base = y + 20 + LABEL_SIZE
        for i, ln in enumerate(lines):
            lt = SubElement(group, tag("text"), {
                "x": f"{x + w / 2:.1f}", "y": f"{base + i * (LABEL_SIZE + 5):.1f}",
                "font-size": str(LABEL_SIZE), "font-family": font_stack_for(ln), "font-weight": "600",
                "fill": ink, "text-anchor": "middle"})
            lt.text = ln
        st = SubElement(group, tag("text"), {
            "x": f"{x + w / 2:.1f}", "y": f"{base + len(lines) * (LABEL_SIZE + 5) - 3:.1f}",
            "font-size": str(TYPE_SIZE), "font-family": font_stack_for(str(ent.get("entity_type", ""))),
            "fill": ink_soft, "text-anchor": "middle"})
        st.text = ent.get("entity_type", "")

    if entries:
        lx, ly = MARGIN, diagram_h + 4
        box_w = max([text_width(str(e.get("label", "")), 12) + 74 for e in entries] + [240])
        SubElement(root, tag("rect"), {"id": "legend-box", "x": str(lx), "y": str(ly),
                                       "width": f"{box_w:.0f}", "height": str(legend_h - 10),
                                       "rx": "10", "fill": "#ffffff", "stroke": "#d0d5dd"})
        cur = ly + 24
        if legend_title:
            tt = SubElement(root, tag("text"), {"id": "legend-title", "x": str(lx + 16), "y": str(cur),
                                                "font-size": "12", "font-weight": "700",
                                                "font-family": font_stack_for(str(legend_title)),
                                                "fill": "#344054"})
            tt.text = legend_title
            cur += 22
        for i, entry in enumerate(entries):
            key = SubElement(root, tag("g"), {"id": safe_id("legend-item", i), "data-legend-index": str(i)})
            sw_attrs = {"x": str(lx + 16), "y": str(cur - 11), "width": "16", "height": "12",
                        "rx": "3", "fill": entry.get("fill") or "none",
                        "stroke": entry.get("stroke") or "#6172f3", "stroke-width": "1.5"}
            if entry.get("dashed"):
                sw_attrs["stroke-dasharray"] = "5 3"
            SubElement(key, tag("rect"), sw_attrs)
            et = SubElement(key, tag("text"), {"x": str(lx + 40), "y": str(cur),
                                               "font-size": "12",
                                               "font-family": font_stack_for(str(entry.get("label", ""))),
                                               "fill": "#344054"})
            et.text = str(entry.get("label", ""))
            cur += 22

    if key_entries:
        lx = MARGIN
        kbox_w = max([text_width(EDGE_CLASS_KEY[c][0], 12) + 92 for c in key_entries] + [260])
        SubElement(root, tag("rect"), {"id": "edge-key-box", "x": str(lx), "y": str(key_y),
                                       "width": f"{kbox_w:.0f}", "height": str(key_h - 4),
                                       "rx": "10", "fill": "#ffffff", "stroke": "#d0d5dd"})
        kt = SubElement(root, tag("text"), {"id": "edge-key-title", "x": str(lx + 16),
                                            "y": str(key_y + 22), "font-size": "12", "font-weight": "700",
                                            "font-family": font_stack_for("Edge semantics"),
                                            "fill": "#344054"})
        kt.text = "Edge semantics"
        cur = key_y + 22
        for i, cls in enumerate(key_entries):
            label, dash, marker = EDGE_CLASS_KEY[cls]
            cur += 22
            gk = SubElement(root, tag("g"), {"id": safe_id("edge-key", cls),
                                             "data-edge-class": cls})
            line = {"x1": str(lx + 16), "y1": str(cur - 4), "x2": str(lx + 52), "y2": str(cur - 4),
                    "stroke": "#344054", "stroke-width": "2.2", "fill": "none"}
            if dash:
                line["stroke-dasharray"] = dash
            if marker:
                line["marker-end"] = f"url(#{marker})"
            SubElement(gk, tag("line"), line)
            st = SubElement(gk, tag("text"), {"x": str(lx + 64), "y": str(cur), "font-size": "12",
                                              "font-family": font_stack_for(label), "fill": "#344054"})
            st.text = label

    entity_fills = sorted({(e.get("style") or {}).get("fill") for e in entities if (e.get("style") or {}).get("fill")})
    report = {
        "case_id": graph.get("case_id"),
        "drawn_entity_ids": list(entity_map),
        "drawn_interaction_ids": [e["interaction_id"] for e in resolved_edges],
        "omitted_unresolved_interaction_ids": skipped_edges,
        "unresolved_entity_ids": [e["entity_id"] for e in entities
                                  if e.get("resolution_status", "resolved") != "resolved"],
        "truncated_label_ids": truncated,
        "lane_order": lanes,
        "omitted_empty_compartments": empty_compartments,
        "unlocalized_entities": [e["entity_id"] for e in entities
                                 if not (e.get("compartment_id") or "").strip()
                                 or e.get("compartment_id") == "not_specified"],
        "rerouted_to_avoid_nodes": rerouted,
        "still_crossing_nodes": crossing,
        "edge_labels_moved": moved_labels,
        "edge_label_collisions_unresolved": unresolved_labels,
        "edge_classes": used_classes,
        "edge_key_drawn": bool(key_entries),
        "legend_entries": len(entries),
        "entity_fill_colors": entity_fills,
        "canvas": {"width": width, "height": height, "node_width": node_w, "columns": columns},
        "print_density": {
            "natural_size_inch": [round(width / 96, 2), round(height / 96, 2)],
            "font_pt_at_180mm": round(LABEL_SIZE * (180 / 25.4 * 72) / width, 2),
            "threshold_pt": 5.0,
            "below_threshold": LABEL_SIZE * (180 / 25.4 * 72) / width < 5.0,
        },
        "layout": "deterministic layered SCC condensation; declared compartment lanes",
        "note": "SVG generation does not independently establish biological truth.",
    }
    return root, report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("graph", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--report", type=Path)
    a = ap.parse_args()
    try:
        graph = json.loads(a.graph.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"ERROR: cannot read graph: {exc}", file=sys.stderr)
        return 2
    errors, warnings = validate_graph(graph)
    for w in warnings:
        print("WARNING:", w)
    if errors:
        for e in errors:
            print("ERROR:", e)
        print("Refusing to render an invalid graph.", file=sys.stderr)
        return 1
    root, report = build_svg(graph)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    ElementTree(root).write(a.out, encoding="utf-8", xml_declaration=True)
    if a.report:
        a.report.parent.mkdir(parents=True, exist_ok=True)
        a.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if report["truncated_label_ids"]:
        print("WARNING: label overflow recorded for:", ", ".join(report["truncated_label_ids"]))
    if report["print_density"]["below_threshold"]:
        print(f"WARNING: labels would print at {report['print_density']['font_pt_at_180mm']} pt "
              f"at 180 mm width (below 5 pt). Split into panels, shorten labels, "
              f"or state the intended print width in result.json.")
    print(f"SVG written: {a.out}")
    print(f"Entities: {len(report['drawn_entity_ids'])}; interactions drawn: "
          f"{len(report['drawn_interaction_ids'])}; unresolved omitted: "
          f"{len(report['omitted_unresolved_interaction_ids'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
