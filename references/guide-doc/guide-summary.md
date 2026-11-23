# FlexiTac Hardware Fabrication Guide (summary)

Source: <https://docs.google.com/document/d/1bvz6AL7BUkhj4Dj7n9DFXTjnGIX4-ziN8-smiCKpVZU> (Huang & Li, Columbia, March 2026). Read 2026-11-19.
The linked Gerbers, schematics and BOMs are in `files/` (run `scripts/fetch_refs.sh`).

## Their bill of materials

| ID | Part | Qty per sensor | Source | Price |
|---|---|---|---|---|
| 1 | Top + bottom FPC | 1 pair | FPC service | $2.5 |
| 2 | Polyimide tape, 4 in x 108 ft | 0.01 | Amazon (B07N4QTXWS) | $21.98 / roll |
| 3 | Velostat / Linqstat sheet | 0.05 | Adafruit #1361 | $4.95 / sheet |
| 4 | Adhesive laminating sheets | 0.01 | Amazon (a.co/d/02y7MDdy) | $6.29 / pack |
| 5 | Readout PCB, assembled | 1 | PCB service | $5 |
| 6 | Arduino Nano (A000005) | 1 | Amazon (B0097AU5OU) | $25.10 |
| 7 | FFC cable, 32 pin, 0.5 mm | 1 | Amazon (a.co/d/0aJnyShh) | $5.09 / 5 |
| 8 | FFC cable, 16 pin, 0.5 mm | 1 | Amazon (B07RWF5D83) | $6.09 / 5 |
| 9 | Mini USB cable | 1 | Amazon (B091SQKMQK) | $11.99 / 2 |
| 10 | 20 pin FFC extender | 1 | Adafruit #4523 | $0.95 |
| 11 | 40 pin FFC extender | 1 | Adafruit #5203 | $0.95 |
| 12 | FFC extender, easier to install (order the 16 and 32 pin versions) | 2 | AliExpress (item 3256801662408481) | $0.55 to 0.88 |

Group totals as written in the guide: sensor ~$4, readout board ~$30, tools and others ~$10.

Note on 10 to 12: the Adafruit extenders are compact but need careful alignment. The AliExpress one is bulkier and easier.

## Fabrication, in their words

- Pad assembly takes under 3 minutes: stick each FPC to a pre-cut laminating sheet (align corners), put Velostat between them, seal the border with polyimide tape, push the gold fingers into the extender, FFC cable to the board.
- FPC order: upload Gerber, choose "Flex", **flexible PCB thickness 0.2 mm**, **gold fingers: yes, gold finger thickness 0.3 mm**. About $2.57 per pair at 100 units.
- Reading board order: upload Gerber, choose "PCB Assembly Bottom", upload BOM and pick-and-place, check the 3D render. Price shown is for 5 units, **delivery about one week**.
- The "Troubleshooting" section is empty.
