# Orders

**Status:** as read 2026-11-23 off the AliExpress and amazon.ca order pages **[src]**. Sums are **[calc]**.

What this file is: the record of what has actually been bought for this project, what it cost, where it is and what to check when it lands. [parts-list.md](parts-list.md) says what the design needs; this file says what was paid for.

**Coverage.** AliExpress: the first page of the order list, back to 2026-11-07. amazon.ca: "past 3 months". Anything older, and anything bought elsewhere (Abra, a PCB or FPC fab, eBay), is not on those pages and is only here if someone told me.

**To refresh:** re-read the two order pages, update the Status and Received columns, and change the "as read" date above.

## Summary

| Store | Orders | Paid | State |
|---|---|---|---|
| AliExpress | 6 (one checkout, 2026-11-20) | **C$55.36** [calc], no tax line shown | all shipped 2026-11-21, in transit, due Dec 3 to 5 |
| amazon.ca | 1 (2026-11-22) | **$37.11** incl. $4.27 HST | arriving 2026-11-24 |
| amazon.ca | gloves, one line of a larger 2026-10-29 order | $14.99 before tax | delivered 2026-11-01 |

Spent on confirmed project lines: C$55.36 + $37.11 + $14.99 before tax on the gloves **[calc]**. The shared bench tools in section 3 are not in that figure.

## 1. AliExpress, checkout of 2026-11-20

Paid 2026-11-20, all six shipped 2026-11-21. Tracking on every one, as read 2026-11-23: "Your package arrived at the origin airport. Awaiting transit." AliExpress refunds if not delivered by **2026-12-26**, and gives a C$1 coupon per order if it is late past the ETA.

| Order no. | Item (variant) | Qty | Paid | Parts-list row | ETA | Received | Check on arrival |
|---|---|---|---|---|---|---|---|
| 8215915628138917 | Copper foil tape, double-sided conductive (10 m, 20 mm). VZOSTUP Official Store | 1 | C$7.35 | 5 | Dec 3 | no | Conductivity through two overlapped strips (is the adhesive conductive?) |
| 8215915628158917 | Self-adhesive laminating sheets, 50 pack (A6 glossy). ESHANG STICKER Store | 1 | C$7.98 | 3 | Dec 4 | no | Sheet size is 105 x 148 mm. Count is 50 |
| 8215915628208917 | Polyimide tape, 33 m (20 mm). Tempered Store | 1 | C$6.72 | 4 | Dec 5 | no | Width is 20 mm |
| 8215915628228917 | WeAct STM32G431CBU6 core board. WeAct Studio Official Store | 2 | C$17.78 (C$8.89 each) | 10 | Dec 5 | no | Chip marking reads STM32G431CBU6, not G474. Powers up over USB-C; should show as a DFU device with BOOT0 held **[est, not checked against WeAct's docs]**, and may not show up as anything without it. Pinout against the pin map (decision [9]) |
| 8215915628248917 | FFC cable 16 pin, 0.5 mm, A type (same side), 150 mm, 10 pcs. CanHui Enterprise Store | 1 | C$4.21 | 7 | Dec 5 | no | Count the conductors (16). Contacts on the same face at both ends |
| (same order) | FFC cable 32 pin, 0.5 mm, B type (reverse), 250 mm, 10 pcs | 1 | C$5.14 | 6 | Dec 5 | no | Count the conductors (32). Contacts on opposite faces |
| 8215915628178917 | FFC extender board 32 pin, 0.5 mm, 2 pcs. XMS Store | 1 | C$3.39 | 8a | Dec 5 | no | Count the contacts. Top- or bottom-contact connectors? |
| (same order) | FFC extender board 16 pin, 0.5 mm, 2 pcs | 1 | C$2.92 | 8b | Dec 5 | no | Count the contacts: a review reports 16 pin sent for a 15 pin order, so mix-ups happen |

Order totals: 7.35 + 7.98 + 6.72 + 17.78 + 9.35 + 6.18 = **C$55.36** [calc], which matches the cart total recorded before checkout. The extender order's lines add to C$6.31 and it was charged C$6.18: the C$0.13 discount landed there. Shipping was free on every order.

## 2. amazon.ca

### Order 702-5259524-7937814, placed 2026-11-22

Status as read 2026-11-23: "Arriving tomorrow" (2026-11-24). Bench tools, not design parts.

| Item | Qty | Price | Parts-list row | Received | Check on arrival |
|---|---|---|---|---|---|
| QWORK third-hand station, 3x magnifier, 4 arms | 1 | $25.83 | bench tools (amazon.ca) | no | |
| BEEYUIHF liquid rosin flux, no-clean, 30 mL | 1 | $9.59 | bench tools (amazon.ca) | no | Bottle sealed, not leaking |

Items $35.42, coupon -$2.58, HST $4.27, shipping free: **$37.11**.

### Order 702-3307237-1509807, placed 2026-10-29 (project line only)

| Item | Qty | Price | Parts-list row | Received |
|---|---|---|---|---|
| Coyaho white cotton gloves, 3 pairs | 1 | $14.99 before tax | section 3, glove | **yes**, delivered 2026-11-01 |

The rest of this order is in section 3.

## 3. Unconfirmed: bench tools and supplies that may or may not count

These were bought before the parts list existed and are not named in it, apart from the note that the user already owns an iron, stand, pump, solder and multimeter. I have not assigned them to this project. All delivered 2026-11-01.

Order 702-3307237-1509807 (2026-10-29), whole order $198.32 + $25.79 HST = $224.11:

| Item | Qty | Price |
|---|---|---|
| HANDSKIT 60 W soldering iron kit (stand, pump, tweezers) | 1 | $23.99 |
| AstroAI digital multimeter, 2000 counts | 1 | $21.99 |
| TOWOT 63/37 rosin core solder, 0.8 mm, 50 g | 1 | $12.99 |
| TOWOT solder wick 10 ft + no-clean flux paste 10 cc | 1 | $14.99 |
| Female header 1 x 40, 2.54 mm, 10 pcs | 1 | $11.99 |
| Fermerry 26 AWG silicone wire kit, 6 colours | 1 | $26.69 |
| FanLyDao heat shrink assortment, 560 pcs | 1 | $10.39 |
| EEMB 3.7 V LiPo, 1100 mAh, JST 2.0 | 2 | $18.78 each |
| Hook and loop strips, adhesive, 1 x 4 in, 18 sets | 1 | $6.99 |
| E6000 Plus clear glue, 26.6 mL | 1 | $15.75 |

Order 702-0395231-0341054 (2026-10-29): DOWELL 22 to 30 AWG wire stripper, $21.60 total.

## 4. Not ordered, or not visible on these pages

| Part | Parts-list row | State |
|---|---|---|
| Stock V2 pad FPCs, 5 pairs | 1 | **not ordered**. Slowest item, about 2 weeks [est] |
| Velostat x2 + solder, wick, tip cleaner, test leads at Abra Electronics | 2 and the Abra bench table | **ordered from Abra, waiting to ship** (user, 2026-11-23). Order number, date, charged total and the exact contents are not recorded: the last cart seen (2026-11-22) was 2 Velostat sheets, solder, wick, tip cleaner and test leads. Abra is not one of the two pages read. On arrival: measure the sheet's thickness (Abra's page says 8 mil, Adafruit's 4 mil) |
| Rev 1 reading board (PCBWay bare board) and its loose parts | section 2 | not ordered. The bench board is dropped (user, 2026-11-24). The glove board is drawn (`hardware/glove-board/`, Proposed) and is not ready to order: parts in parts-list section 2 |
| Hand pad FPCs | section 3 | not ordered, waiting on a paper try-on of the glove board and tails, and a fab quote |

## 5. Left out as not this project

Seen on the same pages and assumed to belong to something else (drone or robot parts). Say so if any of these are for the glove.

- AliExpress, 2026-11-07: battery straps, 4S LiPo packs, LiPo safety bag, XT60 smoke stopper.
- amazon.ca, 2026-11-07: servo driver board, 14 AWG and 22 AWG wire, inline fuse holders, 45 A 4-in-1 ESC, M12 battery adapter, 5 V UBECs, TF-Luna lidar.
- amazon.ca, 2026-11-17: M2 screw assortment, **cancelled**, not charged.

## Changelog

- **2026-11-24:** bench board dropped, glove board drawn; section 4 rows updated. Nothing new ordered.
- **2026-11-23 (later):** Velostat marked ordered from Abra on the user's word; details not recorded.
- **2026-11-23:** first version, read from the AliExpress and amazon.ca order pages.
