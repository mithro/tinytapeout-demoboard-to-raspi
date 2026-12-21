# Raspmod: TinyTapeout demoboard to Raspberry Pi

Connects all I/O from TT demoboard to RPi ribbon cable while still allowing the PMODs to be used with external modules.

![pcb](images/tt2raspi-pcb.png)

Simple two layer board, everything but the 100 mil headers is pretty much optional.

Only annoying bit is that the clock and reset are only available through the SIL (not one of the PMODs) so these must be connected by adding a 2-pin header to the demoboard in the right spot.

 
![schematic](images/schematic.png)

## Direct variant: on the Pi's GPIO header, flat beside the FPGA board

This branch (`direct-gpio`) is the same board altered to do without the
ribbon. It sits **on** a Raspberry Pi's 40-pin header, and lies flat beside
a Tiny Tapeout demoboard or a Digilent Arty, plugging into their Pmod
hosts sideways.

![direct variant, top](images/direct-top.png)
![direct variant, underside](images/direct-bottom.png)
![direct variant, from above](images/direct-iso.png)

What changed, and why:

- **J1** is a low-profile SMT socket on the underside -- Adafruit 2187,
  Kaweei CS25582-40G-M36-0A, 3.8 mm tall -- so the board sits straight on
  the Pi's header. The socket's own drawing has the pins pass through the
  PCB, so the forty plated holes stay as they were and forty SMT pads join
  them, each linked to its hole on the back. The pads are the middle 1.5 mm
  of the 2.1 mm the drawing shows: the full pad would stop 0.33 mm from the
  board edge, and the ground pour needs the room between the holes and the
  pads.
- **J2, J3, J4**, the straight plugs on the underside that went into a
  demoboard's hosts while the board stood on edge, are right-angle 2x6
  headers on the component side, pins out past the edge (Wurth 61301221021
  or the like). Same pads, same numbers, same nets; the footprint is the
  Tiny Tapeout library's right-angle one mirrored, since the library's
  numbering would put pin 1 at the other end.
- **The Pi's length, with a tab over the Pi.** The board is 85 mm long,
  its ends in line with the Pi's. Only a tab of it lies over the Pi: the
  HAT's 65 mm width, from just outside the Pi's edge up to the socket edge,
  carrying J1 and two unplated 2.75 mm holes, **H1 and H2**, on the Pi's
  MT4 and MT3, for M2.5 standoffs. A notch in the tab beside pin 40, 6.5 by
  2.3 mm, clears the 3B+/4B PoE header, 8.5 mm tall under a board 6.34 mm
  up. At the USB end the body stays below the tab, outside the Pi's edge,
  so nothing lies over the Ethernet or USB stack, 13.5 to 16 mm tall. The
  body can later grow past either end of the Pi.
- **What went at the pin-40 end.** J10 (the auxiliary socket) and SW1 (the
  user button, with R1, R2 and C1) were there; they go. **J9**, the
  clock/reset socket on the underside, goes too: it dropped onto the
  demoboard's pins from above and cannot reach them from beside it. J8 on
  top stays, for a flying lead.
- **J11**, the power jumper, sat where H1 goes; it is now left of J5, on
  the body, with its 3v3/PWR marking. FID2 moved out of H2's land, below
  it. The 3V3 rail turns down before the notch and runs to J11 between H1
  and the socket's last pins.
- **J1 pin 17**, the Pi's second 3V3 pin, is not connected; pin 1 feeds
  the 3V3 rail. The rail ran on the back along the top edge, where the
  socket's outer row of pads now is, so it moved to the front along the
  edge. Between it and the pin row is a strip of ground pour, and that
  strip is the only way out for the ground pins of the outer row: on the
  back each of them is boxed in by the signal pads either side. A stub from
  pin 17 up to the rail would cut the strip and box pin 9 in. The Pi's two
  3V3 pins are one rail, and the socket contact is rated 3 A against three
  Pmods' 100 mA each.
- **Shaped to fit the Pi 3B, 3B+, 4B and 5, and the Zero W and Zero 2 W**
  (the Zeros on H1 and H2 only, their two holes beside the header, the
  body overhanging). The part-by-part check against each model is
  `ACC-FIT-DRMOD` in fpgas.online-mechanical.

Heights, for anyone mounting the pair: the board's underside is 6.34 mm
above the Pi's top face and its top 7.94; its plug rows are then 1.27 and
3.81 mm above that, and a standard right-angle Pmod host socket has its
rows 4.53 and 7.07 mm above its own board, so the FPGA board's top face
sits **4.68 mm above the Pi's**. The board's holes take **M2.5 x 6
female/female standoffs over a 0.5 mm washer**, 6.5 mm in all, to the Pi:
0.16 mm over the 6.34 mm gap. A bare 6 mm standoff would be 0.34 mm short,
more than the socket's +/-0.3 mm, and would pull the board down onto a
socket already seated on the header's body, straining its solder; 0.16 mm
over only lifts the socket that much off the body, out of a 3.8 mm
engagement. The mechanical drawings of this board and of two base
plates that hold it with a Pi and a demoboard or an Arty are
in [fpgas.online-mechanical](https://github.com/fpgas-online/fpgas.online-mechanical)
(`ACC-HAT-DRMOD`, `BP-TT`, `BP-ARTY`).

### Reproducing the change

The files are KiCad 10's, and everything below runs KiCad 10 in its own
Docker image (`scripts/kicad10.sh`). The edit itself is a script over
upstream's board and schematic, so the diff can be read as a program:

```sh
git checkout 0dae4bf -- TTDB_2_Raspi.kicad_pcb TTDB_2_Raspi.kicad_sch
mkdir -p tmp && cp TTDB_2_Raspi.kicad_pcb tmp/upstream.kicad_pcb
scripts/kicad10.sh build      # make_direct.py, fill, restitch.py, fill
scripts/kicad10.sh verify     # every kept pad where it was, on its net
scripts/kicad10.sh check      # DRC with schematic parity, and ERC
scripts/kicad10.sh images     # the renders above
```

`verify` proves, under KiCad's own Python, that every part kept has every
pad where upstream had it with its number and its net, that pin 17 is the
one deliberate change of net, that J1's forty SMT pads sit beside their
holes on the same nets, that J11 and FID2 moved by exactly their offsets,
that the outline is the body, tab, notch and step, that H1 and H2 sit on
the Pi's MT4 and MT3 with a 2.75 mm drill and a 6.2 mm courtyard, and that
J11 is clear of both lands. `check` reports no unconnected items and no
parity issues; what it does report is the same class of silkscreen warning
and library notice the untouched original reports, fewer of them.

## Two bare boards (`boards/`)

The direct variant again from a clean sheet, as two boards that carry only
what the mechanics depend on: the 2x20 socket onto the Pi's 40-pin header,
the three right-angle Pmod plugs, and the two M2.5 holes on the Pi's MT4
and MT3. There are no tracks, nets, pour, schematic or other parts yet;
routing waits until the two have been compared.

- **THT** (`boards/tht/raspmod-tht.kicad_pcb`): KiCad's own 2x20 2.54 mm
  through-hole female header (8.5 mm tall), flipped to the underside, and
  the Tiny Tapeout library's underside right-angle plugs, so the plugs'
  bodies hang **under** the board, between it and the Pi. The board stands
  11.04 mm up, clear of the 3B+/4B PoE header, so the tab is a plain
  rectangle up to y' 29.5 with no notch.
- **SMT** (`boards/smt/raspmod-smt.kicad_pcb`): the direct variant's parts,
  the Adafruit 2187 (Kaweei CS25582) low-profile SMT socket under the board
  and the mirrored right-angle plugs **on top**, with the direct variant's
  notch beside pin 40 for the PoE header. The CS25582 has no 3D model, so
  the renders show its pads and not its body.

Both are 85 mm long, the Pi's length, 1.6 mm FR4 with two layers, and keep
this project's design rules (`TTDB_2_Raspi.kicad_pro`). The tab is the
HAT's 65 mm width over the Pi; the step at the USB end stays outside the
Pi's edge.

![THT board, top](images/raspmod-tht-top.png)
![THT board, underside](images/raspmod-tht-bottom.png)
![THT board, from above](images/raspmod-tht-iso.png)
![THT board, side-on from the plug edge: plugs and socket under](images/raspmod-tht-side.png)

![SMT board, top](images/raspmod-smt-top.png)
![SMT board, underside](images/raspmod-smt-bottom.png)
![SMT board, from above](images/raspmod-smt-iso.png)
![SMT board, side-on from the plug edge: plugs on top](images/raspmod-smt-side.png)

### The stacks

Heights above the Pi's top face. The host board is the Arty or the Tiny
Tapeout demoboard, whose Pmod host rows are 4.53 and 7.07 mm above its top
face; the plugs' rows are 1.27 and 3.81 mm from the board face they stand
on.

| | THT, plugs under | SMT (2187), plugs on top |
|---|---|---|
| Socket body | 8.5, standard 2x20 female | 3.8, CS25582 |
| Board underside | 2.54 + 8.5 = **11.04** | 2.54 + 3.8 = **6.34** |
| Board top face (1.6 PCB) | 12.64 | 7.94 |
| Plug rows | 11.04 - 1.27 = 9.77, 11.04 - 3.81 = 7.23 | 7.94 + 1.27 = 9.21, 7.94 + 3.81 = 11.75 |
| Host top face above the Pi's | 7.23 - 4.53 = **2.70** | 9.21 - 4.53 = **4.68** |
| Board-to-Pi standoff | M2.5 x 11 F/F | M2.5 x 6 F/F over a 0.5 washer |
| Pi parts that still clash | USB/Ethernet stacks only, 13.5 to 16 tall, x' < -1.0 | those, plus the 3B+/4B PoE header, 8.5 tall at x' 1.65 to 6.65, y' 29.45 to 34.45 |

Under the THT board the PoE header (8.5) and the Pi 5's fan and UART plugs
(6.3 plugged) all clear 11.04, which is why that board needs no notch.
The USB and Ethernet shells of the 3B, 3B+ and 4B overhang the Pi's edge
by about 2 mm, into the strip at x' < -1.0 beside either board's tab, as
they do beside the direct variant's.

### Where pin 1 lands

Positions are in the tab frame: x' along the header, y' up from the plug
edge, in mm; KiCad's own coordinates are x = 78.6 + x', y = 73.1 - y'.

- **J1**, the Pi socket, on both boards: pad 1 (square) at (57.28, 27.04),
  on the Pi's pin 1; pad 2 at (57.28, 24.50), towards the plugs; pad 39 at
  (9.02, 27.04). On SMT these are the through-holes; each SMT pad, on the
  back, sits beside its hole on the side away from the other row (pad 1's
  at y' 29.95, pad 2's at 21.59).
- **J2, J3, J4**, the plugs, the same on both boards: pad 1 at
  (14.14, 5.40), (37.00, 5.40) and (59.86, 5.40). Pads 1 to 6 run along
  y' 5.40 towards decreasing x', 2.54 apart; pads 7 to 12 run the same way
  along y' 2.86, nearer the plug edge, 7 beside 1.

### Fab limits the outline meets

Every corner is rounded, outer and inner: R2.0 on the board's own corners,
R1.0 on the notch's outer corner, and R1.0 on every inside corner (the
notch's and where the tab meets the body). The shortest straight between
two rounds is 0.3, on the notch's 2.3 mm side (its wall at x' 7.15). Checked on 2026-12-19
against the fabs' own pages:

| | JLCPCB | NextPCB standard (Rev0) | These boards |
|---|---|---|---|
| Inside corner | R0.4 minimum, R0.5 to R1.0 recommended (0.8 mm bit, per JLCPCB's outline guide; the capabilities page states no radius) | R1.0 minimum (2 mm bit; smaller only on special request, which Rev0 excludes) | R1.0 |
| Outside corner | no minimum stated | no minimum stated | R2.0, R1.0 |
| Copper to a routed edge | 0.2 minimum | 0.2 minimum, 0.25 recommended | design rule 0.5; closest pad 0.60 (SMT), 1.61 (THT) |
| Outline tolerance | +/-0.2 | +/-0.15 | |

NextPCB's Rev0 page sizes its boards between 50 x 50 and 150 x 250 mm
and offers panelisation as an option. These are 85 x 29.5 (THT) and
85 x 31.3 (SMT), under 50 in one direction; whether such a board goes
through Rev0 on its own or needs their panel is not confirmed with
NextPCB, so the files here are the single boards and no panel is drawn.
Rev0 is also one design per order, green mask, 1 oz copper, HASL/ENIG/OSP.

Sources: [JLCPCB capabilities](https://jlcpcb.com/capabilities/Capabilities),
[JLCPCB board outline guide](https://jlcpcb.com/blog/pcb-board-outline),
[JLCPCB on inside corners](https://x.com/JLCPCB/status/2115745461751472263),
[TechOverflow on JLCPCB's 0.5 mm tool radius](https://techoverflow.net/2023/04/12/jlcpcb-which-milling-tool-radius-is-used-for-internal-cutouts/),
[NextPCB capabilities](https://www.nextpcb.com/pcb-capabilities),
[NextPCB milling guide](https://www.nextpcb.com/blog/pcb-milling-guide),
[NextPCB Rev0](https://www.nextpcb.com/blog/what-is-nextpcb-rev0-pcba-service).

### Regenerating them

The boards are written by `scripts/make_boards.py` under KiCad 10's own
Python, in its Docker image, and proved on the host by
`scripts/check_boards.py`, which reads the board files' text without
pcbnew.  The plugs come from the `tinytapeout-kicad-libs` submodule, so a
fresh clone needs `git submodule update --init` first:

```sh
scripts/kicad10.sh boards         # write boards/tht and boards/smt
scripts/kicad10.sh boards-verify  # regenerate into tmp/boards, DRC both,
                                  # and check: outline, parts, clearances,
                                  # title block, the files byte for byte,
                                  # design rules, no DRC error
scripts/kicad10.sh boards-check   # DRC alone, into tmp/drc-{tht,smt}.txt
scripts/kicad10.sh boards-images  # the renders above, side-on included
uv run --no-project --with pillow python scripts/check_boards.py tmp/boards --images
                                  # and the side-on render shows the plugs
                                  # under THT and on top of SMT
```

Each board's `.kicad_pro` is written from upstream's design settings, so
it keeps upstream's rule severities, which ignore `pth_inside_courtyard`,
`npth_inside_courtyard` and `missing_courtyard` among others; these boards
exclude nothing beyond upstream's. DRC finds no error on either board. The
THT board has ten warnings: KiCad's socket library is not in the project's
library table, the Tiny Tapeout
plugs' back silkscreen runs over two of their pads and their reference text
on the back is not mirrored; all come from the library footprints as drawn.
