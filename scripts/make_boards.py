#!/usr/bin/env python3
"""Build two bare Raspmod boards from a clean sheet, under KiCad's own Python.

The direct variant (scripts/make_direct.py) edits Pat Deegan's board in
place.  These two start from nothing and carry only the mechanics: the
socket onto a Raspberry Pi's 40-pin header, the three 2x6 Pmod plugs that
go into a Tiny Tapeout demoboard (or a Digilent Arty) beside it, and the
two M2.5 holes onto the Pi's MT4 and MT3.  No tracks, nets, zones or
schematic yet; those come once the outline and the stack are settled.

* THT: KiCad's own 2x20 2.54 mm through-hole socket, flipped to the
  underside so it goes onto the Pi, and the Tiny Tapeout library's
  right-angle plug drawn for the underside, so the plugs' bodies sit under
  the board, between it and the Pi.  The tab is a plain rectangle up to
  29.5: the board stands 11 mm up, clear of a 3B+/4B's PoE header.
* SMT: the direct variant's parts, the low-profile SMT socket (Adafruit
  2187) under the board and the mirrored right-angle plugs on top, with
  the direct variant's notch beside pin 40 for the PoE header.

Every corner is rounded, outer and inner alike: R2 on the board's own
corners, R1 on the notch's and where the tab meets the body; the README
says which fabs' routing limits those meet.

The board files are written whole by pcbnew, so they are KiCad 10's own
format; KIID's generator is seeded per board so a rerun writes the same
uuids, and scripts/check_boards.py proves what is on them.

Run: scripts/kicad10.sh boards [DIR]     (default DIR: boards)
"""

from __future__ import annotations

import argparse
import json
import zlib
from pathlib import Path
from typing import NamedTuple

import pcbnew

ROOT = Path(__file__).resolve().parent.parent

#: Tab frame: x' along the header, y' up from the plug edge; KiCad x =
#: x' + FX, KiCad y = FY - y', as scripts/check_direct.py has it.  The Pi's
#: header pin 1 is at (57.28, 27.04).
FX, FY = 78.6, 73.1

#: Where the footprint libraries are inside the KiCad image: the fork's
#: two, under the repository, and KiCad's own socket library.
LIBS = {
    "RaspmodDirect": ROOT / "RaspmodDirect.pretty",
    "TinyTapeout": ROOT / "tinytapeout-kicad-libs/footprints/TinyTapeout.pretty",
    "Connector_PinSocket_2.54mm":
        Path("/usr/share/kicad/footprints/Connector_PinSocket_2.54mm.pretty"),
}
#: The project's own libraries, for the fp-lib-table beside each board
#: (KiCad's socket library is in the global table).
FP_LIB_TABLE = """(fp_lib_table
  (version 7)
  (lib (name "RaspmodDirect")(type "KiCad")(uri "${KIPRJMOD}/../../RaspmodDirect.pretty")(options "")(descr "The direct-on-GPIO variant's socket, plugs and holes"))
  (lib (name "TinyTapeout")(type "KiCad")(uri "${KIPRJMOD}/../../tinytapeout-kicad-libs/footprints/TinyTapeout.pretty")(options "")(descr ""))
)
"""
#: The Tiny Tapeout plug's model is a KiCad 6 .wrl that KiCad 10's image
#: does not carry; the same header's STEP model is, at the same origin.
UNDER_PLUG_MODEL = ("${KICAD10_3DMODEL_DIR}/Connector_PinHeader_2.54mm.3dshapes/"
                    "PinHeader_2x06_P2.54mm_Horizontal.step")
#: The upstream project, whose design rules both boards keep.
UPSTREAM_PRO = ROOT / "TTDB_2_Raspi.kicad_pro"

EDGE_WIDTH = 0.05
THICKNESS = 1.6
SILK_AT = (30.0, 15.0)
SILK_SIZE, SILK_STROKE = 1.5, 0.25
DATE = "2026-12-19"
COMPANY = "mithro/tinytapeout-demoboard-to-raspi"


class Placement(NamedTuple):
    lib: str
    name: str
    x: float            # tab frame, the footprint's origin
    y: float
    rot: float          # degrees, KiCad's sense (anticlockwise on screen)
    flip: bool = False  # mirrored left-right onto the back


class Board(NamedTuple):
    name: str
    #: Counter-clockwise, (x', y', corner radius).
    outline: list[tuple[float, float, float]]
    socket: Placement
    plugs: list[Placement]
    holes: list[Placement]
    silk: str


#: The plugs' pad 1, one plug per Pmod: both plug footprints, at -90, put
#: pads 1 to 6 along the row at y' 5.40 from x' here down, 7 to 12 at 2.86.
PLUG_PIN1_X = (14.14, 37.00, 59.86)
PLUG_PIN1_Y = 5.40
HOLES = [("H1", 4.15, 25.81), ("H2", 62.15, 25.81)]
HOLE = ("RaspmodDirect", "MountingHole_2.75mm_M2.5_Land6.2")


def _plugs(lib: str, name: str) -> list[Placement]:
    return [Placement(lib, name, x, PLUG_PIN1_Y, -90) for x in PLUG_PIN1_X]


def _holes() -> list[Placement]:
    return [Placement(*HOLE, x, y, 0) for _, x, y in HOLES]


BOARDS = {
    "tht": Board(
        name="Raspmod THT v0",
        outline=[(-19.35, 0, 2), (65.65, 0, 2), (65.65, 29.5, 2), (0.65, 29.5, 2),
                 (0.65, 22.0, 1), (-19.35, 22.0, 2)],
        # Flipped left-right and turned 90 puts pad 2 towards the plugs and
        # pad 39 towards x' 0, as on the Pi.
        socket=Placement("Connector_PinSocket_2.54mm", "PinSocket_2x20_P2.54mm_Vertical",
                         57.28, 27.04, 90, flip=True),
        plugs=_plugs("TinyTapeout", "PinHeader_2x06_P2.54mm_PMODPeriph2B_UNDER"),
        holes=_holes(),
        silk="Raspmod THT v0",
    ),
    "smt": Board(
        name="Raspmod SMT v0",
        outline=[(-19.35, 0, 2), (65.65, 0, 2), (65.65, 31.3, 2), (7.15, 31.3, 1),
                 (7.15, 29.0, 1), (0.65, 29.0, 2), (0.65, 22.0, 1), (-19.35, 22.0, 2)],
        socket=Placement("RaspmodDirect", "PinSocket_2x20_P2.54mm_SMD_CS25582_Under",
                         57.28, 27.04, -90),
        plugs=_plugs("RaspmodDirect", "PinHeader_2x06_P2.54mm_PMODPeriph2B_TopRA_Mirror"),
        holes=_holes(),
        silk="Raspmod SMT v0",
    ),
}


def at(x: float, y: float) -> pcbnew.VECTOR2I:
    """Tab frame to KiCad's nanometres, rounded: VECTOR2I_MM truncates, so
    73.1 - 5.4 would land a nanometre short, at 67.699999."""
    return pcbnew.VECTOR2I(round((x + FX) * 1e6), round((FY - y) * 1e6))


def corner_arcs(outline):
    """Each corner's tangent points and the arc's mid-point, tab frame.

    The tangent points are r along each side from the vertex; the centre
    is the vertex's opposite corner of the square they span, and the arc's
    middle r from it towards the vertex.  A concave corner is the same
    construction: its centre falls outside the board, so its arc adds the
    fillet instead of cutting the corner.
    """
    n = len(outline)
    out = []
    for i, (vx, vy, r) in enumerate(outline):
        ends = []
        for j in (i - 1, (i + 1) % n):
            qx, qy, _ = outline[j]
            length = abs(qx - vx) + abs(qy - vy)        # sides are axis-aligned
            ends.append((vx + r * (qx - vx) / length, vy + r * (qy - vy) / length))
        (ax, ay), (bx, by) = ends
        cx, cy = ax + bx - vx, ay + by - vy
        mid = (cx + (vx - cx) * 2 ** -0.5, cy + (vy - cy) * 2 ** -0.5)
        out.append((ends[0], mid, ends[1]))
    return out


def edge(board: pcbnew.BOARD, shape, *points) -> None:
    item = pcbnew.PCB_SHAPE(board, shape)
    if shape == pcbnew.SHAPE_T_ARC:
        item.SetArcGeometry(*(at(*p) for p in points))
    else:
        item.SetStart(at(*points[0]))
        item.SetEnd(at(*points[1]))
    item.SetLayer(pcbnew.Edge_Cuts)
    item.SetWidth(pcbnew.FromMM(EDGE_WIDTH))
    board.Add(item)


def add_outline(board: pcbnew.BOARD, outline) -> None:
    arcs = corner_arcs(outline)
    for i, (_, _, end) in enumerate(arcs):
        edge(board, pcbnew.SHAPE_T_SEGMENT, end, arcs[(i + 1) % len(arcs)][0])
    for arc in arcs:
        edge(board, pcbnew.SHAPE_T_ARC, *arc)


def add_footprint(board: pcbnew.BOARD, ref: str, p: Placement) -> pcbnew.FOOTPRINT:
    fp = pcbnew.FootprintLoad(str(LIBS[p.lib]), p.name)
    if fp is None:
        raise SystemExit(f"{p.lib}:{p.name} not found in {LIBS[p.lib]}")
    fp.SetFPID(pcbnew.LIB_ID(p.lib, p.name))
    fp.SetReference(ref)
    # Flip needs the footprint on a board; KiCad crashes otherwise.
    board.Add(fp)
    pos = at(p.x, p.y)
    fp.SetPosition(pos)
    if p.flip:
        fp.Flip(pos, pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    fp.SetOrientationDegrees(p.rot)
    # By index: iterating the vector hands out copies, and the edit is lost.
    models = fp.Models()
    for i in range(len(models)):
        if models[i].m_Filename.endswith("PinHeader_2x06_P2.54mm_Horizontal.wrl"):
            models[i].m_Filename = UNDER_PLUG_MODEL
    return fp


def add_silk(board: pcbnew.BOARD, text: str) -> None:
    item = pcbnew.PCB_TEXT(board)
    item.SetText(text)
    item.SetLayer(pcbnew.F_SilkS)
    item.SetTextSize(pcbnew.VECTOR2I_MM(SILK_SIZE, SILK_SIZE))
    item.SetTextThickness(pcbnew.FromMM(SILK_STROKE))
    item.SetPosition(at(*SILK_AT))
    board.Add(item)


def write_project(path: Path) -> None:
    """A project carrying upstream's design settings and its Default net
    class, which pcbnew.NewBoard loads into the board it makes."""
    src = json.loads(UPSTREAM_PRO.read_text())
    pro = {
        "board": {"design_settings": src["board"]["design_settings"]},
        "meta": {"filename": path.name, "version": src["meta"]["version"]},
        "net_settings": {
            "classes": [c for c in src["net_settings"]["classes"] if c["name"] == "Default"],
            "meta": src["net_settings"]["meta"],
        },
    }
    path.write_text(json.dumps(pro, indent=2) + "\n")


def build(key: str, spec: Board, out_dir: Path) -> Path:
    here = out_dir / key
    here.mkdir(parents=True, exist_ok=True)
    pcb = here / f"raspmod-{key}.kicad_pcb"
    write_project(pcb.with_suffix(".kicad_pro"))
    (here / "fp-lib-table").write_text(FP_LIB_TABLE)
    # Same seed, same uuids: a regenerated board is the same file.
    pcbnew.KIID.SeedGenerator(zlib.crc32(key.encode()))
    board = pcbnew.NewBoard(str(pcb))
    board.SetCopperLayerCount(2)
    board.GetDesignSettings().SetBoardThickness(pcbnew.FromMM(THICKNESS))
    tb = board.GetTitleBlock()
    tb.SetTitle(spec.name)
    tb.SetRevision("v0")
    tb.SetDate(DATE)
    tb.SetCompany(COMPANY)

    add_outline(board, spec.outline)
    add_footprint(board, "J1", spec.socket)
    for n, plug in enumerate(spec.plugs, start=2):
        add_footprint(board, f"J{n}", plug)
    for (ref, _, _), hole in zip(HOLES, spec.holes):
        add_footprint(board, ref, hole)
    add_silk(board, spec.silk)

    pcbnew.SaveBoard(str(pcb), board)
    # The local settings (open layers, last view) are the user's, not the
    # board's.
    pcb.with_suffix(".kicad_prl").unlink(missing_ok=True)
    return pcb


def check_libraries() -> None:
    """Every footprint library present, before a board file is touched:
    a missing one is told (the Tiny Tapeout plugs come from a submodule)
    instead of an empty board overwriting the committed one."""
    for lib, path in LIBS.items():
        if not path.is_dir():
            raise SystemExit(f"{lib}: {path} is missing"
                             + (": run git submodule update --init" if "tinytapeout-kicad-libs" in str(path) else ""))


def main(out_dir: Path = ROOT / "boards") -> None:
    check_libraries()
    for key, spec in BOARDS.items():
        print(f"wrote {build(key, spec, out_dir)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=ROOT / "boards")
    main(ap.parse_args().out)
