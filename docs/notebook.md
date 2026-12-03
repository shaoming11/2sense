# Notebook

A dated log of what was tried and what came of it, newest first. The design doc records the current design; this records the path, including dead ends. Number tags are the same as everywhere else: **[src]** read from a source, **[calc]** worked out, **[est]** estimated.

---

## 2026-12-03: X-Ray rebuild. Object 6D pose works when the depth is right; a real depth sensor is right enough for objects at rest, and nothing tested keeps hold of the object in the hand

This entry is about `xray-rebuild/`, not the glove. It covers 2 and 3 Dec. Numbers are **[bench]** (measured here) unless tagged otherwise. Full tables are in `xray-rebuild/xray-rebuild-project.md`, stage 4.

**What was wanted.** Stage 4 of the pipeline: where each handled object is, as a position and rotation per frame (a "6D pose"). An earlier test had shown that if the object's pose is known exactly, a hidden hand can be carried along on the object it holds to within 28 mm (median 4). The question was how much of that survives when the object pose is estimated.

**What was built.**

- A fourth image on the rented box for FoundationPose (commit a1b694b), which takes a mesh of the object, a mask on one frame and a depth image per frame: `box/components/foundationpose/`.
- A runner, `run_pose.py`, that registers each object once it is clearly in view and then tracks it, and a scorer, `pipeline/eval_obj_pose.py`.
- Object ground truth for three datasets: OakInk2 (24 head-camera sequences), ARCTIC (15, hinged objects split into two halves) and DexYCB (320 fixed-camera videos with a real depth sensor).
- Meshes and masks are the true ones throughout. Only the depth changes: true depth drawn from the meshes, Metric3D's estimate from the video, none at all (RGBTrack's scheme of guessing a distance until the outline's area matches), and on DexYCB the RealSense D415's recorded depth.

**What came of it.** Median object error:

| Depth given | OakInk2, 80 objects | ARCTIC, 30 halves | DexYCB, 1,210 tracks |
|---|---|---|---|
| True, drawn from the meshes | 5 mm | 5 mm | 4 mm |
| Real sensor (D415) | not recorded | not recorded | 9 mm |
| Metric3D estimate | 159 mm | 194 mm | 98 mm |
| None | 178 mm | 296 mm | 26 mm |

The hidden-hand test on OakInk2, rerun with estimated object poses (same 1,754 hand-frames, mean and median): true poses 28 (4) mm; poses from true depth 89 (19); from Metric3D depth 155 (57); from no depth 597 (103).

1. **The pose network is not the weak part; the depth is.** On OakInk2 Metric3D put the objects 23% too far, and the pose error followed it (correlation 0.94). On DexYCB its median was right but it was off by a different amount in each video (0.85 to 1.26), the same for every object in that video, so a single correction factor would not fix it and one per video might.
2. **A real depth sensor is good enough for objects that are sitting still.** On DexYCB, 838 of 890 objects left on the table were within 20 mm, against 862 with perfect depth. The sensor and the labels agree to 1 to 2% in depth, with 4% of object pixels empty (the labels were fitted to that sensor, so this is agreement, not accuracy).
3. **The object in the hand is lost.** After the hand lifts it, sensor-depth tracking holds 41% of frames within 20 mm, and 169 of 289 tracks that started well have lost the object by the end of the clip. Most of those are gone outright: 144 are more than 100 mm off at the end. Perfect depth still loses 108 of 297. So part of this is the tracker under a hand, not the sensor.
4. **A wrong depth image is worse than none.** On DexYCB, no depth (26 mm) beat Metric3D depth (98 mm).
5. **Tracking from one registration runs away when the object leaves view** (OakInk2: mean error 321 mm against 110 mm when it is registered again on return). A real pipeline needs a test for "lost" and a way to register again.
6. **Rotation depends on the mesh.** 2 degrees on ARCTIC's textured objects, poor on OakInk2's low-detail scans (28 of 80 objects in the right place but turned), and meaningless for cans, bowls and blocks.

Top row: perfect depth, frames 0, 30 and 60. Bottom row: sensor depth. The green dots are the estimated poses. With sensor depth the box's estimate stays on the table while the hand carries the box away. Frames are from DexYCB (CC BY-NC 4.0).

![DexYCB, estimated object poses with perfect depth (top) and sensor depth (bottom)](notebook-img/2026-12-03-xray-dexycb-true-vs-sensor-depth.jpg)

**Mistakes of mine, and how each was caught.**

- **ARCTIC, black first frame.** 14 of 15 videos open on a near-black frame and objects were being registered on it. Caught because the true-depth row, which should have been near perfect, was not. Fixed with a brightness rule.
- **ARCTIC, wrong half swinging.** My ground-truth script read the dataset's part labels the wrong way round, so the microwave's body swung and its door stayed still. Boxes and notebooks looked fine either way. Caught by drawing the ground truth over the video. The first ARCTIC table had already been committed; it was flagged, then replaced by a third run.
- **The brightness rule then broke DexYCB.** Half its videos are dim on every frame because the table is black, and a first test registered nothing. The rule is now a setting, off for DexYCB.
- **A memory leak killed workers silently.** Running many videos in one process grew by about 0.8 GB each; the kernel killed the workers and the filtered logs showed nothing. Only the count of output files gave it away. Runs now restart every 16 videos; the leak itself is not found.
- **An early write-up line said estimated depth was "worse than doing nothing"** when the medians did not show that on OakInk2. Reworded after review. (On DexYCB it did turn out to be true.)

**What these numbers cannot say.**

- "True depth" is drawn from the meshes with no noise or holes. It is a best case, not a sensor.
- DexYCB is the easy case for a sensor: fixed cameras at 0.5 to 1 m, a matte black table, textured objects. A head-worn sensor sees objects closer, while moving, past the hands.
- DexYCB's ground truth was fitted to the same depth cameras **[src: DexYCB paper, section 2.3]**, which favours the sensor row.
- No segmenter and no reconstructed mesh has been run. Every mask and mesh was the true one.

**Afterwards, stage 5 (same day).** With true object poses, deciding which hand is holding which object when it leaves view: rules fitted on three scenes and tested on the fourth reach 82% precision at 49% recall, or 61% at 72%. On the frames after a true hold the hidden-hand error goes from 246 mm (a constant resting position) to 90 to 125 mm. Over all unseen frames it goes from 270 to 257, which resampling says could be chance (-31 to +4 mm): only 13% of unseen frames follow a hold. The bigger gain was not the decision: sliding HaWoR's hand along its line of sight until it touches the held object cut a perfectly-decided lock from 200 to 118 mm. With stage 4's estimated object poses in place of the true ones, none of this beats the constant (186 mm with true-depth poses, 290 with Metric3D-depth poses), so the held-hand fill waits on stage 4. I first wrote this up as "the bar is met"; the error bars were added after review and took that back. Script: `pipeline/analysis/holding_signal.py`.

**Proposed next.** A "lost" test with re-registration, scored on the DexYCB tracks after the lift; carrying the object on the hand while it is held, which needs the same "is holding" signal the hidden-hand fill needs; Metric3D rescaled per clip; MegaPose, which was built for colour images alone. For capture: a depth sensor on the head rig looks worth having, on evidence that comes from fixed cameras.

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
