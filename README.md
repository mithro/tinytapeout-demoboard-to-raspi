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
