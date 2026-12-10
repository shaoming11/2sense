# X-Ray rebuild: full project scope

Status: **Proposed.** Nothing here has been run.

**Nothing is fixed.** No tool is chosen for any stage. Each stage lists candidates. All of them run behind one interface, and the eval picks, by final pipeline error on the same clips, never by each paper's own tables. Where a doc says "first", it only means the first one wired up to get the harness running. That order does not make it the default. Short version: [xray-rebuild-pipeline.md](xray-rebuild-pipeline.md). Post plan: [xray-rebuild-post.md](xray-rebuild-post.md). Candidates checked against this plan, with the corrections they imply: [xray-rebuild-candidates.md](xray-rebuild-candidates.md). Rented GPU boxes, storage, Claude login on a box and alerts: [gpu-workflow.md](gpu-workflow.md).

Personal project, no commercial use. These files sit in the touchy repo's `vision-pipeline/` folder for now and should move to the project's own repo once it exists. Research notes for the blog are in [research/](research/).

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

**As files (Proposed, version 0, 1 Dec 2026).** A clip is a folder with `clip.json` (what each array means and which candidate produced it) and `clip.npz` (the arrays). The definition and validator are [`pipeline/clipdata.py`](pipeline/clipdata.py); it needs only numpy, so it runs on the Mac and in every container. So far it defines the camera and hand rows of the table. Choices made in it, all open:
- A field no stage has produced is absent, never zero-filled.
- A frame where a hand has no estimate holds NaN.
- Each hand estimate carries a per-frame source: detected, interpolated box, infilled, or missing. "Observed" is derived from it (the estimate used that frame's pixels). This is per hand, because HaWoR gives nothing per joint; the table above asks for per joint.
- The world frame is named in `clip.json`. A clip still in its SLAM frame is accepted with a warning, so stage outputs can be saved before the gravity and floor fit (I7) exists.
- [`pipeline/check_reprojection.py`](pipeline/check_reprojection.py) checks a clip's 3D hands against the detector's 2D boxes. It is a consistency check, not an accuracy score.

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
- **Gravity fit, version 0 (Proposed, 2 Dec 2026). Protocol written before any number:**
  - **Method:** `pipeline/gravity_plane.py`. Metric3D depth per frame is unprojected to points; a plane is fitted by RANSAC; "up" is the plane's normal on the camera's side. Two estimators: (a) each frame alone, (b) points from every 10th frame fused through the candidate's camera path, one plane per clip.
  - **Test set:** the 8 OakInk2 pilot sequences. The dominant plane there is a **table, not a floor**, so only the gravity direction is tested; floor height is not. Settings are chosen on `scene_03__A004` and reported on the other 7.
  - **Ground truth:** OakInk2's mocap world, with up assumed to be +y [est]. The assumption is tested first by fitting the table through the ground-truth camera poses: it holds if the table normal is within 2 degrees of +y in every sequence. That the mocap's y axis is true gravity cannot be checked from the data; the 8 sequences cover 4 rooms.
  - **Score:** per frame, the angle between predicted up and ground-truth up, both in the camera frame, so no world alignment is involved.
  - **Tolerance (chosen here, not from a source):** fused estimator, median angle of 3 degrees or less on each of the 7 sequences. At 3 degrees a 0.5 m reach is 26 mm out of level [calc].
  - **Result: the tolerance is missed, and the ground-truth check did not pass either** [bench]. No setting was tuned; all 8 sequences are shown, median angle to +y per frame, degrees:

    | Sequence | Up-axis test: table fitted through ground-truth poses | (a) Metric3D, each frame alone | (b) Metric3D fused, HaWoR path | (b) Metric3D fused, MINT path | SLAM keyframe depth fused, HaWoR path |
    |---|---|---|---|---|---|
    | scene_01 A004 | 6.2 | 4.1 | 5.1 | 8.8 | 17.8 |
    | scene_01 O001 | 3.2 | 4.0 | 9.9 | 2.5 | 4.3 |
    | scene_02 A005 | 5.6 | 5.2 | 3.1 | 4.6 | 2.5 |
    | scene_02 A007 | 5.2 | 5.1 | 5.3 | 6.1 | 2.6 |
    | scene_03 A004 | 4.4 | 2.8 | 3.9 | 3.6 | 4.6 |
    | scene_03 A007 | 4.0 | 5.2 | 5.8 | 11.0 | 2.6 |
    | scene_04 A004 | 4.1 | 4.4 | 4.1 | 5.5 | 2.6 |
    | scene_04 A005 | 3.3 | 3.3 | 3.4 | 5.1 | 1.4 |

    - **The up-axis test fails its 2 degree bar on every sequence** (3.2 to 6.2), so by the rule above +y is not confirmed as up. But the tilt is not consistent between methods: on the same sequence the Metric3D plane and the SLAM-geometry plane lean in different directions (for example +0.08 and -0.08 along z on scene_03 A004). A real tilt of the mocap axis would show in both the same way. So the likelier reading is that the estimators are each 3 to 6 degrees off, not the ground truth [est].
    - **Metric3D planes are biased, not just noisy.** Averaging every frame's normal over a clip still leaves 1.6 to 6.4 degrees. Monocular depth tilts the table.
    - **The last column was added after the protocol was written**: HaWoR's SLAM keyframe depth (multi-view geometry, 6 to 14 keyframes per clip) instead of Metric3D. It is within 3 degrees on 5 of the 7 untuned sequences and fails badly on one (17.8 degrees, 17% inliers). It is the better lead, with too few keyframes to be reliable.
    - **A single-image gravity model does not work on this view.** GeoCalib (commit 1dedb29, pinhole weights, true focal given) is a median 80 degrees off on scene_03 A004: it answers as if the camera were level, and these cameras look straight down. Its own uncertainty (0.11 rad) does not flag it [bench]. Dropped for head-mounted tabletop footage.
    - **Camera height above the plane** agrees between HaWoR's path and the ground-truth path to within 9 cm on all 8 (for example 0.64 against 0.64 m, 0.49 against 0.40 m) [bench]. The plane is the table, so this is not floor height.
  - **Second method, added the same day: feature tracks (`pipeline/gravity_tracks.py`).** Corner features are tracked through the video, features on the hands are dropped, each track is triangulated with the candidate's camera path, and the plane is fitted to those points. No depth model. Settings were its first defaults; nothing was tuned. About 9 s per clip on the Mac. Median angle to +y, degrees (triangulated points) [bench]:

    | Sequence | Ground-truth camera path | HaWoR's path | MINT's path |
    |---|---|---|---|
    | scene_01 A004 | 19.4 (955) | 16.2 (2,745) | too few points (2) |
    | scene_01 O001 | 3.0 (455) | 3.5 (3,792) | too few (14) |
    | scene_02 A005 | 3.3 (253) | 3.6 (3,175) | too few (11) |
    | scene_02 A007 | 3.4 (417) | 2.6 (1,117) | 17.8 (146) |
    | scene_03 A004 | 3.5 (2,114) | 2.5 (3,546) | too few (8) |
    | scene_03 A007 | 1.3 (2,307) | 2.7 (5,900) | too few (26) |
    | scene_04 A004 | 10.2 (1,305) | 1.7 (2,898) | too few (29) |
    | scene_04 A005 | 3.2 (1,097) | 1.2 (3,810) | too few (5) |

    - **Still a miss by the rule, but close on most:** with HaWoR's path, 4 of the 7 non-tuning sequences are within 3 degrees, two are at 3.5 and 3.6, and one fails outright (16.2).
    - **scene_01 A004 fails with every method** (16 to 19 degrees here, 17.8 with SLAM depth). Not explained: in the frames the table looks level and the floor is visible beside it. The trackable texture in that clip is mostly a chopping board and a placemat on top of the cloth, so the fitted plane may be one of those; not checked. Nothing in the method detects a bad plane yet.
    - **MINT's camera path cannot triangulate.** Almost no track agrees with it to 1.5 px. Its path was estimated with its own, wrong, focal length, so it is not consistent with the real image motion. A candidate's camera has to pass this before anything multi-view can be built on it.
    - **HaWoR's path triangulates more points than the ground-truth path does** (for example 3,792 against 455). So the dataset's camera poses fit the images less tightly than HaWoR's SLAM, which fits with the few-pixel offset seen in stage 6. It also means the "ground-truth path" column is not a clean test of the up axis.
  - **Built anyway:** `pipeline/regravity_clip.py` moves a whole clip rigidly into the fitted frame (up = +z, plane at z = 0) and names it `gravity_plane`, a new world-frame name that the validator still reports as not the spec's `gravity_floor`. Every hand and camera metric is unchanged to the last digit after the move, and the hands re-check against MANO to 0.0000 mm [bench].
  - **What would fix it (Proposed, not built):** fit the plane to dense multi-view depth (more keyframes, or a camera candidate that saves per-frame depth), and mask hands and objects out of the fit. An IMU, where the capture device has one, settles gravity outright.
- **Check:** camera trajectory error on ARCTIC, whose egocentric camera carries mocap markers [src: research/occlusion-datasets.md]. OakInk2 and TACO also record an egocentric camera beside mocap; whether OakInk2 ships its camera pose is not confirmed. HOT3D later (see stage E).
- **Risk:** egocentric video is mostly hands and moving objects close to the lens. SLAM needs static background. Hands and held objects must be masked out before SLAM. DROID-SLAM has no mask input. HaWoR masks hands only, from its own camera-frame MANO fit. ViPE masks the classes it is prompted with [src: candidates doc, read 30 Nov 2026]. **Proposed:** a mask step (0b) that needs no camera pose runs before stage 1. Only the 3D parts of stages 2 and 4 need the camera, so this is not circular. See "Why masks come before SLAM" in [xray-rebuild-pipeline.md](xray-rebuild-pipeline.md).

#### Camera-path candidates, small sweep: protocol (Proposed, 4 Dec 2026). Written before any candidate's number

**Why.** HaWoR's built-in SLAM is the only camera path tried. It meets spec row 1.1's bar (path error under 30 mm after a rigid fit, scale within 0.8 to 1.2) on 18 of 23 OakInk2 sequences and 4 of 15 on ARCTIC. The user's instruction (4 Dec): a very small sweep over the candidates first, then the full set on the winner only.

**Sequences, fixed before any candidate ran.** OakInk2 `scene_01__A004_69606b9b` (every gravity method failed there) and `scene_04__A005_a669eecc` (it worked); ARCTIC `s08__box_use_02` (HaWoR's scale farthest from 1, at 0.105) and `s02__notebook_use_01` (nearest, 1.07).

**Candidates [src: each repo's README, read 4 Dec 2026 through a summarising fetch; exact wording to be checked where it matters].**

| Candidate | Licence | Known focal length | Metric scale | Install |
|---|---|---|---|---|
| HaWoR's SLAM (DROID-SLAM with Metric3D for scale) | as HaWoR | passed in | from Metric3D | done |
| ViPE (`nvidia-vipe` on PyPI) | Code Apache-2.0; some weights non-commercial | no documented flag; it estimates intrinsics | "near-metric", from its depth model (MoGe-2 by default) | pip, with extensions compiled against CUDA 12.8 |
| DROID-SLAM | BSD-3-Clause | `--calib` file | not claimed | compiles lietorch, pytorch_scatter and its backends |
| VGGT | Code commercial-friendly, original checkpoint non-commercial | predicted, not an input | not stated | pip only; whether the checkpoint is gated is not clear from the README |
| MegaSaM | Apache-2.0 | only an option to optimise focal | not stated | pinned to CUDA 11.8 and PyTorch 2.0.1, weights from Google Drive |

None documents a way to pass masks for moving things. DROID-SLAM alone is HaWoR's SLAM without its scale step, so it is run only if time allows. A candidate that cannot be made to run in half a day is dropped and recorded as such.

**Input to each:** the video (or its frames) and, where the candidate takes it, the focal length. Nothing else.

**Scored** with `pipeline/eval_camera.py` on the same four sequences: path error after a rigid fit, path error after a fit with scale, the fitted scale, relative rotation error, share of frames with a pose; seconds per 1,000 frames; gravity from the feature-track plane on that path only for the winner.

**HaWoR's row on these four** [bench]: rigid error 25, 4, 249 and 8 mm; scale 0.90, 0.94, 0.105 and 1.07. Bar met on 3 of 4; the miss is `s08__box_use_02`.

**Winner.** Meets the bar on the most of the four; ties go to the lower error after the fit with scale. Four sequences cannot separate close candidates, so two within noise both go to the full set.

#### Camera-path candidates, small sweep: results (4 Dec 2026)

All **[bench]**, `pipeline/eval_camera.py`, the four sequences fixed in the protocol. Path error in mm (RMS) after a rigid fit / after a fit with scale; then the fitted scale (1.0 is the right size).

| Sequence | HaWoR's SLAM | ViPE 1.2.0 (default pipeline) | VGGT (120 frames, rest interpolated) |
|---|---|---|---|
| OakInk2 `scene_01__A004` | 25 / 25, 0.90 | 20 / 7, 0.75 | 17 / 17, no metric scale |
| OakInk2 `scene_04__A005` | 4 / 2.5, 0.94 | 55 / 23, 0.45 | 54 / 7, none |
| ARCTIC `s08__box_use_02` | 249 / 40, 0.105 | 74 / 27, 0.38 | 50 / 35, none |
| ARCTIC `s02__notebook_use_01` | 8 / 7, 1.07 | 15 / 15, 0.89 | 29 / 23, none |
| Bar met (rigid under 30 mm and scale 0.8 to 1.2) | 3 of 4 | 1 of 4 | 0 of 4 (it has no scale to meet it with) |
| Focal length | given | its own: 604, 605 (true 606); 1,086, 785 (true 723) | its own: 702, 708; 861, 951 |
| Seconds per clip | (not timed here) | 149 to 360 | 13 to 19 |

1. **HaWoR's SLAM wins the small sweep**, 3 of 4 against 1 of 4. By the protocol it is the one that goes to the full set, and that run already exists (18 of 23 on OakInk2, 4 of 15 on ARCTIC), so no new full sweep is needed and nothing downstream has to be rerun.
2. **Neither alternative fixes ARCTIC.** On the sequence where HaWoR's scale is 0.105, ViPE's is 0.38 and its focal length is 50% too long. All three get the path's shape roughly right there (27 to 40 mm after a fit with scale); what fails is the size, which comes from a depth model looking at a frame filled by a held object and two arms.
3. **ViPE's scale is worse than HaWoR's on OakInk2 too** (0.75 and 0.45 against 0.90 and 0.94), although it found the focal length within 2 px there. It was run as shipped: its command line takes no focal length. Passing the true focal through its configuration was not tried.
4. **VGGT is fast and scale-free.** Its path shape is the best of the three on one sequence and worst on another. It could only serve with scale from somewhere else, and its focal lengths are 16 to 31% off.
5. **Not run:** MegaSaM and DROID-SLAM. DROID-SLAM is the engine inside HaWoR's SLAM, so it would differ only by lacking the scale step. MegaSaM's install is pinned to CUDA 11.8 and PyTorch 2.0.1 and was not attempted; it stays a candidate.

**Where this leaves stage 1 (Proposed).** Keep HaWoR's SLAM. The open problem is scale when hands and a held object fill the frame, and a different SLAM does not solve it. The two things that could: masking hands, forearms and held objects before SLAM (spec row 0b.3), and a scale cross-check from something of known size (row 1.4: the hand, or the object's mesh once stage 4 has it).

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

#### Catching gross hand failures: protocol (Proposed, 4 Dec 2026). Written before any number from it

**Why.** The grasp lock's remaining error (118 mm on OakInk2 after the slide) is the hand's position at the last seen frame, and 4 of 294 departures carry half of it. Looking at those: in one sequence HaWoR reports the right hand for 1 to 4 frames at a time, 0.58 m out, while the true hand is outside the image; in another its reported hand recedes 50 mm per frame to 0.88 m while the true hand is still at 0.25 m and outside the image. These are detections of something that is not that hand. A test that drops them would help stage 5 (the lock would start from the last good frame) and stage 6 (which trusts every observed frame).

**Tests, none of which reads ground truth.** Values fixed here, before any number; a sweep around each is reported beside them.
1. **Flicker:** the detection belongs to a run of fewer than 5 consecutive detected frames for that hand.
2. **Reach:** the wrist is more than 0.80 m from the head camera. [est: shoulder to wrist is about 0.55 to 0.65 m for an adult, and the camera sits about 0.2 m from the shoulder.]
3. **Speed:** the wrist moves more than 1.5 m/s in the camera frame against the neighbouring detected frame in its run.

A frame is distrusted if any test fires.

**Scored on** every hand-frame HaWoR reports as observed (`hand_source`), OakInk2 (23 sequences) and ARCTIC (12), `pipeline/analysis/hand_gross.py`:
- How common gross failures are: share of observed frames with wrist error over 150 mm, the share of summed error they carry, and the share where no true hand joint is inside the image.
- For each test and for any of them: share of frames flagged, the share of flagged frames that are gross (precision), the share of gross frames flagged (recall), and the mean wrist error on observed frames before and after dropping flagged frames.
- The lock: the "from last trusted frame" rows of `holding_signal.py`, where a departure starts from the last trusted frame within 60 frames and is carried with the object from there. True decision, slid hand, same unseen frames as before: 118 mm on OakInk2 and 113 on ARCTIC are the rows to beat.

**What would count.** Worth adopting if it flags under 5% of observed frames and takes the lock's true-decision row down with an interval (over sequences) that excludes zero on OakInk2. It is tuned on nothing, so both datasets are tests; if the sweep shows the result hangs on one threshold value, say so.

#### Catching gross hand failures: results (4 Dec 2026)

All **[bench]**, `pipeline/analysis/hand_gross.py` and `holding_signal.py` (the "from last trusted frame" rows), HaWoR's hand after stage 6 (`clip_hawor_s6`).

| | OakInk2 (24 sequences, 23,904 observed hand-frames) | ARCTIC (15 sequences, 16,357) |
|---|---|---|
| Wrist error, mean (median) | 106 (77) mm | 62 (48) mm |
| Frames over 150 mm | 12.1%, carrying 40% of the summed error | 4.3%, carrying 17% |
| Of those, no true hand joint inside the image | 10% | 6% |
| Flicker (run under 5 frames): flagged / of flagged, over 150 mm / of over-150, flagged | 3.9% / 49% / 16% | 2.0% / 30% / 14% |
| Reach (over 0.80 m) | 2.0% / 78% / 13% | 6.4% / 42% / 62% |
| Speed (over 1.5 m/s) | 0.3% / 87% / 2% | 5.8% / 32% / 42% |
| Any test | 5.0% / 52% / 21% | 12.2% / 30% / 83% |
| Mean wrist error on the frames kept | 84 (from 106) | 52 (from 62) |
| Lock, true decision, slid hand, frames after a true hold | 118 | 113 |
| The same from the last trusted frame (the slid start where none is trusted) | 90 | 110 |
| Difference, 95% interval over sequences | -28 (-77 to +1) | -3 (-5 to +0.3) |

What this says:

1. **The bar is not met.** The protocol asked for under 5% of frames flagged and a lock gain whose interval excludes zero on OakInk2. It flags 4.99% there and the interval reaches +1 mm; on ARCTIC it flags 12% and changes nothing. Not adopted as a default.
2. **The gross failures are mostly not false detections.** Only 10% of the frames over 150 mm are frames where the true hand is outside the image. The rest are a real hand placed at the wrong distance. The two sequences that prompted the test were the exception, and they carry 97% of the 28 mm (61% and 36%); 5 of the other sequences got slightly worse.
3. **The thresholds do not carry across datasets.** A 0.80 m reach limit flags 2% on OakInk2 (78% of them gross) and 6% on ARCTIC (42% gross); at 0.90 m it is nearly all gross on both (100% and 98.5%) but catches little (12% and 18% of the gross frames). The speed limit behaves the same way. A reach limit of 0.90 m is the one piece that is safe to keep: it never flags a good frame here.
4. **So the cheaper route does not replace the depth work.** On OakInk2 the median wrist error is 77 mm and most of it is along the viewing ray (stage 5's split). Fixing a few detections moves the mean by a fifth on the frames kept; fixing the distance is what would move the rest.

**Where this leaves stages 2 and 6 (Proposed).** Keep `trusted()` available (stage 6 can down-weight flagged frames) with reach at 0.90 m, but the next work is the hand's distance along the ray: a depth term at the hand from a real sensor (DexYCB has one), or the hand's scale tied to the object it holds when stage 4's pose is good.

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

#### First body candidate run: OmniEgoCap on OakInk2 (Proposed, 2 Dec 2026). Protocol written before the pooled numbers

- **Why OakInk2:** its annotation carries a full SMPL-X body fit (`raw_smplx`) beside the hands, so elbows and shoulders can be scored on the clips already in use. This was not known when the Check line above was written. The body fit's wrists sit 4 to 16 mm from the hand ground truth's wrists on all 24 sequences [bench].
- **Candidate:** OmniEgoCap at commit fdcbd4a, its released checkpoint (CC BY-NC 4.0), defaults (optimisation on, guidance 30, seed 42). Image: `box/components/omniegocap/`. About 30 s per 1,000-frame clip on the A100 [bench].
- **Inputs, three conditions** (`pipeline/body_inputs.py`):
  - **oracle:** ground-truth camera path, the body fit's own wrist joints on frames where the hand is in view, this recording's own camera-to-head transform, floor from the body's feet. The ceiling.
  - **oracle, shared calibration:** the same with the camera-to-head transform measured on one other recording (`scene_03__A004`). The headset is re-seated between recordings: the transform moves 2 to 16 degrees and 11 to 43 mm between them, and 1 to 6 degrees within one [bench].
  - **ours:** HaWoR's camera path and wrists after stage 6 (rotation = MANO global orient, position = wrist joint, given only on frames estimated from the image), gravity from `gravity_tracks.py`, the shared calibration. **The floor height is still taken from ground truth**, because a tabletop clip does not show the floor; so this condition is not yet fully ours.
- **Score** (`pipeline/eval_body.py`): error in the camera frame, no alignment, for head, shoulders, elbows and wrists; elbows and wrists split by whether that wrist was given on that frame.
- **Baseline, "fixed pose":** every joint frozen at its median camera-frame position from `scene_03__A004`. That sequence is left out of every reported row, since the baseline and the shared calibration both come from it.
- **What counts as useful (chosen here):**
  1. Elbows: mean error at least 20% below the fixed pose, in the "ours" condition.
  2. Wrists on frames where the wrist was NOT given: mean error below the best trivial fill from stage 5 on the same frames (wrist joint, camera frame).
- **Results on the 23 sequences other than the reference one** [bench]. Mean error in mm, camera frame, no alignment (median in brackets):

  | | Oracle inputs | Oracle, shared calibration | Ours (HaWoR + stage 6, floor from ground truth) | Fixed pose |
  |---|---|---|---|---|
  | Head | 8 | 26 | 26 | 26 |
  | Shoulders | 66 | 72 | 83 | 112 |
  | Elbows, all frames | 128 (105) | 132 (110) | 140 (105) | 215 (199) |
  | Elbows, wrist given | 83 | 89 | 90 | |
  | Elbows, wrist not given | 207 | 208 | 222 | 285 to 297 |
  | Wrists, wrist given | 21 | 20 | 98 | |
  | Wrists, wrist not given | 313 (266) | 292 (245) | 363 (312) | 442 to 458 |

  Unseen wrists against the stage 5 trivial fills, same 13,230 hand-frames, our inputs: body candidate 363 (312); blend from last seen to next seen 515 (374); last seen hand frozen in the world 585 (430).
- **Against the two rules:**
  1. **Elbows: passed.** 140 mm against 215 mm, 35% below the fixed pose (bar: 20%).
  2. **Unseen wrists: passed as written, but the rule was too easy.** Below both trivial fills on mean and median. On the first 7 sequences alone the blend had the better median (174 against 270 mm); that did not hold on 23.
  3. **A fairer baseline, added afterwards, beats the candidate.** "Resting pose": per side, the median true position in the camera frame over the not-given frames of every OTHER recording. It scores **270 mm on unseen wrists and 145 mm on their elbows**, against the candidate's 363 and 222 mm with our inputs, and 313 and 207 mm with perfect inputs [bench]. So for an arm that has left view, the candidate is worse than assuming the arm hangs where arms usually hang in this dataset.
- **What it shows:**
  - **Our inputs cost little for elbows** (140 against 128 mm). The body model is the limit there, not HaWoR's camera path or wrists.
  - **One camera-to-head calibration for every recording is enough** (elbows 132 against 128 mm), even though the headset shifts 2 to 16 degrees between recordings.
  - **For unseen arms the body candidate is not the answer here.** It beats every fill that starts from the last seen hand, and loses to a constant resting position. The resting position is learned from the same dataset (people standing at a table), so it is an in-domain prior and the candidate is zero-shot; on other footage the constant would be different and probably worse. But it sets the bar: a fill has to beat 270 mm on these frames.
  - **The last seen hand tells you little once it leaves view**: both hand-only fills (515 and 585 mm) are worse than even the table-pose constant (442).
  - **"Wrist given" at 98 mm is HaWoR's depth error passing straight through**: the candidate keeps the wrists it is given.
- **Seeds:** the candidate samples from a diffusion model, so the "ours" condition was run with three seeds (42, 1, 2). Elbows 140, 138, 139 mm; unseen wrists 363, 364, 366 mm [bench]. The conclusions do not hinge on one sample.
- **The same run on ARCTIC (2 Dec, nothing re-tuned)** [bench]. Reference sequence for the fixed pose and the shared calibration: `s01__box_grab_01`, left out. Mean mm, camera frame:

  | | Oracle inputs, 14 sequences | Oracle, shared calibration | Ours, 11 sequences | Fixed pose | Resting pose |
  |---|---|---|---|---|---|
  | Elbows, all frames | 66 | 64 | 113 | 136 | |
  | Elbows, wrist given | 49 | 44 | 77 | | |
  | Elbows, wrist not given | 145 | 156 | 212 | 247 to 301 | 191 to 214 |
  | Wrists, wrist not given | 276 | 309 | 394 | 415 to 511 | 354 to 371 |

  Unseen wrists with our inputs, same 4,478 hand-frames: body candidate 394; blend 355; frozen hand 358; resting constant 371.
  - **With perfect inputs the candidate is good here, and beats the resting constant** (unseen wrists 276 against 354; elbows 66 against 136 for a fixed pose). On OakInk2 it lost to the resting constant even with perfect inputs. So that OakInk2 result does not generalise: whether a learned body beats a constant depends on how repetitive the dataset's resting posture is.
  - **With our inputs it falls apart:** elbows 113 mm, only 17% below the fixed pose, which **fails rule 1's 20% bar**; unseen wrists are worse than every alternative. Three of the 14 sequences could not be run at all because the gravity fit produced no plane.
  - **How much of that is gravity: about half.** A fourth condition feeds HaWoR's path and wrists with the TRUE up direction. On the same 11 sequences, elbows: oracle 69, HaWoR with true up 93, ours 113. Unseen wrists: 283, 336, 394. With true up the candidate passes rule 1 again (93 against 136, 32% below the fixed pose) and beats the resting constant (336 against 371) and both trivial fills (355 and 358) on unseen wrists.
  - **The other half is HaWoR's path and wrists** (93 against 69 mm).
  - **So the stage 3 verdict so far:** the candidate works when its head path and gravity are right. On footage like ARCTIC, an IMU for gravity would recover half the loss with no new model; the camera path is the rest.
- **Limits:** floor height from ground truth in every condition; everyone in OakInk2 stands at a table, so walking, sitting and reaching far are untested; the fixed-pose baseline and the calibration come from one recording; the candidate is fed frames as an even 30 fps although OakInk2's video frames are unevenly spaced.
- **Known weakness of the ground truth:** the body fit's wrist ROTATION differs from HaWoR's hand rotation by a steady 20 to 24 degrees per recording and hand, about a different axis each time, with only 5 to 7 degrees left once that constant is removed [bench, two sequences]. The hands were fitted separately from the body, so the body fit's wrist twist is probably the loose one [est]. Positions are scored, not rotations.
- **Risk:** EgoAllo expects Aria-quality SLAM, and only loads Aria files as released. Our trajectories will be noisier and may have wrong scale. The legs are a guess from head motion and should be treated that way.

### Stage 4: objects and scene

- **In:** video, camera, depth, hand masks. **Out:** per handled object: mask track, mesh at metric size, 6D pose per frame. Plus support surfaces.
- **Build:**
  1. Find which objects are handled: objects whose mask moves while a hand is near.
  2. Track masks with SAM 2 or 3.
  3. Mesh from the clearest unoccluded frame with SAM 3D Objects. It outputs a relative `scale`, not metres, so we scale the mesh ourselves by matching its rendered depth to stage 1's metric depth inside the mask. Also test whether passing our own pointmap fixes scale [src: candidates doc, read 30 Nov 2026].
  4. 6D pose per frame with FoundationPose from that mesh. It needs depth on every frame, with no RGB-only path in its code, so the plan was to run it on stage 1's estimated metric depth. **Measured 2 Dec 2026: that does not work** (159 mm median object error on OakInk2 against 5 mm with true depth; see "First object-pose run: results" below), so where the depth comes from is open again. Mesh and depth units must match. Its pose is object-in-camera, so multiply by the stage 1 camera pose [src: candidates doc, read 30 Nov 2026].
  5. Support surfaces by plane fitting on the depth.
  6. Simplify each mesh into convex pieces for simulation; assign mass from volume and a default density.
- **Check:** object pose error on ARCTIC, OakInk2 and DexYCB, which have ground-truth object poses and meshes. Run once with ground-truth meshes and once with reconstructed ones, to separate pose error from mesh error.
- **Risk:** this is the weakest link for deliverable B. A mesh that is 10% too large or a pose that is a centimetre off still looks right in an overlay, and makes a simulated grasp fail. Articulated objects (drawers, scissors, lids), deformables (cloth, food) and liquids are not covered by rigid 6D pose at all. FoundationPose was built for sensor depth. Running it on estimated depth means depth error goes straight into the pose. SAM 3 and SAM 3D Objects are under the SAM License, not Apache like SAM 2.

#### First object-pose run: known meshes (Proposed, 2 Dec 2026). Protocol written before the pooled numbers

This tests step 4 of the build alone: given the true mesh, how well is the object's pose recovered from the head camera? Mask tracking (step 2) and mesh reconstruction (step 3) are not built, so the true mask is used where a mask is needed. Every number here is therefore an upper bound on a real run.

What had been seen before this was written: the first 300 frames of the tuning sequence `scene_03__A004_da60be61` under three conditions. Nothing was tuned on them; the thresholds below were set before that run.

- **Candidate:** FoundationPose (commit a1b694b), model-based: `register` once, then `track_one` per frame. Licence: NVIDIA Source Code License, research or evaluation only [src: LICENSE].
- **Conditions, by where depth comes from:**
  - **True depth.** The true objects and hands drawn into a depth image. This checks the adapter (mesh units, camera, pose convention). It has to come out at a few mm before the other rows mean anything.
  - **Metric3D depth.** The same per-frame depth estimate stage 1 uses.
  - **No depth.** FoundationPose has no RGB-only path [src: `estimater.py`]. RGBTrack (commit 23e43f8), a fork, adds one: guess a depth, register with an all-zero depth image, and bisect the guess until the drawn outline has the mask's area; then track with a zero depth image [src: `tools.py` `binary_search_depth`, `run_demo_without_depth.py`]. We copied that scheme onto the stock FoundationPose networks. It is our copy, not RGBTrack's code, and RGBTrack's mask tracker and Kalman filter are left out.
- **What comes from the ground truth** (the same in every condition):
  - The mask on the frame where an object is registered: the object at its true pose, minus any true object or hand in front. Hands are drawn as 9 mm tubes along the true joints.
  - When to register: the first frame with at least 300 visible pixels and at least 60% of the outline unoccluded.
  - The pose is never initialised from the true pose.
- **Added after the first ARCTIC run:** no registration on a frame whose mean pixel value is under 40. See the ARCTIC results.
- **Two policies, reported separately:**
  - **Once:** register one time, track to the end.
  - **Re-register:** register again each time the object comes back after 15 frames with fewer than 50 visible pixels. The number of registrations is reported, because each one uses a true mask.
- **Objects:** every object in the annotation. Results are split into moving (true world position ranges over more than 3 cm) and static.
- **ARCTIC:** its objects are hinged, so a rigid pose applies to each half. The textured mesh is split into bottom and top by the dataset's own part labels and each half is posed and scored as its own object [src: ARCTIC `common/object_tensors.py`].
- **Scored frames:** object truly in view (at least 300 visible pixels) and a pose reported. In the camera frame.
- **Metrics:** origin distance (mm), signed depth error dz, rotation angle, ADD, and ADD-S (nearest-point distance, the one to read for symmetric objects such as pens). Also the share of frames with ADD-S under 10% of the object's size, and with origin error under 20 mm.
- **The bar:** the grasp lock with true object poses was 28 mm. An object pose much worse than about 2 cm cannot support it.
- **Not tested:** masks from a segmenter, reconstructed meshes, objects not in the annotation, sequences other than these 24 and 15.

#### First object-pose run: results (2 Dec 2026, evening)

Scripts: `box/components/foundationpose/run_pose.py`, `pipeline/eval_obj_pose.py`. All numbers [bench].

**OakInk2, 24 sequences, 84 objects (80 ever in view), 58,765 scored object-frames.** Errors in mm, mean (median). The means are pulled by a few objects that are lost outright, so read the medians and the last two columns.

| Depth | Policy | Origin error | ADD-S | ADD-S under 10% of size | Origin under 20 mm | Objects with median under 20 mm |
|---|---|---|---|---|---|---|
| True | Once | 321 (5) | 307 (5) | 72% | 69% | 53 of 80 |
| True | Re-register | 110 (5) | 99 (4) | 77% | 73% | 56 of 80 |
| Metric3D | Once | 250 (163) | 212 (114) | 15% | 7% | 4 of 80 |
| Metric3D | Re-register | 279 (159) | 242 (109) | 15% | 7% | 4 of 80 |
| None | Once | 1,091 (206) | 1,058 (159) | 29% | 24% | not computed |
| None | Re-register | 797 (178) | 765 (137) | 29% | 24% | 18 of 80 |

Moving against static objects, re-register policy, origin error median and share under 20 mm:

| Depth | Moving (43 objects) | Static (41 objects) |
|---|---|---|
| True | 6 mm, 69% | 5 mm, 77% |
| Metric3D | 167 mm, 5% | 149 mm, 9% |
| None | 235 mm, 16% | 98 mm, 33% |

What the numbers say:

- **The adapter is right.** With true depth the median is 5 mm and the along-ray error is 0 mm median. Mesh units, camera and pose convention are correct.
- **With true depth it still fails on about a quarter of the objects.** 24 of 80 have a median error over 20 mm. Much of this is already there at registration: 37% of the 118 registrations start more than 20 mm out, and the pooled error 10, 60 and 240 frames later is no worse (medians 5, 6, 5 mm; these are not the same objects at each delay, so this does not rule out drift). At least one traced object did drift while still in view (23 mm at registration, 338 mm 150 frames later). Small objects are worst: 8 of the 14 objects under 100 mm across fail, against 1 of the 22 over 200 mm.
- **"Register once" runs away.** When an object leaves view the tracker's estimate keeps moving at a steady rate and ends metres behind the camera. It never comes back. This is the whole gap between the two true-depth rows (22 objects over 200 mm mean error, against 7). A pose behind the camera can be caught without ground truth, so a real pipeline needs a "lost" test and a way to register again.
- **Metric3D depth does not work as the depth input, and the fault is in the depth.** Median error 159 mm, and 4 of 80 objects under 20 mm. Objects are placed 18% too far over all scored frames (median distance ratio 1.18; along-ray error +89 mm median). Checked at the source: on the 79 unoccluded registration frames, Metric3D's depth at the object's own pixels is 23% too far (median ratio 1.23, 10th to 90th percentile 0.97 to 1.42; +111 mm median), the pose comes out 22% too far on the same frames, and the two ratios correlate at 0.94. Depth and pose files have the same frame counts, so it is not a frame offset. The pose follows the depth it is given. The error sideways is also large (36 mm median). A depth that is only too far cannot cause that, since it slides the object along its own line of sight; it was not traced further. A wrong rotation of a long object moves its origin sideways, which is the likely cause [est]. This matches the stage 6 reading that Metric3D's depth at the hand is off by an amount that changes from clip to clip.
- **No depth is not better overall, but is better for large objects.** Median 178 mm. Objects over 200 mm across have a 42 mm median and 7 of 22 are under 20 mm; under 200 mm, 11 of 58. The area-matching trick finds distance without bias (ratio 1.05) but with a large spread (131 mm median along the ray).
- **Rotation is poor on these meshes in every condition.** With true depth, 28 of 80 objects have a median rotation error over 30 degrees while ADD-S stays under 10 mm: the shape sits in the right place, turned. The set has many pens, caps and bottles, which are symmetric or nearly so, and the scans are about 1,000 vertices with vertex colour only. The objects were not sorted into "truly symmetric" and "wrong", so this is not evidence either way about textured asymmetric objects.

**The grasp lock, rerun with estimated object poses** (`pipeline/analysis/grasp_lock_oracle.py <pose file>`; contact and the last-seen hand still true; 1,754 hidden hand-frames):

| Object poses from | Error, mm, mean (median) |
|---|---|
| Ground truth | 28 (4) |
| FoundationPose, true depth, re-register | 89 (19) |
| FoundationPose, true depth, once | 99 (33) |
| FoundationPose, Metric3D depth, re-register | 155 (57) |
| FoundationPose, no depth, re-register | 597 (103) |
| Body candidate, for scale | 195 (161) |
| Resting pose, for scale | 246 (272) |

- With true depth the lock is still well ahead of the body candidate and the resting pose, but it is 3 times worse than with true poses. The lost objects set the mean.
- With Metric3D depth the median (57 mm) still beats the body candidate (161 mm), because the lock needs the object's motion, not its position, and a steady bias cancels. The mean does not hold up.
- With no depth the median (103 mm) is still under the body candidate's (161 mm), but the mean (597 mm) is three times the body candidate's (195 mm): when it is wrong it is wrong by metres.
- All rows are on the same 1,754 frames: every condition reported a pose for the object at both the last-seen and the hidden frame.

**ARCTIC, 15 sequences, 30 parts (each object's bottom and top), 20,662 scored part-frames (3 Dec 2026).** ARCTIC's part origins sit far from the part, so a half-turn of a symmetric box moves the origin by 20 to 30 cm while the shape stays put. The column to read is the centre error (distance between the estimated and true centre of the part's surface points, added to `eval_obj_pose.py` for this), with ADD-S. On OakInk2 the centre error and the origin error agree (5 mm median both, true depth).

| Depth | Policy | Centre error, median | ADD-S, median | Rotation, median | Centre under 20 mm | Parts with median centre error under 20 mm |
|---|---|---|---|---|---|---|
| True | Once | 5 | 5 | 2 | 67% | 20 of 30 |
| True | Re-register | 5 | 5 | 2 | 66% | 19 of 30 |
| Metric3D | Once | 202 | 145 | 120 | 3% | 0 of 30 |
| Metric3D | Re-register | 194 | 140 | 127 | 3% | 0 of 30 |
| None | Once | 434 | 369 | 116 | 11% | 1 of 30 |
| None | Re-register | 296 | 233 | 123 | 10% | 1 of 30 |

- **Same conclusion as OakInk2.** True depth works (5 mm, 2 degrees). Metric3D depth and no depth do not: one part in 30 at best.
- **Rotation is good here with true depth** (17 of 30 parts under 10 degrees median, 2 degrees pooled), which OakInk2's low-detail, mostly symmetric scans could not show. So the pose network does recover rotation on textured objects when the depth is right.
- **What still fails with true depth** (re-register run, 11 parts): 6 are the bottom of a box, a laptop or a mixer, turned 154 to 180 degrees. Five of those six are in "grab" sequences, where the object stays closed and the bottom is mostly hidden under the top. The flip phone fails on both halves (123 mm across, held in the hand). The other three are a notebook top, a microwave door and a waffle iron bottom.
- 28 of the 30 parts count as moving, so there is no moving against static split here.
- The grasp lock was not rerun on ARCTIC (the analysis script reads OakInk2 only).

**This table is the third ARCTIC run. The first two were wrong, and both errors were ours:**

1. **Dark first frame.** 14 of the 15 videos open on a near-black frame (mean pixel value 20, against 100 to 140 after frame 10), and 19 of the 30 parts were registered on it. Fixed with a rule that uses no ground truth: no registration on a frame with mean pixel value under 40. OakInk2's first frames are 99 to 120, so its runs did not meet this rule there.
2. **The wrong half swung.** The ground-truth script read `parts.json` as "1 = top". ARCTIC's code adds 1 to those values and then takes 1 as the top, so the entries that turn are the zeros [src: `common/object_tensors.py`]. With the labels swapped, a box or a notebook still looked right when drawn over the image, and the true-depth run could not catch it, because its depth was drawn from the same wrong poses. A microwave gave it away: its body swung and its door stayed. With the wrong labels true depth got 14 of 30 parts; with the right ones, 20.

How it was found: the true-depth row missed its bar ("a few mm before the other rows mean anything"), and the halves were then drawn over frames with the hinge open, first as points and then as textured renders through FoundationPose's own renderer. After the fix, a microwave, a flip phone, a notebook and a capsule machine all line up, texture included. The notebook's mesh has its cover where the camera sees open pages: it was scanned closed.

**Where this leaves stage 4 (Proposed):**

1. Head-camera video alone does not give object poses good enough for the grasp lock with this candidate. The missing piece is depth at the object, not the pose network.
2. The cheapest next tests, in order: (a) a depth that is right at the object: a depth sensor on the head rig (stage 0 is still open, so this is a capture decision), or Metric3D rescaled per clip against something metric such as the hand's known size. The true-depth row here is drawn from the meshes with no noise or holes, so it is the best a sensor could do, not a forecast of one; (b) MegaPose, which was built for RGB and does not lean on depth; (c) a "lost" test and automatic re-registration from a segmenter's mask, which every option needs. Real sensor depth has since been run on DexYCB: see "Object pose with real sensor depth" below, whose closing list replaces this item.
3. Rotation is fine on ARCTIC's textured objects with true depth and poor on OakInk2's scans, so mesh quality matters as much as the pose network. Hinged objects seen closed need one pose plus a hinge angle, not two rigid halves of which one is hidden.

#### Object pose with real sensor depth: DexYCB (3 Dec 2026)

**The question.** The true-depth rows above use depth drawn from the meshes, with no noise and no holes. Does depth from a real sensor do as well? DexYCB records one: eight RealSense D415 cameras at 640 by 480, with the depth image aligned to the colour image [src: DexYCB paper, section 2.1].

**What was run.** Same candidate and protocol as above (FoundationPose, true meshes, the true mask on the frame an object is registered), one registration per object and no re-registration, because the clips are about 72 frames from a fixed camera. The subset was fixed before any result: subjects 03 and 04, the 20 s0-test sequences of each, all 8 cameras, so 320 videos, 1,210 object tracks with scored frames, 84,928 scored object-frames [bench]. Four depth conditions on the same videos: true (drawn from the meshes), sensor (the recorded depth image, untouched), Metric3D, none. Scripts: `box/datasets/dexycb/{fetch_depth.sh, make_obj_gt.py, draw_obj_gt.py, run_depth.sh, run_objpose.sh}`, breakdowns from `pipeline/analysis/dexycb_objpose_stats.py`.

**Checks before the run.** The meshes drawn at the true poses sit on the objects in the images, with their textures (three videos looked at). The sensor depth at the objects' true pixels is 1.005 times the drawn depth (median; 5th to 95th percentile 0.988 to 1.018), with 4.1% of those pixels holding no depth [bench]. So the units are right, and the sensor and the labels agree to about 1 to 2% at this range (0.5 to 1 m). That is agreement, not sensor accuracy: the labels were fitted to this same depth (see the limits below).

**Results** [bench]. Centre error is the distance between the estimated and true centre of the object.

| Depth given | Centre error, median | Frames under 20 mm | Tracks with median under 20 mm | of the 320 grasped objects | of the 890 left on the table |
|---|---|---|---|---|---|
| True (drawn) | 4 mm | 94% | 1,131 of 1,210 | 269 | 862 |
| Sensor (D415) | 9 mm | 88% | 1,062 of 1,210 | 224 | 838 |
| Metric3D | 98 mm | 10% | 38 of 1,210 | 10 | 28 |
| None | 26 mm | 42% | 484 of 1,210 | 76 | 408 |

The grasped object, split at the frame it has moved 2 cm from where it started:

| Depth given | Before it is lifted: median (frames under 20 mm) | After: median (frames under 20 mm) | Tracks good before the lift that are bad over the last 10 frames |
|---|---|---|---|
| True (drawn) | 3 mm (98%) | 8 mm (69%) | 108 of 297 |
| Sensor (D415) | 9 mm (96%) | 33 mm (41%) | 169 of 289 |
| Metric3D | 82 mm (12%) | 285 mm (5%) | 19 of 19 |
| None | 24 mm (43%) | 164 mm (14%) | 104 of 131 |

**What this says.**

1. **Sensor depth fixes the depth problem for objects that are sitting still.** 838 of 890 table objects are within 20 mm, against 862 with perfect depth and 28 with Metric3D depth. Real sensor depth costs about 5 mm of median error against drawn depth.
2. **The object in the hand is where it fails, and that is the object the grasp lock needs.** Once the hand lifts the object, sensor-depth tracking holds 41% of frames within 20 mm; over half of the tracks that started well have lost the object by the end of the clip (169 of 289). These are real losses, not near misses: over the last 10 frames 144 of the 289 are more than 100 mm off, 6 are 50 to 100 mm and 19 are 20 to 50 mm. In the one video looked at, the estimate stays on the table while the hand carries the object away. Perfect depth loses fewer but still loses 108 of 297 (89 by more than 100 mm), so part of this is the tracker under a hand, not the sensor. The sensor depth at the object does not change when it is lifted (1.008 times the drawn depth before and after), so the labels are not drifting under the moving hand; what changes is cover: the hidden share of the object goes from 9% to 17% and empty depth pixels from 3% to 8%. Of the 148 sensor-depth tracks that fail overall, 96 are grasped objects and 65 also fail with perfect depth.
3. **Metric3D is wrong here in a different way than on OakInk2.** There it was 23% too far at the objects on average. Here its median is right (1.010) but it varies from video to video: the per-video ratio runs from 0.85 to 1.26 (5th to 95th percentile), while objects inside one video agree to about 0.03. The pose depth error follows it (correlation 0.73 per track). So one fixed correction would not repair it; one scale per video would remove most of it, which has not been run.
4. **No depth beats Metric3D depth on this set** (26 mm against 98 mm median). A wrong depth image is worse than none. No depth is still far from usable: 76 of 320 grasped objects.
5. **Rotation cannot be read for objects that look the same turned** (soup and tuna cans, bowl, wood block, marker, foam brick: medians of 15 to 178 degrees even with perfect depth; the clamp flips end for end, 165 degrees). For the others it is 2 to 9 degrees with either true or sensor depth.

**What limits these numbers.**

- **The ground truth is not independent of the sensor.** DexYCB's object poses were fitted to the point cloud merged from these same eight depth cameras, plus hand-labelled keypoints [src: DexYCB paper, section 2.3]. That favours the sensor condition, and it means the 4 to 9 mm figures are close to what the labels themselves can resolve. The paper gives no accuracy for the object poses in millimetres.
- **This is the easy case for a sensor, not a head rig.** Fixed cameras on tripods at 0.5 to 1 m, a matte black table, textured YCB objects with good meshes. A head-worn sensor sees the object at arm's length or closer, moves, and looks past the hands.
- **DexYCB was set aside on 2 Dec as a set that never ranks candidates**, because HaWoR trained on it. This run ranks nothing: one candidate, four depth inputs. The same worry applies in a weaker form. FoundationPose was trained on synthetic scenes of Objaverse and GSO objects [src: FoundationPose paper, section 3.1]; the paper does not say whether any of those are YCB objects, and it reports YCB-Video results as a test set.
- **Masks are still true ones**, and they do not know about forearms (neither the dataset's label image nor our drawn hand includes one), so a registration mask can include arm pixels.
- **One registration, no "lost" test.** Nothing here tries to notice the object has been dropped and register again, which is the obvious repair for item 2 and is untested.
- **Frame brightness rule switched off** for this run. It is a whole-image mean, and half of DexYCB's videos average under the threshold on every frame because of the black table. The clips have no dark lead-in frames (first frame against frame 30: brightness ratio 0.64 to 1.10 over 80 videos).
- The grasp lock was not rerun here: DexYCB clips have no long stretch with the hand out of view.

**Where this leaves stage 4 (Proposed), replacing item 2 above:**

1. A depth sensor answers the depth question for objects on a surface. It does not by itself keep hold of an object in the hand, and neither does perfect depth with this tracker.
2. (Item (a) has since been run: see the "lost" test results below, whose closing paragraph replaces this list.) Next tests, in order: (a) a "lost" test (for example: the drawn object no longer overlaps the mask, or the depth residual jumps) with re-registration from the current mask, scored on these same DexYCB tracks after the lift; (b) carrying the object on the hand while it is held, the reverse of the grasp lock, which needs the "is holding" signal that stage 5 also needs; (c) Metric3D rescaled per clip, since its error here is a per-clip scale; (d) MegaPose as an RGB-only candidate.
3. For capture (stage 0): a depth sensor on the head rig is worth having on this evidence, with the caveat that the evidence is from fixed cameras at table range.

#### A "lost" test and re-registration: protocol (Proposed, 4 Dec 2026). Written before any number from it

**The problem.** On DexYCB with sensor depth, 169 of 289 grasped-object tracks that start well have lost the object by the end of the clip. The tracker keeps reporting a pose on the table.

**Two signals that a track is lost,** both computed from the tracker's own pose, neither using the true pose:

- **See-through:** draw the object at the estimated pose; the share of its pixels where the depth camera reads at least 3 cm farther than the drawn surface. A real object blocks the view; an estimate left behind on the table does not. A hand in front reads nearer, not farther, so it does not count. Needs sensor depth and nothing else.
- **Mask cover:** the share of the object's visible mask that the drawn object covers. This needs a mask on every frame. Here it is the true one (DexYCB's label image), so this row is an upper bound for a segmenter such as SAM 2, which has not been run.

**Steps.**

1. From the sensor-depth poses already saved, compute both signals on every frame and ask how well each separates lost frames (centre error over 50 mm) from held ones. Thresholds are chosen on subject 03 and reported on subject 04.
2. Rerun the tracker on both subjects with: when the signal says lost for 3 frames in a row and at least 300 pixels and 30% of the object's outline are visible, register again from the mask on that frame (the true mask, as at the first registration).
3. Ceiling: register the grasped object afresh on every frame, no tracking. This says how good registration can be under a hand, which bounds what any lost test can recover.

**Metrics,** on subject 04, beside the single-registration rows above: for the grasped object after the lift, the share of frames within 20 mm and the number of tracks more than 100 mm off over the last 10 frames; for objects on the table, the share within 20 mm, which must not fall (a false "lost" call costs a registration that can go wrong).

**Bar.** After the lift, sensor depth with one registration holds 41% of frames within 20 mm, and perfect depth with one registration 69%. A lost test is worth keeping if it lifts the sensor row clearly above 41% on subject 04 without lowering the table-object row.

Note added with the results: the 41% and 69% are pooled over both subjects. The results below judge against subject 04's own one-registration row on the same frames (41.1%, and 70.7% for perfect depth).

#### A "lost" test and re-registration: results (4 Dec 2026)

All numbers [bench]. Script: `pipeline/analysis/dexycb_lost_stats.py`; signals offline: `box/datasets/dexycb/lost_signals.py`.

**Step 1, do the signals separate lost frames?** On the saved sensor-depth poses: 84,928 object-frames, 6,913 of them lost (centre error over 50 mm), 5,202 of those on the grasped object. Thresholds chosen on subject 03, reported on subject 04.

| Signal | Area under the curve (subject 03 / 04) | Threshold from subject 03 | Lost frames caught on 04 | False alarms on 04 |
|---|---|---|---|---|
| See-through | 0.52 / 0.59 | 0.16 | 41% | 1.03% |
| 1 minus mask cover | 0.96 / 0.95 | 0.26 | 89% | 4.64% |

See-through is a poor ranker overall (0.59) but has a low false-alarm rate (1.03% of frames that are not lost), which is what an alarm needs. Its precision was not computed. Why it misses 59% of lost frames was not looked at; a guess is that something else sits behind the stale estimate at about the same depth.

**Steps 2 and 3, the tracker rerun with the test in the loop.** Subject 04, all 160 videos, sensor depth, the grasped object after the lift (4,317 frames, the same frames in every row; 160 tracks) and the 458 objects on the table (32,383 frames).

| Condition | After lift: median centre error | within 20 mm | tracks ending over 100 mm off | registrations | gain over one registration (95% interval, sequences resampled) | Table objects within 20 mm | registrations |
|---|---|---|---|---|---|---|---|
| One registration (the 3 Dec row) | 25.8 mm | 41.1% | 74 of 160 | 160 | | 94.3% | 458 |
| Lost test: see-through | 17.1 mm | 56.3% | 24 of 160 | 305 | +15.2 points (+7.4 to +23.2) | 94.8% | 499 |
| Lost test: mask cover (true mask) | 15.4 mm | 62.5% | 4 of 160 | 462 | +21.4 points (+11.7 to +31.4) | 94.8% | 969 |
| Register every frame (reference) | 14.7 mm | 65.6% | 6 of 160 | 10,981 | +24.5 points (+13.9 to +35.6) | not run | |
| Perfect depth, one registration | 8.8 mm | 70.7% | 47 of 160 | 160 | +29.6 points (+23.8 to +36.3) | 96.4% | 458 |

Subject 03, where the thresholds were chosen, on the 71 grasped tracks that were rerun (about half its videos, the first in sorted order; the reruns were stopped there to do subject 04 first): 50.3% with one registration, 65.5% see-through, 79.9% mask cover, 78.8% every frame. In-sample and partial, so it only shows the same order.

**What this says.**

1. **The bar is met by both tests.** Each lifts the after-lift row clearly above the one-registration row on the held-out subject (intervals exclude zero), and the table objects do not get worse (94.3% to 94.8%).
2. **See-through is the alarm that needs no labels.** The alarm itself uses sensor depth and the tracker's own pose. The registration it triggers was still given the true mask here, so the row is not yet a label-free result. It recovers about two thirds of what registering every frame recovers (15 of 24 points) with 145 extra registrations over 160 tracks, and cuts the tracks that end more than 100 mm off from 74 to 24.
3. **Mask cover nearly matches registering every frame (62.5% against 65.6%) with 462 registrations in place of 10,981**, but it was given the true mask, so it is an upper bound for a segmenter. It also re-registers table objects more than once each on average (969 for 458), without harm here.
4. **What is left after a good alarm is mostly near misses, not losses.** The same after-lift frames by centre error:

   | Condition | under 20 mm | 20 to 50 | 50 to 100 | over 100 |
   |---|---|---|---|---|
   | One registration | 41.1% | 18.3% | 3.9% | 36.6% |
   | See-through | 56.3% | 22.7% | 5.9% | 15.1% |
   | Mask cover (true mask) | 62.5% | 26.3% | 6.5% | 4.7% |
   | Register every frame | 65.6% | 24.9% | 4.9% | 4.6% |
   | Perfect depth, one registration | 70.7% | 4.1% | 4.1% | 21.1% |

   Registering every frame (98.9% of these frames were registered afresh; the rest failed the 300-pixel or 30% rule and were tracked) leaves 5% of frames over 100 mm off but a quarter between 20 and 50 mm. Perfect depth has almost no such band (4%): it is either right or lost. So with sensor depth and an alarm, the remaining error is registration that lands 2 to 5 cm off under a hand. Whether the sensor's depth near the hand or the hand's cover causes that is not tested; registering every frame with perfect depth would separate them (Proposed).
5. **For outright losses the alarm does more than perfect depth.** Perfect depth with one registration ends 47 of 160 tracks more than 100 mm off (21% of frames), against 24 and 4 for the two alarms with sensor depth. For frames within 20 mm perfect depth still leads (70.7% against 56.3% and 62.5%). The two repairs fix different things.
6. **Registering every frame is a reference, not a strict upper bound:** on subject 03 mask cover scored slightly above it (79.9% against 78.8%).

**Limits.**

- Every registration, first or repeated, is given DexYCB's true visible mask. With a segmenter's mask all rows but the first will be lower by an amount not measured.
- One subject held out, 20 sequences seen by 8 cameras; the intervals resample sequences, so the 8 views of a sequence are kept together.
- One threshold per signal and the 3-frame rule, fixed before the reruns; not tuned further.
- Fixed cameras at table range, 72-frame clips. A head-worn camera moves and the hand covers more of the object.
- DexYCB's ground truth was fitted to these depth cameras (see the 3 Dec section).

**Where this leaves stage 4 (Proposed), replacing item 2 of the 3 Dec list:** keep the see-through test with re-registration in `run_pose.py` (`--lost through --lost_thr 0.16`) as the default for sensor depth. Next, in order: (a) the mask-cover test with SAM 2's mask in place of the true one, which says how much of the upper bound is real, and the same mask at re-registration for both alarms, which makes the see-through row label-free; (b) both tests together (either fires); (c) carrying the object on the hand while it is held, for the frames where registration under the hand fails; (d) Metric3D rescaled per clip; (e) MegaPose.

#### The lost test with a segmenter's masks: protocol (Proposed, 4 Dec 2026). Written before any number from it

**The gap.** In the results above every registration is given DexYCB's true visible mask, and the mask-cover alarm reads that mask on every frame. A real pipeline has neither.

**The change.** SAM 2.1 (hiera-large, video predictor) makes the masks. It is prompted once per object, on frame 0, with that object's true mask, and carries each mask through the clip on its own. One true mask at the start is the same information the first registration already gets (in a real clip it would come from a click or a detector, which is not tested here). After frame 0 nothing from the labels reaches the tracker:

- the mask-cover alarm compares the drawn estimate with SAM 2's mask;
- every re-registration, for both alarms, is given SAM 2's mask on that frame;
- the rule for when a re-registration is allowed becomes "SAM 2's mask has at least 300 pixels" (the 30%-of-outline part needed the true pose and is dropped).

Thresholds stay as they were (see-through 0.16, mask cover 0.26, 3 frames in a row), chosen on subject 03 with true masks. They are not retuned for SAM 2's masks.

**Metrics,** subject 04, same frames and same table as above, two new rows (see-through with SAM 2 masks, mask cover with SAM 2 masks) beside their true-mask rows. Also: how well SAM 2's mask matches the true one (overlap, intersection over union) for the grasped object before and after the lift and for table objects, and how often it is empty.

**Bar.** A row is worth keeping if it stays clearly above the one-registration row (41.1%, interval excluding zero) and does not lower the table-object row (94.3%). How much of the true-mask gain survives (15.2 and 21.4 points) is the number of interest.

#### The lost test with a segmenter's masks: results (4 Dec 2026)

All numbers [bench]. Masks: `box/components/sam2/object_masks.py`; their quality: `box/datasets/dexycb/mask_quality.py`; runs: `run_pose.py --mask_file obj_masks_sam2.npz`; table: `pipeline/analysis/dexycb_lost_stats.py`.

**SAM 2's masks against the label image,** subject 04, 160 videos, frames where the label shows at least 300 pixels of the object:

| | Frames | Median overlap (intersection over union) | Overlap under 0.5 | Mask empty |
|---|---|---|---|---|
| Grasped object, before the lift | 7,030 | 0.935 | 2.0% | 0.3% |
| Grasped object, after the lift | 4,364 | 0.771 | 15.3% | 2.8% |
| Objects on the table | 33,413 | 0.950 | 4.6% | 1.9% |

The masks are clearly worse under the hand (0.77 against 0.94), as expected.

**The tracker with those masks,** same subject, same frames and same columns as the table above:

| Condition | After lift: median centre error | within 20 mm | tracks ending over 100 mm off | registrations | gain over one registration (95% interval) | Table objects within 20 mm | registrations |
|---|---|---|---|---|---|---|---|
| One registration | 25.8 mm | 41.1% | 74 of 160 | 160 | | 94.3% | 458 |
| See-through, true mask at re-registration | 17.1 mm | 56.3% | 24 of 160 | 305 | +15.2 points | 94.8% | 499 |
| See-through, SAM 2 mask at re-registration | 17.0 mm | 56.3% | 30 of 160 | 295 | +15.2 points (+8.5 to +22.2) | 94.6% | 493 |
| Mask cover, true masks | 15.4 mm | 62.5% | 4 of 160 | 462 | +21.4 points | 94.8% | 969 |
| Mask cover, SAM 2 masks | 15.4 mm | 62.4% | 6 of 160 | 374 | +21.3 points (+12.5 to +29.9) | 94.9% | 744 |

**What this says.**

1. **The bar is met, and the whole true-mask gain survives.** With SAM 2's masks both alarms give the same share within 20 mm as with the true masks (56.3% and 62.4%), and the table objects are unchanged. The mask-cover row was written up above as an upper bound; on this data it is reached.
2. **A mask that overlaps the truth by 0.77 is good enough to register from and to raise the alarm.** Registration and the cover test need the mask to be on the right object, not to have the right edge.
3. **After frame 0 these two rows use no labels:** sensor depth, colour, the object's mesh, and one mask on the first frame.
4. **Mask cover with SAM 2 is now the better alarm** (62.4% against 56.3%, 6 tracks ending over 100 mm off against 30) at the cost of running SAM 2 on every frame. The two have not been combined.

**Limits.**

- The one prompt per object is the true mask on frame 0. A click or a detector's box in its place is not tested.
- Clips are 72 frames from fixed cameras, and the objects start in plain view on a dark table. SAM 2 has an easy start and little time to drift. A long head-worn clip, where objects leave and come back, is a harder case for the video predictor and is not tested.
- Thresholds were not retuned for SAM 2's masks.
- The first registration still uses the true mask. For 593 of 618 tracks that is frame 0, the same mask as the prompt; for 25 it is a later frame, so those get one more true mask than the prompt gives.
- One held-out subject; ground truth fitted to the same depth cameras.

**Where this leaves stage 4 (Proposed), replacing the list at the end of the results above:** the default for sensor depth is SAM 2 masks with the mask-cover alarm (`--lost cover --lost_thr 0.26 --mask_file obj_masks_sam2.npz`). Next, in order: (a) the same on a clip with a moving camera and objects that leave view (OakInk2 or ARCTIC with true depth, since neither has a sensor), which is where SAM 2 and the alarm are least tested; (b) the 20 to 50 mm near misses under the hand: registering every frame with perfect depth separates the sensor from the hand's cover; (c) carrying the object on the hand while it is held; (d) both alarms together; (e) Metric3D rescaled per clip; (f) MegaPose.

#### Two follow-ups on DexYCB: protocol (Proposed, 4 Dec 2026). Written before any number from them

Both on subject 04, sensor-depth rows with SAM 2 masks unless said, scored with the same script on the same frames.

1. **Both alarms together.** Re-register when either fires for 3 frames in a row (see-through over 0.16, or 1 minus mask cover over 0.26; thresholds unchanged). Question: does it beat mask cover alone (62.4% within 20 mm after the lift, 6 tracks ending over 100 mm off) without lowering the table row (94.9%)? If the gain's interval includes zero, mask cover alone stays the default, being simpler.
2. **Where do the 20 to 50 mm near misses come from?** Registering every frame with sensor depth leaves 24.9% of after-lift frames 20 to 50 mm off; tracking with perfect depth leaves 4.1%. Run "register every frame" with perfect depth (true masks, grasped object only, as the sensor-depth version was). If the band shrinks to a few percent, the sensor's depth near the hand is the cause; if it stays near a quarter, registration under hand cover is.

#### Two follow-ups on DexYCB: results (4 Dec 2026)

All **[bench]**, subject 04, `pipeline/analysis/dexycb_lost_stats.py`, grasped object after the lift. Both runs were stopped before their last videos when the work was reordered (159 of 160 videos for the first, 127 of 160 for the second), so each table is over the videos that have every row and the baselines are restated on those frames.

**1. Both alarms together** (159 videos, 4,283 frames, SAM 2 masks, sensor depth):

| Row | Within 20 mm | Tracks ending over 100 mm off | Registrations | Table objects within 20 mm |
|---|---|---|---|---|
| Mask cover alone | 62.2% | 6 of 159 | 373 | 94.9% |
| Either alarm | 61.7% | 6 of 159 | 441 | 95.1% |
| One registration | 40.7% | 74 of 159 | 159 | 94.3% |

Either against cover alone, paired: -0.4 points (95% interval over sequences -2.3 to +1.1). Adding the see-through alarm costs 68 more registrations and gains nothing. **Mask cover alone stays the default**, as the protocol said it would if the interval included zero.

**2. Register every frame with perfect depth** (127 videos, 3,567 frames, true masks):

| Row | Under 20 mm | 20 to 50 | 50 to 100 | Over 100 |
|---|---|---|---|---|
| Every frame, sensor depth | 67.6% | 23.8% | 5.0% | 3.7% |
| Every frame, perfect depth | 91.6% | 5.4% | 1.9% | 1.0% |

Perfect against sensor, paired: +24.1 points (+19.4 to +29.8). The 20 to 50 mm band shrinks from 24% to 5%, so by the protocol's test the near misses follow the depth input, not registration under the hand.

**What the depth is doing on those frames** (`box/datasets/dexycb/depth_at_object.py`, sensor depth against depth drawn from the mesh at the labelled pose, no pose estimate involved in the comparison; frames grouped by the sensor run's centre error):

| Frames | n | Sensor / drawn, whole mask | Within 5 px of the mask edge | 10 px or more inside |
|---|---|---|---|---|
| Under 20 mm | 2,855 | 1.006 | 1.002 | 1.008 |
| 20 to 50 mm | 1,056 | 1.025 | 1.020 | 1.029 |
| Table objects | 2,888 | 1.004 | 1.004 | 1.003 |

On the near-miss frames the sensor and the labels disagree by about 3% over the whole object, interior included, so it is not bleed at the mask's edge. At 0.78 m that is about 22 mm [calc], and the near misses are a median 22 mm too far along the viewing ray. FoundationPose is putting the object where the sensor says it is. Which of the two is wrong, the sensor near a hand or DexYCB's labels for a held object (they were fitted to these same depth cameras with the hand in the way), is not settled by this, and "perfect depth" agrees with the labels by construction.

**What this changes.** The every-frame sensor row (66 to 68% within 20 mm) understates the method by an unknown amount, since up to a quarter of its frames may be at the limit of what the labels can check. It does not change the default. With the rig now stated to have no depth sensor, all sensor rows are reference rows.

#### The lost test on a moving camera: OakInk2, protocol (Proposed, 4 Dec 2026). Written before any number from it

**Why.** DexYCB's clips are 72 frames from fixed cameras with every object in plain view at the start. OakInk2's are 450 to 1,140 frames from a head-worn camera, and objects leave view and come back. There, "register once" ran away (22 of 80 objects over 200 mm mean error), and the "re-register" row was told by the ground truth when an object had left view and returned, and given the true mask. This asks whether SAM 2 and the alarm can do that job with no ground truth after the first mask.

**Setup.** The 24 OakInk2 sequences, depth drawn from the meshes (OakInk2 has no sensor; this is the "True" depth of the table above, so it is a best case for depth). SAM 2 video predictor, one prompt per object: its true visible mask on the frame where it is first registered (`run_pose.py --prompts_only`). Then two runs, thresholds as on DexYCB and not retuned (they were chosen on DexYCB subject 03): mask cover (0.26) and see-through (0.16), 3 frames in a row, re-registration from SAM 2's mask when it has at least 300 pixels.

**Metrics.** The columns of the OakInk2 table above (`pipeline/eval_obj_pose.py`), beside the "True, once" and "True, re-register" rows, plus the number of objects over 200 mm mean error and registrations per object.

**Bar.** Worth keeping if it clearly beats "True, once" on the objects lost outright (22 over 200 mm) and comes near "True, re-register" (7 over 200 mm; origin under 20 mm on 73% of frames), without the ground truth's help. No interval is computed here: 24 sequences and 80 objects, read as a pilot.

#### A second object-pose candidate: MegaPose, protocol (Proposed, 4 Dec 2026). Written before any number from it

**Why.** FoundationPose is the stage 4 default only because it was tried first. MegaPose is the other known-mesh estimator on the list, and its main model needs no depth, which is the condition where FoundationPose is weakest here.

**What it is [src: megapose6d README and `load_model.py`; HappyPose README and `pyproject.toml`, read 4 Dec 2026].** A coarse network picks a starting pose from rendered views, a refiner improves it over 5 iterations. Inputs per object: the mesh (in millimetres), the camera matrix, and a 2D box around the object, which the README says "is only used for computing an initial depth estimate" and "does not need to be extremly precise". Four named models: `megapose-1.0-RGB`, `megapose-1.0-RGBD`, `megapose-1.0-RGB-multi-hypothesis` (5 starting poses, the README's recommendation for colour only) and `megapose-1.0-RGB-multi-hypothesis-icp` (the same plus ICP on depth, its recommendation with depth). Code: Apache 2.0 (megapose6d) and BSD-2-Clause (HappyPose, the maintained fork, which runs on PyTorch 2.5 and later; the original pins PyTorch 1.11). The README gives no licence for the weights, no time per image and no memory figure, so those are open until measured.

**Setup.** DexYCB subject 04, the same 160 videos, objects, frames and metric as the lost-test tables (`dexycb_lost_stats.py`). MegaPose estimates each frame by itself with no tracking, so the fair FoundationPose rows are the ones that register every frame: every frame with no depth for the colour-only model, and every frame with sensor depth for the model with ICP. Boxes come from the SAM 2 masks (the box around the mask, when it has at least 300 pixels), so it is given the same thing the FoundationPose default is given. The FoundationPose every-frame runs so far used true masks and the grasped object only, so two FoundationPose runs are added to match: every frame from SAM 2 masks, with no depth and with sensor depth.

**Rows.** MegaPose colour only, 5 starting poses; MegaPose with ICP on sensor depth; FoundationPose every frame, no depth, SAM 2 masks; FoundationPose every frame, sensor depth, SAM 2 masks. If MegaPose takes more than about 2 seconds per object-frame, the grasped object only (about 11,000 object-frames).

**Checks before the full run.** One frame with the estimate drawn over the image, to confirm mesh units and the camera convention; time on 4 videos. Any choice (which named model, box padding) is made on subject 03.

**Metrics.** Share of after-lift frames within 20 mm, the error bands (under 20, 20 to 50, 50 to 100, over 100 mm), and the error split into along the viewing ray and across it, since a colour-only method should be weakest along the ray. Rotation error beside it. Seconds per object-frame and peak GPU memory.

**What would change the default.** MegaPose colour only beating FoundationPose with no depth by an interval that excludes zero would make it the Proposed candidate for the no-depth route (head camera without a depth sensor). It replaces the sensor-depth default only if the ICP model beats FoundationPose's every-frame sensor row.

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

#### Trivial fills and a fill metric (Proposed, built 2 Dec 2026)

- **What was built:** `pipeline/fill_baselines.py` writes three fills for every frame a candidate did not estimate from the image: the last seen hand frozen in the world, frozen relative to the camera, and a straight blend to the next seen hand. `eval_clip_hands.py` gained a **fill** row: on unseen frames, world error after a rigid fit on the seen frames of the same 100-frame segment, so the fill cannot help its own alignment.
- **Result on the 8 OakInk2 pilot sequences**, on exactly the frames each candidate filled itself [bench]:

  | Fill error, mm (mean / median) | HaWoR, 2,805 hand-frames | MINT, 2,219 hand-frames |
  |---|---|---|
  | The candidate's own fill (HaWoR's infiller; MINT's prediction with presence off) | 304 / 234 | 497 / 530 |
  | Last seen hand, frozen in the world | 313 / 219 | 335 / 333 |
  | Last seen hand, riding with the camera | 330 / 255 | 362 / 364 |
  | Blend from last seen to next seen | 284 / 189 | 328 / 309 |
  | For scale: the TRUE last seen hand frozen in the world (all infilled frames) | 195 / 68 | 302 / 296 |

- **What it shows:**
  - **Neither candidate's fill beats doing nothing.** HaWoR's infiller is level with freezing the hand and worse than a straight blend. MINT's out-of-view predictions are clearly worse than freezing.
  - **Freezing cannot be the answer either.** Even with a perfect last-seen hand it is 20 to 30 cm off on average, because the hands really do travel that far while unseen. HaWoR's gaps are mostly short (median 2 frames, 90% under 50); MINT's are long (median 62).
  - **So the missing information has to come from outside the hand track**: the arm and body (stage 3), or the object being held (stage 4). The grasp-lock candidates need object poses, which do not exist yet.
- **Later the same day, with the body candidate (stage 3) and on 23 sequences**, unseen wrists in the camera frame on the same 13,230 hand-frames [bench]: a constant resting position 270 mm; the body candidate 363; blend 515; frozen hand 585. So on OakInk2 the order is: resting constant, then body, then anything built from the last seen hand. **On ARCTIC the first two swap** when the body candidate has good inputs (276 against 354 mm with perfect inputs, 336 against 371 with HaWoR's path and true gravity), so which is better depends on the dataset. Details under Stage 3.
- **Oracle test of a grasp lock, before building stage 4** (`pipeline/analysis/grasp_lock_oracle.py`; OakInk2 ships true object poses and scans, extracted by `box/datasets/oakink2/make_obj_gt.py`). On the same 13,230 unseen hand-frames, with the true hand at the last seen frame carried rigidly on the true pose of the object it was touching (any joint within 3 cm of the scan's surface) [bench]:
  - **Where it applies it is nearly exact:** 28 mm mean, 4 mm median, against 195 mm for the body candidate and 246 mm for the resting constant on those frames.
  - **It applies to 13.3% of unseen hand-frames** (1,754). The true hand is touching an object on 14.7% of unseen frames; the rest are empty hands out of view.
  - **Over all unseen frames**, lock where it applies and the resting constant elsewhere gives 242 mm, against 270 for the constant alone.
  - **Reading:** a held object pins the hand almost exactly, so stage 4 is worth building for the frames that matter most to the product (a hand hidden while it holds something). It does not help an empty hand that has left view; nothing tried so far does better than a constant there.
  - **This is an upper bound twice over:** true object poses and the true last-seen hand. An estimated object pose and HaWoR's last-seen hand (about 8 cm off in the camera frame) will both cost.
- **The same lock with HaWoR's own last-seen hand, still with true object poses** (`pipeline/analysis/grasp_lock_hawor.py`; camera frame; contact decided from HaWoR's hand with a tolerance, since that hand is several cm off) [bench]:

  | Rule for "this hand is holding that object" | Applies to | Truly touching then | Lock | Body candidate, same frames | Resting constant |
  |---|---|---|---|---|---|
  | HaWoR hand within 30 mm of the object | 13.0% | 40% | 389 | 304 | 266 |
  | within 60 mm | 19.5% | 39% | 345 | 294 | 282 |
  | within 100 mm | 27.1% | 40% | 341 | 296 | 290 |
  | within 100 mm, and the object has since moved 30 mm | 5.0% | 65% | 256 | 275 | 241 |
  | within 100 mm, and the object has since moved 100 mm | 3.0% | 55% | 296 | 260 | 228 |

  - **The lock stops working.** With an estimated hand it is worse than the resting constant under every rule tried, and worse than the body candidate under all but one.
  - **The main loss is the holding decision, not the object pose.** Only about 40% of the frames these rules pick are true contacts: a hand near an object is usually just near it, and the object then stays on the table while the hand leaves. Requiring the object to move helps a little but an object can be moved by the other hand.
  - **The second loss is the last-seen hand itself.** Even on true contacts the lock is 120 to 170 mm off, against 28 mm with the true hand, because the hand it starts from is about 8 cm off in the camera frame.
  - **So true object poses alone would not give the fill.** Stage 4's 6D pose is necessary for it and not sufficient: it also needs a reliable per-hand "is holding" signal (contact from the image, or the tactile glove this repo is building) and a better hand at the moment it was last seen.
  - These rules were tried on the 23 evaluation sequences themselves, five in all, so they are a diagnosis, not a tuned method.
- **Limits:** 8 short tabletop sequences. "Unseen" is each candidate's own flag, so the two columns are different frames and are not a ranking. Hands hidden but still in view (task I11c) are not separated out.

#### The "is holding" signal: protocol (Proposed, 3 Dec 2026). Written before any number from it

**Why this first.** Of what stage 5 lacks (a holding signal, a learned prior, contact labels, scoring of hands hidden but in view), the holding signal is the one the measurements above point at: with true object poses the lock is 28 mm when the holding decision and the last-seen hand are true, and worse than a constant when they come from HaWoR.

**The decision.** A *departure* is a hand and a frame t0: HaWoR saw the hand at t0 and not on the next frame. At each departure the fill has to decide: is this hand holding an object, and which one. The lock is then applied to every unseen frame until the hand is seen again.

**True label.** At t0 the true hand has a joint within 30 mm of the object's true surface (the rule the oracle used, which gave 28 mm). A second label is reported beside it: the true wrist, expressed in the object's frame, stays within 50 mm of where it was at t0 over the unseen stretch ("carried"). The second is what the lock actually needs.

**Rows.** All with true object poses, since video-only object poses are not usable yet (stage 4), and all in the camera frame. Sequences and unseen frames are the ones the tables above use (23 OakInk2 sequences, HaWoR after stage 6).

| Row | Holding decision | Last-seen hand |
|---|---|---|
| Oracle | true | true |
| Ceiling for any signal | true | HaWoR |
| Ceiling with a contact snap | true | HaWoR, slid along its viewing ray until it touches the object |
| Nearness (the rules already tried) | HaWoR hand within a tolerance | HaWoR |
| Moving together | over the frames before t0, the object moved and the hand kept its place relative to it | HaWoR, with and without the snap |
| Hand shape | fingers closed | HaWoR |
| Combined | a logistic model on the features above | HaWoR, with and without the snap |

**No tuning on the test sequences.** Every threshold and the logistic model are fitted on three of the four scenes and applied to the fourth, in turn. The earlier nearness rules were tried on all sequences at once and are kept only as the diagnosis they were.

**Metrics.** Per departure: of the departures a rule calls holding, the share that truly are (precision), and of the true ones, the share it finds (recall), with the right object required. Per unseen hand-frame: wrist error of the lock where the rule applies, beside the resting constant and the body candidate on the same frames; and over all unseen frames, lock where it applies and the resting constant elsewhere.

**Bar (as written; the results below explain why the all-frames number turned out too diluted to judge by).** Over all unseen frames the resting constant alone is 270 mm and the oracle is 242 mm. A signal is worth keeping if its all-frames number is below 270 on held-out scenes; how close it gets to 242 says how much is left for an image-based contact detector or the tactile glove.

**Not in this step.** A contact detector run on the image (candidates to list: the 100DOH hand-object detector, Hands23, EgoHOS), which needs the box; the tactile glove, which is the direct measurement of this signal and does not exist as data yet.

#### The "is holding" signal: first results (3 Dec 2026)

`pipeline/analysis/holding_signal.py`, on the Mac. 23 OakInk2 sequences, 13,230 unseen hand-frames, 775 departures. The true hand is touching an object at 294 departures, and 13% of unseen frames follow those. The script reproduces the earlier numbers before adding anything: resting constant alone 270 mm, oracle lock 28 mm (median 4) on 13.3% of frames, 242 mm over all frames [bench].

**Ceilings: the true holding decision and the true object, changing only the hand the lock starts from** [bench].

| Last-seen hand | Lock where it applies, mean (median) | All unseen frames |
|---|---|---|
| True hand (the oracle) | 28 (4) | 242 |
| HaWoR's hand as placed | 200 (139) | 264 |
| HaWoR's hand slid along its viewing ray until it touches the object | 118 (51) | 254 |
| Resting constant on the same frames, for scale | 246 | 270 |

**Rules, each fitted on three scenes and applied to the fourth** [bench]. Precision: of the departures called holding, the share that truly are, right object included. Recall: of the 294 true ones, the share found. Lock from HaWoR's hand after the slide.

| Rule | Precision | Recall | Frames it applies to | Lock there, mean (median) | Constant there | All unseen frames |
|---|---|---|---|---|---|---|
| Near the object after the slide | 67% | 35% | 6.7% | 254 (58) | 273 | 269 |
| Near, and the object moved in the frames before | 82% | 49% | 9.8% | 161 (42) | 251 | 262 |
| Near, moved before, and the hand kept its place on it | 61% | 72% | 17.3% | 202 (80) | 251 | 262 |
| Near, and fingers closed | 68% | 26% | 5.4% | 294 (74) | 288 | 271 |
| Near, and the object moved while the hand was unseen | 78% | 37% | 11.6% | 226 (79) | 254 | 267 |
| Near, and near the same object when next seen | 71% | 61% | 10.7% | 174 (52) | 275 | 260 |
| Logistic model, features up to the departure | 75% | 54% | 9.6% | 170 (58) | 271 | 261 |
| Logistic model, also looking ahead | 67% | 68% | 15.6% | 165 (62) | 251 | 257 |
| No lock at all | | | | | | 270 |
| True decision, HaWoR hand slid (the ceiling above) | 100% | 100% | 13.3% | 118 (51) | 246 | 254 |

**The same rules on the frames that follow a true hold** (1,754 hand-frames; the constant is 246 mm there), with 95% intervals from resampling whole sequences [bench]:

| Rule (lock from the slid hand; constant where the rule does not call) | Error there | Against the constant | All unseen frames against the constant |
|---|---|---|---|
| Near, and the object moved before | 125 | -121 (-176 to -61) | -9 (-22 to +3) |
| Near, moved before, hand kept its place | 90 | -156 (-207 to -89) | -8 (-28 to +11) |
| Near, and near again when next seen | 110 | -136 (-186 to -72) | -11 (-27 to +5) |
| Logistic, also looking ahead | 94 | -153 (-219 to -54) | -14 (-31 to +4) |
| True decision, HaWoR hand slid | 118 | -128 (-213 to -19) | -17 (-33 to -2) |
| True decision, HaWoR hand as placed | 200 | -46 (-149 to +84) | -6 (-22 to +10) |

**With stage 4's object poses in place of the true ones** (the slide, the choice of object and the lock's motion all use the estimate; FoundationPose, re-registering) [bench]:

| Object poses | True decision, hand as placed | True decision, hand slid | Best rule, all frames against the constant |
|---|---|---|---|
| True | 200 (139) | 118 (51) | -14 (-31 to +4) |
| FoundationPose with true depth | 240 (158) | 186 (111) | -1 (-10 to +6) |
| FoundationPose with Metric3D depth | 293 (194) | 290 (216) | +10 (-4 to +26) |
| Resting constant on those frames | 246 | 246 | 0 |

**What this says.**

1. **On the frames after a true hold the lock is a clear gain with true object poses:** 90 to 125 mm against 246 for the constant, and the interval excludes zero for every rule in the table.
2. **Over all unseen frames the gain is not shown.** The bar set in the protocol was an all-frames number below 270. The best rule is 257, but its interval against the constant runs from -31 to +4 mm, and it is the best of twenty rows. Only 13% of unseen frames follow a hold, so the all-frames number hardly moves whatever the rule does. From here the primary metric is the error on frames after a true hold, with precision and recall per departure; the all-frames number stays as a check that false calls are not costing more than true ones gain.
3. **Sliding the hand onto the object is the larger gain, and it needs the object's distance to be right.** With the true decision and true poses it takes the lock from 200 to 118 mm. HaWoR's direction to the hand is good and its distance is not, and a held object says what the distance is. With FoundationPose's true-depth poses the slid lock is 186 mm, and with its Metric3D-depth poses 290 mm, worse than the constant: the slide then copies the object's depth error onto the hand.
4. **So stage 5's fill for a held hand is waiting on stage 4**, not on a better holding rule. With true poses the best rule is within 4 mm (all frames) of a perfect decision. With estimated poses nothing beats the constant.
5. **The decision itself:** requiring the object to have moved before the hand left lifts precision from 67% to 82% at 49% recall; adding "the hand kept its place on it" trades that for 61% precision at 72% recall. HaWoR's nearest object is the true one at 239 of the 294 true holds, so 81% is the most any rule here can find. A wrong call costs about 300 mm on the frames after it.
6. **Finger closure adds nothing** on top of nearness. Looking ahead (is the hand near the same object when it comes back) is the most useful single addition.

**What limits these numbers.**

- **Few events carry the frame counts.** Half the unseen frames that follow a true hold come from 10 long gaps (30 frames or more), which is why the intervals are wide. Scene 02 supplies most of the all-frames gain in every row.
- One dataset, one hand candidate. Not run on ARCTIC.
- The "true" label is a joint within 30 mm of the surface. At 290 of the 294 the wrist also stays within 50 mm of its place on the object through the gap; the other 4 are long gaps where the hand lets go, and they hold a quarter of the frames. In all-frames terms a perfect release test is worth under 1 mm.
- 48 of the 775 departures (6 of the 294 true holds) follow a hand seen for a single frame, where "moved before" and "kept its place" are zero by construction.
- The remaining 118 mm with a perfect decision and true poses is the wrist's position error at the last seen frame after the slide, plus releases. (Corrected 3 Dec, night: this line first said "sideways position and rotation". The split below shows most of it is still along the viewing ray, and rotation cannot enter.)

**Rerun on the outline-fitted hand (3 Dec 2026, evening).** Stage 6's outline term was committed the same day, and its hands were already on disk for every sequence (`clip_hawor_s6m`: outline at 1.5 px; `clip_hawor_s6mb`: outline weighted harder with the shape freed). `HOLD_CLIP=clip_hawor_s6m python pipeline/analysis/holding_signal.py` starts the lock from that hand; the unseen frames are unchanged. True decision, true object, lock error on the 1,754 frames after a true hold, mean (median) [bench]:

| Last-seen hand | As placed | Slid onto the object | Slid, FoundationPose true-depth poses |
|---|---|---|---|
| Stage 6 as it was | 200 (139) | 118 (51) | 186 (111) |
| Stage 6 + outline (1.5 px) | 180 (107) | 113 (55) | 180 (114) |
| Stage 6 + outline, weighted harder | 166 (113) | 109 (55) | not run |
| True hand | 28 (4) | | |

- **The outline fit helps the hand as placed by 20 to 34 mm and the slid hand by 5 to 9 mm.** That fits what each does: both correct the hand's distance from the camera, so once the slide has done it the outline has little left to add. None of these differences is outside the sequence-resampling intervals (the as-placed rows all span zero against the constant).
- About 110 mm remains after either correction, against 28 mm for the true hand; with the 4 releases removed the slid lock is 80 to 86 mm (median 45 to 54) for all three hands. **Withdrawn:** this bullet first concluded that distance along the viewing ray is not what is left. That was inferred, not measured, and the split below shows it is wrong.
- **The rules move around more than the ceilings do** when the hand changes (for example "near, and near again when next seen" goes from 71% precision at 61% recall to 47% at 74% on the 1.5 px hand). The best single row is the logistic model on the harder-weighted hand: 75% precision, 66% recall, 63 mm on frames after a true hold, and -18 mm over all unseen frames (-33 to -5). It is the best of about sixty rows now, so it is a lead, not a result.
- With stage 4's true-depth poses the picture is unchanged: 180 mm slid against 186.

**What the remaining error is made of (3 Dec 2026, night).** `pipeline/analysis/lock_error_split.py`, same departures, frames and truth, true decision and true object.

The lock carries the wrist point w0 from the last seen frame with the object: wrist(t) = M_t w0, where M_t is the object's motion since that frame. With g the true wrist, the error on frame t is exactly M_t (w0 - g0) + (M_t g0 - g_t) [calc]. Two things follow before any measurement:
- **A start error cannot grow.** M_t is a rigid motion, so the first part keeps the length |w0 - g0| through the whole gap, however far the object turns.
- **The hand's rotation never enters,** because only the wrist point is carried and scored.

So two of the three causes proposed in the previous version of this section (wrist rotation, a small rotation error growing over a long gap) are ruled out by the algebra when the object poses are true. The second part of the sum is the hand moving on the object, which is the true-hand row. The script asserts the identity on every frame.

Lock error on the 1,754 frames, mean (median) mm, 95% interval over sequences in brackets [bench]:

| Starting wrist | Stage 6 as it was | + outline (1.5 px) | + outline, weighted harder |
|---|---|---|---|
| As HaWoR placed it | 200 (139) | 180 (107) | 166 (113) |
| Slid until a joint touches the object | 118 (51) [55 to 196] | 113 (55) | 109 (55) |
| Best possible slide along the ray (uses the true wrist) | 85 (25) [30 to 147] | 82 (24) | 82 (22) |
| Slid on each of the last 15 seen frames, median taken in the object's frame | 100 (44) | 96 (44) | 94 (46) |
| Start error zero (true hand) | 28 (4) | 28 (4) | 28 (4) |

The start error itself at the last seen frame, stage 6 hand as it was, frame-weighted mean (median over the 294 departures) mm [bench]:

| | Total | Along the ray | Across the ray |
|---|---|---|---|
| As placed | 190 (84) | 175 (79) | 63 (16) |
| After the slide | 103 (42) | 74 (36) | 63 (16) |

- **Most of what is left after the slide is still along the viewing ray.** The slide stops when the nearest joint touches the surface, and that leaves the wrist 74 mm off along the ray (median 36). A perfect slide would bring the lock from 118 to 85 mm: -33 mm on the same frames, interval -56 to -17, the first difference in this section that excludes zero. On the outline hands it is -31 and -27, also excluding zero. Why the touch rule picks the wrong distance has not been looked at.
- **Across the ray the typical error is small: median 16 mm.** The mean of 63 mm comes from a few gross failures.
- **A handful of departures hold most of the error.** 4 of the 294 carry half the summed error and 20 carry 80%. One has a start error of 574 mm over 78 frames (`scene_02__A004_2bbf9a16`, left hand, frame 515); four in one sequence (`scene_03__A007_ff220c46`, right hand, frames 575 to 649) are each 355 to 388 mm off. One is a release (`scene_03__A007_233b93f6`, 120 frames, the hand moves 257 mm on the object). These have not been looked at by eye.
- **The last seen frame is only slightly worse than the ones before it.** HaWoR's slid wrist error is 42 mm (median) on the last seen frame and 32 to 39 mm on the frames 1 to 15 before it; on the 157 departures seen at all of 0, 5 and 10 frames before, 40, 32 and 32 mm. As placed it is flat at about 80 mm. So starting from the last 15 frames instead of the last one gains little: -18 mm, interval -65 to +7, not shown. The window length was fixed at 15 beforehand and not tuned.
- **The truth's own floor is about 7 mm:** errors are scored on the body label's wrist, and the hand label's wrist joint sits 7.3 mm from it on average (95% of frames under 15 mm).
- **With stage 4's true-depth poses a third part appears,** (Mest_t - M_t) w0, the error in the object's estimated motion. Alone it is 66 mm mean, 12 median, and it takes the slid lock from 118 (51) to 167 (92) on the same frames, with the slide still made onto the true object. (`holding_signal.py` slides onto the estimated object as well and gives 186.) Here rotation does matter: an error in the object's rotation times the wrist's distance from the object's centre.

**Proposed next for stage 5, in order of what the ceilings say each is worth:** (a) the slide's choice of distance: 118 to 85 mm is there to be had along the ray with nothing else changed, and it is the only gap in this section shown outside its interval. Not yet tried: fitting one depth correction per hand over the whole seen stretch instead of per frame, or sliding the wrist to where a hand of that size would sit given the contact. (b) Look at the handful of gross failures by eye (wrong hand, a hand at the image edge, or a bad label) and see whether something available at run time flags them; 4 departures are half the error. (c) Stage 4's held-object tracking, worth about 50 mm here and without which none of this reaches a real clip. (d) The same scripts on ARCTIC. (e) An image-based contact detector (candidates: 100DOH, Hands23, EgoHOS) and a release test are worth little on these numbers and wait. (f) A learned prior would have to beat about 90 to 125 mm on held frames, with object input, to earn its place.

#### The "is holding" signal on ARCTIC: protocol (Proposed, 4 Dec 2026). Written before any number from it

**Why.** Every holding number so far is from OakInk2. ARCTIC is the second dataset: other people, articulated objects held in two hands, a different head camera. The question is whether the same findings hold: the lock beats the resting constant on frames after a true hold, and no rule beats the constant over all unseen frames.

**Setup.** The same script (`HOLD_ROOT=outputs/arctic-pilot pipeline/analysis/holding_signal.py`), nothing retuned by hand. The 12 ARCTIC pilot sequences that have a HaWoR body run, true object poses, HaWoR's hand after stage 6 (`clip_hawor_s6`, the clip the body run used). Thresholds and the logistic model are fitted with one subject held out at a time (7 subjects among these 12 sequences), in place of one scene. ARCTIC's object is two rigid halves, each its own object here, so a hand counts as holding the half it touches. The same definitions: contact under 30 mm, carried if the wrist stays within 50 mm in the object's frame.

**Reported.** The script's rows as on OakInk2: the count of unseen hand-frames and departures, the share that follow a true hold, the ceilings (true decision with the true hand, with HaWoR's hand, with HaWoR's hand slid along its ray), and the fitted rules against the resting constant with intervals over sequences. Then the same with stage 4's estimated poses (`obj_pose_fp_true.npz`).

**What would count.** "Agrees with OakInk2" if the true-decision lock with the slid hand beats the constant on frames after a true hold with an interval excluding zero. If unseen frames after a true hold are rare on ARCTIC (the hands are in view most of the time there), the test has little to say and that is the result.

#### The "is holding" signal on ARCTIC: results (4 Dec 2026)

All **[bench]**, `HOLD_ROOT=outputs/arctic-pilot python3 pipeline/analysis/holding_signal.py`, wrist error in mm in the camera frame. 12 sequences, 7 subjects, 4,944 unseen hand-frames, 323 departures. OakInk2's numbers from the 3 Dec results are beside them.

| | OakInk2 (23 sequences) | ARCTIC (12 sequences) |
|---|---|---|
| Unseen hand-frames that follow a true hold | 13% | 32% |
| Departures where the true hand is touching an object | 294 of 775 | 226 of 323 |
| HaWoR's nearest object is that object | 239 | 136 |
| Resting constant, all unseen frames | 270 | 364 |
| Body candidate (OmniEgoCap), all unseen frames | 363 | 394 |
| Lock, true decision, true hand, on frames after a true hold | 28 | 37 |
| Lock, true decision, HaWoR's hand | 200 | 145 |
| Lock, true decision, HaWoR's hand slid along its ray | 118 | 113 |
| Resting constant on those frames | 246 | 354 |

Fitted rules on ARCTIC (one subject held out at a time), lock from the slid hand, against the resting constant:

| Rule | Precision | Recall | Frames after a true hold: rule against constant | All unseen frames against constant (95% over sequences) |
|---|---|---|---|---|
| Near after the slide | 55% | 59% | 104 against 374 | -57 (-109 to -10) |
| Near + near again when next seen | 56% | 60% | 106 against 374 | -58 (-104 to -18) |
| Logistic, all features | 53% | 58% | 118 against 374 | 313 against 364 |
| Near after the slide, stage 4's poses (true depth, one registration) | 51% | 54% | 112 against 361 | -57 (-104 to -12) |

What this says:

1. **The OakInk2 finding holds on a second dataset.** With the true decision and the slid hand, the lock gives 113 mm against 354 for the constant on frames after a true hold (difference -241, interval -302 to -192). The mean slid-hand error is the same on both datasets (118 and 113 mm), though the medians differ (51 and 87 mm): OakInk2 has a few gross failures over a small typical error, ARCTIC a larger typical error.
2. **On ARCTIC a fitted rule also wins over all unseen frames**, which it did not on OakInk2 (257 against 270, interval -31 to +4). The reason is the mix, not a better rule: a third of ARCTIC's unseen frames follow a hold, against an eighth on OakInk2. Precision is no better (51 to 59% across the rules, against 55 to 82% on OakInk2). The simplest rule, "near after the slide", does as well as any; the extra features add nothing here.
3. **The object-choice step is weaker on ARCTIC**: HaWoR's nearest object is the truly touched one at 136 of 226 holds (60%), against 239 of 294 (81%) on OakInk2. ARCTIC's object is two halves a few centimetres apart, so the wrong half is often nearest. Locking to the wrong half of the same object costs little while the object is closed and more when it is being opened. Not split out here.
4. **With stage 4's estimated poses the rule keeps its gain on ARCTIC** (-57 mm, interval -104 to -12), where it did not on OakInk2. Those poses are from true depth (5 mm median error on ARCTIC), so this shows the lock tolerates stage 4's error when depth is good; it says nothing about estimated depth.
5. **Limits.** 12 sequences, 7 subjects, and one subject (02) carries about -170 mm of the all-frames gain while subject 04 goes the other way (+5 to +77 mm depending on the rule). The interval is over sequences and is wide for that reason.

**Where this leaves stage 5 (Proposed).** The lock from the slid hand is the default fill after a hold, on two datasets. What remains of its error is about 115 mm on both, against about 30 to 40 mm with the true hand, so the hand's position at the last seen frame is the limit, not the holding decision or the object pose. That is the verdict the stage 5 order asked for, pending the rerun on OakInk2 with the improved object poses.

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

#### Hands-only version 0 (Proposed, built 2 Dec 2026)

- **What it is:** `pipeline/stage6_hands.py`. Clip in, clip out, camera untouched. Runs on the Mac CPU in about 20 s per 1,000-frame clip [bench]. Three of the terms above (2D reprojection, smoothness, one shape per clip) plus an anchor to the candidate. No depth, joint-limit, contact or body terms: their inputs do not exist yet.
- **Coverage of the 2D detector:** MediaPipe finds 73.9% of in-view hand-frames on the 8 sequences (6,637 of 8,980), against 89.4% for HaWoR's own detector [bench]. The matched keypoints are now stored in the output clip as `hand_kp2d` and `hand_kp2d_conf` (new fields in the clip format, Proposed). A per-joint visibility score does not exist yet.
- **2D evidence:** MediaPipe Hands 0.10.14 on single frames (`pipeline/kp2d_mediapipe.py`), because it is independent of both candidates. Each detection is given to left or right by where the candidate's hands project; MediaPipe's own left/right label was wrong on 98% of detections here (it assumes a mirrored selfie) [bench].
- **Hand model:** `pipeline/mano_torch.py`, MANO in plain PyTorch. It reproduces both candidates' stored joints to 0.0001 mm [bench], and the fit refuses to run if it does not.
- **Settings (chosen here, on one sequence, `scene_03__A004`):** 2D sigma 3 px with Huber at 18 px; wrist anchor 80 mm (150 mm on infilled frames); wrist-relative joint anchor 16 mm; acceleration 2 mm/frame^2; shape prior 1 unit, counted once per frame so the shape barely moves. About eleven settings were tried, all on that sequence and all judged against its ground truth, and the shape prior's weighting was changed partway (at first it was divided by the frame count, which let the shape drift by 3 units).
- **Results on OakInk2**, frames each candidate estimated from the image. The 7 sequences the settings were not chosen on [bench]:

  | | PA mm | px (mean) | cam mm | wrist depth mm | W mm | WA mm | acceleration error mm/frame^2 |
  |---|---|---|---|---|---|---|---|
  | HaWoR, 6,313 hand-frames | 8.0 | 47.2 | 99.2 | +70.4 | 68.9 | 37.1 | 14.5 |
  | HaWoR + stage 6 | 7.8 | 45.4 | 94.2 | +71.2 | 62.9 | 34.6 | 1.2 |
  | MINT through `refocus_clip.py`, 7,562 hand-frames | 7.5 | 45.3 | 84.0 | +60.7 | 58.0 | 28.7 | 9.3 |
  | MINT + stage 6 | 7.5 | 36.7 | 83.4 | +66.3 | 55.4 | 27.0 | 1.1 |

  - These rows are each candidate's own frames, so they are not the same-frame comparison in Stage E and the two candidates should not be ranked from them.
  - On the tuning sequence, with every 5th frame's keypoints hidden from the fit, the 2D error on those hidden frames went from 12.4 to 7.3 px (HaWoR) [bench].
- **What it shows:**
  - **Jitter drops about tenfold for both.** This row cannot show over-smoothing, though: the ground truth's own acceleration averages 0.84 mm/frame^2 on these sequences, so a trajectory with no acceleration at all would score 0.84, better than the fit's 1.1 to 1.2 [bench]. The evidence that real motion was not flattened is only indirect: PA, W and WA did not get worse for HaWoR. Fast motion needs its own row.
  - **The overlay fits better for both.** Median distance to the detector's keypoints, all 8 sequences: HaWoR 14.7 to 8.3 px, MINT 47.5 to 8.5 px [bench]. This is the quantity the fit minimises, so it shows the fit ran, not that it is right; the held-out number above is the fairer one.
  - **The fastest 10% of frames do not get worse** (ground-truth wrist faster than 8.8 mm/frame, same 7 sequences) [bench]. HaWoR: PA 8.7 to 8.3, W 116 to 88, WA 64 to 48. MINT: PA 6.8 to 6.8, W 79 to 75, WA 37 to 35. So there is no sign of real motion being flattened at these settings.
  - **The MINT rows use the second focal adapter** (`refocus_clip.py`; see Stage E for why the first was dropped). An earlier run on the first adapter showed stage 6 worsening MINT's depth by 36 mm; most of that was the adapter.
  - **It does not fix where the hand is in metres** (wrist depth error stays at +60 to +70 mm for both).
- **Limits:**
  - 8 short sequences; settings chosen on one of them.
  - OakInk2's frames are unevenly spaced and the smoothness term treats them as even.
  - The detector's keypoints sit a few pixels from the projected ground truth in a consistent way: 6 to 11 px lower in all 8 sequences, and sideways by about -7 px for left hands and +7 px for right [bench]. HaWoR's projection shows the same offset on the sequence checked. Not explained yet. The sideways part flips with the hand, which points to a difference in where each source puts a joint; the downward part does not, which could be that or the camera calibration. It caps how low the px column can go and is worth roughly 9 mm of camera-frame error [calc].
  - Frames with no detection (hands out of view) get only the smoothness and anchor terms. Infilled hands are still about 25 cm wrong.
- **Depth term: measured, not built.** Before writing it, Metric3D's depth was read at the ground-truth joints' pixels (`pipeline/analysis/depth_at_hand.py`, 8,924 in-view hand-frames, 5x5 patch median) [bench]:
  - Its error at the hand is +60 mm mean, +45 mm median, with a 109 mm interquartile range. Per sequence the bias runs from 0 to +134 mm.
  - The candidates' own wrist depth error is +60 to +70 mm. So Metric3D is not clearly better, and its error changes from clip to clip. A depth term fed by it would swap one bias for another, so it was not added.
  - Part of the bias is expected: the joint sits about 1 cm under the skin, which would make the reading too near, not too far, so the model's true overshoot is a little larger than these numbers [est].
  - Depth at the hand needs a different source: stereo or a depth sensor at capture, or a known hand size.
- **The drawn hand is too small (reported by the user 2 Dec; measured 3 Dec 2026; partly fixed the same day by the outline term, see the end of this item).** On 24 OakInk2 sequences, 23,904 hand-frames, medians of fitted over true [bench]:

  | | Size on screen | Wrist distance from camera | Size in 3D (bone lengths) |
  |---|---|---|---|
  | HaWoR | 0.91 | 1.15 | 1.03 |
  | HaWoR + stage 6, version 0 | 0.92 | 1.17 | 1.03 |
  | + wrist free along the viewing ray (sigma 400 mm) | 0.92 | 1.18 | 1.04 |
  | + shape prior loosened (sigma_beta 5) | 0.92 | 1.15 | 1.02 |
  | + shape prior loosened and 2D weighted up (sigma_px 1.5, Huber 40) | 0.91 | 1.16 | 1.02 |

  - **Cause, as far as it is traced:** the hand is placed about 15% too far, so it draws small. Hand shape explains about 3 of those 15 points. Why HaWoR places it too far on this footage is not known.
  - **Why stage 6 cannot fix it with what it has:** its only image evidence is MediaPipe's keypoints, and they are not a measure of hand size. Against the projected ground truth they are 4% small at the median and anywhere from 0.82 to 1.06 from hand to hand (44 hands). On grasping hands they are drawn with shortened fingers (checked by eye on the three worst sequences). Restricting to each hand's most open 20% of frames does not help (0.84 to 1.05), and the distance correction those frames ask for correlates at -0.37 with the one that is needed.
  - **Tried and left off:** a separate along-ray wrist anchor (`sigma_wrist_ray_mm`), one wrist-distance factor per hand per clip (`depth_factor`), a keypoint spread factor (`kp2d_scale`). Defaults reproduce version 0.
  - **Loosening the shape prior is a small gain, not a fix:** camera-frame error 108.7 to 102.1 mm and wrist depth error +86.7 to +79.7 mm over all 24 sequences, PA 7.9 to 8.0, jitter unchanged. On the tuning sequence alone it is 84 to 49 mm, which is the kind of result that does not carry over. Not adopted as the default; the 24 sequences include the tuning one and the untuned-only number was not taken.
  - **What would fix it (Proposed):** something that measures the hand's outline or its distance: masks from a segmenter (stage 0b) fitted against the rendered MANO outline, a depth sensor at capture, or the user's own measured hand size as a fixed shape.
  - **Outline term, built 3 Dec 2026 (Proposed as the stage 6 default when masks exist).** Masks: SAM 2.1 hiera-large, image predictor, one box prompt per hand per frame from HaWoR's detector (`box/components/sam2/`; about 3.5 minutes per 1,000 frames on the shared A100 [bench]). This is the first stage 0b candidate, hands only. Term (`stage6_hands.py --masks --boxes`): mesh vertices projecting outside the mask are pulled in (distance field), 64 points on the mask's edge beyond the wrist are pulled to the nearest projected vertex, both with a capped loss; the wrist's along-ray anchor is 400 mm on frames with a mask.

  **The 24-sequence result (outline fit, sigma 1.5 px; in brackets the 23 sequences the settings were not tuned on).**

  | | Size on screen | Wrist distance | Camera-frame error, mm | Wrist depth error, mm | PA, mm | W / WA, mm | Jitter, mm/frame^2 |
  |---|---|---|---|---|---|---|---|
  | HaWoR | 0.91 | 1.15 | 110.1 (112.5) | +82.7 | 8.1 | 78.8 / 35.9 | 16.9 |
  | Stage 6 as it was | 0.92 | 1.17 | 108.7 (111.9) | +86.7 | 7.9 | 71.6 / 31.9 | 1.2 |
  | Stage 6 + outline | 0.94 | 1.14 | 96.0 (99.5) | +74.1 | 7.9 | 71.0 / 32.2 | 1.3 |
  | Outline weighted harder, shape freed | 0.94 | 1.15 | 93.9 (97.4) | +71.7 | 8.1 | 69.3 / 33.1 | 1.9 |

  - The gain is real on untuned sequences (camera-frame error down 12 mm, about 11%) but it is about a third of the gap, not the clean fix the tuning clip showed. Per sequence the wrist is still 0% to 27% too far.
  - The harder-weighted setting buys 2 mm and costs jitter and finger shape, so sigma 1.5 px with the shape prior as it was is the one to keep (Proposed).
  - Open question: after the mesh is fitted to the hand's outline in the image, ground truth still says it draws 6% small. Either the outline fit is still short across these sequences (mask coverage was only measured on the tuning clip), or the projected ground truth is larger than the hand in the image, which would fit the finding below. Mask coverage on all 24 sequences would separate the two and has not been run.
  - **On the tuning clip the result is much larger** (size on screen 0.93 to 1.00, camera-frame error 84 to 57 mm, visible left hand not covered by the mesh 16.5% to 6.8%, widest uncovered strip 10 to 5 px), which is again the kind of result that does not carry over in full.
  - **Remaining on the tuning clip:** a strip of about 4 px of skin at fingertips and finger edges; the mesh leaves about 5% of the hand uncovered and spills out by about 7%, 70% of the uncovered skin on the fingers. Loosening the finger-pose anchor (16 to 30 or 60 mm) does not help and worsens depth. Matching edge points to mesh vertices is coarse at fingertip scale; a rendered-silhouette term is not built.
  - **The reference is in question for image alignment.** OakInk2's ground-truth joints projected with our conversion: 21.9% lie more than 2 px outside the SAM 2 hand mask (MediaPipe 5.3%); 80.5% of frames have one more than 8 px outside (MediaPipe 16.7%); 2,793 frames. Not a time offset (zero shift best on 20 of 24 sequences), not a constant offset (11 px mean on still frames, direction varying by hand). Checked 3 Dec: our `make_gt.py` builds and projects the hand exactly as the dataset's own viewer does (`seg_3d.py`, compared by reading), so the offset is the dataset's. A scale about the image centre does not explain it (best 0.99). One 2D shift per hand per sequence does (joints outside the mask 2.6 to 0.8 px; median shift left (-3, +9) px, right (+9, +6) px, up to 24 px): toward the wrist, and sideways in opposite directions for the two hands, which points to the marker-based hand fit and not the camera. About 7 mm at 40 cm [calc]. Depth cannot be checked this way. OakInk2 stays the reference for 3D rows, its px row is not chased below about 10 px, and image alignment is scored against masks.
  - **2D detector:** MediaPipe was a convenience choice and was never compared with another detector. It should be a candidate list like every other stage.

### Stage 7: retarget and scene build

- **In:** stage 6 output. **Out:** a MuJoCo model per clip (human scaled to the estimated body, objects, surfaces) and a reference trajectory in that model's joint coordinates.
- **Build:**
  - **SMPL-H to SMPL-X.** Convert the SMPL-H body from stage 3 by mesh fitting with the smplx repo's `transfer_model` (config `smplh2smplx_as.yaml`). Each frame is written out as a mesh and fitted using correspondence files from the SMPL-X site. The smplx README says parameters must never be copied between the models [src: candidates doc, read 30 Nov 2026].
  - **SMPL-X to MJCF with finger joints.** Candidates:
    - SMPLSim's generator (`smpl_model: smplx`). `freeze_hand` defaults to True in code, so it must be set to False. Finger collision is capsules and boxes.
    - ProtoMotions' SMPL-X humanoid. It ships as a fixed `smplx_humanoid.xml` (52 bodies, 153 joint DoF) and takes motion as AMASS-style npz. Whether it can be regenerated per body shape is not confirmed [src: candidates doc, read 30 Nov 2026]. MANO finger pose mapped onto the humanoid's hand joints. Kinematic playback as the check that retargeting is right.
- **Check:** fingertip positions of the MuJoCo human in playback match the stage 6 fingertips within a tolerance. No object starts in penetration.
- **Risk:** `transfer_model` is slow per frame (not measured) and may move the wrists, so check them against stage 2 after fitting. Simple collision shapes on the fingers (capsules) do not match the MANO surface, so contacts that were exact in stage 6 are off by millimetres in sim.

**Built, 7 Dec 2026 (Proposed): `pipeline/stage7_scene.py` and `pipeline/stage7_objects.py`.** The user's brief: draw the hands, map a human to those hands, and give each object a 3D shape from its points, a box when it is close to one and a custom mesh otherwise (a bottle). Neither candidate above was used: the body arrives as 22 joint positions (`body_tied.npz`), not SMPL-H parameters, so there is nothing for `transfer_model` or SMPLSim to convert. Those two stay candidates for when stage 3 hands over parameters.
- **Hands first.** Each hand is its own body tree: a 6-DoF root at the MANO wrist, a ball joint at each of MANO's 15 joints, placed at MANO's rest joints for the clip's hand shape. MANO's joint frames all start aligned with the hand, so the clip's axis-angle finger rotations go into the ball joints unchanged and playback reproduces MANO's joints exactly. Drawn as a MuJoCo skin with MANO's own weights; collision is a capsule per finger bone and four across the palm.
- **The human follows.** SMPL-X neutral, 10 shape values fitted to the clip's bone lengths, every bone then set to the clip's median length. Inverse kinematics over the whole clip in PyTorch: wrists onto the hand wrists (hard), each wrist turned to carry its hand (MANO-to-SMPL-X hand turn by Kabsch), head and neck onto the body solve, the rest soft. Two things were needed before it fit: the fixed offsets out of the pelvis and upper spine are learnt per clip (the body solve spreads the shoulders at 111° from the upper spine, SMPL-X at 69°), and the solve starts from every bone swung to point at its target. Without the start, Adam had shoulders 61 mm off after 1,500 steps and L-BFGS did worse; with it, 1 to 7 mm. A smoothness term was dropped: it pulled the knees 156 mm off a body solve that is already smooth. Its hands are cut from the skin; the MANO hands are drawn instead. A hand is never moved to meet an arm.
- **Objects.** Box when the points lie on the smallest box (90th percentile point-to-surface under 5% of the mean edge, and the points' hull fills 85% of the box that bounds them, both Proposed). Otherwise a closed surface from the points on a distance field, sealed by growing a radius until it encloses an inside; a shape that never seals is open (the jar with its lid off) and becomes a shell. Collision is the hull when the hull lies within 5% of the longest edge of the surface, else CoACD pieces. Self-test, 1.5 mm noise: two boxes come out boxes with exact edges, and compiled in MuJoCo at a random pose the points lie 2.5 mm (90th percentile) from the placed box; a cylinder, sphere, bottle and mug come out meshes, volumes within 2% (mug 4%, then 21% once open shells were thickened). **Open:** the box branch has not met a real box (none of the handled objects on these clips is one) and its thresholds are thin: the `8ec658be` disc passes the surface test at 0.048 against 0.05 and fails only on fill; the synthetic cylinder misses the fill bar by 0.02. A YCB box from DexYCB (on the box, not the Mac) is the next test.
- **Scene.** Gravity frame, table top at z = 0, the table as wide as the plane's tracked points; the floor under the human's lowest geometry on the 5th-percentile frame [est]. Head camera as a mocap camera with the clip's focal length. Out: `sim/scene.xml`, `assets/`, `reference.npz` (qpos per frame), `report.json`, `playback.mp4` (source, sim through the head camera, sim from outside).
- **Result [bench: 3 OakInk2 clips, sweep 2 `scene_01__O001_67132180`, occlusion sweep `1e305afa` and `8ec658be`].** Playback joints 0.0 mm from the clip's hands, fingertips 0.4 to 0.8 mm median and 6.6 mm at worst (MANO's pose correctives, which a skin lacks). Human wrist to hand 0.0 mm median on observed frames, at most 8 mm anywhere. Human joints 1 to 9 mm (median) from the body solve, elbows 3 to 23 mm. Every object came out a mesh: the five are cylinders and a disc. The two black boxes in these scenes were never found as objects by stage 4.
- **What the scene shows upstream.** On the sweep 2 clip both hands are detected resting on the table at frame 150, and the clip puts them 5 to 10 cm under it. `pipeline/analysis/hands_below_table.py` scores this against truth: see the next bullet.
- **Hands under the table (Proposed: `stage7_scene.py --hands_above_table auto`).** A hand whose lowest joint is more than 10 mm under the plane slides along its wrist's viewing ray, towards the camera, until that joint is on the plane; the wrist stays on its ray. Against truth, in the camera frame with no alignment: on `6713` the true hands are above the plane on those frames and error there goes 91 to 62 mm (all hand-frames 100 to 89); on `1e305afa` 94 to 53 (66 to 62). On `8ec658be` the true hands are under the plane too (right hand 87 mm): its plane is the one `gravity_tracks` flags (halves 25° apart), and the slide made it worse, 72 to 86 mm. So `auto` skips flagged planes [bench: 2 clips]. On `6713` it moved 584 hand-frames a median 50 mm; hand into table, deepest per frame, p90 30 to 12 mm (the rest is finger capsules under joints that now sit on the plane); hand into object median 7.5 to 10.5 mm. It belongs in stage 6 eventually. Also: on `1e305afa` the lid sits a median 46 mm inside the container (not yet checked against the true poses, so not yet pinned on stage 4); the table stands 1.04 to 1.14 m above the floor, which is tall for a table and comes from the body solve's height [est]; the first frame often has the feet a few cm into the floor (the body solve's legs move).
- **Review fixes (same day).** The slide is now the hand's depth under the plane for every hand under it, so it is continuous over time (capped at 0.3 m; none capped on these clips); scores against truth unchanged. Quaternions in `reference.npz` keep one sign over time. The report now gives wrist steps: the clip's own hands jump up to 823 mm between frames where observed and infilled spans meet (faster than 1.5 m/s on 2 to 14 frames per hand), which stage 8 cannot track.
- **The human made to look like one, and the jitter removed (the user, the same day: "it looks like a glob"; "at the end of the video the human starts tweaking out").**
  - *Shape.* Fitting all ten SMPL-X shape values to bone lengths with a weak prior had driven them to 4 to 9 standard deviations on all three clips (a pointed head, a sagging belly, wide hips). Now only the first two are fitted, held within ±2; the skeleton still takes the clip's exact bone lengths. Plain clothes (shirt, trousers, shoes, hair), cut by straight lines in the rest pose, and three lights. Looks only: no colour is estimated from the video.
  - *Jitter, cause.* The clip's own hands jump up to 914 mm in a frame where seen and infilled spans meet (wrist acceleration up to 1,744 m/s²), and the body targets, tied to those hands, jump with them. The IK, solved per frame, then also flipped the head and elbows between equal answers (head angular acceleration 2,710 rad/s² in the last 3 s of `6713`).
  - *Jitter, fix (Proposed).* A Whittaker smoother with Huber reweighting on hands (wrist, hand turn, finger turns), body targets and object poses; seen frames weigh 10 times infilled ones; and a joint-and-turn acceleration term inside the IK. Smoothing strength picked against truth on the 3 clips: seen-hand error 52.9 to 49.6, 42.6 to 39.9, 38.8 to 37.3, 44.0 to 39.6, 42.1 to 41.1, 36.5 to 35.1 mm (each hand of each clip) at 200, flat to 500, worse at 1,500; finger shape (joints about the wrist) unchanged to slightly better. Wrist acceleration max 642 to 1,744 m/s² down to 1.3 to 2 m/s². IK weight 30 against 0, 300 and 3,000: on `6713` head flips gone (angular acceleration max 2,710 to 60 rad/s², position 111 to 18 m/s²), at a cost of elbows 8 to 13 mm from the body solve and wrist to hand at most 1.8 mm; 300 pulled the head 14 mm off.
  - *The head.* With the motion smooth, the last frames of `6713` still showed the head spun against the torso: the IK constrained where the head is, not which way it faces, and there the wearer looks round the room. Now the head turns with the head camera (one constant turn per clip learnt for how the camera sits on the head; it came out 28°, the camera pitched down), and past 70° [est] against the upper spine the torso turns instead. Head facing against camera facing: max 137° before; after, a constant 28 to 29° (the mount). Neck turn max 113° with the camera term alone, 70° with the limit. Body fit unchanged (head 3 mm, elbows 7 to 8 mm). 
  - *Hands the camera does not see (the user: "a human doesn't do that... rest on the hip or just out of frame").* Scored against OakInk2 truth before choosing. On 94 to 100% of unseen frames the true hand is fully outside the picture, beside it at table height, a full arm's length from the true shoulder (elbow 156 to 173°). Split into out, up and forward from the true shoulder, every clip's first and last 2 to 3 s show both arms straight out sideways, 3 to 11 cm above shoulder height: the dataset's calibration T-pose (`sim/true_body_tpose.png` on `6713`). The arms-out ending is what the subject did. Rules tried against truth on the unseen frames (mean joint error, 6 hand-clip pairs):
    - the clip's infilled guess as it is: 122 to 356 mm, but it shows in the picture on 8 to 53 frames where the hand was not seen;
    - arm hanging by the hip: 690 to 910 mm;
    - a straight line between the seen poses: 450 to 800 mm;
    - the guess clamped into the body solve's reach: up to twice the error (the true hands are at full reach);
    - the guess with a resting turn and relaxed fingers: +3 to +33 mm (in the T-pose the hands are flat);
    - **the guess, moved by the least sideways distance to just outside the picture where it would show, with 1 to 2 frame "seen" blips treated as unseen (default, `--unseen_hands place`, Proposed): +0 to +12 mm, and no unseen hand in the picture.** The blips were the ghost detections behind the 750 mm jumps.
  - *Joint limits (Proposed).* Soft limits in the IK [est: adult ranges]: elbow bend 150° and twist 90°, wrist 90° against the forearm, collarbones 30°. On `6713` the collarbones had reached 83°; now 30°. Elbows 14/18 mm from the body solve, from 7/8.
  - *The torso turned away (the user, a still of the end of `6713`: twisted torso, arm behind the back, skin showing through the shirt).* Against truth: the real person's shoulder line holds at about +86° yaw all clip and the camera's heading barely moves at the end; the body solve swings the torso 40 to 65° away in the last second (+22° at frame 760), and the sim followed it, dragging the T-pose arms behind the back; that twist also folded the skin through the shirt. Truth on the 3 clips: camera heading minus torso facing -8 to +42° (1st to 99th pct), shoulders within 12° of hips. Added to the IK (Proposed): the upper spine within 30° of the camera heading after one learnt offset per clip, the hips within 20° of the upper spine, and a pull towards the camera heading (weight 3; 0.3, 1, 10 and 30 also tried, flat from 3). On `6713`: shoulder-line yaw error in the last 3 s 38 to 16°, left shoulder 182 to 133 mm, left elbow 140 to 97 mm against the true body; pelvis 244 to 259 (the body solve has the pelvis about 25 cm off there). Mean yaw error 8 to 5°, 8 to 5°, 5 to 4° on the three clips.
  - *The shirt.* The ragged patch on the upper back was the collar cut reaching down the back: now a front scoop and the neck only. The shirt-coloured patch on the thigh was a labelling bug (the "arm" test, sideways past the shoulder in the rest pose, also caught the widest part of the hips): the arm is now also above the waist. Clothes are drawn a few mm out along their normals (skin `inflate`), trousers outermost.
  - *Still an arm behind the back (the user, a later still).* At the end of `6713` the left hand was right (57 mm from truth) and the head within 1 to 4 cm, but our torso put that hand 24 to 26 cm behind its shoulder line, where truth has it 14 cm in front. OakInk2 truth over all 24 pilot sequences with body truth (37,338 hand-frames, 21 of them clips never tuned on): a wrist is never more than 5 cm behind its own shoulder (0.5th percentile 0.00 m). Added to the IK (Proposed): each wrist at least 0 m in front of its shoulder along the upper spine's forward axis; the torso turns or moves instead. Last 3 s on `6713` against the true body: left shoulder 133 to 116 mm, left elbow 97 to 86 mm.
  - *Standing (Proposed).* Truth on the 24 sequences: knees 165 to 169° (never below 165), head within 0.20 m of the pelvis horizontally (99th pct). Ours crouched (knees 116 to 153°, head up to 0.31 m off): the body solve guesses legs from a head camera. The true ankles sit 1.15 to 1.23 m under our table plane, so the work surface really is about chest height and the person stands upright at it. IK: knees at least 160°, head within 0.12 m of the pelvis (0.20, 0.12, 0.06 tried; 0.06 pulled the head off), the body solve's knees, ankles and feet trusted at 0.1 (1, 0.3, 0.1, 0.01 tried; 0.01 let the feet drift). On `6713` against the true body: knees 259/262 to 186/177 mm, ankles 280/277 to 262/259, pelvis 166 to 138, head 32 to 27; the remaining ankle error is the stance width, which nothing in the video shows.
  - *Standing still (the user: "it should be standing straight... only control the motion of the arms. assume human stands still"; default `--stance still`, Proposed).* The IK now has one pelvis position and one heading for the whole clip, the pelvis upright, the legs in the straight rest pose and one spine bend for the clip; only the neck, head and arms (collarbones down) change per frame. The arms still reach the hands: human wrist to hand median 0 mm, worst 20 mm (one infilled frame on `6713`). Against the true body, every leg and pelvis number improved on all 3 clips: knees 186/177 to 128/129 mm (`6713`), 181/251 to 152/184 (`1e30`), 181/195 to 136/171 (`8ec6`); pelvis 138 to 106, 140 to 131, 100 to 72; head 27 to 30 mm on `6713`. Floor 1.19, 1.08, 1.14 m under the table (truth ankles 1.23, 1.15, 1.18). Left: the true person shifts their weight and steps, which a still stance cannot show; the shoulder's turn at the end of `6713` (the swing into the T-pose) peaks at 114 rad/s², up from 71, because the torso no longer takes part of it.

  - *Shoulders and arm lengths (8 Dec, the user: "the human arm does not look real. it should have fixed arm lengths"; Proposed).* The learnt offsets out of the pelvis and upper spine keep their length and turn at most 20 deg (uncapped, the left collarbone moved 315 mm on ARCTIC s01); left and right bones take one length. True body, ARCTIC s01: shoulders 230 to 77 mm, elbows 119 to 86, head 17 to 14 (with `hand_reach.py` upstream); OakInk2 `6713`: pelvis 107 to 91, knees 129 to 115, shoulders 83 to 88. `--infilled_wrist_weight` added and left at 1 (0.01 left the arm up to 448 mm short of an unreachable hand). Every frame of the s01 replay: wrist to hand at most 8 mm, no hand under the table or the floor. Notebook, 8 Dec (late).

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
- **I3 reproduction target and protocol (Proposed; written 1 Dec 2026 before any number was computed).**
  - **Target:** HaWoR's own row in its Table 1, "camera-frame comparison ... on the DexYCB test dataset" [src: arXiv 2501.02973 v1, Table 1, read 1 Dec 2026]. PA-MPJPE in mm and AUC:

    | Frames | PA-MPJPE | AUC |
    |---|---|---|
    | All | 4.76 | 90.5 |
    | 50–75% occluded | 5.03 | 89.9 |
    | 75–100% occluded | 5.07 | 89.9 |

  - **Tolerance:** within 0.25 mm on each of the three PA-MPJPE figures and within 0.5 on each AUC. The next method in that table, WiLoR, is at 5.01 mm, and HaWoR is built on WiLoR's frozen backbone, so a wider band could not tell a working HaWoR from a degraded one.
  - **What the paper does not state, and what is assumed instead.** Each is one knob. They are fixed here so the run can't be tuned towards 4.76. If the first run misses, the miss is reported and one knob at a time is varied, visibly.

    | Not stated in the paper | Assumed | Why |
    |---|---|---|
    | Which split | `s0`, `test` | The default in the authors' fork of the DexYCB toolkit (`examples/evaluate_hpe.py`) |
    | Where hand boxes come from | Ground-truth 2D joints: the tight box around them, widened by 20% of its width and height on each side, clipped to the image | This is the authors' own ground-truth box rule in `detect_track_gt` (their HOT3D eval). A detector's misses would become missing predictions |
    | Camera intrinsics | DexYCB's own per-camera values: focal = mean of fx and fy, centre = (ppx, ppy) | HaWoR takes one focal length |
    | Clips | Each (sequence, camera) pair is one video. Runs of consecutive frames with a labelled hand go through `model.inference` as the demo does (16-frame windows) | HaWoR's own chunking rule |
    | Left hands | Included, mirrored by HaWoR's own `do_flip` path, with its left-hand MANO | The split has both |
    | Which frames are scored | Every test frame with a labelled hand that gets a box. A prediction is required for every one of those; coverage is asserted at 100%. **Amended 2 Dec 2026, after the first full run crashed.** No full-split number existed yet, but the one-subject pilot had been seen (5.31 mm on subject 03, above the target), and this amendment removes hard frames, so it moves the number in the convenient direction. Its effect is measured on the pilot and reported with the result. The rule: a frame gets a box only if at least 2 of its 21 joints project inside the image. DexYCB labels the hand in every camera, including cameras where it is out of view, and the box there is empty. The 2-joint rule is the authors' own, from the same `detect_track_gt`. Those frames get no prediction and are not scored; their count is reported | The authors' eval code silently skips frames with no prediction, so their published number most likely excludes the same frames (inferred: their DexYCB inference code is not released) |
    | Occlusion bins | The authors' fork: the share of the 21 joints that project inside the grasped object's 2D hull and lie behind it | It is their code; the paper does not define the bins |

  - **Result of the primary run (2 Dec 2026) [bench].** 77,004 frames scored: every frame that got a box. 1,764 of the 78,768 labelled test frames (2.2%) have fewer than 2 joints in the image and were not scored.

    | Frames | n | Ours, PA-MPJPE mm | Authors' toolkit, same predictions | Paper | Gap | Within 0.25 mm |
    |---|---|---|---|---|---|---|
    | All | 77,004 | 4.517 | 4.517 | 4.76 | −0.24 | yes |
    | 50–75% occluded | 6,279 | 4.766 | 4.766 | 5.03 | −0.26 | no, by 0.01 |
    | 75–100% occluded | 1,771 | 4.745 | 4.745 | 5.07 | −0.32 | no, by 0.07 |

    AUC: 90.97, 90.47, 90.51 against the paper's 90.5, 89.9, 89.9 (gaps +0.47, +0.57, +0.61; tolerance 0.5).
    - **Our metric code agrees with the authors' toolkit to three decimals** on PA-MPJPE, AUC and root-relative error, on all three sets of frames. That is the part of I3 that says the harness computes what the paper computes.
    - **The published row is not reproduced within the tolerance set beforehand.** All three figures come out lower (better) than the paper by 0.24 to 0.32 mm. The headline figure is inside the band and the two occlusion bins are just outside it.
    - **Nothing looks broken** [bench]. Root-relative error is 10.8 mm (a unit or mirroring error would show there). The strict, no-reflection PA-MPJPE equals the standard one. Left hands 4.63 mm, right hands 4.41 mm. Subjects range from 4.11 to 5.30 mm, cameras from 4.28 to 4.83 mm. Frames with the whole hand in view score 4.41 mm, frames with part of it out of view 5.70 mm.
    - **The amendment is not what moved the number.** On the pilot subject, scoring the excluded frames too moves 5.294 to 5.311 mm (93 of 9,800 frames). If the 1,764 excluded frames of the full split scored 7.1 mm, as the pilot's did, the headline would be about 4.58 mm [calc], still below the paper.
    - **Likeliest cause:** ground-truth boxes are an easier input than a detector's, and the paper's own pipeline uses a detector. This is variant (a) in the miss policy below. It was run, and it is the cause: see the next result.
    - Predictions, the index, the toolkit's log and the scores are on the filesystem at `outputs/hawor/dexycb-s0-test/`.
  - **Result of variant (a), detector boxes (2 Dec 2026) [bench].** Same split, same code, same metric; the only change is that HaWoR's own detector and tracker find the hand, as its demo does, in place of ground-truth boxes. The detector found the labelled hand in 74,633 of the 78,768 labelled frames (94.8%); the rest have no prediction and are not scored, which is what the authors' evaluator does with them.

    | Frames | n | Ours, PA-MPJPE mm | Authors' toolkit | Paper | Gap | AUC, ours | AUC, paper |
    |---|---|---|---|---|---|---|---|
    | All | 74,633 | 4.737 | 4.737 | 4.76 | −0.02 | 90.53 | 90.5 |
    | 50–75% occluded | 6,196 | 5.087 | 5.087 | 5.03 | +0.06 | 89.83 | 89.9 |
    | 75–100% occluded | 1,766 | 5.024 | 5.024 | 5.07 | −0.05 | 89.95 | 89.9 |

    - **With detector boxes, all three published figures are reproduced to within 0.06 mm and 0.1 AUC.** That is well inside the 0.25 mm band, and it is the outcome the miss policy named as likeliest before the run.
    - **How to read the two runs together.** The primary run, as specified beforehand, did not reproduce the row: it was 0.24 to 0.32 mm better than the paper, because ground-truth boxes are an easier input than a detector's. The variant shows the paper's protocol used a detector, and under that protocol our harness gives the paper's numbers. The primary run is not relabelled: it stays recorded as a miss of the protocol as first written, and the first-written protocol was wrong about the box source.
    - **A useful by-product:** on DexYCB, perfect boxes are worth about 0.2 to 0.3 mm of PA-MPJPE to HaWoR, and its detector loses 5% of the frames.
    - **Variant (b) (HaWoR's default focal handling) was not run.** Variant (a) already accounts for the gap, so (b) would cost GPU hours to explain nothing.
    - **Cost:** 2.5 hours of GPU, not the 75 minutes the policy assumed. The detector runs frame by frame, and the box was shared with the OakInk2 runs for part of it.
    - Predictions and scores are on the filesystem at `outputs/hawor/dexycb-s0-test-detector/`.
  - **If the first full run misses the tolerance (written 2 Dec 2026, before the full-split number):**
    1. First the breakdowns that cost nothing, from the saved predictions: per subject, per camera, left against right. The pilot's left hands were 0.45 mm worse than its right hands, so if that holds, the left-hand path is looked at first.
    2. Then at most two reruns of about 75 GPU minutes each, in this order: (a) boxes from a detector (HaWoR's own WiLoR detector) in place of ground-truth boxes; (b) HaWoR's default focal handling (no intrinsics passed) in place of DexYCB's intrinsics. Neither replaces the primary run; each is reported as a variant.
    3. Past that, I3 is recorded as not reproduced, with the gap, and work moves on.
  - **What is scored:** the network's camera-space output. No SLAM, no infiller.
  - **Our code, not only theirs:** PA-MPJPE and AUC (0 to 50 mm, 100 steps) are written in `pipeline/` and must agree with the authors' toolkit on the same predictions. Root-relative MPJPE is reported next to PA-MPJPE, because Procrustes alignment hides a unit error and may hide a mirrored hand.
  - **Scope:** DexYCB only. The ARCTIC and OakInk2 loaders are not part of this run.
- **OakInk2 pilot protocol (Proposed; written 2 Dec 2026 before any OakInk2 frame was looked at or scored).** DexYCB above only checks that the harness computes what papers compute. It is not used to rank candidates: HaWoR lists DexYCB in its training data and the protocol there hands it ground-truth boxes. OakInk2 is the first set for real rows: egocentric, open, and not in HaWoR's stated training data.
  - **Sample:** 8 of the 627 sequences, 12.6 GB. Rule: in each of the four scenes, the two sequences whose image tarball is nearest that scene's 25th-percentile size. Chosen from file sizes alone. It leans towards shorter sequences on purpose, to keep SLAM memory and box time down, so it under-represents the longest tasks.
  - **Input to the candidate:** the egocentric camera's frames as a 30 fps video, and nothing else from the dataset except the focal length (the real pipeline will know its camera, U2). Hands are found by the candidate's own detector, not from ground truth.
  - **Ground truth:** hand joints from the dataset's MANO parameters through the dataset toolkit's own MANO settings; the egocentric camera's per-frame pose.
  - **Rows:** PA-MPJPE; world error over 100-frame segments, aligned on the first frames (W-MPJPE) and on the whole segment (WA-MPJPE), as `research/defining-metrics.md` proposes; camera trajectory error. Each hand row is split by where the estimate came from (detected, infilled), and the share of frames with no estimate is reported.
  - **These rows are unanchored.** No published number exists for any candidate on this sample, so nothing here can be checked against a paper. The DexYCB reproduction is what says the metric code is right.
  - **Result (2 Dec 2026) [bench]: two hand candidates, HaWoR and MINT, on the 8 sequences.** 6,156 frames, 12,312 hand-frames; the ground-truth hand is in view in 8,980 of them and out of view in 3,332. All figures in mm unless marked. This is a pilot on 8 short sequences from one dataset: it is enough to see large differences, not to pick a candidate (Review 1).

    Same hand-frames for both (so neither is scored on an easier set). World rows are fitted only on the frames of their own row:

    | Hand-frames | Candidate | PA-MPJPE | Pixel error, median | Camera-frame error | Wrist depth error | W-MPJPE | WA-MPJPE |
    |---|---|---|---|---|---|---|---|
    | In view, both estimated from the image (8,027) | HaWoR | 7.6 | 19.5 px | 82 | +54 | 41 | 23 |
    | | MINT | 7.2 | 29.4 px | 167 | +144 | 61 | 31 |
    | Out of view, both give an estimate (3,089) | HaWoR | 14.2 | — | 585 | +252 | 272 | 156 |
    | | MINT | 13.9 | — | 573 | +319 | 245 | 103 |

    Camera, per sequence (path lengths 0.5 to 1.6 m):

    | Candidate | Trajectory error after a rigid fit | Scale of its trajectory against ground truth | Focal length it used (true: 606 px) |
    |---|---|---|---|
    | HaWoR (masked DROID-SLAM, Metric3D scale) | 3 to 25 | 0.82 to 1.02 | 606, given |
    | MINT (its own camera head) | 28 to 61 | 0.56 to 1.18 | 608 to 1,015, its own estimate |

    Coverage, of the 8,980 in-view hand-frames: HaWoR estimated 89.4% from the image, infilled 9.6% and had nothing for 1.0%. MINT flagged the hand present in 99.9%.

    What the rows say:
    - **Finger pose is the easy part, and the two are level** (7.6 and 7.2 mm). Without the five fingertips, where candidate and dataset use different mesh vertices, 5.9 and 5.5 mm.
    - **Where the hand is, in metres, is the hard part.** World error over 100 frames is 41 mm (HaWoR) and 61 mm (MINT) fitted on the first two frames, and 23 and 31 mm with the whole segment fitted. "mm accurate" (W-MPJPE under 10 mm, `research/defining-metrics.md`) is not met by either.
    - **MINT's depth error is mostly its focal-length estimate, and that estimate is unreliable.** MINT cannot be given a focal length; it predicts one. The protocol above said every candidate gets the focal length, and MINT cannot take it, so its raw depth row is not like-for-like with HaWoR's. Four ways of running it, each against HaWoR on the same in-view hand-frames:

      | MINT run | Focal length it ended up with (true: 606 px) | Camera-frame error | Wrist depth error | W-MPJPE | WA-MPJPE |
      |---|---|---|---|---|---|
      | Clip as it is. MINT stretches every frame to 518×378, so a 16:9 clip reaches it distorted | 608 to 1,015 across, 458 to 765 down: the two disagree by a third | 167 | +144 | 61 | 31 |
      | Padded with black bars to MINT's own shape | 540 to 887, the two agree | 165 | +141 | 56 | 28 |
      | Centre-cropped to MINT's own shape (loses the sides; 7,859 hand-frames) | 439 to 803, the two agree | 119 | +83 | 61 | 31 |
      | Clip as it is, then each hand's depth rescaled to the true focal length (Proposed adapter, `to_clip.py --focal`) | 606, given | 67 | −12 | 50 | 25 |
      | HaWoR, for reference (true focal length given) | 606, given | 82 | +54 | 41 | 23 |

      - Giving MINT frames in its own shape fixes the disagreement between its two focal lengths, so that part was caused by how it was fed. It does not fix the estimate: with correctly shaped frames it is still anywhere from 0.72 to 1.46 times the true value across these 8 sequences.
      - With the true focal length applied afterwards, MINT's hands sit closer to the right depth than HaWoR's (67 against 82 mm in the camera frame). Its world error stays a little worse (50 against 41 mm), because its camera trajectory is not corrected by that rescale.
      - The rescale is an approximation written tonight, not a property of MINT: it moves each hand along the viewing axis and leaves rotation, finger pose and the camera path alone.
      - **Corrected 2 Dec:** that adapter is not sound, and the 67 mm should not be read as "MINT beats HaWoR on depth". It moved hands along the camera's z axis using one of MINT's two disagreeing focal lengths, which pushed them off their pixels (px 48 as released, 71 after, on each candidate's own frames). A replacement that keeps each wrist on its pixel and scales depth by the mean of the two focal lengths (`pipeline/refocus_clip.py`, Proposed) gives 85 mm camera-frame error and +59 mm wrist depth on all 8 sequences [bench]. So MINT's depth with a known focal length is somewhere between 67 and 85 mm depending on which of its focal lengths is trusted, about level with HaWoR, not clearly better.
    - **HaWoR's camera is closer to metric than MINT's**, for the same reason in part: HaWoR was given the true focal length. MINT's own README says its released trajectories are scale-enlarged.
    - **A hand that is out of view is placed about 25 cm wrong in the world by both** (W-MPJPE 272 and 245 mm), with HaWoR's infiller and with MINT's always-on output. This is the occlusion claim's baseline: neither candidate's own fill is usable as it stands, which is what stage 5 is for.
    - **HaWoR's detector misses hands that are in view.** It estimated only 89% of in-view hand-frames from the image. In one sequence it detected the right hand in 188 of 699 frames.
    - **HaWoR emitted NaN on 212 hand-frames it flagged valid** (one sequence, all in infilled spans). The clip validator caught it; the adapter now marks such frames missing and counts them.
    - **A scoring mistake found and fixed the same night.** The world rows were first fitted on every frame with an estimate, infilled ones included, and only then split by row. That let a bad start to a segment spoil the from-image rows: the first version of this table said 80 and 93 mm where it now says 41 and 61.

    Limits of this result:
    - 8 sequences, picked for being short. Unanchored: no published number exists to check any of these rows against.
    - This camera's true focal length (606 px) happens to sit next to HaWoR's built-in default (600 px). The pilot says nothing about how HaWoR behaves when the focal length it is given, or assumes, is wrong.
    - Whether OakInk2 is in MINT's training data was not checked. HaWoR's paper lists HOT3D, ARCTIC, DexYCB and HO3D, not OakInk2 [src: arXiv 2501.02973 v1, Section 8.1].
    - Observed-against-inferred here is each candidate's own flag (HaWoR: detected or not; MINT: its presence score). "Out of view" comes from ground truth: fewer than 11 of the 21 joints project into the image. Fully hidden but in-view hands (I11c) are not separated out yet.
    - OakInk2's video frames are not evenly spaced (the mocap frame step between video frames varies from 2 to 7 ticks of 120 Hz), so nothing about jitter or acceleration is reported.
    - Scores, clips, ground truth and both candidates' overlay videos are on the filesystem at `outputs/oakink2-pilot/`; three sequences' overlays are on the Mac in `vision-pipeline/outputs/oakink2-pilot/`.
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

#### All of the above on 24 OakInk2 sequences (2 Dec 2026)

The pilot sample was grown from 8 to 24 sequences with the same rule (six per scene nearest that scene's 25th-percentile tarball size; `box/datasets/oakink2/make_sample.py`, which reproduces the first 8 with two per scene). HaWoR and MINT ran on all 24 with no failures. Nothing was re-tuned. The full printout is `outputs/oakink2-pilot/tables.txt` (gitignored). Numbers [bench]; "untuned" leaves out `scene_03__A004`.

- **HaWoR against MINT, same frames** (MINT through `refocus_clip.py`):

  | 22,519 in-view hand-frames, both from the image | PA | px median | cam | wrist depth | W | WA |
  |---|---|---|---|---|---|---|
  | HaWoR | 7.9 | 20.2 | 83 | +61 | 48 | 24 |
  | MINT | 7.3 | 27.0 | 81 | +59 | 52 | 25 |

  | 11,922 out-of-view hand-frames, both give an estimate | W | WA |
  |---|---|---|
  | HaWoR (its infiller) | 332 | 162 |
  | MINT | 230 | 101 |

  The two are level where the hand is seen. Both place the wrist about 6 cm too far. Coverage of in-view hands: HaWoR 92.1% from the image, MINT 99.5%.
- **Stage 6, 23 untuned sequences, frames from the image:**

  | | PA | cam | wrist depth | W | WA | acceleration error | W, fastest 10% |
  |---|---|---|---|---|---|---|---|
  | HaWoR | 8.2 | 113 | +86 | 83 | 38 | 16.9 | 110 |
  | HaWoR + stage 6 | 8.0 | 112 | +90 | 76 | 34 | 1.2 | 93 |
  | MINT | 7.5 | 95 | +69 | 61 | 30 | 9.5 | 98 |
  | MINT + stage 6 | 7.4 | 96 | +77 | 57 | 29 | 1.1 | 90 |

  Same picture as on 8: jitter down more than eightfold, world error a little better, fast frames not hurt, depth not fixed (slightly worse for both).
- **Stage 5 fill row** (world error on unseen frames after a fit on the seen ones), each candidate's own unseen frames: HaWoR's infiller 374, hand frozen in the world 373, riding with the camera 384, blend 309. MINT's own 466, frozen 320, with the camera 339, blend 315. Still no fill from a hand candidate that beats the trivial ones.
- **Gravity from feature tracks, HaWoR's path, 23 untuned sequences:** median 2.5 degrees. 14 are within the 3 degree tolerance, 5 are between 3 and 5, and 4 are worse (7.8, 8.3, 16.2, 27.5). The plane's inlier share does not separate the failures from the rest (0.33 to 0.58 against a minimum of 0.42 among the good ones), so there is still no way to flag a bad fit.

#### ARCTIC as a second dataset (protocol written 2 Dec 2026, before any number)

- **Why:** everything above is OakInk2, where settings were also chosen. ARCTIC is a different lab, camera, subjects and objects (two-handed manipulation of articulated objects), so it shows whether the OakInk2 conclusions carry over.
- **Sample:** every 20th of the 338 cropped-image zips in ARCTIC's own URL list, in sorted order: 17 sequences. Two belong to subject s03, whose ground truth ARCTIC withholds, so 15 are scored. Chosen from the list's order alone.
- **Loader:** `box/datasets/arctic/make_gt.py`. The head camera's frames are the full image at 0.3 scale (840x600) and are **undistorted** with the dataset's own 8-coefficient lens model before any candidate sees them. Hands, body and camera path come from the released ground truth; the body fit's wrists sit 15 to 24 mm from the hand fit's wrists on all 15 [bench]. World up is +z (from the body: feet to head).
- **Frozen from OakInk2, nothing re-tuned:** HaWoR given the true focal length; MINT as released then `refocus_clip.py`; stage 6 settings; the fills; the metrics and the 100-frame segments.
- **Reported:** the same rows as the 24-sequence block above. No tolerance is set: there is no published number for this protocol. The question is only whether each OakInk2 conclusion holds: (1) HaWoR and MINT level where the hand is seen; (2) both too far in depth; (3) stage 6 removes jitter and does not fix depth; (4) no hand-only fill beats the trivial ones.
- **Results, 15 sequences** [bench]. Full printout: `outputs/arctic-pilot/tables.txt` (gitignored).

  | 16,162 in-view hand-frames, both from the image | PA | px median | cam | wrist depth | W | WA |
  |---|---|---|---|---|---|---|
  | HaWoR | 7.6 | 13.8 | 61 | +17 | 73 | 41 |
  | MINT through `refocus_clip.py` | 8.3 | 19.8 | 70 | +27 | 73 | 39 |

  | Frames from the image, each candidate's own | cam | wrist depth | W | WA | acceleration error |
  |---|---|---|---|---|---|
  | HaWoR (16,357) | 63 | +17 | 81 | 43 | 28.0 |
  | HaWoR + stage 6 | 68 | +33 | 79 | 38 | 2.3 |
  | MINT (18,193) | 73 | +30 | 80 | 42 | 12.1 |
  | MINT + stage 6 | 66 | +42 | 77 | 37 | 2.0 |

  Fill row on each candidate's own unseen frames: HaWoR's infiller 340, frozen in the world 324, with the camera 333, blend 310. MINT's own 546, frozen 395, with the camera 430, blend 391. Coverage of in-view hands: HaWoR 87.1% from the image, MINT 95.8%.
- **Do the OakInk2 conclusions hold?**
  1. **Level where the hand is seen: yes.** PA 7.6 and 8.3 mm; here HaWoR is the slightly better one, on OakInk2 it was MINT. World error is the same (73 mm).
  2. **Both too far: yes, but by much less.** +17 and +27 mm against about +60 mm on OakInk2. So the size of the depth bias depends on the dataset (camera, hand size, distance), and the +60 mm should not be quoted as a property of the candidates.
  3. **Stage 6 removes jitter and does not fix depth: yes.** Acceleration error falls more than sixfold for both. Wrist depth gets worse for both (+17 to +33, +30 to +42 mm), more clearly than on OakInk2, and HaWoR's camera-frame error rises from 63 to 68 mm. The fit trades a little depth for the smoothness and 2D terms; that is a cost of this version, and it argues for holding depth harder until there is real depth evidence.
  4. **No hand-only fill beats the trivial ones: yes.** HaWoR's infiller is behind the blend and the frozen hand; MINT's own guess is far behind both.
- **Gravity and the camera path do NOT carry over** [bench]:
  - **Gravity from feature tracks (HaWoR's path): 2 of 15 within 3 degrees, median 33 degrees** among the 12 that produced a plane; 3 produced almost no triangulated points. On OakInk2 it was 14 of 23 within 3 degrees.
  - **HaWoR's camera path is much worse here.** Trajectory scale against ground truth runs from 0.10 to 2.44 (OakInk2: 0.82 to 1.02) and the rigid trajectory error reaches 249 mm (OakInk2: 3 to 25 mm on the first 8). MINT's scale is 0.11 to 0.64 on the sequences read.
  - **Why: two causes, tested separately.**
    - **The scene gives little to track.** With the TRUE camera path, feature tracks triangulate a median of 172 points per sequence (OakInk2: hundreds to thousands) and the plane is within 3 degrees of up on only 7 of the 13 that give a plane. In the frames, a large held object (a box, a laptop, a microwave) fills most of the image and moves with the hands, the forearms are bare and large, and the background is a plain white table and a dark floor.
    - **HaWoR's path is also wrong.** With its path the count is 2 of 12. On 4 sequences the true path triangulates several times more points than HaWoR's (for example 1,549 against 171).
    - That SLAM locks onto the held object is a reading of the frames, not a measurement. Masking the object (task I6) would remove the wrong evidence but, given the first point, may leave too little right evidence.
  - **Consequence for the rows above:** W and WA on ARCTIC (73 and 40 mm) include this camera error. The camera-frame rows (PA, px, cam, wrist depth) do not depend on the camera path and are the cleaner comparison.
  - **What this argues for (Proposed):** gravity from an IMU at capture, since on this kind of footage neither the fit nor a single-image model gets it. Stage 3 below shows how much true gravity alone restores.
- **Not yet run on ARCTIC:** the object lock. ARCTIC has what it needs (object poses with articulation).

#### End-to-end on OakInk2: protocol (Proposed, 4 Dec 2026). Written before any number from it

**Why.** Every stage so far was scored with the stages before it replaced by ground truth wherever that made the question cleaner. The user's order of 4 Dec is to chain the stages on their own estimates, score what comes out the end, and fix whichever stage holds the most error.

**What cannot be done on OakInk2, said first.** Stage 4's object poses are only good there with depth drawn from the ground-truth meshes (median 5 mm; 159 mm with Metric3D, 178 mm with none), and OakInk2 has no depth sensor. So there are two variants, and only the first is end-to-end:
- **(a) Video only.** Object poses from FoundationPose with Metric3D depth and with no depth.
- **(b) Depth-sensor stand-in.** Object poses from drawn depth. This is a best case for a rig with a depth sensor, not an end-to-end result: the depth comes from the ground truth.

**The chain.** 23 sequences (`scene_03__A004` is left out, as everywhere: the camera-to-head calibration and stage 6's weights were set on it).

| Stage | What runs | Reads |
|---|---|---|
| 1 | HaWoR's SLAM camera path and scale; gravity from feature tracks | the video, the focal length |
| 2 | HaWoR hands | the video |
| 6 | The stage 6 hand fit (`clip_hawor_s6`) | stages 1 and 2 |
| 3 | OmniEgoCap body from stage 1's head path and stage 6's wrists | stages 1 and 6, the camera-to-head calibration |
| 4 | FoundationPose, register once (already on disk) and, when the box runs finish, SAM 2 masks with the mask-cover alarm | the video, depth as in (a) or (b), the meshes, one mask per object |
| 5 | New script `pipeline/end_to_end.py`: for a hand not observed on a frame, decide holding with the rule "near after the slide" on stage 4's poses; if holding, carry the slid hand with the object; otherwise put the wrist at the resting constant with the last seen hand shape | stages 4 and 6 |

**Ground truth still inside the chain, all of it:** the object meshes; the focal length; the first mask of each object (the true mask, on a frame chosen by true visibility; a user's click in real use); the resting constant (the median true unseen wrist of the other sequences, so learned, not read from the test sequence); the holding rule's threshold (fitted on the other three scenes); the camera-to-head calibration (from `scene_03__A004`).

**Scored on** every hand-frame with a true hand, the same frames for every row, split by whether the true hand is in the image. Hands: mean error over the 21 joints in the camera frame, wrist error in the camera frame, and world error over 100-frame segments aligned on the first two frames (W-MPJPE, which includes the camera path). Objects: centre error in the camera frame, share of object-frames within 20 mm, share with no pose. Body: the existing `eval_body` rows are quoted, since that run was already fed stages 1 and 6.

**Baselines on the same frames:** HaWoR as released with its infiller (`clip_hawor`); HaWoR with the best trivial fill, the blend (`clip_hawor_interp`).

**The bar (Proposed; the user asked for "small enough" and gave no number, so this is my reading).**
1. The chain beats both baselines on all hand-frames, camera-frame joint error, with a 95% interval over sequences that excludes zero.
2. Each stage's own bar from this doc is reported as met or missed with the chain's inputs: gravity within 3 degrees; object centre within 20 mm (what the lock was shown to need); the lock near its 28 mm true-input figure on frames after a true hold.
No millimetre target for the whole chain is set here: there is no published number for this protocol, and the per-stage bars are what the doc already committed to.

**Expected, written before running:** (a) misses part 2 at stage 4 (object pose), and its unseen-frame error is close to the resting constant alone, about 270 mm; (b) improves frames after a hold and little else. In-view hands stay near 110 mm in the camera frame, mostly along the viewing ray.

**Which stage to fix.** From the all-estimated chain, one stage at a time is replaced by ground truth: the camera path, the hand on observed frames, the object poses, the holding decision. The drop in all-frames error names the stage. The drops are not additive.

#### End-to-end on OakInk2: first results (4 Dec 2026)

All **[bench]**, `python3 pipeline/end_to_end.py <pose file>`, 23 sequences, 35,192 hand-frames with a true hand (26,384 with the true hand in the image, 8,808 without). Mean error over the 21 joints, camera frame, mm; W is the world error over 100-frame segments. Stage 4 here is FoundationPose registered once from the true first mask (the SAM 2 and mask-cover runs on OakInk2 were stopped at 18 of 24 mask files and are not in this table).

| Row | All: joints / wrist / W | True hand in view | Out of view | Lock used on |
|---|---|---|---|---|
| HaWoR as released, its infiller | 290 / 265 / 197 | 134 | 782 | - |
| HaWoR, blend fill | 286 / 261 / 171 | 120 | 782 | - |
| **(a) The chain, object poses with no depth** | 195 / 172 / 167 | 117 | 430 | 0.0% of frames |
| (a) The chain, object poses with Metric3D depth | 196 / 174 / 169 | 118 | 432 | 1.5% |
| (b) The chain, object poses from drawn depth | 198 / 174 / 168 | 117 | 441 | 1.2% |

Chain (a) against HaWoR as released, same frames: -98 mm (95% interval over sequences -153 to -58); against the blend fill: -90 (-159 to -43).

One stage replaced by ground truth, variant (b) (variant (a) gives the same picture):

| Replaced | All frames, joints | Change (95% interval) | In view | Out of view |
|---|---|---|---|---|
| Nothing | 198 | | 117 | 441 |
| Camera path | 198 | 0 | 117 | 441 |
| Hand on observed frames | 112 | -86 (-110 to -68) | 29 | 360 |
| Object poses | 192 | -5 (-13 to 0) | 111 | 435 |
| Holding decision | 195 | -3 (-11 to +6) | 116 | 429 |
| Decision and object poses | 188 | -9 (-16 to -3) | 108 | 428 |
| Hand, object poses and decision | 107 | -90 (-115 to -72) | 25 | 355 |

Stage 4 on these frames: no depth, centre error median 191 mm, 23% of object-frames within 20 mm; Metric3D depth, median 155 mm, 8% within 20 mm; drawn depth, median 6 mm, 70% within 20 mm.

What this says:

1. **Bar, part 1: met.** The chain beats HaWoR as released and HaWoR with the blend fill on all hand-frames, with intervals that exclude zero. The whole gain is on frames where the true hand is out of view (782 to 430), and it comes from the resting constant replacing HaWoR's infiller, not from the lock.
2. **Bar, part 2: missed at stages 2 and 4.** In-view hands are 117 mm off in the camera frame (the spec's bar is 50). Object poses without depth are 23% within 20 mm (the lock was shown to need about 20 mm). Gravity was not rescored here (14 of 23 within 3 degrees, from the earlier run).
3. **The stage to fix is the hand on observed frames.** Replacing it with the truth removes 86 mm of 198; nothing else removes more than 9. The camera path changes the camera-frame numbers by nothing and W by 1 to 3 mm.
4. **The lock hardly matters to the total as scored here.** The fitted threshold is zero on three of four held-out scenes even with drawn-depth poses, so the rule declines to lock. The true decision with true poses uses it on 5% of frames and gains 9 mm over all frames. Its value is on the frames after a hold (118 against 246 mm), which are a small share of this total.
5. **What no swap touches: an empty hand out of view.** With hands, objects and the decision all true, out-of-view frames are still 355 mm off. That is the resting constant's error, and it is the second largest piece after the observed hand. Only a better fill for empty hands (spec rows 5.3 and 5.6) can move it.
6. **Expected against found.** Variant (a) was expected to miss at stage 4 and sit near the constant on unseen frames: it does. The in-view figure was expected near 110 mm: 117.

**Limits.** One dataset. Out-of-view here is by the true hand, a different set from the "unseen by HaWoR" frames of the stage 5 tables, so 430 is not comparable with the 270 there. Joints on filled frames carry the last seen hand shape rigidly. Body and elbows are not in this score.

**Where this leaves the work (Proposed).** The order by size of error: the observed hand's distance from the camera (spec 6.3), then the empty-hand fill (5.3, 5.6), then object pose without depth (4.4). The camera path (1.1) does not show up in these numbers on OakInk2; it fails on ARCTIC, which this table does not cover.

#### First full pass on one clip: protocol (4 Dec 2026, written before the run finished)

**Why.** The user's instruction, 4 Dec: stop deciding rows one at a time. Implement every row's real tool, get one clip through the whole chain, find the errors on that clip, fix the worst stage, then run a larger set for a distribution of errors. No stand-ins: the chain finds the handled objects itself (4.1), makes their meshes itself (4.3) and fills empty-hand frames with a learned prior (5.6).

**The clip.** OakInk2 `scene_03__A004` (1,073 frames), the tuning sequence, so iterating on it contaminates no reported number. Nothing measured on it is a result to quote for the method.

**What the chain is given.** The video; the camera's intrinsics (row 1.2's default is a calibration, not an estimate); the camera-to-head calibration (measured once per mount; the shared one from scene 03); the wearer's hand shape (measured once per user; the dataset's annotation stands in for that measurement). Nothing else: no object list, no boxes, no meshes, no camera height, no first-frame masks.

**The chain, in order** (`pipeline/run_clip.py`; the tool in brackets is new today unless marked old):
1. HaWoR: camera path, scale, hands per frame (old).
2. Find handled objects: Hands23 on every third frame; each touched-object mask not yet explained prompts SAM 2.1, which tracks it both ways through the clip; a track is kept when it explains 8 detections (`hands23/run_seq.py`, `sam2/discover_objects.py`).
3. Masks to SLAM: HaWoR's SLAM, scale and world hands rerun with hands, a forearm band and the found objects hidden (`hawor/slam_masks.py`, `run_masked.sh`).
4. 2D keypoints (MediaPipe, old), hand masks (SAM 2, old), stage 6 hands with the outline term and the given hand shape held fixed (row 6.3: `--betas`).
5. Gravity from feature tracks (old), which now also gives a floor height when at least 30 track points fall in one 2 cm band 0.3 m or more below the fitted plane (1.6), and a bad-fit flag when the fit on either half of the clip differs from the whole by over 5 degrees (1.7). The fitted plane is written as the support surface (4.5).
6. Metric depth: Metric3D per frame, each frame multiplied by the median of (track point depth / map depth) over the points tracked on it (`depth_rescale.py`).
7. Meshes: SAM 3D Objects on the frame where each object's mask is largest and not cut by the border, given a point map built from that depth; its mesh is scaled by its own layout scale and cut to 20,000 faces (`sam3d/run_meshes.py`).
8. Object pose: MegaPose, colour only, on every third frame, from the box around each SAM 2 mask (`megapose/run_clip.py`).
9. Stage 5: grasp lock or resting constant (old), then the empty-hand frames are replaced by the motion prior's sample (`prior_fill.py`; model in `prior_model.py`, trained on ARCTIC subjects 1 to 4 only, so OakInk2 is unseen data for it).
10. Objects in the solve: outlier poses dropped, gaps filled, paths smoothed, an object held still while no hand is within reach; hands pushed out of objects and, when locked, onto them (`stage6_objects.py`). Contact labels per fingertip at 10 mm (`contact_labels.py`).
11. Body: OmniEgoCap (old) with the estimated gravity; camera height from the floor of step 5 when it was seen, else 1.5 m assumed. Elbows in 2D from RTMW (`rtmw/run_elbows.py`); wrists tied to the hand solve and elbows re-solved by two-bone IK towards the image elbow (`wrist_body_tie.py`).

**Scoring** (`pipeline/eval_chain.py`, the only script that reads ground truth): one line per row with the spec's metric and bar. Found objects are matched to true ones by mask overlap (IoU 0.5) on the true object's first-frame mask. Object centre error compares the centre of each mesh's surface points, because an estimated mesh has its own origin.

**What counts as "works".** Every step finishes and writes its output, and the overlay video shows hands and objects on the right things. Bars are expected to be missed; the list of misses, largest first, is the output.

#### First full pass on one clip: results (4 Dec 2026, late)

**It runs end to end.** `run_clip.py` finished 20 steps on `scene_03__A004` with nothing failed, from the video plus the three given inputs. Read that with its limits: one of the 20 is the intrinsics step, which does nothing; HaWoR's first run was copied from the earlier pilot run, not rerun; and it took four starts, each resumed after a bug of mine (below). Wall time of the steps that ran, 93 minutes for a 36 s clip [bench: `manifest.json`], without HaWoR's first run and with the prior's training sharing the box, so the shares are rough: stage 6 hands 37 min, MegaPose 16 min (with tracking; 71 min [calc: 357 s per 30 frames] without), metric depth 13 min, finding objects 11 min, masked SLAM 5 min, 2D elbows 4 min, meshes 3 min, the rest under 3 min together. Overlay: `outputs/chain/scene_03__A004/overlay.mp4` (four frames in `docs/notebook-img/2026-12-04-xray-first-full-pass.jpg`).

All numbers **[bench: `eval_chain.py`, one clip, the tuning sequence]**. None is a result for the method.

| Row | What | Value | Bar | |
|---|---|---|---|---|
| 1.1 | Camera path, HaWoR's first run: error after a rigid fit, scale | 9 mm, 0.92 | under 30 mm, 0.8 to 1.2 | met |
| 0b.3 | The same after masking hands, forearms and found objects | 40 mm, 0.58 | same | missed, and worse |
| 1.5 | Gravity angle, median | 1.9 degrees | 3 | met |
| 1.6 | Floor height | not found: no track points below the table plane | 50 mm | missed |
| 1.7 | Bad-fit flag | raised (halves differ by 15.6 degrees) on a fit that is 1.9 degrees off | flags only bad fits | missed |
| 1.3 | Depth at the wrist: Metric3D as is, then rescaled | -15 mm, +15 mm (median) | | no gain |
| 2.1 | HaWoR on observed frames: joint error, wrist depth | 84 mm, +47 mm | 50 mm, within 20 | missed |
| 6.1 to 6.3 | Stage 6 with outline and the given hand shape | 71 mm, +32 mm | same | missed |
| 4.1 | Handled objects found; found tracks that are no object | 1 of 3; 3 of 5 | 90% found | missed |
| 4.3 | Mesh size, longest side, estimated over true (2 matched objects) | 1.23, 0.96 | within 5% | missed on one |
| 4.4 | Object centre error, MegaPose; share within 20 mm | 186 mm median; 12% | 60% | missed |
| 6.6 | The same after smoothing | 179 mm; 14% | | |
| 5.1, 5.2 | Grasp lock | never fired (0 hand-frames) | | not exercised |
| 5.6 | Wrist error on the 159 empty-hand unseen hand-frames: resting constant, then the prior | 367 mm, 172 mm | below the constant | met on this clip |
| 5.5 | Contact: precision, recall, F1 | 0.67, 0.23, 0.35 | F1 0.7 | missed |
| 3.1 | Elbow error, body solve | 70 mm | | |
| 6.4, 3.3 | Elbow error after tying wrists and using image elbows | 109 mm | not worse | worse |
| E | Mean joint error, all hand-frames: after stage 5, after the prior, final | 95, 82, 118 mm | | the last step hurts |

**The errors, largest first by what they break downstream.**
1. **Finding objects (4.1) is the root of three failures.** It returned the mat and a hand-and-arm blob as objects and missed two held sticks. Those masks hid 47% of the image from SLAM (camera 9 to 40 mm, scale 0.92 to 0.58), got meshes and poses of their own, and gave the contact step surfaces to push hands away from.
2. **The contact push (6.5) makes hands worse: 82 to 118 mm.** It moved 1,030 hand-frames by 86 mm on average, mostly off the false objects and off objects whose pose is 18 cm wrong. A push is only as good as the object pose under it.
3. **Object pose (4.4): 186 mm median even for the two real objects.** Mesh size (1.23 on one) and colour-only depth both contribute; which one dominates is not separated yet.
4. **The elbow tie (6.4, 3.3) makes elbows worse: 70 to 109 mm.** 1,223 of 2,146 arm-frames were out of reach (wrist farther from the shoulder than the arm is long), which says the body's shoulders and the hand solve's wrists disagree in depth by more than the tie can absorb.
5. **Hand depth (2.1, 6.3): +32 mm after stage 6.** Holding the given hand shape fixed did not beat leaving it free (the earlier free-shape outline fit on HaWoR's first run gave +24 mm on this clip).
6. **The grasp lock never fired,** so 5.1, 5.2 and 5.4 were not tested by this pass.
7. **Stage 1 extras:** the floor is not seen from a tabletop clip; the bad-fit flag false-alarms; rescaling depth moves the bias from -15 to +15 mm with no gain.
8. **Time:** stage 6 hands is 40% of the wall time.

**What worked first time:** the learned prior (trained on ARCTIC only, never on OakInk2) halves the wrist error on empty-hand unseen frames on this clip; MegaPose tracking mode is 4 times faster than a full search per frame and steadier (frame-to-frame centre change 19 to 33 mm against 18 to 144 mm on a 30-frame test).

**Found while building, each costing a rerun:** the discovery script re-read its detections file inside a loop (ten times slower); MegaPose could not load a mesh from a relative path and then hung instead of exiting (its renderer workers never stop), so the script now exits hard; the box had no GPU OpenGL library, so MegaPose rendered in software until `libnvidia-gl-580` was installed; the prior fill had an array-shape bug; the final clip drops the MANO fields the body inputs need.

**Follow-up checks the same night (all [bench], same clip).**
- *Is the elbow result just the contact push?* No. With the body and the tie rerun on the hands from before the push: tying wrists alone is neutral (71 to 72 mm); adding the image elbows makes it 123 mm. So the image elbows (3.3) are what hurts, not the tie (6.4) and not the push. RTMW's "elbow" from a head camera is probably where the forearm leaves the image; not checked by eye yet. Image elbows are now off unless asked for.
- *Object pose, split by object.* The rack (mesh size ratio 0.96): 57 mm median, +20 mm along the viewing ray, 14 mm across. The stick (ratio 1.23, 0.6% of the image): 295 mm, +276 mm along the ray, 44 mm across; its size error alone predicts +137 mm, so about half is something else. Colour-only pose is usable on the large object and not on the small one.
- *Is the given hand shape read correctly?* Wrist-to-middle-fingertip length: true 173.4 and 171.1 mm (left, right); from the given shape 177.0 and 171.4; from HaWoR's own shape 177.1 and 176.7. Right is correct; left is 2% long, a convention difference between the two MANO wrappers that flipping the first shape direction does not fix. So "the fixed shape did not help" is fair for the right hand and slightly handicapped for the left.
- *The prior, split.* The 159 empty-hand fill frames are 56 where the true hand is in view (the detector missed it) and 103 where it is out of view. Wrist error, resting constant then prior: in view 396 to 62 mm; out of view 352 to 232 mm.
- *Did Hands23 see the two missed sticks?* Yes: 34 and 86 of its 548 contact detections lie mostly inside the two sticks' true tracks. They were lost in the grouping step: the three handled pieces move together (0.23 m each, the sticks sit in the holder), the first prompt's mask covered more than one piece, and its track then counted the sticks' detections as explained. So "1 of 3 found" is partly a question of what counts as one object when pieces move as one.
- *The assumed 1.5 m camera height* happens to equal the truth on this clip (1.50 m), so the body number is not penalised by the missing floor here.

**Second pass, started the same night:** object tracks over 8% of the image are dropped; object paths are gap-filled and smoothed before stage 5, so the lock has a pose on every frame; the contact push is computed but not applied; image elbows are off. Not yet fixed: the two missed sticks, the stick's pose, hand depth.

#### Passes 2 and 3 on the same clip (5 Dec 2026, early)

Same clip, same given inputs, **[bench: `eval_chain.py`, one clip, the tuning sequence]**.

| | Pass 1 | Pass 2 | Pass 3 |
|---|---|---|---|
| What changed | first run | object tracks over 8% of the image dropped; object paths gap-filled before stage 5; contact push not applied; image elbows off | masked SLAM off |
| Object tracks found; of them, no true object | 5; 3 | 3; 1 | 3; 1 |
| Camera path used: rigid error, scale | 40 mm, 0.58 (masked) | 29 mm, 1.05 (masked) | 9 mm, 0.92 (HaWoR's first run) |
| Gravity angle | 1.9 degrees | 12.6 | 0.9 |
| Stage 6 hands on observed frames: joint error, wrist depth | 71 mm, +32 | 65, +28 | 67, +30 |
| Mesh size ratio (stick, rack) | 1.23, 0.96 | 1.21, 1.09 | 1.25, 1.01 |
| Object centre error after 6.6, median; within 20 mm | 179 mm; 14% | 212; 0% | 185; 16% |
| Wrist error on the 159 empty-hand fill frames, after the prior | 172 mm | 121 | 168 |
| Elbow error: body solve, then after the tie | 70, 109 mm | 80, 73 | 70, 67 |
| Contact F1 | 0.35 | 0.22 | 0.29 |
| **Final mean joint error, all hand-frames (in view, out of view)** | **118 mm** (110, 291) | **72** (66, 195) | **78** (67, 279) |
| Wall time of the steps that ran | 93 min (box shared with training) | 43 min | not comparable (reused pass 2's masks and depth) |

**What the three passes say.**
- **Dropping the false object tracks and not applying the contact push took the final error from 118 to 72 to 78 mm.** Both were cross-stage failures no single-stage test showed.
- **Masked SLAM (0b.3) is off by default now.** With clean masks it meets the path bar (29 mm, scale 1.05, against 9 mm and 0.92 unmasked), but half as many feature points triangulate on its path (1,525 against 3,492) and gravity lands 13 to 20 degrees off for every random seed, against 1 to 2 degrees on the unmasked path. It stays an option for ARCTIC, where the unmasked SLAM's scale fails.
- **The bad-fit flag (1.7) did its job in passes 2 and 3:** raised on the 12.6 degree fit, quiet on the 0.9 degree one. Pass 1's false alarm stands.
- **Stage 6 took 4 minutes, not 37,** once the prior's training was off the box.
- **Pass 2 against pass 3 on the prior (121 against 168 mm) is 103 out-of-view hand-frames on one clip:** not a difference to read anything into.
- **Mesh scale from camera parallax: tried, dead end.** An object at rest should sit at one world position from every camera position, which fixes the mesh's size without any depth. On this clip the head moves too little against the pose noise: the fit collapses to a scale of 0.01 to 0.3. Left in `stage6_objects.py` behind `--parallax_scale`, off.

**Error list after pass 3, largest first.**
1. **Object pose (4.4, 4.3): 185 mm median, 16% within 20 mm.** The small stick carries most of it (mesh 1.25 times too big, and colour-only depth). 20 mm at 0.6 m needs the object's size right to 3%; nothing in the chain measures size that well. Candidates: the hand as the known-size reference while it holds the object; a second look at SAM 3D's frame choice.
2. **Hands out of view: 279 mm.** The lock never fires, and it cannot: the fitted threshold in `pipeline/params/stage5_oakink2.json` is 0.0 m (found 5 Dec, from the other chat's note). It was fitted on FoundationPose's no-depth poses over 23 sequences, where never locking was the best choice. So rows 5.1, 5.2 and 5.4 are switched off in the chain by a constant, not tested and failed. Refit with `fit_stage5_params.py` on the chain's own poses after the sweep.
3. **Hand depth in view (6.3): +30 mm.**
4. **Finding objects (4.1): 1 of 3 by the dataset's count,** with the caveat that the three pieces move as one.
5. **Contact (5.5): F1 0.29,** recall 0.18: it inherits the object pose.
6. **No floor from a tabletop view (1.6).**

**Next:** the 7 other pilot sequences through the same chain (`scratch/chain/sweep1/` on the box, started 01:43 UTC), for a distribution of these errors.

### Sweep 1: the 8 OakInk2 pilot sequences through the whole chain (5 Dec)

**Protocol (as run).** `run_clip.py` on the 7 pilot sequences not used for tuning, same settings as pass 3 (masked SLAM off, image elbows off, contact push not applied, MegaPose tracking every 5th frame at stride 3), plus the tuning clip's pass 3 as the eighth column. Each clip was given the video, the intrinsics, the wearer's hand shape (`hand_betas_given.npy`) and one camera-to-head calibration; HaWoR's output (`clip_hawor`) was reused from the earlier per-stage runs, so its time is not in these manifests. Everything is **[bench]** on 8 clips of one tabletop dataset, one of them the clip the chain was tuned on. Not a method result. Two limits on reading it: the stage 5 resting constant was fitted on 23 OakInk2 sequences that include all 8, and the prior was trained on ARCTIC only.

**Ran or failed.** 7 of 7 new clips: 18 steps done, 0 failed, 0 blocked. Two steps are recorded as absent on every clip: left/right checking (2.5: HaWoR's own assignment is kept; scoring both hands swapped is worse on all 8 clips, 185 to 340 mm against 35 to 114) and unseen wrists from the body (3.4, decided not used; checked again below).

**Table** (`pipeline/eval_chain_table.py`, fixed 5 Dec: it used to keep only the first number of a cell and split rows whose names held frame counts).

| Row | 01 A004 | 01 O001 | 02 A005 | 02 A007 | 03 A007 | 04 A004 | 04 A005 | 03 A004 (tuning) | Median |
|---|---|---|---|---|---|---|---|---|---|
| 1.1 camera path, mm / scale | 25 / 0.90 | 9 / 1.01 | 3 / 1.00 | 7 / 0.83 | 17 / 0.82 | 8 / 1.02 | 5 / 0.93 | 9 / 0.92 | 8.5 / 0.93 |
| 1.5 gravity, degrees | 17.1 | 3.9 | 3.8 | 2.1 | 3.0 | 1.7 | 0.4 | 0.9 | 2.6 |
| 1.7 bad-fit flag right? | yes (raised) | yes | yes | no (raised at 2.1) | yes | yes | yes | yes | 7 of 8 |
| 2.1 HaWoR, seen frames, mm / wrist depth | 101 / +58 | 68 / +38 | 50 / +25 | 97 / +80 | 102 / +83 | 106 / +51 | 236 / +53 | 84 / +47 | 99 / +52 |
| 6.1 to 6.3 stage 6, seen frames | 89 / +49 | 59 / +22 | 35 / +7 | 82 / +63 | 94 / +79 | 80 / +27 | 221 / +52 | 67 / +30 | 81 / +40 |
| After stage 5: all / in view / out of view | 198 / 128 / 433 | 156 / 54 / 556 | 197 / 106 / 474 | 176 / 109 / 444 | 142 / 119 / 244 | 212 / 105 / 523 | 275 / 146 / 654 | 91 / 75 / 395 | 187 / 108 / 459 |
| **Final (after the prior): all / in view / out of view** | 256 / 161 / 577 | 115 / 52 / 363 | 204 / 116 / 469 | 150 / 111 / 304 | 179 / 111 / 475 | 152 / 89 / 336 | 325 / 207 / 672 | 78 / 67 / 279 | **166 / 111 / 416** |
| 4.1 handled objects found; false tracks | 1 of 3; 3 of 4 | 2 of 2; 0 of 2 | 1 of 1; 1 of 2 | 1 of 2; 0 of 1 | 0 of 2; 0 of 1 | 1 of 1; 1 of 3 | 1 of 1; 2 of 4 | 1 of 3; 1 of 3 | |
| 4.3 mesh longest side, estimated / true | 0.94 | 1.09, 0.82 | 4.55 | 2.60 | 1.11 | 1.03, 1.11 | 1.26, 1.36 | 1.25, 1.01 | 1.11 |
| 4.4 object centre, MegaPose: mm / within 20 mm | 27 / 31% | 91 / 4% | 2048 / 0% | 553 / 0% | 75 / 0% | 97 / 3% | 227 / 0% | 160 / 13% | 129 / 1.5% |
| 6.6 the same after smoothing | 28 / 35% | 90 / 5% | 2158 / 0% | 440 / 0% | 77 / 0% | 115 / 1% | 226 / 0% | 185 / 16% | 150 / 0.5% |
| 5.5 contact F1 | 0.41 | 0.65 | 0.00 | 0.02 | 0.13 | 0.45 | 0.00 | 0.29 | 0.21 |
| 3.1 elbows, body solve, mm | 98 | 147 | 114 | 148 | 103 | 156 | 195 | 70 | 131 |
| 6.4 elbows after the tie | 109 | 133 | 98 | 125 | 115 | 100 | 193 | 67 | 112 |

The tuning clip is the best column on the final number (78 mm against a median of 166). Most of that is not tuning: its hands are seen on 93% of hand-frames, against 45 to 77% on the other seven.

**Where the final error comes from** (`pipeline/eval_budget.py`, new). Every hand-frame with a true hand goes in one class; a class's part is its share of hand-frames times its mean error, and the parts add up to the clip's mean. The chain has an estimate on 100% of hand-frames on every clip, so no clip scores better by predicting less.

| Class | What it is | Share of hand-frames, median (range) | Mean error in the class, median | Part of the final mean, median (range) |
|---|---|---|---|---|
| fill | true hand out of the image, filled by the prior | 22% (5 to 25) | 402 mm | **80 mm** (13 to 132) |
| seen | true hand in the image, chain has it as observed | 61% (45 to 93) | 74 mm | **49 mm** (18 to 63) |
| missed | true hand in the image, but HaWoR gave nothing and the chain filled it | 15% (3 to 30) | 210 mm | **36 mm** (2 to 105) |
| ghost | true hand out of the image, HaWoR reported one anyway | 0% (0 to 2) | 841 mm | 0 mm (0 to 55) |
| lock | out of the image, grasp lock | 0% | none | 0 |

So about half of the final error is hands nobody can see, three tenths is depth on hands that are seen, and two tenths is hands that are in the picture but were not detected.

**Three checks run to attribute before fixing anything (diagnosis only; the first reads ground truth into the chain and is not a result).**

1. **True object poses change the final number by 2 mm (166 to 164), and the lock makes out-of-view frames worse.** Stage 5 and the prior were rerun with the dataset's object poses and points and the lock threshold at 10, 30 and 60 mm. Frames the lock took out of view come out at 760 to 1,010 mm, against 400 to 500 for the constant or the prior. The reason is in the data: on these 8 clips the true hand is holding something on 0% of out-of-view frames (8% on one clip). Hands leave this camera's view empty. Where the lock does help is the missed class (in view, occluded while holding): its part drops from 36 to 19 mm with true poses. With the chain's own object poses and the lock on, one clip goes to 600 mm (locked frames 3.5 m off). **Reading:** the object branch (4.1 to 4.4) fails its own bars on every clip, and that matters for the object outputs and for contact, but it is not what limits the hand error; and the threshold of 0 in `stage5_oakink2.json` was the right fit for the rule as written. The rule needs to change (lock only on frames where the hand is expected in the image, that is, occluded), not the threshold. The planned refit is dropped.
2. **The seen hand is the right size and too far away, and its own 2D keypoints say so.** After stage 6 with the given shape the bone lengths are within 4% of true on every clip, but the wrist is up to 30% too far and the hand's projection is 2 to 21% too small. The seen class's wrist error is +14 to +85 mm along the camera ray and 11 to 24 mm across it. Scaling each stage 6 hand along its ray until its projection is the size of MediaPipe's keypoints (no ground truth used) takes the mean joint error on the frames that have a matching detection from 60 to 43 mm (16 hands; better on 13, the same on 2, 5 mm worse on 1). The note at the top of `stage6_hands.py` says keypoints were tried as a size measure on 3 Dec and did not help; that was before the hand's shape was given. With the size fixed, the keypoints' spread does carry distance.
3. **The body solve does not know where unseen wrists are either.** On the out-of-view frames the body solve's wrists are 235 to 703 mm off (worse than the prior on 5 of 8 clips, about equal on 3), and holding the last seen wrist fixed in the camera is 350 to 1,438 mm. Row 3.4 stays not used.

Three smaller findings from the same scripts:
- **The missed hands are mostly whole hands, not hands at the image edge:** 5 or fewer joints inside the image on 4 to 37% of them. On two clips nearly two thirds are holding an object (occluded by it). A second detector on the frames HaWoR dropped is the direct fix; Hands23's boxes are already computed on every third frame.
- **`scene_04__A005` (the worst clip, 325 mm):** 15% of its seen frames are over 150 mm off (51 mm without them), 2% of its hand-frames are ghosts at 2.3 m, and it has the largest missed share (30%). It is gross detector failures, not left and right swapped.
- **The prior is not a clear win on 8 clips.** On the fill frames it beats the resting constant on 5 clips and loses on 3 (`01 A004` with gravity 17 degrees off, `03 A007`, `04 A005`); median wrist error 336 to 288 mm, and the constant was fitted on these clips while the prior never saw this dataset.

**Stages ranked by what they cost the final hand error.**
1. **Hands out of view (5.3, 5.6): 80 of 166 mm.** Nothing upstream can supply these; the prior is the only tool, and it was trained on another dataset's motion. Candidates: train it on OakInk2 sequences outside the pilot; give it the body solve's shoulders; report these frames with their uncertainty and score them apart.
2. **Hand depth on seen frames (2.1, 6.1 to 6.3): 49 mm,** almost all along the ray. Candidate with a measured gain: the footprint rescale above, inside stage 6.
3. **Hands in view but not detected (2.1): 36 mm.** Candidates: a second detector on dropped frames; the lock restricted to these frames, which then needs object poses that work.
4. **Ghost hands: 0 on most clips, 55 mm on one.** A gate on hands reported outside any detection.
5. **Object size and pose (4.3, 4.4), and with them contact (5.5):** not in the hand number, but every clip misses the bars (median 150 mm, 0.5% within 20 mm; meshes 0.82 to 4.55 times true size; contact F1 0.21). The pose error follows the mesh size: the two clips with meshes 2.6 and 4.55 times too big are the two with poses 0.4 and 2 m off.
6. **Gravity (1.5): over 3 degrees on 4 of 8 clips** (three of them 3.0 to 3.9, one 17.1 and flagged).

**Slowest stages** (seconds per clip, range over the 7 new clips of 500 to 1,060 frames; box otherwise idle): object pose 113 to 607, metric depth 209 to 413, finding objects 180 to 572, stage 6 hands 71 to 192, meshes 85 to 219; everything else under 60. Whole chain without HaWoR: 15 to 30 minutes per clip. The three slowest all belong to the object branch, which is also the branch that does least for the hand number.

**Next:** the footprint rescale in stage 6 (rank 2, cheapest, gain measured), then the lock rule and the ghost gate, then the prior's training data (rank 1), rerunning the sweep after each.

### After sweep 1, fix 1: hand depth from the footprint, in stage 6 (5 Dec)

**Protocol (written before the run).** `stage6_hands.py` gets `footprint_depth`: before the fit, each candidate hand is moved along its viewing ray by (spread of its projected joints at the given shape) / (spread of the detected 2D keypoints), a 15-frame running median of that factor, carried to frames without a detection from the nearest frames that have one. Needs `--betas`. Stage 6 is rerun on the 8 sweep clips from the stored `clip_hawor`, keypoints and masks, in two variants: (A) the step alone, (B) the step with the along-ray anchor on masked frames tightened from 400 to 80 mm so the outline term cannot pull the depth back. Scored with `eval_budget.py` on the stage 6 clip, seen class. **Bar:** the seen class's mean joint error, median over the 8 clips, drops from 74 mm by at least 10 mm, and no clip gets more than 5 mm worse. The better variant becomes the runner's default only if it meets the bar. All 8 clips are pilot clips and the choice of variant is made on them: tuned on pilot.

**Result (fix 1).** Both variants meet the bar and differ by 1 mm or less on every clip; (A), the step alone, is the default.

| Seen class, mean joint error, mm | 01 O001 | 01 A004 | 02 A007 | 02 A005 | 03 A007 | 04 A005 | 04 A004 | 03 A004 (tuning) | Median |
|---|---|---|---|---|---|---|---|---|---|
| Stage 6 as in sweep 1 | 48 | 89 | 82 | 34 | 94 | 110 | 58 | 67 | 74 |
| (A) depth from the footprint | 44 | 49 | 75 | 31 | 80 | 105 | 34 | 36 | **46** |
| Wrist error along the ray after (A), median | +22 | +12 | +67 | +8 | +68 | +46 | -6 | -12 | |

The factor the step applies is 0.87 to 0.98 per hand (16 hands): every candidate was too far. Two clips keep most of their error (`02 A007`, `03 A007`, still +67 mm along the ray): there the detected keypoints themselves are 8 to 11% smaller than the true hand's projection, so the footprint says the depth is right when it is not. `04 A005` is unchanged because its error is gross frames, not depth. Stage 5 and the prior rerun on these hands (the rest of sweep 1's files unchanged): final mean per clip 109, 228, 143, 202, 169, 322, 135, 48; median 166 to 156, better on all 8.

### After sweep 1, fix 2: hands HaWoR dropped, placed from Hands23's boxes; and a reach gate (5 Dec)

**No protocol was written before these numbers.** The step was built and changed while looking at the 8 pilot clips with their ground truth, so everything here is tuned on pilot; sweep 2 (below) is the same 8 clips. It needs clips it has not seen before any claim.

**What was tried, in order.**
1. **Straight-line fill between the seen frames either side** is 2 to 3 times better than the prior on the missed class for gaps over 30 frames (112 to 133 mm against 264 to 425) and far worse on out-of-view frames. No rule without ground truth could tell the two apart from geometry alone (wrist inside the image; both ends 5, 10, 15% from the border): the final median stays 165 to 171 against 166, and one clip goes from 325 to 490. Knowing the truth would give 152. Dead end as a rule; it says the missed class needs image evidence.
2. **The evidence exists.** On missed frames Hands23 (already run for 4.1 on every third frame) has a hand box on 88 to 100% of frames, and a box labelled with the right side on 42 to 100%; on out-of-view frames 0 to 12% (one clip 52%). HaWoR's own detector and the SAM 2 hand masks have nothing on these frames.
3. **Distance from the box's size: failed.** Placing the nearest seen hand so that it draws as big as the box puts it 1.2 to 2.7 times too far (225 to 678 mm error on 7 clips). The dropped hands are mostly half hidden by what they hold, so the box covers part of a hand.
4. **Direction from the box, distance from the seen frames either side** (`pipeline/hands_from_boxes.py`): 52 to 234 mm on the placed frames (median per clip 51 to 128), against 210 for the prior on the missed class. Hands23's left and right label was wrong on a third of these frames on two clips, so a box goes to the lacking hand whose in-between position draws nearest.
5. **Reach gate.** On observed frames the estimated wrist is farther than 0.9 m from the camera on 0% of good frames, 3% of gross ones and 53% of ghosts (true wrists: at most 0.73 m). Those frames are dropped. 37 hand-frames on two clips.

**Result** (stage 5 and the prior rerun on fix 1's hands plus this step; object files from sweep 1):

| Final mean joint error, mm | 01 O001 | 01 A004 | 02 A007 | 02 A005 | 03 A007 | 04 A005 | 04 A004 | 03 A004 (tuning) | Median | Mean |
|---|---|---|---|---|---|---|---|---|---|---|
| Sweep 1 | 115 | 256 | 150 | 204 | 179 | 325 | 152 | 78 | 166 | 182 |
| Fix 1 | 109 | 228 | 143 | 202 | 169 | 322 | 135 | 48 | 156 | 170 |
| Fix 1 and fix 2 | 98 | 180 | 115 | 174 | 162 | 198 | 149 | 46 | 156 | **140** |

Fix 2 is better on 7 clips and worse on one (`04 A004`, 135 to 149): 10 of its 46 placed frames are boxes where the true hand is outside the image, and the prior then starts its fill from a wrong hand. Parts of the final mean after both fixes, median over clips: out-of-view fill 87 mm, seen 35, missed 10 (was 80, 49, 36). **Hands out of view are now well over half of what is left.**

Both steps are in `run_clip.py` (`--footprint_depth 1` on stage 6 when the hand shape is given; a new step `hands_from_boxes` between stage 6 and stage 5, writing `clip_s6b`). Sweep 2 reruns the 8 clips from stage 6 through the runner to confirm these numbers and to see what the changed hands do to the object and body steps.

### After sweep 1, fix 3: the motion prior trained on the dataset it is used on (5 Dec)

**Why.** After fixes 1 and 2, hands out of the image are 87 of about 155 mm. Two measurements say in-domain data is worth having. The spread of the true out-of-view wrist about its one best constant position is about 245 mm over the 24 pilot sequences (camera frame; a gravity-aligned frame is no tighter). A constant fitted only on out-of-view frames of the 16 pilot sequences outside the sweep gets 250 mm median wrist error on the sweep's out-of-view filled frames, against 327 for the ARCTIC-trained prior (better or equal on 7 of 8 clips). The stage 5 constant in use was fitted on all unseen frames, in view and out, which is two different populations.

**Protocol (written before the run).** OakInk2's annotation pickles are fetched without images (627 sequences, 37 GB; `box/datasets/oakink2/fetch_prior_data.sh`, converted and deleted in batches) and turned into the prior's training layout by `make_prior_data.py` (checked on one pilot sequence: joints identical to `gt.npz`). The same model and settings as `arctic_a.pt` are trained on OakInk2 minus all 24 pilot sequences plus ARCTIC minus subjects 5 to 10, validation on a random 2% of sequences. It is scored by rerunning stage 5 and the prior on sweep 2's hands for the 8 clips. **Bar:** the fill class's mean joint error, median over the 8 clips, falls from about 400 mm to under 300, and the final mean improves on at least 6 of 8 clips. **What it cannot show:** the training sequences share scenes, tasks and probably wearers with the 8 test clips, so this is an in-domain number. It says nothing about the user's own footage, where no such training data exists; there the ARCTIC-and-OakInk2 prior is simply the best available guess, and out-of-view frames should be reported with that caveat.

**Result (fix 3).** 626 of 627 annotation files converted (one has no run of 300 frames with both hands). Trained on 690 sequences (590 OakInk2 with the 24 pilot sequences held out, 100 ARCTIC), 20,000 steps, 57 minutes beside sweep 2; validation on 14 random held-out-of-training sequences 83 mm on unobserved hand-frames. Checkpoint `checkpoints/prior/oakink2_arctic_a.pt`. Scored on fix 1 and 2's hands (object files from sweep 1):

| mm | 01 O001 | 01 A004 | 02 A007 | 02 A005 | 03 A007 | 04 A005 | 04 A004 | 03 A004 (tuning) | Median | Mean |
|---|---|---|---|---|---|---|---|---|---|---|
| Final, ARCTIC prior | 98 | 180 | 115 | 174 | 162 | 198 | 149 | 46 | 156 | 140 |
| **Final, OakInk2 and ARCTIC prior** | 65 | 142 | 81 | 137 | 91 | 139 | 169 | 40 | **114** | **108** |
| Fill class, ARCTIC prior | 294 | 527 | 255 | 463 | 478 | 419 | 370 | 255 | 395 | |
| Fill class, new prior | 130 | 414 | 88 | 364 | 110 | 176 | 514 | 118 | 153 | |
| Out-of-view filled frames, wrist: new prior | 112 | 359 | 80 | 313 | 97 | 151 | 442 | 101 | 131 | |
| The same frames, one constant fitted on the same 602 training files (the floor) | 336 | 324 | 289 | 288 | 264 | 277 | 317 | 258 | 288 | |

**Bar met:** fill class 395 to 153 mm (bar: under 300), final better on 7 of 8 clips (bar: 6). It beats the floor on 5 clips by a wide margin and loses on 3. The result is two-sided: on five clips the prior knows where the hands went (80 to 151 mm), on three it does not (313 to 442 mm, worse than the constant). The floor from the whole training set (288 mm) is weaker than the 250 mm quoted above from the 16 other pilot sequences, which share tasks with the test clips.

**How to read 80 to 150 mm for a hand nobody can see.** These wearers put their hands down in the same places sequence after sequence, and the training set holds other sequences of the same scenes, tasks and probably people. That is what an in-domain prior buys, and it is the whole of the gain. It is not evidence about footage from another rig, room or person. `run_clip.py`'s default prior is now this checkpoint (it keeps ARCTIC subjects 5 to 10 held out, so it is also valid there).

After the three fixes, parts of the final mean, median over clips: seen 35 mm, out-of-view fill 35, missed 6, ghost 2.

**Two checks on the ARCTIC-trained prior before replacing it (sweep 1's files, the prior rerun).** Fill-class mean joint error per clip, mm:

| | 01 O001 | 01 A004 | 02 A007 | 02 A005 | 03 A007 | 04 A005 | 04 A004 | 03 A004 | Median |
|---|---|---|---|---|---|---|---|---|---|
| As run (estimated up, estimated object poses) | 335 | 577 | 304 | 468 | 475 | 504 | 299 | 279 | 402 |
| True up direction given (diagnosis) | 346 | 631 | 302 | 464 | 468 | 505 | 319 | 278 | 405 |
| No object poses given | 429 | 537 | 458 | 373 | 321 | 519 | 224 | 150 | 401 |

- **Gravity is not why the prior loses on `01 A004`:** with the true up direction it is worse there, and nothing moves elsewhere. So the 1.7 bad-fit flag has nothing to switch in the prior; it stays unread.
- **Object poses do not help it and do not hurt it on the median, but single clips swing by up to 150 mm either way.** The prior's out-of-view answer on one clip is that unstable. A per-clip difference under about 150 mm on this class means nothing; only the 8-clip median and the count of clips are read.

### After sweep 1, fix 4: which frame the mesh is made from (5 Dec)

**What was wrong.** Sweep 1's two worst meshes (2.60 and 4.55 times the true size, poses 0.4 and 2 m off) are not a size error in SAM 3D and not the finder grouping objects, both of which I guessed first. The masks are right on most frames (drawn and checked). `run_meshes.py` took the frame with the largest mask, and on both clips that is the frame where SAM 2's track had leaked: onto the cutting mat (mask 25,334 px against a median of 2,008), and onto a second object with a hand across the first (28,034 against 17,146).

**Change.** The frame is now chosen among frames where the mask is one blob (90% of it in one piece), does not touch the image border and has no hand mask within 4 pixels; of those, the one at the 75th percentile of mask size.

**Protocol (written before the run).** The mesh step alone is rerun on the 8 sweep clips after sweep 2 finishes (it needs the GPU sweep 2 is using), with sweep 1's masks and depth. **Bar:** every matched object's longest side within 0.7 to 1.4 of true (sweep 1: 10 of 12 objects), and no object that was inside that range leaves it. The spec's own bar (within 5%) stays missed either way; this only removes the gross cases. Then object pose is rerun on the clips whose mesh changed.

**Result (fix 4).** Mesh step rerun on the 8 clips (`scratch/chain/meshfix/`). Objects matched to a true object by mask overlap of 0.4 or more, longest side estimated / true:

| | 01 O001 | 01 A004 | 02 A007 | 02 A005 | 03 A007 | 04 A005 | 04 A004 | 03 A004 (tuning) |
|---|---|---|---|---|---|---|---|---|
| Sweep 1 (largest mask) | 1.09, 0.82 | 0.94 | 2.60 | 4.55 | 1.11 | 1.26, 1.36 | 1.03, 1.11 | 1.25, 1.01 |
| New frame choice | 0.97, 1.07 | 0.96, 0.97 | 1.28 | 1.03 | 1.18 | 1.16, 1.13 | 1.00, 1.08 | 0.99, 1.38 |

**Bar met:** all 13 matched objects are within 0.7 to 1.4 (0.96 to 1.38), and none that was inside left. Seven are within 5%, the spec's own bar. Still wrong and not touched by this fix: the false tracks (the mat or table found as a 0.5 to 0.7 m flat object on three clips), which are the object finder's.

### Sweep 3: the 16 OakInk2 pilot sequences no fix was shaped on (5 Dec)

**What ran.** The whole chain (`scratch/sweep3.sh`, outputs `scratch/chain/sweep3/`), settings frozen before the run: footprint depth (fix 1), hands from boxes and the reach gate (fix 2), the prior trained on OakInk2 (fix 3), the new mesh frame choice (fix 4), the in-view lock rule (inactive, threshold 0). None of these 16 sequences was used to shape a fix; all 24 pilot sequences were held out of the prior's training. Still the same dataset as the prior's training data. All numbers below **[bench: 16 clips, one dataset]**. The 8 clips of sweep 1 and these 16 are different sets, so their numbers are not compared with each other here; every before / after below is inside this run.

**Steps.** 16 of 16 clips: 19 steps done, 0 failed, 0 blocked.

**Final hand error (mean joint error per clip, camera frame).** Median over clips 124 mm, mean 117, range 47 to 170. In view 103 (median), out of view 171.

**Where it comes from** (`eval_budget.py`; a class's part = its share of hand-frames x its mean error; median over clips):

| Class | Share | Mean error mm | Part of the final mean, mm |
|---|---|---|---|
| Seen (in view, observed) | 68% | 94 | 56 |
| Fill (out of view, prior) | 24% | 168 | 40 |
| Missed (in view, filled) | 6% | 154 | 7 |
| Ghost (out of view, observed) | 0% | 700 | 1 |

Seen hands are now the largest part, ahead of the fill.

**Each fix on these clips (in-run rows):**
- **Fix 1, footprint depth: bar not met here.** Observed frames, HaWoR as is to after stage 6: joint error 104 to 98 mm (median), wrist distance error 82 to 67. Better on 13 clips, worse on 3; on 01 A001 it went 101 to 130. On the 8 clips it was shaped on it gave 74 to 46 with none worse. The gain did not carry over.
- **Fix 2, hands from boxes.** 18 to 192 hand-frames placed per clip, joint error on them 54 to 292 mm (median 116); over 250 on 4 clips. The missed class is 7 mm of the final. No row in this run shows the chain without it.
- **Fix 3, the prior.** Out-of-view fill, wrist error: 286 mm with the constant to 164 with the prior (median); better on 15 of 16, worse on 03 A001 (153 to 199). Final mean over all frames: 174 to 124 (median), better on 15, 2 mm worse on 03 A001. In-view error got worse with the prior on 5 clips (01 A001 135 to 155, 04 A005 93 to 140, 03 A007 ff22 146 to 166, 03 A001 121 to 150, 02 A007 45d4 109 to 118): the prior also refills in-view gaps.
- **Fix 4, mesh frame choice: the 0.96 to 1.38 range did not hold.** 20 matched objects: 0.65 to 1.93 of true size, median 1.3, 3 within 5%. Most are 20 to 40% too big.

**Why seen hands are off: two things found, one not explained.**
1. *Seven clips with the task tag A007 put seen hands 16 to 25% too far* (wrist distance estimated / true on frames with 2D keypoints; the other nine clips: 0.92 to 1.11). Checked and ruled out: the camera intrinsics (detected keypoints against projected true joints about the image centre: slope 0.98 to 1.07 on 15 clips; the 16th, 04 A007 34a4, has 0.87 for the keypoints and for HaWoR alike and the largest distance ratio, 1.25, and is not explained), the given hand shape (bone lengths 0.98 to 1.04 of true; the A007 clips have the same shape values as A001 and A004), and the camera and object labels (true object points drawn on frames of two A007 clips, 03 A007 847b and 02 A007 45d4, sit on the objects; this does not check the hand labels themselves). What is measured: on those clips the detected 2D keypoints are spread 6 to 17% less than the true joints draw, so the footprint step pushes the hand away; HaWoR alone is also 83 to 114 mm too far there. The hands in those clips are curled round small tools. **Cause not established.** A palm-only footprint (wrist and four knuckles) is worse: 0.65 to 0.92 everywhere, because the detector's wrist is not MANO's wrist.
2. *Observed frames with no 2D keypoints.* 5 to 63% of a clip's observed hand-frames have a HaWoR hand but no keypoint detection. On 13 of 16 clips they are worse than the frames with keypoints; on 01 A001 and 03 A001 they are 204 and 599 mm against 52 and 32 (73% and 69% of them over 150 mm).
   - *Where the error enters:* in HaWoR. On those frames raw HaWoR is 131 mm (median over clips) and the chain's hands after the reach gate (`clip_s6b`) 117. Stage 6 makes them worse on 01 A001 only (131 to 200), which is also the clip where fix 1 was worse: the footprint factor carried to frames without keypoints is wrong there.
   - *Offline test on `clip_s6b`, no rerun, shaped on these 16 clips so not a clean result.* Each such frame is moved along its ray, hand size kept, to (a) the distance of the nearest frames in time that have keypoints, or (b) one constant per hand, the median distance of its keypoint frames. Error on those frames: 117 as is, 92 with (a), 89 with (b). Over all observed frames: 93 as is, 76 with (a) (better on 11 clips, worse on 1 by 3 mm), 71 with (b) (better on 10, worse on 3 by 7 to 14 mm). A constant does about as well as the neighbours, so HaWoR's distance on these frames carries little. Dropping them is worse: the missed class is at 154 mm.
   - **Proposed** as the next fix: rule (a). Clean test: the seen class on OakInk2 sequences outside the 24 pilot ones, hand branch only (the prior never moves an observed frame: checked, 0.0 mm on all 16, so its training set does not matter for this class).

**The object branch, by its own rows** (the hand split above does not see it):
- 4.1 object finder: of the 14 clips where something is truly handled, none of it is found on 4; a median of 1 in 2 found tracks matches no true object.
- 4.4 object pose: centre error median 165 mm; within 20 mm on 0% of frames (median), best clip 30%.
- 6.6 object refinement: about the same as 4.4 (171 mm); worse on 3 clips (04 A004 85 to 172, 04 A007 34a4 442 to 686, 03 A007 233b 334 to 417).
- 5.5 contact: precision 0.92, recall 0.19 (median).
- 1.1 camera path: the fitted scale from the estimated path to the true one is 0.82 (median), so the estimated path is about 20% too long on most clips; the meshes being 20 to 40% too big points the same way, link not tested. One clip (04 A007 a4cf) has scale 0.28 and gravity 27 degrees off; the bad-fit flag (1.7) did fire on it.
- 3.1 / 6.4 elbow: 130 mm from the body solve, 108 after the wrist tie (median).

**Ranking after sweep 3 (Proposed).**
1. Seen-hand distance (56 mm of 124): first the frames without keypoints (measured lead above), then the A007 group (cause not found).
2. Out-of-view fill (40 mm): the prior, already retrained; in-domain only.
3. Metric scale (camera path 0.82; meshes too big): feeds the object branch, not the hand number.
4. Object finder and object pose: far from their bars on every clip, and the slowest steps, but true object poses moved the hand number by 2 mm on sweep 1.

### After sweep 3, fix 5: observed hands with no 2D keypoints (5 Dec, Proposed)

**Change.** `hands_from_boxes.py --nokp_distance 1`: after the reach gate, an observed hand on a frame with no 2D keypoint detection is moved along its viewing ray to the distance of the nearest frames in time that have keypoints (interpolated between the two neighbours; the nearest one at the ends). Hand size and pose stay. Off by default.

**Protocol (written before the run).** 8 OakInk2 sequences outside the 24 pilot ones: `make_sample.py --per_scene 8` (the same size rule that picked the 24) minus the 24, so 2 per scene. Hand branch only: HaWoR, 2D keypoints, hand masks, stage 6 with footprint depth, Hands23, then `hands_from_boxes.py` twice, rule off and on. Scored on observed hand-frames with a true hand (mean joint error, camera frame), per clip. These sequences are in the prior's training set, which does not matter here: the prior never moves an observed frame (0.0 mm on all 16 sweep 3 clips). **Bar:** median over clips of the observed-frame mean error down by 10 mm or more, and no clip more than 5 mm worse. If met, the rule becomes the runner's default. Also reported, not part of the bar: the A007 ratio check on whichever of the 8 carry that tag.

**Result (fix 5): bar not met; the rule stays off.** 8 new sequences (`scratch/chain/sweep4/`), observed hand-frames with a true hand, mean joint error mm **[bench: 8 clips, one dataset]**:

| | 01 A007 3229 | 01 A001 9e46 | 02 A002 fd02 | 02 A004 43bb | 03 A007 7124 | 03 A001 1be0 | 04 A008 ff07 | 04 A001 604e | median |
|---|---|---|---|---|---|---|---|---|---|
| Rule off | 120 | 68 | 81 | 37 | 96 | 66 | 57 | 87 | 75 |
| Rule on | 115 | 57 | 80 | 37 | 92 | 59 | 57 | 96 | 70 |
| Frames without keypoints | 58% | 48% | 14% | 3% | 20% | 13% | 33% | 56% | |
| Distance estimated / true, keypoint frames | 1.20 | 1.00 | 1.19 | 1.05 | 1.17 | 1.07 | 1.03 | 1.19 | |

- Median down 5 mm (bar: 10), and 04 A001 is 9 mm worse (bar: none more than 5). Better on 5, same on 2, worse on 1. The offline gain on sweep 3's clips (93 to 76) was three times what the new clips show.
- **The too-far group is not the A007 tag.** Both new A007 clips are at 1.17 and 1.20, but so are 02 A002 and 04 A001 (1.19). Four of these 8 clips and seven of sweep 3's 16 read hands 16 to 25% too far; what they share is still not known.
- The rule's limit is visible on 04 A001: where the keypoint frames are themselves 19% too far, copying their distance to the other frames spreads the error.

**What this leaves as the largest part (Proposed):** the distance of seen hands on about half the clips, with or without keypoints. It is a bias in the frames that do have keypoints, so no rule that borrows from them can remove it.

### Object jitter (5 Dec): what was measured, and the tracker's protocol

**The issue (the user).** Objects shake in the overlay, including objects lying still. The overlay draws `obj_pose_s6.npz` (after the 6.6 smoothing).

**A number for it.** `pipeline/eval_obj_jitter.py`, all on every third frame: how far the drawn centre moves against its own mask from one step to the next (pixels, no truth needed), the second difference of the world centre, and with truth the world speed on steps where the true object does not move ("rest speed", should be 0).

**Measured on 4 sweep 3 clips [bench: 4 clips]** (03 A007 847b, 04 A004 76fd, 01 O001 8ec6, 02 A007 45d4):

| | Rest speed mm/step, median / 90th pct | Centre error mm |
|---|---|---|
| MegaPose as estimated | 4.5 to 20 / 21 to 110 | 61 to 242 |
| After 6.6 (what the overlay draws) | 0 to 1.8 / 9 to 21 | 58 to 277 |
| The true object on the estimated camera path (the floor) | 1.5 to 2.3 / 3.4 to 5.1 | |
| FoundationPose, Metric3D depth, true masks and meshes (2 Dec files) | 5.6 to 20 / 16 to 46 | 88 to 429 |
| FoundationPose, true depth, true masks and meshes | 1.3 to 11 / 3 to 44 | 5 to 906 |

- **The full search is the main source in MegaPose's raw poses:** steps that end on a full search (every 5th estimate) move 2.7 to 3.4 times as far against the mask as the refinement steps.
- **After 6.6 the median is zero (objects at rest are held) and what is left is the tail:** on one step in ten the object moves 9 to 21 mm, 3 to 5 times the camera path's own floor.
- **Item 3 (depth in the pose step) is not a lever with the depth we have.** Even with true masks and true meshes, FoundationPose on Metric3D depth is as shaky as MegaPose on colour (16 to 46 mm/step at the 90th percentile; the point tracker below gets 4 to 9 on the same clips). Its centre error is not compared here: those files cover all seven true objects, the chain's only the found ones. Metric3D's depth on an object's pixels changes by 1.5% from one frame to the next (median over 25 objects), which is 7 mm at half a metre. With true depth the same tool is steady and accurate where it keeps its track. So this row waits for steadier depth (a depth sensor on the rig, or a video depth model); not built into the chain.
- **Item 2 (mesh size): the size error is the depth scale error.** Over 25 matched objects on sweep 3, size is 1.29 of true (median) and Metric3D's depth on the object at the mesh frame is 1.20 of true; size over depth is 1.01. The rescaled depth and the as-is depth give the same (1.20, 1.21). The mesh is already sized from that depth, so there is no cheap switch: the fix is a right metric scale, and the chain has no source for one that is not also about 20% off on these clips (hands read 16 to 25% too far on half of them). Open.

**Item 1, built: `pipeline/obj_track.py` (Proposed).** Not the pose tool's own tracking: image points on the object are followed through the video and the pose is solved from them.
- One pose from MegaPose at the frame the mesh was made on (the object is whole and unoccluded there by the mesh step's frame choice).
- Corner points inside the object's mask are put on the mesh at that pose, followed frame to frame both ways (KLT, checked forwards and backwards), and dropped when they leave the mask or enter a hand mask.
- Each frame's pose is the one that draws those mesh points on their tracked pixels (PnP with outlier rejection, started from the previous pose). New points are added as old ones die. Too few points: no pose until MegaPose has an estimate to restart from.

**Protocol (written before the run).** Object branch only, reusing sweep 3's masks, meshes and MegaPose poses: `obj_track.py`, then `stage6_objects.py` as now. First the tuning clip (`scene_03__A004`), then the 16 sweep 3 clips. Scored with `eval_obj_jitter.py` after 6.6, against the current files. **Bar:** over the 16 clips, the median of the 90th-percentile rest speed at least halved and the median of the 90th-percentile image step at least halved; median centre error not more than 10 mm worse; object-frames with a pose before 6.6 at least 80% of MegaPose's. If met, the other session is asked to wire it into the runner.

**Changes made before the 16-clip run, on two sweep 3 clips (04 A004 76fd, 01 O001 8ec6), so those two are not clean.** (a) Free PnP lost the object 20 to 27 times a clip and the pose tool's restart is itself a jump: replaced by a least-squares fit held to the previous pose (`--prior`), and a reseed at the last pose when it still sits on the mask. (b) Starting from the single estimate nearest the mesh frame doubled the centre error on 04 A004 (97 to 206 mm): the start is now the estimate, within 30 frames of the mesh frame, nearest the others' median world position (`--clip`). Settings then frozen.

**Result (point tracker), after 6.6, median over the 16 sweep 3 clips [bench: 16 clips, one dataset; 15 have a matched object]:**

| | MegaPose then 6.6 (now) | Point tracker then 6.6 | Bar |
|---|---|---|---|
| Rest speed, 90th pct, mm/step | 12.7 | 3.1 | halved: **met** (lower on 15 of 15) |
| Image step, 90th pct, px/step | 12.9 | 7.3 | halved: **missed** (0.57; lower on 14, higher on 2) |
| Centre error, median mm | 177 | 155 | not over 10 worse: **met** in the median; over 10 worse on 3 clips, over 10 better on 9 |
| Object-frames with a pose, before 6.6 | 507 | 502 | 80%: **met** (99%) |

- Before 6.6 the tracker alone: rest speed 7.0 mm/step at the 90th percentile against MegaPose's 46; second difference of the world centre 9.6 against 117.
- The camera path's own floor is 4.0 mm/step at the 90th percentile, so after 6.6 a resting object is now steadier than the path (it is held).
- Tuning clip (`scene_03__A004`): rest speed 23.0 to 2.7, centre error 132 to 135, pose on 1,773 of 1,781 object-frames.
- **Worse:** 02 A001 6c42, centre error 435 to 1,133 mm (MegaPose is already 520 off there and nothing on that clip is truly handled; the tracker keeps a bad start). 03 A007 ff22 132 to 155, 04 A007 a4cf 157 to 181.
- **Not changed by this:** accuracy. Within 20 mm is still about 0% of frames; the tracker inherits MegaPose's start pose and the mesh's size.
- Cost: about 35 s a clip on CPU, after MegaPose. MegaPose is now only needed for the start and the restarts, so its stride could go up; not tested.

**Where the image-step bar was lost: in 6.6, not in the tracker.** The tracker alone is at 6.1 px; 6.6 on top takes it to 7.3. The step was built to tame MegaPose's jumps (rotation picking, 9-frame smoothing, holding at rest); on poses that are already steady it moves them against the pixels. `stage6_objects.py --light N` was added: outlier drop, gap fill and an N-frame smoothing only. Picked on the sweep 3 clips, so checked again below.

**Both variants, all frames, medians over clips [bench]:**

| | Image step p90, px | Rest speed p90, mm/step | Centre error, mm |
|---|---|---|---|
| *Sweep 3, the 14 clips the tracker was not adjusted on* | | | |
| MegaPose then 6.6 (now) | 11.7 | 12.1 | 190 |
| Tracker then 6.6 | 6.4 | 2.9 | 155 |
| Tracker then 6.6 `--light 3` | 5.6 | 6.0 | 156 |
| *Sweep 1, 7 clips, every setting frozen* | | | |
| MegaPose then 6.6 (now) | 11.9 | 11.5 | 114 |
| Tracker then 6.6 | 10.2 | 5.0 | 128 |
| Tracker then 6.6 `--light 3` | 8.0 | 8.3 | 128 |

- Image step is lower with the tracker on 13 of 14 and 7 of 7 clips (light), 12 of 14 and 7 of 7 (full 6.6).
- **The frozen check is weaker than the first run.** On sweep 1 neither variant halves either number (image 0.67 and 0.86 of now; rest 0.72 and 0.43), and the median centre error is 14 mm worse (better by over 10 mm on 5 or 6 clips of 7, worse on 1 or 2).
- The two variants trade: full 6.6 holds resting objects stiller in the world; light follows the pixels more closely, which is what the overlay shows.

**Verdict (Proposed).** The tracker cuts the shake on nearly every clip, by a third to a half; the bar of half is met on sweep 3 and missed on sweep 1. Accuracy is unchanged within the spread. Proposed: `obj_pose_track.npz` as the input of 6.6, with `--light 3`. Not wired in: `run_clip.py` is the other session's file, so the runner's overlays still shake. Row 5.5 (contact) has not been recomputed with tracked poses. Before / after overlays for two clips are in `outputs/jitter/` (not in git; "after" is the tracker with `--light 3`).

### Object jitter, second pass: the hand-masked mask fit after the tracker, and arm tracks dropped (5 Dec)

**Why (the user, from the overlays).** Object points sprayed over a hand on 03 A007 847b; the toothbrush on 04 A004 76fd drawn beside its mask; "add the hand masking".

**What was already there.** `pipeline/object_mask_fit.py` (written in another session of this worktree, commit `d2e3a62`): one solve per object over the whole clip that fits the mesh's size and path to its SAM 2 mask, leaves out everything under a hand mask, and starts at the depth map's distance. It had been run on one clip. It was not in the tests above.

**Chain tested.** MegaPose, then `obj_track.py`, then `object_mask_fit.py --hand_masks --depth` reading the tracker's poses, then the new `pipeline/obj_drop_arms.py`: a found track is dropped when its mask touches a hand mask and the image border together on 40% of frames (a sleeve or forearm; the hand masks cover the hand only), or touches a hand on under 5% (never handled).

**Result, all frames, medians over clips [bench]** (not a clean test: the tracker was adjusted on two sweep 3 clips, the arm thresholds were read off sweep 3, and which clip the mask fit was tuned on is not recorded):

| | Image step p90, px | Rest speed p90, mm/step | Centre error, mm |
|---|---|---|---|
| *Sweep 3, 15 clips* | | | |
| MegaPose then 6.6 (the runner now) | 12.7 | 12.4 | 184 |
| Tracker, 6.6 `--light 3` | 6.2 | 5.8 | 156 |
| Tracker, then mask fit | 5.8 | 1.8 | 144 |
| *Sweep 1, 7 clips* | | | |
| MegaPose then 6.6 | 11.9 | 11.5 | 114 |
| Tracker, 6.6 `--light 3` | 8.0 | 8.3 | 128 |
| Tracker, then mask fit | 7.0 | 4.2 | 67 |

- Against the runner now, the tracker plus mask fit has a lower image step on 14 of 15 and 7 of 7 clips, and a centre error over 10 mm better on 11 and 6, worse on 3 and 1.
- **The toothbrush clip (04 A004 76fd):** centre error 173 to 43 mm; drawn on its mask (frame checked). The mat track there is dropped as an arm.
- **Arm filter:** 6 tracks dropped over the 22 clips. On sweep 3 it removes 5 of the 14 false tracks and no true one; 9 false tracks stay.
- **Not fixed: the points over the hand on 03 A007 847b.** The masks on that clip are right (drawn and checked). The clothespin's mesh is 2.2 times too long, the fit's size factor only moves it to 0.82 of that, and while it is held nearly all of it is under the hand masks, where the fit has nothing to hold it. That is the mesh size (the depth scale) again, plus a size prior that keeps the factor near 1.

**Proposed.** The object branch becomes MegaPose, tracker, mask fit, arm filter. Not in the runner (`run_clip.py` is the other session's). Next for the held-object case: let the size factor move further when the mask says so, and tie a held object to the hand.

### Hands sized to their SAM 2 masks (5 Dec): `pipeline/hand_mask_size.py`

**Why (the user, from the overlays).** "Fix the hand sizing. Scale the mesh so its overlay matches the same scale as the SAM mask." Nothing in the hand chain reads the hand's mask.

**What it does (Proposed).** Runs after `fit_mano_joints.py`, on CPU, about a minute a clip.
- **Measure.** Per hand per frame: the mesh's outline against the hand's mask, both cut at the mesh's wrist line (the mask runs on down the wrist, the mesh stops). A scale about the hand's centre and an image shift are searched together for the most overlap.
- **Resize.** The scale, smoothed over time, moves the hand along its camera ray (distance / scale); the shift moves it sideways. The hand's shape, rotation and finger pose stay. Then it measures again and stops when the scale left over is within 3% of 1.
- **Frames with no measure** take the change of measured frames up to 30 frames either side; farther away it fades to nothing in 15 frames.
- Downstream, `wrist_body_tie.py` and `contact_labels.py` were rerun on the moved hands for the overlays.

**Result on the two overlay clips [bench: 2 clips, the ones it was built on, so not a clean test]:**

| | 04 A004 76fd | 03 A007 847b |
|---|---|---|
| Hand-frames measured (left, right) | 318, 453 | 521, 637 |
| Mask / mesh size, 10th to 90th pct, before | 0.91 to 1.06 | 0.92 to 1.18 |
| after | 0.97 to 1.03 | 0.96 to 1.03 |
| Overlap of mesh and cut mask as drawn, median (left, right), before | 0.74, 0.75 | 0.66, 0.70 |
| after | 0.77, 0.79 | 0.73, 0.77 |
| Mesh centre off its mask's best fit, median px, before | 10, 6 | 11, 11 |
| after | 1, 1 | 3, 3 |
| Joint error against truth on measured frames, mean mm | 41 to 49 | 82 to 67 |
| Drawn distance / true, median, measured frames | 1.02 to 1.06 | 1.18 to 1.15 |
| Hand centre's second difference, mm per frame squared | 1.3 to 1.4 | 1.4 to 1.4 |

- **The size error was smaller than the offset.** At the median the meshes were already within 4% of their masks' size; the spread (one frame in ten off by 9 to 18%) and a 6 to 11 px sideways offset were what showed.
- **Matching the mask is not the true distance.** A mesh the size of its mask sits about 5% (A004) and 15% (A007) farther than the true hand, a steady ratio along each clip (fitted size over distance error 0.90 to 0.96 and 0.83 to 0.90 per 30-frame stretch of whole-hand frames). So on the A004 clip the step costs 8 mm of joint error, and on the A007 clip it helps only because the hands there started 18% too far with a wide spread. Not explained. It fits the 5 Dec note that detected keypoints on A007 clips are spread 6 to 17% less than the true joints: either the given hand shape is bigger than the hand in the picture, or the truth is off on those clips. Open.
- **Two things that went wrong on the way.** (1) With pixels under object masks left out of the comparison, a tablecloth the finder had tracked as an object let the mesh grow 30 to 40% for free wherever the hand lay on it; outline over an object now costs half, and dropped tracks and masks over 8% of the image are not objects. (2) Holding the first measured scale back over 60 unmeasured frames drew a hand 20% too big; the change now fades instead.
- **Every masked frame, not only the ones the fit accepted.** Overlap as drawn, median: 0.74 to 0.77 and 0.75 to 0.79 (76fd, left and right), 0.65 to 0.72 and 0.70 to 0.77 (847b). Frames under 0.5: 3 to 2 and 11 to 7; 153 to 33 and 27 to 11.
- **Masked but never measured** (fitted overlap under 0.5): 1% of masked frames on 76fd; 8% (left) and 4% (right) on 847b, mostly the left hand over the rack, frames 125 to 133 and 169 to 202, where the mask is ragged.
- **Not fixed.** A hand with no mask on a frame is only changed near a measured frame: the placed right hand at 76fd frame 90 (blurred, no mask) still sits beside the hand; 847b frames 203 to 219 left. A mesh drawn where there is no hand (847b frame 140 right, frames 840 to 900 left, behind the other arm) is untouched. Held objects still spray.
- **Downstream.** Hand-frames labelled in contact: 92 to 80 and 174 to 119 (the hands moved, the objects did not). Wrist tie, arm-frames where the wrist is out of the arm's reach: 376 to 718 of 1,248 on 76fd (hands moved farther), 327 to 290 of 2,062 on 847b; wrist gap before the tie 44 to 56 and 27 to 48 mm.
- **Not run:** the runner (`run_clip.py`) does not call it. The other 14 sweep 3 clips were run later the same day (next paragraph); the 6 sweep 1 clips outside sweep 3 have not been run.

**The same step on the 14 sweep 3 clips it was not built on (5 Dec) [bench: 14 clips, one dataset].** Settings unchanged, with one difference in the inputs: these clips have no `obj_pose_fit3_kept.npz`, so the list of kept object tracks came from `obj_pose_fit_track_kept.npz`. Mask / mesh size after: 0.96 to 1.07 at the 10th and 90th percentile on every hand. Mean joint error on measured frames, median over clips: 91 to 67 mm, better on 12, worse on 2 (27 to 41 and 38 to 43). Over all frames: 134 to 110 mm. The sized hands still sit 5 to 20% farther than the true hands (distance / true on observed frames, median per clip, all 16 clips).

### Hand distance from a depth map, hand size from the mask (5 Dec): `pipeline/hand_depth_scale.py`

**Why (the user, after the sized overlays).** "The mesh doesn't fix depth, but at least it is the right scale now. Use the depth model to estimate distance, then scale the hand from that." A mask fixes size over distance only: a hand 10% bigger and 10% farther draws the same. `hand_mask_size.py` takes the size from the given hand shape and lets the distance follow. This step does the reverse.

**What it does (Proposed, not in the runner).** Runs after `hand_mask_size.py`, on CPU, seconds per clip.
- **Measure.** On each measured hand-frame, over the pixels inside both the mask and the mesh outline (each shrunk 7 px): the median of depth map / depth of the mesh's visible surface.
- **One factor per clip.** k is the median of those over the clip, both hands together. A hand does not change size, and the depth map's error at the hand changes from frame to frame (10th to 90th percentile of the per-frame ratio is about 0.9 to 1.1 of its median on the steadier clips and 0.85 to 1.3 on the worst), so a per-frame factor would make the hand pulse in depth.
- **Apply.** Every hand on every frame is scaled by k about the camera centre: k times as far and k times as big. The clip gets a new field `hand_scale` (2,); vertices = `hand_scale` x MANO(transl 0) + `hand_transl`, applied in `render_compare.clip_vertices`. The drawing does not change: the largest move of a projected vertex is 0.0000 px on all 16 clips [bench].
- **Depth source is a slot.** `--depth` takes any file in `depth_metric3d.npz`'s layout.
- **Limit of the new field.** Only `clip_vertices` (the overlay and `hand_mask_size.py`) applies `hand_scale`. Steps that work out joints from the MANO parameters themselves (`stage6_hands.py`, `fit_mano_joints.py`, `fill_baselines.py`, `mano_torch.check_clip`) do not; they all run before this step. `hand_joints` in the output is already scaled, so `contact_labels.py` and `wrist_body_tie.py` see the scaled hand.

**Result with Metric3D as the depth source, 16 sweep 3 clips [bench: 16 clips, one dataset; observed hand-frames; truth read only to score]:**

| | Before (mask-sized, given shape) | After (Metric3D distance) |
|---|---|---|
| Hand distance / true, median per clip, median over clips (range) | 1.14 (1.05 to 1.20) | 1.24 (0.96 to 1.46) |
| Mean joint error per clip, median over clips | 78 mm | 113 mm |
| Clips better / worse | | 3 / 13 |

- k runs from 0.84 to 1.25 over the clips (median 1.10). Within a clip, k from the first half and from the second half differ by 0.03 to 0.26 (median 0.06).
- The three clips where the error falls: 04 A004 76fd (54 to 48 mm) and 01 O001 8ec6 (44 to 42), where k is 0.99 and little moves; and 01 A008 4aef (100 to 68), which is two errors cancelling, not a success: Metric3D reads 0.83 of true there and the sized hands were 8 to 22% too far, and the two hands' own factors disagree (0.70 and 0.88).
- Left and right hands give k values 0.00 to 0.18 apart (median 0.04 over the 16 clips). That gap is the error bar on k from this depth map.
- On the two overlay clips. 76fd: k 0.987; arm-frames out of reach 718 to 646 of 1,248; contact hand-frames 80 to 85. 847b: k 1.253; joint error 76 to 186 mm; out of reach 290 to 839 of 2,062; contact 119 to 364. More contact on 847b is not a sign it is right: the objects there were sized and placed from the same depth map, so hands scaled to it land on them.
- **Not adopted.** The step does what it says; Metric3D is not a good enough ruler.

**Why: Metric3D's scale is wrong by a different factor on each clip** (`pipeline/analysis/depth_vs_truth.py`) [bench]:
- At the objects' truth-prompted masks, against the true object surface (12 clips that have them): Metric3D / true is 0.83 to 1.34 per clip, median 1.14; 3 of 12 within 7%. The object labels are the ones checked by drawing on two A007 clips.
- At the hand masks, against the true palm joints less 1 cm: 0.86 to 1.52 per hand (16 clips). Shrinking the mask 15 px instead of 7 changes this by 0.02 at most, so it is not background leaking in at the edge.
- `depth_metric3d_rs.npz` (rescaled per frame against feature tracks), run through the step on the two overlay clips only: 76fd k 0.937, joint error 54 to 35 mm, distance / true 0.99; 847b k 1.246, 76 to 183 mm, the same failure as without the rescale. Not run on the other 14.

**Depth sources that might do better (Proposed; the list as written before any was run, so the ordering was a guess [est]. Items 1 to 3 have since been run on these clips: see "Three more depth sources" below. Items 4 to 6 have not).** All would be scored with `depth_vs_truth.py` on the 16 clips against Metric3D's 0.83 to 1.34 at the objects.
1. **MoGe-2.** Reported to give clean relative geometry and sharp edges on thin foreground things such as hands; takes the known field of view. Its code is already on the box (`src/wuji-ego-mint/third_party/MoGe`, `v2.py`); only the weights are missing. Cheapest to try.
2. **UniDepthV2.** Takes the camera intrinsics directly, as Metric3D does.
3. **Depth Pro.** Sharp boundaries, which helps at the hand's edge; its metric scale leans on focal length, so its close-range scale may wander per clip as Metric3D's does.
4. **A video depth model** (for example Video Depth Anything) for the frame-to-frame flicker, which is a separate fault from the scale. It gives steady relative depth; the scale still has to come from elsewhere.
5. **The known hand as the scale**, with whichever model has the best relative depth: see the lead below. On the numbers so far the hand of measured shape is the better ruler (1.05 to 1.20 of true against 0.86 to 1.52).
6. **A depth sensor or stereo pair on the head rig**, if depth has to be right: on DexYCB the recorded sensor depth agreed with the labels to 1 to 2% [bench, see "Object pose with real sensor depth"].
- Not expected of any single-image model: absolute distance within about 5% at this range [est].

**A lead, not a result: the hand as the ruler for the depth map [calc from the two bench measures above].** The direct comparison first: the known-shape hand sized to its mask is 1.05 to 1.20 of the true distance per clip; Metric3D at the same hands is 0.86 to 1.52. Dividing Metric3D's reading at the objects by k (the hand's size from its mask and its given shape, against the depth map) brings Metric3D / true at the objects from 0.83 to 1.34 down to 0.91 to 1.21, median 1.03, 10 of 12 clips within 7% (was 3). The outlier is 03 A007 233b (1.32 to 1.21), where k differs most between the halves of the clip (0.26). So on this evidence the hand of known shape fixes the depth map's scale, not the other way round. Object mesh size and object distance both hang on that scale (item 2 of the jitter work: size 1.29 of true, depth 1.20). Not yet applied to the objects. Read it as a lead: the 7% line was picked after seeing the numbers, and the hand and object medians come from different frames of each clip. (The table is now made by `pipeline/analysis/depth_scale_table.py` from the two scripts' outputs; same numbers.) MoGe-2 and UniDepthV2 show the same thing, below; Depth Pro less so.

**Three more depth sources: MoGe-2, Depth Pro, UniDepthV2 (5 Dec, asked for by the user) [bench: the same 16 clips].** `box/components/depth/save_depth_cand.py --model moge2|depthpro|unidepth`. Each is given the true camera (MoGe-2 the field of view, Depth Pro the focal length, UniDepthV2 the intrinsics). They run in the sam3d environment with their code beside it on the filesystem (`$XRAY_FS/depthcand/py`: Depth Pro, UniDepth and MoGe's pinned `utils3d`, installed with `pip --no-deps --target`; MoGe is the copy that came with MINT). Each writes `depth_<model>.npz` in the sweep 3 clip folders. Frames: Metric3D every frame; MoGe-2 every frame on the two overlay clips and every 2nd on the other 14; Depth Pro and UniDepthV2 every 2nd on all 16. Tables from `pipeline/analysis/depth_vs_truth.py` and `depth_scale_table.py`.

| | Metric3D | MoGe-2 | UniDepthV2 | Depth Pro |
|---|---|---|---|---|
| Depth / true at the hands, per clip (median over clips) | 0.89 to 1.48 (1.28) | 0.98 to 1.84 (1.37) | 1.09 to 1.48 (1.31) | 0.93 to 1.54 (1.16) |
| Depth / true at the objects, 12 clips (median) | 0.83 to 1.34 (1.14) | 0.90 to 1.60 (1.27) | 1.04 to 1.41 (1.17) | 0.93 to 1.56 (1.11) |
| k from the step (median) | 0.84 to 1.25 (1.10) | 0.91 to 1.48 (1.26) | 0.95 to 1.39 (1.13) | 0.94 to 1.16 (1.05) |
| k, first half against second half of a clip: median, largest | 0.06, 0.26 | 0.10, 0.39 | 0.08, 0.19 | 0.08, 0.27 |
| Hand joint error after the step, median over clips (before: 78 mm) | 113 mm | 188 mm | 147 mm | 89 mm |
| Clips better / worse | 3 / 13 | 1 / 15 | 1 / 15 | 3 / 13 |
| 76fd, joint error (before: 54 mm) | 48 | 229 | 83 | 138 |
| 847b, joint error (before: 76 mm) | 186 | 278 | 135 | 99 |
| Objects after dividing by k: depth / true (median) | 0.91 to 1.21 (1.03) | 0.87 to 1.14 (0.98) | 0.97 to 1.24 (1.06) | 0.93 to 1.48 (1.09) |
| ... clips within 10% of true, before and after dividing | 3, 11 of 12 | 3, 9 | 2, 10 | 4, 9 |

- **None beats the hand of known shape.** The mask-sized hand is 1.05 to 1.20 of the true distance per clip; the best model, Depth Pro, is 0.93 to 1.54 at the same hands, and the step with it takes the error from 78 to 89 mm. The step stays off.
- **Depth Pro is the best of the four as a ruler, and the one that agrees most with the mask-sized hand:** its k is 0.94 to 1.16, median 1.05. It is not steady within a clip: on 76fd k is 1.01 in one half and 1.28 in the other, and that clip goes from 54 to 138 mm.
- **All four read these scenes too far at the median clip** (1.16 to 1.37 at the hands, 1.11 to 1.27 at the objects). Close-range, look-down tabletop views from a head camera are a common weak spot, not one model's.
- **MoGe-2's scale moves most.** On 76fd it has the hand right (0.96 to 1.08 of true) on frames with the cup in view and 1.3 to 1.6 on frames that are mostly flat tabletop; the whole image's median depth goes from 0.56 to 1.01 m over the clip while Metric3D's stays within 0.53 to 0.75. Checked that it is not the call: half or full precision, and the field of view given or left to the model (it estimates a focal length of 563 to 665 px against the true 606), move the image's median depth by 0 to 10%, not 30 to 60%. Its depth edges at the hand are sharper than Metric3D's (one sheet of three frames looked at).
- **The ruler lead holds on three of the four.** Dividing by k brings Metric3D, MoGe-2 and UniDepthV2 to within 10% of true at the objects on 9 to 11 of 12 clips (from 2 or 3). For Depth Pro the gain is smaller (4 to 9): where it is wrong at the objects (1.41 to 1.56 on the three 03 A007 clips) it is much less wrong at the hands (1.15 to 1.54), so the hand does not carry its error.
- Not run: `moge-2-vitl-normal`, video depth models, Depth Anything 3.

**Three readings of the hand's distance, and they do not agree. Open.**
- The dataset's hand truth.
- The mask with the given shape: 5 to 20% farther than truth on every clip.
- Metric3D's hand reading relative to the truth-labelled objects in the same clip: 0 to 27% farther than truth (median about 7%).
- The second and third agree with each other to about 7% on 10 of 12 clips, which is what the ruler result above says in other words. Either the hand truth (or the given shape made from it) is 5 to 20% off on these clips, or Metric3D reads a hand farther than the object beside it and the mask-sized hand is off by a similar amount for another reason. Drawn on frames of 847b, the true joints run past the fingertips of the hands in the picture (frames 100, 300); on 76fd they overshoot less (frames 200, 520). That is one clip each and could also be the 6 to 11 px offset noted under stage 6.

**Proposed next, in order:**
1. A depth source that beats the known-shape hand (distance / true 1.14 at the median clip, 1.05 to 1.20 across clips). Four monocular models have now failed that, Depth Pro by the least, so the likelier sources are a depth sensor or stereo at capture.
2. Apply 1/k to the object branch (mesh size and depth-in-pose) and score with the object evals.
3. Settle the three-readings question on one clip with the dataset's own hand vertices drawn on the frames.
4. For a capture without a given hand shape: measure the wearer's hand once. On these clips a known hand is a better ruler than the depth model by a wide margin.

### Object tracks cleaned, and resting objects held still (5 Dec): `clean_tracks.py`, `obj_rest_pose.py`

**Why (the user, four faults in the scene 3 overlay, 03 A007 847b).** (1) At the start the rack's outline takes in a patch of cloth and its points spread over it. (2) At frame 136 the black box's points cover only the part right of the clothespin lying across it. (3) A cube floats by the hand. (4) A cube sits on the flask.

**Causes, read off the masks [bench: this one clip].**
- *Sloppy seeds.* `discover_objects.py` seeds SAM 2 with the hand-object detector's mask. The rack's seed (frame 54) is 51,005 px against 17,000 to 28,000 for the rack elsewhere: rack plus cloth. Track 2's seed (frame 309) is the tube and the box in one mask; that track is the black box until about frame 300 and the tube after, and its mesh is a 10 cm cube. That is faults 1 and 3, and the cube in fault 4.
- *The wrong duplicate was kept.* Tracks 2 and 4 share masks from frame 330; `obj_drop_arms.py` kept the earlier index (the cube) and dropped track 4, which had the tube-shaped mesh.
- *SAM 2 cannot tell the glass tube from the glass flask.* With the tube out of view (frames 510 to 600) the tube's mask sits on the flask. Seeding SAM 2 on the flask does not separate them either: that track follows the tube whenever the flask is out of view. Fault 4.
- *The fit follows a shrinking mask.* The box's mask drops from 20,000 px to 5,500 to 10,000 when the clothespin, a hand or the sleeve is over it (hand masks cover the hand only). The fitted box shrinks into what is left and its world centre wanders 5 cm, though the true box moves under 0.2 mm a frame at the 95th percentile. Fault 2.

**What was built (all Proposed, not in the runner).**
- `box/components/sam2/clean_tracks.py`, after `discover_objects.py`. Keeps the number and order of tracks, so the existing meshes and start poses still line up. Four repairs:
  1. *Chimera.* A track that is one other track for part of the clip and a second one for another part is dropped.
  2. *Already there.* A place where the track rests untouched is cut out of it if the seed was not at that place and the thing at that place, followed on its own by SAM 2, is at the same place 60 or more frames before the track first rested there or after it last did. The place is carried between frames through the depth map and the camera path (checked: the flask's place from frames 0 to 90 lands on it at frames 510 to 600 with 73 to 80% overlap, 8 to 13 px off centre).
  3. *Re-seed.* SAM 2 is run again from the track's own mask on its most ordinary clean frame; kept only if it agrees with the old track.
  4. *One pixel, one object.* Shared pixels go to the track that is smaller on that frame.
- `pipeline/object_mask_fit.py --others_occlude 1` (off by default): another object's mask over this one is treated as a hand mask is, a cut and not an edge.
- `pipeline/obj_rest_pose.py`, after the mask fit. One pose for an object for as long as that pose explains its masks, where "explains" looks one way only: at most 15% of the frame's mask outside the drawn object. An occluder can only take mask away, so drawn object without mask over it is allowed. It ends by removing any pose its own mask speaks against (more than half the mask outside the drawn object), and any pose of a moving object carried out past its last mask.

**Result on the clip [bench: one clip, the one it was built on; frames looked at are named].**
- *Clean-up.* Track 2 dropped (track 3 on 35% of its frames, then track 4 on 59%). Rack re-seeded from frame 136: largest mask 59,749 to 31,117 px. Flask cut out of the tube's track (the thing there is at that place on 64 sampled frames outside the track's stay). The clothespin lying on the box and the tube held still over the lamp were tested and left alone (0 frames each).
- *Rest poses.* Rack and black box: one pose each for all 1,031 frames. Clothespin: one pose on frames 0 to 258 and on 876 to 961.
- *Poses not drawn.* `obj_rest_pose.py` ends with a sweep over every frame. The tube loses its pose on 104 frames where more than half of its mask lies outside the drawn tube (mostly 318 to 397, while it is held) and on 486 frames with no mask that are not inside a short gap; it keeps 444. The clothespin loses 5 and 118.
- *The four faults, on frames cut from the final video (10, 136, 230, 380, 480, 600, 628, 690, 840).* Frame 10: rack outline and points on the rack. Frame 136: box points on both sides of the clothespin. Frame 380: no cube, and no tube drawn either (outline only). Frame 480: tube points on the tube. Frame 600: nothing drawn on the flask.
- *Against truth, per object, nearest true object's centre, before and after the rest step:* clothespin 160 to 149 mm, rack 237 to 238, box 218 to 218, tube 591 to 593. So the pictures got better and the metric centres did not move: the scale is still Metric3D's. The jitter script's single figure (225 to 240 mm) is not like for like: the cube track is out of it and the tube track is in.
- *Movement.* Resting objects, 90th percentile: 6.0 to 0.0 mm a step. Image step at the 90th percentile 14.7 to 16.6 px (worse; not broken down by object).
- *Rack size.* The rack's mesh draws 11 to 17% wider than its mask on frames that show it whole. The one-way test cannot object to a mesh that is too big.
- *Other objects as occluders (`object_mask_fit.py --others_occlude 1`):* tried against 0 on the cleaned masks, then the rest step. Centres 142, 254, 218 mm with it and 149, 238, 218 without (clothespin, rack, box). No gain shown, so the default is 0 and the final video uses 0. The box was fixed by the rest step, not by this.
- *An earlier version of repair 2 was wrong* and is not kept: "at this place and somewhere else at once" also cut the clothespin where it lay on the box and the tube while it was held still, because a long object's far end counts as "somewhere else".

**Still wrong on this clip.**
- The tube while held (frames 318 to 397) has no pose: the fitted one sat across the fingers, off its mask, and is now removed instead of drawn. Its start poses come from the tracker run on the old masks.
- The tube's points bunch at the picture's top edge on a few frames where only its tip shows (around frames 180 and 690).
- The flask, the lamp cap and the test tube's contents are not objects: nothing handles them directly.

**Not done.** Only this clip was run. `clean_tracks.py` takes about 10 minutes on it (one SAM 2 pass per resting place judged and per re-seed). Meshes and start poses were not remade from the cleaned masks. Thresholds (70% inside, 60 frames, 15% outside, 4 cm) were set on this clip.

### Objects turned the way their masks show them (5 Dec): `pipeline/obj_shape_match.py`

**Why (the user, scene 3).** At the first grasp the tube's points lie flat while the tube stands in the rack; while it is held it was not drawn at all (previous section). The user's plan: the masks are there for every frame, so put the points where the mask's shape says; for hidden parts, use the frames before and after and what the object is moving with.

**Cause.** The mask fit keeps an object's direction near the pose estimator's guess and only moves and resizes it. For the glass tube that guess is wrong and nothing corrected it.

**What it does (Proposed, not in the runner).** Before `object_mask_fit.py`. On every frame with a mask the mesh is drawn at 120 directions times 4 turns about its long axis; the score is the overlap of drawn outline and mask, with drawn pixels under a hand or another object not counted against it. A frame takes the best direction only if it clearly beats the start pose. An object whose start poses already draw its masks is not touched. 32 s on this clip.
- **First run, wrong:** every object was matched. The rack and the box were already fine, an outline alone can match them turned the wrong way, and the rack came out 3.9 times too big with its centre 345 mm off (238 before). The gate on already-good objects was added after that.
- The fit after it runs with `--others_occlude 1`, so the tube's points under the rack or the clothespin are not counted against it.
- `obj_rest_pose.py --before_first 1` (new) is meant to carry an object's first pose back to frame 0, riding with the object that hides it. **It did nothing on this clip:** the tube already has a (poor) pose at frame 0 from a sliver of mask seen through the rack, so there is no "before the first pose". Not fixed.

**Result on the clip [bench: one clip, the one it was built on].**
- Outline overlap with the mask, start pose to best direction (median): tube 0.42 to 0.61 (turned on 329 of 506 masked frames), clothespin 0.61 to 0.86 (549 of 773). Rack 0.82 and box 0.77: left alone.
- Tube frames whose pose its own mask speaks against: 104 to 7. Tube frames with a pose: 444 to 568. Tube centre against truth 593 to 350 mm; clothespin 149 to 138; rack 238 to 234; box 218 to 216.
- Frames cut from the video. 160, 180, 200: the tube's points stand upright at its tip and along it as it leaves the rack. 240, 290, 330, 380: points along the tube, both sides of the clothespin at 380. 690: tube upright at the rack.
- The tube's mesh is now 1.52 times its made size (it was 1.04): the size step grew it to its masks.

**Still wrong.** The tube is not drawn in the rack before frame 150. The clothespin is one rigid piece: it does not open when the hand squeezes it (asked for by the user, not built). The tube's points are a block wider than the tube.

### A hinged object opens with its mask (6 Dec): `pipeline/obj_hinge.py`

**Why (the user, scene 3).** The wooden clamp (called the clothespin above) is squeezed open twice, to take the tube and to let it go, and was drawn as one rigid piece.

**What it takes.** Three things: the mesh split into two parts at a hinge, one opening angle per frame, and an overlay that draws the lever turned by that angle. A fourth turned out to be needed first: the clamp's pose was end for end on most held frames, and an open shape cannot be laid on a mask from the wrong end.

**What it does (Proposed, not in the runner).** Last step, after `obj_drop_arms.py`.
- **Hinge from the mesh.** The points are viewed from the side, turned about the long axis until the most empty space shows inside the outline. A gap that is wide at one end and narrow at the other is the wedge between two arms; its narrow end is the pivot. The clamp: lever 1,478 of 4,000 points, pivot 31 mm from the middle, wedge 25° [bench]. The tube has no such gap and stays rigid; the rack and the box are not long enough to be tried.
- **Angle from the mask.** Per frame the two parts are drawn filled, at full picture size, and nudged to the mask: first shut, each of the four ways round; then with the angle free. A frame reads as open only if the open drawing beats the best shut one, the gap it leaves between the jaws is see-through in the picture, and both jaws lie on the clamp's own mask.
- **Over time.** An opening needs 3 readings close together; gaps of up to 10 frames between readings are filled; everything else is 0. Hidden jaws are drawn shut, never guessed open.
- **Which way round.** A shut clamp draws nearly the same turned end for end, so the mask cannot say. Each fitted frame keeps its best shut pose all four ways round; one is picked per frame so the clamp does not turn over between frames, and the frames read as open fix which end is the jaw. Stretches where the clamp keeps one pose are turned as a whole.
- New fields in the poses file: `joint_part`, `joint_point`, `joint_axis`, `joint_angle`, `joint_read`. `render_chain.py` and `obj_sheet.py` draw the lever turned (orange in the video). `render_chain.py` now writes H.264.

**Three first tries that failed, and why.**
- The comparison window was sized to hold the whole clamp and shrunk to 320 px, which made the jaw gap about 6 px; no opening beat the shut drawing. Now a window round the mask at full size.
- With the pose the wrong way round the open shape cannot line up. Hence the four ways round.
- Every pixel under a hand or another object's mask was excused, 68% of the window on the squeeze frames, so the shut drawing was never penalised for covering the gap where the rack shows through. Now an object whose centre is 5 cm or more behind the clamp does not excuse.

**Result on the clip [bench: one clip, the one it was built on].** Truth has the clamp as two parts (`O02@0203@00001`, `@00002`); the angle between them is the check. The fit reads no truth, but two settings were chosen with it in view: the both-jaws-on-the-mask test was added after a false opening on 855 to 857, and the depth range (the fit may move the clamp 15% nearer or farther, not 3%) was picked on the direction error (centre 157 against 150 mm). The gain, angle and gap thresholds were set before the angle was compared.
- **First squeeze: read.** Drawn open on frames 332 to 348, up to 14°; truth is 15 to 18° on 335 to 360. It closes about 12 frames early: from about 350 the see-through test fails. Likely cause, not checked: the tube is between the jaws by then.
- **Second squeeze (truth 14 to 20° on about 725 to 775): not read.** On 724 to 752 one jaw is under the left hand. On 756 to 772 the open drawing beats the shut one by 0.06 to 0.08 at 10 to 15°, but the see-through test fails (2 to 15 px, 25 needed). First written here as "SAM 2's mask has the gap filled in": wrong, see the picture test below. The jaws open towards the camera there, one in front of the other, and no background shows between them.
- **The hold in between (truth about 7.5°, the tube's width): not read**, drawn shut.
- Truth open 10° or more on 95 frames: drawn open on 17 of them. Truth shut on 439 frames: drawn open on 0. Mean angle error over the clip 4.6° against 4.8° for always shut, so the gain is the first squeeze and no more.
- **Which way round.** Jaw direction against truth: wrong way round (over 90°) on 446 of 799 posed frames before, 98 after; median error 118° to 23°. What is left: about 620, 800 to 830, and from 930 on (the clamp lying on the box at the end, 104 to 118°).
- **Not better:** centre against truth 148 to 157 mm (median). **Worse:** the clamp shakes more, the second difference of object centres in the world, 90th percentile over all objects, 6.9 to 20.1 mm per step² with the poses averaged over 5 frames (34.6 without); each frame is fitted on its own.
- Frames looked at (sheets): shut on 140, 200, 300, 326, 330, 354, 360, 370, 400, 450, 640, 700, 745, 755, 765, 850; an open V on the mask on 334, 338, 340, 342, 346, 350, the handle running into the holding hand. From the video file itself, every second frame 326 to 356 and every fourth 698 to 758: the V is there on 332 to 348, and the clamp does not turn over in either stretch. 745 to 765 and 354 to 360 are drawn shut where truth is open (16 to 20° and 13 to 16°): wrong.

**Limits.** Which arm is the lever is taken from the mesh (the arm that does not run on into the handle) and the mesh is ambiguous there; the other choice read the same squeeze (335 to 349) in a run made before the which-way-round step and the smoothing were added; not rerun on the final code. The mesh is one made-up view of the clamp, thicker than the real one. One clip, one hinged object.

**Three other sources for the angle, tested and not built (6 Dec): `pipeline/analysis/hinge_other_sources.py`, `hinge_picture_test.py`.** Both were tested against truth before any pipeline code was written. Truth scored them; nothing was calibrated on it. [bench: one clip]
- **The holding hand's squeeze (the user's pick from two I offered untested).** Thumb tip to a fingertip on the holding hand, a line fitted on the frames the mask reads (16 open, 21 shut just before), applied to every held frame.

  | Frames | Truth | Clip's hand track reads | Truth hand joints read (upper bound) |
  |---|---|---|---|
  | First squeeze, 332 to 367 | 16.0° | 7.9° | 12.2° |
  | Release squeeze, 705 to 776 | 15.0° | 3.4° | 5.0° |
  | The hold between | 7.5° | 2.3° | 5.1° |
  | After the release | 2.3° | 0.6° | 16.9° |

  It reads the squeeze it was calibrated on and not the release, and a perfect hand track would not fix that: with the truth's own joints it reads 5° at the release and 17° after the clamp is let go. The hand squeezes with a different grip the second time, so a line fitted on one squeeze measures that grip, not the jaws. The thumb-to-fingertip family was picked after looking at which joint distances follow the truth angle on this clip, so even this is the favourable case. Closed.
- **The tube in the jaws.** When the tube's mask stops touching the clamp's, the jaws must have opened. The masks part at frame 709; truth's release opening runs 705 to 776 and is widest (20°) at frame 746. The masks part 37 frames before the widest point and 67 before the jaws shut because the tube's mask shrinks as it goes behind the hand and into the rack (1,468 to 484 px in 20 frames), not because the jaws let go. It does not time the release. Not built.
- **The picture itself (the user asked for the test).** The idea was that the gap is in the picture and the mask has it filled in. It is not.
  - Colour test: the clamp's colours from inside its mask, the background's from a ring round it; a pixel inside the mask nearer the background's colours counts as gap. It can see a gap when there is one: on the frames the mask reads as open, 90% of the pixels between the jaws are called background.
  - On the missed release with both jaws on the mask (36 frames): 48 background-coloured pixels inside a 2,500 px mask (median), against 27 of 2,249 on held frames where truth is shut. No gap to find. Looking at 756 to 772 enlarged: the upper jaw stands in front of the lower one, with a darker seam between and no background.
  - So the mask is right, and what is left on those frames is the outline alone. Dropping the see-through test and keeping the others (same thresholds) reads 23 of the 59 release frames, and also reads 40 of 439 truth-shut frames as open (277 to 285, 786 to 791, 819 to 878). Raising the gain to 0.07 removes the false ones and the release with them (1 of 59). In between (gain 0.05, 8 readings): 20 of 59 and 10 false, mean error 4.4° against 4.7°, a setting picked on truth on one clip. Not built.
- **Where that leaves the release.** On 724 to 752 a jaw is hidden. On 756 to 772 the opening faces the camera and only changes the outline by as much as the fit's own noise on other frames. Not tested: a truer mesh (this one is one made-up view and thicker than the clamp), which is what the outline test leans on; timing the release from when the clamp moves off while the tube stays.
- **Principle.** Test a candidate with a short script before offering it as an option. I offered the hand squeeze as my pick with no test behind it; twenty lines against truth would have shown it does not carry over from one squeeze to the next. The same goes for a cause: "the mask has the gap filled in" was said from a glance at a small frame, and an enlarged crop showed there is no gap.

### Clear glass: the seed for the masks, the rack and the hand for the distance (6 Dec): `reseed_see_through.py`, `obj_see_through.py`

**Why (the user, scene 3).** The glass is barely visible to the pipeline. Asked for: raise the contrast of the video before the pipeline runs, and draw the final overlay on the original. And the test tube's first and last positions, standing in the rack, are wrong: drawn far too small; the depth model should place it relative to the rack and keep it the right way up.

**What was wrong, measured first [bench: one clip].**
- In the rack the tube had a pose on 8 of the first 151 frames and 63 of the last 286, and those were 1.8 to 3.1 times too far: its mask there is a sliver, and the fit shrank the whole tube into the sliver by pushing it away.
- Carried, it was 2.2 times too far. Metric3D reads through the glass: depth at the held tube is 1.87 of true, at the rack 1.25. The size step turned that into a tube 1.52 times too big.

**Contrast: tested per stage, then end to end. Not used.** `enhance_contrast.py` writes a boosted copy of the frames (CLAHE on lightness); two settings tried, mild (clip 3) and strong (clip 8 plus sharpening). The overlay is drawn on the original either way.
- **SAM 2** (`box/components/sam2/contrast_test.py`, the tube's track against the truth tube's outline). Share of frames with a mask, clip start in the rack / carried / clip end in the rack:

  | SAM 2 seeded on | Original frames | Mild boost | Strong boost |
  |---|---|---|---|
  | a held frame | 7% / 99% / 59% | 3% / 93% / 14% | 1% / 83% / 0% |
  | the tube's first sighting, in the rack | 40% / 100% / 99% | 100% / 97% / 88% | not run |
  | both | 37% / 100% / 68% | 99% / 100% / 14% | not run |

  The cleaned track as it was: 7% / 81% / 14%. **The seed is what matters.** Seeded on a held frame SAM 2 never finds the tube in the rack on any copy (on the original, 94% of what it marks at the end is away from the tube). Seeded where the tube stands in the rack it carries through. With that seed the mild boost holds more frames at the start (100% against 40%) and fewer at the end; the strong boost is worse everywhere.
- **Metric3D** on the boosted copy, every 10th frame, depth / true at the truth outline: held tube 1.92 against 1.87 (it reads through the glass either way); over the first 150 frames the rack 1.75 against 1.32 and the flask 2.26 against 1.33 (13 to 16 frames each); the rest unchanged. Worse, never better.
- **End to end**, the whole object chain on SAM 2 masks from each copy, same seed:

  | Tube | Original frames | Mild boost |
  |---|---|---|
  | Rack slot found, start and end | 119 and 118 mm from the rack's middle | 117 and 117 mm |
  | Pose on, of 1,031 frames | 1,029 | 933 |
  | Pose on, frames 320 to 400 (the clamp takes it) | 81 of 81 | 42 of 81 |
  | Centre error, all frames | 93 mm | 135 mm |

  The pin needs only enough frames to agree on a slot, which the original gives; and on the boosted masks half the poses on 320 to 400 are lost (on frame 340 that mask is in two pieces round the hand; whether that is the cause was not checked). So `reseed_see_through.py` runs on the original frames, and the boosted copy is used by nothing. One clip, two settings.

**`reseed_see_through.py` (Proposed).** Follows a see-through object again with SAM 2, seeded on its own mask at its first sighting. Tube track: a mask on 549 to 932 of 1,031 frames. The seed rule was chosen on this clip with truth in view.

**Which object is see-through, without truth.** On frames with a hand at it, the depth inside its mask is the same as in a ring round it: tube 0.95, clamp 0.70. Only objects that are carried about are tested; the first run flagged the rack (0.94) and the box (0.96), which read the same as the table they stand on.

**`obj_see_through.py` (Proposed), and two changes to `object_mask_fit.py`.**
1. **In the rack: one upright pose fixed to the rack.** The rack's own frame comes from its mesh (long axis; upright axis = its short axis nearest the run's gravity estimate; base). The slot is where the ray through the tube's mask cuts the rack's upright middle plane. The tube stands upright on the rack's base at the slot most frames agree on, for every frame from the clip's start until it is seen leaving and from its return to the end, masked or not. Those frames are blanked for the fits.
2. **Size: the mesh's own.** The mask fit holds a see-through object at size 1 and ignores the depth map for it.
3. **Carried: the holding hand's distance.** The five hand joints drawing nearest the tube's mask (or nearest the clamp's when the tube is in its jaws), from the mask-sized hands, give the distance the fit holds the tube to. Tested before building: 1.13 of true (1.03 to 1.23) against 2.22.

**Versions that failed first.**
- In the rack, direction from the first held frames and the top of the mesh on the top of the mask: the tube lay sideways at the start, and only frames 0 to 35 agreed, because on the first frames the picture's edge cuts the tube and the "top of the mask" was the frame border.
- Upright, top on the top of the mask: 2 px from the mask, and wrong. Drawn against truth, the sliver is the middle of the tube (the glass shows where wood is behind it), so the tube hung through the rack's base.
- With the tube masked in the rack, the size step's one factor for the object fell from 1.52 to 0.78 and the carried frames got worse. Hence the blanking.
- The hand's distance applied after the fit: right in 3D, but the drawing swelled to twice its mask. It goes into the fit instead.

**Result against truth [bench: one clip, the one it was built on]** (`pipeline/analysis/obj_vs_truth_spans.py`, before = the poses at the end of the hinge work):

| Frames | | Pose on | Centre error | Distance / true | Offset from the rack against truth's |
|---|---|---|---|---|---|
| 0 to 150, in the rack | before | 8 of 151 | 575 mm | 1.83 | 338 mm |
| | after | 151 of 151 | 184 mm | 1.31 | 79 mm |
| 151 to 744, carried | before | 497 of 594 | 359 mm | 2.20 | |
| | after | 592 of 594 | 61 mm | 1.08 | |
| 745 to 1,030, in the rack | before | 63 of 286 | 1,171 mm | 3.13 | 975 mm |
| | after | 286 of 286 | 181 mm | 1.31 | 79 mm |
| all | before | 568 of 1,031 | 367 mm | 2.23 | |
| | after | 1,029 of 1,031 | 93 mm | 1.22 | |

- Start and end give the same slot from separate frames.
- The 18 cm left in the rack is the rack's own depth error (it is posed 1.36 times too far, and the tube with it). Relative to the rack the tube is 79 mm off. Drawn against truth on frames 0, 120, 950, 1020: the right slot and upright, but about a third of its length too low. It is stood on the lowest points of the rack's mesh; the real tube rests on top of the base board.
- All objects, centre (3 scored): 238 to 185 mm.
- The clamp changed too, cause not checked: wrong way round on 98 to 22 of 799 frames (median direction error 23 to 28°); it still opens on 334 to 349 with 0 false openings.
- Frames looked at in the video file: upright in the rack on 0, 60, 120, 150, 740, 760, 800, 1020; along the tube on 200, 250, 300, 340, 360, 400, 480, 640, 700.

**Still wrong.**
- In the rack the tube was about a third of its length too low; fixed below (the height now comes from the grasp).
- 160 to 180: the hand is pulling the tube out and it is drawn above the rack a little early and small.
- Frames 490 to 498 and 505 to 513 have no tube: it has no mask there (it is at the top edge of the picture, mostly out of view). On 499 to 504 it is drawn by the flask; the true tube is there too, at the picture's edge.

**Carried into the rack: it cannot stand there before it is let go (6 Dec, the user: at the end it is drawn as if already inserted; it is grasped, so it has to follow what grasps it).** `obj_see_through.py`, `lowered_in()` (Proposed) [bench: one clip].
- **What the fault was.** Not timing: truth has the tube within 7 mm of its final spot from frame 745, which is when it was pinned. It was drawn about a third of its length too low (stood on the bottom of the rack's mesh), so while the clamp still held its top it looked as if it had dropped out of the jaws; and frames 717 to 744 had no tube at all.
- **Rule.** The tube was last touched by the clamp, and the right hand holds the clamp. It does not stand in the rack before the frame that hand is lowest (742; truth seats it at about 745), searched up to the frame the clamp's mask leaves the rack's (782). From its last fitted pose (716) to that frame it moves evenly to the standing pose.
- **Height from the grasp.** Over 716 to 742 the jaws move 18 px in the picture (camera motion taken out), so the tube ends 18 px from where it was last fitted; the standing pose is slid along the rack's upright axis to meet that: +54 mm. The start of the clip is the same slot, so it gets the same height.
- **Two ways of following dropped.** Carrying the tube in the hand's palm frame swung it sideways (a small error in the hand's turn is large 25 cm away, at the jaws), though it gave the same +54 mm. Holding the grip point on the tube's axis at the jaws gave +12 mm with 40 px left over: the standing pose is to the side of the jaws there, so that rule did not set the height.
- **Against truth:** in the rack the centre error goes 184 to 159 mm (start) and 181 to 156 (end); drawn against truth on 0, 120, 742, 760, 950 the tube now overlaps the true one, a little low and to the left. Frames 717 to 742: a pose on 26 of 26 (centre error 78 mm). Tube posed on 1,013 of 1,031 frames. All objects, centre: 164 mm (3 scored).
- Frames looked at in the video file, 690 to 800 every 6 to 10: upright in the jaws to 740, standing from 746, no blank frames and no jump.

**Its tilt in 3D: upright by gravity, and the lean towards the camera (6 Dec, the user: "there's still that tilt between the test tube and the ground truth, and this will break if you retarget on sim").** `obj_see_through.py`, `lean()` (Proposed); `pipeline/analysis/obj_axis_vs_truth.py` [bench: one clip].
- **Measured first, and it was worse than the overlay showed.** The tube's axis against truth in 3D: 13 to 14° in the rack, 32 to 34° in the hand and the clamp, 66° on the way to the rack. In the picture the same frames are only 5 to 16° off. The rest is lean towards or away from the camera, which an overlay does not show.
- **Three causes, three fixes.**
  - **In the rack** the tube stood along the rack's own upright axis, and the rack as posed is 19° off gravity. Now it stands against gravity (the run's estimate, 5 to 6° from the true tube), on a line through its masks in the rack.
  - **Which way it leans.** A stick leaning 35° towards the camera draws the same as one leaning 35° away, and on 600 to 716 the fit had the wrong one (66° off; its mirror is 21°). Each carried frame gets both candidates. The rack frames are upright; the end nearer the camera draws wider, so the slope of the mask's width along the tube votes on each frame; the choice over time turns the axis least, votes counted.
  - **How far it leans.** Foreshortening: at the hand's distance the tube would span a known length across the view; the mask's reach from the jaws, over that side's share of the tube, is the sine of its angle to the view ray.
- **Tested before building, each against truth:** the mirror explains 600 to 716 (66° to 21°) but not the open carry (the better of the two per frame is still 30°: the size is wrong too); foreshortening gives the angle to 8 to 11° (median error); the width vote is right on 85% of hand-held frames, 77% and 60% in the clamp.
- **Versions that failed.** Continuity alone, without the vote, put 375 to 500 on the wrong side (32° to 74°): where the tube swings through the picture plane the two candidates meet and the path changes sides for free. The tube's angle to the clamp as a vote: right on 25% of those frames (the clamp's own lean is no better known); dropped. Standing the upright tube from its foot on the rack's base: 3 cm off its masks, because the rack's base is where the tilted rack pose puts it; it now passes through the masks.
- **Result against truth, tube axis off truth in 3D (median, 90th percentile):**

  | Frames | Before | After | Centre off along the tube, px |
  |---|---|---|---|
  | 0 to 150, in the rack | 13.0° (13.1) | 6.2° (6.4) | 18 to 2 |
  | 151 to 374, in the hand | 33.9° (64.3) | 23.9° (35.9) | 14 to 20 |
  | 375 to 500, in the clamp | 32.4° (84.4) | 9.8° (22.2) | 62 to 4 |
  | 600 to 716, in the clamp, to the rack | 65.8° (72.7) | 12.9° (54.3) | 58 to 11 |
  | 717 to 742, lowered in | 28.7° (55.5) | 7.2° (12.5) | 27 to 7 |
  | 743 to 1,030, in the rack | 14.4° (20.3) | 4.9° (5.5) | 19 to 3 |

  "Before" is the poses before this and the along-its-length fix below. In the rack the tube's centre error is 136 and 132 mm (was 154 and 150); all objects 152 mm (3 scored). The clamp still opens on 332 to 349.
- **Still wrong.** In the hand (151 to 374) the axis is 24° off: there are no jaws there, so no foreshortening reading; the size of the lean is the fit's. On 600 to 716 one frame in ten is still over 54° off. The rack floor of 5 to 6° is the gravity estimate against a tube that leans in its slot.
- **For the sim.** The overlay cannot be the check for 3D; the axis angle against truth is. And these angles are for the tube only: the clamp's own lean has not been measured this way (its direction error is 27° median) and the rack is posed 19° off gravity.
- **Principle.** A picture checks two of an object's three dimensions. A result that will be used in 3D is scored in 3D, or it is not checked.

**Along its own length: the grip of what carries it (6 Dec, the user, with a screenshot of the insertion: "still drawn too low and drawn too long").** `obj_see_through.py`, `along_axis()` (Proposed) [bench: one clip].
- **Measured first.** Truth agrees: on the clamp frames the tube's centre was about 60 px too far down its own axis (63 px on 375 to 500, 58 on 600 to 716). The real tube is gripped near its middle and stands out above the jaws, mostly out of the top of the picture; ours hung below them. "Too long" was the same error seen at the bottom end: the mesh is 158 mm against 149, 6% long.
- **Why.** The tube's mask is patches of glass, so the fit can slide the tube along itself without cost.
- **Rule.** The clamp grips the tube at one point for as long as it carries it. Where that point is along the tube comes from the masks: the mask is never past the tube's end, so the farthest it ever reaches from the jaws on a side (90th percentile over the frames where that mask end has nothing at it) is that end. The jaws are the far end of the clamp's mask from the hand holding it; a frame where a hand is at the jaws gives no reading and takes its neighbour's. Grip: 9 mm from the tube's middle. On every frame the clamp carries the tube, that point is put at the jaws, moving the tube in the picture at its own distance.
- **Versions that failed.** (1) The median of "one mask end free" frames as the grip: 29 mm off the middle, tube still 30 px low; a free mask end is often short of the tube's end. (2) Sliding along the axis in 3D: the distance went from 1.01 to 0.84 of true, because which way the axis leans towards the camera is the fit's weakest part. (3) Applying the one-free-end reading to hand-held frames: 3D centre 62 to 98 mm.
- **Standing height in the rack.** The grasp now puts the tube 114 mm above the rack's base; that leaves its masks in the rack almost off it. The slide is cut back to the most that keeps half of those masks on the tube: +76 mm. Three settings tried with truth in view (90%: +56 mm, tube 22 px low; none: +114, 34 px high; 50%: 3 px). The masks in the rack overlap the true tube only 0.2 to 0.3, which is why they get half a say.
- **Against truth, centre off along the true tube (px, median):**

  | Frames | Before | After |
  |---|---|---|
  | 0 to 150, in the rack | 17 | 3 |
  | 151 to 374, in the hand | 14 | 19 |
  | 375 to 500, in the clamp | 63 | 4 |
  | 600 to 716, in the clamp | 58 | 11 |
  | 717 to 742, lowered in | 27 | 7 |
  | 743 to 800, in the rack | 24 | 3 |

  3D centre error is unchanged within a few mm on every stretch (it is set by the distance, not by this). The hand-held stretch is 5 px worse: the clamp's frames start at 336, while the hand still has the tube. Drawn against truth (`outputs/jitter/tube_vs_truth_insertion.jpg`) on 120, 440, 700, 708, 716, 742, 770, 950: on the true tube, about 7 px to the side and 10 px low on 700 to 716.

**The tube drew 2.17 times too wide: diagnosed, then fixed (6 Dec, the user: "it looks too wide", then a screenshot of its points spread over the flask behind it).** `pipeline/analysis/obj_width_diag.py` [bench: one clip]. Two separate faults.
- **The mesh's shape.** The mesh was 157 by 37 mm; the tube is 147 by 16. Drawn 59 px wide against 28 for the truth outline (median, 585 carried frames).
  - Not the distance it is posed at: 1.08 of true, which draws it 7% narrower. 2.35 x 0.93 = 2.18, all of the 2.17.
  - Not shake across frames (the user's second guess): the mesh is made from one frame (225), and on carried frames the masks are 0.95 of the truth outline's width.
  - On frame 225 the mask given to SAM 3D covers the bottom quarter of the tube (70 of 275 px), 0.70 of its width there; the depth map reads 0.63 m against a true 0.29, 2.19 times too far through the glass; and SAM 3D made the mesh 1.5 times wider than even that. 0.70 x 2.19 x 1.5 = 2.3. The length came out right by accident (a quarter, times 2.19, times SAM 3D's lengthening).
  - **Fix (Proposed):** `obj_see_through.py --mode frames --out_points`. The width is measured where it can be: the mask's area over its length on carried frames with a long one-piece mask, in metres at the holding hand's distance. 15 mm (14 to 16 over 143 frames; truth 16). The mesh's points are squeezed across the long axis by 0.42 and written to `obj_points_glass.npz`, which the rest of the chain reads. Drawn width now 26 px against 30 for truth (0.85).
- **The mask spilled onto the flask.** Re-seeding the tube's track threw away `clean_tracks.py`'s cut of the flask ("a look-alike that was already there"). On the new track 9% of the carried mask pixels were on the true flask, over 30% of the mask on 41 frames (443 to 505), and the fit spread the tube over both. The old cleaned track had 0%, and so did the track on boosted frames: a point for the boost the end-to-end score did not show.
  - **Fix:** the chain runs `clean_tracks.py --reseed 0` on the fresh track; it cuts the flask on frames 399 to 498. The user's suggestion was to tell the two apart by depth; the depth map cannot (both are glass and read as the table behind them), but the flask standing still in the world while the tube moves can.
- **After both, against truth:** carried frames centre error 61 to 60 mm, pose on 592 to 548 of 594 (the 46 lost are those listed above); in the rack unchanged. Frames looked at in the video file: a thin tube inside its outline on 250, 300, 340, 400, 440, 460, 480, 640, 700; nothing on the flask on 440 to 480.
- The step needs poses from an earlier pass to know which objects stand still; it is not in the runner.
- One clip, one tube. The flask is glass too and is not an object (nobody touches it).

**Leads this turned up, not built.**
- **The table plane for resting objects' depth.** As posed on frame 60, the rack spans about 12 cm below to 13 cm above the run's own table plane (the plane's sign taken from which reading puts the rack near it): what is placed 1.3 times too far ends up under the table. A resting object's base on that plane would give its distance without the depth map.
- **The hand's distance for solid held objects too.** The clamp is 1.41 times too far, the hand that holds it 1.13.
- The black box reads 1.98 times too far.

**Principles.**
- When a thing cannot be measured directly, measure what it is attached to. Glass gives no depth; the hand holding it and the rack it stands in do.
- A fix proposed for the whole pipeline is tested per stage, and then end to end. Contrast helped one stage's own score and harmed another's; end to end it lost. The stage score (frames with a mask) was not what the result needed.
- A check built from the same evidence as the fit agrees with it by construction (the tube's top on the mask's top, 2 px). Use evidence the fit did not see.

### The world frame in 3D: depth maps lifted through the camera path (6 Dec, Proposed): `pipeline/view_scene3d.py`

**Why.** The overlay draws the 3D result back through the same camera, so depth along the ray, scale, gravity and camera drift cancel there. This page lifts every depth map into the world through its frame's camera, merges them, and draws the camera path, the fitted table plane (z = 0 in the `gravity_plane` frame), hands and objects in one interactive 3D view, with orthographic side, front and top buttons and a frame slider. With truth, the grey layers come from ONE rigid fit of the true camera positions onto the estimated ones (no scale), so scale shows as size and gravity as tilt.

**What it reads:** of a chain run, `clip_final`, `depth_metric3d_rs.npz`, `gravity_tracks.npz` (rerun on the Mac with `gravity_tracks.py`, since the box's copy was not pulled), the video, hand and object masks (kept out of the merged cloud), object poses and points.

**First clip, `sweep2/scene_01__O001_67132180` [bench: one clip].**
- Camera path 9 mm RMS after the one rigid fit; estimate 1.03 times true size. Up 3.7 degrees off truth measured with no alignment (both in the camera frame), 3.4 degrees after the camera fit: the two agree.
- **What the view showed: a second table sheet below the first.** Measured per frame (lower part of the image, hands and objects masked): the table sits within about 25 mm of the plane on most frames, but frame 675 puts it 136 mm below and 700 79 mm above. The camera is 2 to 4 mm from truth on those frames, so it is the depth: frames 670 to 690 all carry one rescale factor, 1.08, while their neighbours are near 0.85 to 0.95. The rescale factor swings 0.42 to 1.14 over the clip. **The fault is in stage 1.3's rescale (`depth_rescale.py`), not in the camera or gravity.** Not yet traced: whether those frames had too few tracked points and took a neighbour's factor.
- Limits: one clip; the merged cloud keeps only voxels seen from at least two merged frames; the depth past the table (to 2.5 m) is drawn and is not checked.

**The fix (6 Dec, same day, Proposed): `depth_rescale.py` fills point-less frames from the table plane.** Frames 640 to 689 had no tracked point at all (not a few: none), and the old step copied the nearest frame's factor, switching from 0.84 to 1.08 at frame 665. Now each such frame cuts every pixel's ray with the table plane (within 1.5 m, hands and objects masked) and takes the median of (plane distance / Metric3D depth); frames with neither are interpolated in time. The old script run here reproduces the box's saved factors to 0.01. Scored against truth the fit never saw [bench: this clip only]:
- **Object surface depth** (true object points through the true camera, z-buffered, depth map over true depth per frame): in frames 640 to 689 median deviation from the clip's own ratio 8.5% to 2.6% (raw Metric3D 5.9%: the old fill was worse than none); frames 665 to 680 read 1.27 to 1.31 before, 0.98 to 1.03 after. Whole clip spread 3.8 to 3.2% median, 19.8 to 15.6% p90.
- **Table off the plane per frame** (circular for the plane-filled frames, shown only for the picture): max 136 to 77 mm, median 13 to 12.
- **Object fit rerun with each depth** (same command, Mac): centre error in the camera frame in frames 640 to 689, object 0 159 to 109 mm, object 1 48 to 39; elsewhere unchanged (138 to 136, 71 to 76). The fit's own summary: object 1 within 20 mm 33 to 44% of frames, size 0.97 to 0.92 of true; object 0 95th-percentile step 16.2 to 19.0 mm.
- True wrist depth (853 hand-frames, few in the gap): median absolute 57 to 53 mm.
- The run folder now holds the new depth; the old one is kept as `depth_metric3d_rs_old.npz`. The mesh step and the rest of stage 4/6 were not rerun with it.

**Objects stand on the table (6 Dec, Proposed): `object_mask_fit.py --support gravity_tracks.npz`.** The 3D video (`render_scene3d.py`, true objects now in white) showed the fitted container sinking into the table and tilting, while the overlay looked right. The mask fit matches the outline only. An outline cannot tell a bigger object further away from a smaller one nearer, and on a camera looking down, further away is also lower.

New terms in the fit, with the table plane from `gravity_tracks.npz`:
- **below:** no surface point lower than the plane, less 10 mm for the plane's own error, on every frame;
- **flat:** a still object whose lowest point is within 15 mm of the plane has its lowest 3% of points on the plane, so it stands on a face, not an edge.

Alone, the terms pushed the container straight up instead of closer: 18.5 px of points outside the mask, against 7.2 without. The optimizer does not follow the bigger-versus-closer valley by itself. So after the plain fit, `slide_to_table()` scales each sunken frame's pose about the camera centre (the outline stays where it is) until the lowest point reaches the plane, and the fit runs again from there.

Also built, as an option only: `--depth_points`, the visible drawn points (nearest in their 8 × 8 cell) at the depth map's reading, with sigma 25 mm, the depth map's measured error on the container. Scorer: `analysis/obj_support_vs_truth.py`, in the gravity frame against truth after one rigid camera fit.

Results on sweep 2 `scene_01 O001 6713` [bench: one clip; same code and new depth, without and with `--support`]:
- **Container**, resting frames: bottom -65 to -7 mm (true 0); centre 54 to 36 mm; moving frames 54 to 16 mm. The fit's own summary over all frames: 53 to 36 mm.
- **Container top:** 119 to 146 mm against a true 130. The generated mesh is too wide (true 104 × 105 × 126 mm). The size rounds grow it until it fills the mask's width, which makes it too tall. After the first round it was 135 mm.
- **Lid, worse on the table:** centre 19 to 48 mm. Its generated mesh is a 92 × 56 × 91 mm blob for a 107 × 108 × 20 mm disc. Sunk half into the table, the blob's centre happened to be near the disc's; standing on the table, it is 4 cm too high. On top of the container: 23 to 19 mm.
- **Outline unchanged:** points outside the mask, median 6.5 to 6.6 px (container) and 0.8 to 1.0 px (lid).
- **`--depth_points` on top of support:** no gain (container 36 to 37 mm, lid on the table 48 to 46). Alone, without support: container 51 to 45 mm, still sunk 47 mm.

The run folder's `obj_pose_fit.npz` is now the support fit; the earlier one is `obj_pose_fit_old.npz`. The overlay `..._overlay_mesh_objfit.mp4` and `scene3d.mp4` were redrawn from it; the earlier overlay is `..._overlay_mesh_objfit_old.mp4`.

Limits: one clip. A wrongly shaped mesh is not fixed by this, and the lid shows it can be made worse. An object resting on another object gets neither term. The plane is assumed to reach under every object; an object off the table's edge would be pushed up wrongly. Not in the runner.

**The jar spun while it was only held (6 Dec, the user), fixed (Proposed): `object_mask_fit.py --one_turn`.** The fit's start rotation is the pose estimator's per frame, smoothed (`stage6_objects.smooth_object`). For an object that looks alike from several sides, the estimator jumps between look-alike rotations, and the fit's stillness term (linear, so it allows a few large steps) let every jump through. Over the clip the jar turned 1,876 degrees in the fit against 150 true, jumping 75 to 165 degrees on frames 0 to 280 where nobody touches it. `--one_turn` starts every frame from one rotation: the start rotation closest to all the others. The object then turns only where its outline pushes it to.

Results, full run with `--support`, without and with `--one_turn` [bench: this clip]. Rotation error is measured after ONE constant rotation that maps the fitted mesh's axes onto the true mesh's; `analysis/obj_support_vs_truth.py` now prints it.
- **Jar rotation:** error median 108 to 7 degrees (90th percentile 165 to 17); turned in all 1,876 to 118 degrees (true 150). But it is slow to take a real turn. The true jar tilts 23 degrees as it is picked up (frames 289 to 341); the fit stays at 4 degrees until frame 400 and reaches 26 at frame 420. It comes back early when the jar is set down (10 against 24 at frame 540). That lag is most of the worse carried centre.
- **Lid rotation:** 78 to 16 degrees; turned in all 1,207 to 195 (true 157).
- **Jar centre:** resting 36 to 32 mm, top 146 to 127 mm (true 130); carried 16 to 36 mm (worse).
- **Outline:** jar points outside the mask 6.6 to 9.5 px. The spin had let the lumpy generated mesh hug its outline.
- **Lid centre:** on the table 48 to 55 mm, on the jar 19 to 23 mm.

**Correction, the same evening (the user: "the initial orientation isn't correct, it doesn't match the depth map and masking").** The single rotation above was the one the estimates agree on most, and it laid the jar on its side: its round axis 85 degrees from vertical on most frames. The 7-degree error above was measured after one constant alignment of the two meshes, and that alignment absorbed the whole mistake.

`analysis/obj_support_vs_truth.py` now also prints, for an object round about an axis, the angle between the fitted and the true axis in the gravity frame, with nothing aligned first.

Now `rotation_candidates()` lists:
- the estimates' favourite;
- with `--support`, the mesh resting on each face that has area, at 4 turns. A face here is at least 3% of the points within 3 mm of a plane, spread over an area. A cylinder's side is a line contact and is left out.

A short fit runs from each candidate, with the visible-surface depth term in the arbiter even when the main fit does not use it. The lowest cost wins.

What was tried on the way:
- *An outline-shape score as the picker.* It gave the true jar in its true pose 0.51, no better than wrong candidates, and moved 0.38 to 0.48 between turns of a round jar about its own axis. Dropped.
- *A sign error.* The face candidates first put the face on top (R n = -up for a face found at the minimum of p.n). Fixed to R n = up.
- *Which end of the generated jar is open* comes from the points: 561 points near the axis in the closed end's slab, none in the open end's.

Results, full run with `--support --one_turn` [bench: this clip]. The short fits cost 24.5 to 26.2 for the four upright jars against 37.3 for the estimates' favourite. For the lid: 14.7 to 15.3 resting flat against 21.8 to 37.2 for the rest.
- **Jar:** axis off the true axis 23 degrees (support only) to 6 degrees (10th to 90th percentile 6 to 10); true axis 3 degrees from vertical, ours 4. Centre resting 36 to 29 mm; top 146 to 120 mm (true 130); outline 6.6 to 5.5 px outside the mask.
- **Lid:** on the table, centre 48 to 29 mm and top 93 to 53 mm (true 13); on the jar 19 to 15 mm. Outline 1.0 to 0.5 px.
- **Still wrong:** the jar no longer takes its real turn. The true jar tilts 23 degrees while carried; the fit turns 25 degrees in all over the clip, against 150 true (about 100 of the 150 is the truth's own per-frame noise). Carried centre 16 to 35 mm.

The run folder's `obj_pose_fit.npz` is now this fit. Kept for comparison: `obj_pose_fit_sup.npz` (support only) and `obj_pose_fit_sup1.npz` (the estimates' favourite), with overlays `..._overlay_mesh_objfit_sup.mp4` and `..._sup1.mp4`.

Limit: one rotation to start from assumes the object ends where it began, give or take what its outline shows. An object turned for real (a jar unscrewed, a box flipped) has to be turned by the outline alone, against the stillness term. Proposed next: while a hand holds the object, its turn follows the hand's turn.

**A carried object turns with the hand (6 Dec, Proposed): `object_mask_fit.py --follow_hands --hands_clip clip_final`.** With one rotation for the clip, the jar held its orientation through the carry while the true one turned.

The new step works from the fit so far. A hand **carries** the object where the fitted centre moves (the fit's own "held") with a hand's fingertips or wrist within 5 cm, for 15 frames or more. The jar's carries come out as 287–361 and 552–586; the truth is 289–341 and 553–591.

On carried steps the stillness term expects the carrier's turn about the vertical instead of no turn, and the start rotation is turned the same way. The hand frame comes from the clip's joints (across the knuckles, wrist to middle knuckle), averaged over ±3 frames.

What was tried and dropped:
- *Hand near and wrist moving, as the gate.* It found both true carries plus about a dozen spans where a hand moved beside a still jar.
- *The hand's whole turn.* The estimated hand's tilt is noisy and the true jar's turn was a spin about the vertical (axis within 3 degrees of vertical throughout). Following the whole turn gave 6 to 9 degrees of false tilt.
- *Leaving out the "stands on a face" rule wherever a hand touches.* I had read the jar's turn as a tilt; it was a spin. Dropped.
- *Spans shorter than 15 frames.* Three spans of 7 to 12 frames were a hand moving beside the resting jar.

Results, full run with `--support --one_turn` without and with `--follow_hands` [bench: this clip]. Scored with a new measure in `obj_support_vs_truth.py`: the signed spin about the vertical since the first frame, ours minus true, nothing aligned. The one-alignment rotation error does not track this on round objects (it rose 8 to 12 and 17 to 33 while the spin got right).
- **Jar spin:** median 2 to 4 degrees, 90th percentile 24 to 7. While held: -16 degrees against a true -23 (was 0); after it is set down, 3 against -2.
- **Lid spin:** median 20 to 3 degrees, 90th percentile 42 to 6. On the jar: 26 to 29 against 20 to 21; screwed on: 45 against 42.
- **Axis:** jar 7 degrees off the true axis, 4 from vertical (true 3).
- **Centres:** jar carried 35 to 33 mm, resting 29 to 33 mm (worse); lid about unchanged. Outline unchanged (5.5 and 0.4 px outside the mask).

The run folder's `obj_pose_fit.npz` is now this fit; the one before is `obj_pose_fit_sup3.npz`, overlay `..._overlay_mesh_objfit_sup3.mp4`.

Limits:
- One clip.
- The carry signal needs the fit to move the object and a hand within 5 cm, so a carried object the fit holds still is missed.
- A real tilt in the hand (pouring) is not followed; the outline has to show it.

### Occlusion sweep: three OakInk2 clips with a hand hidden in the picture (6 Dec, Proposed)

**Picking.** `analysis/hidden_in_view.py`, truth only. A hand-frame counts as *hidden in view* when 18 or more of the 21 joints are inside the picture and at least a quarter of them are behind a true object (its points z-buffered on a 4 px grid) or the other hand (12 mm balls), 15 mm or more nearer the camera.
- With half the joints as the bar, only one of the 24 pilot sequences has any such frames (56). OakInk2's head camera looks down; the usual case is fingers wrapped behind a jar.
- With a quarter: `scene_01 O001 1e305afa` 322 hand-frames, `O001 67132180` 309 (today's tuning clip, left out), `O001 8ec658be` 227, `A004 69606b9b` 73. Every other sequence has 38 or fewer.
- The estimator saw nearly all of these frames: this tests the hidden part of a seen hand, not a lost hand.

**Ran.** The clips' chain runs were pulled from the box: sweep 3 for the two O001 clips, sweep 2 for A004. Sweep 2's A004 `clip_s5` and `clip_final` are stale copies of sweep 1's (stage 5 did not rerun on its new stage 6 hands), so its stage 6 hands are quoted below. Then on the Mac: the fixed `depth_rescale.py`, `view_scene3d.py`, and `object_mask_fit.py` twice (no new options; `--support --one_turn --follow_hands`). Scored with `obj_support_vs_truth.py` and the new `analysis/hands_hidden_vs_seen.py`. [bench: three clips, one dataset]

**Hands**, median joint error in each camera's frame, hidden / visible / out of view (mm):
- 1e305afa: 33 / 32 / 127.
- 8ec658be: 37 / 24 / 98.
- A004, stage 6: 49 / 42 / 322.
- Hand shape alone (wrist taken off): 17 / 15, 31 / 17, 19 / 23.
- Hidden frames cost 1 to 13 mm over visible ones; out of view stays the large class.

**World frame.** Camera path 9, 9 and 25 mm RMS after one rigid fit. Up against truth with no alignment: 1.7, 7.2 and 16.3 degrees. The gravity step flags its own plane on 8ec658be and A004: its two halves disagree on up by 24.8 and 14.7 degrees.

**Objects, no new options → new options.**
- *1e305afa (plane good).* Axis off the true axis 28 → 12 and 20 → 8 degrees. Spin about the vertical, median 65 → 18 and 62 → 5. Resting centre 35 → 30 and 32 → 30 mm; carried 20 → 24 and 33 → 32.
- *8ec658be (plane flagged).* With the flagged plane the lid's resting centre went 64 → 70 mm, standing on a tilted table (bottom 119 mm against a true 64). So `--support` now skips a plane that `gravity_tracks` flags (`flag_bad_fit`; `--support_flagged` overrides). With that: resting 64 → 54 mm, carried 42 → 40, spin median 43 → 34.
- *A004 (plane flagged).* Object finding failed here: three of the four found objects are matched to the same true 21 cm object, with centres 20 to 30 cm off before and after (one mesh is a 36 cm flat sheet). The one real match: resting 122 → 123 mm. Spin errors lower on all four.

**Read.** Where the table plane is good, the options do what they did on the tuning clip: upright, spin right, centres a little better. Where gravity is wrong, standing objects on the plane makes them worse, hence the guard.

Gravity is the weak input on two of three clips. Not checked here: why the halves disagree there (1,055 tracked points on 8ec658be against about 3,000 on the others).

Run folders: `outputs/chain/sweep_occl/<clip>`, with `obj_pose_fit.npz` = the final fit, `obj_pose_fit_base.npz`, `_new`, `_guard`, overlays `<clip>_overlay_mesh_objfit.mp4` and `scene3d.mp4`.

### HOI4D for occlusion (6 Dec, in progress)

**Why.** OakInk2's downward head camera rarely hides a hand. Only one of 24 pilot sequences has a hand at least half hidden in the picture; the occlusion sweep above had to settle for a quarter.

**What it is** [src: hoi4d.github.io and github.com/leolyliu/HOI4D-Instructions, read 6 Dec 2026]:
- Egocentric RGB-D videos of hand-object interaction. Licence CC BY-NC 4.0, non-commercial. No form or account.
- Files are OneDrive links (a Baidu mirror too) that work in a browser only: scripted requests get 403 and the share API 401.
- Archives [src: OneDrive file details]: `HOI4D_release.zip` (RGB videos) 21.7 GB, `HOI4D_annotations.zip` 20.7 GB, `HOI4D_Hand_pose.zip` 406 MB, `camera_params.zip` 2 KB. Depth and CAD models not fetched.
- Hand poses: MANO per frame in the camera frame, on 2,025 hand tracks with about 300 frames each.
- Cameras: 1920 × 1080 with intrinsics per capture device.
- 2D masks label the hand and the object parts.
- `mano_torch` reproduces the hands: our joints land within 1.4 to 1.5 px of HOI4D's `kps2D` [bench: 5 tracks].

**Finder (Proposed).** `analysis/hoi4d_hidden.py`: the MANO hand drawn whole, against the annotated hand mask. The hidden share is the drawn hand with no hand label under it; heavily hidden means in view with a share of at least 0.5.

**First pass, on part of the annotations [bench].** Chrome cut `HOI4D_annotations.zip` off at 7.2 of 20.7 GB. Its entries come in order, so `bsdtar` reads the arrived part without the zip's index. That gives masks for 986 sequences, all from capture device ZY20210800001 and subject H1, in categories C1, C2, C3, C5, C7, C12, C13, C14 and C20. Scored on every third frame, 596 tracks:
- Right hands: median hidden share 6% (90th percentile 11%). 79 of 525 tracks have any heavily hidden frame; the most is 4 of 78.
- Left hands: all on chairs (C20); up to 10 of 74.
- The label is right: the hand reads 6% hidden, not near 100%.

No clip in this part is heavily occluded. The categories most likely to hide a hand (C4 storage furniture, C6 safe, C8 bucket, C17 lamp, C18 stapler) are in the missing 13.5 GB.

Next (Proposed): a separate vertical size in the gravity frame. With the bottom on the table, the outline's top edge gives the height and its width gives the width. That would fix both the too-wide container and the too-tall lid.

### The user's own clips under occlusion (7 Dec, Proposed): `free_space.py`, `hidden_grasp.py`, `container_mask.py`

**Clips.** Three handheld iPhone 18 Pro clips by the user: bottle grasp (6.9 s), towel with the hand under it (22 s), and a bag with an eraser fetched out and put back (21 s). Deformable things (towel, bag) are not tracked as objects, at the user's request. Goal for hidden stretches: in, grasp, out with the right grip; the hidden path only has to be consistent.

**Inputs.**
- Video: HDR to SDR with `avconvert`, then 30 fps constant at 720p.
- K: 518 px, image centre [calc: 14 mm-equivalent ultra-wide from the metadata]. MoGe said 1,309 to 1,532 px at 1080p, the main lens's field of view, and was not used. Not checked against a known length.

**Ran.** `run_clip.py` hawor through contact_labels (body steps blocked: no head mount), then:
- `free_space.py` on all three;
- `hidden_grasp.py --container container_mask.npz` on the bag;
- `object_mask_fit.py --one_turn --follow_hands` on the bottle.

`prior_fill.py` now pads clips shorter than one 9.6 s window.

**Previous / gap / fix.**
- **Previous:** the motion prior fills unseen hands from motion only.
- **Gap, shown by the user's clips:** it draws hands where the camera plainly sees open table. That includes the hand holding the phone, which head-camera training data never shows.
- **Fix 1 (`free_space.py`):**
  - A handheld clip's rarely seen hand is the camera hand and goes to the camera. Its stray "observed" frames go to the working hand.
  - A filled hand that would be visible is slid behind the seen surface, keeping joints 8 mm or more above the table. Hiding is allowed only where the surface is at least 3.5 cm above the table and inside an occluder's mask (towel or bag from `container_mask.py`, or a tracked object). Otherwise the hand goes out of the picture.
- **Fix 2 (`hidden_grasp.py`):** an object that comes out of (or goes into) a container in the hand:
  - on seen frames, at its mask's depth-map centre;
  - grip from the first reliable holding frame;
  - one smooth rigid hand path: last reliable sighting outside, then the pose holding the object at rest, then the pose holding it where it is first seen;
  - grasp at 60% of that span, always while the object is unseen;
  - at rest under the container's centre on the table before the grasp;
  - no pose while the container is out of the picture.

**Evaluate.** By eye only; these clips have no truth [bench: counts from the tools' own reports].
- **Towel:** 246 filled hand-frames would have been seen. 31 are now under the towel, 215 out of view. Frames where the real hand is out of the picture now have the filled hand out of it too.
- **Bag:**
  - 203 would have been seen: 35 now hidden, 168 out.
  - Pull-out: sighting at frame 265, grasp at 273, eraser seen from 278.
  - Put-back: last seen at 457, release at 468.
  - Eraser motion: 6 mm per frame median.
- **Version history:**
  - Depth height alone was beaten by depth error (bare table read 4 to 8 cm high), hence the occluder masks.
  - A first grasp version left observed in-bag hands alone, and the eraser jumped 23 cm.

**Open.**
- The hidden span is cut short by detections through the translucent bag: about 0.4 s against roughly 4 s in the bag.
- Observed frames outside hidden spans still include bad box placements.
- The eraser mesh has the wrong shape.
- The focal length is unchecked; a corner angle in back-projected depth, not a length, would test it.
- Handedness is unchecked.
- Not in `run_clip.py`; not viewed in 3D.
- The rules' thresholds (3.5 cm cover, 15% camera-hand share) were set on these three clips.

**Principle.** Absence is evidence. A hidden thing is allowed only where something could hide it.

**Revised the same day (Proposed), after the user's review.**
- The eraser's mesh is built from its main sighting (`run_meshes.py`), then fitted to its mask: outline-to-points 54 to 8 px.
- Hidden hands are moved to the nearest occluder in the picture before being sent out of it, and the motion prior runs again through the corrected frames.
- Hand meshes are fitted to the final clips.
- A side panel shows, per hand, what it holds (seen or inferred), the grasp and release events and the action label.

Notebook, 7 Dec, part 2, has the numbers and the label-commit review.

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
| U3 | Accounts and licence acceptance: MANO, SMPL-H, SMPL-X, ARCTIC, gated Hugging Face models. OakInk2 and DexYCB need none (DexYCB is an open download under CC BY-NC 4.0; checked 1 Dec 2026). HOT3D later | Sign-ups are personal agreements |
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
2. **Object poses from head-camera video are not good enough.** Measured 2 Dec 2026 with true meshes and true masks: fine with true depth, unusable with estimated depth or none (stage 4 results). Until a depth that is right at the object is found, deliverable B's objects have no source on the user's own clips.
2a. **Reconstructed objects are not graspable in sim.** Fallback inside the same design: use ground-truth-mesh datasets for some of the 100 while the reconstruction improves.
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
