#!/usr/bin/env python3
"""Prove the two bare boards, THT and SMT, are what they were meant to be.

scripts/make_boards.py builds boards/tht and boards/smt with KiCad's own
Python; this reads the .kicad_pcb text it wrote, on the host, without
pcbnew, so the check does not lean on the code that made the board.  It
asserts the geometry itself: the outline corner by corner with its arcs,
the Pi socket's pads 1, 2 and 39 where the Pi's pins are (a flipped
footprint can mirror pad 2 to the wrong side of pad 1 and still look right
from above), the plugs' twelve pads each on the Pmod pad field, the two
holes on the Pi's MT4 and MT3, nothing else on the board, every socket and
hole pad 0.5 mm in from the edge with its courtyard inside it, the
committed board equal to a fresh one, and the project's design rules
equal to the upstream project's.

Run: scripts/kicad10.sh boards-verify
 or: uv run --no-project python scripts/check_boards.py tmp/boards
"""

from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: Tab frame: x' along the header, y' up from the plug edge; KiCad's y runs
#: down.  Pin 1 of the Pi's header is at (57.28, 27.04).
FX, FY = 78.6, 73.1
TOL = 0.01

#: Each board's outline, counter-clockwise, (x', y', corner radius); its
#: socket and plug, (library id, layer); its one line of silk.
EXPECT = {
    "tht": dict(outline=[(-19.35, 0, 2), (65.65, 0, 2), (65.65, 29.5, 2), (0.65, 29.5, 2),
                         (0.65, 22.0, 1), (-19.35, 22.0, 2)],
                socket=("Connector_PinSocket_2.54mm:PinSocket_2x20_P2.54mm_Vertical", "B.Cu"),
                plug=("TinyTapeout:PinHeader_2x06_P2.54mm_PMODPeriph2B_UNDER", "F.Cu"),
                silk="Raspmod THT v0"),
    "smt": dict(outline=[(-19.35, 0, 2), (65.65, 0, 2), (65.65, 31.3, 2), (7.15, 31.3, 1),
                         (7.15, 29.0, 1), (0.65, 29.0, 2), (0.65, 22.0, 1), (-19.35, 22.0, 2)],
                socket=("RaspmodDirect:PinSocket_2x20_P2.54mm_SMD_CS25582_Under", "F.Cu"),
                plug=("RaspmodDirect:PinHeader_2x06_P2.54mm_PMODPeriph2B_TopRA_Mirror", "F.Cu"),
                silk="Raspmod SMT v0"),
}
#: The Pi's pins 1, 2 and 39, where the socket's pads of those numbers sit.
SOCKET_PADS = {"1": (57.28, 27.04), "2": (57.28, 24.50), "39": (9.02, 27.04)}
#: The plug pad fields, one per plug: six columns 2.54 apart by the rows
#: 2.86 and 5.40, the Pmod pitch from a Tiny Tapeout demoboard's hosts.
PLUG_FIELDS = {
    ref: {(round(x0 + 2.54 * i, 2), y) for i in range(6) for y in (2.86, 5.40)}
    for ref, x0 in (("J2", 1.44), ("J3", 24.30), ("J4", 47.16))
}
HOLES = {"H1": (4.15, 25.81), "H2": (62.15, 25.81)}
HOLE = "RaspmodDirect:MountingHole_2.75mm_M2.5_Land6.2"
HOLE_DRILL = 2.75
#: Copper this far in from the edge; the plugs' pads are exempt, they sit
#: at the plug edge by design, and so are their courtyards.
EDGE_CLEARANCE = 0.5
CLEARED = ("J1", "H1", "H2")
COPPER = re.compile(r'^[FB]\.Cu$|^In\d+\.Cu$|^\*\.Cu$')


# ---------------------------------------------------------------------------
# the s-expressions
# ---------------------------------------------------------------------------

_TOKEN = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))')


def parse(text: str) -> list:
    """A .kicad_pcb as nested lists; quoted strings unescaped, atoms as text."""
    stack: list[list] = [[]]
    pos = 0
    while True:
        m = _TOKEN.match(text, pos)
        if not m:
            break
        pos = m.end()
        if m.group(1):
            stack.append([])
        elif m.group(2):
            done = stack.pop()
            stack[-1].append(done)
        elif m.group(3) is not None:
            stack[-1].append(re.sub(r'\\(.)', r'\1', m.group(3)))
        else:
            stack[-1].append(m.group(4))
    if text[pos:].strip() or len(stack) != 1:
        raise SystemExit("the board file does not parse")
    return stack[0][0]


def children(node: list, head: str) -> list[list]:
    return [c for c in node if isinstance(c, list) and c and c[0] == head]


def child(node: list, head: str) -> list | None:
    found = children(node, head)
    return found[0] if found else None


def nums(node: list | None) -> list[float]:
    return [float(v) for v in node[1:]] if node else []


def layer(node: list) -> str:
    return child(node, "layer")[1]


def tab(kx: float, ky: float) -> tuple[float, float]:
    """KiCad millimetres to the tab frame."""
    return kx - FX, FY - ky


def close(a, b) -> bool:
    return math.dist(a, b) <= TOL


# ---------------------------------------------------------------------------
# footprints: KiCad keeps a footprint's pads and graphics in its own frame,
# already mirrored if it was flipped; the board position is the footprint's
# origin plus that point turned by the footprint's angle (KiCad's angles
# run anticlockwise on screen, with y down).
# ---------------------------------------------------------------------------

class Footprint:
    def __init__(self, node: list):
        self.node = node
        self.lib = node[1]
        self.layer = layer(node)
        at = nums(child(node, "at"))
        self.x, self.y = at[0], at[1]
        self.angle = at[2] if len(at) > 2 else 0.0
        self.ref = next(p[2] for p in children(node, "property") if p[1] == "Reference")

    def place(self, lx: float, ly: float) -> tuple[float, float]:
        """A point in the footprint's frame to the tab frame."""
        a = math.radians(self.angle)
        kx = self.x + lx * math.cos(a) + ly * math.sin(a)
        ky = self.y - lx * math.sin(a) + ly * math.cos(a)
        return tab(kx, ky)

    def pads(self) -> list[list]:
        return children(self.node, "pad")

    def pad_centre(self, pad: list) -> tuple[float, float]:
        return self.place(*nums(child(pad, "at"))[:2])

    def courtyard(self) -> list[list]:
        return [g for g in self.node if isinstance(g, list) and g
                and g[0].startswith("fp_") and child(g, "layer")
                and layer(g).endswith(".CrtYd")]


def footprints(board: list) -> dict[str, Footprint]:
    out = {}
    for node in children(board, "footprint"):
        fp = Footprint(node)
        if fp.ref in out:
            raise SystemExit(f"two footprints are {fp.ref}")
        out[fp.ref] = fp
    return out


# ---------------------------------------------------------------------------
# outline geometry
# ---------------------------------------------------------------------------

def circle_through(a, b, c) -> tuple[tuple[float, float], float]:
    (ax, ay), (bx, by), (cx, cy) = a, b, c
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        raise SystemExit(f"arc {a} {b} {c} is straight")
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay)
          + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx)
          + (cx * cx + cy * cy) * (bx - ax)) / d
    return (ux, uy), math.dist((ux, uy), a)


def arc_points(start, mid, end, step=math.radians(1)) -> list[tuple[float, float]]:
    """An arc from start through mid to end, as points a degree apart."""
    c, r = circle_through(start, mid, end)
    a0, am, a1 = (math.atan2(p[1] - c[1], p[0] - c[0]) for p in (start, mid, end))
    sweep = (a1 - a0) % math.tau
    if (am - a0) % math.tau > sweep:          # mid not on the anticlockwise way
        sweep -= math.tau
    n = max(2, math.ceil(abs(sweep) / step))
    return [(c[0] + r * math.cos(a0 + sweep * i / n), c[1] + r * math.sin(a0 + sweep * i / n))
            for i in range(n + 1)]


def edges(board: list) -> tuple[list, list]:
    """The Edge.Cuts lines and arcs, tab frame: [(start, end)], [(start, mid, end)]."""
    lines, arcs = [], []
    for node in board:
        if not (isinstance(node, list) and node and node[0].startswith("gr_")
                and child(node, "layer") and layer(node) == "Edge.Cuts"):
            continue
        pts = {k: tab(*nums(child(node, k))) for k in ("start", "mid", "end") if child(node, k)}
        if node[0] == "gr_line":
            lines.append((pts["start"], pts["end"]))
        elif node[0] == "gr_arc":
            arcs.append((pts["start"], pts["mid"], pts["end"]))
        else:
            raise SystemExit(f"Edge.Cuts has a {node[0]}")
    return lines, arcs


def outline_chain(board: list) -> list[tuple[float, float]]:
    """The Edge.Cuts pieces joined end to end into one closed polyline."""
    lines, arcs = edges(board)
    pieces = [[a, b] for a, b in lines] + [arc_points(*a) for a in arcs]
    chain = pieces.pop(0)
    while pieces:
        for i, p in enumerate(pieces):
            if close(p[0], chain[-1]):
                chain += p[1:]
            elif close(p[-1], chain[-1]):
                chain += p[-2::-1]
            else:
                continue
            pieces.pop(i)
            break
        else:
            raise SystemExit(f"the edge breaks off at {chain[-1]}")
    if not close(chain[0], chain[-1]):
        raise SystemExit("the edge does not close")
    return chain[:-1]


def inside(poly, p) -> bool:
    x, y = p
    hit = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            hit = not hit
    return hit


def point_segment(p, a, b) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy or 1)))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def _crosses(a, b, c, d) -> bool:
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def segment_distance(a, b, c, d) -> float:
    if _crosses(a, b, c, d):
        return 0.0
    return min(point_segment(a, c, d), point_segment(b, c, d),
               point_segment(c, a, b), point_segment(d, a, b))


def edge_distance(chain, a, b=None) -> float:
    """Closest approach of a point, or the segment ab, to the edge."""
    b = a if b is None else b
    return min(segment_distance(a, b, p, q) for p, q in zip(chain, chain[1:] + chain[:1]))

