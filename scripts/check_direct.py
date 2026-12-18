"""Prove the direct variant kept every pad it kept, under KiCad's own Python.

Compares the upstream board with the direct one, footprint by footprint:
every part that is still there has the same pads at the same place, the
same numbers and the same nets; the parts that were meant to go are gone;
J1 gained its forty SMT pads on the back, one per hole, each on its hole's
net; J11 and FID2 moved by exactly their offsets; and the outline is the
Pi-length body with the tab over the Pi, the notch beside pin 40 and the
step at the USB end, with H1 and H2 on the Pi's MT4 and MT3.

Run: scripts/kicad10.sh verify
"""
import math
import sys
from typing import NamedTuple

import pcbnew

MM = 1_000_000          # pcbnew works in nanometres
REMOVED = {"J9", "J10", "SW1", "R1", "R2", "C1"}
#: How far the socket's SMT pads sit from their holes, across the rows:
#: make_direct.py's SMT_ROW less the half pitch.
SMT_OFFSET = 4.18 - 1.27

#: The board frame: x' along the header from the tab's pin-40 end, y' up
#: from the plug edge; KiCad's y runs down.  Pin 1 is at (57.28, 27.04).
FX, FY = 78.6, 73.1

EXPECT_EXTENT = (-19.35, 0.0, 65.65, 31.3)          # board frame, x' and y'
EXPECT_HOLES = {"H1": (4.15, 25.81), "H2": (62.15, 25.81)}
NOTCH = (0.65, 29.0, 7.15, 31.3)                     # no board here
STEP = (-19.35, 22.0, 0.65, 31.3)                    # nor here
#: Parts moved on purpose, by how much in the board frame: J11 out of H1's
#: land, FID2 out of H2's.
MOVED = {"J11": (-6.8, -2.46), "FID2": (2.2, -5.0)}
#: J11's courtyard stays off these parts' courtyards: the socket, P1's
#: plug (J2), J8, and J5, which it was moved past.
J11_NEIGHBOURS = ("J1", "J2", "J8", "J5")
#: The 3V3 rail and J11's two feeds keep this far from J1's pads, edge to
#: edge on the same layer, and this far from other nets' tracks.
TO_SOCKET_PAD, TO_TRACK = 0.5, 0.3


def pads(board):
    """(footprint uuid, pad number, kind) -> (x, y, net).

    Keyed by the footprint's uuid, not its reference: the ground stitching
    vias share references (there are several STITCH31), and a reference
    that names two parts cannot say which one moved.
    """
    out = {}
    for fp in board.GetFootprints():
        for p in fp.Pads():
            pos = p.GetPosition()
            key = (fp.m_Uuid.AsString(), p.GetNumber(),
                   "smd" if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD else "tht")
            out[key] = (round(pos.x / MM, 4), round(pos.y / MM, 4), p.GetNetname())
    return out


def refs(board):
    return {fp.m_Uuid.AsString(): fp.GetReference() for fp in board.GetFootprints()}


def to_frame(x, y):
    """KiCad nanometres to the board frame, millimetres."""
    return x / MM - FX, FY - y / MM


def outline(board):
    box = board.GetBoardEdgesBoundingBox()
    return (round(box.GetX() / MM, 3), round(box.GetY() / MM, 3),
            round(box.GetRight() / MM, 3), round(box.GetBottom() / MM, 3))


def outline_extent(board):
    """The Edge.Cuts bounding box in the board frame, to 0.01."""
    box = board.GetBoardEdgesBoundingBox()
    x0, y1 = to_frame(box.GetX(), box.GetY())
    x1, y0 = to_frame(box.GetRight(), box.GetBottom())
    # The edge's own line width pads the box; the outline is its centre.
    w = 0.05 / 2
    return tuple(round(v, 2) for v in (x0 + w, y0 + w, x1 - w, y1 - w))


_polygons = {}


def outline_polygon(board):
    """The Edge.Cuts chain as KiCad joins it, one closed polygon."""
    if id(board) not in _polygons:
        poly = pcbnew.SHAPE_POLY_SET()
        if not board.GetBoardPolygonOutlines(poly, False) or poly.OutlineCount() != 1:
            raise SystemExit("the board edge is not one closed outline")
        _polygons[id(board)] = poly
    return _polygons[id(board)]


def inside_outline(board, x, y):
    return outline_polygon(board).Contains(
        pcbnew.VECTOR2I(round((x + FX) * MM), round((FY - y) * MM)))


def edge_distance(board, x, y):
    """How far a board-frame point is from the nearest edge, in mm."""
    chain = outline_polygon(board).Outline(0)
    pts = [to_frame(chain.CPoint(i).x, chain.CPoint(i).y)
           for i in range(chain.PointCount())]
    best = math.inf
    for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
        dx, dy = x2 - x1, y2 - y1
        t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy or 1)))
        best = min(best, math.hypot(x - x1 - t * dx, y - y1 - t * dy))
    return best


class Part(NamedTuple):
    x: float
    y: float
    drill: float
    courtyard: tuple
    courtyard_dia: float


def footprint(board, ref):
    """A footprint's origin, first drill and courtyard box, board frame.

    The box is the courtyard as drawn, the centres of its lines and the
    circle's own radius: KiCad's courtyard polygon is inflated a little by
    the line's width and its arc approximation.
    """
    fp = board.FindFootprintByReference(ref)
    if fp is None:
        raise AssertionError(f"{ref} is not on the board")
    x, y = to_frame(fp.GetPosition().x, fp.GetPosition().y)
    pads = list(fp.Pads())
    drill = round(pads[0].GetDrillSize().x / MM, 3) if pads else 0.0
    pts = []
    for g in fp.GraphicalItems():
        if g.GetLayer() not in (pcbnew.F_CrtYd, pcbnew.B_CrtYd):
            continue
        if g.GetShape() == pcbnew.SHAPE_T_CIRCLE:
            c, r = g.GetCenter(), g.GetRadius()
            pts += [(c.x - r, c.y - r), (c.x + r, c.y + r)]
        else:
            pts += [(g.GetStart().x, g.GetStart().y), (g.GetEnd().x, g.GetEnd().y)]
    if not pts:
        raise AssertionError(f"{ref} has no courtyard")
    xs, ys = zip(*(to_frame(*p) for p in pts))
    box = (min(xs), min(ys), max(xs), max(ys))
    return Part(x, y, drill, box, round(box[2] - box[0], 2))


def box(part):
    return part.courtyard


def overlaps(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _point_segment(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy or 1)))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def _crosses(a, b, c, d):
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return (side(a, b, c) * side(a, b, d) < 0) and (side(c, d, a) * side(c, d, b) < 0)


def segment_distance(a, b, c, d):
    """Closest approach of segments ab and cd, centre lines, mm."""
    if _crosses(a, b, c, d):
        return 0.0
    return min(_point_segment(*a, *c, *d), _point_segment(*b, *c, *d),
               _point_segment(*c, *a, *b), _point_segment(*d, *a, *b))


def _ends(track):
    return (to_frame(track.GetStart().x, track.GetStart().y),
            to_frame(track.GetEnd().x, track.GetEnd().y))


def pad_gap(track, pad):
    """Copper to copper, a track and a round or axis-aligned square pad."""
    a, b = _ends(track)
    half = track.GetWidth() / MM / 2
    layer = track.GetLayer()
    c = to_frame(pad.GetPosition().x, pad.GetPosition().y)
    size = pad.GetSize(layer)
    if pad.GetShape(layer) in (pcbnew.PAD_SHAPE_CIRCLE, pcbnew.PAD_SHAPE_OVAL) \
            and size.x == size.y:
        return _point_segment(*c, *a, *b) - size.x / MM / 2 - half
    bb = pad.GetBoundingBox()
    x0, y1 = to_frame(bb.GetX(), bb.GetY())
    x1, y0 = to_frame(bb.GetRight(), bb.GetBottom())
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    if any(x0 <= p[0] <= x1 and y0 <= p[1] <= y1 for p in (a, b)):
        return -half
    return min(segment_distance(a, b, p, q)
               for p, q in zip(corners, corners[1:] + corners[:1])) - half


def j11_feeds(board):
    """The 3V3 rail and J11's feeds: every VDD track, and the +3V3 tracks
    from J11's pin 1 to the first pad they reach."""
    tracks = [t for t in board.GetTracks() if t.GetClass() == "PCB_TRACK"]
    out = [t for t in tracks if t.GetNetname() == "VDD"]
    j11 = board.FindFootprintByReference("J11")
    pin1 = next(p for p in j11.Pads() if p.GetNumber() == "1")
    others = [p for fp in board.GetFootprints() for p in fp.Pads() if fp != j11]
    here = to_frame(pin1.GetPosition().x, pin1.GetPosition().y)
    while True:
        nxt = [t for t in tracks if t.GetNetname() == "+3V3" and t not in out
               and any(math.dist(e, here) < 0.01 for e in _ends(t))]
        if len(nxt) != 1:
            break
        out.append(nxt[0])
        a, b = _ends(nxt[0])
        here = b if math.dist(a, here) < 0.01 else a
        if any(p.HitTest(pcbnew.VECTOR2I(round((here[0] + FX) * MM), round((FY - here[1]) * MM)))
               for p in others):
            break
    return out


#: The closest the rail and feeds come, for the summary line.
closest = {"pad": math.inf, "track": math.inf}


def test_feed_clearance(after):
    feeds = j11_feeds(after)
    j1 = after.FindFootprintByReference("J1")
    tracks = [t for t in after.GetTracks() if t.GetClass() == "PCB_TRACK"]
    for f in feeds:
        for pad in j1.Pads():
            if pad.IsOnLayer(f.GetLayer()) and pad.GetNetname() != f.GetNetname():
                gap = pad_gap(f, pad)
                closest["pad"] = min(closest["pad"], gap)
                assert gap >= TO_SOCKET_PAD - 0.001, \
                    f"{f.GetNetname()} track {_ends(f)} is {gap:.3f} from J1 pad {pad.GetNumber()}"
        for t in tracks:
            if t.GetLayer() == f.GetLayer() and t.GetNetname() != f.GetNetname():
                gap = segment_distance(*_ends(f), *_ends(t)) \
                    - (f.GetWidth() + t.GetWidth()) / MM / 2
                closest["track"] = min(closest["track"], gap)
                assert gap >= TO_TRACK - 0.001, \
                    f"{f.GetNetname()} track {_ends(f)} is {gap:.3f} from {t.GetNetname()} {_ends(t)}"


def test_outline(after):
    got = outline_extent(after)
    assert all(abs(g - e) < 0.01 for g, e in zip(got, EXPECT_EXTENT)), \
        f"outline extent {got}, expected {EXPECT_EXTENT}"
    for x, y in ((3.0, 30.0), (-10.0, 25.0)):            # inside notch / step
        assert not inside_outline(after, x, y), f"board at ({x}, {y}), in the notch or step"
    for x, y in ((3.0, 28.0), (30.0, 31.0), (-10.0, 21.0)):
        assert inside_outline(after, x, y), f"no board at ({x}, {y})"


def test_holes(after):
    for ref, (x, y) in EXPECT_HOLES.items():
        fp = footprint(after, ref)
        assert abs(fp.x - x) < 0.01 and abs(fp.y - y) < 0.01, \
            f"{ref} at ({fp.x:.2f}, {fp.y:.2f}), expected ({x}, {y})"
        assert fp.drill == 2.75 and fp.courtyard_dia == 6.2, \
            f"{ref} drill {fp.drill}, courtyard {fp.courtyard_dia}"


def test_j11_clear(after):
    j11 = box(footprint(after, "J11"))
    for cx, cy in EXPECT_HOLES.values():
        assert not overlaps(j11, (cx - 3.1, cy - 3.1, cx + 3.1, cy + 3.1)), \
            f"J11's courtyard {j11} reaches a hole's land at ({cx}, {cy})"
    assert not overlaps(j11, NOTCH) and not overlaps(j11, STEP), \
        f"J11's courtyard {j11} is in the notch or the step"
    for ref in J11_NEIGHBOURS:
        other = box(footprint(after, ref))
        assert not overlaps(j11, other), \
            f"J11's courtyard {j11} overlaps {ref}'s {other}"


before = pcbnew.LoadBoard(sys.argv[1])
after = pcbnew.LoadBoard(sys.argv[2])
b, a = pads(before), pads(after)
rb, ra = refs(before), refs(after)
problems = []

for ref in REMOVED:
    if ref in ra.values():
        problems.append(f"{ref} is still on the board")

# Every kept part's through-hole pads, unchanged.
kept = sorted(ra[u] for u in ra if u in rb)
for key, val in b.items():
    u, num, kind = key
    if u not in ra:
        continue
    if key not in a:
        problems.append(f"{rb[u]} pad {num} ({kind}) is missing")
    elif rb[u] in MOVED:
        dx, dy = MOVED[rb[u]]
        want = (round(val[0] + dx, 4), round(val[1] - dy, 4), val[2])
        if a[key] != want:
            problems.append(f"{rb[u]} pad {num}: was {val}, now {a[key]}, "
                            f"expected moved by ({dx}, {dy}) to {want}")
    elif rb[u] == "J1" and num == "17":
        # The one deliberate change of net: pin 17 comes off the 3V3 rail,
        # for the reason make_direct.py gives beside RAIL_Y.
        if a[key][:2] != val[:2] or val[2] != "VDD" \
                or a[key][2] != "unconnected-(J1-3V3-Pad17)":
            problems.append(f"J1 pad 17: was {val}, now {a[key]}, expected the "
                            "same place, unconnected")
    elif a[key] != val:
        problems.append(f"{rb[u]} pad {num}: was {val}, now {a[key]}")

# Nothing new but J1's SMT pads.
for key in a:
    if key not in b:
        u, num, kind = key
        if not (ra[u] == "J1" and kind == "smd") \
                and not (ra[u] in EXPECT_HOLES and kind == "tht"):
            problems.append(f"unexpected new pad {ra[u]} {num} ({kind})")
smt = {k[1]: v for k, v in a.items() if ra[k[0]] == "J1" and k[2] == "smd"}
tht = {k[1]: v for k, v in a.items() if ra[k[0]] == "J1" and k[2] == "tht"}
if len(smt) != 40:
    problems.append(f"J1 has {len(smt)} SMT pads, not 40")
for num, (x, y, net) in smt.items():
    hx, hy, hnet = tht[num]
    if net != hnet:
        problems.append(f"J1 SMT pad {num} is on {net!r}, its hole on {hnet!r}")
    # The header's pitch runs along X on this board and its two rows are
    # 2.54 apart in Y, so the SMT pad sits square above or below its hole,
    # outboard of the row, on the socket's own side.
    if abs(x - hx) > 0.001:
        problems.append(f"J1 SMT pad {num} is {x - hx:+.3f} off its hole along the row")
    if abs(abs(y - hy) - SMT_OFFSET) > 0.001:
        problems.append(f"J1 SMT pad {num} at {y - hy:+.3f} from its hole across the rows")
    # Odd pins are the upper row (smaller Y) and their pads go up; even
    # pins the lower row, pads down.
    if (y < hy) != (int(num) % 2 == 1):
        problems.append(f"J1 SMT pad {num} is on the wrong side of its hole")

ob, oa = outline(before), outline(after)
for test in (test_outline, test_holes, test_j11_clear, test_feed_clearance):
    try:
        test(after)
    except AssertionError as e:
        problems.append(f"{test.__name__}: {e}")

for fp in after.GetFootprints():
    for p in fp.Pads():
        x, y = to_frame(p.GetPosition().x, p.GetPosition().y)
        if not inside_outline(after, x, y) or edge_distance(after, x, y) < 0.5:
            problems.append(f"{fp.GetReference()} pad {p.GetNumber()} at "
                            f"({x:.2f}, {y:.2f}) is off the board or within "
                            "0.5 mm of its edge")

removed = sorted(rb[u] for u in rb if u not in ra)
print(f"{len(kept)} parts kept, {len(removed)} removed ({', '.join(removed)}), "
      f"{len(b)} pads before, {len(a)} after; outline {ob} -> {oa}")
if problems:
    print("\n".join(problems))
    sys.exit(1)
print("every kept pad is where it was, on its net, J11 and FID2 moved by "
      "their offsets; J1's 40 SMT pads are beside their holes on the same "
      "nets; the outline is the tab, notch and step; H1 and H2 are on the "
      "Pi's holes and J11 is clear of their lands and its neighbours; the "
      f"3V3 rail and J11's feeds come {closest['pad']:.3f} from J1's pads "
      f"and {closest['track']:.3f} from other nets' tracks at the closest")
