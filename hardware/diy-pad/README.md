# Hand-made wire pad: test jig

**Status: drawn 2026-11-25, Proposed. Cut requested the same day, not yet cut, never used.** The user sent `test-jig.dxf` to the university's Rapid Prototyping Centre through its laser cut request form (1/8 inch acrylic bought from the centre, cutting only, mm; the note asks for no kerf offset and flags the 0.9 mm teeth). No reply, price or pickup date yet. A first test of making a sensor pad by hand instead of buying flex circuits. The flex designs in `hardware/fpc/` are unchanged and remain the reference for where every sensing point goes.

The idea: thin bare wires are the stripes. A laser-cut jig sets their spacing, sticky film picks them up, and two films with Velostat between them make the pad. Each wire carries on past the pad as its own insulated lead to the board, so there is no solder joint on the glove.

![the two plates with the wires drawn in, and a side view](test-jig-preview.png)

| File | |
|---|---|
| `test-jig.dxf` | **The file to send.** Millimetres, 1:1, two closed outlines on a layer named CUT, side by side in 122 x 60 mm. The centre takes DWG and DXF only **[src: its request form, 2026-11-25]** |
| `test-jig.svg` | The same outlines as hairline red lines, for viewing |
| `test-jig-preview.png` | Picture with the wires drawn in and a side view. Not for cutting |
| `test_jig.py` | Draws both. Every dimension is a constant at its top |

## Full-size plates (drawn 2026-11-27, Proposed, not sent for cutting)

The test jig only makes an 8 x 12 patch. Its plate B has 12 notches and a finger needs 32. `full_jig.py` draws the four plates that make every pad of a hand, with line counts and spacings read from the pad designs in `hardware/fpc/designs/` **[src]**:

![the four full-size plates](full-jig-preview.png)

| Plate | Size | Notches per edge | For |
|---|---|---|---|
| F8 | 86 x 40 mm | 8, 2.0 mm apart | The 8 long wires of a finger or thumb pad (80 mm long; cut to 70 mm for the little finger) |
| F32 | 30 x 91 mm | 32, 2.5 mm apart | The 32 short wires across a finger or thumb pad; use 28 notches for the little finger |
| P25 | 78 x 109 mm | 25, 4.0 mm apart | The palm's 25 lines (72 mm long) |
| P16 | 106 x 81 mm | 16, 4.5 mm apart | The palm's 16 lines (100 mm long) |

**[calc: `full_jig.py`]** All four fit in 324 x 109 mm of 3 mm acrylic. Files: `full-jig.dxf` (the one to send; read back by parsing it: four closed outlines with 8, 32, 25 and 16 notches per edge at the sizes above, and 81 horizontal score lines), `full-jig.svg`, `full-jig-preview.png`.

- **Score lines (added 2026-11-27, user asked).** Each plate has one faint guide line per wire across its face, notch to notch, stopping 1 mm short of each notch tip: 81 lines on a second layer, SCORE, in blue. They are a visual check that a wire lies straight, not grooves; the wire sits on the surface. The request must say: layer CUT cuts through, layer SCORE is a light vector score that only marks the surface. The preview draws them as dashed blue lines. Engraved grooves were considered and left out until the test plates show whether wires wander: a groove deeper than about half the wire hides it from the tape **[est]**.
- **The spacings differ from the test jig's.** The test jig used 1.875 and 2.453 mm (a 15 x 78.5 mm pad area); the pad designs say 2.0 and 2.5 mm (16 x 80 mm). The full plates follow the designs. The test patch is still a fair test of the method, at slightly tighter spacing.
- The notch is the same 0.8 x 0.8 mm V. If the test cut shows the notches or teeth are wrong, or the wire chosen is not between 30 and 24 AWG, change `NOTCH_W` and `NOTCH_D` in `test_jig.py` and rerun before sending.
- Not designed: how the 32 leads of a finger pad run down the side of the finger to the wrist.

## The jig

Two flat plates of 3 mm acrylic, one per wire direction **[calc: `test_jig.py`]**. Each has V-notches (0.8 mm wide, 0.8 mm deep as drawn) along two opposite outer edges. A wire is wrapped over one edge in a notch, pulled across the top face, wrapped over the opposite edge in the matching notch and taped on the back. The bend round the edge keeps it in the notch.

| Plate | Size | Wires | What it stands for |
|---|---|---|---|
| A | 84 x 40 mm | 8, 1.875 mm apart | The sense lines along a finger pad (15 mm / 8 **[calc: `finger_long` design]**) |
| B | 30 x 60 mm | 12, 2.453 mm apart | A section of the drive lines across it (78.5 mm / 32 **[calc]**) |

Together they make an 8 x 12 patch: a real slice of a finger pad at full density. The teeth between notches on plate A come out about 0.88 mm wide if the laser removes 0.2 mm **[est]**. The centre states 0.1 to 0.175 mm for its Epilog and 0.1 mm for its Trotec, depending on material **[src: its laser cutters page, 2026-11-25]**, so the teeth should come out a little wider than that. They are the thinnest feature.

A first version had closed slots inside a window, over a base plate. A wire cannot lie on the base and also carry on past a closed slot, so it would have ridden over the top, held by nothing. That was found in review, before any cut.

## How to use it (untried)

1. Lay a strip of baking paper or sticker backing on the plate's top face between the notched edges, so the film will not stick to the acrylic.
2. Strip the end of a 30 AWG solid wire: about 98 mm for plate A, 44 mm for plate B.
3. Tape the insulated part to the back of the plate. Bring the bare wire up over the edge in a notch, across the top, down over the opposite edge in the matching notch, pull it snug and tape the tip on the back.
4. When all the notches are full, press a piece of sticky film onto the wires on the top face.
5. Free the wires: peel the tape on the lead side, snip the tips on the other side. Lift the film with the wires on it and peel off the paper.
6. Put Velostat between the two films with the wires crossing and facing the Velostat.
7. With a multimeter on one wire from each film, press where they cross. The resistance should drop.

## What it is meant to answer

- Does the laser hold notches this fine in acrylic, and do the teeth survive?
- Can eight wires 1.875 mm apart be laid by hand, and how long does it take?
- Does the film lift the wires without them shifting?
- Does a round wire on Velostat give a usable change in resistance, compared with a flat copper stripe?

## Not known

- The cut width and smallest feature of the Rapid Prototyping Centre's laser (Epilog Fusion M2 **[src: their laser cutting page, 2026-11-25]**) in 1/8 inch acrylic. Ask them.
- Whether the centre wants a particular layer or line colour in the DXF: its form does not say. The outlines are on one layer, CUT, in red. The DXF was read back with a second program (ezdxf) and matches the SVG point for point; it has not been opened in the centre's software.
- The wire: the user has 24 AWG wire (2026-11-25; solid or stranded not said). The jig was drawn round 30 AWG (0.255 mm). 24 AWG is 0.51 mm **[src: AWG table]**: it still sits in a 0.8 mm notch, leaves about 1.4 mm between wires on plate A and makes a thicker, stiffer pad **[calc]**. Untried.
- Whether solid wire survives repeated bending across a wrist.
- The board for hand-wired pads is drawn (2026-11-25, Proposed, not ordered): `hardware/forearm-board-wired/`, seven rows of 2 x 20 holes at 2.54 mm. How the wires are held in line while they are soldered is not settled.
