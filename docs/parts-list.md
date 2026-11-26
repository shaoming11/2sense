# Parts list

**Status:** draft v2.20, 2026-11-25. Follows [hardware-design.md](hardware-design.md) v0.26. What has actually been bought, what it cost and where it is: [orders.md](orders.md).

Read this first:

- **This list follows the current draft of the design and changes whenever the design does.** No part here is locked in.
- **Section 1 can be ordered today.** Sections 2 and 3 wait on design work.
- **Ship-to is Canada.** Section 1 is sourced on **AliExpress, prices in CAD**, read off the cart on 2026-11-19 **[src]**. Prices and stock move, so re-check at checkout.
- Prices marked (guide) are USD from the FlexiTac guide, March 2026, not re-checked.
- **Lead times are the delivery dates AliExpress showed** where given. The rest are my estimates **[est]** and were written for the US: the Adafruit, FPC and PCB rows still need redoing for Canada (shipping time, duties).
- **TBD [n]** means the quantity hangs on open decision n in the design doc, section 7.

| Source | What comes from there | Typical lead time |
|---|---|---|
| **Adafruit** or a Canadian reseller | Velostat, compact FFC extenders | not checked for Canada |
| **Custom FPC** (JLCPCB flex) | Sensor electrodes | Build 4 to 5 days; shipping to Canada 3 to 5 business days (UPS), 2 to 4 (DHL) (the 8 to 12 day economy line is capped at a US$99 order, so not for the full pad order) **[src: JLCPCB quote calculator, 2026-11-24, no files uploaded]**. About 1.5 to 2 weeks door to door **[est: sum, plus file review and customs]** |
| **Custom PCB** (JLCPCB: the user's direction, 2026-11-24; PCBWay was the earlier plan) | Reading board | JLCPCB bare 4-layer board: build 3 to 4 days, same shipping as the FPCs **[src: JLCPCB quote calculator, 2026-11-24]**. Two-sided assembly there is "Standard PCBA", build 4 days or more **[src: JLCPCB assembly capabilities page]**; not quoted (needs Gerbers). PCBWay not quoted |
| **LCSC** or a distributor | Loose parts for the reading board (section 2) | not checked |
| **AliExpress** | Tape, laminating sheets, FFC cables and extenders, dev boards | Ordered 2026-11-20, shipped 2026-11-21, estimated delivery Dec 3 to 5 as read off the order pages 2026-11-23 **[src]** (the cart had shown Nov 26 to Dec 8) |
| **amazon.ca** | Bench tools only (third hand, flux), ordered 2026-11-22. Older listings and prices kept in the changelog history | 2 days for that order **[src]**; 2 to 9 days seen on other listings |
| **Distributor** (DigiKey / Mouser) | Anything needed fast | not checked for Canada |

**Critical path, 2026-11-25: the hand-made test pad** (`hardware/diy-pad/`), then the board. The user is not ordering flex pads (section 3) and will make pads by hand; no board is ordered before a pad works. **The board is now the hand-wired forearm board (2026-11-25, `hardware/forearm-board-wired/`, section 2), Proposed and not ready to order**: it has not been quoted, and no header or wire is chosen. The flat-cable forearm board (`hardware/forearm-board/`) is superseded and kept. The two-handed hand board (`hardware/glove-board/`) is superseded and kept. **The bench board is dropped** (user, 2026-11-24). The hand pads wait on a real check on an arm and a fab quote for tails this long (section 3). The Velostat measurement ([velostat-test.md](velostat-test.md)) matters for the board order too if the fab fits the pulldowns (section 2).
---

## 1. Order today (no design needed)

The stock board and the Arduino Nano are **not** on this list. Rev 1 reads the stock pad directly.

**Cart column:** "ordered" means the user placed the AliExpress order on 2026-11-20 (confirmed on the order pages 2026-11-23 **[src]**: six orders, C$55.36 charged in total, the same as the cart; order numbers and delivery dates are in [orders.md](orders.md)). Prices are CAD as read off the cart page before checkout **[src]** and match what was charged, except that the C$0.13 discount came off the extender order. The Velostat order at Abra is separate and its status is not confirmed.

| # | Part | Qty | Source (AliExpress item, variant) | Price | Cart | Notes |
|---|---|---|---|---|---|---|
| 1 | Stock V2 pad, top + bottom FPC (12 x 32) | 5 pairs | Custom FPC fab | ~US$2.5 / pair at ~100 units (guide), more at 5 | **not ordered** | ~2 weeks (est.). Test article for rev 1. Gerbers in `references/guide-doc/files/`. Order as flex, 0.2 mm, gold fingers yes, finger thickness 0.3 mm |
| 2 | Velostat / Linqstat sheet (Adafruit #1361) | 2 (user choice; 1 covers the design) | Abra Electronics (Montreal), code 1361-ADA | US$8.69 each, shown in stock 2026-11-19 **[src]** | **ordered from Abra** (user, 2026-11-23; waiting to ship; order details not recorded, see [orders.md](orders.md)). Earlier: in Abra cart x1 with bench tools. Cart 2026-11-20 [src]: US$67.55 subtotal + US$18.65 shipping (Purolator Ground or Canada Post, same price, 2 to 5 days) + US$11.20 tax = **US$97.40** | **One sheet is enough [calc]:** a 280 x 280 mm sheet is 784 cm², the hand needs 150 to 200 cm² and five stock pads about 77 cm² (5 x 24 x 64 mm), and the guide uses 0.05 sheet per pad. The earlier quantity of 2 was a spare. Adafruit itself is out of stock (user, 2026-11-19). DigiKey.ca: 0 in stock, C$7.35, restock date already past. Mouser.ca (485-1361): 0 in stock, C$7.13, next delivery expected 2027-02-19 [src 2026-11-20]. **Abra has a US$45.50 minimum order subtotal**, so one sheet cannot be bought alone there. eBay.ca seller bk_supply_us (Taiwan, 171 ratings): a 14 x 7 cm piece at US$6.99 + US$8.98 shipping (about C$22.90, only 98 cm², too small for the hand), and a 30 x 20 cm sheet listed from C$21.50 + C$12.88 shipping (US$14.99 + US$8.98, about C$34.38; listing says 3M/SCS, 4 mil; **delivery estimate Jan 4 to Jan 26, 2027**; last one). eBay.ca seller pandytech (France, 81 ratings, joined 2018), item 398184167778: **30 x 30 cm at EUR 15.90 + EUR 12.00 shipping, about C$43.88 [calc], delivery estimate Nov 26 to Dec 14**, last one; thickness not stated; 10 x 10 cm is EUR 7.90 + EUR 12.00. Also checked 2026-11-20 and out of stock or not taking orders: Lee's Electronic (C$9.75 listed), Newark Canada (C$6.75, 6 week lead), Pimoroni, SpikenzieLabs, Chicago Electronic Distributors, Elmwood. Caplinq (Linqstat maker) storefront timed out. RobotShop.ca: "coming soon". amazon.ca: $106.60. The AliExpress "Velostat" listing (1005013360889148) is a 0.3 mm carbon-nanotube silicone sheet at C$39.18 + C$30 shipping, **a different material, do not substitute**. Abra's page describes the sheet as 12 x 12 in, 8 mil, where Adafruit's says 11 x 11 in, 4 mil: measure the thickness on arrival, it affects the taxel resistance [2] |
| 3 | Self-adhesive laminating sheets, **A6** (4.1 x 5.8 in), 50 pack | 1 pack | 1005012144527279, A6 GLOSSY | C$7.98 | ordered | **Smaller than the guide's 9 x 12 in sheets.** A6 is 105 x 148 mm: covers the 24 x 64 mm stock pad and a finger pad, and the palm pad as designed (77.4 x 105.3 mm without its tail, design doc 4.6), leaving 14 mm of border each side and 21 mm each end [calc]. If a later palm design does not fit, tile two sheets with a butt joint placed on a masked crease line, and offset the top and bottom seams. An overlap adds a thickness step that preloads a line of taxels [est]. 10-sheet A4 packs are C$7.75 to C$8.99, mostly holographic |
| 4 | Polyimide tape, **20 mm** x 33 m | 1 roll | 1005007444574552, 20mm | C$6.72 | ordered | Seals the border of the pad sandwich (guide: "seal the border with polyimide tape"). Folded over an edge that is about 10 mm per face, enough for a 24 x 64 mm pad **[est]**. Guide used 100 mm. Other widths: 10 mm C$5.19, 25 mm C$7.59, 50 mm C$11.58 |
| 5 | Copper foil tape, **20 mm** x 10 m, double-sided conductive | 1 roll | 1005004198190390, 10 meters / 20mm | C$7.35 in cart (C$5.08 on the item page as a one-time offer) | ordered | Not part of the sensor. Makes two electrodes for the Velostat resistance measurement (decision [2]). Other widths: 5 mm C$2.05, 10 mm C$2.91, 50 mm C$11.72. Check conductivity through two overlapped strips |
| 6 | FFC cable 32 pin, 0.5 mm, **B type (reverse)**, 250 mm, 10 pcs | 1 pack | 1005004140412156 (CanHui Store, Choice), 250mm / 32P / 0.5MM / B-type(Reverse) | C$5.14, free shipping | ordered | Stock pad drive tail. Same spec as the guide's cable (32 pin, B type, 250 mm). Listing image defines B type as reverse contact and A type as same-side contact |
| 7 | FFC cable 16 pin, 0.5 mm, **A type (same side)**, 150 mm, 10 pcs | 1 pack | Same listing, 150mm / 16P / 0.5MM / A-type(Same) | C$4.21, free shipping | ordered | Stock pad sense tail. Same spec as the guide's cable (16 pin, A type, 150 mm) |
| 8a | FFC extender board, 32 pin, 0.5 mm, 2 pcs | 1 pack | 1005006659238679 (XMS Store, Choice), 32P / 0.5MM / 2PCS | C$3.39, free shipping | ordered | Replaces the guide's listing (1005001848723233, C$1.32 each but C$6.26 shipping for four boards) |
| 8b | FFC extender board, 16 pin, 0.5 mm, 2 pcs | 1 pack | Same listing, 16P / 0.5MM / 2PCS | C$2.92, free shipping | ordered | One review on the listing reports a 16 pin board arriving for a 15 pin order, so count the contacts on arrival |
| 9 | Adafruit compact FFC extenders (guide IDs 10, 11, US$0.95 each) | 0 | Adafruit #4523, #5203 | | **not needed** | **Verified against the guide 2026-11-20 [src].** Its note under the BOM: "We also provide an alternative extender from AliExpress (ID 12) that is easier to install, although it is bulkier. When ordering from AliExpress, select the 16-pin and 32-pin specifications." So 8a/8b replace these. Two more facts from Adafruit's pages: the guide's labels are swapped (#4523 is the **40** pin part, #5203 the **20** pin), and both need type A (same-side) cables, which the guide's 32 pin B type cable is not |
| 10 | STM32G431 dev board: WeAct STM32G431CBU6 core board | 2 | 1005006552207317 (WeAct Studio Official Store), STM32G431CBU6 | C$8.89 each | ordered x2 | **Decision [5] closed 2026-11-23: this is the rev 1 dev board.** USB-C on board, wired to the MCU's own USB pins **[src: `hardware/rev1-reader/README.md`]**. Firmware can probably be loaded over USB without a debug probe **[est]**. Check its pinout against `hardware/rev1-reader/pinmap.json` when it arrives (decision [9]) |
| 11 | Force reference for calibration | 0 | User's own gram scale | $0 | nothing to buy | Design doc 4.10. Press the pad on the scale and read the force off it. Check the scale's range covers a firm fingertip press |

**AliExpress order, cart total before checkout 2026-11-20 [src: cart page]: C$55.36** = C$55.49 items, less C$0.13 discount, **shipping free**, before tax. Every line is a "Choice" item.

How the shipping went away: the first cable and extender listings were cheap per piece but charged about C$9 and C$6 shipping. Free-shipping listings cost more per piece and less in total (C$63.20 to C$55.36 across both swaps). Listings checked and rejected for extenders: 1005007174948642 (no 32P), 1005005012085619 (no 16P or 32P), 1005012440311773 (C$7.70 shipping), 1005002218832165 (no 16P or 32P).

History of this order, same day: first cart on amazon.ca alone was $152.99. Trimmed to Amazon $47.93 + AliExpress C$10.56. Then everything moved to AliExpress at the user's request, which added the cables and two dev boards.

**Open (Proposed):**

- **Cables 6 and 7 may not be needed for the first bench test.** The stock pad's tails end in 0.5 mm gold fingers and the rev 1 board has 0.5 mm FFC connectors, so the pad may plug straight into the board **[est: depends on tail length and contact side, check on the Gerbers]**.
- **Not verified:** whether the extenders' connectors are top- or bottom-contact, and whether they and the A/B cable types match the gold-finger side of the stock FPC tails. Trace line 0 end to end before trusting a reading (see [kicad-pcb-guide.md](kicad-pcb-guide.md) section 3.5).

### Bench tools in the Abra cart (not design parts)

Bought alongside the Velostat to clear Abra's minimum order. Cart as read 2026-11-22 **[src]**, not bought.

| Item | Abra code | Qty | Unit price | Note |
|---|---|---|---|---|
| Velostat sheet (row 2) | 1361-ADA | 2 | $8.69 | Quantity raised to 2 by the user |
| Leaded solder, rosin core, 60/40, 0.031 in (0.8 mm), 1 lb | S031 | 1 | $36.95 | Replaced TOL-09161 (63/37, 100 g, $19.03), whose water-soluble flux core needs washing off. Rosin residue can stay on an analog board |
| Solder wick, 2.0 mm x 5 ft | DW5 | 1 | $1.53 | Quantity set by the user (was 2 on 2026-11-22 earlier) |
| Tip cleaner in container | SA-103 | 1 | $4.95 | |
| Banana to alligator test leads | TL-135-LC | 1 | $2.95 | For clipping the multimeter to the copper tape in the Velostat measurement |

Cart re-read 2026-11-22 [src]: subtotal CA$63.76 + Purolator Ground CA$17.45 = **CA$81.21**, tax not shown on the cart page. **Currency unclear:** on 2026-11-20 the site labelled these same figures USD$, on 2026-11-22 it labels them CA$. Confirm the currency at checkout. The minimum-order notice was "USD$45.50".

No longer in the cart: both helping hands (H-HANDS-DEL, 902-227) and the no-clean flux pen (836-P), removed by or at the request of the user. Board-holder options looked at, not chosen: SN-390-G clamp holder $29.75, H-HANDS-MAG magnetic frame $19.75, H-HANDS-3A table-clamp arms $28.40, 57 mm mini vise $10.97.

Removed at the user's request: desoldering pump (DP-366D, $9.95). Removed after review: WeAct ST-LINK V2.1 (PGM-ST-LINK-V2.1, $14.95, "delivery within 2-3 weeks"). A debug probe is not required to load firmware if the STM32G431's built-in USB bootloader is used through the WeAct board's USB-C and BOOT0 button **[est: check ST AN2606 and the WeAct board docs]**. It is still useful for breakpoints, so revisit if firmware debugging gets hard.

### Bench tools ordered on amazon.ca (not design parts)

**Ordered 2026-11-22**, order 702-5259524-7937814, arriving 2026-11-24 (order page read 2026-11-23 **[src]**). 2 items, $35.42, less a $2.58 coupon, plus $4.27 HST: **$37.11** charged.

| Item | ASIN | Qty | Unit price | Note |
|---|---|---|---|---|
| BEEYUIHF #923 liquid rosin flux, RMA, no-clean, 30 mL, needle tip | B0G2MQ247B | 1 | $9.59 | Needed: the board is hand-assembled (section 2), so the 0.5 mm FFC connectors and the 0603 parts are soldered by hand, and flux is what clears bridges on the connector pins. Headers and wires solder fine with rosin-core solder alone. Runny: use a small drop near the FFC connectors and clean out the contact slot with 91 to 99% IPA. Not Kester |
| QWORK third-hand station, 3x magnifier, 4 arms | (not recorded) | 1 | $25.83 | Was 2 in the cart, cut to 1 at the user's request. $2.58 coupon applied at checkout |

Solder price check on amazon.ca, same day **[src]**: MG Chemicals 60/40 no-clean 0.032 in 1/2 lb $38.55, 63/37 rosin core 1/2 lb $39.63, 63/37 no-clean 1 lb $58.48, 63/37 rosin pocket pack 0.6 oz $7.61. Abra S031 at $36.95/lb is about half the per-pound price, and it also keeps the Abra order above its minimum (without it the Abra subtotal is 26.81).

Dev board (decision [5] closed 2026-11-23):

- **WeAct STM32G431CBU6 core board**, row 10, two ordered.
- **Dropped: ST NUCLEO-G431KB.** amazon.ca listed it at $185.61 (B0GHXZHS74), a reseller markup; no distributor price was checked. It has a built-in debugger, which the WeAct board lacks (see the debug probe row in section 2).
- The generated reader board has no USB-C of its own. It uses the WeAct board's connector (design doc 4.13).

---

## 2. Forearm board, hand-wired (drawn, Proposed, not ready to order)

Rebuilt from `hardware/forearm-board-wired/fab/bom.csv` **[src]**. One board design for either arm; one board per arm. It reads one hand's six hand-made pads through 237 soldered wires. **Nothing here is priced, checked for stock or ordered.** Do not order until a hand-made pad works and the open items in `hardware/forearm-board-wired/README.md` are dealt with.

| Ref | Part | Qty per board | Source | Notes |
|---|---|---|---|---|
| | Forearm board, bare PCB, 60 x 126.4 mm plain rectangle, 4 layers, 1.6 mm, four 3.2 mm mounting holes | board count not set | JLCPCB (user's direction, 2026-11-24). **Not quoted at this size** | 0.15 mm clearance rule, 0.5 mm vias with 0.3 mm holes **[src: `fab/drc-report.txt`, `geom.py`]**. Gerbers are not exported yet, on purpose |
| J1 to J7 | 2 x 20 rows of 1.0 mm holes at 2.54 mm | 7 positions | nothing has to be bought to use them | A wire can be soldered straight in. Optional, not chosen, not priced: 2 x 20 pin headers, or shrouded headers with 40-way ribbon cable and plugs. See design doc decision 10 |
| U1 to U4 | 74HC595 shift register, TSSOP-16 | 4 | e.g. TI `SN74HC595PWR` (active) **[src]** | Underside |
| U5 to U8 | 74HC4067 16:1 mux, TSSOP-24 | 4 | e.g. TI `CD74HC4067PWR` (active) or Nexperia `74HC4067PW` (LCSC C179326) **[src]** | Underside |
| R1 to R56 | Pulldown, 0402 | 56 | not chosen | Value **TBD [2]**, 10k placeholder **[src: `bom.csv`]**. Decide the value from the Velostat test ([velostat-test.md](velostat-test.md)) before a fab-assembled order, or leave them off and fit them later |
| R57 | 10k, 0402 | 1 | not chosen | Pull-up on the driver output enable |
| C1 to C8 | 100n, 0402 | 8 | not chosen | One per chip |
| C9 | 10u, 0603 | 1 | not chosen | Bulk |
| (for A1) | 2x12 female pin socket, 2.54 mm | 2 | not chosen | The WeAct board plugs into these, top face |
| A1 | WeAct STM32G431CBU6 core board | 1 | section 1 row 10 | **ordered x2** (one per arm). Must be the short board with two double-row headers |
| | Wire from the pads to the board | 237 lengths for one hand **[calc: `fab/board-check-log.txt`]** | the user has 24 AWG wire (2026-11-25; amount, solid or stranded not recorded) | Length per wire not worked out: pad to forearm |
| | USB-C data cable | 1 | not chosen | Plugs into the WeAct board; leaves toward the elbow |
| | Solder, flux, isopropyl alcohol | | flux and a third hand are among the bench tools already bought (section 1); the rest not sourced | For the wires and headers |

**No flat-cable sockets.** The fourteen `THD0515` sockets of the flat-cable board are gone, and with them the 16 pin socket that had only 89 in stock.

**Bracelet hardware** (`hardware/bracelet/`). **The tray and guide bar there fit the superseded flat-cable board, not this one; a holder for the hand-wired board is not drawn.** The fasteners and straps below would carry over. All **[est]**, no prices, none sourced:

| Part | Qty per arm | Notes |
|---|---|---|
| 3D-printed tray and tail guide bar | 1 + 1 | `tray.stl`, `tail-guide-bar.stl`. Printed by the user. Filament not chosen |
| M3 socket head screw kit, black, with nuts and washers (Muyaps, 420 pieces: 20 each of 6, 8, 10, 12, 16, 20, 25 mm; 140 nuts; 140 washers; hex key) | 1 kit | amazon.ca B0GTKB7BGR, C$12.99, in stock, two-day delivery on 2026-11-24 **[src: listing]**. **The user's pick; not recorded as ordered.** Used: 2 x M3 x 8 (elbow end), 2 x M3 x 12 (wrist end, through the guide bar), 4 nuts in pockets under the tray, 4 washers |
| Straps, 20 mm wide | 2 | Through the four 3 x 22 mm lug slots |
| Foam or fabric strip | 1 | Under the tray: the underside is flat and a forearm is not |

**For two arms:** two boards, two modules (two are ordered), two cables, two sets of bracelet parts. The pads are the same designs for both hands, so the pad order doubles.

**JLCPCB check, 2026-11-24, made for the flat-cable board (58 x 112.5 mm, parts on both faces). The hand-wired board is larger and has parts on one face; it has not been quoted, and the socket rows below no longer apply.** (quote calculator and parts library, read in a browser; no files uploaded, nothing ordered, prices in US$ before coupons, tax and duty) **[src]**:

| Item | Finding |
|---|---|
| Bare board, 58 x 112.5 mm, 4 layers, 1.6 mm, 5 pieces | US$29.10 with 0.3 mm minimum via holes, at the calculator's default surface finish (ENIG not priced); **US$66.89 with 0.2 mm holes** (adds a via-size fee of 17.35, a forced 4-wire test of 16.97 and a material fee of 3.47). **Changed the same day (user agreed):** the board now has 0.3 mm holes in the same 0.5 mm vias (JLCPCB asks for a via 0.1 mm larger than its hole, 0.15 preferred). No copper moved; rebuilt, rule check 0 errors, all other checks pass **[src: `fab/` logs]** |
| Two-sided assembly | Only "Standard PCBA" places parts on both faces. It needs edge rails and fiducials and lists a minimum single-board size of 70 x 70 mm; the board is 58 mm wide, so it needs rails or a panel to reach 70 **[est: how]**. Smallest part 01005, IC pitch 0.35 mm: the 0402s and the 0.5 mm sockets are inside that. Price needs Gerbers and is not known |
| Stock and unit price at 1 piece | `THD0515-32CL-SN` C283153: 471, $0.198. `THD0515-08CL-SN` C283141: 1,943, $0.138. `THD0515-16CL-SN` C283147: **89**, $0.158. `SN74HC595PWR` C273642: 149,205, $0.123. `74HC4067PW,118` C179326: 21,365, $0.418 (`CD74HC4067PWR` C47361296: 183, $1.60). All are listed as "Extended" parts; what that adds at assembly was not read |
| STM32 module | Not a JLCPCB part (the only WeAct listing is an H723 board, stock 0, customer-supplied). The WeAct G431 board is ordered from AliExpress (see [orders.md](orders.md)) and plugs into two header sockets, which are not looked up here |

**Assembly (open, Proposed: let the fab place the underside parts; the user solders the wires or headers).** Eight 0.65 mm chips and 66 small parts, all on the underside of the hand-wired board, are not a first hand-soldered job. The through-hole rows are. No assembly quote has been taken; whether one-sided assembly qualifies for the cheaper service at this board size was not read.

**A part-number finding (2026-11-24):** LCSC C2856801, which this list and the bench board's BOM gave for the TXGA `FFC05001-16SBB124W5M`, is in fact XUNPU `FPC-05F-16PH20` **[src: LCSC product page]**. The two have different land patterns. The forearm board does not use either. No LCSC number was found for the TXGA part.

**Superseded:** the flat-cable forearm board (`hardware/forearm-board/`: 7 x 32 pin, 1 x 16 pin and 6 x 8 pin `THD0515` sockets, R1 to R65; its own `fab/bom.csv` still lists them), the two-handed hand board (`hardware/glove-board/`: 8 + 8 sockets, five muxes, R1 to R80, 80.8 x 68 mm; its parts table is replaced by the one above) and the earlier right-hand board. **Dropped:** the bench reader board (`hardware/rev1-reader/`); the folder's own `fab/bom.csv` still lists its parts. The hand board is the only design that reads two stock pads at once, so it is worth keeping if that matters.

---

## 3. Hand pads as flex circuits (set aside 2026-11-25, not planned)

**The user is not ordering these** after pricing them (about US$140 to 176 for one cut-apart sheet of five, about US$450 as separate orders; [notebook.md](notebook.md)). The pads are to be made by hand: `hardware/diy-pad/`, untested, materials in section 4 step 3. The table is kept because the designs stay in the repo as the reference for where the sensing points are, and because the tails described here fit only the flat-cable board.

| Part | Qty per hand | Source | Lead (est.) | Notes |
|---|---|---|---|---|
| Long finger pad, top + bottom FPC (32 x 8, 2.5 x 2 mm pitch, 81.6 x 22.7 mm body) | 3 (index, middle, ring) | Custom FPC | ~2 weeks (est.) | `hardware/fpc/build/finger_long__*_gerber.zip`. 32 pin drive tail **290 mm**, 8 pin sense tail **300 mm**. Not ordered |
| Thumb pad, top + bottom FPC (same 32 x 8 matrix and body) | 1 (thumb) | Custom FPC | ~2 weeks (est.) | `thumb__*_gerber.zip`. Tails **200 / 210 mm**. Own design again since 2026-11-24 |
| Short finger pad, top + bottom FPC (28 x 8, 2.5 x 2 mm pitch, 71.6 x 21.9 mm body) | 1 (little) | Custom FPC | ~2 weeks (est.) | `finger_short__*_gerber.zip`. 32 pin drive tail 290 mm, 8 pin sense tail 300 mm |
| Palm pad, top + bottom FPC (25 x 16, 4 x 4.5 mm pitch, 77.4 x 105.3 mm body) | 1 | Custom FPC | ~2 weeks (est.) | `palm__*_gerber.zip`. 32 pin drive tail **280 mm**, 16 pin sense tail **290 mm**. Largest panel, expect a higher unit price. US$58.92 for 5 by size alone **[src: JLCPCB calculator, 2026-11-24]**; files not reviewed |
| FFC cables, 0.5 mm | 0 for the hand **(agreed [6])** | | | The hand pads' tails plug straight into the forearm board (design doc 4.12, 4.16). The cables in section 1 rows 6 and 7 carry the stock pad to the board's palm sockets |
| FFC extenders | 0 for the hand **(agreed [6])** | | | Same reason. The two of each already ordered (rows 8a, 8b) cover the stock pad |
| Glove: Coyaho white cotton, one size, 21.8 cm long | 1 of the 3 pairs | amazon.ca B07ZMXNCQ5 | **owned** (bought 2026-10-29, user) | **$14.99 paid** before tax, order 702-3307237-1509807, delivered 2026-11-01 (order page read 2026-11-23 **[src]**). The listing showed C$9.00 for 3 pairs on 2026-11-22 **[src]**. Cotton and polyester, no size chart. Pad attachment proposed in design doc 4.6 |

**Not ready to order.** The pads pass `hardware/forearm-board/check_pads.py` against the drawn board (95 checks: contacts, faces, sockets, every taxel reachable, 1,648 taxels on each hand **[src]**), and the 8 pin socket is chosen (`THD0515-08CL-SN`, takes a 4.5 mm tail **[src]**). Still waiting on: a real check on an arm (the user's decision of 2026-11-24 is simulation only, which has limits), the palm tail's new fold, and a fab quote. **No fab has been asked about tails 200 to 300 mm long.**

Four designs, eight FPC files (top and bottom of each). With the longer tails the outlines run from 222.7 mm (thumb drive sheet) to 395.3 mm (palm sense sheet) **[src: `hardware/fpc/build/summary.json`]**; the generator reports the fab's outline limit as 234 x 490 mm **[src: comment in `hardware/fpc/generate.py`]**. The generator's own 200 mm tail cap was lifted for this (`TAIL_CAP_MM`).

**JLCPCB check, 2026-11-24** **[src: flex capabilities page and quote calculator; no files uploaded]**: the regular size limit for flex is 234 x 490 mm (250 x 600 with rails, by arrangement), and the longest sheet here is 77.4 x 395.3 mm, so every sheet fits. Quoted by size only, 2 layers, 0.2 mm, gold fingers 0.3 mm, 0.1 mm polyimide stiffener, 5 pieces: **US$58.92** for a 78 x 396 mm sheet (palm) and **US$55.26** for 82 x 323 mm (finger). Eight sheets at about that is roughly US$450 **[est: thumb and little finger not quoted]** plus shipping (US$25.99 UPS for one sheet's parcel; a combined parcel was not quoted). Build 4 to 5 days. At 0.2 mm the calculator fixes the copper at 1 oz, whose stated minimum trace and gap is 4 mil (0.1016 mm); the pads' fan-out is 0.127 mm **[src: `ORDER_NOTES.txt`]**, inside it. The calculator notes that with files from software other than EasyEDA the stiffener is not detected and goes to manual review. **Still not known:** whether their engineers accept the drawn files, in particular the long coverlay openings; that review happens only after files are uploaded.

Order options, from the generator's `ORDER_NOTES.txt` (inside each `*__project_review_bundle.zip`) **[src]**. It is written for JLCPCB's flex service; another fab needs the same things asked for in its own form:

| Option | Value |
|---|---|
| Type | Flexible PCB, 2 layer, 0.2 mm finished thickness (the bottom copper layer is empty) |
| Copper | 1 oz |
| Surface finish | ENIG |
| Gold fingers | Yes, gold finger thickness 0.3 mm |
| Stiffener | Polyimide 0.1 mm on the bottom side under the contacts (it is a layer in the Gerbers; check the fab detects it) |
| Outline tolerance | ±0.05 mm, a special request. The default ±0.1 mm is wider than the 32 pin connector's ±0.07 mm allowance on tail width |
| Each file | Uploaded as its own order, eight in all (four designs, top and bottom) |

Beyond the guide's four settings, the stiffener and the outline tolerance are the two that are easy to miss. **Fab review risk:** the coverlay openings are up to 98.6 mm long against JLCPCB's general 20 mm guidance (design doc 4.6; read before the tails were lengthened, not re-read). Not quoted, and not confirmed that any fab will build them as drawn.

Fabs usually have a minimum of about 5 pieces (est.), so one order should cover spares and a second hand. Velostat, laminating sheets and tape come from section 1.

Optional: a desktop cutter (Silhouette Cameo 5). The paper uses one to cut Velostat and laminate. Scissors work for a first build.

---

## 4. Order sequence

1. **Done:** AliExpress order (2026-11-20, due Dec 3 to 5), amazon.ca bench tools (2026-11-22), Velostat from Abra (user, 2026-11-23, waiting to ship). Run the arrival checks in [orders.md](orders.md).
2. **Can go now:** the stock pad FPCs, from the guide's Gerbers (`scripts/fetch_refs.sh` restores them). Not quoted.
3. **Next: the hand-made test pad** (`hardware/diy-pad/`). The jig is at the Rapid Prototyping Centre for cutting (sent 2026-11-25). Still to get: sticky film and baking paper. Measure the patch when it is built.
4. **Before the board is ordered:** a pad that works; the Velostat test ([velostat-test.md](velostat-test.md)); a choice of wire, header or ribbon (design doc decision 10); a quote for the 60 x 126.4 mm board with the underside assembled; load the firmware test pattern when the STM32 arrives (due Dec 5).
5. **Not planned:** the hand pad FPCs (section 3). Priced 2026-11-25 and set aside by the user ([notebook.md](notebook.md)).
6. **Any time:** measure the Velostat when it arrives. It sets the pulldown value, which has to be known before a fab-assembled board is ordered. Procedure: [velostat-test.md](velostat-test.md).

## 5. Changelog

- **v2.20, 2026-11-25:** follows design doc v0.26. Section 2 is now the hand-wired forearm board (from `hardware/forearm-board-wired/fab/bom.csv`): no sockets, seven 2 x 20 hole rows, 56 pulldowns, everything small on the underside, 60 x 126.4 mm; wire added as a line with no quantity bought. The JLCPCB board figures are marked as belonging to the flat-cable board. Order sequence: the test pad comes first, flex pads not planned. No prices or lead times added. Nothing ordered changed.
- **v2.19, 2026-11-24:** board via holes changed to 0.3 mm (user agreed), which takes the bare-board price at JLCPCB to the US$29.10 figure.
- **v2.18, 2026-11-24:** JLCPCB checked in a browser (no files uploaded, nothing ordered): flex size limit and by-size quotes for the pads, build and shipping times to Canada, bare-board price with 0.2 and 0.3 mm via holes, two-sided assembly rules, stock and prices of the sockets and chips, LCSC number for the 16 pin socket.
- **v2.17, 2026-11-24:** bracelet fasteners are M3 machine screws with nuts and washers from the kit the user picked (was M2.5 self-tapping); board holes 3.2 mm; nut pockets under the tray.
- **v2.16, 2026-11-24:** follows design doc v0.23. Section 2 is now the forearm board (from `hardware/forearm-board/fab/bom.csv`): 7 x 32 pin, 1 x 16 pin and 6 x 8 pin sockets, 4 drivers, 4 muxes, 64 pulldowns and a pull-up, 8 x 100n, 1 x 10u, two header sockets. Bracelet hardware added as [est] items with no prices (M3 screws 2 x 10 mm and 2 x 6 mm, two 20 mm straps, a foam strip). Section 3: four pad designs, new tail lengths, thumb back as its own design. No prices or lead times added. Nothing ordered changed.
- **v2.15, 2026-11-24:** section 2 redone for the two-handed glove board: 8 + 8 sockets, five muxes, 80 pulldowns, parts on both faces, USB toward the wrist. The right-hand board's table is superseded.
- **v2.14, 2026-11-24:** follows design doc v0.20. Section 2 is now the drawn glove board (THD0515 sockets in three sizes, TSSOP chips, 0402 passives); the bench board and its parts are dropped (user: ignore all other designs). LCSC C2856801 found to be a XUNPU part, not the TXGA part named here. Order sequence rewritten. Velostat marked ordered.
- **v2.13, 2026-11-23:** final review. Section 2 gains the short list for the SO-101 build of the bench board (two stock pads), which the heading still called "will not be ordered". New, Proposed: M3 standoffs (J6 is on the back), isopropyl alcohol, and 16 pulldowns per used mux in place of 12.
- **v2.12, 2026-11-23:** follows design doc v0.17. The thumb wears a long finger pad: four long pads per hand, no thumb design, three designs and six FPC files in all.
- **v2.11, 2026-11-23 (superseded by v2.12):** follows design doc v0.16. Thumb pad redrawn in the finger layout; tails 150 / 160 mm. On every pad but the palm the `*__bottom_fpc_gerber.zip` is now the drive board. **Proposed:** reuse the short finger pad for the thumb and order three designs, not four.
- **v2.10, 2026-11-23:** follows design doc v0.15. No part changes. The palm pad's stack order is back to the original: its `*__top_fpc_gerber.zip` is the drive board again. Only the thumb keeps the swap noted in v2.9.
- **v2.9, 2026-11-23:** follows design doc v0.14. No part changes. On the thumb and palm pads the `*__top_fpc_gerber.zip` file is now the sense board and `*__bottom_fpc_gerber.zip` the drive board, as on the finger pads.
- **v2.8, 2026-11-23:** decision [6] agreed: glove board, bench board not ordered. Section 2 now leads with the connector counts for the glove board (six 32 pin, one 16 pin, five 8 pin, the 8 pin part not chosen). Section 3: digit sense tails are 8 pin. Order sequence rewritten.
- **v2.7, 2026-11-23:** review pass, follows design doc v0.12. Order sequence and critical path no longer read as if the bench board goes out next: both custom orders wait on decision [6]. Section 3 gains the generator's FPC order options (stiffener, outline tolerance) and the coverlay-opening risk. Flux note corrected for hand assembly. Test-point row corrected.

- **v2.6, 2026-11-23:** merged the reader-board session's rebuild of section 2 (per-reference BOM table) with the hand-pad changes below. Follows design doc v0.11. Capacitor rows checked against the board's `fab/bom.csv`.
- **v2.5, 2026-11-23:** section 2 now follows the generated reader board's BOM: PCBWay bare boards, hand assembly, 64 pulldowns, two 32 pin and four 16 pin connectors, no USB-C part. Dev board choice closed.
- **v2.4, 2026-11-23:** hand pads now have long tails that plug straight into the board (design doc 4.12), so the hand needs no extenders or FFC cables. Those stay for the stock pad only.
- **v2.3, 2026-11-23:** hand pads resized to the user's hand after a paper try-on (design doc v0.8): section 3 sizes updated, thumb tails now 70 and 80 mm.
- **v2.3 (reader-board session, merged in at v2.6), 2026-11-23:** Section 2 rebuilt from the generated board's BOM: bare board from PCBWay, hand assembly, every part bought loose. 64 pulldowns, 2 + 4 FFC connectors. USB-C receptacle, VDDA filter parts and fab assembly removed.
- **v2.2, 2026-11-23:** follows design doc v0.7. Dev board decision [5] closed on the WeAct STM32G431CBU6 already ordered; Nucleo dropped. Debug probe row set to 0 for now. Socket assembly estimate redone for 48 pins.
- **v2.1, 2026-11-23:** order pages read. New [orders.md](orders.md) tracks order numbers, charged totals, delivery dates and arrival checks. AliExpress total confirmed at C$55.36, delivery now Dec 3 to 5. amazon.ca bench cart is bought ($37.11, coupon was $2.58 not $2.59). Glove price corrected to the $14.99 paid.
- **v2.0, 2026-11-22:** hand pads designed: section 3 now lists the four real designs with sizes and Gerber paths. Glove recorded as owned. Board connectors become six 32 + 16 pin pairs (proposed), pulldowns 62 → 56.
- **v1.9, 2026-11-22:** dev-board pin sockets move to fab assembly.
- **v1.8, 2026-11-22:** Added the amazon.ca bench cart: BEEYUIHF liquid flux (flux returns, as liquid rather than the Abra pen) and the helping hands (cut from 2 to 1). Solder price comparison with Abra.
- **v1.7, 2026-11-22:** Abra cart re-read: wick down to 1, total CA$81.21 before tax. Soldering kit reviewed against what the user owns (iron, stand, pump, solder, multimeter; helping hands from amazon.ca).
- **v1.6, 2026-11-22:** solder swapped to rosin core (S031). Abra cart 82.74 before tax.
- **v1.5, 2026-11-22:** Abra cart re-read: flux pen out, solder back in, helping hands gone, Velostat x2 and wick x4 by the user. Currency label on the site changed from USD to CAD with the same figures.
- **v1.4, 2026-11-20:** Velostat goes through Abra with a bench-tools basket (US$97.40 in cart). Debug probe dropped from the order.
- **v1.3, 2026-11-20:** second Velostat sweep: six more shops out of stock, one eBay seller in France with December delivery.
- **v1.2, 2026-11-20:** Velostat sources widened: Mouser.ca backordered to Feb 2027, Abra minimum order found, eBay listings recorded.
- **v1.1, 2026-11-20:** AliExpress order placed by the user. Rows 3 to 8b and 10 marked ordered.
- **v1.0, 2026-11-20:** extenders moved to a free-shipping listing, cart C$55.36 with no shipping. Row 9 (Adafruit extenders) closed as not needed after reading the guide's own note.
- **v0.9, 2026-11-20:** cables moved to a free-shipping listing that also matches the guide's lengths and A/B types. Cart C$59.74.
- **v0.8, 2026-11-20:** both tapes swapped from 50 mm to 20 mm, cart now C$63.20. Noted what each tape is for.
- **v0.7, 2026-11-20:** Velostat quantity 2 to 1, one sheet covers the hand and the stock pads several times over. Abra shipping read off the cart.
- **v0.6, 2026-11-19:** user has a gram scale, so row 11 buys nothing. Adafruit is out of stock on Velostat: re-sourced to Abra Electronics after checking DigiKey.ca, RobotShop.ca and AliExpress.
- **v0.5, 2026-11-19:** everything moved to one AliExpress cart at the user's request (C$74.44 with shipping), amazon.ca cart emptied. Adds FFC cables and two WeAct STM32G431CBU6 boards (Proposed, decision [5] open). Laminating sheets are now A6. Amazon listings from v0.3/v0.4: laminating B0CKZ3PXN5 $14.99, polyimide 50 mm B07FDW9PXX $24.15, copper tape B083JWRW4L $8.79, extenders B07SSF68NV $9.89 and B0F4D1VHDR $14.21, cables B0FKBLGWZX $10.19 and B07RWF5D83 $11.49, weights B0B5LWS45B $21.99.
- **v0.4, 2026-11-19:** cart trimmed after the first one came to $152.99. Amazon keeps laminating sheets, copper tape and a 50 mm polyimide roll ($47.93). Extenders moved to the guide's AliExpress listing (C$10.56 with shipping). FFC cables and the force reference are unsourced again, pending type, length and whether the bench test needs them. "Cheaper ways" table folded into section 1.
- **v0.3, 2026-11-19:** ship-to is Canada. Section 1 re-sourced on amazon.ca with listings, CAD prices and delivery dates read off the site. AliExpress extenders replaced by Amazon 16 and 32 pin boards. Adafruit 20/40 pin extenders proposed for removal. Velostat and the dev board stay off Amazon (price, delivery). Copper tape and weights now have listings. Added a "cheaper ways" table after the cart came to $153: AliExpress extender price read off the site.
- **v0.2, 2026-11-19:** stock board and Arduino Nano removed. Stock pads kept as the rev 1 test article. Rev 1 board gains a stock-pad port. Reorganised by when each group can be ordered.
- **v0.1, 2026-11-19:** first draft.
