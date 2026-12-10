# X-Ray rebuild: candidates against the plan

Status: **Proposed.** Read from source on 30 Nov 2026; nothing has been run. Every candidate for stages 0b to 8, checked against what the plan needs from that stage. For each one: what it gives as released, the gap, and the extra layer (adapter) we would have to write before it can produce a results row.

This is a gap map, not a ranking. Fit says how much work a candidate costs before the eval can score it. The eval still picks. Pipeline and diagrams: [xray-rebuild-pipeline.md](xray-rebuild-pipeline.md). Full scope: [xray-rebuild-project.md](xray-rebuild-project.md).

**Fit:**
- **As-is:** wraps behind the interface with only format conversion.
- **Adapter:** needs a real extra layer: undistortion, frame lifting, model conversion, masking, or a fitting step.
- **Not yet:** no code, no weights, or the gap is a research problem.

**The world frame every stage hands over** (project doc 3.1): gravity along −z, floor at z = 0, metres. Camera poses are 4x4 camera-to-world.

## Stage 0b: masks before SLAM

**Plan needs:** per-frame masks of both hands and of any object touching a hand, before any camera pose is known. They can come from a 2D segmenter or a camera-frame 3D hand model, as in HaWoR. A hand box or mask per frame with left/right, for stage 2. Object mask tracks, for stage 4.

| Candidate | Gives as released | Gap | Extra layer | Practical | Fit |
|---|---|---|---|---|---|
| SAM 2 | Video predictor: prompt with points, boxes or a mask on one frame, then `propagate_in_video` gives per-frame masks for several objects [src: README, `sam2_video_predictor.py`] | No text prompt and no hand detector, so something has to supply the first boxes. Output is mask logits; thresholding at 0 is inferred, not confirmed in the code | Prompt from the hand boxes of a stage 2 candidate's detector. Find "object touching a hand" by overlapping or near masks. Re-prompt when a new object is grabbed | Code and weights Apache-2.0, not gated [src]. CUDA extension optional. Runs on a Mac (MPS "preliminary", per the project doc) | Adapter |
| SAM 3 | Text, point, box and mask prompts. The video predictor takes an MP4 or JPEG folder plus a text prompt [src: README] | The exact video output schema is not confirmed. "Held object" is not something a text prompt names | Prompt "hand" by text. For held objects, prompt by box from hand contact as with SAM 2 | SAM License, not Apache. Weights gated on HF. Needs CUDA 12.6+ and Python 3.12 [src: README] | Adapter |
| Stage 2 candidates' own hand detectors | HaWoR already renders its MANO hands into per-frame masks for its SLAM [src: `hawor_video.py`] | Hands only. Held objects are not masked | Add held-object masks from SAM 2 or 3 | See stage 2 | Adapter |

## Stage 1: camera

**Plan needs:** intrinsics, including fisheye distortion when the lens is wide. A camera-to-world pose per frame, in metres. Dense metric depth per frame. Gravity direction and floor plane. Hands and held objects must not corrupt the trajectory.

**Headline:**
- **No candidate outputs gravity or a floor.** ViPE estimates gravity internally and does not save it [src: `vipe/utils/io.py`, checked myself].
- **No SLAM candidate saves metric dense depth per frame.**

So the gravity/floor fit (I7) and a metric depth layer are ours to write, whichever candidate wins.

| Candidate | Gives as released | Gap | Extra layer | Practical | Fit |
|---|---|---|---|---|---|
| HaWoR's SLAM | MP4 in, resampled to 30 fps. Focal optional (else estimated or 600). Principal point at the image centre. Four calibration values, so **no distortion**. Pre-SLAM hand mask rendered from its own camera-frame MANO fit, hands only. Out: npz with keyframe timestamps, keyframe disparity, a camera-to-world trajectory and a scale. The scale is the median ratio of SLAM depth to Metric3D depth, applied at load time [src: `hawor_slam.py`, `est_scale.py`, `custom_utils.py`] | Saved trajectory is not metric until the scale is applied. Depth only at keyframes, not per frame. No gravity or floor. Pinhole only. Held objects not masked | Undistort fisheye. Apply the scale. Dense metric depth per frame from Metric3D. Add held-object masks (0b). Gravity and floor fit | CC BY-NC-ND 4.0. PyTorch 1.13, CUDA 11.7 [src] | Adapter |
| DROID-SLAM | Image folder plus a calibration file `fx fy cx cy [k1 k2 p1 p2 k3]`, undistorted by `cv2.undistort` (OpenCV radial-tangential, **no fisheye model**). Out: an N×7 trajectory, plus optional disparity [src: README, `demo.py`] | Up to scale. Relative disparity. **No mask input** (`track()` has no mask argument). No gravity or floor | Fisheye undistortion beforehand. A masking fork like HaWoR's. Scale from metric depth. Gravity and floor fit | BSD-3. 11 GB inference. CUDA extensions [src] | Adapter, the most layers |
| MegaSaM | Image folder. Needs precomputed Depth Anything disparity and UniDepth depth and field of view. Focal from UniDepth; no calibration input, no distortion. Out: npz with camera-to-world 4x4s, intrinsics, depths, and a per-pixel motion-probability map. **Capped at 1000 frames** [src: `test_demo.py`] | Depth relative to its aligned scale; metric not claimed. How motion probability is computed lives in a submodule not in this repo. No gravity or floor. 1000 frames is about 33 s at 30 fps [calc] | Run the two depth models first. Metric scale from Metric3D or hand size. Undistort fisheye. Gravity and floor fit. Chunk longer clips | Code Apache-2.0. Python 3.10, CUDA 11.8 [src] | Adapter |
| ViPE | MP4 or image folder. Intrinsics estimated by GeoCalib. **Wide-angle preset uses the MEI camera model**, so fisheye is handled natively [src: `configs/pipeline/wide_angle.yaml`, checked myself]. Built-in dynamic masking from text prompts (Grounding DINO + SAM). Out: camera-to-world 4x4s (OpenCV), intrinsics, depth as EXR, masks [src: `io.py`, docs] | Depth is "near-metric" [src: README]. Gravity estimated but not saved. No external mask input found. Whether known intrinsics are accepted in the default pipeline is not confirmed. Third-party weights include non-commercial ones | Prompt its masker with "hand" plus held objects. Save its gravity, or fit our own. Check depth scale against hand size | Code Apache-2.0. Some weights NC or BY-NC-SA. CUDA 12.8 [src] | Adapter, small. **The only one with fisheye built in** |
| VGGT | Image list, resized to 518 wide. Intrinsics predicted; no distortion in the feed-forward path. Out: world-to-camera 3x4 (OpenCV), intrinsics, depth map with confidence, point map. "Hundreds" of frames [src: `pose_enc.py`, `load_fn.py`, README] | Metric or up to scale not stated. Pose is world-to-camera, so it needs inverting. **No mask support**: `demo_colmap.py` has "TODO: add support for masks". Clips longer than a few hundred frames need chunking. No gravity or floor | Invert poses. Chunk and stitch. Scale from Metric3D. Undistort fisheye. Gravity and floor fit | Code commercial-friendly. VGGT-1B weights non-commercial, VGGT-1B-Commercial available. Code falls back to CPU [src] | Adapter |
| Metric3D (depth only) | Single image. Metric depth = prediction × fx / 1000, so **intrinsics are needed for metric**. Also confidence and normals (v2 ViT). 616×1064 input [src: `hubconf.py`] | No pose, no temporal consistency, no distortion | Use as the metric depth and scale source for any SLAM above. Feed it undistorted frames and stage 1 intrinsics | Code BSD-2. Weight licence not stated. `.cuda()` hard-coded [src] | As-is, as a helper |

**Note on 0b:** HaWoR's pre-SLAM mask comes from its camera-frame MANO fit, not a 2D segmenter. So 0b does not have to be 2D-only. Anything that does not need the camera pose works: a 2D segmenter, or a camera-frame 3D hand model.

## Stage 2: hands

**Plan needs:** per frame and per hand: MANO pose and shape, wrist transform in the world frame, 21 2D keypoints with confidence, a visibility score, left/right consistent over the clip, and an observed/inferred flag.

| Candidate | Gives as released | Gap | Extra layer | Practical | Fit |
|---|---|---|---|---|---|
| HaWoR | Video in. Focal length optional (default 600). Runs its own masked DROID-SLAM plus Metric3D. Out: world-space MANO (translation, rotation, 45 pose, shape) and a validity flag per hand per frame, in a joblib file. Infills hidden frames with its 120-frame infiller. Hands found by a YOLO detector; boxes, tracks and masks are saved [src: `hawor_video.py`, `tools.py`] | **The saved validity flag cannot separate observed from inferred.** It is set to 1 over the whole infilled window (`hawor_video.py:362`, checked myself). No per-joint confidence and no 2D keypoint confidence. Pinhole assumed; fisheye not confirmed. Handedness by detector majority vote per track | Save the observed mask from before infilling (line 291), a small patch. Get 2D keypoint confidence from RTMW or from reprojection. Undistort fisheye. Swap its SLAM for our stage 1 when another camera candidate wins | Models CC BY-NC-ND. MANO separate. CUDA hard-coded. Training not released [src] | Adapter, small |
| MINT | RGB at 378x518, windowed for long video. Predicts its own camera and field of view, so no intrinsics and no SLAM. Out: `prediction.npz` with camera-frame MANO per hand, a presence logit and a hand confidence [src: `runner.py`, `engine.py`]. Real repo: ZZJ-Asher/wuji-ego-mint; mint-icra/mint is 404 | **The CLI smooths hands by default** (UKF + RTS smoother, `--hand-mode smooth`). The engine default is unsmoothed. The key for world composition is not confirmed. Fisheye not stated | Run with smoothing off (`hard`) so stage 6 does the smoothing. Lift to world with our camera, or test its own camera. Threshold presence into observed/inferred | Code MIT. Checkpoint licence not stated. NVIDIA ≥ 24 GB [src] | Adapter |
| EgoHandWorld | Video in. ViPE camera, intrinsics estimated or given. Out: `result.npz` with camera-to-world pose in metres, per-hand valid flag and detection score, and 21 world-space joints in MANO order. Hands are **SOMA-Hand** (NVIDIA EgoHand), not MANO [src: README, checked myself] | **No MANO parameters**, only joints plus SOMA parameters. Gaps of up to 5 frames are filled and marked valid, with no separate inferred flag. World = first-frame camera, OpenCV axes, not gravity-aligned | Fit MANO to its 21 joints, or convert SOMA to MANO. Re-mark short filled gaps as inferred. Rotate the world into our gravity frame | Licence not stated. NVIDIA EgoHand and ViPE carry their own terms (not checked) [src] | Adapter, larger (hand model change) |
| ACE-Ego-Hand | Video in. Either K given or K-free (writes its own fitted pinhole). **Pinhole only; undistort fisheye first** [src: `infer_video.py`]. Out: one pickle per clip with camera-frame MANO, fixed left/right slots, 2D joints, a presence decision (`claim`), and two raw scores: visible-in-frame and exists-in-3D. Every pose array is NaN where the hand is not visible [src, checked myself] | Its predictions for hidden frames are computed and then thrown away (see stage 5). Camera frame only. The project doc says its output is already smooth; no smoothing code was found in `infer_video.py`, so that is not confirmed. Metric units not stated in code | Undistort fisheye to pinhole and map outputs back. Gate on the 3D-exists score and mark low-visibility frames inferred. Lift to world with our camera | Code MIT, checkpoints CC BY-NC 4.0. Needs Wan2.2-Fun-5B. No VRAM stated [src] | Adapter |
| ViDiHand2 | Code at NTUYWANG103/ViDiHand (pushed 24 Nov 2026). Video plus a camera JSON, **intrinsics required**. Out: 21 joints per hand in metres in the camera frame, MANO via `joint2mano`, per-frame presence, valid above a threshold [src: `vidihand_v2/inference.py`, `utils/io.py`] | Intrinsics needed, so it depends on stage 1. Camera frame. Fisheye and detector not confirmed | Feed stage 1 intrinsics (undistort if needed). Lift to world. Presence → observed/inferred | Repo and checkpoint licence not stated. CUDA only [src] | Adapter, licence unclear |
| RTMW via rtmlib | 2D only. Per frame: whole-body keypoints and scores in pixels, including hands and elbows. Keypoints scoring under 0.3 are set to None. YOLOX person detector; boxes not returned [src: `solution/wholebody.py`] | Not a 3D hand candidate. It is the 2D keypoint-with-confidence and elbow source | Use as the confidence source for stage 6's reprojection term and for elbows (I9) | Apache-2.0. ONNX Runtime, runs on CPU [src] | As-is, as a helper |

**Shared layers:** every 3D candidate except HaWoR and EgoHandWorld is camera-frame, so lifting to the world frame with stage 1's camera is a common layer. No candidate gives the observed/inferred flag directly. Each needs its own small rule, built on what it does expose (pre-infill mask, presence score or 3D-exists score).

## Stage 3: body

**Plan needs:** a body per frame in the world frame, convertible to SMPL-X for stage 7. Elbows for the forearm line. Body shape and height. A wrist that agrees with stage 2's wrist. Fed by our own head trajectory and wrists, not Aria's.

| Candidate | Gives as released | Gap | Extra layer | Practical | Fit |
|---|---|---|---|---|---|
| EgoAllo | **Loads Aria data only.** `InferenceInputTransforms.load` asserts exactly one `.vrs` file and reads Aria MPS files: the closed-loop trajectory, semidense points for the floor, and optional wrist/palm poses. Hands can also come from a HaMeR pickle in the camera frame [src: `inference_utils.py`, checked myself]. Out: SMPL-H (21 body joints, 15 per hand, betas, root and head transforms, contacts) in a metric world frame [src: `3_aria_inference.py`] | No input path for our own trajectory or wrists. No elbow array. SMPL-H, not SMPL-X | Write a loader that builds its head-trajectory and hand-detection structs from our stage 1 and 2 outputs, and the floor from our plane fit. Get elbows by forward kinematics. SMPL-H → SMPL-X (stage 7) | MIT. JAX with CUDA 12, Python 3.12. SMPL-H files from the MANO sign-up [src] | Adapter (the loader is the biggest of these) |
| OmniEgoCap | **Takes our data directly.** `prepare_input.py trajectory` takes a TUM or npz camera trajectory (metric, z-up, `--floor_z`), wrist poses as an npz of (M, 2, 4, 4), and a camera-to-head 4x4 [src: `adapters/trajectory.py`]. Out: SMPL-H, one shape per sequence, gravity-aligned, floor at z = 0 [src: project page] | Wrists only, no fingers (ours come from stage 2 anyway). SMPL-H, not SMPL-X. Elbows by forward kinematics. The flat-ground limitation in the project doc was not found in its README | Convert our trajectory and wrists to its npz. Calibrate camera-to-head once per mount. SMPL-H → SMPL-X | Code MIT, checkpoint CC BY-NC 4.0. CUDA 11.8, theseus built from source [src] | As-is plus the shared SMPL-X conversion |
| ReViV | RGB only, 2 s windows. Out: a 21-joint body skeleton, 21-joint hands in the camera frame, camera (9 values), gaze, at 30 fps [src: `demo_infer.py`] | Skeleton, not a body model, so no shape and no SMPL-X. Windows must be stitched. Weights licence and "intrinsics optional" not confirmed | Fit SMPL-X to the skeleton per frame. Stitch the 2 s windows. Move into our world frame using our camera | Code Apache-2.0. Gated NVIDIA Cosmos tokenizer. CUDA 12.4 [src] | Adapter |
| UniEgoMotion | **Code is released** (the project doc says unknown). Out: SMPL-X with hand pose, head-centric [src: `dataset/smpl_utils.py`] | Reads only its own preprocessed Ego-Exo4D `.pt` files and DINOv2 features. No loader for other video found. No licence file | A preprocessing path that makes its inputs from our video and trajectory. Undoing its head-centric representation into our world frame | Licence not stated. Needs the 35 GB gated EE4D-Motion data and an L40S-class GPU (as tested) [src] | Adapter, licence unclear |
| RESELF | README is still a TODO list [src] | No code or weights | — | — | Not yet |

**Shared layer:** every candidate except UniEgoMotion outputs SMPL-H or a skeleton, so the SMPL-H → SMPL-X conversion (stage 7) is needed whichever one wins.

## Stage 4: objects

**Plan needs:** per handled object: a mask track, a mesh at metric size good enough to grasp in simulation, a 6D pose per frame in the world frame, plus support surfaces. Monocular RGB only, with depth from stage 1.

The stage is a chain: mask track (SAM 2 or 3, as in 0b), then mesh, then pose.

| Candidate | Gives as released | Gap | Extra layer | Practical | Fit |
|---|---|---|---|---|---|
| SAM 3D Objects (mesh) | One RGB image plus a mask in. Out: a Gaussian splat (.ply), a .glb mesh with vertex colour, and a layout as `rotation`, `translation`, `scale`. An optional pointmap input, with a depth model used to compute one [src: `notebook/inference.py`, `inference_pipeline.py`] | **No metric scale in the repo.** `scale` is a model output, and nothing converts it to metres [src]. The project doc's "scaled using metric depth" is our plan, not something the repo does | Pick the clearest frame. Scale the mesh by matching its rendered depth to stage 1's metric depth inside the mask. Test whether passing our own pointmap fixes scale. Convex-decompose and give it mass for MuJoCo (I11) | SAM License. Weights gated. Linux, **32 GB VRAM** [src: `doc/setup.md`] | Adapter |
| FoundationPose (pose) | `register(K, rgb, depth, mask)` on the first frame, then `track_one(rgb, depth, K)` per frame. Out: a 4x4 object-in-camera pose per frame [src: `estimater.py`, `run_demo.py`] | **Needs depth on every frame**, and there is no RGB-only path in the code [src]. We have no depth sensor. Mesh units must match depth units (inferred). Pose is in the camera frame, not the world | Feed it stage 1's estimated metric depth in place of sensor depth: its error goes straight into the pose. Put mesh and depth in the same units. Multiply by the stage 1 camera-to-world pose. Re-register after a full occlusion | NVIDIA Source Code License: non-commercial, "research or evaluation purposes only" [src: LICENSE, read 2 Dec 2026]. Weights on Google Drive, not gated. The authors' Docker image has the environment; only `mycpp` needs building [bench: 2 Dec 2026] | Adapter. Depth quality is the open risk |
| RGBTrack (pose, no depth) | A FoundationPose fork. `run_demo_without_depth.py`: first-frame mask and an accurate-scale mesh in, no depth; registers by bisecting a depth guess until the drawn outline matches the mask area, then calls `track_one` with a zero depth image. Also ships XMem mask tracking and a Kalman filter for lost tracks [src: repo at 23e43f8, read 2 Dec 2026] | Depth comes only from apparent size, so a mask or mesh-size error becomes a depth error. Same networks as FoundationPose, which were trained with depth | Run on 2 Dec 2026 as our own copy of the scheme on stock FoundationPose (see project doc, stage 4) | LICENSE file is NVIDIA's (first line read only) | Adapter |
| MegaPose (pose, RGB) | Coarse then refine from RGB, K, a box and a mesh. `run_inference_pipeline(..., coarse_estimates=...)` lets a prior pose skip the coarse stage. Mesh units are millimetres [src: research agent's read of the repo, 2 Dec 2026; not re-read by me] | No tracker; the per-frame loop is ours. BOP AR 0.547 against FoundationPose's 0.734 [src: BOP leaderboard, via the same read] | Not run | Apache-2.0; weights from an Inria server, not gated | Adapter |
| WAPR (pose, depth) | RGB-D, K, metric mesh, mask or box. BOP AR 0.845 (v2) and 0.806 at 0.72 s (v2.1) [src: same read] | Needs depth. No Docker; builds TensorRT parts | Not run | Code LGPL-2.1, weights CC BY-ND 4.0 | Adapter |
| Support surfaces | None. Plane fit on stage 1's depth (I7) | — | Write it | — | Written here |

**Check against the doc:** both points (SAM 3D has no metric scale; FoundationPose needs depth) are now in the project doc's stage 4 text.

## Stage 5: motion prior

**Plan needs:** takes stage 2 observations with gaps and stage 4 object trajectories. Gives a complete hand trajectory and contact labels, guided by the observations, with filled frames marked inferred.

| Candidate | Gives as released | Gap | Extra layer | Practical | Fit |
|---|---|---|---|---|---|
| HaWoR infiller | A transformer over 120-frame windows. A frame counts as missing when HaWoR made no prediction for that hand. Input: world-space MANO (translation, rotation, 45 pose, 10 shape) for both hands, plus a validity mask. Slerp and extrapolation as preprocessing [src: `hawor_video.py` `hawor_infiller`, `infiller/lib/model/network.py`] | **No object input and no contact labels.** It does not treat out-of-view differently from hidden behind an object | Feed it any stage 2 candidate's world-space MANO plus our observed mask. Mark its frames inferred. Contact labels have to come from elsewhere (stage 6 terms, or a learned prior) | Licence not stated by GitHub (NOASSERTION) [src] | Adapter, partial: no objects, no contact |
| ACE-Ego-Hand's own fill | **No separate fill step.** The model predicts both hands on every frame. The script then blanks out (NaN) every frame whose "visible in this frame" score is ≤ 0.5. A second score, "exists in 3D", stays high for hands that are hidden or out of frame [src: `infer_video.py`, checked myself] | Its predictions for hidden frames are computed and then thrown away. Camera frame only. No objects, no contact | Gate on the 3D-exists score instead, and mark frames with low visibility but high 3D-exists as inferred. Lift to world with our camera | See stage 2 | Adapter, partial |
| WHOLE | Project page still says "Code (Coming Soon)", with the link pointing to `#` [src]. Rechecked 1 Dec 2026: still no code found. The paper says "Code and model will be public upon acceptance" [src: arXiv 2602.22209 v1, Introduction]. **Test-time inputs:** metric SLAM camera, an object template (BPS descriptor), HaWoR's hand trajectory, 2D hand and object masks and hand joints, and per-frame contact labels from a VLM (GPT-5) [src: Sec. 3.1, 4]. Trained on 2,443 HOT3D-CLIP sequences of 150 frames, 120-frame window [src: Sec. 4]. **Hands (Table 1, all frames only, no occluded split):** WA-MPJPE 3.26 cm vs HaWoR 3.76; W-MPJPE 10.41 cm vs HaWoR 11.26 and FoundationPose+HaWoR 9.16; PA-MPJPE 6.67 vs 8.99 mm [src]. **Objects (Table 2, AUC of ADD, higher is better):** all frames 51.1 vs FoundationPose 36.1; out-of-view 28.8 vs 4.8 [src]. Denoiser about 12.35M parameters [src: appendix, read only through a summary, not verbatim] | No code. Needs a mesh per object and a VLM call per clip. Its hand gain over HaWoR is about 0.5–0.9 cm on world error, and a simple FoundationPose+HaWoR baseline beats it on W-MPJPE. Its big gain is on objects out of view | — | — | Not yet |
| Trained here | — | The only route to a prior that uses object motion and outputs contact (U8, U9) | Train on ARCTIC, HOT3D, GRAB, OakInk2, DexYCB | Training on NVIDIA | Research |
| Grasp lock (**Proposed**, 1 Dec 2026) | None. Written here. When a hand goes hidden while touching a stage 4 object, store its last pose in the object's frame and move it with the object's trajectory. If it reappears on the object, blend entry and exit grasps in object coordinates. Contact from fingertip-to-mesh distance and speed on visible frames (U15), kept through the locked span | Needs a mesh and pose from stage 4. Freezes the grasp, so a regrasp while hidden is wrong. Object-pose error goes straight into the hand | Write it | Mac | Written here. Baseline every trained prior must beat |
| Track-anchored lock (**Proposed**, 1 Dec 2026) | None. Written here. When a hand goes hidden, take 3D tracks of scene points near its last visible pose (a 2D point tracker such as CoTracker, lifted with stage 1 metric depth). Fit a rigid transform to those points each frame (least squares with outlier rejection) and carry the hand with it. Blend to the exit pose if the hand reappears | Assumes the hand moves rigidly with nearby points: no regrasp, no finger motion. Cloth and bags bend, so it is only a local approximation there [est] | Write it. No mesh, no object pose, no training. Contact labels as in the grasp lock | Mac | Written here. The no-training version of "uses the dynamics of the environment" |
| Point-track-conditioned prior (**Proposed**, from an outside suggestion the user shared, 1 Dec 2026) | None. A diffusion prior over hand motion, conditioned on the camera trajectory, visible-frame hand estimates and 3D tracks of nearby scene points instead of object meshes. Trained with random masking, including long gaps during contact, and guided at test time as WHOLE does | Training data is rigid and articulated objects only, so the link between moving cloth and a hidden hand is never learned [est]. Same plausible-not-true risk as any prior | Train on ARCTIC and OakInk2: both have egocentric video and mocap, so real point tracks can be computed on the training clips [est] | Training on NVIDIA | Research. Must beat the track-anchored lock on the full-occlusion stratum (I11c) |

**What no candidate covers:** using object motion to place a hidden hand, and contact labels. That is the core "X-Ray" idea (U9), and nothing released does it.

## Stage 6: global solve

No candidates. Written here (I12). Listed only for what it expects from the stages above.

## Stage 7: retarget and scene build

**Plan needs:** SMPL-H body plus MANO hands in, then a MuJoCo model per clip out. The human has articulated fingers and is scaled to the clip's body shape, with objects as convex pieces with mass. Also a reference trajectory in the model's joint coordinates.

| Candidate | Gives as released | Gap | Extra layer | Practical | Fit |
|---|---|---|---|---|---|
| smplx `transfer_model` (SMPL-H → SMPL-X) | Fits SMPL-X to per-frame meshes using correspondence files from the SMPL-X site. Config `smplh2smplx_as.yaml`. Out: SMPL-X parameters as a pkl [src: smplx README]. The README says never to copy parameters between models | Works on meshes, so every frame has to be written out as a mesh first. Slow per frame (not measured) | Batch it: parameters → meshes → fit → merge. Check that the wrists still match stage 2 after fitting | Non-commercial scientific use [src] | Adapter, needed for every body candidate except UniEgoMotion |
| SMPLSim generator | `SMPL_Robot` writes MJCF for `smpl`, `smplh`, `smplx` or `mano`. `freeze_hand` **defaults to True** in code (fingers locked), so it must be set to False. SMPL-X uses 20 shape values. Finger collision is capsules and boxes [src: `smpl_local_robot.py`] | Finger joint names not confirmed. MuJoCo version is inconsistent: `mujoco>=3` in pyproject, `>=2.3.7` in requirements | Set `freeze_hand=False`. Map MANO finger pose onto its joint order. Check fingertips in kinematic playback (I14) | BSD-3 [src] | Adapter |
| ProtoMotions SMPL-X humanoid | Ships `smplx_humanoid.xml`: 52 bodies, 153 joint DoF, Z up. Finger bodies are named per finger (Index1 to 3, etc.). Fingers have lower gains [src: `docs/source/robots/smplx.rst`]. Motion comes in as AMASS-style .npz (axis-angle plus root translation) through `convert_amass_to_motionlib.py` [src] | One fixed body shape, as far as seen. Whether it can be regenerated per clip's body shape is not confirmed | Write our stage 6 output as AMASS-style .npz. Per-clip body shape needs a different route, or this fixed model | Apache-2.0 [src] | Adapter if one body shape is acceptable |
| Scene builder | None. Objects from stage 4, surfaces, a jittered layout matching the reference (project doc, section 1) | — | Write it (I11, I15) | — | Written here |

## Stage 8: physics tracking

**Plan needs:** a policy or optimizer that makes the fingered MuJoCo human follow the reference under physics and move the objects as in the video, for 100 clips. Training on rented NVIDIA, lighter work on the Mac.

Read from READMEs and repo metadata only: the subagent's code search was rate-limited, so file-level input formats here are **not confirmed**.

| Candidate | Gives as released | Gap | Extra layer | Practical | Fit |
|---|---|---|---|---|---|
| Omnigrasp | SMPL-X humanoid with fingers that grasps and carries objects (GRAB objects). **Training code released 21 Aug 2025.** Only the data-processing code is still TODO [src: README, checked myself] | Isaac Gym, not MuJoCo. Trained on GRAB, OakInk and OMOMO objects, not ours. GRAB is still needed for pre-grasp and initial poses | Port the policy to MuJoCo (simulator gap in contact), or train in Isaac Gym and only render in MuJoCo. Write the missing data processing for our clips | No licence listed. Isaac Gym: Linux, Python 3.8, NVIDIA [src] | Adapter, large |
| PHC | Motion tracking for SMPL and SMPL-X humanoids, with fingers supported. MJCF via SMPLSim. Evaluation in Isaac Lab [src: README] | No object interaction. Isaac Gym for training | Body tracker underneath a per-clip hand-object layer, if ported | Licence NOASSERTION [src] | Adapter, partial |
| ProtoMotions | Backends: Isaac Gym, Isaac Lab, Newton (uses MuJoCo Warp), MuJoCo CPU. **Genesis backend removed 28 Oct 2026.** Ships the fingered SMPL-X MJCF [src: `requirements_*.txt`, README] | The MuJoCo CPU backend runs one environment only. A pretrained fingered-human checkpoint is not confirmed (the README points to a G1 robot policy) | Train on Newton (MuJoCo Warp) with our references. Add objects and a task reward | Apache-2.0 [src] | Adapter. Most of the framework is there |
| mjlab | RL on MuJoCo Warp with an Isaac Lab-style API. Motion imitation for Unitree G1 [src: README] | No human hand found. Robot-focused | Add the SMPL-X MJCF and the tracking task ourselves | Apache-2.0. Training needs NVIDIA; macOS for evaluation only [src] | Adapter |
| MuJoCo Warp / MJX | MuJoCo Warp: beta, "designed for NVIDIA hardware", CPU for debugging [src: README]. MJX on a Mac: unresolved (the JAX install guide conflicts with the project doc) | A simulator, not a tracker | Everything above the simulator | Apache-2.0 | Building block |
| MuJoCo MPC | Predictive sampling, iLQG, gradient descent. Humanoid mocap-tracking demo. Tested on macOS 12 and Ubuntu [src: README] | Not a learned policy. Fingers and objects not shown | Per-clip trajectory optimization task (route 3) with our model and reference | Apache-2.0. Runs on a Mac [src] | Adapter. The Mac route |
| Genesis | Imports MJCF, URDF and meshes. Targets CUDA and Apple Metal among others. Has a Shadow Hand example [src: README] | Not MuJoCo, so it is a different simulator from the deliverable. Dexterous training not confirmed | Train here and replay in MuJoCo (simulator gap) | Apache-2.0 [src] | Adapter, sim mismatch |
| ManipTrans | Bimanual hand-object transfer. Isaac Gym Preview 4. OakInk-V2 and GRAB data. Also loads SMPL-X body data, so "floating hands only" may be wrong [src: README] | Isaac Gym. Body coverage not confirmed | Design to borrow (residual over an imitator), not to run as-is | **GPL-3.0** [src] | Design reference |
| DexMachina | Hand-only bimanual, ARCTIC assets, Genesis fork, rl-games [src: README] | Hands only. Not MuJoCo | Borrow its decaying object-assist force (curriculum) | MIT [src] | Design reference |

**Still true:** no released, pretrained tracker runs a fingered human in MuJoCo that moves objects. Every route needs training on NVIDIA except MuJoCo MPC.

## Summary: extra layers to write

Each layer once, with who needs it and the integration task it belongs to (project doc 5.1). Layers marked **shared** are needed whichever candidate wins, so they are worth writing first.

| Layer | Needed by | Task | Size |
|---|---|---|---|
| **Gravity and floor fit** (shared) | Every stage 1 candidate. None outputs them | I7 | Medium |
| **Metric depth per frame and one scale per clip** (shared) | Every SLAM candidate. Metric3D per frame, aligned to the SLAM depth | I5, U7 | Medium |
| **Fisheye undistortion, and mapping results back** (shared unless ViPE wins) | HaWoR, DROID-SLAM, MegaSaM, VGGT, Metric3D, ACE-Ego-Hand. Not ViPE (MEI model) | I4, I5 | Small |
| **Held-object masks before SLAM (0b)** (shared) | Every SLAM candidate. HaWoR masks hands only, ViPE only what it is prompted for | I6 | Medium |
| Camera frame → world for hands | MINT, ACE-Ego-Hand, ViDiHand2, ReViV | I4 | Small |
| **Observed/inferred rule** (shared) | Every stage 2 candidate, each from a different signal: HaWoR's pre-infill mask, MINT's presence, ACE's two scores, ViDiHand2's presence | I4, I13 | Small each |
| Smoothing off | MINT (CLI default is on). Check ACE | I4 | Trivial |
| Other hand model → MANO | EgoHandWorld (SOMA-Hand), ViDiHand2 (joints → MANO via its own `joint2mano`) | I4 | Medium for EgoHandWorld |
| Body input loader | EgoAllo (Aria-only loader), UniEgoMotion (its own preprocessed features) | I8 | **Large** for both |
| **SMPL-H → SMPL-X** (shared) | Every body candidate except UniEgoMotion. Mesh-based fitting per frame through `transfer_model` | I14 | Medium, slow per frame |
| Skeleton → SMPL-X fit | ReViV | I8 | Medium |
| Elbows by forward kinematics | EgoAllo, OmniEgoCap | I9 | Small |
| Metric scale for the object mesh | SAM 3D Objects | I10 | Medium, and the accuracy matters for grasps |
| Estimated depth in place of sensor depth | FoundationPose | I10 | Written and measured 2 Dec 2026: Metric3D depth gives a 159 mm median object error on OakInk2 against 5 mm with true depth [bench]. Not usable as is; see the project doc, stage 4 results. On DexYCB (3 Dec 2026) Metric3D depth gives 98 mm, worse than no depth (26 mm), and real sensor depth gives 9 mm [bench] |
| Unfreeze fingers, map MANO onto the humanoid's finger joints | SMPLSim, ProtoMotions | I14 | Small |
| Port or retrain the physics tracker in MuJoCo | Omnigrasp, PHC (Isaac Gym). ProtoMotions trains on Newton (MuJoCo Warp) | I17, U10 | **Large** |
| **Contact labels and object-guided fill** | No candidate does it | U8, U9 | Research |

**Where the stages stand** (counting extra layers, not ranking; the eval still picks):

| Stage | Fewest layers | Notes |
|---|---|---|
| 1 | ViPE | Fisheye, masking and gravity estimate built in. Its gravity is not saved and depth is "near-metric" |
| 2 | HaWoR | A one-line patch keeps the observed mask. MINT and ACE close behind |
| 3 | OmniEgoCap | Takes our trajectory and wrists directly. EgoAllo needs a new loader |
| 4 | — | One chain: SAM 2 or 3, SAM 3D Objects, FoundationPose. Metric scale is open. Depth is measured (2 Dec 2026): FoundationPose works with true depth and not with Metric3D depth or none, so a second pose candidate (MegaPose) or a better depth is needed. Real sensor depth (DexYCB, 3 Dec 2026) works for objects on a table (9 mm median) and loses the object in the hand after it is lifted |
| 5 | — | Nothing released uses objects or gives contact. HaWoR's infiller and ACE's discarded predictions are fallbacks |
| 7 | SMPLSim or ProtoMotions | Both have finger joints. SMPLSim regenerates per body shape |
| 8 | ProtoMotions on Newton, or MuJoCo MPC on the Mac | Nothing pretrained with fingers in MuJoCo |

## Measured so far

Added 2 Dec 2026. Everything above this section is from reading repos. This section is from running them [bench]. Details and limits are in the project doc, Stage E.

| Candidate | Built and run? | What running it showed that reading did not |
|---|---|---|
| HaWoR | Yes: its demo clip, DexYCB s0 test (77,004 frames), 8 OakInk2 sequences | Its demo needs a display; a virtual one works. `pip install -r requirements.txt` replaces its pinned PyTorch unless constrained. The pre-infill mask is recoverable from files it already writes, so the patch this doc lists is not needed. Frames with no estimate are zeros, not NaN. It can output NaN on frames it flags valid. With no `--img_focal` the focal length is a fixed 600 px, not an estimate. Its detector found only 89% of in-view hand-frames on OakInk2. Fingertips use different mesh vertices from OakInk2's and DexYCB's ground truth |
| MINT | Yes: 8 OakInk2 sequences | Nothing to compile. Needs `chumpy` for the MANO files, which its requirements omit. The CLI defaults to 15 fps and 160 frames, so both must be raised for a whole clip. Finger pose is level with HaWoR (7.2 against 7.6 mm PA-MPJPE on the same frames). Its raw hand depth and camera scale are worse (wrist +14 cm against +5 cm; trajectory scale 0.56 to 1.18 against 0.82 to 1.02), but it predicts its own focal length and HaWoR was given the true one. MINT also stretches every frame to 518×378, so a 16:9 clip reaches it distorted; fed frames in its own shape, its focal estimate is still 0.72 to 1.46 times the true value. With the true focal length applied afterwards, MINT's camera-frame hand error drops from about 170 mm to between 67 and 85 mm depending on the adapter (the 67 came from a first adapter that pushed hands off their pixels; the sound one, `pipeline/refocus_clip.py`, gives 85), so about level with HaWoR, not clearly below it (corrected 2 Dec). **It has no input for known intrinsics; an adapter that applies them is the extra layer it needs.** About 100 s per 30 s clip against HaWoR's 9 min |
| Metric3D v2 (ViT-L, the copy inside HaWoR) | Yes: every frame of the 8 OakInk2 sequences, about 2 frames a second on the A100 | Depth at the hand is +60 mm off on average and 0 to +134 mm by sequence, no better than the hand candidates' own depth. A table plane fitted to it is tilted 3 to 6 degrees. Usable for a rough plane and camera height; not for hand depth or gravity to 3 degrees |
| GeoCalib (cvg/GeoCalib 1dedb29; code Apache-2.0, weights CC BY 4.0 [src: README, read 2 Dec 2026]) | Yes: one sequence | Gravity is a median 80 degrees off on a head-mounted camera looking down at a table. Dropped for this kind of footage |
| OmniEgoCap (KyungWonCho/OmniEgoCap fdcbd4a; code MIT, checkpoint CC BY-NC 4.0 [src: README, read 2 Dec 2026]) | Yes: 23 OakInk2 and 14 ARCTIC sequences, three seeds on OakInk2 | Builds on CUDA 11.8 with theseus from source (12 min). Takes our camera path, wrists and one camera-to-head transform directly; about 30 s per clip. Elbows 128 mm (OakInk2) and 66 mm (ARCTIC) with perfect inputs, 140 and 113 mm with ours. Needs gravity and floor height it cannot get from a tabletop clip; with a wrong up direction it loses about half its advantage. Its guess for an unseen wrist is 28 to 39 cm off |
| Every other candidate | No | — |

## Access check of the spec's unread tools (4 Dec 2026)

The tools `pipeline-spec.md` named from memory, read through the GitHub API and Hugging Face's model API. Two subagents did the reading; the claims that change a verdict were re-read by hand: both licences, the dead 100DOH links, the live EgoHOS link, SAM 3D's gate and WHOLE's page. Nothing was cloned, installed or run, so every "feasible" here is from the pins, not a build. Commits are the default branch's head on 4 Dec 2026.

| Tool | Repo and commit | Licence: code / weights | Weights: where, live, gated | Inputs and output | Build | Fit |
|---|---|---|---|---|---|---|
| Depth Pro | apple-aiml-research/ml-depth-pro 9e65e4d (apple/ml-depth-pro redirects) | Apple's sample-code licence for both: use, modify and redistribute, no non-commercial clause (LICENSE, read by hand) / HF card `apple-amlr` | Apple CDN `depth_pro.pt`, HEAD 200, no login; HF `apple/DepthPro` not gated | Colour only. Metric depth plus its own focal length (`focallength_px`) [src: README] | torch, timm, numpy<2; no compiled ops | Good for 1.3 |
| UniDepth V2 | lpiccinelli-eth/UniDepth 8d8cfe4 | **CC BY-NC 4.0** (LICENSE, read by hand) / not stated on HF; treat as NC | HF `lpiccinelli/unidepth-v2-vitl14`, not gated | Colour only. Metric depth plus intrinsics; true intrinsics optional [src: README] | torch ≥ 2.4, xformers; a compiled patch op built for sm 7.5 to 8.6 (H100 by PTX) | Good for 1.3, research use only |
| Depth Anything (as MegaSaM uses it) | mega-sam/mega-sam a27b4e6 | MegaSaM Apache-2.0, but it vendors UniDepth (CC BY-NC) | Depth Anything **V1** ViT-L from the LiheYoung HF space (HEAD 200); UniDepth V2 pinned by revision [src: `UniDepth/scripts/demo_mega-sam.py` line 77, read by hand]; RAFT from Drive (not checked) | — | **Old stack:** Python 3.10, PyTorch 2.0.1, CUDA 11.8, compiled `base` [src: `environment.yml`] | 1.1 candidate runs, but needs its own container |
| 100DOH hand-object detector | ddshan/hand_object_detector e6eec71 (2023) | MIT / not stated | **Both Google Drive weight files are gone** ("file does not exist", checked in a signed-in browser). The lab's download page has a certificate error | Hand boxes, contact state, box of the touched object | PyTorch 1.12, CUDA 11.3, compiled Faster R-CNN ops | **Dropped: no weights** |
| Hands23 | EvaCheng-cty/hands23_detector 1bc0f91 (2024) | MIT / not stated | UMich lab server (fouheylab). The folder page is a 404, but `model_hands23.pth` itself downloads (the user, in a browser, 4 Dec). The server's **certificate fails verification**, so fetch it on the Mac and copy it to the box. Issue #1 (Dec 2024, a timeout) is unanswered | Per hand: box, side, contact, first and second object boxes and masks, grasp type [src: README] | Python 3.10, PyTorch 2.0, CUDA 11.8, detectron2 from source | Best fit for 4.1 if the weights can be fetched |
| EgoHOS | owenzlz/EgoHOS cd9bdf4 | MIT / not stated | Drive `work_dirs.zip`, live (checked in browser) | Left and right hand masks, contact boundary, first- and second-order interacting-object masks | **PyTorch 1.11, mmcv-full 1.6, CUDA 11.3** [src: `requirements.txt`, read by hand] | Fits 4.1 and 0b.1; needs a legacy container |
| ViTPose | ViTAE-Transformer/ViTPose c050ed2 | Apache-2.0 | OneDrive, HEAD 403 | Whole-body keypoints | PyTorch 1.9, mmcv 1.3.9 | Use easy_ViTPose instead |
| easy_ViTPose | JunkyByte/easy_ViTPose bb98603 | Apache-2.0 / not stated | HF `JunkyByte/easy_ViTPose`, not gated | COCO-WholeBody, elbows and wrists with confidence | torch > 2.0, no mmcv | Feasible for 3.3 |
| MediaPipe Pose Landmarker | google-ai-edge/mediapipe bd21a99 | Apache-2.0 / not stated | Bundled with the pip package | Elbows (13, 14) and wrists (15, 16) with visibility. Egocentric view: not stated | `mediapipe` 0.10.21 has Linux x86 wheels for Python 3.10 to 3.12; the newest release has none | Easy; untested on a head-camera view |
| RTMW (rtmlib) | Tau-J/rtmlib 5ea82df | Apache-2.0 / not stated (trained on 14 datasets) | download.openmmlab.com, both HEAD 200 | Whole-body 2D keypoints with scores | onnxruntime only | Feasible for 3.3; already in the table above |
| SAM 3D Objects | facebookresearch/sam-3d-objects f91db41 | SAM License | HF `facebook/sam-3d-objects`, gated (manual). **The user's account already has access** (HF page, 4 Dec) | — | 32 GB VRAM; cu121 stack with spconv, kaolin, gsplat, pytorch3d and flash-attn built from source | Access done; build is the risk |
| MegaPose (HappyPose) | agimus-project/happypose 6278e12 (dev) | BSD-2-Clause / not stated | Inria mirror lists `coarse-rgb`, `refiner-rgb`, `refiner-rgbd`; HEAD 200, no login | — | As `box/components/megapose/setup.sh` | Nothing found that needs the user beyond a running box |
| WHOLE | judyye.github.io/whole-www | — | Project page still shows "Code (Coming Soon)" (checked in browser) | — | — | Not released |

Other hand and object segmenters found while searching, **suggestions only, weights not checked:** InterFormer (yuggiehk/InterFormer, Apache-2.0, May 2026, mmsegmentation so the same legacy pin) and CaRe-Ego (yuggiehk/CaRe-Ego, no checkpoint linked).

## Corrections to the project doc

These reads contradicted what [xray-rebuild-project.md](xray-rebuild-project.md) said. **Applied there on 30 Nov 2026**, tagged "candidates doc, read 30 Nov 2026". Kept here as the record of what changed.

- **Stage 1:** no candidate outputs gravity or a floor, and no SLAM candidate saves metric dense depth per frame. ViPE handles fisheye (MEI). DROID-SLAM has no mask input.
- **Stage 2:**
  - MINT's real repo is ZZJ-Asher/wuji-ego-mint.
  - EgoHandWorld outputs SOMA-Hand, not MANO.
  - MINT's CLI smooths by default.
  - ACE's "already smooth" is not confirmed. ACE does not fill hidden frames; it blanks them.
  - HaWoR's saved validity flag loses observed vs inferred.
  - ViDiHand2 is read: code and weights exist, licence not stated.
- **Stage 3:**
  - EgoAllo loads Aria data only and gives no elbows.
  - UniEgoMotion's code is released and outputs SMPL-X with hands, but needs Ego-Exo4D-derived inputs.
  - OmniEgoCap's flat-ground limitation was not found.
  - ReViV's weights licence and optional intrinsics are not confirmed.
- **Stage 4:** SAM 3D Objects does not output metric size. FoundationPose needs depth on every frame, and Metric3D's depth is not good enough for it (measured 2 Dec 2026, project doc stage 4); a RealSense's is, for objects at rest (measured 3 Dec 2026 on DexYCB). SAM 3 and SAM 3D are under the SAM License, not Apache.
- **Stage 5:** ACE has no fill step to use as a candidate as-is. HaWoR's infiller triggers on any missing detection, not only out-of-view.
- **Stage 7:** SMPL-H → SMPL-X goes through mesh fitting; parameters cannot be copied. SMPLSim's `freeze_hand` defaults to True.
- **Stage 8:**
  - Omnigrasp's training code was released on 21 Aug 2025.
  - ProtoMotions dropped Genesis on 28 Oct 2026, and a fingered pretrained checkpoint is not confirmed.
  - ManipTrans is GPL-3.0 and may not be hands-only.
  - MJX on a Mac is unresolved.

## How this was checked

On 30 Nov 2026, six subagents read each repo's README and code through the GitHub API and the web. Nothing was cloned, installed or run. Five claims that change a fit verdict were re-read in the source by hand:
- EgoAllo's Aria-only loader
- Omnigrasp's training release
- ACE's NaN gating
- HaWoR's validity overwrite
- ViPE's wide-angle camera model and saved artifacts

Rows marked "not confirmed" were not found in the source. The stage 8 rows are from READMEs only.

## Not covered

- **Stage R** has no candidates. We write the synthetic renderer (I18) and the pseudo-label loop (I19).
- **Stage E** uses dataset toolkits (HOT3D, ARCTIC, DexYCB) and our harness (I3).
