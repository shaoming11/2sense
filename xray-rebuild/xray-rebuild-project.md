# X-Ray rebuild: full project scope

Status: **Proposed.** Nothing here has been run.

**Nothing is fixed.** No tool is chosen for any stage. Each stage lists candidates. All of them run behind one interface, and the eval picks, by final pipeline error on the same clips, never by each paper's own tables. Where a doc says "first", it only means the first one wired up to get the harness running. That order does not make it the default. Short version: [xray-rebuild-pipeline.md](xray-rebuild-pipeline.md). Post plan: [xray-rebuild-post.md](xray-rebuild-post.md). Candidates checked against this plan, with the corrections they imply: [xray-rebuild-candidates.md](xray-rebuild-candidates.md). Rented GPU boxes, storage, Claude login on a box and alerts: [gpu-workflow.md](gpu-workflow.md).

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

**Reference for the scene: Markov's video 1, about 3 to 12 s** (supplied as a screenshot 30 Nov 2026; frames in `research/markov-xray/frames/sheet_v1_3to13s.jpg` and `v1_t7.jpg`). What it shows, read from the frames:
- The source clip floats as a flat panel at the head camera's pose, i.e. the camera's image plane placed in the world.
- The hand skeletons lift out of the panel into 3D, a white stick body grows from them, then a grey, untextured SMPL-like mesh with fingers replaces it.
- The camera pulls back to dozens of these humans on one shared floor, each with its own panel. Rough rows, jittered, each facing its own way. Not a tidy grid.
- **No tables, no objects, nothing for the hands to touch.** The task is only visible inside the panels.
- Nothing in the frames shows physics; it reads as kinematic playback. The thread never says MuJoCo; that is our choice. The render (soft shadows, sky reflected in a glossy floor) may not be MuJoCo's own renderer. Not confirmed.

**Decided 1 Dec 2026: the product is the data.** The long-term output is physically valid hand and object motion, from stage 8, not only the overlay. This is why stage 8 stays (open question 5).

**Decided 30 Nov 2026 (open question 9): deliverable B keeps physics and objects.** It goes beyond the reference on purpose. The layout and the panels follow the reference; each human also gets its clip's support surface and objects, and is driven by the tracking policy.

## 2. What exists today

Checked by web search on 29 Nov 2026. "Unchecked" means the search did not settle it and the repo has to be opened. Cells tagged "candidates doc, read 30 Nov 2026" were re-read from each repo's README and code; the full per-stage review is in [xray-rebuild-candidates.md](xray-rebuild-candidates.md).

| Component | Role | Code and weights | Licence | Note |
|---|---|---|---|---|
| HaWoR | Hands in world space, with an infiller for out-of-view frames | Released (github.com/ThunderVVV/HaWoR, weights on Hugging Face) [src] | Code and models CC BY-NC-ND 4.0 [src: candidates doc, read 30 Nov 2026] | Bundles DROID-SLAM (BSD-3) and Metric3D (BSD-2 code). The saved validity flag is set to 1 across infilled windows, so observed vs inferred has to be saved before infilling [src: candidates doc, read 30 Nov 2026] |
| MINT | Camera and both hands in one model | Real repo: github.com/ZZJ-Asher/wuji-ego-mint (the wuji-technology URL redirects there; mint-icra/mint is 404). Checkpoint on HF (ZZJAsher/mint_v1) [src: candidates doc, read 30 Nov 2026] | Code MIT. Checkpoint licence not stated [src: candidates doc, read 30 Nov 2026] | Needs an NVIDIA GPU with 24 GB or more. Camera-frame MANO with presence and confidence. The CLI smooths hands by default (UKF + RTS) [src: candidates doc, read 30 Nov 2026] |
| EgoHandWorld | Hands + ViPE camera + FoundationPose objects, in world space | Released (github.com/wangwen-banban/EgoHandWorld) [src] | Not stated [src: candidates doc, read 30 Nov 2026] | Closest existing thing to stages 1, 2 and 4 already joined. Hands are **SOMA-Hand** (NVIDIA EgoHand) plus 21 joints in MANO order, not MANO parameters. World = first-frame camera, not gravity-aligned [src: candidates doc, read 30 Nov 2026] |
| ACE-Ego-Hand | Both hands in camera space, robust to occlusion and out-of-view frames | Inference code and checkpoints released (github.com/ggxxii/ACE-Ego-Hand, weights at huggingface.co/ACERobotics/ACE-Ego-Hand). Training code not released [src: README read 29 Nov 2026] | Code MIT, checkpoints CC BY-NC 4.0 [src] | Camera-space only, no world frame. Pinhole only: fisheye must be undistorted first [src]. Needs the Wan2.2-Fun-5B video model as backbone [src]. Predicts both hands on every frame, then its script sets every frame where the hand is not visible to NaN. A separate exists-in-3D score stays on for hidden hands [src: `infer_video.py`, read 30 Nov 2026]. Its own HOT3D numbers: 12.9 mm wrist-aligned error, jitter 3.2 mm/frame², 99.8% hand recall [src: paper Table 1] |
| ViDiHand2 | Hand joints and MANO from video, camera frame | Code at github.com/NTUYWANG103/ViDiHand (pushed 24 Nov 2026), weights WANG-XIXI/ViDiHand [src: candidates doc, read 30 Nov 2026] | Not stated [src: candidates doc, read 30 Nov 2026] | Intrinsics required. 21 joints per hand in metres in the camera frame, MANO via `joint2mano`, per-frame presence. CUDA only [src: candidates doc, read 30 Nov 2026] |
| DewHand | Joint hand and camera, single stage | **No code found** [src] | n/a | Use as a published number to compare against |
| WHOLE | Generative hand-object prior guided by video | **"Coming soon"** on the project page [src] | n/a | Needs object templates as input [src] |
| EgoGrasp | World-space hand-object with diffusion infill | Code link on author page, **unconfirmed** [src] | Unchecked | |
| EgoAllo | Body and hands from head pose | Released (github.com/brentyi/egoallo) [src] | MIT [src: candidates doc, read 30 Nov 2026] | Uses the SMPL-H body model [src]. **The released loader reads Aria data only**: it asserts one VRS file and reads MPS trajectory, points and wrist files. Our own trajectory and wrists need a new loader. No elbow output; elbows by forward kinematics [src: candidates doc, read 30 Nov 2026] |
| OmniEgoCap | Body from head path + intermittent wrist poses, offline, whole sequence | Code and checkpoint released (github.com/KyungWonCho/OmniEgoCap, checkpoint on Google Drive) [src: README] | Code MIT, checkpoint CC BY-NC 4.0 [src] | Same kind of input as EgoAllo: head path from SLAM plus wrists from a hand tracker. Its monocular RGB setup uses HaWoR for both. Needs a one-time camera-to-head calibration per mount. Outputs SMPL-H with one shape per sequence, gravity-aligned, floor at z = 0. Wrists only, no fingers. Tested on Aria, **GoPro**, Quest 3 and iPhone. Flat-ground limitation from an earlier search summary, not found in the README or project page on 30 Nov. Its input script takes a TUM or npz trajectory plus a wrist npz directly [src: candidates doc, read 30 Nov 2026]. Numbers in stage 3 |
| ReViV | Camera path, depth, body and hands from RGB video alone | Code (github.com/lvsean/reviv4d) and weights (huggingface.co/SeanLyu/reviv) listed, not opened [src: README] | Code Apache-2.0 [src]. Weights licence not confirmed on 30 Nov [src: candidates doc, read 30 Nov 2026] | No SLAM or head pose needed; "intrinsics optional" not confirmed on 30 Nov. Body is a **21-joint skeleton, not SMPL**, so it needs fitting to SMPL-X before simulation. Scale comes from a floor fit or a metric-depth option. Works on 2 s windows. Needs the gated NVIDIA Cosmos tokenizer [src] |
| UniEgoMotion | Body from egocentric video features + head path | **Code released** (github.com/chaitanya100100/UniEgoMotion) [src: candidates doc, read 30 Nov 2026] | No licence file [src: candidates doc, read 30 Nov 2026] | Outputs SMPL-X with hand pose, head-centric. Beats EgoAllo in both the ReViV and RESELF tables [src]. Reads only its own preprocessed Ego-Exo4D files and DINOv2 features, and needs the 35 GB gated EE4D-Motion data [src: candidates doc, read 30 Nov 2026] |
| RESELF | Scene, camera and SMPL-X body (with hand pose and foot contacts) from RGB alone, in one metric frame | **No code or weights yet**: README is a TODO list [src] | n/a | Watch list. Best numbers on its own in-domain Ego-Exo4D test [src] |
| SAM 3D Objects | Object mesh from one image and a mask | Released, gated on Hugging Face [src] | SAM License [src] | Outputs a splat and a .glb with a relative `scale`. **Not metric**: scaling to metres is our layer. Linux, 32 GB VRAM [src: candidates doc, read 30 Nov 2026] |
| FoundationPose | 6D object pose from a mesh | Released (github.com/NVlabs/FoundationPose) [src: candidates doc, read 30 Nov 2026] | NVIDIA licence; commercial terms not confirmed [src: candidates doc, read 30 Nov 2026] | **Needs depth on every frame** (RGB-D; no RGB-only path in the code) plus intrinsics and the mesh. Pose is object-in-camera [src: candidates doc, read 30 Nov 2026] |
| Omnigrasp / PHC-X | Simulated human with fingers that grasps and carries objects | Inference and **training code released** (training 21 Aug 2025). Data-processing code still TODO [src: Omnigrasp README, read 30 Nov 2026] | Omnigrasp: none listed. PHC: NOASSERTION [src: candidates doc, read 30 Nov 2026] | **Isaac Gym**, not MuJoCo [src]. Isaac Gym is deprecated and Linux only. PHC policies can be run, not trained, in Isaac Lab [src]. See stage 8 platforms |
| ProtoMotions | Framework for simulated-human tracking | Released. Backends: Newton, Isaac Gym, Isaac Lab, MuJoCo (CPU). **Genesis backend removed 28 Oct 2026**. Has an SMPL-X humanoid [src] | Apache-2.0 [src: candidates doc, read 30 Nov 2026] | Published MaskedMimic checkpoint is SMPL **without fingers** [src, 29 Nov; on 30 Nov the README pointed to a G1 robot policy, so a fingered checkpoint is still not confirmed]. The SMPL-X humanoid has articulated fingers (52 bodies, 153 joint DoF) [src]. Its MuJoCo backend is for debugging, not training. Its Isaac Lab backend pulls in Isaac Sim [src] |
| mjlab / LocoMuJoCo | Motion tracking on MuJoCo Warp and MJX | Released [src] | mjlab Apache-2.0 [src: candidates doc, read 30 Nov 2026] | Robots, no articulated human hands found [src] |
| ManipTrans, DexMachina | Bimanual hand-object tracking with RL | Both released [src: candidates doc, read 30 Nov 2026] | ManipTrans **GPL-3.0**, DexMachina MIT [src: candidates doc, read 30 Nov 2026] | ManipTrans: Isaac Gym, OakInk-V2 and GRAB, and it loads SMPL-X body data, so it may not be hands-only. DexMachina: a Genesis fork, hands only [src: candidates doc, read 30 Nov 2026] |
| MANO, SMPL-H, SMPL-X | Hand and body models | Sign-up download | Research, non-commercial | Cannot be redistributed in the repo |
| SMPLSim (`smpl_sim`) | Generates a MuJoCo XML humanoid from SMPL, SMPL-H or SMPL-X at any body shape. Basis of PHC/PULSE | Released (github.com/ZhengyiLuo/SMPLSim) [src: README and generator source read 29 Nov 2026] | BSD-3 [src: candidates doc, read 30 Nov 2026] | MuJoCo version inconsistent: `mujoco>=3` in pyproject, `>=2.3.7` in requirements. `freeze_hand` **defaults to True** in code, so fingers are locked unless set to False [src: `smpl_local_robot.py`]. Needs the SMPL-X files from the MPI sign-up |

**The gap that matters:** no released, pretrained tracker was found that runs a human with fingers in MuJoCo and moves objects. Every piece of it exists somewhere else (fingers in Isaac Gym, MuJoCo trackers for robots, MuJoCo backend in ProtoMotions), but not joined.

## 3. Outputs in detail

### 3.1 Data per clip

| Field | Shape per frame | Frame |
|---|---|---|
| Camera pose and intrinsics | 4x4, 3x3 | World |
| Hand MANO pose, shape, wrist transform | per hand | World, metres |
| Hand joints | 2 x 21 x 3 | World, metres |
| Body pose (SMPL-H from the stage 3 pick, or SMPL-X from UniEgoMotion; converted to SMPL-X) | 21 body joints + root | World, metres |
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
- **Build:** put HaWoR's built-in SLAM, plain DROID-SLAM, MegaSaM, ViPE and VGGT behind one interface and score each. HaWoR's is wired up first only because it runs unmodified.
- **What the candidates do not give** [src: candidates doc, read 30 Nov 2026]:
  - **None outputs gravity or a floor.** ViPE estimates gravity internally but does not save it.
  - **None of the SLAM candidates saves metric depth for every frame.**
    - HaWoR keeps keyframe disparity plus one scale from Metric3D.
    - MegaSaM's and DROID-SLAM's depth is relative.
    - ViPE's is "near-metric".
    - VGGT does not say.
  - So per-frame metric depth (Metric3D aligned to the SLAM depth) and the floor and gravity fit are ours to write, whichever candidate wins.
- **Fisheye:** only ViPE models a wide-angle lens (MEI camera model in its wide-angle preset). HaWoR, DROID-SLAM, MegaSaM, VGGT and Metric3D assume pinhole. DROID-SLAM's undistortion is OpenCV radial-tangential, not fisheye. Undistort first for those.
- **Limits:** MegaSaM caps output at 1000 frames, about 33 s at 30 fps **[calc]**. VGGT handles "hundreds" of frames. Longer clips need chunking.
- **Scale:** three independent estimates, compared per clip: metric depth model, hand size (MANO with a mean adult shape), and camera height above the floor against a plausible head height. Disagreement between them is logged as a per-clip quality flag.
- **Floor and gravity:** fit a plane to the lowest large flat region of the fused depth; gravity from the plane normal, checked against IMU where present.
- **Check:** camera trajectory error on ARCTIC, whose egocentric camera carries mocap markers [src: research/occlusion-datasets.md]. OakInk2 and TACO also record an egocentric camera beside mocap; whether OakInk2 ships its camera pose is not confirmed. HOT3D later (see stage E).
- **Risk:** egocentric video is mostly hands and moving objects close to the lens. SLAM needs static background. Hands and held objects must be masked out before SLAM. DROID-SLAM has no mask input. HaWoR masks hands only, from its own camera-frame MANO fit. ViPE masks the classes it is prompted with [src: candidates doc, read 30 Nov 2026]. **Proposed:** a mask step (0b) that needs no camera pose runs before stage 1. Only the 3D parts of stages 2 and 4 need the camera, so this is not circular. See "Why masks come before SLAM" in [xray-rebuild-pipeline.md](xray-rebuild-pipeline.md).

### Stage 2: per-frame hand observations

- **In:** video, camera. **Out:** per frame and per hand: MANO parameters, 21 2D keypoints with confidence, a visibility score, left/right identity kept consistent over the clip, and an observed/inferred flag.
- **Build:** no default. HaWoR, MINT, EgoHandWorld, ACE-Ego-Hand and ViDiHand2 all run on the same clips behind one interface. ViDiHand2 was read on 30 Nov: it needs intrinsics, outputs camera-frame joints and MANO, and its licence is not stated [src: candidates doc, read 30 Nov 2026].
- **No candidate gives the observed/inferred flag directly.** Each needs its own rule [src: candidates doc, read 30 Nov 2026]:
  - **HaWoR:** sets its validity flag to 1 across infilled windows (`hawor_video.py:362`). Save the mask from before infilling (line 291).
  - **MINT:** threshold its presence logit.
  - **EgoHandWorld:** fills gaps of up to 5 frames and marks them valid. Re-mark them inferred.
  - **ACE-Ego-Hand:** see below.
- **Other per-candidate layers** [src: candidates doc, read 30 Nov 2026]:
  - **MINT:** its CLI smooths hands by default (UKF + RTS, `--hand-mode smooth`). Run it with `hard` so stage 6 does the smoothing.
  - **EgoHandWorld:** outputs SOMA-Hand plus 21 joints, not MANO parameters. MANO has to be fitted, and its world frame rotated into ours.
  - **MINT, ACE-Ego-Hand, ViDiHand2:** camera-frame only, so they need lifting to the world with stage 1's camera.
- **ACE-Ego-Hand needs three adapters:**
  1. Undistort fisheye frames to pinhole before it, and map its outputs back.
  2. Keep its hidden-frame predictions and mark them **inferred**. ACE predicts both hands on every frame, but its script sets every frame where the hand is not visible (`exists_2d` ≤ 0.5) to NaN. A second score, `exists_3d`, stays on for hands that are hidden or out of frame. Gate on that instead, and mark frames that are low on `exists_2d` and high on `exists_3d` as inferred, so stage 6 does not weight them as measurements [src: `infer_video.py`, read 30 Nov 2026].
  3. Watch for double smoothing. The earlier claim that ACE's output is already smooth is not confirmed: no smoothing code was found in `infer_video.py` [src: candidates doc, read 30 Nov 2026]. Compare stage 6's smoothness weight with and without it anyway.
- **Scoring:** pick the stage 2 model by final pipeline error on the same ARCTIC and OakInk2 clips, not by each paper's own tables. The papers use different protocols: ACE's table scores HaWoR's hand network alone, with SLAM and infilling off and a penalty for missed hands.
- **Check:** joint error after alignment on ARCTIC, OakInk2, DexYCB.
- **Risk:** left/right swaps when hands cross; a hand detected on someone else in frame.

### Stage 3: body and forearm

- **In:** camera trajectory in the gravity-aligned metric world, wrist poses from stage 2, video. **Out:** a body per frame, elbows, body shape (height). The body comes as SMPL-H from EgoAllo and OmniEgoCap, SMPL-X from UniEgoMotion, or a 21-joint skeleton from ReViV. None outputs elbows as such; they come from forward kinematics on the body [src: candidates doc, read 30 Nov 2026].
- **Build:** no default. Candidates behind one interface, each fed our own camera trajectory and wrists where it takes them:
  - EgoAllo. Its released loader reads Aria recordings only (VRS plus MPS trajectory, points and wrists), so it needs a new loader for our trajectory and wrists [src: candidates doc, read 30 Nov 2026]
  - OmniEgoCap. Takes a TUM or npz trajectory, a wrist npz and a camera-to-head transform directly [src: candidates doc, read 30 Nov 2026]
  - ReViV, with a fit of its skeleton to SMPL-X, and its 2 s windows stitched
  - UniEgoMotion. Code released. Reads only its own preprocessed Ego-Exo4D files and DINOv2 features, so it needs a preprocessing path for our video. No licence file [src: candidates doc, read 30 Nov 2026]
  - RESELF once released (README still a TODO list on 30 Nov)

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
- **Risk:** EgoAllo expects Aria-quality SLAM, and only loads Aria files as released. Our trajectories will be noisier and may have wrong scale. The legs are a guess from head motion and should be treated that way.

### Stage 4: objects and scene

- **In:** video, camera, depth, hand masks. **Out:** per handled object: mask track, mesh at metric size, 6D pose per frame. Plus support surfaces.
- **Build:**
  1. Find which objects are handled: objects whose mask moves while a hand is near.
  2. Track masks with SAM 2 or 3.
  3. Mesh from the clearest unoccluded frame with SAM 3D Objects. It outputs a relative `scale`, not metres, so we scale the mesh ourselves by matching its rendered depth to stage 1's metric depth inside the mask. Also test whether passing our own pointmap fixes scale [src: candidates doc, read 30 Nov 2026].
  4. 6D pose per frame with FoundationPose from that mesh. It needs depth on every frame, with no RGB-only path in its code, so it runs on stage 1's estimated metric depth. Mesh and depth units must match. Its pose is object-in-camera, so multiply by the stage 1 camera pose [src: candidates doc, read 30 Nov 2026].
  5. Support surfaces by plane fitting on the depth.
  6. Simplify each mesh into convex pieces for simulation; assign mass from volume and a default density.
- **Check:** object pose error on ARCTIC, OakInk2 and DexYCB, which have ground-truth object poses and meshes. Run once with ground-truth meshes and once with reconstructed ones, to separate pose error from mesh error.
- **Risk:** this is the weakest link for deliverable B. A mesh that is 10% too large or a pose that is a centimetre off still looks right in an overlay, and makes a simulated grasp fail. Articulated objects (drawers, scissors, lids), deformables (cloth, food) and liquids are not covered by rigid 6D pose at all. FoundationPose was built for sensor depth. Running it on estimated depth means depth error goes straight into the pose. SAM 3 and SAM 3D Objects are under the SAM License, not Apache like SAM 2.

#### Stages 1 to 4: which need NVIDIA, and what runs on a Mac

Checked 29 Nov 2026 from each repo's README, install docs, requirements and setup files. Nothing has been run. None of the repos uses Isaac. Most need NVIDIA anyway, because they compile CUDA kernels at install or need large VRAM. Sources are in [research/bibliography.md](research/bibliography.md) under "Perception repos: platforms".

| Stage | Candidate | Needs NVIDIA because | Stated need | On an Apple Silicon Mac |
|---|---|---|---|---|
| 1 | HaWoR's SLAM (DROID-SLAM) | `droid_backends` CUDA kernels, lietorch, torch-scatter | DROID-SLAM: "a GPU with at least 11G of memory" for inference [src] | No |
| 1 | MegaSaM | Same `droid_backends` CUDA build; xformers from a Linux CUDA build | Tested with CUDA 11.8 [src] | No |
| 1 | ViPE | Compiles its own CUDA extensions at install; needs `nvcc` [src] | CUDA toolkit | No |
| 1 | VGGT | Nothing compiled. The README example calls `torch.cuda` functions without a guard [src] | bfloat16 needs Ampere or newer [src] | Possible after a small code edit (inferred). Speed and memory unknown |
| 1 | Metric3D (depth) | `.cuda()` hard-coded in `hubconf.py`; xformers is optional in code [src] | None stated | Possible after edits, if `mmcv` installs (inferred) |
| 2 | HaWoR | DROID-SLAM above, plus pytorch3d, torch-scatter, mmcv 1.3.9, hard-coded `.cuda()` [src] | Tested with CUDA 11.7 [src] | No |
| 2 | MINT (wuji-ego-mint) | CUDA backends throughout | "NVIDIA GPU with at least 24 GB of VRAM", Linux x86_64 [src]. The `mint-icra/mint` repo returned 404 | No |
| 2 | EgoHandWorld | Default camera stage is ViPE | None stated | No (inferred from ViPE) |
| 2 | ACE-Ego-Hand | No compiled extensions; `--device` flag defaults to `cuda` [src] | No VRAM stated for the 5B video backbone | Not determined. Worth one test, since it is the only hand candidate that might run |
| 2 | RTMW via rtmlib (2D whole-body keypoints, for elbows) | Nothing: ONNX Runtime, no PyTorch [src] | None | Yes on CPU [src]. Its device list includes `mps` [src], not tested |
| 3 | EgoAllo | `device = torch.device("cuda")` hard-coded in the inference script; JAX CUDA install described [src] | None stated | Possible after a code edit, with JAX on CPU (inferred). Whether its JAX optimizer is usable on CPU is not known |
| 3 | OmniEgoCap | `theseus` built from source against CUDA 11.8 [src] | Tested on an RTX 3090 Ti [src] | Not determined |
| 3 | ReViV | CUDA torch wheels, torch-scatter; NVIDIA Cosmos tokenizer examples use `.to('cuda')` [src] | None stated | Not determined |
| 3 | UniEgoMotion | Code at github.com/chaitanya100100/UniEgoMotion. No compiled parts in the README [src] | Tested on one L40S [src] | Not determined |
| 4 | SAM 2 | One optional CUDA extension, skippable with `SAM2_BUILD_CUDA=0` [src] | None stated | Yes. The example notebook picks MPS and warns that MPS support is "preliminary" [src] |
| 4 | SAM 3 | The README lists a CUDA 12.6+ GPU as a prerequisite. The model builders fall back to CPU; the multiplex video predictor always calls `.cuda()` [src] | CUDA 12.6+ | CPU possible for the image and video builders (inferred). MPS not seen in the code |
| 4 | SAM 3D Objects | spconv-cu121, xformers, kaolin, PyTorch3D, bitsandbytes, cuda-python [src] | "A NVIDIA GPU with at least 32 Gb of VRAM", Linux 64-bit [src] | No |
| 4 | FoundationPose | nvdiffrast and PyTorch3D built from source with CUDA [src] | None stated | No |
| 7 | SMPLSim | Nothing compiled; Python and MuJoCo [src] | None | Possible. Not checked: whether `vtk`, `patchelf` and the pinned OpenCV install on macOS |

**What this means:**
- **Stages 1 to 4 need NVIDIA, unlike stage 8.** No stage 1 SLAM candidate runs on a Mac. No stage 2 hand candidate is confirmed to run there. The stage 4 mesh and pose steps need NVIDIA, and SAM 3D Objects needs 32 GB of VRAM.
- **Deliverable A cannot be made on the Mac today.** The overlay needs stages 1, 2 and 6, and stage 2 has no confirmed Mac candidate. This corrects an earlier answer in chat that said deliverable A was all doable on the Mac.
- **Mac-capable pieces:** VGGT and Metric3D (both after edits), SAM 2, RTMW, probably EgoAllo, and possibly ACE-Ego-Hand. No Mac-only chain of these covers all of stages 1 to 4.

**Proposed** (needs the user's OK, and the eval still picks):

1. **Run stages 1 to 4 on a rented NVIDIA machine, as one batch job per clip.** Save the results in the section 3.1 data format and pull them back to the Mac. Each clip only needs this once, plus a rerun whenever a candidate changes.
2. **Rent a card with at least 32 GB of VRAM** if SAM 3D Objects stays a candidate. Otherwise 24 GB covers MINT, and 11 GB covers DROID-SLAM. These are the repos' own figures [src]. No prices are given here (U4).
3. **Run stages 5 to 7 and stage 8's trajectory optimization on the Mac.** Stage 6 is new code in PyTorch, so it can avoid CUDA-only libraries from the start. Training the stage 5 prior and the stage 8 RL policies goes to the NVIDIA machine.
4. **Test ACE-Ego-Hand on the Mac once.** If it runs, then VGGT, Metric3D, ACE-Ego-Hand and RTMW together give a Mac-only rough draft of deliverable A, without objects or SLAM. That would be useful for quick iteration, not for the scored pipeline.

### Stage 5: motion prior and occlusion fill

- **In:** stage 2 observations with gaps, stage 4 object trajectories. **Out:** a complete hand trajectory, plus contact labels.
- **Build:**
  - Candidates, all scored on occluded-frame error:
    - HaWoR's infiller. A transformer over 120-frame windows of world-space MANO. It triggers on any frame where HaWoR made no prediction, whether the hand left the view or is hidden. It takes no object input and gives no contact labels [src: candidates doc, read 30 Nov 2026].
    - ACE-Ego-Hand's own predictions for hidden frames, if it is the stage 2 pick. There is no separate fill step: the model predicts every frame, and the script discards the hidden ones unless re-gated on `exists_3d` (see stage 2).
    - A diffusion prior over joint hand-object motion, guided at test time by the observations, as WHOLE describes: WHOLE's code if it is out by then (still "Coming Soon" on 30 Nov), otherwise one trained on hand-object motion capture (ARCTIC, HOT3D, GRAB, OakInk2, DexYCB).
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
- **Build:**
  - **SMPL-H to SMPL-X.** Convert the SMPL-H body from stage 3 by mesh fitting with the smplx repo's `transfer_model` (config `smplh2smplx_as.yaml`). Each frame is written out as a mesh and fitted using correspondence files from the SMPL-X site. The smplx README says parameters must never be copied between the models [src: candidates doc, read 30 Nov 2026].
  - **SMPL-X to MJCF with finger joints.** Candidates:
    - SMPLSim's generator (`smpl_model: smplx`). `freeze_hand` defaults to True in code, so it must be set to False. Finger collision is capsules and boxes.
    - ProtoMotions' SMPL-X humanoid. It ships as a fixed `smplx_humanoid.xml` (52 bodies, 153 joint DoF) and takes motion as AMASS-style npz. Whether it can be regenerated per body shape is not confirmed [src: candidates doc, read 30 Nov 2026]. MANO finger pose mapped onto the humanoid's hand joints. Kinematic playback as the check that retargeting is right.
- **Check:** fingertip positions of the MuJoCo human in playback match the stage 6 fingertips within a tolerance. No object starts in penetration.
- **Risk:** `transfer_model` is slow per frame (not measured) and may move the wrists, so check them against stage 2 after fitting. Simple collision shapes on the fingers (capsules) do not match the MANO surface, so contacts that were exact in stage 6 are off by millimetres in sim.

### Stage 8: physics tracking

- **In:** scene and reference from stage 7. **Out:** a simulated rollout where the human, under physics, follows the reference and the objects end up where they did in the video.
- **Three routes:**

| Route | How | For | Against |
|---|---|---|---|
| 1. Train in MuJoCo | Tracking policy trained on MuJoCo Warp (mjlab) or MJX with the fingered human | Train and show in the same simulator | Nothing pretrained. Most work |
| 2. Port | Train or take a policy in Isaac Gym (PHC-X / Omnigrasp), run it in MuJoCo | Starts from released models | Simulator mismatch in contact. Policies often fail when moved |
| 3. Per-clip | One small policy or trajectory optimization per clip, started from the reference, with residual actions on top of a PD controller following the reference | No generalization needed. 100 clips = 100 independent jobs on Lambda | 100 training runs. Each can fail on its own |

- **Proposed:** route 3 on MuJoCo Warp or MJX, with a shared general body tracker underneath if one can be trained. Per-clip overfitting is acceptable here because the goal is 100 specific clips, not a general controller. ManipTrans (residual on top of a pretrained hand imitator; GPL-3.0, Isaac Gym) and DexMachina (a virtual force on the object that decays during training; MIT, a Genesis fork, hands only) are the designs to borrow [src: candidates doc, read 30 Nov 2026].
- **Check:** per clip: no fall, object within a distance threshold of its reference at every step, mean joint tracking error under a threshold. Tracking success rate over the 100 clips is the summary number.
- **Feedback:** where the policy succeeds, its rollout is a physically valid version of the motion. It can be projected back into the camera for the overlay, or fed back into stage 6 as a term.
- **Risk:** this is the research part. Finger-level contact in simulation is sensitive to friction, mesh detail and timing. Expect a meaningful share of clips to fail at first.

#### Stage 8: which simulators need NVIDIA, and what runs on a Mac

Checked 29 Nov 2026, because Isaac Gym, Isaac Lab and Isaac Sim do not run on macOS and the user works on an Apple Silicon Mac.

- **Isaac Sim** is not used anywhere in this plan. Nothing here needs PhysX or RTX rendering. It would only come in through ProtoMotions' Isaac Lab backend, which installs with Isaac Sim 6 on Linux x86_64 [src: ProtoMotions installation page].
- **Isaac Lab** shows up only as one of ProtoMotions' backends. It is optional there. PHC policies can also be *run* in Isaac Lab, but not trained [src: PHC README, 21 Aug 2025 news item].
- **Isaac Gym** is the real dependency. It is a different, older product from Isaac Lab. Omnigrasp and PHC need it for training and inference, so route 2 depends on it [src: PHC and Omnigrasp READMEs].
  - NVIDIA calls it legacy and no longer supports it [src: developer.nvidia.com/isaac-gym].
  - It needs Ubuntu 18.04 or 20.04, Python 3.6 to 3.8 and an NVIDIA Pascal or newer GPU with 8 GB or more [src: Isaac Gym download page].
  - A forum reply, not an official statement, says it lacks kernels for RTX 50-series cards [src: NVIDIA forum].
- **Route 3 is already free of Isaac.** It still needs an NVIDIA GPU for RL training at scale. Only its trajectory-optimization branch runs on a Mac.

Candidates for stage 8, with two separate questions: does it avoid Isaac, and does it run on a Mac?

| Candidate | Route | Free of Isaac? | On an Apple Silicon Mac | Notes |
|---|---|---|---|---|
| Omnigrasp / PHC (Isaac Gym) | 2 | No | No | Deprecated simulator, old Ubuntu and Python. Kept as a candidate because it is the only released tracker with fingers. Omnigrasp's training code is released (21 Aug 2025); its data processing is not [src: candidates doc, read 30 Nov 2026] |
| ProtoMotions on Isaac Lab | 1, 2, 3 | No (pulls in Isaac Sim) | No | ProtoMotions calls it "recommended for training" [src] |
| ProtoMotions on Newton | 1, 3 | Yes | No for training | Newton 1.0 on MuJoCo Warp. Training needs an NVIDIA GPU with driver 545 or newer [src]. ProtoMotions dropped its Genesis backend on 28 Oct 2026 [src: candidates doc, read 30 Nov 2026] |
| ProtoMotions on MuJoCo | none | Yes | Probably | CPU only, one environment, for checks and debugging, "not training" [src]. Whether its SMPL-X humanoid runs on this backend is not stated |
| mjlab (MuJoCo Warp) | 1, 3 | Yes | Evaluation only | Training needs an NVIDIA GPU [src: mjlab README] |
| MuJoCo Warp directly | 1, 3 | Yes | CPU only | NVIDIA GPU for fast simulation, CPU for development and debugging [src]. macOS not stated |
| Newton directly | 1, 3 | Yes | CPU only | Installation page lists "macOS (CPU only)" [src] |
| MJX-JAX | 1, 3 | Yes | CPU in practice | MuJoCo docs list Apple Silicon. The JAX install guide says JAX does not support Mac GPUs and to use the CPU build [src]. The two disagree, so treat it as CPU until tested |
| MuJoCo MPC (`mjpc`) | 3, trajectory-optimization branch | Yes | Yes | Tested on macOS 12 [src]. Ships predictive sampling, iLQG and gradient descent [src]. Per-clip tracking with no training. Not checked: whether it holds up on a 159-DoF human with finger contact, and how fast it runs |
| Genesis | 1, 3 | Yes | Listed (MPS) in its install notes, not tested | README says its compiler targets Apple Metal [src]. Which features work on Metal is not stated |

**Proposed** (needs the user's OK, and the eval still picks):

1. **Route 3 on two machines.**
   - Try the trajectory-optimization branch first, on the Mac: MuJoCo MPC, or a sampling optimizer on CPU MuJoCo. It needs no RL training run, and it shows early whether the stage 7 scenes can be tracked at all.
   - Use RL residual policies, on a rented NVIDIA box with MuJoCo Warp, mjlab or Newton, only for clips the optimizer cannot track.
   - Everything else in stage 8 runs on the Mac: loading scenes, kinematic playback, rendering the 100 humans, and running trained policies.
   - This only works once stages 1 to 4 have run on NVIDIA (see the stage 4 platform table).
2. **A plain CUDA machine is enough** unless ProtoMotions on Isaac Lab wins the eval. The cloud setup in the `isaac-lab-cloud-gpu` worktree installs Isaac Lab, which this pipeline does not need for any other candidate. That worktree has uncommitted work and was not changed here.
3. **Keep route 2** as a candidate, but note what Isaac Gym needs: Ubuntu 20.04, Python 3.8, and possibly an older GPU generation.

**Stages 1 to 4** have their own platform table at the end of stage 4. Most of them need NVIDIA, though none of them uses Isaac.

### Stage R: robustness

- Synthetic: MANO hands rendered with glove textures and thickened geometry, then blur, low light, steam and lens dirt added. Fine-tune the stage 2 model.
- Pseudo-labels: run the full slow pipeline on unlabelled footage, keep only the clips that pass the quality flags, train stage 2 on them.
- **Check:** a small hand-labelled set of the hard conditions (2D keypoints on a few hundred frames), since no public benchmark covers gloves or steam.
- Only worth starting after stages 1 to 6 are scored. Until then it is not known whether the weak spot is stage 2 at all.

### Stage E: eval

- **Datasets, now (decided 1 Dec 2026: HOT3D is parked until the user has access):**
  - ARCTIC: egocentric camera plus 8 others, Vicon mocap, two hands, articulated objects. The main set. Needs registration.
  - OakInk2: egocentric camera plus 3 others, mocap, long bimanual tasks with drawers and containers. Open on Hugging Face (CC-BY-SA-4.0, 2.13 TB), so take a sample of sequences.
  - DexYCB: 8 fixed third-person cameras, so hand and object error only, not the camera or world-trajectory rows.
  - Full-occlusion stratum: no dataset labels it, so it is computed by rendering ground-truth hand and object meshes from the egocentric camera (I11c). See `research/occlusion-datasets.md`.
- **Parked until HOT3D:** HOT3D-Clips are on Hugging Face, not gated, with a licence PDF in the repo; the full set needs an email sign-up. Three things need HOT3D itself and wait for it:
  - "Rivals stereo": the only egocentric stereo pair with mocap ground truth.
  - The hand-shape ablation: only HOT3D ships each participant's hand scan.
  - Direct comparison with HaWoR's world-frame and infiller numbers, which are on HOT3D.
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
| I3 | Eval harness on ARCTIC, OakInk2, DexYCB (HOT3D later) | Reproduces a published number within a stated tolerance: HaWoR's DexYCB row or ACE's ARCTIC row |
| I4 | MINT, EgoHandWorld, ACE-Ego-Hand and ViDiHand2 behind the same interface. Each with its own observed/inferred rule, a lift to the world frame where it is camera-frame, and fisheye undistortion where it is pinhole-only. MINT with smoothing off. EgoHandWorld with a MANO fit to its joints. HaWoR patched to keep its pre-infill mask | Each produces a results row on the same split |
| I5 | Camera backends (DROID-SLAM, MegaSaM, ViPE, VGGT) behind one interface, each with per-frame metric depth from Metric3D aligned to its own depth | Each produces a camera-error row and a depth-error row on ARCTIC |
| I6 | Hand and held-object masking before SLAM (step 0b), including a mask-input path for the candidates that lack one | Camera error does not get worse; logged |
| I7 | Floor and gravity fit | Gravity within a tolerance of dataset ground truth on ARCTIC (that its mocap up axis is gravity is not checked) |
| I8 | Body candidates (EgoAllo with a non-Aria loader, OmniEgoCap, ReViV + skeleton-to-SMPL-X fit, UniEgoMotion with a preprocessing path) behind one interface, fed our own camera trajectory and wrists | Each runs on a non-Aria clip and outputs a body; elbow and body error rows on a body dataset |
| I9 | 2D elbow detection and its fusion term | Elbow reprojection error row |
| I10 | Object chain: mask track, mesh scaled to metres, 6D pose on estimated depth | Object pose error row on ARCTIC and DexYCB, with ground-truth and reconstructed meshes |
| I11 | Mesh to simulation asset (convex pieces, mass, friction defaults) | Every asset loads in MuJoCo and rests on a table without exploding |
| I11b | Occlusion blank-out test: mask out visible hands in benchmark clips, run the fill, score against ground truth | Produces an occluded-frame error row for each fill method |
| I11c | Full-occlusion stratum: render ground-truth hand and object meshes from the egocentric camera in ARCTIC and OakInk2, count visible hand pixels, bin 0%, 1–25%, 25–75%, 75–99%, 100% visible | Reports how many frames are 100% hidden and in view, and an error row for that bin |
| I12 | Global solve: code for every term, with unit tests | Each term's gradient passes a numerical check; solve converges on a synthetic clip with known answer |
| I13 | Overlay renderer with observed/inferred styling and forearm | Renders a known synthetic trajectory pixel-exactly |
| I14 | SMPL-H to SMPL-X by mesh fitting (`transfer_model`); SMPL-X to MJCF with fingers unfrozen; MANO-to-humanoid hand mapping | Kinematic playback fingertips match the source within a tolerance |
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
| U3 | Accounts and licence acceptance: MANO, SMPL-H, SMPL-X, ARCTIC, DexYCB, gated Hugging Face models. OakInk2 needs none. HOT3D later | Sign-ups are personal agreements |
| U4 | Lambda machines and budget | The user's account and money. No costs are estimated in this doc |
| U5 | ~~The reference image for the MuJoCo scene~~ Supplied 30 Nov 2026 (Markov video 1, see section 1). Physics and objects kept (open question 9) | Decides how much of stages 4 and 8 deliverable B needs |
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
| 3 | Layout of the MuJoCo scene | **Proposed:** match the reference. One shared floor, humans in jittered rows with random facing, each with its clip as a panel at its head-camera pose, plus its own support surface and objects (question 9) |
| 4 | Tasks with articulated or deformable objects | Leave out of the first 100 |
| 5 | Train a general tracker or 100 per-clip ones | Per-clip (route 3). **Decided 1 Dec 2026: the product is the data** (physically valid hand-object motion), so stage 8 stays and per-clip training is acceptable: each clip is processed once, offline. If the project goes past the 100 clips, the successful per-clip rollouts become training data for one general tracker (route 1) |
| 6 | Release the code | Yes, without MANO or SMPL-X files |
| 7 | Project name | Descriptive in the post; own name for the repo |
| 8 | Clips that are not head-mounted | Keep them for deliverable A (hands, forearm from 2D elbows). Leave them out of the 100 for deliverable B until a body estimator that does not rely on head motion is found |
| 9 | Deliverable B: physics with objects, or kinematic playback like the reference? The reference shows no objects and no sign of physics (section 1) | **Decided 30 Nov 2026: physics with objects**, beyond the reference. Stage 8, the object assets (I11, I15, I17) and U10, U11, U18, U19 stay in scope. Kinematic playback (I16) remains the build step on the way and the fallback for clips stage 8 does not reach (risk 1) |

## 7. Risks, largest first

1. **Stage 8 does not reach 100 of 100.** Likely at first. The post must state how many of the 100 are physics-driven.
2. **Reconstructed objects are not graspable in sim.** Fallback inside the same design: use ground-truth-mesh datasets for some of the 100 while the reconstruction improves.
3. **Scale or floor wrong on in-the-wild clips.** Shows up as a body at the wrong height. Quality flags catch it; fixing it is U7.
4. **EgoAllo does not accept non-Aria trajectories well.** As released it only loads Aria files, so this needs a new loader before it can even be tested. OmniEgoCap takes our inputs directly. Then the forearm comes from 2D elbow detection plus arm inverse kinematics from shoulder and wrist, and the body in sim is weaker.
5. **Licences.** Several are still unstated: MINT's checkpoint, EgoHandWorld, ViDiHand2, UniEgoMotion, Omnigrasp. HaWoR is CC BY-NC-ND, ManipTrans GPL-3.0, SAM 3 and SAM 3D under the SAM License. Several components are still unchecked. Any that forbid even non-commercial redistribution of outputs would affect the post.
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
- MINT: https://arxiv.org/abs/2609.04958 , https://github.com/ZZJ-Asher/wuji-ego-mint (the wuji-technology URL redirects here)
- ViDiHand2: https://github.com/NTUYWANG103/ViDiHand
- Repo reads of 30 Nov 2026 for every candidate: [xray-rebuild-candidates.md](xray-rebuild-candidates.md)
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
- Isaac Gym: https://developer.nvidia.com/isaac-gym
- PHC: https://github.com/ZhengyiLuo/PHC ; Omnigrasp repo: https://github.com/zhengyiluo/omnigrasp
- ProtoMotions installation: https://nvlabs.github.io/ProtoMotions/getting_started/installation.html
- MuJoCo Warp: https://github.com/google-deepmind/mujoco_warp ; MJX: https://mujoco.readthedocs.io/en/stable/mjx.html ; mjlab: https://github.com/mujocolab/mjlab
- MuJoCo MPC: https://github.com/google-deepmind/mujoco_mpc
- Genesis: https://github.com/Genesis-Embodied-AI/Genesis ; Newton: https://newton-physics.github.io/newton/
