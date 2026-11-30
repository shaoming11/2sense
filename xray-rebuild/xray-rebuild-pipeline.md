# X-Ray rebuild: pipeline

Status: **Proposed.** Nothing here has been run. **No tool is chosen for any stage.** Each stage lists candidates. All of them run behind one interface, and the eval (stage E) picks, by final pipeline error on the same clips. Full scope, sources and the split of work are in [xray-rebuild-project.md](xray-rebuild-project.md). The post is in [xray-rebuild-post.md](xray-rebuild-post.md).

Personal, non-commercial rebuild of what Markov Robotics showed in their X-Ray thread (27 Nov 2026).

## What goes in and what comes out

**In:** one egocentric video from one camera. No depth sensor, no second view. Hands and forearms work from any egocentric camera. The body, and so the MuJoCo human, needs the camera on the head.

**Out:**

1. **Overlay video.** The original footage with both hands (21 joints each) and both forearms (elbow to wrist) drawn on every frame, including frames where the hand is hidden. Each joint is marked observed or inferred.
2. **MuJoCo scene.** 100 simulated humans, each with articulated fingers, each performing the task from its own source video, with the objects it handled.
3. **Data.** Per frame: MANO parameters and joint positions in a metric world frame, body pose, camera pose, object poses, contact flags, and the observed/inferred flag.

## The pipeline

```
video
  │
  ├─ 1. Camera ────── intrinsics, trajectory, metric depth, gravity, floor
  ├─ 2. Hands ─────── per-frame MANO + 2D keypoints + confidence (noisy, gaps)
  ├─ 3. Body ──────── full body from head path + wrists; elbows for the forearm
  ├─ 4. Objects ───── masks, meshes, 6D pose per frame, support surfaces
  │
  5. Motion prior ─── fills hidden frames from learned hand-object motion
  │
  6. Global solve ─── one optimization over the whole clip, all terms together
  │
  ├──► Overlay video (output 1)
  │
  7. Retarget ─────── motion onto a MuJoCo human with fingers; scene built
  │
  8. Physics ──────── RL tracking policy reproduces the motion under physics
  │        │
  │        └──► back to 6 as a constraint, or straight to the overlay
  │
  └──► 100-human MuJoCo scene (output 2)

  R. Robustness ───── synthetic data + pseudo-labels, retrains stage 2
  E. Eval ─────────── runs on every stage's output, every change
```

## The stages

| # | Stage | What it does | Candidates (eval picks) | State |
|---|---|---|---|---|
| 1 | Camera | Camera intrinsics and path, dense metric depth, gravity direction, floor plane | HaWoR's SLAM (DROID-SLAM + Metric3D), MegaSaM, ViPE, VGGT | HaWoR's checked released. Others from memory, not re-checked |
| 2 | Hands | Detect and track left/right, regress MANO per frame, 2D keypoints with confidence | HaWoR, MINT, EgoHandWorld, ACE-Ego-Hand. ViDiHand2 not yet read | HaWoR, MINT and ACE-Ego-Hand have code and weights. ACE is camera-space only, pinhole only (undistort fisheye first) and already smooths and fills hidden frames itself. DewHand has no code found |
| 3 | Body | Full-body pose from the head trajectory and wrists. Elbows also taken from 2D detection when in frame | EgoAllo, OmniEgoCap, ReViV. UniEgoMotion not yet checked. RESELF when code is out | EgoAllo, OmniEgoCap and ReViV have code and weights. OmniEgoCap takes head path + wrists like EgoAllo and was tested on GoPro. ReViV takes RGB only but outputs a skeleton, not SMPL. RESELF has no code yet |
| 4 | Objects | Segment and track each handled object, build its mesh, estimate 6D pose per frame, find table and floor | SAM 2 or 3, SAM 3D Objects, FoundationPose | SAM 3D Objects checked released (gated). The others from memory, not re-checked. Chain not tested together |
| 5 | Motion prior | Generative model of hand-object motion, guided by the observations, fills occluded spans | HaWoR's infiller, WHOLE, ACE-Ego-Hand's built-in fill, or one trained here | WHOLE code is "coming soon". Likely has to be trained |
| 6 | Global solve | Optimizes the whole clip: 2D reprojection, depth, smoothness, joint limits, bone lengths, penetration, contact, hand wrist = body wrist | To write | Nothing off the shelf |
| 7 | Retarget | Maps body + hands onto a MuJoCo human model with fingers. Builds the scene from stage 4 | SMPLSim's generator (SMPL-X → MuJoCo XML per body shape), ProtoMotions' SMPL-X humanoid | SMPLSim checked: builds SMPL/SMPL-H/SMPL-X humanoids for MuJoCo ≥ 3; finger joints exist but are frozen by default (`freeze_hand`). Not yet run |
| 8 | Physics | RL policy drives the simulated human to follow the reference and move the objects | Omnigrasp / PHC-X (Isaac Gym), ProtoMotions, mjlab (MuJoCo Warp) | **No pretrained tracker with fingers found for MuJoCo.** Has to be trained or ported |
| R | Robustness | Synthetic MANO renders (gloves, blur, low light, steam) plus pseudo-labels from the slow pipeline, to fine-tune stage 2 | To write | Only after the rest works |
| E | Eval | HOT3D, ARCTIC, DexYCB. Joint error, world error, occluded-frame error, jitter, penetration, sim tracking success | Dataset toolkits | Sign-ups needed |

## What makes each claim true

| Claim | Stage that delivers it |
|---|---|
| Tracks under full occlusion | 5 fills the gap, 4 pins it to the object's motion, 8 rejects fills that physics does not allow |
| No jitter | 6. The whole clip is solved at once, so every frame sees its future |
| Rivals stereo depth | 1, with hand size and floor height as extra scale checks |
| Gloves, steam, blur | R |
| mm accurate | Only as joint error after alignment. Reported from E, not claimed in advance |

## The three hard parts

1. **Stage 8.** A physics tracker for a human with fingers that also moves objects, in MuJoCo, for 100 different clips. This is the largest piece and a research problem in its own right.
2. **Stage 4 to stage 7 handoff.** Object meshes, sizes and poses have to be good enough that a simulated hand can actually grasp them. Small errors that look fine in an overlay make a grasp fail in simulation.
3. **Metric scale and floor.** One camera does not give scale for free. If scale or gravity is off, stage 3 gives a wrong body and stage 8 has a human whose feet are not on the floor.
