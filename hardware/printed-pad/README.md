# Printed pads: a drawing to get a quote on

**Status: being explored, 2026-11-29. Proposed. Nothing sent, nothing printed, no price known.**

Voltera (Waterloo) runs a printing service: silver ink on PET, TPU or polyimide film, up to A4, 150 µm minimum trace, no minimum order, Gerber files accepted **[src: voltera.io/products/printing-service and its FAQ, read 2026-11-29]**. Price and lead time are not on the site; they quote after a call.

This folder holds a drawing of the six hand pads in a form that service could print, so there is something concrete to ask a price for. It is a **quote drawing, not a print-ready file**: the rules it uses for gaps and margins are guesses until Voltera answers.

## What a printed pad is

The same sandwich as the hand-made pad (`../diy-pad/`), with printed silver lines in place of the wires:

film, silver stripes → Velostat → silver stripes, film

Each pad is two printed pieces, a drive piece and a sense piece, laid ink to ink with Velostat between. Each piece is one layer of silver. Each stripe continues as its own printed lead down a tail. The leads then need an insulating cover (see open problems), which may be a second printed layer or tape.

## What is drawn

`a4_sheets.py` reads the matrices in `../fpc/designs/` (the same stripe counts, spacings and stripe widths as the flex designs) and writes everything in `out/`.

| Rule | Value | Tag |
|---|---|---|
| Lead width | 0.25 mm | Proposed. Their minimum is 0.15 mm **[src]** |
| Gap between leads | 0.25 mm | Proposed. Their minimum gap is not stated |
| Unprinted border of the sheet | 5 mm | **[est]** their printable area is not stated |
| Film beyond the ink | 1.0 mm round a pad, 0.5 mm on a tail | Proposed |
| Gap between two pieces | 2 mm | Proposed |

The twelve pieces of one hand, in two versions:

| Version | Tails | A4 sheets | Silver area | Longest lead |
|---|---|---|---|---|
| **long** | As long as an A4 sheet allows | **4** | under 284 cm² | 328 mm, 1,312 squares |
| **short** | 40 mm stubs | **2** | under 168 cm² | 189 mm, 757 squares |

All **[calc: `out/summary.json`]**. The sheet counts are what a simple packing rule found, not a proven minimum. "Squares" is lead length divided by lead width; a lead's resistance is that number times the ink's sheet resistance, which has to come from Voltera.

Files per sheet in `out/`: `*-silver.gbr` (the ink), `*-outline.gbr` (the cut line round each piece), `*-preview.svg` and `.png` (a picture drawn from the Gerber file itself).

## The tails do not reach the board

An A4 sheet is 297 mm long. The flex designs wanted tails of 280 to 300 mm on top of the pad, for the flat-cable forearm board **[src: `../fpc/designs/`]**. Tail lengths for the hand-wired board have never been worked out.

| Piece | Longest tail that fits | Flex design wanted | Short by |
|---|---|---|---|
| Finger drive (index, middle, ring, little) | 260 mm | 290 mm | 30 mm |
| Finger sense | 260 mm | 300 mm | 40 mm |
| Thumb drive / sense | 200 / 210 mm | 200 / 210 mm | 0 |
| Palm drive | 175 mm | 280 mm | 105 mm |
| Palm sense | 180 mm | 290 mm | 110 mm |

So even the long version needs a join somewhere between pad and board for every pad but the thumb. That is why the short version exists: if a join is needed anyway, it may be cheaper to put it near the hand and print half the sheets. Where the join goes, and what it is, is not designed.

## Open problems

- **Connecting to the board.** The tails end in bare leads 0.5 mm apart, with nothing drawn at the end. Solder does not normally take to printed silver, so the 2.54 mm solder holes of `../forearm-board-wired/` do not suit it **[est: general knowledge, not checked with Voltera]**. A clamp-type flat-cable socket would bring back a board like `../forearm-board/`. Ask Voltera what they recommend before drawing anything.
- **Bare leads face each other, on the pad as well as on the tails.** On every pad the sense leads run under the stripe field to the centre tail, and the drive leads fan in through the same strip, so the two sets cross within a few millimetres of the stripes. The two tails then lie on the same centre line, ink facing ink. Uncovered, the leads short drive to sense; with Velostat over them they read as extra false sensing points. Everything except the stripe field and the tail ends needs an insulating cover: a printed coating if Voltera offers one, or tape. Not drawn.
- **Lead resistance.** Unknown until the ink's sheet resistance is known. Each sense line has a 10k pulldown (value still open) **[src: design doc]**; the lead is in series with the Velostat, so it should be small next to that.
- **Film.** PET or TPU for a glove is not chosen.

## Numbering

Looking at the ink of a piece with its tail pointing down, tail position 1 is the leftmost lead. `out/summary.json` lists, for every piece, which stripe each tail position carries (`stripe_at_tail_position`).

- Rows are numbered from the tail end of the pad. Columns are numbered left to right looking at the **drive** piece's ink.
- The sense piece is turned over to face the drive piece, so a sense piece made of columns (the palm's) has its numbers running the other way as printed.
- This numbering is this folder's own. It has not been matched to the firmware's map.

## What the script checks, and what it does not

`a4_sheets.py` stops with an error unless all of these hold (148 checks on the long version, 144 on the short):

- every piece has the right number of stripes (palm 25 drive and 16 sense; fingers and thumb 32 and 8; little finger 28 and 8);
- every stripe has exactly one lead, joined to it, running to the end of the tail;
- no ink narrower than 0.25 mm; no two different lines closer than 0.25 mm (smallest found: 0.250 mm);
- all ink inside its cut outline, all outlines inside the 5 mm border, outlines 2 mm apart;
- with each sense piece turned over onto its drive piece, every drive stripe crosses every sense stripe (1,648 crossings for the hand), the stripe numbers run the same way on both, and the two tails share a centre line;
- the Gerber file read back gives the same rectangles that were drawn. The reader is this script's own, so this catches a wrong number, not a file another program cannot open.

Not checked: that the ink prints cleanly at these sizes, that the leads survive bending on a glove, that any tail reaches the board, that the pieces fit a hand (the stripe fields are the flex designs'; the outlines round them are new), and the Gerber files have not been opened in Voltera's software or any other viewer (none is installed here that runs without a window).

## Rebuild

```bash
python3 hardware/printed-pad/a4_sheets.py
```
