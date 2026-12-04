# X-Ray rebuild: pipeline spec, stages 1 to 6

**Status: Proposed draft, 4 Dec 2026. Colour video only: no depth sensor and no IMU on the rig.** Nothing in it is decided until the user agrees. It is extracted from `xray-rebuild-project.md`, which stays the record of each test. This file is the list of what must exist for stages 1 to 6 to be called finished: one row per step, with its tool, the alternative it is compared against, the dataset, the bar and where it stands.

All numbers are **[bench]** from the project doc unless tagged. The eleven bars first set in this file were accepted by the user on 4 Dec. A bar marked **(new)** was added after that, when the empty cells were filled, and has not been seen by the user. Tools tagged **[est: named from memory]** were added the same way: the repo, licence and inputs of each must be read before its protocol is written, and a tool that turns out not to fit is replaced in the row. **Those repos were read on 4 Dec** (access and build pins only, nothing run): the tags are replaced by the results, and the table is in `xray-rebuild-candidates.md`, "Access check of the spec's unread tools". Replacements made there are **Proposed**. **Whether each tool and dataset can actually be run** (downloads reachable, licences, GPU memory, builds) is in `run-feasibility.md`, checked 4 Dec; re-run `box/check_access.sh` before a box job.

## How to read it

- **Default:** the tool Proposed for the step. **Alternative:** what it must be compared against before the step counts as decided. A step with no alternative tested is not decided, however good its number.
- **Status:** *Decided* (default compared against an alternative, bar met or limit stated), *Tested* (a number exists, no comparison or bar missed), *Not built*.
- **Finished** for a stage means every row is Decided, or its limit is stated with a number and the reason it cannot be met on benchmark data.

## Datasets and subsets

| Name | What it has | Full set in use | Screening subset |
|---|---|---|---|
| OakInk2 | Head camera, hands, body, objects and meshes; depth only drawn from meshes | 24 sequences (one is the tuning sequence, `scene_03__A004`) | The 8 pilot sequences |
| ARCTIC | Head camera, hands, body, two-part objects; second dataset, nothing tuned on it | 15 scored sequences (12 have a body run) | 5 sequences, one per subject, fixed by sorted name **(new)** |
| DexYCB | Fixed cameras, real depth sensor, hands, objects and meshes | Subject 04, 160 videos (subject 03 for tuning) | 2 of the 8 cameras for the 20 subject 04 sequences, 40 videos |

Rule for candidates: screen on the subset, run the full set only for one that could become the default. A screening result is reported with its wider interval and never as the final number.

## Stage 0b: masks (runs before stage 1)

| Step | Default | Alternative | Dataset | Metric and bar | Status |
|---|---|---|---|---|---|
| 0b.1 Hand masks | SAM 2.1 large, one box per hand per frame from HaWoR's detector | SAM 2 video predictor from one box; EgoHOS hand masks (**Proposed** as the hand-specific segmenter; weights live, but PyTorch 1.11 and mmcv-full 1.6, so a legacy container) | OakInk2, ARCTIC | Mask overlap with the drawn true hand. Bar: median overlap 0.85 | Tested: built and used by stage 6's outline term; coverage measured on one clip only |
| 0b.2 Object masks | SAM 2.1 large video predictor, one prompt per object | Prompt from a detector in place of the true mask on frame 0 (step 4.1) | DexYCB, OakInk2 | Overlap with the true mask. Bar: stage 4's pose number does not drop (interval of the difference includes zero) | Tested on DexYCB: overlap 0.94 before the lift, 0.77 after; pose result unchanged. OakInk2: masks written for 18 of 24 sequences when the box jobs were stopped, not scored |
| 0b.3 Masks fed to SLAM | Hands, forearms and held objects masked before stage 1 | No masking | ARCTIC (where SLAM fails) | Camera scale and path error with and without. Bar: scale within 0.8 to 1.2 on every sequence | Not built |

## Stage 1: camera, depth, scale, gravity, floor

| Step | Default | Alternative | Dataset | Metric and bar | Status |
|---|---|---|---|---|---|
| 1.1 Camera path | HaWoR's built-in SLAM | One of MegaSaM, ViPE, DROID-SLAM, VGGT behind the same interface. **Proposed next, because none of these gave metric scale:** MapAnything (outputs a metric scale factor; Apache weights `facebook/map-anything-apache`, open), then VGGT-Long wrapping it for long clips, then Pi3X ("approximate metric", CC BY-NC) [src: read 4 Dec, `run-feasibility.md`]. MegaSaM needs its own old container (PyTorch 2.0.1, CUDA 11.8) and is non-commercial through the UniDepth it vendors [src: read 4 Dec] | OakInk2, ARCTIC | Path error after rigid fit and scale against truth. Bar: path error under 30 mm and scale within 0.8 to 1.2 on every sequence | Decided, with the limit stated: HaWoR's SLAM kept after the small sweep (bar met on 3 of the 4 sweep sequences; ViPE 1 of 4; VGGT 0 of 4, it has no metric scale; MegaSaM not attempted). The bar is still missed on the full sets, by scale, where hands and a held object fill the frame; rows 0b.3 and 1.4 are the route. OakInk2, 23 sequences: path error after a rigid fit 2 to 57 mm (median 12), scale 0.28 to 1.21, within 0.8 to 1.2 on 18 of 23 (the 8-sequence pilot alone gave 3 to 25 mm and 0.82 to 1.02). ARCTIC, 15: 8 to 249 mm (median 30), scale 0.10 to 2.44, within the band on 4 of 15 [bench: `scores_clip_hawor.json`] |
| 1.2 Intrinsics | Given by the dataset or a checkerboard | Estimated by the SLAM candidate; **Proposed:** MapAnything's intrinsics, MoGe-3's intrinsics (MIT, open), Depth Pro 2's one focal per video (research-only licence). None states a focal accuracy [src: read 4 Dec] | OakInk2 | Focal length error. Bar: within 2% | Not tested as a step. MINT's own focal was wrong enough to break triangulation |
| 1.3 Metric depth per frame | Metric3D rescaled per clip against the camera path's scale (first to run) | Metric3D as is (measured, fails); Depth Pro (colour only, metric, estimates its own focal length; Apple licence, weights open) and UniDepth V2 (the same, but CC BY-NC) [src: read 4 Dec; both feasible on PyTorch 2.x]; depth saved by the camera-path winner; **Proposed, in this order:** MoGe-3 ViT-L (MIT weights, open, metric depth plus intrinsics), Depth Anything 3 metric (Apache, open), Depth Pro 2 (temporally consistent video mode, research-only licence) [src: read 4 Dec]. A sensor is a reference row only | OakInk2, DexYCB (sensor readings as the reference) | Depth at the hand and at the object against truth. Bar: object pose from it meets step 4.4's bar | Tested, bar missed. Metric3D at the hand: +60 mm mean, bias 0 to +134 mm per sequence. At the object: pose error 98 to 159 mm against 9 mm with a sensor. Rescaled per clip not run |
| 1.4 Scale | From the SLAM candidate | Cross-check against hand size and camera height | OakInk2, ARCTIC | Scale against truth. Bar: within 0.8 to 1.2 on every sequence (as 1.1) | Tested inside 1.1; the three-way cross-check is not built |
| 1.5 Gravity | Plane fitted to feature tracks | Plane from dense multi-view depth with hands and objects masked (not built); plane from Metric3D; GeoCalib (dropped). **Proposed:** table plane fitted to MoGe-2's normal map on the masked table (MIT, open); Perspective Fields as a second only (PyTorch 1.10 pins, weight licence not found) [src: read 4 Dec] | OakInk2, ARCTIC | Angle to true up. Bar: median 3 degrees or less on each sequence | Tested, bar missed. Feature tracks: 14 of 23 within 3 degrees on OakInk2, 2 of 15 on ARCTIC. GeoCalib dropped (80 degrees). With no IMU this has to be met from the video |
| 1.6 Floor height | Plane fitted to feature-track points below the table plane, along the gravity of 1.5 | Camera height minus the body candidate's head height (stage 3) | ARCTIC and OakInk2: true floor is the lowest foot joint of the body ground truth (what the body runs already use) | Height error. Bar: 50 mm | Not built; the body runs take floor height from ground truth |
| 1.7 Flag a bad fit | Gravity fitted on each half of the clip and on the whole; flag when any pair differs by more than 5 degrees | Inlier share of the plane (tried, does not separate); count of triangulated points | OakInk2, ARCTIC | Share of failed sequences (over 5 degrees off) flagged, and of good ones flagged. Bar **(new)**: flags 80% of failed, under 20% of good | Not built |

## Stage 2: hands per frame

| Step | Default | Alternative | Dataset | Metric and bar | Status |
|---|---|---|---|---|---|
| 2.1 Hand pose and position | HaWoR | MINT (run); ACE-Ego-Hand (not run); EgoHandWorld (dropped: its hand detector file is not public). **Proposed in its place:** EgoForce (camera-frame absolute hand pose, fisheye supported; CC BY-NC, open on HF; use our own MANO files, not the copies it bundles) and Dyn-HaMR as a slow world-frame cross-check (optimisation; MIT code, non-commercial use) [src: read 4 Dec] | OakInk2, ARCTIC; DexYCB for the metric-code check only | Shape error after alignment (PA), camera-frame error, wrist depth error, coverage. Bar: camera-frame error under 50 mm | Tested against MINT: level on PA (7.9 and 7.3 mm) and camera frame (83 and 81 mm) on OakInk2. Both place the wrist too far (+61 and +59 mm; +17 and +27 on ARCTIC). Bar missed by both |
| 2.2 2D keypoints | MediaPipe Hands | RTMW hand keypoints through rtmlib (**Proposed**: the only second detector that checked out; onnxruntime, weights open; no published coverage on egocentric video) [src: read 4 Dec] | OakInk2 | Coverage of in-view hands and pixel error against projected truth. Bar: coverage 85% | Tested, no alternative. Coverage 73.9% against HaWoR's own detector at 89.4% |
| 2.3 Observed or inferred flag | HaWoR's mask from before its infilling | Run-length and reach rules of 2.4; MINT's presence score | OakInk2 | Agreement with "a true hand joint is inside the image". Bar **(new)**: 95% agreement | Tested in use, not scored on its own |
| 2.4 Distrust test | Reach over 0.90 m only | Flicker, speed, reach at 0.80 m | OakInk2, ARCTIC | Under 5% flagged and a lock gain whose interval excludes zero | Decided: the three-test version missed its bar (interval -77 to +1 mm); only the 0.90 m reach limit is kept |
| 2.5 Left and right kept consistent | HaWoR's own | MINT's left and right; assignment by which side of the image the forearm enters | OakInk2 | Frames where the estimated left hand is nearer the true right hand than the true left. Bar **(new)**: under 0.5% of observed frames, no run over 5 frames | Not scored |

## Stage 3: body and forearm

| Step | Default | Alternative | Dataset | Metric and bar | Status |
|---|---|---|---|---|---|
| 3.1 Body from head path and wrists | OmniEgoCap | EgoAllo (needs a loader); **Proposed:** AvatarPoser (head and hand poses in, elbows by IK; checkpoint downloadable) and EgoPoser (checkpoints on Drive) [src: read 4 Dec]; a fixed pose and a resting pose as baselines | OakInk2, ARCTIC | Elbow error, camera frame. Bar: at least 20% below the fixed pose with our inputs | Tested against baselines only. OakInk2: 140 against 215 mm, passes. ARCTIC: 113 against 136, fails (17%); passes with true gravity (93) |
| 3.2 Camera-to-head calibration | One shared calibration | Per-recording calibration | OakInk2 | Elbow error difference | Decided: 132 against 128 mm, shared is enough |
| 3.3 Elbows from the image when in view | 2D whole-body detector | Body solve alone (3.1); as the detector, RTMW through rtmlib (onnxruntime, already read) against easy_ViTPose (PyTorch 2.x port of ViTPose; the original needs mmcv 1.3.9 and its OneDrive weights return 403) and MediaPipe Pose (pin 0.10.21 for Linux wheels; no stated support for a head-camera view) [src: read 4 Dec; replacement **Proposed**] | OakInk2 | Elbow error on frames where the elbow is in view. Bar **(new)**: 20% below the body solve alone | Not built |
| 3.4 Unseen wrists from the body | Not used for wrists | Resting constant, stage 5's fills | OakInk2, ARCTIC | Wrist error on frames where the wrist was not given. Bar: below the resting constant | Decided on OakInk2: body 363 mm loses to the resting constant at 270. On ARCTIC it wins only with true gravity (336 against 371) |

## Stage 4: objects and scene

| Step | Default | Alternative | Dataset | Metric and bar | Status |
|---|---|---|---|---|---|
| 4.1 Find which objects are handled | Hands23 (successor to the "100 Days of Hands" detector): per hand a contact state and the box and mask of the touched object; the box prompts SAM 2. **Proposed** in place of 100DOH, whose Google Drive weights no longer exist. Hands23's weights are on the UMich lab server: the file downloads (the user checked in a browser, 4 Dec), but the server's certificate fails verification, so the box cannot fetch it with a normal download. Proposed: fetch once from the Mac and copy it to the Lambda filesystem's weights folder; PyTorch 2.0, CUDA 11.8, detectron2 from source [src: read 4 Dec] | **Proposed, PyTorch 2 route:** SAM 3 with a text or box prompt plus a hand-proximity rule (gated: the user requested access on 4 Dec, pending Meta's manual review); InterFormer (Apache, egocentric hand-object labels, checkpoints on Drive, mmcv-full unpinned) [src: read 4 Dec]; EgoHOS (hand and first- and second-order interacting-object masks; weights live; PyTorch 1.11 and mmcv-full 1.6, so a legacy container) [src: read 4 Dec]; SAM 2 automatic masks kept when the mask moves while a hand is near | OakInk2, DexYCB | Share of truly handled objects found, and false finds. Bar: 90% found | Not built. Every test is told which objects to follow |
| 4.2 Track masks | Step 0b.2 | | | | See 0b.2 |
| 4.3 Mesh | SAM 3D Objects, scaled to metres against depth | The dataset's own mesh (the ceiling); a multi-view reconstruction from the clip's frames with the camera path of 1.1 (**Proposed:** 2D Gaussian Splatting on SAM 2-masked frames, no depth needed, scale from the camera path; non-commercial licence, PyTorch 2.0 pins); **Proposed** single-image alternatives to SAM 3D: TRELLIS.2 (MIT, open, 24 GB) and TRELLIS (MIT, open, 16 GB) [src: read 4 Dec] | OakInk2, DexYCB | Surface distance to the true mesh, size ratio, and step 4.4's pose error using it. Bar: size within 5% | Not built. In scope (user, 4 Dec). Every test so far uses the dataset's meshes. Access: the user's Hugging Face account already has the gated weights (checked 4 Dec). Needs 32 GB of GPU memory and a cu121 stack with several packages built from source (spconv, kaolin, gsplat, pytorch3d, flash-attn); the build is the risk |
| 4.4 Pose per frame | MegaPose colour only, 5 starting poses (first to run; protocol written, install needs a running box; the weights are on an open Inria mirror with no login, checked 4 Dec) | FoundationPose on step 1.3's depth with the mask-cover alarm and re-registration from SAM 2 masks; FoundationPose with sensor depth as the reference row; **Proposed:** GigaPose (colour only, mesh and a mask in; MIT, weights open) and FoundPose (colour only at query time; CC BY-NC, PyTorch 2.3 with CUDA 11.7) [src: read 4 Dec] | DexYCB, OakInk2, ARCTIC | Centre error; share of frames within 20 mm after the lift. Bar: 60% after the lift, table objects 90% | Tested, bar missed without a sensor: 26 mm median with no depth, 98 with Metric3D (DexYCB), 159 to 178 on OakInk2. Reference with a sensor: 62% after the lift (41% without the alarm), table 95%; both alarms together gain nothing over mask cover alone (-0.4 points, -2.3 to +1.1) |
| 4.5 Support surfaces | Plane fit on depth | Plane from feature-track points (the 1.5 fit, which on these clips is the table) | OakInk2 (the table) | Plane tilt and height against the true table (the plane under the resting objects' true poses). Bar **(new)**: tilt 3 degrees, height 20 mm | Not built |

Step 6 of the design (convex pieces and mass for simulation) belongs to stages 7 and 8 and is left out.

## Stage 5: filling hands that leave view

| Step | Default | Alternative | Dataset | Metric and bar | Status |
|---|---|---|---|---|---|
| 5.1 Is this hand holding that object | "Near after the slide" rule | Logistic model on nine features; nearness alone | OakInk2, ARCTIC | Precision and recall against true contact (any joint within 30 mm of the surface). Bar **(new)**: precision 70% at recall 50%, held-out scene or subject | Tested: 55 to 82% precision on OakInk2, 55% on ARCTIC. The extra features add nothing on ARCTIC |
| 5.2 Fill while holding | Grasp lock from HaWoR's hand slid along its viewing ray | Resting constant; body candidate; frozen hand; blend | OakInk2, ARCTIC | Wrist error on unseen frames after a true hold. Bar: beats the resting constant with an interval excluding zero | Decided: 118 against 246 mm on OakInk2, 113 against 354 on ARCTIC. The true hand would give 28 and 37, so the hand's position is the limit |
| 5.3 Fill with an empty hand | Resting constant | Body candidate; HaWoR's infiller; blend | OakInk2, ARCTIC | Wrist error on all unseen frames | Decided for now: nothing beats the constant on OakInk2 (270 mm). It is learned from the same dataset, so it will not transfer to other footage as is |
| 5.4 Lock with stage 4's poses | The lock fed by step 4.4's output | True object poses | OakInk2 | Same as 5.2: beats the resting constant with an interval excluding zero, using estimated poses | Tested on ARCTIC with true-depth poses (gain kept). OakInk2 rerun with the improved poses not done |
| 5.5 Contact labels | Distance from the fitted hand mesh to the object mesh at stage 4's pose, per fingertip, under 10 mm | The contact state from the hand-object detector of 4.1 (image only); the holding rule of 5.1 | OakInk2, ARCTIC | Per hand per frame, against contact from the true meshes. Bar **(new)**: F1 0.7 | Not built |
| 5.6 Learned motion prior | Our own small diffusion model over wrist and finger motion, conditioned on the head path and the object path, trained on OakInk2 and ARCTIC with the scored scenes and subjects held out | WHOLE if released (still "Code (Coming Soon)", checked 4 Dec); EgoAllo's hand output (its body prior covers hands); HaWoR's infiller (measured, loses to a blend). No released replacement for WHOLE was found: GeneOH Diffusion denoises hand-object motion but does not fill gaps (MIT, weights on Drive), HMP is a pose prior with a registration licence [src: read 4 Dec]. The own model stays the default | OakInk2, ARCTIC | Wrist error on unseen frames with an empty hand, against 5.3. Bar **(new)**: below the resting constant with an interval excluding zero on the held-out data | Not built. In scope (user, 4 Dec) |

## Stage 6: global solve

| Step | Default | Alternative | Dataset | Metric and bar | Status |
|---|---|---|---|---|---|
| 6.1 Hands: 2D, smoothness, one shape per clip | `stage6_hands.py` version 0 | The candidate's raw output | OakInk2 (23 untuned), ARCTIC | Jitter, world error, error on the fastest 10% of frames. Bar: jitter down, nothing else worse | Decided: jitter 16.9 to 1.2, fast frames not hurt. Wrist depth gets slightly worse on both datasets |
| 6.2 Outline term | Mesh fitted to SAM 2 hand masks | Version 0 without it | OakInk2 | Camera-frame error on untuned sequences. Bar **(new)**: down 10% from version 0 | Decided if the bar is accepted: 112 to 100 mm (11%), about a third of the gap to truth |
| 6.3 Depth at the hand | The hand's true size as a fixed shape (the dataset's own hand shape stands in for the user's measured hand) with the outline term (6.2) setting distance | The held object's pose when stage 4 is good; step 1.3's depth read at the hand once it passes; Metric3D at the hand (measured, rejected) | OakInk2, ARCTIC | Wrist depth error. Bar: under 20 mm median | Not built. This is the largest open error: it limits 2.1, 5.2 and the body's given wrists |
| 6.4 Wrist agrees with the body | Hand wrist and body wrist tied | Left separate | OakInk2 | Gap between the hand solve's wrist and the body solve's wrist. Bar **(new)**: median under 20 mm, elbow error not worse | Not built |
| 6.5 Contact and penetration | Fingertips on the surface, hand not inside the object | Version 0 with no such term | OakInk2, ARCTIC | Depth the hand mesh sinks into the object mesh, and contact agreement (5.5). Bar **(new)**: mean penetration under 5 mm on contact frames, PA not worse | Not built. Needs 5.5 |
| 6.6 Objects in the solve | Object path smoothed with the hand | Stage 4's output as is | DexYCB, OakInk2 | Object centre error and jitter. Bar **(new)**: centre error not worse, jitter halved | Not built |

## End to end

| Step | What | Dataset | Metric and bar | Status |
|---|---|---|---|---|
| E.1 All six stages chained, no ground truth after the first frame's prompts | Every default above, each fed by the stage before it | OakInk2 screening subset, then all 24; ARCTIC | Each stage's own rows on the chained output. Bar **(new)**: every stage bar above still met; the final number is wrist and object error in the world over all frames, seen and unseen | Tested on OakInk2 (23 sequences), hands only, stage 4 registered once: `pipeline/end_to_end.py`. Mean joint error over all hand-frames 195 mm against 290 for HaWoR as released (-98, interval -153 to -58). Per-stage bars missed at 2.1 (117 mm in view) and 4.4 (23% of object-frames within 20 mm without depth). Replacing one stage with truth: observed hand -86 mm, object poses -5, decision -3, camera path 0. Not yet run: ARCTIC, objects in the world, body, the SAM 2 and MegaPose versions of stage 4 |

## Count

| | Rows | Decided | Tested, not decided | Not built |
|---|---|---|---|---|
| Stage 0b | 3 | 0 | 2 | 1 |
| Stage 1 | 7 | 0 | 4 | 3 |
| Stage 2 | 5 | 1 | 3 | 1 |
| Stage 3 | 4 | 2 | 1 | 1 |
| Stage 4 (4.2 counted under 0b) | 4 | 0 | 1 | 3 |
| Stage 5 | 6 | 2 | 2 | 2 |
| Stage 6 | 6 | 2 | 0 | 4 |
| End to end | 1 | 0 | 0 | 1 |
| Total | 36 | 7 | 13 | 16 |

## What the user needs to settle before this is handed over

1. **Bars: the first eleven were accepted 4 Dec** ("the bars are fine"). The bars now marked (new) were added when the empty cells were filled and are Proposed.
2. **Depth sensor and IMU: settled 4 Dec, the rig has neither** (the user's answer). So steps 1.3, 1.5, 4.4 and 6.3 must be met from colour video alone. None of the four has a default that passes today, and the sensor results on DexYCB are reference rows only. MegaPose, depth rescaled per clip, a gravity fit that works on ARCTIC and a hand-distance fix are required work, not options.
3. **Scope: settled 4 Dec.** 5.6 (a learned prior) and 4.3 (meshes from the video) are both part of "finished" (the user's answer). Each is days of work on its own [est].
4. **Stage 1 candidates: settled 4 Dec.** A very small sweep over all of them first, then the full set on the winner only (the user's instruction). See "Stage 1 sweep" below.

## Stage 1 sweep (the user's instruction, 4 Dec; details Proposed)

**Small sweep.** Four sequences, fixed before any number: from OakInk2, `scene_01__A004` (where every gravity method failed) and `scene_04__A005` (where it worked); from ARCTIC, the two sequences where HaWoR's camera scale was farthest from 1 and nearest to 1. By the saved scores those are `s08__box_use_02` (0.105) and `s02__notebook_use_01` (1.07). Candidates: HaWoR's SLAM (already run), ViPE, MegaSaM, DROID-SLAM, VGGT. One container per candidate; a candidate that cannot be made to run in half a day is dropped and that is recorded.

**Scored per candidate, same four sequences:** camera path error after a rigid fit, scale against truth (1.1); gravity angle from the feature-track plane on that path (1.5); if it saves depth, depth error at the hand and at the object (1.3); seconds per 1,000 frames.

**Picking the winner.** The candidate that meets 1.1's bar on the most of the four sequences; ties go to the lower gravity angle. Four sequences cannot separate close candidates, so if two are within noise both go to the full set.

**Full sweep.** The winner on all 24 OakInk2 and 15 ARCTIC sequences, then rows 1.1 to 1.5 are filled from that run and every later stage that takes the camera path is rerun on it once.

## How the work is run (the user's instruction, 4 Dec, main chat)

The row-by-row order that stood here is replaced. The rows above stay as the inventory: tool, alternative, dataset, bar.

1. **Implement every row's real tool.** No stand-ins: no told objects in place of 4.1, no dataset mesh in place of 4.3, no resting constant in place of 5.6 (the user refused these outright).
2. **One clip end to end.** OakInk2 `scene_03__A004`, the tuning sequence, with no ground truth after the first frame's prompts. Iterate until the chain runs and looks right in an overlay video.
3. **Find the errors on that clip.** Each stage's metric against its bar, and one stage at a time swapped for truth, to name the stage that costs most. Improve that stage, rerun, repeat.
4. **Larger sweep.** The OakInk2 pilot sequences and the ARCTIC subset, for a distribution of errors; from it, the stages that matter most or that slow the chain or lower its quality. Repeat.

Alternatives and sweeps are run only for a stage step 3 or 4 points at. Each pass produces one table (per stage: ran or failed, seconds, metric against bar, any truth it was given), the swap table and an overlay video.

- **`pipeline/run_clip.py` is the pipeline (4 Dec).** It runs every row's current default on one clip with no ground truth, in this file's order, and records rows that are not built as absent. A row that becomes Decided is wired in there as a step in the same commit. Inputs a missing row would produce (intrinsics, object boxes, meshes, camera height) are given in the clip's `inputs.json` until that row passes. Under the new order above, those given inputs are stand-ins to be replaced by the real rows (4.1, 4.3, 1.6), not a resting state.
