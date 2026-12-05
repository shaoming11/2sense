# Handoff: where the project stands

**Last updated 2026-11-30** (printed-pad quote drawing added; the state below is otherwise as of 2026-11-25 to 27). Update this file at the end of any session that changes the state below, and change the date.

Read this first, then [hardware-design.md](hardware-design.md) for the reasoning. `CLAUDE.md` has the working rules.

## State, 2026-11-25 (this section wins over everything below)

**The user is not using flex circuits for the pads** (decided 2026-11-25 after the JLCPCB quotes; write-up in [notebook.md](notebook.md)). The pads are to be made by hand: bare wires as the stripes, Velostat between two sticky films, each wire running on to the board. That route is untested.

**The board is redrawn for hand-wired pads: `hardware/forearm-board-wired/`** (read its README). Proposed, do not order. The user agreed to plain 2.54 mm holes in place of the sockets, and to redrawing now instead of after the pad test.
- **What it is [src: its README, `fab/` logs]:** 60 x 126.4 mm (2 mm wider, 13.9 mm longer than the flat-cable board), 4 layers. Seven identical 2 x 20 rows of 1.0 mm holes, J1 at the wrist end to J7. On every row pins 1 to 4 and 37 to 40 are eight sense lines and pins 5 to 36 are the 32 drive lines (D1 to D32, the same on all seven). The holes take a soldered wire, a pin header or a 40-way ribbon header. All chips and small parts are on the underside. Same circuit, same module pins.
- **Pads to headers (Proposed, one table in `verify.py`):** thumb J1, index J2, middle J3, ring J4, little J5, palm J6 plus J7's sense pins for its lines 9 to 16. The same for both hands. 237 wires for one hand.
- **Checks on the files:** KiCad rule check 0 violations, 0 unconnected; `verify.py` 91 checks; `check_board.py` 39 checks, 1,648 sensing points each hand; firmware simulation passes; firmware compiles (31,896 bytes). `./build.sh` in the folder redoes them in about a minute.
- **What is not known:** whether hand-made pads work at all; how the wires are held in line and joined (design doc decision 10, Proposed: solder straight in for the first pad); crosstalk on sense tracks up to 118.8 mm long plus the wires; the height of seven ribbon plugs if ribbons are used; no quote at this size; no header or wire chosen.
- **No longer fits:** the bracelet (`hardware/bracelet/`, drawn for the 58 x 112.5 mm board; a holder for the new board is not drawn), and a stock FlexiTac pad (no flat-cable socket; the flat-cable board is kept for that).
- **Firmware** (`firmware/flexitac_compat/`) now follows the hand-wired board: tables from its `pinmap.json`, logical sockets TH IX MD RG LT PA, pad line n on D n / S n. Running `build.sh` in `hardware/forearm-board/` would point `board_map.h` back at the old board's map and the checks would then fail: run the new folder's `build.sh` (or `gen_map.py`) to restore it.
- **The flat-cable board `hardware/forearm-board/` is superseded and kept**, like the hand boards before it. The flex pad designs in `hardware/fpc/` stay as the reference for where the sensing points are.
- **Jig, 2026-11-27:** the user has at least one cut plate in hand (described it as a rectangle with about 7 notches a side; whether both plates came, and whether all 8 notches survived, is not confirmed). Their 24 AWG wire is stranded and frays when stripped; 30 AWG solid wire-wrap wire is Proposed (two amazon.ca listings found, not bought). The test jig only makes an 8 x 12 patch, so the four full-size plates for every pad are now drawn: `hardware/diy-pad/full_jig.py`, `full-jig.dxf` (Proposed, not sent). They follow the pad designs (2.0 and 2.5 mm), not the test jig's 1.875 and 2.453 mm.
- **`docs/pcb-explained.md` was rewritten for the hand-wired board on 2026-11-26** (user asked). The flat-cable version is in git at `8b8d7df`. Still stale: the body of `firmware/flexitac_compat/README.md` below its banner (the `HAND` row, the stock-pad paragraph and the `gen_map.py` source path describe the flat-cable board).
- **Notes, 2026-11-30, no plan changed:** the user talked to someone about flex circuits and asked for it written down: [pad-making-options.md](pad-making-options.md) (screen printing the stripes by hand or through a cut stencil, and ways to join a flexible tail to a board: stiffener and socket, z-axis tape, Amphenol flex connectors, conductive adhesive). It also records that the Waterloo Microfluidics Laboratory (Prof. Carolyn Ren) uses a Voltera printer; whether a student can get sheets printed there has not been asked. Proposed there, not acted on: try a small strip of z-axis tape if printed pads go ahead.
- **Being explored, 2026-11-29: pads printed in silver ink by Voltera (Waterloo), not decided.** Their service prints silver on PET, TPU or polyimide up to A4, 150 µm minimum trace, no minimum order, Gerber accepted; price and lead time are not published **[src: voltera.io, read 2026-11-29]**. `hardware/printed-pad/` (read its README) holds a quote drawing of the twelve pieces of one hand: `a4_sheets.py`, Gerbers and previews in `out/`, and a draft enquiry in `enquiry.md` (**not sent**; the user fills in name and email). Proposed rules: 0.25 mm leads and gaps, 5 mm sheet border. **It takes 2 A4 sheets with 40 mm tails and 4 with tails as long as A4 allows [calc]**, and even those are 30 to 110 mm shorter than the flex designs wanted for every pad but the thumb, so a join between pad and board is needed either way and is not designed. Also open: how printed tails connect to a board (solder does not normally take to silver ink **[est]**, so the hand-wired board's holes do not suit it), an insulating cover over all the leads (the two pieces of a pad face each other, and their leads cross beside the stripes as well as along the tails), the ink's sheet resistance. The hand-made test patch stays the first step; this runs beside it. An earlier remark to the user that everything might fit on one A4 sheet was wrong.
- **The user has 24 AWG wire** (said 2026-11-25; solid or stranded not said). The test jig was drawn round 30 AWG; 24 AWG still sits in its notches **[calc]**.

**Next steps, in order (2026-11-25):**
1. Collect the test jig from the Rapid Prototyping Centre when it replies (sent 2026-11-25; `hardware/diy-pad/README.md`). Get sticky film and baking paper. The Velostat is on order from Abra.
2. Build the 8 x 12 test patch and measure it with a multimeter: resistance unpressed and pressed, whether neighbouring crossings respond, whether the wires kept their spacing, how long it took.
3. From that: choose the pulldown value ([velostat-test.md](velostat-test.md)), the wire, and how wires join the board (decision 10).
4. When the STM32 arrives (due Dec 5): load the firmware test pattern.
5. Only then: quote the board (60 x 126.4 mm, underside assembled), draw a holder for it, export Gerbers.
6. Still unanswered from the user: what `hardware/glove-model/cuff_sketch.py` and `out/cuff_board.png` are.

Everything is uncommitted on `main`, including the new folder, `docs/notebook.md` and `hardware/diy-pad/`.

*The sections below are the state before this. Where they say the forearm board has sockets and tails, that the fit is checked by `fit_forearm.py`, or give "next steps", they describe the flat-cable board and are superseded by the section above.*

## State, 2026-11-24, evening (superseded by the section above where they differ)

touchy is a tactile glove: FlexiTac-style pressure sensor pads (two flexible PCBs with Velostat between them) on the palm side of a cotton glove, read by one board at 100 Hz. Nothing custom has been ordered or built, and nothing has run on hardware.

**The direction now: a forearm board, `hardware/forearm-board/`** (read its README). Proposed, do not order.
- **User's decision, 2026-11-24:** mount the board on the forearm just below the wrist, held by a 3D-printed bracelet with straps, instead of on the back of the hand ("might be unstable" there). The user confirmed the consequences: 7 socket pairs, 4 muxes, the same PCB for both arms, one new fold in the palm tail, tails about 290 / 300 mm.
- **Also the user, same day:** no time for paper or physical try-ons, test everything in simulation. So the fit is checked by `fit_forearm.py` against the glove model, and that is a limit of what is known, not a step waiting on the user.
- **Earlier the same day:** "ignore all other designs" (the bench reader board `hardware/rev1-reader/` is dropped, kept as history), and one board for either hand. Velostat is ordered from Abra and waiting to ship (order details not in `orders.md`). The user wants to order as soon as possible. **Nothing is ready to order except the stock pad FPCs.**
- **The board:** 58 x 112.5 mm, 4 layers, 1.6 mm, four corner mounting holes. Seven 32 pin drive sockets on the top face (four finger rows R1 to R4 one behind the other down the arm, the palm socket PA on the centre line, two thumb sockets TL and TR at the wrist end turned 42 degrees) and seven sense sockets on the underside (one 16 pin, six 8 pin). Four 74HC595 and four 74HC4067 (on PA2, PA6, PB14, PB15, two per ADC), 64 pulldowns and a pull-up. A hand uses six of the seven pairs. All from `fab/bom.csv` and the README **[src]**.
- **Checks on the files [src: forearm README]:** KiCad rule check 0 errors, 0 unconnected; `verify.py` 86 checks; `check_pads.py` 95 checks, 1,648 taxels each hand; `fit_forearm.py` 46 checks (smallest spare tail in a fist: left index 6.4 mm, left middle 7.6, limit 5.0); firmware simulation passes. `./build.sh` in the board folder redoes them.
- **What it costs, in plain words:** only one 16 pin sense socket, so **one stock pad at a time** (the old hand board read two); tails twice as long; seven tails stacked over each other and over the sockets in front; wrist slack not designed (about 85 mm of each finger tail has to bow or slide when the hand is flat and the wrist bends back **[calc: `fab/fit-forearm.txt`]**); the palm tail's new fold is untried, and it changes the one arrangement the user did try on a hand. No fab has been asked about tails this long.
- **The hand board `hardware/glove-board/` is superseded and kept.** It is complete on paper and is still the only board that reads two stock pads at once. `hardware/glove-board-right/` is the earlier right-hand board, also superseded (safe to delete once the user agrees).
- **Bracelet:** `hardware/bracelet/` (tray, tail guide bar, Fusion script, STEP and STL). Proposed, never printed or worn. Screws: M3 machine screws into nuts held in pockets under the tray, from the kit the user picked: two M3 x 12 through the guide bar at the wrist end, two M3 x 8 at the elbow end, a washer under each head; two 20 mm straps; foam or fabric under the tray **[est]**.
- **Firmware:** `firmware/flexitac_compat/` is re-pointed at the forearm board: four muxes, one stock pad (in PA), tables generated by `gen_map.py` from `pinmap.json`. Simulation passes; it compiles (31,960 bytes of 131,072 flash); never run on hardware.
- **The model behind the decision:** `hardware/glove-model/forearm_model.py`, output in `out/forearm_report.txt`. Inputs are estimates from one photo of a right hand; the left hand is assumed to be its mirror image.

**The pads** (changed today): four designs, six pads, still 1,648 taxels: `finger_long` on index, middle, ring (tails 290 / 300 mm), `thumb` on the thumb (new design file, same 8 x 32 matrix, tails 200 / 210), `finger_short` on the little finger (290 / 300), `palm` (280 / 290). The generator's 200 mm tail cap is lifted (`TAIL_CAP_MM` 320 in `hardware/fpc/generate.py`; the generator reports the fab's outline limit as 234 x 490 mm). All six pass the generator's own checks. Placement and tail routes are the user's (memory note "try-on beats redesign"), with one change forced by the forearm: **the palm tail gets one new 45 degree fold** on the back of the hand and then runs down the centre line. **Mounting rule, now the same for every pad: the wide-tail sheet goes against the glove** (worked out, not tried).

**Lessons from routing it, for whoever changes it next** (full version in design doc 4.16): a flat tail cannot bend edgewise, so the tail lines fixed where sockets could go; the thumb sockets are fed on the inner layers; sense lines that would not route were in mirrored order; the right side was fixed by copying the left in mirror image; modelling the bracelet found a mounting hole under the palm tail and a guide bar that would have sat on the thumb sockets.

**New facts found earlier on 2026-11-24 (still true):**
- **LCSC C2856801 is XUNPU `FPC-05F-16PH20`, not the TXGA `FFC05001-16SBB124W5M` the repo paired it with** **[src: LCSC product page]**. No LCSC number was found for the TXGA part. The forearm board avoids the question by using the THD series for all three sizes.
- 8 pin sockets exist in all three series looked at; `THD0515-08CL-SN` is LCSC C283141 **[src]**; 1,943 in JLCPCB's library on 2026-11-24 **[src]**.
- TI makes the mux in TSSOP (`CD74HC4067PWR`) and the driver in TSSOP (`SN74HC595PWR`), both active **[src: TI datasheets]**.
- PCBWay: 0.2 mm drills carry no stated surcharge, minimum via ring 0.15 mm, so a 0.2 mm drill needs a 0.5 mm via **[src: capabilities page]**. The board no longer follows this: it is drawn for JLCPCB with 0.3 mm holes and a 0.1 mm ring.
- Both tails of a pad lie on the same centre line on all designs **[src: `derived-layout.json`]**.
- The dev-board socket was compared with WeAct's own picture and matches pin for pin (bench README check 6). WeAct sells a second, long and narrow G431CBU6 board that would not fit.

**JLCPCB checked, 2026-11-24 (browser, no files uploaded, nothing ordered)** **[src]**. Details in parts-list sections 2 and 3.
- Pads: every sheet is inside the 234 x 490 mm flex limit (longest 395 mm). About US$55 to 59 per sheet design for 5 pieces, so roughly US$450 for all eight **[est]**. Build 4 to 5 days, shipping to Canada 3 to 5 business days by UPS: about 1.5 to 2 weeks door to door **[est]**. Acceptance of the long coverlay openings is still unknown until files are uploaded.
- Board: bare 4-layer US$29.10 for 5 with 0.3 mm via holes, US$66.89 with 0.2 mm holes. **The user agreed to 0.3 mm holes** (same 0.5 mm via, ring 0.1 mm); the board is rebuilt with them and every check passes. Two-sided assembly is "Standard PCBA", needs rails and fiducials, and lists a 70 x 70 mm minimum; the board is 58 mm wide. All sockets and chips are in stock; the 16 pin socket (C283147) had only 89.
- The STM32 module is not a JLCPCB part; it is the AliExpress one, on header sockets.

**Being explored, 2026-11-25: hand-made pads instead of fab-made flex (not decided).** The user found the flex quote too high (about US$140 for one cut-apart sheet of 5, by my sum; eight separate orders were about US$450) and has no vinyl cutter; the university laser (Epilog Fusion M2, CO2) cannot cut copper. Proposed route: bare 30 AWG wires as the stripes, wrapped over the notched edges of a laser-cut acrylic plate and lifted on sticky film, each wire running on to the board as its own lead (237 wires for one hand at full density). `hardware/diy-pad/` holds a test jig for an 8 x 12 patch at the finger pad's real spacings. Not cut, not tried. The board for it was drawn the same day: `hardware/forearm-board-wired/` (top section). PCBWay sells single flex boards but quoted US$158 for one 200 x 100 mm piece **[src: its calculator, 2026-11-25]**. The FPC designs stay as they are. The quotes, with screenshots, are written up in [notebook.md](notebook.md) (new 2026-11-25: a dated log of what was tried, newest first).

**Order of work (user, 2026-11-25):** make the hand-made test pad first and see how it reads; no PCB order before that. Later the same day the user ruled out flex pads altogether and had the board redrawn for hand-wired pads (top section).

**Next steps, in order:**
0. Hand-made pad route: the user submitted the test jig (`hardware/diy-pad/test-jig.dxf`) to the Rapid Prototyping Centre for cutting on 2026-11-25 (1/8 inch acrylic from the centre; material about C$0.40 at its listed rate **[calc]**, any cutting fee not stated). Waiting on the centre. Still needed for the patch: sticky film, baking paper, the Velostat on order (the user has 24 AWG wire). Then build the 8 x 12 patch and measure it.
1. User: read `hardware/forearm-board/README.md` and `docs/pcb-explained.md` (rewritten for the forearm board), and say whether the forearm board is the direction. Also tell me what `hardware/glove-model/cuff_sketch.py` and `out/cuff_board.png` are (see housekeeping).
2. Print the bracelet (`hardware/bracelet/tray.stl`, `tail-guide-bar.stl`) and try it on an arm, with the 1:1 prints in `hardware/forearm-board/fab/`. Proposed. This is the first physical check of anything on the forearm.
3. Do the Velostat test in [velostat-test.md](velostat-test.md) once the sheet arrives, before choosing the pulldown value (or leave the resistors unfitted).
4. When the STM32 arrives (due Dec 5): load the firmware test pattern (`TEST_PATTERN` 1). After any board rebuild run `python3 firmware/flexitac_compat/gen_map.py`.
5. A real check on an arm before any order. The simulation cannot replace it; nobody has asked the user to do it yet. It covers plugging seven stacked tails by hand, wrist slack, and the palm fold.
6. Get an assembly quote for the board and a file review of the FPCs (size and by-size price are checked, see above; the long coverlay openings are not); then, and only then, export Gerbers.
7. Stock pad FPCs can be ordered at any time from the guide's Gerbers (`references/` is restored; see housekeeping).

**Housekeeping:**
- Everything is uncommitted on `main`: `hardware/forearm-board/`, `hardware/bracelet/`, `hardware/glove-board/`, `hardware/glove-board-right/`, `hardware/glove-model/forearm_model.py`, `docs/pcb-explained.md`, `docs/velostat-test.md`, the pad changes in `hardware/fpc/` (`thumb.json`, new tail lengths, `generate.py`), the firmware (`gen_map.py`, `board_map.h`, `test/testpattern.cpp` and edits), and edits to the docs and `hardware/rev1-reader/README.md`.
- The bracelet's two bodies are in a Fusion document named `touchy-bracelet` that was open on the user's computer; whether it was saved after they were added is not known. `bracelet_fusion.py` rebuilds them in any design.
- The hand board's own checks (`hardware/glove-board/check_pads.py`) read the pad files, which have changed since it was drawn (longer tails, separate thumb design). Its logs in `fab/` are from before that. Its `build.sh` no longer touches the firmware.
- `scripts/fetch_refs.sh` was run this session, so `references/` is restored.
- The STM32 Arduino core 3.1.0 is installed (firmware README has the install command for another machine).
- **Two files appeared in `hardware/glove-model/` during the session that the assistant did not write: `cuff_sketch.py` and `out/cuff_board.png`.** Ask the user what they are before touching or deleting them.

---

*Everything below is older and is kept as the record of how the design got here. Where it speaks of the board on the back of the hand, the two-handed hand board, three pad designs, or building or ordering the bench reader board, it is superseded by the section above.*

## The two-handed hand board, earlier on 2026-11-24 (superseded)

The first board drawn today was `hardware/glove-board/`: 80.8 x 68 mm, two knuckle pockets, eight socket pairs, five muxes (PA2, PA3, PA6, PB15, PB14), 80 pulldowns, parts on both faces, one board for either hand. It passed the same kinds of checks (rule check 0 errors, `verify.py` 96, `check_pads.py` 97, fit simulation 80) **[src: its `fab/` logs]** and reads two stock pads at once. Reasons it was not ordered: no real hand has been near it, the knuckle pocket surrounds the little-finger knuckle on three sides at 5.4 mm, a finger tail lies over the top-face palm mux, fine-pitch parts on both faces, planes cut by drive lanes, 80 vias on sense lines, no mounting holes, no quote. The user then moved the board to the forearm. Its method notes still apply: mirror pairs for thumb and palm; routing "twinned"; fixed geometry where the grid router failed; **run KiCad's rule check early** (the planner's own checks missed six structural faults that the first real rule check found in one pass).

## State at the end of 2026-11-23 (superseded)

touchy is a tactile glove: FlexiTac-style pressure sensor pads (two flexible PCBs with Velostat between them) on the palm side of a cotton glove, read by one board at 100 Hz. A second, smaller job was added on 2026-11-23: two stock FlexiTac pads on an SO-101 robot gripper, read by the same STM32. Nothing custom has been ordered or built, and nothing has run on hardware.

**The glove**
- **Three pad designs, six pads, 1,648 taxels:** `finger_long` on index, middle, ring and thumb; `finger_short` on the little finger; `palm`. `thumb.json` is deleted.
- **Placement is the user's:** the palm pad goes on turned a quarter turn with its tail through the gap between thumb and index finger (no fold). Each digit tail wraps round the digit between two joints and takes one fold. Do not redesign these routes or the palm pad; see the memory note "try-on beats redesign".
- **Mounting rule (worked out, not tested):** on the fingers and thumb the wide-tail sheet goes against the glove; on the palm the narrow-tail sheet goes against the glove. Then all drive tails reach the board contacts-down and all sense tails contacts-up.
- **The glove board is still not drawn.** It exists as a socket layout in `hardware/glove-model/` (about 79 x 68 mm, the whole back of the hand, sockets as close as 0.4 mm, chips and resistors not placed). The 8 pin socket part is not chosen.
- **The user's hand is about 10% smaller than the hand the pads were first sized to** (camera estimate, not a ruler). Only the palm tail has been tried on the real hand.
- **Not addressed:** stiffeners where each tail joins its pad (the stock pad has them), and the single-tail layout (the stock pad uses two strips).

**The SO-101 job**
- **Decided by the user:** build the bench reader board (`hardware/rev1-reader/`) after all, to read two stock pads with the STM32, using `firmware/flexitac_compat/` (written, compiles, passes a simulated scan, never run on hardware).
- **The stock pads can be ordered now** from the guide's Gerbers. The reader board should wait for its fit checks (STM32 due Dec 5) and a PCBWay quote.

**The final review was done in a fresh chat on 2026-11-23** (next section). No design file was changed.

## Final review, 2026-11-23 (fresh chat)

The user asked: review the PCB and the FPCs, make sure everything works, and say what is left to order. Design files untouched; docs updated (parts list v2.13, reader README checks 6 to 9, firmware README, stale "will not be ordered" lines in the design doc status, parts list and orders).

**Re-run, all pass [src: tool output]:** `verify.py` and KiCad DRC on a scratch copy of the board (0 violations, 0 unconnected), `interface_check.py`, `run_sim.sh`. `generate.py` was not re-run (`references/FlexiTac` is not in the main checkout); the committed bundles in `build/` report 0 errors and 0 warnings.

**Checked by reading, independent of the generator's tables:**
- 74HC595 and CD74HC4067 pin tables in `verify.py` are typed separately from `gen_board.py` and match the datasheet pinouts **[est: from memory of the TI datasheets, not re-fetched]**. So the audit is not circular.
- Shift chain order, firmware bit order (`drive_word`, MSB first), mux select bits, ADC pins per pad (PA2 = mux A = J2, PA6 = mux C = J4) and the resistor numbers in the fit list all agree with the board script.
- Both FFC land patterns match the original FlexiTac board's top-copper Gerber: pad sizes, 0.5 mm pitch, mounting-pad offsets, and the cable opening on the side facing the board edge **[src: `Gerber_16_32.zip`, measured]**.
- J6 (back) is a correct mirror of J1: straight through the vias, pin n = SC(33-n).
- STM32G431 pin functions (ADC1_IN3/IN4 on PA2/PA3, ADC2_IN3/IN4 on PA6/PA7, SPI1 on PB3/PB5) **[est: from memory of DS12589, not re-fetched]**.

**Findings (all Proposed):**
1. **Fit 16 pulldowns per used mux, not 12 [calc, from `pinmap.json`].** If a stock sense tail or cable seats the other way round it lands on channels 0 to 11; with only R5 to R16 fitted, four rows would float. Eight more resistors remove the dependency.
2. **The dev-board socket check must compare pin labels,** not only hole alignment. A mirrored socket lines up perfectly and is the one error on this board that firmware cannot absorb. The label rows to compare are in the reader README, check 6.
3. **The board needs standoffs [src: `gen_board.py`]** (J6 on the back, socket pins through). Not in the parts list before; added.
4. **Cable seating for the SO-101 chain should not stop the build [est: reasoning, not a trace; holds if each cable has room for a half twist].** Both board connectors are bottom-contact; every cable and extender is free at both ends on the bench, so a wrong face is fixed by a half twist in the cable, and the resulting pin reversal is a firmware setting. What cannot be traced on paper is the extenders (top- or bottom-contact is an arrival check in `orders.md`). Handoff next-step 3 is closed as far as files allow.
5. **Frame rate will be low as written** (bit-banged shift register, `analogRead`): the firmware README already says so. Not a correctness problem.
6. **Glove side: nothing new stops it, and nothing new proves it.** Pads agree with the planned circuit; there is still no glove board file, and five of twelve plug-ins have no connector part.
7. **Doc leftovers fixed** (design doc v0.19, parts list v2.13): the design doc status line, the parts list (critical path, section 2, order sequence), orders section 4 and the reader README still said the bench board will not be ordered. Design doc sections 4.13 and 8.1 still tell the history in order and were left.

**Later the same day:** the dev-board socket was compared with WeAct's own top-view picture and matches pin for pin, not mirrored (reader README, check 6). Remaining socket risk: hole spacing, and which of WeAct's two G431CBU6 boards was delivered (the socket fits the 2x12 one only). The user then said they want to order everything now, and asked whether the glove board is designed: it is not.

**Not checked:** anything physical or electrical; part prices, stock and shipping; the WeAct header order against WeAct's own drawing (the script says it came from their SchDoc); the extenders.

## What exists

| Thing | Where | State |
|---|---|---|
| Design doc, v0.26 | `docs/hardware-design.md` | Current. Section 4.17 (hand-wired forearm board) is the newest; 4.6 (pads) and 4.12 (wiring) still describe the flex pads and their tails |
| Parts list, v2.20 | `docs/parts-list.md` | Current |
| Orders | `docs/orders.md` | What has been bought and when it arrives |
| Hand sensor pads | `hardware/fpc/` | Four designs (long finger, thumb, short finger, palm), tails 200 to 300 mm, generated, **not ordered**. Digit sense tails are 8 pin |
| Bench reader board | `hardware/rev1-reader/` | **Dropped 2026-11-24** (user: ignore all other designs). Kept as history |
| Forearm board, hand-wired | `hardware/forearm-board-wired/` | **Drawn 2026-11-25, Proposed, do not order.** The current board. Rule check clean, audits pass on the files. See its README |
| Forearm board, flat-cable | `hardware/forearm-board/` | Drawn 2026-11-24. **Superseded 2026-11-25**, kept: the only forearm board that takes flex or stock pads |
| Bracelet | `hardware/bracelet/` | Modelled 2026-11-24, never printed. Fits the flat-cable board only |
| Hand-made pad test jig | `hardware/diy-pad/` | Drawn 2026-11-25; cut requested, not yet cut |
| Printed-pad quote drawing | `hardware/printed-pad/` | Drawn 2026-11-29 for a Voltera quote; enquiry drafted, not sent |
| Notebook | `docs/notebook.md` | Dated log of what was tried, newest first |
| Hand board (two-handed) | `hardware/glove-board/` | Superseded by the forearm board, kept. Complete on paper; reads two stock pads |
| Glove model and interface check | `hardware/glove-model/` | `glove_model.py` (hand, tails, board layout; all estimates), `interface_check.py` (pads against the circuit, line by line), outputs in `out/` |
| STM32 firmware | `firmware/flexitac_compat/` | Reads the hand-wired forearm board. Compiles, passes `test/run_sim.sh`. Untested on hardware |
| Camera hand measuring tool | `scripts/hand_measure.html`, `scripts/hand_measure_server.py` | Works for the hand; its automatic card finder is unreliable. Photos land in `scripts/captures/` (gitignored) |
| FlexiTac reference material | `references/` | Gitignored. Run `scripts/fetch_refs.sh` |

**Bought so far** (see `orders.md`): two WeAct STM32G431CBU6 boards, 32 pin and 16 pin ribbon cables, four FFC extenders, laminating sheets, copper tape, bench tools, and the gloves. In transit as of 2026-11-23, due early December. Velostat: ordered from Abra, waiting to ship (user, 2026-11-23). Order number, date and total are not recorded in `orders.md`.

## The design in numbers

- **Reading:** 32 drive lines from four 74HC595 shift registers. 64 sense inputs through four CD74HC4067 muxes, a pulldown on every sense line, two ADCs converting two lines at the same instant. Budget is 7.6 µs per conversion for 100 Hz. All unmeasured.
- **Pads:** six pads from four designs (the thumb has its own since 2026-11-24), 1,648 taxels, using 32 drive and 56 sense lines.

| Pad | Used on | Grid | Tail exit | Tails (drive / sense) |
|---|---|---|---|---|
| `finger_long` | index, middle, ring, **thumb** | 32 x 8 at 2.5 x 2 mm | middle of one long side | 150 / 160 mm, 32 / 8 pin |
| `finger_short` | little | 28 x 8 | middle of one long side | 150 / 160 mm, 32 / 8 pin |
| `palm` | palm | 25 x 16 at 4 x 4.5 mm, **taped on turned a quarter turn** (long side parallel to the knuckles) | one short end, which then faces the thumb; the tail goes through the gap between thumb and index | 120 / 130 mm, 32 / 16 pin |

- **Sized to the user's hand,** estimated from photos as close to male mean dimensions (Greiner 1991). Photo estimates are good to about 5 mm. Three ruler measurements were asked for and not yet given: index width at the last joint, thumb length from web to tip, palm width across the knuckles.

## What the user has tried on paper

- First print (smaller pads): palm did not reach the knuckles, thumb pad too short, finger pads about right.
- A 5 mm palm pitch (84.9 mm wide) curled over the edges of the palm. It is back to 4.5 mm (77.4 mm).
- **Not yet done:** the fold test on the current print (`print_1to1_hand.pdf`, three A4 pages). Each tail is folded along its route to see whether it reaches the back of the hand with slack. This test decides connector positions.

## The open problem

**Settled 2026-11-23: option 1 below, the glove board.** The rest of this section is how it got there.

The pads have twelve tails (a drive tail and a sense tail on each of six pads). The generated reader board has six connectors (2 drive, 4 sense), is 99 x 69 mm (wider than the hand), and has all connectors on one edge. So it can read at most two hand pads at once.

Options, in design doc 4.13:

1. Redraw the board for the glove with twelve connectors.
2. A passive hub on the hand, with cables to the reader board.
3. One hand-shaped sensor sheet with a few tails at the wrist. Cleanest match to four muxes, but hand-drawn and outside what the generator can make.

**Agreed by the user 2026-11-23:** nothing is built, so skip the six-connector board and draw one board for the glove. Sense side: one 16 pin socket for the palm and five 8 pin sockets for the digits, routed to the four muxes (palm on A, thumb and index on B, middle and ring on C, little on D). Drive side: six 32 pin sockets in parallel. The five digit sense tails are changed from 16 pin to 8 pin (4.5 mm wide): done in the design files and rebuilt, all checks pass, pin order unchanged.

## Review pass, 2026-11-23

The user asked for a check that docs and designs agree, and for the blockers before ordering. Nothing in the designs was changed.

- **Designs match their sources.** `gen_board.py` re-run in a scratch copy gives the same tracks, footprints, netlist and pin map as the committed board; `verify.py` passes; KiCad DRC is 0 violations, 0 unconnected. The four pad JSON files regenerate to the same build IDs as the Gerbers in `build/`, with no warnings.
- **Docs fixed where they disagreed with each other:** several places still said to order the bench board next, after the later proposal replaced that. Details in the two changelogs.
- **New facts found:**
  - The stock pad's sense tail is **12 pin, 6.5 mm wide**, not 16 pin. It sits loose in the 16 pin J2 slot, so the "stock pad on J2, pin n = SRn" mapping depends on which side it is pushed to.
  - The generator's own order notes flag **coverlay openings up to 98.6 mm** against JLCPCB's general 20 mm guidance (the accepted stock pad had 63.4 mm). Generator DRC passing is not fab acceptance.
  - The FPC order needs a **0.1 mm PI stiffener and a ±0.05 mm outline tolerance**, which the parts list did not say.
  - The WeAct board feeds **VREF+ from VDDA through a ferrite and a 0 Ω link**, so the reader board is right to leave that pin unconnected. This closes the open point in design doc 4.7.
  - Board net names are 1-based (`DRV1` = `SC1`); the design doc's `DRVn` is 0-based.

## Design review, 2026-11-23 (later the same day)

The user asked for a review of the board and the pads as designs, not a consistency check. No design file was changed. Board checks were run on a scratch copy. Recommendations here are **Proposed**.

- **Contact faces split by pad family, before any fold.** Every FPC has its contacts on its own copper side, and the two FPCs of a pad face each other. On the four fingers the 32 pin drive tail belongs to the bottom FPC (`bottom_columns_fpc`); on the thumb and palm it belongs to the top FPC (`top_rows_fpc`) **[src: `pinout.csv` and `derived-layout.json` in each review bundle]**. So with all six pads stacked the same way up, finger drive tails and thumb/palm drive tails reach the board facing opposite ways, and so do the sense tails. "All 32 pin sockets on one face, sense on the other" (design doc 4.12) does not hold as written. **Fixed the same day, agreed by the user: option (a).** After the rebuild the drive FPC was the bottom sheet on all four designs (**both were changed again later that night**, see the glove model section: the palm is back to its original and the thumb design was dropped for a long finger pad, so no design has a `role_mapping` now), with pin order, outlines and checks unchanged (new build IDs for thumb and palm; `build/` and `overview_hand.pdf` refreshed). Which face meets the board still depends on pad orientation on the glove and the folds. The two options were: (a) set `role_mapping` to top = columns, bottom = rows in `thumb.json` and `palm.json`, and swap the two tail lengths so the sense tail stays the longer one. Tried in memory on 2026-11-23, nothing saved: both designs pass the generator's checks with the same outlines **[src: generator run]**; pin order not compared. (b) Change no files and mount those two pads the other way up on the glove, which mirrors the outline and reverses pin order (firmware lookup).
- **Four finger drive sockets in one row are 85.2 mm wide** **[calc: 4 x 21.3 mm, pad extent of the 32 pin footprint in `gen_board.py`]** against a 90.4 mm hand breadth. All six are 127.8 mm, the 16 pin is 13.85 mm. An 84.9 mm paper palm pad already curled over the edges of the user's palm **[src: design doc 4.6]**, so a rigid 85 mm row is wider than the flat of the hand, and six in a row do not fit at all. The sockets have to be staggered in two rows or split across faces.
- **The thinnest copper is where the finger pads bend hardest (a concern [est], not a blocker).** Fan-out traces are 0.127 mm at 0.127 mm spacing and can come out at the fab minimum of 0.1016 mm **[src: `ORDER_NOTES.txt`]**. On a finger pad that fan-out is the side strip that wraps round the finger. `routing.trace_width_mm` is a design setting (up to 0.254 mm); wider costs strip width.
- **FPC thickness is 0.2 mm because the FlexiTac guide orders it** **[src: `ORDER_NOTES.txt`]**. The fab also lists 0.11 and 0.12 mm, with thicker PI stiffeners to keep 0.3 mm at the contacts **[src: `profile.json`]**. Thinner bends more easily round a finger **[est]**. Ask in the fab quote; the generator's profile is locked to 0.2 mm.
- **Finger drive tails are 150 mm against a need of 140 to 150 mm [est, design doc 4.12].** A tail that is too long takes a slack loop; one that is too short is a re-order. The generator allows 200 mm.
- **Board, not covered by DRC (courtyard and silk checks are off):** no pad-to-pad overlap between parts; closest are the pulldown columns of neighbouring mux cells (0.20 mm, both pads GND) and each mux's decoupling cap (0.14 mm, same net) **[calc: pad boxes read from the board file]**. C13 sits under the dev board, which is fine on 8.5 mm sockets **[est: socket height]**; R69 straddles the dev board's silkscreen outline, harmless. Nothing on the board protects the connector pins from static, and on the glove they are wired to a hand **[est: a concern, not a blocker]**. Not re-checked in this review: the MCU pin functions (taken from the README), the back copper by eye, the 8 pin connector.

## Camera hand measurements, 2026-11-23 (evening)

The user has no ruler to hand, so the three ruler measurements were taken with the MacBook camera. `scripts/hand_measure.html`, served by `python3 scripts/hand_measure_server.py` at `http://localhost:8765/hand_measure.html`, finds the hand (MediaPipe hand landmarks), measures from the skin edges, and uses a bank-size card (85.6 x 53.98 mm) held against the hand as the ruler. Each capture is saved to `scripts/captures/` (gitignored).

Two photos with the card in different places (on the wrist, then flat on the palm) agree with each other to about 3% **[est: camera, not checked against a ruler, take as ±5%; photo 2 was rescaled by hand from a card edge read by eye]**:

| Measurement | Photo 1 | Photo 2 | Pads were sized to |
|---|---|---|---|
| Hand length, wrist to middle fingertip | 175 mm | 172 mm | 194.1 mm |
| Palm width across the knuckles | 82 mm | 81 to 87 mm (one palm edge hidden by the card) | 90.4 mm |
| Index width at the last joint | 15.6 mm | 14.5 to 15.6 mm | 20.1 mm |
| Index / middle / ring / little length | 71 / 78 / 72 / 60 mm | 73 / 79 / 71 / 62 mm | 75.3 / 83.8 / 79.2 / 64.7 mm |
| Thumb, web to tip | 50 mm | 50 to 51 mm | 69.7 mm (a different definition, so not comparable) |

- **The hand reads about 10% smaller than the male-mean hand the pads are sized to.** This fits the paper try-on, where an 84.9 mm palm pad curled over the palm edges. The earlier photo estimates (about 190 / 92 / 18 mm) were taken with the hand nearer the lens than the reference and are superseded.
- **Limits:** the finger-base, thumb-web and wrist points are placed by rule of thumb and were not adjusted by the user, so the lengths are good to perhaps 5 mm **[est]**. Widths come from the skin edge and should be within 1 to 2 mm **[est]**. Not checked against a ruler.
- **Proposed, not done:** resize the pads to these numbers before the fold test. The finger pads' 15 mm taxel field is already the full width of a 15 to 16 mm finger, and the 22 to 23 mm board body would wrap well round the sides. The palm pad was 77.4 mm across as then drawn; the user now tapes it on turned a quarter turn (105 mm across), by choice.
- **The page's automatic card finder is unreliable** (wrong on one of three real photos). Dragging the two yellow dots onto the card works, and the page now accepts either side of the card.

## Glove model, 2026-11-23 (night)

The user asked for the fold test to be worked out in a model. `python3 hardware/glove-model/glove_model.py` builds the hand from the camera measurements, routes the twelve tails, places a board and sockets, and writes `out/back_of_hand.png` (to-scale map), `out/glove_3d.html` (3D viewer, turn it with the mouse) and `out/report.json`. **Every result is [calc] from [est] inputs**: one camera photo of the hand, plus guessed finger depth, glove thickness, knuckle size and fist angles (named at the top of the script). It replaces the paper fold test as a first answer and is not a measurement. No pad design was changed. Everything below is **Proposed**.

- **The four finger tails reach, on these inputs.** Spare length in a full fist at the sockets as now placed (after the palm change): index 12, middle 25, ring 22, little 20 mm. Changing one guessed input at a time moves these by about 6 mm (index: 5.5 to 18 mm). The inputs were not varied together, so the index finger's margin is not safe: it is the one to check with a real paper strip. Which finger is tightest depends on the socket layout; before the palm change it was the middle finger at 14 mm.
- **The model disagrees with design doc 4.12 on the fold.** The doc allowed about 17 mm of tail for the 45° fold; the model uses 3 mm, because a diagonal fold turns the strip without using length along its centre line. If the doc is right, the tightest finger's margin is gone.
- **Thumb: it wears a long finger pad (user's decision, late 2026-11-23).** The user wants the tail between the thumb's two joints; the long pad puts it 26 to 42.5 mm from the tip against joints at about 26 and 57 mm, so it starts right at the nearer joint by these estimates. About 26 mm spare with the thumb bent (20 to 33 mm over the sweep). `thumb.json` is deleted. **Do not bring back a separate thumb design or a base tail unless the user asks.** **Palm (the user's route through the gap): about 51 mm spare, on guesses** (distance from the pad to the gap, thickness of the web of skin, an allowance for the thumb moving). The user's own photo shows the same thing: the palm tail crossed the whole back of the hand.
- **A fist needs about 35 mm more tail than a flat hand** (the back of the finger gets longer over two joints), where the design doc guessed 25 mm. So with the hand open each finger tail has 50 to 70 mm of loose strip to manage.
- **Sockets:** the knuckles are 18 to 20 mm apart and a 32 pin socket is 21.3 mm wide, so the four finger drive sockets are staggered: middle 21 mm behind its knuckle, ring 33, index 41, little 46. The palm and thumb sockets both sit on the thumb-side edge, the palm's level with the gap between thumb and index, which is why the index sockets are pushed furthest back.
- **Faces:** with the drive sheet of the five digit pads against the glove and one fold in each of their tails, and the palm pad stacked the other way (its original stack order) with no fold, every drive tail arrives contacts-down and every sense tail contacts-up. So: six 32 pin sockets on the top face (the stock bottom-contact part), six sense sockets on the underside, each 10 mm further along its tail. 
- **The board comes out at about 79 x 68 mm, with the corner over the little-finger knuckle cut off.** That is the whole back of this hand (about 82 mm wide, 84 mm from knuckles to wrist), and wider than the hand at the wrist end. **A layout exists; it is not shown to fit.** The outline covers the twelve sockets and the MCU module only. The eight ICs and 64 resistors are not placed, and they share the underside with the sense sockets and the sense tails running to them. The closest two sockets are 0.4 mm apart (ring and little drive) at this one set of inputs, and socket positions depend on two unvaried guesses (how much the hand bones fan toward the wrist, and a card edge read by eye). Tails also lie over the ends of neighbouring sockets in places (see the map). How a flat rigid board this size sits on a curved hand is not modelled.
- **Palm pad: design unchanged, placement is the user's.** The user tapes the existing palm pad on turned a quarter turn (long side parallel to the knuckles), so its tail points at the thumb and goes through the gap between thumb and index finger: no fold, and it never crosses the wrist. This worked on the user's hand. An attempt on 2026-11-23 to redraw the pad as 20 x 16 with a side tail was withdrawn the same evening: the existing pad already did the job. `palm.json` is back to the committed original, including its stack order (drive sheet on top), which is the right way round for a tail with no fold. `overview.py` now draws the palm pad turned. **Do not "fix" the pad's orientation or redesign it for this route.** By the camera estimate the turned pad is about 20 mm wider than the palm; the try-on says it fits, and the try-on wins.
- **Little finger:** the tail sits 21 to 37.5 mm from the fingertip and the last joint is at about 24 mm, so the tail overlaps that joint by about 3 mm.

## Do the pads and the board work together? Check of 2026-11-23 (late)

`python3 hardware/glove-model/interface_check.py` reads the three generated pad bundles and checks them against the circuit, line by line. It writes `hardware/glove-model/out/taxel_map.json`: every taxel's drive line and sense input under the agreed wiring. The line and connector checks pass **[src: script output]**; the faces result is worked out from a rule, not checked:

- **Tails against connectors:** every tail is 0.5 x (pins + 1) mm wide at 0.5 mm pitch with 0.3 mm contacts, and the contacts are as long as the 32 and 16 pin connectors need. **Five of the twelve plug-ins (the 8 pin sense tails) cannot be checked at all**, because no 8 pin part is chosen.
- **Lines:** six pads use all 32 drive lines and 56 of the 64 sense inputs (palm 0 to 15, thumb 16 to 23, index 24 to 31, middle 32 to 39, ring 40 to 47, little 48 to 55). 1,648 taxels, each with its own drive line and sense input. Up to 56 taxels hang on one drive line (lines 1 to 25).
- **Faces [calc, from a mounting rule and fold counts, not a check]:** all six drive tails arrive contacts-down (stock bottom-contact sockets on the top face) and all six sense tails contacts-up (sockets on the underside), **if the pads are mounted by this rule: on the four fingers and the thumb the wide-tail sheet goes against the glove; on the palm the narrow-tail sheet goes against the glove.** And if each digit tail has exactly one fold and the palm tail none. A pad mounted the other way up, or a tail with an extra fold, reads nothing.
- **Thumb socket:** the thumb now wears a finger pad, so its tail runs down the back of the thumb's base bone and reaches the board at about 42° to the board's edge. A flat strip cannot turn in its own plane, so the socket is angled to match (a second fold would square it up but flip its contacts). A socket layout with no clashes still exists with the MCU module moved, but it is tight: 22 arrangements cleared out of a few thousand tried, and the closest two sockets are 0.4 mm apart.

**What does not exist yet: a board they plug into.** The only PCB in the repo is the bench board, which has two 32 pin sockets where the hand needs six, and no 8 pin sockets at all (five needed). It takes one pad at a time through adapters at best, and it is built for the SO-101 job only, not the glove. The glove board exists only as a socket layout in the model. So the pads agree with the circuit and with the plan for the board, and there is no board file to check them against.

## Two differences from the stock pad, raised by the user 2026-11-23 (not addressed)

- **Stiffeners.** The stock pad has 0.1 mm polyimide stiffener patches where its tail strips join the pad, as well as a stiffener under the contacts (reference-notes section 1). The generated hand pads have a stiffener under the contacts only **[src: `ORDER_NOTES.txt`]**. The join between tail and pad is where a tail that moves all day will tear first. **Proposed:** reinforce that join, either as a stiffener patch added to the Gerbers after generation or with polyimide tape at assembly. Not on a fold: a fold must stay flexible.
- **One tail, not two strips.** The stock bottom FPC splits its 32 lines onto two strips. The generator makes one 16.5 mm tail per sheet with all the traces gathered along one side of the pad, which is the 7 mm side strip already listed under known problems in design doc 4.6. Not replicated; the generator's surface template allows one lane.
- **SO-101.** The user wants two stock pads for an SO-101 gripper. Facts in reference-notes section 8. The bench board in `hardware/rev1-reader/` was designed to read two stock pads at once, but it is unbuilt and has no firmware; the stock board reads one pad each and has working firmware.

## Firmware for stock pads on the STM32, 2026-11-23 (late)

The user wants two stock FlexiTac pads on an SO-101 gripper, read by the STM32 they bought instead of two Arduino Nanos. `firmware/flexitac_compat/` is an Arduino (STM32duino) sketch for the WeAct STM32G431CBU6 **on the rev 1 reader board**: it scans one or two stock 12 x 32 pads and sends the stock frame format, with two pads stacked as one 24 x 32 frame on one USB port. Its README has wiring, build, loading and a no-hardware first test.

- **Untested on hardware.** It compiles for Generic G431CBUx with USB serial, and `firmware/flexitac_compat/test/run_sim.sh` runs its scan loop against a simulated board built from `pinmap.json` and checks every byte **[src: script output]**. Nothing electrical, no USB, no frame rate, and no run against PyFlexiTac or lerobot_tactile.
- **Decided by the user 2026-11-23: build the bench reader board for this.** That reverses the "not ordered" half of decision 6 for the SO-101 job only. Nothing is ordered yet. Before ordering: the pre-order checks in `hardware/rev1-reader/README.md` (the footprint checks need the STM32 board, due Dec 5), and a PCBWay quote. Do not tell the user to order before those.
- **Parts to fit for two stock pads** (the rest of the board can stay empty) **[src: `hardware/rev1-reader/fab/bom.csv`, `pinmap.json`]**: U1 to U4 (74HC595), U5 and U7 (the two muxes used, A and C), their 100 nF capacitors, J1 and J6 (32 pin), J2 and J4 (16 pin), 24 pulldowns of 10k (R5 to R16, R37 to R48; **Proposed by the final review: all 32**, R1 to R16 and R33 to R48), the two 0 ohm links R65 and R67, R69, C13, and the two 2x12 sockets for the STM32 board.
- **Stock pads reach the board through the extenders and cables already on order** (two 32 pin and two 16 pin extenders, 32 pin and 16 pin cables): enough for two pads. Which way round each cable seats decides the firmware's `rowOffset`, `rowsReversed` and `colsMirrored` settings; find them with a one-corner press test.
- **To order for the pads:** the stock FPC pair from the guide's Gerbers (`references/guide-doc/files/`), fab settings in the guide summary. Not quoted.
- LeFlexiTac provides a pad holder for the moving jaw only (reference-notes section 8); a second pad needs a holder for the fixed jaw.

## Blockers before ordering, in gating order

1. **The glove board is not drawn.** Decision 6 is agreed (glove board), but only the six-connector bench board exists as files. Drawing it needs items 2 and 3, plus an **8 pin, 0.5 mm FFC connector part, which is not chosen** and has no footprint in the script.
2. **Paper fold test and three ruler measurements** (user, no parts needed). Camera measurements and the glove model give first answers (sections above), all estimates. One real check is still wanted: the index finger tail in a fist, and the thumb tail's route.
3. **Contact face of each tail at the board.** Answered by the model on two conditions: the drive sheet is the one against the glove, and every tail has exactly one fold. Then drive tails arrive contacts-down and sense tails contacts-up. The palm tail has no fold, and its pad keeps its original stack order (drive sheet on top), which makes up for it. The thumb wears a long finger pad and has one fold, like the four fingers. Pin order is a firmware lookup wherever all pins are wired; contact face is not, a tail in the wrong way up reads nothing.
4. **Fab acceptance and price for the FPCs**: long coverlay openings, six separate files, 172 to 235 mm long. Not quoted anywhere.
5. **Reader board part fit**: needs the WeAct board in hand (due Dec 5) and ideally one of each FFC connector. Board price, loose-part prices and shipping to Canada are all unchecked.
6. **Not a blocker: Velostat.** It sets the pulldown value only, and the resistors are fitted by hand after the board arrives. Two exceptions would change the board itself (design doc 4.3): a value so high the mux common cannot settle in time, which needs a buffer the board has no footprint for, and a value so low that droop forces more 595s or drive buffers (section 5). Both are estimates until the Velostat is measured.

## Next steps, in order

**The final review is done** (section "Final review" near the top). Still open from it: re-run `python3 hardware/fpc/generate.py` after `scripts/fetch_refs.sh`, and a full read of design doc 4.6 and 4.12 for leftovers from the palm and thumb reversals (only the status lines were fixed).

**For the SO-101:**
4. Order the stock pads (the user can do this now). Get a PCBWay quote for the bench board.
5. When the STM32 arrives (due Dec 5): fit-check it on a 1:1 print of the bench board, and run the firmware's test-pattern mode with PyFlexiTac.
6. Order the bench board and its parts; assemble; bring up one pad, then two.

**For the glove:**
7. Choose the 8 pin socket part and check its drawing against the 4.5 mm tail.
8. The user tapes one long finger pad on the index finger and one on the thumb (the two untried shapes).
9. Draw the glove board from the socket layout in the model, with the chips and resistors placed. Only then is "does it fit" answered.
10. Decide how to reinforce the tail joins, get a fab quote for the hand pads, then order them.

## Things that are easy to get wrong

- **Nothing physical exists.** "The board" and "the pads" are design files. Do not argue from compatibility with something that has not been made.
- **`hardware/fpc/overview.py` draws a schematic hand, not the user's.** `build/overview_hand.pdf` shows all six pads on a right hand built from the male-mean numbers. Finger spacing, finger-base heights and the thumb's position and angle are estimates set at the top of the script. Replace them when ruler measurements arrive.
- **`hardware/fpc/build/` is gitignored.** Gerbers and print sheets are rebuilt with `python3 hardware/fpc/generate.py`, which needs `references/`. Print PDFs also need `rsvg-convert`.
- **The pad designs use flexitac-gen's surface template** (`"template_id": "surface_matrix_v1"`). It allows tails up to 200 mm; `generate.py` lifts that to 320 mm (`TAIL_CAP_MM`) for the forearm board. The generic template stops at 80 mm.
- **The generator only makes rectangles, straight tails, one pitch per pad, and puts the tail in the middle of its edge.** Several design choices follow from that, not from preference.
- **The short-tail plus extender route does not work on a finger** (design doc 4.12). Do not bring it back for the fingers. Extenders are fine on a flat, still surface.
- **Drive pin order is not line order on the palm** (the thumb design is in line order, like the long finger pad)**.** Firmware needs the lookup in each pad's `pinout.csv` (inside the review bundle zip in `build/`).
- **The reader board has no schematic.** Edit `gen_board.py` and run `build.sh`. KiCad hand edits are overwritten.
- **`docs/kicad-pcb-guide.md` is background only.** The board was not drawn that way.
- **Doc version numbers were merged from three sessions** on 2026-11-23, so the changelogs have entries labelled by session. The current versions are the ones in each file's status line.

## Working with this user

- Buys from amazon.ca and AliExpress, ships to Canada, prices in CAD.
- Prints on A4.
- New to hardware. Explain parts and terms plainly, and say what a thing physically is before using its name.
- Wants a recommendation, and will order on it. So say "do not order yet" when that is true, and say what is unverified.
- Treats nothing as fixed. Propose better options even when they overturn earlier choices, and mark them Proposed until agreed.

## A second project in this repo: `xray-rebuild/` (state 2026-12-02, evening)

Separate from the glove hardware. Start from `xray-rebuild/README.md`; this is only a pointer.

- **What it is:** a rebuild of egocentric video to 3D hands and body, replayed in MuJoCo. No tool is chosen for any stage; an eval picks.
- **What has been run:** two hand candidates (HaWoR, MINT) on a rented Lambda A100 box. The metric code was checked against HaWoR's published DexYCB row, and both candidates were scored on 8 OakInk2 sequences. Results: `xray-rebuild/xray-rebuild-project.md`, "Stage E: eval". What is on the box and how it was built: `xray-rebuild/gpu-workflow.md`, sections 10 and 11.
- **Stage 6, hands only, version 0 exists (2 Dec):** `xray-rebuild/pipeline/stage6_hands.py` with `kp2d_mediapipe.py`, `mano_torch.py` and `render_compare.py`. It runs on the Mac in the uv environment `xray-rebuild/outputs/envs/stage6` (gitignored; Python 3.11, torch, mediapipe 0.10.14) and needs the MANO files (`~/Downloads/xray-models/mano_v1_2.zip`, unzipped outside the repo). Results and limits: project doc, Stage 6. The 8 OakInk2 pilot sequences (video, ground truth, clips) are now also on the Mac under `xray-rebuild/outputs/oakink2-pilot/`.
- **Also built 2 Dec, each with a measured result in the project doc:** stage 1 gravity fit and a gravity-aligned frame (misses its 3 degree tolerance); stage 5 trivial fills and a fill metric (no candidate's fill beats freezing the hand); per-frame Metric3D depth for the 8 pilot sequences (not good enough at the hand for a stage 6 depth term).
- **Stage 3 has a first candidate (2 Dec):** OmniEgoCap, image in `xray-rebuild/box/components/omniegocap/`, inputs from `pipeline/body_inputs.py`, scored by `pipeline/eval_body.py` against OakInk2's body fit. The SMPL-H and SMPL-X files were already in `~/Downloads/xray-models/` and are on the box at `~/xray/licensed_local` (its own disk, not the shared filesystem). The OakInk2 sample is now 24 sequences.
- **ARCTIC works (2 Dec):** the login in the env file was right all along; the first downloader was at fault. `box/datasets/arctic/fetch.py` and `make_gt.py` give 15 scored sequences; HaWoR and MINT are scored on them (project doc, end of Stage E). Results on the Mac under `xray-rebuild/outputs/arctic-pilot/`.
- **Stage 4 has a first object-pose candidate (2 Dec, evening):** FoundationPose with known meshes, image in `xray-rebuild/box/components/foundationpose/`, scored by `pipeline/eval_obj_pose.py`. Good with true depth drawn from the meshes (median 5 mm), not usable with Metric3D depth (159 mm) or no depth (178 mm) on OakInk2. ARCTIC agrees (5 mm true depth; nothing usable with estimated depth). ARCTIC's object ground truth (`box/datasets/arctic/make_obj_gt.py`) was wrong at first, swinging the wrong half; fixed 3 Dec and checked against the images. Results and what to test next: project doc, "First object-pose run: results". Masks and meshes are still ground truth there; no segmenter or reconstruction has been run.
- **Real sensor depth tested on DexYCB (3 Dec):** 320 videos (subjects 03 and 04, s0-test sequences, 8 cameras), same candidate, four depth conditions. Median centre error 4 mm with drawn depth, 9 mm with the RealSense depth, 98 mm with Metric3D, 26 mm with none [bench]. Sensor depth is enough for objects on the table (838 of 890 within 20 mm). It is not enough for the object in the hand: after the lift only 41% of frames are within 20 mm, and 169 of 289 tracks that started well have lost the object by the end; perfect depth still loses 108 of 297. Caveats: fixed cameras at table range, and DexYCB's ground truth was fitted to the same depth cameras. Project doc, "Object pose with real sensor depth". Scripts in `xray-rebuild/box/datasets/dexycb/`.
- **Stage 5 has a first "is holding" signal (3 Dec):** `pipeline/analysis/holding_signal.py`, true object poses, rules fitted on three scenes and applied to the fourth. On the frames after a true hold the lock gives 90 to 125 mm against 246 for the resting constant (intervals exclude zero). Over all unseen frames the best rule is 257 against 270, but that difference is not distinguishable from zero (-31 to +4 mm). Sliding HaWoR's hand along its viewing ray onto the held object takes a perfectly-decided lock from 200 to 118 mm. With stage 4's estimated object poses none of it beats the constant, so the held-hand fill is waiting on stage 4. Best pairs: 82% precision at 49% recall, or 61% at 72%. Project doc, stage 5.
- **Open, in the order I would take them:** the grasp lock's slide (3 Dec night, `pipeline/analysis/lock_error_split.py`: the remaining 118 mm is the wrist's start error, which cannot grow through a gap and does not involve rotation; most of it is still along the viewing ray, a perfect slide would give 85 mm, and 4 of 294 departures hold half the error. An earlier note here said the error was sideways; that was wrong); looking at those few gross failures by eye; stage 4's held-object tracking; the holding script on ARCTIC; a contact detector and a release test are worth little on current numbers; stage 4's held-object problem (a "lost" test with re-registration, scored on the DexYCB tracks after the lift; carrying the object on the hand while held; Metric3D rescaled per clip; MegaPose as an RGB-only candidate; masks from SAM 2 in place of true masks); a way to flag a bad gravity plane; floor height without ground truth. Proposed for capture (stage 0): record an IMU, because gravity is what failed on ARCTIC, and consider a depth sensor, because object pose failed without one (tested 3 Dec on DexYCB with real RealSense depth: 9 mm median against 98 mm with Metric3D, though from fixed cameras at table range, not a head rig).
- **Blocked on the user, not worked around:** HOT3D access, pushing `main`, and stage 0 capture.
- **A "lost" test keeps more of the grasped object (4 Dec):** `run_pose.py --lost through|cover` re-registers when the tracker's pose stops agreeing with the depth image or the mask. On DexYCB subject 04 (held out), frames within 20 mm for the grasped object after the lift go from 41% to 56% (see-through; the alarm needs only sensor depth, but each re-registration was still given the true mask) and 63% (mask cover, given the true mask, so an upper bound); registering every frame gives 66%, with a quarter of frames 20 to 50 mm off. Table objects are unchanged. Rerun with SAM 2's masks in place of the true ones (one prompt per object on frame 0, `box/components/sam2/object_masks.py`, `run_pose.py --mask_file`): the same numbers, 56% and 62%, so the gain does not depend on true masks. Open: a moving-camera clip where objects leave view, the 20 to 50 mm near misses under the hand, both tests together, carrying the object on the hand. Project doc, stage 4, "A 'lost' test and re-registration: results".
- **The holding lock holds up on ARCTIC (4 Dec):** `HOLD_ROOT=outputs/arctic-pilot pipeline/analysis/holding_signal.py`, 12 sequences, nothing retuned. True decision with HaWoR's hand slid along its ray: 113 mm against 354 for the resting constant on frames after a true hold (OakInk2: 118 against 246); with the true hand 37 mm. The rule "near after the slide" beats the constant over all unseen frames there (-57 mm, interval -109 to -10), since a third of ARCTIC's unseen frames follow a hold. Reading: the hand's position at the last seen frame is what limits stage 5. Project doc, stage 5, "The 'is holding' signal on ARCTIC".
- **Catching gross hand failures cheaply did not work (4 Dec):** `pipeline/analysis/hand_gross.py` (flicker, reach, speed; the "from last trusted frame" rows in `holding_signal.py`). OakInk2 lock 118 to 90 mm with an interval of -77 to +1, ARCTIC unchanged; the bar set beforehand was not met. 12% of OakInk2's observed hand-frames are over 150 mm off and nine in ten of those are a real hand at the wrong distance, so the depth along the ray is the work. Project doc, stage 2.
- **The whole pipeline runs from one command (4 Dec, night):** `xray-rebuild/pipeline/run_clip.py <clip folder>` (video.mp4 plus inputs.json: K, MANO folder, objects with mesh and frame-0 box, camera-to-head calibration, camera height). Every spec row is a step; rows not built are written to the clip's manifest.json as absent, never filled. Stage 5 is now a module (`stage5_fill.py`) that matches `end_to_end.py`'s chain exactly; its two constants are in `pipeline/params/stage5_oakink2.json` with their source (fitted on all 23 OakInk2 sequences; the holding threshold comes out 0 with colour-only object poses, so the fill is the resting constant). Tested on the Mac on a copy of scene_01__A001 with no ground-truth files: every CPU step ran, and the final hands equal the measured chain (`pipeline/tests/test_run_clip_regression.py`; stage 6 is 0.8 mm off the stored 2 Dec clip because stage6_hands.py changed on 3 Dec). **Not yet run on the box:** the new no-truth adapters `box/components/sam2/object_masks_boxes.py` and `box/components/megapose/run_clip.py`, and the runner's HaWoR and OmniEgoCap calls. The box at 157.151.155.254 did not answer SSH at the time.
- **Sweep 1 is done: the chain on the 8 OakInk2 pilot clips (5 Dec).** No failed steps. Final mean joint error: median 166 mm, range 78 (the tuning clip) to 325 **[bench: 8 clips, one dataset]**. `pipeline/eval_budget.py <chain folder>=<sequence folder> ...` splits each clip's error by cause: hands out of the image filled by the prior 80 mm of the 166, depth on seen hands 49, hands in the image that HaWoR did not report 36. Checks done before fixing: true object poses change the final number by 2 mm and the grasp lock makes out-of-view frames worse (on these clips hands leave view empty), so the stage 5 threshold refit is dropped and the lock rule changes instead; the seen hand is the right size but up to 30% too far, and scaling it to its 2D keypoints' size gives 60 to 43 mm with no truth; the body solve's wrists are no better than the prior out of view. The object branch misses its bars on every clip (median 150 mm, meshes 0.82 to 4.55 times true size) and holds the three slowest steps. Order of fixes (Proposed): footprint rescale in stage 6, lock rule and ghost gate, then the prior's training data; rerun the sweep after each. Runs are on the box in `scratch/chain/sweep1/`, diagnosis runs in `scratch/chain/oracle/`. Project doc, "Sweep 1".
- **Working order changed, and the first full pass is done (4 Dec, late).** The user's instruction: implement every row's real tool (no stand-ins), pass ONE clip end to end, find the errors, fix the worst stage, then a larger sweep. `run_clip.py` now runs 20 steps with the real tools for 4.1 (Hands23 into SAM 2), 4.3 (SAM 3D Objects), 5.6 (a learned prior trained on ARCTIC), 0b.3, 1.3, 1.6, 1.7, 4.5, 5.5, 6.3 to 6.6 and 3.3, given only the video, the intrinsics, the camera-to-head calibration and the wearer's hand shape. On the tuning clip `scene_03__A004` it finished with none failed in 93 minutes; final mean joint error 118 mm **[bench: one clip]**. Score a run with `pipeline/eval_chain.py <chain folder> <sequence folder>`, draw it with `pipeline/render_chain.py`. The chain folder is `~/xray/scratch/chain/scene_03__A004` on the box; scores, manifest and overlay are copied to `xray-rebuild/outputs/chain/`. **Largest errors, in order:** the object finder (1 of 3 found, 3 of 5 tracks false, which then wrecks masked SLAM and the contact push); the contact push (hands 82 to 118 mm); object pose (186 mm median); the elbow tie (70 to 109 mm); hand depth (+32 mm). **After passes 2 and 3 (5 Dec, early):** false object tracks dropped, contact push not applied, image elbows off, masked SLAM off (it broke gravity): 78 mm, gravity 0.9 degrees. Remaining, largest first: object pose (185 mm median), hands out of view (279 mm), hand depth (+30 mm). **Running:** the 7 other pilot sequences through the chain, `~/xray/scratch/chain/sweep1/<sequence>` on the box, log `~/xray/logs/sweep1_*.log`, done marker `logs/sweep1_done.log`; table with `python pipeline/eval_chain_table.py scratch/chain/sweep1/*`. **Next after the sweep:** pick the worst stage from the distribution. Known before it finishes: the grasp lock cannot fire in the chain because `params/stage5_oakink2.json` has a hold threshold of 0.0 m (fitted on old no-depth poses); refit it with `fit_stage5_params.py` on the chain's poses. Project doc: "First full pass on one clip". New box environments: `envs/hands23`, `envs/sam3d`, `envs/rtmw`, `envs/stage6` (CPU steps), and `libnvidia-gl-580` was installed so MegaPose renders on the GPU. Prior checkpoints: `$XRAY_FS/checkpoints/prior/arctic_{a,b}.pt`.
- **Read `xray-rebuild/pipeline-spec.md` next (4 Dec, evening).** It replaces the earlier order of work: one row per step for stages 0b to 6 and end to end, with default, alternative, dataset, bar and status; work it top to bottom and update the Status cell in the same commit as each result. The user settled that the rig has no depth sensor and no IMU, that a learned motion prior (5.6) and meshes from video (4.3) are in scope, and that stage 1 starts with a small sweep of camera-path candidates on four sequences. Bars marked (new) there are Proposed. Box jobs were stopped at that point with outputs kept: DexYCB both-alarms 159 of 160 videos and perfect-depth every-frame 127 of 160 (both written up, project doc stage 4, "Two follow-ups on DexYCB: results"); OakInk2 SAM 2 object masks 18 of 24 sequences, no pose runs with them yet (`scratch/oak.sh` and `scratch/oak_a.sh` on the box rerun and skip what exists). MegaPose's install (`box/components/megapose/setup.sh`) was blocked by the permission check and needs the user. A first end-to-end script exists (`pipeline/end_to_end.py`, protocol in the project doc, stage E).
- **Committed to `main` on 2 Dec 2026, not pushed.** Scripts are under `xray-rebuild/box/` and `xray-rebuild/pipeline/`; results under `xray-rebuild/outputs/` are gitignored and live only on the Mac and the Lambda filesystem.
- **The box bills until the user terminates it** in the Lambda dashboard. Everything worth keeping is on the Lambda filesystem `shao` (weights, built images, results, logs); datasets on the box's own disk are re-downloadable.
- **Waiting on the user:** Review 1 (reading the results and picking candidates), the ARCTIC login, the Discord webhook for alerts, and the commit question.

## Repo housekeeping at handoff

- All of the 2026-11-23 session is committed on `main` and pushed. The branch `claude/glove-model-so101-firmware` holds the same work and can be deleted.
- `hardware/fpc/build/` (gitignored) matches the committed designs. Rebuilding needs `references/FlexiTac`, which the main checkout does not have; this session used the copy in the `flexitac-hardware-design-940511` worktree through a temporary symlink at `references/FlexiTac`, removed afterwards. `scripts/fetch_refs.sh` restores it properly.
- `.claude/launch.json` defines two local preview servers: the camera tool (port 8765) and the glove model viewer (port 8766).
- The STM32 Arduino core (3.1.0) is installed as of 2026-11-24. The firmware README has the install command for another machine.
- Other worktrees under `.claude/worktrees/`: `isaac-lab-cloud-gpu-7651a4` has **uncommitted** changes (a `scripts/` folder, `.env.example`, a README edit) that are not on `main`. This session did not touch them.
