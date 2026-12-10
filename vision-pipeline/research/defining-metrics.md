# Defining the project: research notes for the metrics section

Notes to write from, not finished prose. Citation keys like `[hawor]` point to [bibliography.md](bibliography.md).

Tags: **[src]** read in the source. **[src, unverified]** came only from a search summary or a re-evaluation I did not read myself. **[calc]** my arithmetic. **Proposed** means my suggestion, not decided.

---

## 0. What Markov actually claimed

Full notes: [markov-xray/README.md](markov-xray/README.md). I read the thread in Chrome and downloaded all six videos `[markov-xray]` **[src]**.

What the thread shows:
- **Output:** 21 keypoints per hand, plus a forearm line. 3D views also show a full-body figure in a world frame.
- **Input:** every clip is a wide-angle head camera.
- **Scenes:** cloth and bag occlusion, thick gloves, steam, dim light, juggling, yo-yo string tricks.

The claims and the evidence behind them:
- **"Uses the dynamics of the environment"**: the only method hint.
- **"Discard rate under 1% on production data"**: their own metric.
- **The comparison**: one 2×2 video against WiLoR, "Perceptron 1.0" and "NVIDIA EgoHand", on four scenes they picked and judged themselves.
- **No numbers anywhere**: no error, dataset, ground truth or stereo comparison. "mm accurate" and "rivals stereo" are unsupported.
- **Only 2D-checkable**: every overlay is 2D, so depth accuracy can't be judged from the demo.

So your goal statement copies marketing words that were never defined. That makes this section the real contribution: turning each phrase into a number someone can check.

---

## 1. The current problems with pure ego video

### Occlusion
Two kinds behave differently and need separate tests:

- **In-frame occlusion.** The hand is in view but covered by an object, the other hand, or its own fingers.
  - DexYCB bins test frames by how much of the hand is occluded (50–75% and 75–100%) `[dexycb]` `[hawor]`.
  - Error grows as occlusion grows. In HaWoR's DexYCB table, Spurr et al. go from 6.83 mm (all frames) to 10.65 mm (75–100% occluded). HaWoR goes from 4.76 to 5.07 mm. **[src]**
  - Caveat: HaWoR's caption calls that column PA-MPJPE but the header says MPJPE. The paper is inconsistent.
- **Out of frustum (OOS).** The hand leaves the camera's view entirely. This happens constantly in ego video: you look at the jar while your other hand reaches for the lid.
  - Per-frame methods give nothing at all on these frames.
  - HOT3D is useful here because its mocap labels hands even when they are out of view `[hawor]` `[hot3d]`.
- **"Full occlusion"** in the Markov sense most likely means both kinds: zero pixels of the hand visible for some stretch of time.

### Jitter
- Per-frame estimators make each frame's guess independently, so the joints shake frame to frame even when the hand is still.
- Average position error hides this. A method can be 5 mm off on average and still vibrate visibly.
- Jitter shows up only in derivatives: velocity, acceleration, jerk.
- WHAM, GVHMR and TRAM smooth their output but still get the high-frequency dynamics wrong `[htd-refine]` **[src, unverified]**.

### Why stereo depth works
- Two cameras a known distance apart (the baseline *B*) see the same point at slightly different image positions. That offset is the disparity *d*.
- Depth comes from geometry, not learned guessing: **Z = f·B / d**, with *f* the focal length in pixels.
- Error grows with the square of distance: **δZ ≈ Z²·δd / (f·B)**.
  - Example, with numbers I picked to look like a headset: f = 700 px, B = 60 mm, Z = 0.5 m (arm's length).
  - 0.1 px matching error gives ≈ 0.6 mm depth error. 0.5 px gives ≈ 3 mm. **[calc]**
  - These are illustrative values, not any real camera's spec.
- A monocular camera has *B = 0*. Absolute depth is unobservable from geometry alone, so it has to be inferred from priors: known hand size, learned depth.
  - That is why monocular methods get articulation (finger shape) right but get placement (how far away the hand is) wrong.

### Why previous monocular methods aren't mm-accurate
The headline "mm" numbers in papers are almost always **after alignment**, and alignment removes exactly the errors that matter for a robot. Here is the ladder from easiest to hardest on HOT3D:

| Alignment level | What it removes | Best number I found (HOT3D) |
|---|---|---|
| PA-MPJPE (Procrustes: rotate, translate, scale to fit GT) | global position, rotation and scale | HaWoR 4.79 mm `[hawor]` · ACE-Ego-Hand 6.4 mm `[ace-ego-hand]` **[src]** |
| Wrist-aligned MPJPE (ACE's MPJPE-p) | global position only | ACE-Ego-Hand 12.9 mm; WiLoR 31.0 mm; HaMeR 68.3 mm `[ace-ego-hand]` **[src]** |
| Camera-frame translation error (ACE's CT-p) | nothing | ACE-Ego-Hand 0.025 m = 25 mm `[ace-ego-hand]` **[src]** |
| World-frame, whole trajectory aligned (WA-MPJPE) | one rigid fit per 100-frame segment | HaWoR 11.27 mm; WiLoR+SLAM 39.49 mm `[hawor]` **[src]** |
| World-frame, first frame aligned (W-MPJPE) | only the start pose | HaWoR 33.20 mm; HaMeR+SLAM 156.03 mm `[hawor]` **[src]** |

- Only the top row is single-digit mm. So "mm accurate" is already true for finger shape and is not yet true for where the hand is.
- For comparison, a stereo headset's built-in tracker (Quest 2) measured about 1.1 cm average fingertip error, 9.6° joint-angle error and 45 ms delay `[quest2-accuracy]` **[src, from search summary]**.

**Do not rank across protocols.** HaWoR on HOT3D appears three different ways:

| Source | W-MPJPE | WA-MPJPE | Notes |
|---|---|---|---|
| HaWoR's own Table 3 | 33.20 mm | 11.27 mm | — |
| EgoXperience re-evaluation | 56.30 mm | 29.80 mm | **[src, unverified]** |
| ACE-Ego-Hand | — | — | Runs HaWoR's camera-space front end only, with SLAM and infiller off, plus a penalty for missed hands. 71.4 mm MPJPE-p, so not comparable to the other two. |

---

## 2. Making each claim measurable

### "No jitter"
Three different quantities go by this name. Never put them in one column.

| Name | Formula | Unit | Needs GT? | Used by |
|---|---|---|---|---|
| **Jitter** (WHAM) | mean ‖x[t+3] − 3x[t+2] + 3x[t+1] − x[t]‖ · fps³, i.e. the third difference (jerk) | reported in **10 m/s³** (code divides by 10) | no, prediction only | WHAM, GVHMR body eval `[wham]` **[src: WHAM code, read]** |
| **Accel error** | mean ‖(x̂[t−1] − 2x̂[t] + x̂[t+1]) − (x[t−1] − 2x[t] + x[t+1])‖ · fps², i.e. the second difference of prediction minus GT | m/s² | yes | HMMR lineage, WHAM, HaWoR `[wham]` `[hawor]` |
| **Jitter** (ACE) | mean second temporal difference of predicted joints | mm/frame² | no | ACE-Ego-Hand `[ace-ego-hand]` |

- "No jitter" can't mean zero. Real hands accelerate, and real hands have jerk.
- **Proposed definition:** "no jitter" means the predicted motion's jerk is no higher than the ground-truth mocap's jerk under the same formula on the same clip, i.e. jitter ratio pred/GT ≤ ~1.1. Also report accel error against GT.
- That framing captures both failures: shaking (ratio ≫ 1) and over-smoothing (low jitter but high accel error, because fast motion is lagged).
- Reference points on HOT3D:
  - HaWoR Accel: 5.41 m/s². WiLoR+SLAM: 8.02. HaMeR+SLAM: 19.25 `[hawor]` **[src]**
  - ACE jitter: 3.16 mm/frame². ViDiHand: 3.74. WiLoR: 17.98. HaMeR: 23.63 `[ace-ego-hand]` **[src]**

### "Full occlusion"
**Proposed:** report three strata separately.

1. **Visible**: on-screen, under 50% occluded.
2. **Heavily occluded**: on-screen, 50–100% occluded. DexYCB bins exist, but DexYCB is not egocentric (see §3).
3. **Out of sight**: ACE's gate applies. A hand is OOS if none of its 21 GT joints projects inside the image at depth above 1 cm `[ace-ego-hand]`.
   - Report error vs **gap length** (0.5 s, 1 s, 2 s, 5 s out of view). A 10-frame gap and a 5-second gap are different problems.
4. **Fully hidden in view** (Proposed, 1 Dec 2026): in frame, 0% of the hand visible, from rendering ground-truth hand and object meshes. No dataset labels this or reports a count (`occlusion-datasets.md`). Same gap-length bins.

What exists now on the OOS stratum:

| Method | ARCTIC | HOT3D | Source |
|---|---|---|---|
| ACE-Ego-Hand | 35.2 mm | 38.6 mm | `[ace-ego-hand]` **[src]** |
| WildHands | 135.4 mm | 126.4 mm | `[ace-ego-hand]` **[src]** |
| ViDiHand | 149.1 mm | 151.7 mm | `[ace-ego-hand]` **[src]** |

- These are **wrist-aligned**, so they score the hand's shape while hidden, not where it is. ACE says so itself.
- No paper I found certifies absolute placement while out of view. HaWoR's infiller ablation is the closest:
  - test set: HOT3D invisible segments
  - Proposed infiller: W-MPJPE 66.25 mm
  - linear interpolation: 75.01 mm
  - freezing the last pose: 116.79 mm `[hawor]` **[src]**
- Tasks that produce full occlusion naturally:
  - reaching into a bag, drawer or cabinet
  - hand behind or under an object: wiping under a table, holding a pot from below
  - the second hand out of view while the first works
  - hand-over-hand: two-hand assembly, tying, folding
  - tool use where the tool covers the fingers

### "Rivals stereo depth estimation"
- **Proposed test:** the same frames run two ways.
  - Monocular: one camera only.
  - Stereo: two cameras, triangulated.
  - Compare camera-frame and world-frame error, not PA.
- **Parked until the user has HOT3D (1 Dec 2026).** No other dataset found has an egocentric stereo pair with mocap ground truth.
- **HOT3D makes this possible** without new hardware.
  - Aria frames include one RGB and two monochrome images. Quest 3 frames include two monochrome 1280×1024 images `[hot3d]` **[src]**
  - So the stereo pair and its mocap GT are already recorded. The baseline length and focal length are in HOT3D's calibration files; I have not read them.
- A target error range has to come from that experiment. I could not find a published "stereo hand tracking error" I trust:
  - UmeTrack (Meta, multi-view headset tracker) reports MPJPE around 9–11 `[umetrack]`, units unconfirmed **[src, unverified]**.
  - Cross-dataset, HOT3D reports UmeTrack-trained MKPE of 24.2 on Quest 3 vs 13.6 on its own test set `[hot3d-mv]` **[src, unverified]**
  - Quest 2 built-in tracker: about 1.1 cm fingertip error `[quest2-accuracy]`.
- Depth camera spec for scale: RealSense D405 is "±2% at 50 cm" `[d405]` **[src]**, which is ±10 mm at 50 cm **[calc]**. An aggregator's "<0.1 mm" for the D405 has no datasheet behind it, so ignore it.
- **Proposed bar:** "rivals stereo" means monocular camera-frame MPJPE (no alignment) within ~1.2× of two-view triangulation on the same HOT3D clips.

### "mm accurate"
- Name the alignment level every time (see the ladder in §1).
- **Proposed:** state results as **world-frame W-MPJPE** (100-frame segments, first-frame aligned, HaWoR/SLAHMR protocol), alongside PA-MPJPE for comparability.
- "mm accurate" means W-MPJPE under ~10 mm. Today's best is 33 mm (HaWoR), so that is a stretch goal.
- Mocap ground truth itself is about ±0.2–0.3 mm per marker (OptiTrack spec) `[optitrack]` **[src]**.
  - But MANO fitting to markers adds more error than that, and I found no paper quantifying it.
  - So nothing can be judged more accurate than the GT fit; treat ~1–2 mm as the floor **[est]**.

### "Worst of conditions"
| Condition | Why it breaks ego video | Dataset that tests it |
|---|---|---|
| Out of frustum | no pixels | HOT3D, ARCTIC (via ACE's OOS gate) |
| Two hands interacting / bimanual | hand-hand occlusion, left/right swaps | ARCTIC `[arctic]`; HaWoR lists L/R identity errors as a limitation |
| Grasp / object contact | object covers fingers | HOT3D, ARCTIC, DexYCB (third-person) |
| Fast motion, motion blur | smeared pixels | BlurHand `[blurhand]`: synthetic blur from InterHand2.6M, not egocentric |
| Fast head motion | camera trajectory error becomes hand error | HOT3D world-space; HaWoR's camera ATE table |
| Low light | noise, less texture | **no hand-pose dataset found**; HOT3D has diffuser panels "for illumination variability" `[hot3d]` but not a low-light benchmark |
| Unseen domain (kitchen, workshop) | train/test gap | HOI4D zero-shot in ACE; EPIC-KITCHENS (qualitative only, no GT) `[hawor]` |
| Long sequences | drift | none with GT beyond minutes; HOT3D is 833 min total but per-clip lengths unchecked |

- Markov's demo scenes are a good qualitative checklist:
  - jeans or bag over the hand
  - thick rubber gloves
  - black gloves on snow
  - steam
  - a dim, orange-lit console
  - juggling in hard sun
  - yo-yo string
  - overlapping hands
  - tool use
- Low light, gloves, and transparent or shiny objects have no benchmark I could find.
- If you want those, you'll need your own clips with a reference: a stereo camera or depth camera rigidly mounted next to the mono camera. That gives relative ground truth, not mocap-grade.

---

### Hand size and scale (decided 2026-11-29)

**No per-person hand measurement.** The pipeline has to work on any ego video, including video someone else already recorded, so scale must come from the video alone. Three options:

- **Steady shape:** estimate the hand shape once per clip by averaging over frames (DexCanvas-style `[dexcanvas]`). This stops size from changing frame to frame but keeps any consistent size error.
- **Known geometry:** use contacts with known surfaces (fingertips on a SLAM-tracked table) and objects of known size.
- **Metric depth:** use a depth-estimation model to fix SLAM's scale, as HaWoR does `[hawor]`.

**Proposed ablation, parked until HOT3D:** HOT3D ships a scan of each participant's hands `[hot3d]`. Running once with the true scanned shape and once with the estimated shape shows how much error comes from unknown hand size. That answers the question without measuring anyone.

## 3. The test suite

**Hands**

| Dataset | Egocentric mono stream? | Ground truth | What it tests | Use for |
|---|---|---|---|---|
| **HOT3D** `[hot3d]` | yes: Aria RGB, plus mono pairs on Aria and Quest 3 | OptiTrack markers on hands and objects, several dozen cameras, labels out-of-view hands | world-space, out of frustum, mono vs stereo | **later** (parked until access): W/WA-MPJPE, Accel, OOS, stereo comparison. ARCTIC and OakInk2 cover the first four meanwhile |
| **ARCTIC** `[arctic]` | yes: 1 egocentric view, plus 8 third-person | 54 Vicon cameras; MANO, SMPL-X body, articulated objects | bimanual, severe occlusion, also body | **primary for now**: world error, occlusion, OOS, **body** |
| **Ego-Exo4D hand pose** `[egoexo4d]` | yes (Aria) | 3D from multiple exo cameras, so labelled even out of view | real skilled tasks, in the wild | realism check; challenge numbers (MPJPE ~25–30 mm, PA ~8–11 mm) exist **[src, unverified]** |
| **DexYCB** `[dexycb]` | **no**: 8 fixed RealSense D415 around a tabletop | multi-view RGB-D annotation | in-frame occlusion bins | occlusion curve only; say it's third-person |
| **BlurHand** `[blurhand]` | no (InterHand2.6M-derived) | inherited from InterHand2.6M | motion blur | blur stress test |
| HOI4D, H2O, OakInk2 | used by ACE-Ego-Hand | not checked | — | optional; check before citing |

**Body** (for the replay-in-sim output)

| Dataset | Egocentric? | Ground truth | Use for |
|---|---|---|---|
| **ARCTIC** | yes | SMPL-X from Vicon | upper body with hands |
| **Aria Digital Twin** `[egoallo]` | yes (Aria) | OptiTrack, 57 joints | full body from head-worn camera |
| AMASS / RICH | no: ego poses are synthesized from mocap | mocap / SMPL | body prior sanity checks |

- Body numbers are rough. EgoAllo, the best egocentric full-body method I found, gets:
  - 119.7–129.8 mm MPJPE on AMASS
  - 155–173 mm on Aria Digital Twin `[egoallo]` **[src: Table 1 read; Table 2 summary-derived]**
- That is 10× worse than hands. Most of the body is never in an egocentric camera's view.
- So "mm accurate" should be a **hands** claim. For the body, a sensible goal is "plausible and grounded" (EgoAllo's ground-contact score GND, foot sliding).
- EgoAllo also shows body constraints cut world-frame hand error a lot on Ego-Exo4D:
  - HaMeR: 237.9 mm
  - EgoAllo-Mono: 131.5 mm
  - PA-MPJPE barely moves, ~13–15 mm.
- That's a good argument for fitting body and hands together.

**Baselines to run against**

| Method | What it represents | Source |
|---|---|---|
| HaMeR | per-frame | `[hamer]` |
| WiLoR | per-frame, strongest | `[wilor]` |
| HaWoR | world-space with SLAM and infiller | `[hawor]` |
| Dyn-HaMR | optimization | — |
| ACE-Ego-Hand | video-diffusion features, best OOS numbers so far | `[ace-ego-hand]` |
| EgoAllo | body | `[egoallo]` |
| Stereo triangulation on HOT3D pairs | the "stereo" bar | — |

**Metric sheet to report on every run (Proposed)**

| Metric | Strata |
|---|---|
| PA-MPJPE | visible / occluded / OOS |
| W-MPJPE | visible / occluded / OOS |
| WA-MPJPE | visible / occluded / OOS |
| Camera-frame MPJPE vs the stereo baseline | — |
| Accel error | — |
| Jitter ratio (pred/GT, WHAM formula) | — |
| OOS error vs gap length | — |
| Recall / missed-hand rate | so a method can't win by skipping hard frames (ACE's "-p" penalty idea) |
| Discard rate | share of frames output as missing or low-confidence; Markov's "<1%" metric, made checkable |
