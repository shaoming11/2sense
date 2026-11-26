# Notebook

A dated log of what was tried and what came of it, newest first. The design doc records the current design; this records the path, including dead ends. Number tags are the same as everywhere else: **[src]** read from a source, **[calc]** worked out, **[est]** estimated.

---

## 2026-11-25: Priced the sensor FPCs at JLCPCB. Far too expensive for one glove

**What was wanted.** The flexible printed circuits (FPCs) for one hand: the thin copper-on-plastic sheets that carry the drive and sense stripes of each pad. One hand is six pads, and each pad is two sheets (top and bottom), so twelve sheets. They come from four pad designs (long finger, used three times; short finger; thumb; palm), so there are eight different sheet files **[src: `hardware/fpc/designs/`, parts list section 3]**.

**What was done.** Claude put the sheet sizes into JLCPCB's online quote calculator in the user's browser, at the user's request. No files were uploaded and nothing was ordered or added to the cart. The finger and palm prices were first read on 2026-11-24; all three screenshots were taken on 2026-11-25 and show the same prices. Settings: flex, 2 layers, 0.2 mm thick, ENIG finish, gold fingers 0.3 mm, 0.1 mm polyimide stiffener, quantity 5 (the minimum). Prices are US$, before shipping, coupons, tax and duty.

| What was quoted | Price for 5 | Screenshot |
|---|---|---|
| One finger sheet, 82 x 323 mm | US$55.26 **[src]** | below |
| One palm sheet, 78 x 396 mm | US$58.92 **[src]** | below |
| One full-size sheet, 234 x 490 mm (the largest regular flex size), no gold fingers or stiffener selected | US$123.80 **[src]** | below |

Finger sheet. The price is fees, not material: engineering 8.00, surface finish 18.80, stiffener 10.46, board 18.00.

![JLCPCB quote, finger sheet 82 x 323 mm, US$55.26](notebook-img/2026-11-25-jlcpcb-flex-finger-sheet-82x323.jpg)

Palm sheet.

![JLCPCB quote, palm sheet 78 x 396 mm, US$58.92](notebook-img/2026-11-25-jlcpcb-flex-palm-sheet-78x396.jpg)

Full sheet, meant to hold every design for a hand and be cut apart afterwards. Engineering 8.00, large size 11.90, surface finish 26.10, board 77.80. Shipping to Canada on top: US$30.97 by UPS.

![JLCPCB quote, full sheet 234 x 490 mm, US$123.80](notebook-img/2026-11-25-jlcpcb-flex-full-sheet-234x490.jpg)

**What a whole hand would cost.**

| Way of ordering | Cost, before shipping |
|---|---|
| The eight sheet files as eight separate orders of 5 | about US$450 **[est: two sizes quoted, the rest assumed similar]** |
| Eight designs on one full sheet, declared as a customer panel | about US$176 **[calc: 123.80 + US$4.96 for each design after the first + about 17.75 for the stiffener; the stiffener figure was read with one wrong setting]** |
| One full sheet treated as a single design and cut apart by hand | about US$140 **[calc: 123.80 + about 17.75]** |

Add about US$26 to 31 for UPS shipping **[src]**, then tax and duty.

**Why it costs that much.**

- Most of each price is fixed fees (engineering, surface finish, stiffener) that are charged per order and per design, whatever the size. Small sheets do not get cheaper in proportion.
- The minimum quantity is 5. One glove needs three of each long-finger sheet and one of every other sheet, so two to four of every five copies are paid for and not used.
- Combining everything on one sheet removes the repeated fees but then pays for a large board and a large-size surcharge, so it only falls from about 450 to about 140 to 176.
- The user remembered FlexiTac saying these FPCs should cost about US$5. The guide's parts table lists the top and bottom FPC pair at US$2.5 per sensor **[src: `references/guide-doc/guide-summary.md`]**. That is a price per piece for the guide's own small pad; it does not say at what quantity **[est: most likely a share of a larger order]**. One order of five long sheets does not get near it.

**Also checked.** PCBWay sells flex boards one at a time, but quoted US$158.23 plus US$26.55 shipping for a single 200 x 100 mm one-layer piece, and gave no instant price for 234 x 490 mm **[src: its calculator, 2026-11-25]**. Not cheaper.

**Outcome.** The user will not order the FPCs at these prices and wants something far cheaper built from scratch. The FPC designs stay in the repo as they are. Being explored, not decided (Proposed): hand-made pads, with bare 30 AWG wires as the stripes, laid at the same spacing on a laser-cut acrylic jig and lifted on sticky film, and Velostat between two films. See `hardware/diy-pad/`. That route is untested; the first step is an 8 x 12 test patch.

**What this shows.** A design is not finished until it has been priced at the fab at the quantity actually needed. Every sheet here fits JLCPCB's size limit and trace rules, and the order is still not worth placing. (Principle 35 in the design doc.)
