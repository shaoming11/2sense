# X-Ray rebuild: full project scope

Status: **Proposed.** Nothing here has been run.

**Nothing is fixed.** No tool is chosen for any stage. Each stage lists candidates. All of them run behind one interface, and the eval picks, by final pipeline error on the same clips, never by each paper's own tables. Where a doc says "first", it only means the first one wired up to get the harness running. That order does not make it the default. Short version: [xray-rebuild-pipeline.md](xray-rebuild-pipeline.md). Post plan: [xray-rebuild-post.md](xray-rebuild-post.md).

Personal project, no commercial use. These files sit in the touchy repo's `xray-rebuild/` folder for now and should move to the project's own repo once it exists. Research notes for the blog are in [research/](research/).

Tags: **[src]** read from a source on 29 Nov 2026 (search summaries of the paper or repo, not the full text, unless stated). **[calc]** worked out here. **[est]** a guess. **[bench]** measured. There are no [bench] numbers yet.

## 1. Goal

Rebuild what Markov Robotics showed in their X-Ray thread (27 Nov 2026) and post the result on X.

**Input.** One egocentric video from one camera. Hands, forearms and objects work from any egocentric camera, including a hand-held or chest-mounted phone. The full body, and so the MuJoCo human, needs the camera on the head (see stage 0).

**Deliverables.**

| # | Deliverable | Done when |
|---|---|---|
| A | Overlay video | Finger joints (21 per hand) and both forearms are drawn on every frame of the source video, including occluded frames, with observed and inferred joints styled differently |
| B | MuJoCo scene | 100 simulated humans with articulated fingers each perform the task from their own source video, with its objects, in MuJoCo |
| C | Eval numbers | Baseline and pipeline scored on public benchmarks, reproducible from one command |
| D | The post | Thread and clips as in the post doc, with measured numbers |

**What "works under occlusion" means here.** A joint position is output for every frame. On benchmark frames where the ground truth marks the hand as hidden, the error is reported separately. It is a number, not a yes or no.

**The reference image for the MuJoCo scene did not reach the chat.** The scene layout in this doc (10 by 10 grid, one cell per human) is an assumption until it does.

## 2. What exists today

Checked by web search on 29 Nov 2026. "Unchecked" means the search did not settle it and the repo has to be opened.

| Component | Role | Code and weights | Licence | Note |
|---|---|---|---|---|
| HaWoR | Hands in world space, with an infiller for out-of-view frames | Released (github.com/ThunderVVV/HaWoR, weights on Hugging Face) [src] | Unchecked | Bundles DROID-SLAM and Metric3D, which have their own terms |
| MINT | Camera and both hands in one model | Two repos found: github.com/mint-icra/mint (anonymous review build, dataset pending) and github.com/wuji-technology/wuji-ego-mint (viewer needs 24 GB VRAM) [src]. Which is the official release is unchecked | Unchecked | Paper says model, code and dataset are released [src] |
| EgoHandWorld | Hands + ViPE camera + FoundationPose objects, in world space | Released (github.com/wangwen-banban/EgoHandWorld) [src] | Unchecked | Closest existing thing to stages 1, 2 and 4 already joined |
| ACE-Ego-Hand | Both hands in camera space from 81-frame clips, robust to occlusion and out-of-view frames | Inference code and checkpoints released (github.com/ggxxii/ACE-Ego-Hand, weights at huggingface.co/ACERobotics/ACE-Ego-Hand). Training code not released [src: README read 29 Nov 2026] | Code MIT, checkpoints CC BY-NC 4.0 [src] | Camera-space only, no world frame. Pinhole only: fisheye must be undistorted first [src]. Needs the Wan2.2-Fun-5B video model as backbone [src]. Its own HOT3D numbers: 12.9 mm wrist-aligned error, jitter 3.2 mm/frame², 99.8% hand recall [src: paper Table 1] |
| DewHand | Joint hand and camera, single stage | **No code found** [src] | n/a | Use as a published number to compare against |
| WHOLE | Generative hand-object prior guided by video | **"Coming soon"** on the project page [src] | n/a | Needs object templates as input [src] |
| EgoGrasp | World-space hand-object with diffusion infill | Code link on author page, **unconfirmed** [src] | Unchecked | |
| EgoAllo | Body and hands from head pose | Released (github.com/brentyi/egoallo) [src] | Unchecked | Takes metric SLAM head poses. Documented for Aria glasses. Uses the SMPL-H body model [src] |
| OmniEgoCap | Body from head path + intermittent wrist poses, offline, whole sequence | Code and checkpoint released (github.com/KyungWonCho/OmniEgoCap, checkpoint on Google Drive) [src: README] | Code MIT, checkpoint CC BY-NC 4.0 [src] | Same kind of input as EgoAllo: head path from SLAM plus wrists from a hand tracker. Its monocular RGB setup uses HaWoR for both. Needs a one-time camera-to-head calibration per mount. Outputs SMPL-H with one shape per sequence, gravity-aligned, floor at z = 0. Wrists only, no fingers. Tested on Aria, **GoPro**, Quest 3 and iPhone. Assumes flat ground; seated or lying poses fail [src]. Numbers in stage 3 |
| ReViV | Camera path, depth, body and hands from RGB video alone | Code (github.com/lvsean/reviv4d) and weights (huggingface.co/SeanLyu/reviv) listed, not opened [src: README] | Code Apache-2.0, weights non-commercial [src] | No SLAM or head pose needed; intrinsics optional. Body is a **21-joint skeleton, not SMPL**, so it needs fitting to SMPL-X before simulation. Scale comes from a floor fit or a metric-depth option. Works on 2 s windows. Needs the gated NVIDIA Cosmos tokenizer [src] |
| UniEgoMotion | Body from egocentric video features + head path | **Not checked** | Unchecked | Beats EgoAllo in both the ReViV and RESELF tables [src]. Code status unknown |
| RESELF | Scene, camera and SMPL-X body (with hand pose and foot contacts) from RGB alone, in one metric frame | **No code or weights yet**: README is a TODO list [src] | n/a | Watch list. Best numbers on its own in-domain Ego-Exo4D test [src] |
| SAM 3D Objects | Object mesh from one image | Released, gated on Hugging Face [src] | SAM License [src] | |
| FoundationPose | 6D object pose from a mesh | Released (from memory, not re-checked) | Unchecked | |
| Omnigrasp / PHC-X | Simulated human with fingers that grasps and carries objects | Inference code and models released; training code incomplete [src] | Unchecked | **Isaac Gym**, not MuJoCo [src] |
| ProtoMotions | Framework for simulated-human tracking | Released. Backends: Newton, Isaac Gym, Isaac Lab, MuJoCo (CPU). Has an SMPL-X humanoid [src] | Unchecked | Published MaskedMimic checkpoint is SMPL **without fingers** [src] |
| mjlab / LocoMuJoCo | Motion tracking on MuJoCo Warp and MJX | Released [src] | Unchecked | Robots, no articulated human hands found [src] |
| ManipTrans, DexMachina | Bimanual hand-object tracking with RL | DexMachina has a code link; ManipTrans unconfirmed [src] | Unchecked | Floating robot hands, not a full human |
| MANO, SMPL-H, SMPL-X | Hand and body models | Sign-up download | Research, non-commercial | Cannot be redistributed in the repo |
| SMPLSim (`smpl_sim`) | Generates a MuJoCo XML humanoid from SMPL, SMPL-H or SMPL-X at any body shape. Basis of PHC/PULSE | Released (github.com/ZhengyiLuo/SMPLSim) [src: README and generator source read 29 Nov 2026] | Unchecked | Targets MuJoCo ≥ 3. Finger joints are frozen unless `freeze_hand` is set to False [src: `smpl_local_robot.py`]. Needs the SMPL-X files from the MPI sign-up |

**The gap that matters:** no released, pretrained tracker was found that runs a human with fingers in MuJoCo and moves objects. Every piece of it exists somewhere else (fingers in Isaac Gym, MuJoCo trackers for robots, MuJoCo backend in ProtoMotions), but not joined.

## 3. Outputs in detail

### 3.1 Data per clip

| Field | Shape per frame | Frame |
|---|---|---|
| Camera pose and intrinsics | 4x4, 3x3 | World |
| Hand MANO pose, shape, wrist transform | per hand | World, metres |
| Hand joints | 2 x 21 x 3 | World, metres |
| Body pose (SMPL-H from EgoAllo, converted to SMPL-X) | 21 body joints + root | World, metres |
| Elbow and wrist | 2 x 2 x 3 | World, metres |
| Object pose | 4x4 per object | World, metres |
| Object mesh | one per object per clip | Object |
| Contact | per fingertip and palm, per object | flag |
| Observed or inferred | per joint | flag |
| Simulated state | MuJoCo qpos, qvel per step | Sim world |

World frame: gravity along negative z, floor at z = 0, metres.

### 3.2 Overlay (deliverable A)

- Drawn from the solved 3D joints projected through the solved camera, never from raw 2D detections. That way the overlay shows the pipeline's real output.
- Observed: filled joints, solid bones. Inferred: hollow joints, dashed bones.
- Forearm: elbow to wrist line per arm. The elbow comes from the body solve, pulled toward a 2D elbow detection when the elbow is in frame.
- Two versions to compare: overlay from the global solve (stage 6) and overlay from the simulated human (stage 8) projected back into the camera. Whichever scores better on the eval is the one posted.

### 3.3 MuJoCo scene (deliverable B)

- Human model: SMPL-X proportions, converted to MJCF, with articulated fingers. 21 body joints + 30 hand joints, 3 DoF each, plus a 6 DoF root = 159 DoF per human **[calc]**.
- 100 humans = 15,900 DoF before objects **[calc]**. Two ways to hold this:
  - one MuJoCo model containing all 100 cells, or
  - 100 separate worlds stepped in a batch and drawn into one viewer.
  The second is how the GPU backends work and is the **proposed** route. The first gives a simpler render but one slow simulation.
- Each cell: floor, the support surface from the clip (table, counter), the clip's objects with their meshes, mass and friction.
- Each human is driven by the tracking policy, with torques, under physics. Kinematic playback (writing joint positions directly with physics off) is a build step on the way, used to check retargeting. It is not the deliverable.
- "100 human models" is read as 100 clips, one human each. Body shape per human comes from the body estimate for that clip.

## 4. Stages in detail

Each stage: what goes in, what comes out, how it is built, how it is checked, what can go wrong.

### Stage 0: capture

- Any egocentric camera works for stages 1, 2, 4, 5 and 6, so deliverable A can be made from phone footage. The forearm then comes from 2D elbow detection alone.
- Stage 3 estimates the body from head motion, so it needs the camera on the head. A hand-held or chest-mounted clip gets no reliable body, and so no MuJoCo human, unless stage 3 is replaced (open question 8).
- Record intrinsics once per camera (checkerboard) as a check on the estimated ones.
- If the camera logs IMU or gravity, keep it. It is a free check on stage 1's gravity direction.
- 100 clips are needed for deliverable B. They are the user's own recordings, so all 100 must be shot head-mounted.
- **Proposed** recording rules, since the user controls the footage:
  - Rigid, single-piece objects only for the first 100 (no drawers, cloth or liquids). See open question 4.
  - Start each clip with the object fully visible and untouched for a second or two. Stage 4 builds the mesh from that view.
  - Include the floor or the table edge in view at some point. Stage 1 needs it for scale and gravity.
  - Keep clips short (**proposed:** 10 to 20 s **[est]**). Per-clip physics training gets harder with length.
  - Record a few easy clips first (reach, pick up, put down) and run them through the pipeline before shooting the rest.

### Stage 1: camera, depth, scale, gravity, floor

- **In:** video. **Out:** intrinsics, camera pose per frame, metric depth per frame, gravity direction, floor plane.
- **Build:** put HaWoR's built-in SLAM, MegaSaM, ViPE and VGGT behind one interface and score each. HaWoR's is wired up first only because it runs unmodified.
- **Scale:** three independent estimates, compared per clip: metric depth model, hand size (MANO with a mean adult shape), and camera height above the floor against a plausible head height. Disagreement between them is logged as a per-clip quality flag.
- **Floor and gravity:** fit a plane to the lowest large flat region of the fused depth; gravity from the plane normal, checked against IMU where present.
- **Check:** camera trajectory error on HOT3D, which has ground-truth camera poses.
- **Risk:** egocentric video is mostly hands and moving objects close to the lens. SLAM needs static background. Hands and held objects must be masked out before SLAM.

### Stage 2: per-frame hand observations

- **In:** video, camera. **Out:** per frame and per hand: MANO parameters, 21 2D keypoints with confidence, a visibility score, left/right identity kept consistent over the clip.
- **Build:** no default. HaWoR, MINT, EgoHandWorld and ACE-Ego-Hand all run on the same clips behind one interface. ViDiHand2 (released 24 Nov 2026, code and weights) is a candidate once read.
- **ACE-Ego-Hand needs three adapters:**
  1. Undistort fisheye frames to pinhole before it, and map its outputs back.
  2. Mark its outputs on frames where the hand is off-screen or hidden as **inferred**, not observed. ACE already fills those frames itself, and stage 6 must not weight its guesses as measurements.
  3. Watch for double smoothing. ACE's output is already smooth, so stage 6's smoothness weight may need to be lower with ACE than with HaWoR.
- **Scoring:** pick the stage 2 model by final pipeline error on the same HOT3D clips, not by each paper's own tables. The papers use different protocols: ACE's table scores HaWoR's hand network alone, with SLAM and infilling off and a penalty for missed hands.
- **Check:** joint error after alignment on HOT3D, ARCTIC, DexYCB.
- **Risk:** left/right swaps when hands cross; a hand detected on someone else in frame.

### Stage 3: body and forearm

- **In:** camera trajectory in the gravity-aligned metric world, wrist poses from stage 2, video. **Out:** SMPL-H body per frame (EgoAllo's model), elbows, body shape (height).
- **Build:** no default. Candidates behind one interface, each fed our own camera trajectory and wrists where it takes them:
  - EgoAllo
  - OmniEgoCap
  - ReViV, with a fit of its skeleton to SMPL-X
  - UniEgoMotion once checked
  - RESELF once released

  Plus a 2D whole-body detector on the frames for elbows and shoulders when they are in view.
- **Published numbers so far.** All are aligned or relative to the head, from different protocols, so they are not comparable across rows. Our own eval decides.

  | Source | Test set | Results |
  |---|---|---|
  | OmniEgoCap's table [src: extracted summary, not verbatim] | its OmniEgoDB set, Xsens ground truth | GoPro: OmniEgoCap 112.2 mm MPJPE vs EgoAllo 125.7. Aria: 106.2 vs 115.5 |
  | OmniEgoCap's table, zero-shot | Aria Digital Twin | OmniEgoCap 125.4 vs EgoAllo 145.8 |
  | ReViV's table [src, verbatim] | ADT, RGB only for ReViV | ReViV 111.5 GA-MPJPE vs EgoAllo 198.4 (EgoAllo given the ground-truth camera) and 227.6 (EgoAllo given a VIPE camera) |
  | RESELF's table [src, verbatim] | Ego-Exo4D, all methods trained in-domain | RESELF 109.8 MPJPE, UniEgoMotion 116.1, EgoAllo 166.5 |

- **Looked at, not a fit:**
  - EgoH4 (forecasting, trained with ground-truth 2D hands, joints not SMPL)
  - EgoSMPLX (single image from a fisheye camera that sees the wearer's body)
  - Everybody Tracking Every Body (multi-person, Aria)
  - EgoWholeView (six-camera rig)
- **Check:** elbow and wrist error on a dataset with body ground truth (EgoBody or Ego-Exo4D). Wrist from the body solve must match the wrist from the hand solve.
- **Risk:** EgoAllo expects Aria-quality SLAM. Our trajectories will be noisier and may have wrong scale. The legs are a guess from head motion and should be treated that way.

### Stage 4: objects and scene

- **In:** video, camera, depth, hand masks. **Out:** per handled object: mask track, mesh at metric size, 6D pose per frame. Plus support surfaces.
- **Build:**
  1. Find which objects are handled: objects whose mask moves while a hand is near.
  2. Track masks with SAM 2 or 3.
  3. Mesh from the clearest unoccluded frame with SAM 3D Objects, scaled using metric depth.
  4. 6D pose per frame with FoundationPose from that mesh.
  5. Support surfaces by plane fitting on the depth.
  6. Simplify each mesh into convex pieces for simulation; assign mass from volume and a default density.
- **Check:** object pose error on HOT3D and DexYCB, which have ground-truth object poses and meshes. Run once with ground-truth meshes and once with reconstructed ones, to separate pose error from mesh error.
- **Risk:** this is the weakest link for deliverable B. A mesh that is 10% too large or a pose that is a centimetre off still looks right in an overlay, and makes a simulated grasp fail. Articulated objects (drawers, scissors, lids), deformables (cloth, food) and liquids are not covered by rigid 6D pose at all.

### Stage 5: motion prior and occlusion fill

- **In:** stage 2 observations with gaps, stage 4 object trajectories. **Out:** a complete hand trajectory, plus contact labels.
- **Build:**
  - Candidates, all scored on occluded-frame error:
    - HaWoR's infiller. It was built for hands leaving the view, not for hands hidden behind objects.
    - ACE-Ego-Hand's built-in fill, if it is the stage 2 pick.
    - A diffusion prior over joint hand-object motion, guided at test time by the observations, as WHOLE describes: WHOLE's code if it is out by then, otherwise one trained on hand-object motion capture (ARCTIC, HOT3D, GRAB, OakInk2, DexYCB).
- **Check:** error on ground-truth-occluded frames. Also a synthetic test: blank out hands in clips where they were visible and measure the fill against the unblanked result.
- **Risk:** a prior produces plausible motion, not true motion. With no object signal it is a guess. The contact labels it outputs are what stage 8 leans on.

### Stage 6: global solve

- **In:** everything above. **Out:** one smooth, consistent trajectory for hands, body, camera and objects.
- **Variables:** MANO pose per frame, one MANO shape per hand per clip, wrist transforms, body pose, object poses, optionally a global scale and small camera corrections.
- **Terms:**

| Term | Pulls toward |
|---|---|
| 2D reprojection | Detected keypoints, weighted by confidence |
| Depth | Metric depth at visible hand pixels |
| Prior | Stage 5's trajectory |
| Smoothness | Low acceleration and jerk |
| Joint limits | Anatomically possible angles |
| Bone length | One fixed hand shape per clip |
| Penetration | Hand not inside object or table; hands not inside each other |
| Contact | Fingertips labelled in contact stay on the object surface and do not slide |
| Wrist consistency | Hand wrist = body wrist |
| Object smoothness | Object moves smoothly, and only when in contact or falling |

- **Build:** PyTorch, Adam or Levenberg-Marquardt, staged (wrists and scale first, then fingers, then contact terms).
- **Check:** every eval metric before and after. Jitter (mean acceleration error) is the headline one.
- **Risk:** over-smoothing removes real fast motion. Loss weights that work on one clip fail on another.

### Stage 7: retarget and scene build

- **In:** stage 6 output. **Out:** a MuJoCo model per clip (human scaled to the estimated body, objects, surfaces) and a reference trajectory in that model's joint coordinates.
- **Build:** convert the SMPL-H body from stage 3 to SMPL-X (same skeleton layout for body and fingers; shape needs refitting). SMPL-X to MJCF conversion with finger joints. Candidates: SMPLSim's generator (`smpl_model: smplx`, `freeze_hand: False`), and ProtoMotions' SMPL-X humanoid. MANO finger pose mapped onto the humanoid's hand joints. Kinematic playback as the check that retargeting is right.
- **Check:** fingertip positions of the MuJoCo human in playback match the stage 6 fingertips within a tolerance. No object starts in penetration.
- **Risk:** simple collision shapes on the fingers (capsules) do not match the MANO surface, so contacts that were exact in stage 6 are off by millimetres in sim.

### Stage 8: physics tracking

- **In:** scene and reference from stage 7. **Out:** a simulated rollout where the human, under physics, follows the reference and the objects end up where they did in the video.
- **Three routes:**

| Route | How | For | Against |
|---|---|---|---|
| 1. Train in MuJoCo | Tracking policy trained on MuJoCo Warp (mjlab) or MJX with the fingered human | Train and show in the same simulator | Nothing pretrained. Most work |
| 2. Port | Train or take a policy in Isaac Gym (PHC-X / Omnigrasp), run it in MuJoCo | Starts from released models | Simulator mismatch in contact. Policies often fail when moved |
| 3. Per-clip | One small policy or trajectory optimization per clip, started from the reference, with residual actions on top of a PD controller following the reference | No generalization needed. 100 clips = 100 independent jobs on Lambda | 100 training runs. Each can fail on its own |

- **Proposed:** route 3 on MuJoCo Warp or MJX, with a shared general body tracker underneath if one can be trained. Per-clip overfitting is acceptable here because the goal is 100 specific clips, not a general controller. ManipTrans (residual on top of a pretrained hand imitator) and DexMachina (a virtual force on the object that decays during training) are the designs to borrow.
- **Check:** per clip: no fall, object within a distance threshold of its reference at every step, mean joint tracking error under a threshold. Tracking success rate over the 100 clips is the summary number.
- **Feedback:** where the policy succeeds, its rollout is a physically valid version of the motion. It can be projected back into the camera for the overlay, or fed back into stage 6 as a term.
- **Risk:** this is the research part. Finger-level contact in simulation is sensitive to friction, mesh detail and timing. Expect a meaningful share of clips to fail at first.

### Stage R: robustness

- Synthetic: MANO hands rendered with glove textures and thickened geometry, then blur, low light, steam and lens dirt added. Fine-tune the stage 2 model.
- Pseudo-labels: run the full slow pipeline on unlabelled footage, keep only the clips that pass the quality flags, train stage 2 on them.
- **Check:** a small hand-labelled set of the hard conditions (2D keypoints on a few hundred frames), since no public benchmark covers gloves or steam.
- Only worth starting after stages 1 to 6 are scored. Until then it is not known whether the weak spot is stage 2 at all.

### Stage E: eval

- **Datasets:** HOT3D (fast motion, blur, camera and object ground truth), ARCTIC (two hands, heavy occlusion, articulated objects), DexYCB (occlusion, object ground truth). DexYCB's cameras are fixed and third-person (from memory, not re-checked), so it scores hand and object error only, not the camera or world-trajectory rows.
- **Metrics:**

| Metric | What it tells you |
|---|---|
| Joint error after alignment (PA-MPJPE) | Hand shape and finger pose, ignoring where the hand is |
| World joint error (W-MPJPE, WA-MPJPE) | Whether the hand is in the right place over time |
| Error on occluded frames | The occlusion claim |
| Acceleration error | Jitter |
| Camera trajectory error | Stage 1 |
| Object pose error | Stage 4 |
| Penetration depth, contact precision and recall | Stages 5 and 6 |
| Tracking success rate, object error in sim | Stage 8 |

- **Published number to compare against:** DewHand reports rigid-aligned world-space error of 28.4 mm on HOT3D and 36.2 mm on ARCTIC **[src: search summary of arXiv 2610.29936, not checked against the PDF]**.
- One command runs a named pipeline configuration on a named dataset split and appends a row to a results table. Every change to any stage gets a row.

## 5. Who does what

The test for the split: **a task is integration if it has a pass/fail check that runs unattended.** Those can be built in an autonomous loop on a Lambda machine. Everything else needs the user's judgement, the user's accounts, or tuning against results that have to be looked at.

### 5.1 Integration: can run autonomously

| # | Task | Passes when |
|---|---|---|
| I1 | Project repo, environment per component (containers), one config format, one data format for section 3.1 | A fresh machine builds every environment from one script |
| I2 | HaWoR end to end on a sample clip | Runs on its own demo video and writes our data format |
| I3 | Eval harness on HOT3D, ARCTIC, DexYCB | Reproduces HaWoR's published numbers within a stated tolerance |
| I4 | MINT, EgoHandWorld and ACE-Ego-Hand behind the same interface (ACE with fisheye undistortion and the inferred-frame flag) | Each produces a results row on the same split |
| I5 | Camera backends (MegaSaM, ViPE, VGGT) behind one interface | Each produces a camera-error row on HOT3D |
| I6 | Hand and object masking before SLAM | Camera error does not get worse; logged |
| I7 | Floor and gravity fit | Gravity within a tolerance of dataset ground truth on HOT3D |
| I8 | Body candidates (EgoAllo, OmniEgoCap, ReViV + skeleton-to-SMPL-X fit) behind one interface, fed our own camera trajectory and wrists | Each runs on a non-Aria clip and outputs a body; elbow and body error rows on a body dataset |
| I9 | 2D elbow detection and its fusion term | Elbow reprojection error row |
| I10 | Object chain: mask track, mesh, 6D pose | Object pose error row on HOT3D and DexYCB, with ground-truth and reconstructed meshes |
| I11 | Mesh to simulation asset (convex pieces, mass, friction defaults) | Every asset loads in MuJoCo and rests on a table without exploding |
| I11b | Occlusion blank-out test: mask out visible hands in benchmark clips, run the fill, score against ground truth | Produces an occluded-frame error row for each fill method |
| I12 | Global solve: code for every term, with unit tests | Each term's gradient passes a numerical check; solve converges on a synthetic clip with known answer |
| I13 | Overlay renderer with observed/inferred styling and forearm | Renders a known synthetic trajectory pixel-exactly |
| I14 | SMPL-X to MJCF with fingers; MANO-to-humanoid hand mapping | Kinematic playback fingertips match the source within a tolerance |
| I15 | Per-clip scene builder | 100 scenes load and step with no initial penetration |
| I16 | 100-world batch stepping and the combined renderer | Renders 100 humans in kinematic playback to a video file |
| I17 | RL training harness for route 3: environment, observation, PD + residual action, logging, job launcher across Lambda machines | A known-easy clip (reach, no object) trains to success unattended |
| I18 | Synthetic hand renderer with gloves, blur, low light, steam | Produces labelled images; labels reproject onto the hands |
| I19 | Pseudo-label loop with quality flags | Produces a filtered training set from a folder of videos |
| I20 | Batch runner: folder of 100 videos to all outputs, with a per-clip report | Completes on all 100 and reports which stage failed for which clip |
| I21 | Clip assembly for the post (split screens, grids, plots) | Renders every clip in the post doc from a config file |

These produce a system that runs end to end and is scored. They do not make it good.

### 5.2 What the user has to figure out, decide or tune

**Decisions and access. Nothing starts without these.**

| # | Item | Why it is the user's |
|---|---|---|
| U1 | The 100 clips. Source is decided: own recordings. Still open: the task list, clip length, and recording them | Sets the tasks and the difficulty. The task list decides how hard stages 4 and 8 are |
| U2 | Camera and mount | Affects stages 1 and 3 directly |
| U3 | Accounts and licence acceptance: MANO, SMPL-H, SMPL-X, HOT3D, ARCTIC, DexYCB, gated Hugging Face models | Sign-ups are personal agreements |
| U4 | Lambda machines and budget | The user's account and money. No costs are estimated in this doc |
| U5 | The reference image for the MuJoCo scene | It did not reach the chat |
| U6 | What the post claims, and its name | Public statement under the user's name |

**Design problems with no off-the-shelf answer.**

| # | Problem | What makes it hard |
|---|---|---|
| U7 | Metric scale that holds across clips | Three weak estimates that disagree. Which to trust when, and whether to solve scale inside stage 6 |
| U8 | The motion prior, if WHOLE stays unreleased | Training a generative hand-object model: which data, what representation, how to guide it with observations, how to stop it ignoring them |
| U9 | Using object motion to place a hidden hand | The core "X-Ray" idea. Which grasp, on which part of the object, when nothing is visible. The prior proposes; something has to choose |
| U10 | Physics tracking with fingers and objects | Reward design, curriculum, how fast to remove the helper force on the object, what to do when the reference itself is physically impossible |
| U11 | Getting reconstructed objects good enough to grasp in sim | Where pose or mesh error is too large, whether to refine the object against the hand, loosen the sim, or drop the clip |
| U12 | Feeding physics back into the estimate | Whether a failed rollout means the estimate is wrong or the policy is weak. No automatic way to tell |
| U13 | Things rigid 6D pose cannot represent | Articulated, deformable and liquid objects. Either a different representation or a decision to leave those tasks out of the 100 |

**Tuning. Each of these has a metric, but the right setting needs someone looking at results.**

| # | Knob | Looks like when wrong |
|---|---|---|
| U14 | Global-solve loss weights and their schedule | Too smooth: fast motions lag and fingers look like they are in syrup. Too loose: jitter comes back |
| U15 | Contact thresholds (distance and velocity for "in contact") | Fingers stuck to objects after release, or floating grasps |
| U16 | Confidence threshold between observed and inferred | Sets what the overlay shows as hollow. Too strict and everything is "inferred"; too loose and bad detections are trusted |
| U17 | Prior guidance strength | Weak: output follows noisy observations. Strong: output ignores the video |
| U18 | Sim parameters: friction, contact stiffness, finger collision shapes, PD gains, object mass | Objects slip out, fingers vibrate, or grasps that should fail succeed |
| U19 | Per-clip RL settings and which clips to retry | Some clips will need individual attention |
| U20 | Synthetic data realism | Renders that do not look like real gloves or steam will not transfer |
| U21 | Pseudo-label acceptance threshold | Too loose and the model learns its own mistakes |

**Judgement by eye.**

| # | Item |
|---|---|
| U22 | Whether the overlay looks right. Metrics miss things a person sees in a second: a hand a few millimetres off the object, a thumb on the wrong side |
| U23 | Whether the simulated humans look like people doing the task, as opposed to passing thresholds while moving unnaturally |
| U24 | Which clips go in the post, and which failures to show |

### 5.3 How the two halves meet

The autonomous loop builds I1 to I21 and reports a results table plus rendered samples after each task. The user works from that table: the U items are answered by looking at which rows are bad and why. In practice the order is:

1. U1 to U5 answered (or defaults accepted) so the loop can start.
2. Loop runs I1 to I16. This gives deliverable A in baseline quality and deliverable B in kinematic playback.
3. User tunes U14 to U17 against the eval and by eye. Deliverable A reaches posting quality here or shows that U7 to U9 need real work.
4. Loop builds I17, I20. User works on U10, U11, U18, U19. This is deliverable B.
5. I18, I19 and U20, U21 only if the hard-condition clips are wanted in the post.

## 6. Open questions

| # | Question | Proposed default |
|---|---|---|
| 1 | Source of the 100 clips | **Decided 29 Nov 2026: the user's own recordings.** Posting rights are clear and the tasks can be chosen. There is no ground truth for these clips, so accuracy numbers still come from the public benchmarks |
| 2 | Are the 100 humans 100 different tasks, or fewer tasks repeated? | 100 different clips |
| 3 | Layout of the MuJoCo scene | 10 by 10 grid until the reference image arrives |
| 4 | Tasks with articulated or deformable objects | Leave out of the first 100 |
| 5 | Train a general tracker or 100 per-clip ones | Per-clip (route 3) |
| 6 | Release the code | Yes, without MANO or SMPL-X files |
| 7 | Project name | Descriptive in the post; own name for the repo |
| 8 | Clips that are not head-mounted | Keep them for deliverable A (hands, forearm from 2D elbows). Leave them out of the 100 for deliverable B until a body estimator that does not rely on head motion is found |

## 7. Risks, largest first

1. **Stage 8 does not reach 100 of 100.** Likely at first. The post must state how many of the 100 are physics-driven.
2. **Reconstructed objects are not graspable in sim.** Fallback inside the same design: use ground-truth-mesh datasets for some of the 100 while the reconstruction improves.
3. **Scale or floor wrong on in-the-wild clips.** Shows up as a body at the wrong height. Quality flags catch it; fixing it is U7.
4. **EgoAllo does not accept non-Aria trajectories well.** Then the forearm comes from 2D elbow detection plus arm inverse kinematics from shoulder and wrist, and the body in sim is weaker.
5. **Licences.** Several components are unchecked. Any that forbid even non-commercial redistribution of outputs would affect the post.
6. **The occlusion fill is plausible but wrong.** It will be, sometimes. The eval's occluded-frame error is the honest measure, and the hollow joints in the overlay keep it visible.

## 8. Link to the tactile glove

Optional, and the reason these docs sit in this repo. The glove measures contact at exactly the moments the camera cannot see the hand. Two uses once the glove exists:

- **Ground truth for contact.** Score stage 5's contact labels against real ones. No public dataset offers that for in-the-wild footage.
- **A stronger input.** Add the glove's contact signal as a term in stage 6 and measure how much the occluded-frame error drops against video alone.

## 9. Sources

Read as search summaries on 29 Nov 2026 unless noted.

- Markov Robotics X-Ray thread: https://x.com/markovrobotics/status/2126389768267419793 (as pasted by the user)
- HaWoR: https://hawor-project.github.io , https://arxiv.org/abs/2501.02973
- DewHand: https://arxiv.org/abs/2610.29936
- MINT: https://arxiv.org/abs/2609.04958 , https://github.com/wuji-technology/wuji-ego-mint
- EgoHandWorld: https://github.com/wangwen-banban/EgoHandWorld
- ACE-Ego-Hand: https://arxiv.org/abs/2608.20308 , https://github.com/ggxxii/ACE-Ego-Hand (README read directly, not a summary), https://huggingface.co/ACERobotics/ACE-Ego-Hand
- WHOLE: https://judyye.github.io/whole-www/ , https://arxiv.org/abs/2602.22209
- EgoGrasp: https://arxiv.org/abs/2601.01050
- EgoAllo: https://github.com/brentyi/egoallo , https://arxiv.org/abs/2410.03665
- OmniEgoCap: https://arxiv.org/abs/2512.19283 , https://github.com/KyungWonCho/OmniEgoCap
- ReViV: https://arxiv.org/abs/2607.17790 , https://github.com/lvsean/reviv4d , https://huggingface.co/SeanLyu/reviv
- RESELF: https://arxiv.org/abs/2609.01276 , https://github.com/Ka1Guan/RESELF
- EgoH4: https://arxiv.org/abs/2504.08654 (not a fit)
- EgoSMPLX: https://arxiv.org/abs/2605.08606 (not a fit)
- SAM 3D Objects: https://huggingface.co/facebook/sam-3d-objects
- Omnigrasp: https://arxiv.org/abs/2407.11385
- ProtoMotions: https://github.com/NVlabs/ProtoMotions , https://nvlabs.github.io/ProtoMotions/
- LocoMuJoCo: https://arxiv.org/abs/2611.26293
- ManipTrans: https://arxiv.org/abs/2503.21860
- DexMachina: https://project-dexmachina.github.io
