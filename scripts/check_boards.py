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
hole pad 0.5 mm in from the edge, the socket's body on the board and every
courtyard within the board's extent, the title block, the stack and the
silk line, the committed board and project byte for byte equal to fresh
ones, the project's design rules equal to the upstream project's, and
KiCad's DRC report free of errors.  With --images, the side-on render
shows the plugs under the THT board and on top of the SMT one.

Run: scripts/kicad10.sh boards-verify
 or: uv run --no-project python scripts/check_boards.py tmp/boards
     (after scripts/kicad10.sh boards-check, which writes the DRC reports)
 or: uv run --no-project --with pillow python scripts/check_boards.py tmp/boards --images
     (after scripts/kicad10.sh boards-images too)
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
#: The socket's body, its Fab outline on the side it is on (under the
#: board on both), must be on the board, at any margin; the holes have no
#: body but their land, which is their courtyard.
BODY_LAYER = {"J1": "B.Fab"}
#: A courtyard need only be inside the board's extent, not its outline:
#: the SMT socket's courtyard overhangs the notch, which is air, by 0.55.
#: On SMT the socket body ends at x' 7.25 against the notch wall at 7.15;
#: a footprint whose body grows into the notch must fail here.
NOTCH_WALL = {"smt": 7.15}
#: Two courtyard facts that are accepted and inherent, not regressions:
#: H1's and H2's 6.2 mm lands (their courtyards) come 0.40 from the tab's
#: side edges on both boards, the HAT's holes being 3.5 from the Pi's
#: edge; and on SMT H1's land comes 0.09 from the notch floor at y' 29.0.
#: The title block both boards carry, beside their own title.
TITLE_BLOCK = {"rev": "v0", "date": "2026-12-19", "company": "mithro/tinytapeout-demoboard-to-raspi"}
THICKNESS = 1.6
#: The silk line's height and its centre, tab frame.
SILK_SIZE, SILK_AT = 1.5, (30.0, 15.0)
#: Where scripts/kicad10.sh boards-check and boards-images write.
DRC_REPORT = "tmp/drc-{key}.txt"
#: The severities kicad-cli writes after a violation.
DRC_SEVERITIES = ("error", "warning", "info", "exclusion", "ignore")
SIDE_RENDER = "images/raspmod-{key}-side.png"
#: Which side of the board the plugs are on, as the side-on render shows it.
PLUGS_UNDER = {"tht": True, "smt": False}
#: Stretches of x' where the side-on view sees a plug's body and not the
#: socket's: J2's body (x' 0.17 up) before the socket's (7.75 up), and
#: J4's (to 61.13) past the socket's (to 58.55), 0.3 in from each end.
PLUG_ONLY = ((0.47, 7.45), (58.85, 60.83))
#: A plug's or socket's plastic in the render: every channel darker than
#: this; the gold pins, even shaded, and the background are brighter.
PLASTIC = 50
#: How tall a plug's body must show, mm; a 2x6 right-angle header's is 5.08.
PLUG_BODY = 4.0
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

    def drawing(self, match) -> list[list]:
        """The footprint's lines and circles on the layers match accepts."""
        return [g for g in self.node if isinstance(g, list) and g
                and g[0] in ("fp_line", "fp_circle", "fp_rect", "fp_poly", "fp_arc")
                and child(g, "layer") and match(layer(g))]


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


# ---------------------------------------------------------------------------
# the tests
# ---------------------------------------------------------------------------

def test_outline(board, key):
    """Each corner's arc tangent to its two sides, at its radius, the right
    way round, and a straight line between consecutive corners' arcs."""
    want = EXPECT[key]["outline"]
    lines, arcs = edges(board)
    n = len(want)
    if len(lines) != n or len(arcs) != n:
        raise SystemExit(f"{key}: Edge.Cuts has {len(lines)} lines and {len(arcs)} arcs, not {n} and {n}")
    tangents = []
    for i, (vx, vy, r) in enumerate(want):
        v = (vx, vy)
        ends = []
        for j in (i - 1, (i + 1) % n):
            q = want[j][:2]
            length = math.dist(v, q)
            ends.append((vx + r * (q[0] - vx) / length, vy + r * (q[1] - vy) / length))
        tangents.append(ends)
    chamfered = [p for t1, t2 in tangents for p in (t1, t2)]
    for i, (vx, vy, r) in enumerate(want):
        t1, t2 = tangents[i]
        arc = next((a for a in arcs if (close(a[0], t1) and close(a[2], t2))
                    or (close(a[0], t2) and close(a[2], t1))), None)
        if arc is None:
            raise SystemExit(f"{key}: no arc from {t1} to {t2} at corner ({vx}, {vy})")
        c, radius = circle_through(*arc)
        if abs(radius - r) > TOL:
            raise SystemExit(f"{key}: corner ({vx}, {vy}) has radius {radius:.3f}, not {r}")
        for t, side_end in ((t1, want[i - 1][:2]), (t2, want[(i + 1) % n][:2])):
            dx, dy = side_end[0] - vx, side_end[1] - vy
            along = ((c[0] - t[0]) * dx + (c[1] - t[1]) * dy) / math.hypot(dx, dy)
            if abs(along) > TOL:
                raise SystemExit(f"{key}: the arc at ({vx}, {vy}) is not tangent to the side to {side_end}")
        (px, py), (nx, ny) = want[i - 1][:2], want[(i + 1) % n][:2]
        convex = (vx - px) * (ny - vy) - (vy - py) * (nx - vx) > 0
        out = not inside(chamfered, arc[1])
        if out != convex:
            raise SystemExit(f"{key}: the arc at ({vx}, {vy}) bends the wrong way "
                             f"(mid-point {arc[1][0]:.3f}, {arc[1][1]:.3f})")
        a, b = t2, tangents[(i + 1) % n][0]
        if not any((close(p, a) and close(q, b)) or (close(p, b) and close(q, a)) for p, q in lines):
            raise SystemExit(f"{key}: no edge line from {a} to {b}")


def _k(p):
    return (round(p[0], 2), round(p[1], 2))


def test_socket(board, key):
    lib, side = EXPECT[key]["socket"]
    fp = footprints(board).get("J1")
    if fp is None or fp.lib != lib or fp.layer != side:
        raise SystemExit(f"{key}: J1 is {fp and (fp.lib, fp.layer)}, not {(lib, side)}")
    for number, want in SOCKET_PADS.items():
        holes = [fp.pad_centre(p) for p in fp.pads() if p[1] == number and p[2] == "thru_hole"]
        if len(holes) != 1 or not close(holes[0], want):
            raise SystemExit(f"{key}: J1 pad {number} is at {holes}, not {want}")


def test_plugs(board, key):
    lib, side = EXPECT[key]["plug"]
    fps = footprints(board)
    for ref, field in PLUG_FIELDS.items():
        fp = fps.get(ref)
        if fp is None or fp.lib != lib or fp.layer != side:
            raise SystemExit(f"{key}: {ref} is {fp and (fp.lib, fp.layer)}, not {(lib, side)}")
        # A model the image cannot resolve renders as bare pads.
        models = [m[1] for m in children(fp.node, "model")]
        if not models or not all(m.startswith("${KICAD10_3DMODEL_DIR}/") and m.endswith(".step")
                                 for m in models):
            raise SystemExit(f"{key}: {ref}'s 3D model is {models}, not a KiCad 10 STEP")
        got = sorted(fp.pad_centre(p) for p in fp.pads())
        want = sorted(field)
        if len(got) != 12 or not all(close(g, w) for g, w in zip(got, want)):
            raise SystemExit(f"{key}: {ref}'s pads are at {[_k(g) for g in got]}, not {want}")
        # Numbered as the README says: pad 1 at the field's far end on the
        # row away from the plug edge, pad 7 beside it on the nearer row.
        # A plug turned half round or with its rows swapped has the same
        # twelve positions.
        x1 = max(x for x, _ in field)
        for number, y in (("1", max(y for _, y in field)), ("7", min(y for _, y in field))):
            at = [fp.pad_centre(p) for p in fp.pads() if p[1] == number]
            if len(at) != 1 or not close(at[0], (x1, y)):
                raise SystemExit(f"{key}: {ref} pad {number} is at {[_k(a) for a in at]}, not {(x1, y)}")


def test_holes(board, key):
    fps = footprints(board)
    for ref, want in HOLES.items():
        fp = fps.get(ref)
        if fp is None or fp.lib != HOLE:
            raise SystemExit(f"{key}: {ref} is {fp and fp.lib}, not {HOLE}")
        pads = fp.pads()
        drills = [nums(child(p, "drill"))[0] for p in pads]
        if len(pads) != 1 or not close(fp.pad_centre(pads[0]), want) or drills != [HOLE_DRILL]:
            raise SystemExit(f"{key}: {ref}'s hole is {[fp.pad_centre(p) for p in pads]} "
                             f"drill {drills}, not {want} drill {HOLE_DRILL}")


def test_nothing_else(board, key):
    refs = set(footprints(board))
    if refs != {"J1", "J2", "J3", "J4", "H1", "H2"}:
        raise SystemExit(f"{key}: the footprints are {sorted(refs)}")
    for head in ("segment", "arc", "via", "zone"):
        if children(board, head):
            raise SystemExit(f"{key}: the board has {len(children(board, head))} {head}(s)")
    for node in board:
        if isinstance(node, list) and node and node[0].startswith("gr_") and child(node, "layer") \
                and COPPER.match(layer(node)):
            raise SystemExit(f"{key}: a {node[0]} on {layer(node)}")
    texts = children(board, "gr_text")
    if len(texts) != 1 or texts[0][1] != EXPECT[key]["silk"] or layer(texts[0]) != "F.SilkS":
        raise SystemExit(f"{key}: the board's text is {[(t[1], layer(t)) for t in texts]}, "
                         f"not one {EXPECT[key]['silk']!r} on F.SilkS")


def pad_outline(fp: Footprint, pad: list):
    """A pad's copper as segments of a centre line plus a half width: a
    circle or a stadium is its spine and radius, a rectangle its four sides
    and nothing more."""
    at = nums(child(pad, "at"))
    cx, cy = at[:2]
    # A pad's own angle in the file is its angle on the board, footprint's
    # included; in the footprint's frame that is the difference.
    turn = math.radians((at[2] if len(at) > 2 else 0.0) - fp.angle)
    w, h = nums(child(pad, "size"))
    shape = pad[3]

    def local(dx, dy):
        return fp.place(cx + dx * math.cos(turn) + dy * math.sin(turn),
                        cy - dx * math.sin(turn) + dy * math.cos(turn))
    if shape in ("circle", "oval"):
        half = (abs(w - h)) / 2
        spine = (local(-half, 0), local(half, 0)) if w >= h else (local(0, -half), local(0, half))
        return [spine], min(w, h) / 2
    if shape in ("rect", "roundrect"):
        pts = [local(sx * w / 2, sy * h / 2) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        return list(zip(pts, pts[1:] + pts[:1])), 0.0
    raise SystemExit(f"{fp.ref} pad {pad[1]} is a {shape}, which this does not measure")


def drawing_points(fp: Footprint, match, step=0.05):
    """Points along a footprint's drawing on some layers, tab frame, every
    0.05 or so."""
    for g in fp.drawing(match):
        if g[0] == "fp_line":
            a, b = (nums(child(g, k)) for k in ("start", "end"))
            n = max(1, math.ceil(math.dist(a, b) / step))
            for i in range(n + 1):
                yield fp.place(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)
        elif g[0] == "fp_circle":
            c, e = nums(child(g, "center")), nums(child(g, "end"))
            r = math.dist(c, e)
            n = max(8, math.ceil(math.tau * r / step))
            for i in range(n):
                yield fp.place(c[0] + r * math.cos(math.tau * i / n), c[1] + r * math.sin(math.tau * i / n))
        else:
            raise SystemExit(f"{fp.ref} has a {g[0]} on {layer(g)}, which this does not measure")


#: The closest a cleared pad comes to the edge, for the summary line.
closest: dict[str, float] = {}


def test_edge_clearance(board, key):
    chain = outline_chain(board)
    fps = footprints(board)
    xs, ys = zip(*(v[:2] for v in EXPECT[key]["outline"]))
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    best = math.inf
    for ref in CLEARED:
        fp = fps[ref]
        for pad in fp.pads():
            segments, radius = pad_outline(fp, pad)
            if not inside(chain, fp.pad_centre(pad)):
                raise SystemExit(f"{key}: {ref} pad {pad[1]} is off the board")
            gap = min(edge_distance(chain, a, b) for a, b in segments) - radius
            best = min(best, gap)
            if gap < EDGE_CLEARANCE - 0.001:
                raise SystemExit(f"{key}: {ref} pad {pad[1]} at {_k(fp.pad_centre(pad))} "
                                 f"is {gap:.3f} from the edge, under {EDGE_CLEARANCE}")
        points = list(drawing_points(fp, lambda name: name.endswith(".CrtYd")))
        if not points:
            raise SystemExit(f"{key}: {ref} has no courtyard")
        for p in points:
            if not (x0 <= p[0] <= x1 and y0 <= p[1] <= y1):
                raise SystemExit(f"{key}: {ref}'s courtyard at {_k(p)} is outside the board's extent")
        if ref in BODY_LAYER:
            body = list(drawing_points(fp, lambda name: name == BODY_LAYER[ref]))
            if not body:
                raise SystemExit(f"{key}: {ref} has no body on {BODY_LAYER[ref]}")
            for p in body:
                if not inside(chain, p):
                    raise SystemExit(f"{key}: {ref}'s body at {_k(p)} is off the board")
            # The body may not grow past the notch wall, which clears the PoE header.
            if key in NOTCH_WALL and min(x for x, _ in body) < NOTCH_WALL[key] - 0.001:
                raise SystemExit(f"{key}: {ref}'s body reaches x' {min(x for x, _ in body):.2f}, "
                                 f"into the notch at {NOTCH_WALL[key]}")
    closest[key] = best


def test_header(board, key):
    """The title block, a 1.6 two-layer stack, and the one silk line's size
    and place: what a fab and a reader see first."""
    tb = child(board, "title_block")
    want = dict(TITLE_BLOCK, title=EXPECT[key]["silk"])
    got = {k: (child(tb, k) or [None, None])[1] for k in want} if tb else {}
    if got != want:
        raise SystemExit(f"{key}: the title block is {got}, not {want}")
    thickness = nums(child(child(board, "general") or [], "thickness"))
    if thickness != [THICKNESS]:
        raise SystemExit(f"{key}: the board is {thickness} thick, not {THICKNESS}")
    copper = [entry[1] for entry in child(board, "layers")[1:] if COPPER.match(entry[1])]
    if copper != ["F.Cu", "B.Cu"]:
        raise SystemExit(f"{key}: the copper layers are {copper}, not F.Cu and B.Cu")
    text = children(board, "gr_text")[0]
    size = nums(child(child(child(text, "effects"), "font"), "size"))
    centre = tab(*nums(child(text, "at"))[:2])
    if size != [SILK_SIZE, SILK_SIZE] or not close(centre, SILK_AT):
        raise SystemExit(f"{key}: the silk text is {size} at {_k(centre)}, "
                         f"not {SILK_SIZE} at {SILK_AT}")


def test_regenerated(board_dir: Path, regen_dir: Path, key: str):
    """The committed board, project and library table are, byte for
    byte, what the generator writes now: its uuids are seeded, so nothing
    may differ."""
    for name in (f"raspmod-{key}.kicad_pcb", f"raspmod-{key}.kicad_pro", "fp-lib-table"):
        committed, fresh = board_dir / name, regen_dir / name
        if not fresh.exists():
            raise SystemExit(f"{fresh} not found: run scripts/kicad10.sh boards {regen_dir.parent}")
        a, b = committed.read_bytes(), fresh.read_bytes()
        if a != b:
            at = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
            line = a.count(10, 0, at) + 1          # 10 is a newline's byte
            raise SystemExit(f"{key}: {committed} differs from {fresh} at line {line}: "
                             "regenerate it")


def test_project(board_dir: Path, key: str):
    pro = board_dir / f"raspmod-{key}.kicad_pro"
    try:
        rules = json.loads(pro.read_text())["board"]["design_settings"]["rules"]
    except (OSError, ValueError, KeyError) as e:
        raise SystemExit(f"{key}: {pro} has no design rules: {e}")
    want = json.loads((ROOT / "TTDB_2_Raspi.kicad_pro").read_text())["board"]["design_settings"]["rules"]
    if rules != want:
        raise SystemExit(f"{key}: {pro}'s design rules are not TTDB_2_Raspi.kicad_pro's")


def require_fresh(path: Path, board: Path, how: str) -> None:
    """A report or render made from this board, not from an older one."""
    if not path.exists():
        raise SystemExit(f"{path.relative_to(ROOT)} not found: run scripts/kicad10.sh {how}")
    if path.stat().st_mtime < board.stat().st_mtime:
        raise SystemExit(f"{path.relative_to(ROOT)} is older than {board.relative_to(ROOT)}: "
                         f"run scripts/kicad10.sh {how}")


def test_drc(report: Path, key: str):
    """KiCad's DRC on the board found no error; warnings may stand.

    kicad-cli writes each violation as a "[rule]: what" line and then the
    rule that set its severity, ending "; error" or "; warning"; a line it
    does not end that way means the format moved and is a failure, not a
    pass."""
    lines = report.read_text().splitlines()
    if not lines or not lines[0].startswith("** Drc report for"):
        raise SystemExit(f"{key}: {report} is not a KiCad DRC report")
    # Only the violations section: unconnected items and parity, if any,
    # have their own "** Found N ... **" lines after it.
    found = [i for i, line in enumerate(lines) if line.startswith("** Found ")]
    start = next((i for i in found if re.match(r'^\*\* Found \d+ DRC violations \*\*$', lines[i])), None)
    if start is None:
        raise SystemExit(f"{key}: {report} gives no count of DRC violations")
    end = next((i for i in found if i > start), len(lines))
    section = lines[start + 1:end]
    errors, headings = [], 0
    for head, severity in zip(section, section[1:]):
        if not re.match(r'^\[\w+\]: ', head):
            continue
        headings += 1
        level = re.search(r'; (\w+)$', severity)
        if not level or level[1] not in DRC_SEVERITIES:
            raise SystemExit(f"{key}: {report} gives {head!r} the severity {severity.strip()!r}")
        if level[1] == "error":
            errors.append(head)
    # A heading this does not recognise would drop its violation unseen.
    count = int(re.search(r'\d+', lines[start])[0])
    if headings != count:
        raise SystemExit(f"{key}: {report} counts {count} DRC violations, but {headings} read")
    if errors:
        raise SystemExit(f"{key}: DRC reports {len(errors)} error(s), the first {errors[0]!r}; "
                         f"see {report.relative_to(ROOT)}")
    for count in ("unconnected pads", "Footprint errors"):
        if f"** Found 0 {count} **" not in lines:
            raise SystemExit(f"{key}: DRC reports {count}; see {report.relative_to(ROOT)}")


def test_render(png: Path, key: str) -> str:
    """The side-on render, looking along the header from the plug edge,
    shows the plugs' plastic on their side of the board and none on the
    other: under the THT board, on top of the SMT one.

    The board is found in the image, not assumed: the background is a
    vertical gradient, so a pixel is the background when it is close to
    the left-most pixel of its row; seen edge-on the board is the widest
    thing there, so its rows are those with the most other pixels, and
    their ends are x' -19.35 and 65.65 (the render is orthographic).  The
    pins' tails come through the board to the other side, so only dark
    plastic counts, and only in the columns where a plug's body is not
    behind or in front of the socket's."""
    from PIL import Image                    # only with --images

    img = Image.open(png).convert("RGB")
    w, h = img.size
    px = img.load()
    width = []
    for y in range(h):
        bg = px[0, y]
        width.append(sum(max(abs(a - b) for a, b in zip(px[x, y], bg)) > 30 for x in range(w)))
    widest = max(width)
    band = [y for y in range(h) if width[y] >= 0.98 * widest]
    if not widest or band != list(range(band[0], band[-1] + 1)):
        raise SystemExit(f"{key}: {png.relative_to(ROOT)} shows no board edge-on")
    y = band[0]
    bg = px[0, y]
    cols = [x for x in range(w) if max(abs(a - b) for a, b in zip(px[x, y], bg)) > 30]
    xs = [v[0] for v in EXPECT[key]["outline"]]
    scale = (cols[-1] - cols[0]) / (max(xs) - min(xs))          # pixels per mm

    def column(xp):
        return round(cols[0] + (xp - min(xs)) * scale)

    def plastic_rows(rows):
        return [y for y in rows
                if any(max(px[x, y]) < PLASTIC for a, b in PLUG_ONLY
                       for x in range(column(a), column(b) + 1))]
    # Two pixels clear of the board's own edge rows, which are dark too.
    below = plastic_rows(range(band[-1] + 3, h))
    above = plastic_rows(range(0, band[0] - 2))
    near, far = (below, above) if PLUGS_UNDER[key] else (above, below)
    side = "under" if PLUGS_UNDER[key] else "on top of"
    if len(near) < PLUG_BODY * scale:
        raise SystemExit(f"{key}: {png.relative_to(ROOT)} shows {len(near) / scale:.1f} mm of plug "
                         f"{side} the board (edge rows {band[0]}..{band[-1]}), under {PLUG_BODY}")
    if far:
        raise SystemExit(f"{key}: {png.relative_to(ROOT)} shows plastic on the other side of the "
                         f"board too, {len(far) / scale:.1f} mm of it")
    return (f"plugs {side} the board in the side render, {len(near) / scale:.1f} mm of plastic "
            f"beyond its edge rows {band[0]}..{band[-1]}, none on the other side")


def check(board_dir: Path, regenerated_dir: Path) -> None:
    """Every test on one board, its key being its directory's name."""
    key = board_dir.name
    pcb = board_dir / f"raspmod-{key}.kicad_pcb"
    if not pcb.exists():
        raise SystemExit(f"{pcb.relative_to(ROOT) if pcb.is_relative_to(ROOT) else pcb} not found")
    board = parse(pcb.read_text())
    test_outline(board, key)
    test_socket(board, key)
    test_plugs(board, key)
    test_holes(board, key)
    test_nothing_else(board, key)
    test_edge_clearance(board, key)
    test_header(board, key)
    test_regenerated(board_dir, regenerated_dir, key)
    test_project(board_dir, key)
    report = ROOT / DRC_REPORT.format(key=key)
    require_fresh(report, pcb, "boards-check")
    test_drc(report, key)


def main(argv: list[str]) -> None:
    args = argv[1:]
    images = "--images" in args
    if images:
        args.remove("--images")
    if len(args) != 1:
        raise SystemExit(f"usage: {argv[0]} REGENERATED_DIR [--images]")
    regen = Path(args[0])
    for key in EXPECT:
        check(ROOT / "boards" / key, regen / key)
        print(f"{key}: ok, socket and hole pads at least {closest[key]:.2f} from the edge")
        if images:
            png = ROOT / SIDE_RENDER.format(key=key)
            require_fresh(png, ROOT / "boards" / key / f"raspmod-{key}.kicad_pcb", "boards-images")
            print(f"{key}: {test_render(png, key)}")
    print(", ".join(EXPECT) + ": ok")


if __name__ == "__main__":
    main(sys.argv)
