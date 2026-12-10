# X-Ray rebuild: pipeline

Status: **Proposed.** Nothing here has been run. **No tool is chosen for any stage.** Each stage lists candidates. All of them run behind one interface, and the eval (stage E) picks, by final pipeline error on the same clips. Full scope, sources and the split of work are in [xray-rebuild-project.md](xray-rebuild-project.md). The post is in [xray-rebuild-post.md](xray-rebuild-post.md). Every candidate checked against the plan, with the extra layer each one needs, is in [xray-rebuild-candidates.md](xray-rebuild-candidates.md).

Personal, non-commercial rebuild of what Markov Robotics showed in their X-Ray thread (27 Nov 2026).

## What goes in and what comes out

**In:** one egocentric video from one camera. No depth sensor, no second view. Hands and forearms work from any egocentric camera. The body, and so the MuJoCo human, needs the camera on the head.

**Out:**

1. **Overlay video.** The original footage with both hands (21 joints each) and both forearms (elbow to wrist) drawn on every frame, including frames where the hand is hidden. Each joint is marked observed or inferred.
2. **MuJoCo scene.** 100 simulated humans, each with articulated fingers, each performing the task from its own source video, with the objects it handled.
3. **Data.** Per frame: MANO parameters and joint positions in a metric world frame, body pose, camera pose, object poses, contact flags, and the observed/inferred flag. **Over time (added 7 Dec, the user's requirement):** contact segments per hand with the touched object and grasp and release events, and action segments per hand in open vocabulary (verb, object, one sentence). Spec rows L.1 and L.2.

## The pipeline

```
video
  │
  0b. Masks ──────── hands and held objects, no camera pose needed, before SLAM (Proposed)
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

## Diagrams: data flow and loops

Two diagrams, because one with every loop drawn across the stages could not be read. **A** is what happens inside one clip. **B** treats the whole pipeline as one box and shows the loops around it: eval, tuning, robustness and capture.

Line styles in both: solid = data flowing forward within a clip. Thick = stage 8 feeding back into stage 6 within a clip. Dotted = a loop that runs across clips or across changes (picking candidates, tuning, retraining, re-recording).

### A. Inside one clip

```mermaid
flowchart TD
    VID["Egocentric video<br/>one camera, no depth"]

    subgraph GPU["Stages 0b to 4 · NVIDIA (Proposed)"]
        M0["0b · Masks (Proposed)<br/>hands + held objects,<br/>no camera pose needed"]
        S1["1 · Camera<br/>intrinsics, path, metric depth,<br/>gravity, floor"]
        S2["2 · Hands<br/>MANO, 2D keypoints, confidence,<br/>observed / inferred flag"]
        S3["3 · Body<br/>from head path + wrists;<br/>elbows from 2D"]
        S4["4 · Objects<br/>mask, mesh, 6D pose,<br/>support surfaces"]
    end

    subgraph MAC["Stages 5 to 7 · Mac (Proposed)"]
        S5["5 · Motion prior<br/>fills hidden frames,<br/>contact labels"]
        S6["6 · Global solve<br/>whole clip, all terms at once"]
        S7["7 · Retarget + scene build<br/>MuJoCo human with fingers"]
    end

    S8["8 · Physics tracking<br/>per-clip policy or traj-opt<br/>RL training on NVIDIA"]

    QF["Per-clip report<br/>quality flags, which stage failed"]
    OV6["Overlay from stage 6"]
    OV8["Overlay from stage 8<br/>rollout projected into camera"]
    OUT1(["Output 1 · Overlay video<br/>eval picks which version"])
    OUT2(["Output 2 · 100-human MuJoCo scene"])
    OUT3(["Output 3 · Data per frame"])

    VID --> M0
    M0 -->|"mask out moving pixels"| S1
    M0 -->|"hand boxes"| S2
    M0 -->|"object mask tracks"| S4
    S1 -->|camera| S2
    S1 -->|"head path, gravity, scale"| S3
    S2 -->|wrists| S3
    S1 -->|depth| S4
    S4 -.->|"Proposed: camera-compensated<br/>object motion, re-run SLAM"| M0
    S2 -->|"observations with gaps"| S5
    S4 -->|"object trajectories"| S5
    S5 -->|"prior trajectory"| S6
    S3 -->|"body, wrists"| S6
    S4 -->|"object poses"| S6
    S2 -->|"keypoints, confidence"| S6
    S6 --> S7
    S4 -->|"meshes, surfaces"| S7
    S7 -->|"scene + reference"| S8
    S8 ==>|"physically valid rollout<br/>fed back as a term"| S6

    S1 -.->|"3 scale estimates disagree"| QF
    S8 -.->|"tracking failed"| QF
    S6 --> OV6 --> OUT1
    S8 --> OV8 --> OUT1
    S6 --> OUT3
    S8 --> OUT2

    classDef gpu fill:#fde2c8,stroke:#c2410c,color:#1f1f1f
    classDef mac fill:#d6e9ff,stroke:#1d4ed8,color:#1f1f1f
    classDef phys fill:#e9d8fd,stroke:#6d28d9,color:#1f1f1f
    classDef out fill:#ffffff,stroke:#111111,stroke-width:2px,color:#1f1f1f
    classDef misc fill:#f1f1f1,stroke:#666666,color:#1f1f1f
    class M0,S1,S2,S3,S4 gpu
    class S5,S6,S7 mac
    class S8 phys
    class OUT1,OUT2,OUT3 out
    class VID,QF,OV6,OV8 misc
```

Loops inside one clip:

- **8 → 6.** Where the physics rollout succeeds, it is a physically valid version of the motion. It goes back into the global solve as a term.
- **Two overlays.** One comes from stage 6, the other from the stage 8 rollout projected back into the camera. The eval picks which is posted.
- **4 → 0b (Proposed).** Once the camera is known, object motion can be separated from camera motion, so the handled objects are found more reliably. Better masks, then run SLAM again.
- **Quality flags.** Stage 1's three scale estimates (metric depth, hand size, camera height) are compared per clip. If they disagree, the clip gets a flag. Stage 8 failures are flagged too. Diagram B uses the flags.

### B. Around the pipeline: eval, tuning, robustness

```mermaid
flowchart TD
    CLIPS["Clips<br/>benchmarks: ARCTIC, OakInk2, DexYCB, body set; HOT3D later<br/>own: the 100 head-mounted recordings"]
    PIPE["Pipeline, stages 0b to 8<br/>one named config =<br/>one candidate per stage + weights"]
    OUTS(["Outputs 1 to 3"])

    subgraph EVAL["E · Eval"]
        MET["Per-stage metrics<br/>1 camera trajectory error<br/>2 joint error after alignment<br/>3 elbow and wrist error<br/>4 object pose error<br/>5 occluded-frame error<br/>6 jitter, penetration, contact<br/>8 tracking success in sim"]
        TAB[("Results table<br/>one row per change")]
        MET --> TAB
    end

    CAND["Candidates per stage<br/>behind one interface"]
    USER["User: bad rows + by eye"]

    subgraph ROB["R · Robustness"]
        SYN["Synthetic MANO renders<br/>gloves, blur, low light, steam"]
        UNL["Unlabelled footage"]
        PL["Pseudo-labels"]
        HARD["Hand-labelled hard set"]
        FT["Fine-tuned stage 2"]
        UNL -->|"full pipeline,<br/>keep if quality flags pass"| PL
        SYN --> FT
        PL --> FT
        HARD -->|checks| FT
    end

    CLIPS --> PIPE
    PIPE -->|"every stage's output"| MET
    PIPE --> OUTS

    TAB -.->|"loop 1: pick by<br/>final pipeline error"| CAND
    CAND -.->|"swapped in"| PIPE
    TAB -.->|"loop 2"| USER
    USER -.->|"tune weights,<br/>thresholds, sim"| PIPE
    TAB -.->|"loop 3: gate, only if<br/>stage 2 is the weak spot"| ROB
    FT -.->|"new stage 2 candidate"| CAND
    PIPE -.->|"loop 4: report on first easy clips,<br/>fix recording rules"| CLIPS
    TAB -.->|"which overlay is posted"| OUTS

    classDef evalc fill:#d9f2dd,stroke:#15803d,color:#1f1f1f
    classDef robc fill:#fef3c7,stroke:#b45309,color:#1f1f1f
    classDef pipe fill:#d6e9ff,stroke:#1d4ed8,stroke-width:2px,color:#1f1f1f
    classDef out fill:#ffffff,stroke:#111111,stroke-width:2px,color:#1f1f1f
    classDef misc fill:#f1f1f1,stroke:#666666,color:#1f1f1f
    class MET,TAB,CAND,USER evalc
    class SYN,UNL,PL,FT,HARD robc
    class PIPE pipe
    class OUTS out
    class CLIPS misc
```

- **Loop 1, picking candidates.** Every stage has candidates behind one interface. A named config (one candidate per stage, plus weights) runs on a named split and adds a row to the results table. The pick is made on final pipeline error, not on each paper's own tables.
- **Loop 2, tuning.** The user reads the bad rows and checks the output by eye. They tune the global-solve weights, contact thresholds, the observed/inferred confidence cutoff, prior strength, sim parameters and which clips to retry (U14 to U19 in the project doc).
- **Loop 3, robustness.** This loop is gated. It starts only after stages 1 to 6 are scored and the table shows stage 2 is the weak spot. It has two feeds:
  - Synthetic renders (gloves, blur, low light, steam).
  - Pseudo-labels: the full pipeline runs on unlabelled footage, and only clips that pass the quality flags are kept.
  
  The fine-tuned stage 2 model is checked on a small hand-labelled hard set, because no public benchmark has gloves or steam. Then it goes back into the pool as another stage 2 candidate. It does not replace the old model unless loop 1 picks it.
- **Loop 4, capture.** Record a few easy clips first and run them through. Fix the recording rules from the per-clip report, then shoot the rest.

### Why masks come before SLAM (Proposed)

Stage 1's risk is that SLAM needs a static background, and egocentric video is mostly hands and held objects near the lens. So hands and held objects have to be masked out **before** SLAM. The numbering made it look as if segmentation came after.

There is no chicken-and-egg problem, because only part of stages 2 and 4 needs the camera:

| Needs the camera | Does not need the camera |
|---|---|
| MANO in a world frame, metric hand depth | 2D hand detection and hand masks, and MANO in the camera frame (HaWoR renders this into its SLAM mask) |
| Object mesh at metric size, 6D pose per frame | 2D mask tracks of the objects touching a hand |

**Proposed:** split the camera-pose-free part out as step 0b. It runs first and feeds SLAM, stage 2's hand tracking and stage 4's mask tracks. Candidates for 0b need the same eval as every other stage. For hands, the stage 2 candidates' own detectors are one option. For objects, a video segmenter such as SAM 2 prompted from the hand boxes is another. The test is task I6: camera error with masking must not be worse than without it.

What each stage 1 candidate already does about moving pixels. Checked 30 Nov 2026. A subagent read these through a fetch tool that summarizes pages, so the quotes are as it relayed them, not read raw.

| Candidate | What it does about moving pixels | Takes our masks? | Source |
|---|---|---|---|
| DROID-SLAM (plain) | Nothing found. The README never mentions dynamic objects or masks | Not in the README demo | README **[src]**. Paper not read |
| HaWoR's SLAM | **Already masks hands.** It runs hand estimation first, renders the MANO meshes into per-frame masks, then runs a masked fork of DROID-SLAM with `masks=` | Yes, hands only. Held objects are **not** masked | `hawor_video.py`, `hawor_slam.py`, README **[src]**. How the fork uses the masks was not read |
| MegaSaM | A learned per-pixel motion probability map, multiplied into the flow confidence in bundle adjustment. Needs no masks | Not part of the method. Code not checked | Paper Sec. 3.2.1 **[src]** |
| ViPE | Segments user-named classes (GroundingDINO, then SAM, then XMem) and down-weights them in bundle adjustment. The flow weights also carry a motion probability | Not confirmed. Its own segmenter can be prompted with classes such as "hand" | Paper Sec. 3.2.4 **[src]** |
| VGGT | Nothing about dynamic scenes found. The README describes masking unwanted pixels by setting them to 0 or 1, but which function that applies to is not confirmed | Partly, scope not confirmed | README **[src]**. Paper not read |

So HaWoR already does a hands-only version of 0b. It can, because its hand network works in camera space, so hands don't need the SLAM camera. MegaSaM and ViPE handle moving pixels in their own ways. Plain DROID-SLAM and VGGT appear to do nothing. Held objects are the gap: none of the confirmed methods masks the object in the hand unless it is named as a class in ViPE. Task I6 runs each candidate with and without 0b's masks and decides.

## The stages

| # | Stage | What it does | Candidates (eval picks) | State |
|---|---|---|---|---|
| 0b | Masks (Proposed) | Hand and held-object masks before SLAM, from anything that needs no camera pose | A camera-frame hand model (HaWoR renders its MANO fit this way), SAM 2 or 3 prompted from hand boxes | Not built. Scored by I6: camera error with masks vs without |
| 1 | Camera | Camera intrinsics and path, dense metric depth, gravity direction, floor plane | HaWoR's SLAM (DROID-SLAM + Metric3D), MegaSaM, ViPE, VGGT | HaWoR's checked released. Others from memory, not re-checked |
| 2 | Hands | Detect and track left/right, regress MANO per frame, 2D keypoints with confidence | HaWoR, MINT, EgoHandWorld, ACE-Ego-Hand. ViDiHand2 not yet read | HaWoR, MINT and ACE-Ego-Hand have code and weights. ACE is camera-space only, pinhole only (undistort fisheye first) and already smooths and fills hidden frames itself. DewHand has no code found |
| 3 | Body | Full-body pose from the head trajectory and wrists. Elbows also taken from 2D detection when in frame | EgoAllo, OmniEgoCap, ReViV. UniEgoMotion not yet checked. RESELF when code is out | EgoAllo, OmniEgoCap and ReViV have code and weights. OmniEgoCap takes head path + wrists like EgoAllo and was tested on GoPro. ReViV takes RGB only but outputs a skeleton, not SMPL. RESELF has no code yet |
| 4 | Objects | Segment and track each handled object, build its mesh, estimate 6D pose per frame, find table and floor | SAM 2 or 3, SAM 3D Objects, FoundationPose | SAM 3D Objects checked released (gated). FoundationPose run alone with true meshes and masks (2 Dec 2026): good with true depth, not usable with estimated depth; with real sensor depth (DexYCB, 3 Dec 2026) good for objects at rest and poor for the object in the hand; see the project doc, stage 4. SAM 2 not run. Chain not tested together |
| 5 | Motion prior | Generative model of hand-object motion, guided by the observations, fills occluded spans | HaWoR's infiller, WHOLE, ACE-Ego-Hand's built-in fill, or one trained here | WHOLE code is "coming soon". Likely has to be trained |
| 6 | Global solve | Optimizes the whole clip: 2D reprojection, depth, smoothness, joint limits, bone lengths, penetration, contact, hand wrist = body wrist | To write | Nothing off the shelf |
| 7 | Retarget | Maps body + hands onto a MuJoCo human model with fingers. Builds the scene from stage 4 | `stage7_scene.py` (Proposed, built 7 Dec): MANO hands as skinned ball-joint trees, an SMPL-X human fitted to the clip's bone lengths and IK'd onto them, objects from `stage7_objects.py` (box or mesh from points). SMPLSim's generator and ProtoMotions' SMPL-X humanoid stay candidates for when stage 3 hands over parameters | Run on 3 OakInk2 clips: playback hand joints 0.0 mm from the clip, tips under 7 mm, human wrist to hand 0.0 mm median. SMPLSim checked: builds SMPL/SMPL-H/SMPL-X humanoids for MuJoCo ≥ 3; finger joints frozen by default (`freeze_hand`); not run |
| 8 | Physics | RL policy drives the simulated human to follow the reference and move the objects | Omnigrasp / PHC-X (Isaac Gym), ProtoMotions (Isaac Lab, Newton or MuJoCo), mjlab (MuJoCo Warp), MJX, MuJoCo MPC, Genesis | **No pretrained tracker with fingers found for MuJoCo.** Has to be trained or ported. Only Omnigrasp/PHC and ProtoMotions-on-Isaac-Lab need Isaac. MuJoCo MPC runs on a Mac; RL training needs an NVIDIA GPU (see the project doc, stage 8 platforms) |
| R | Robustness | Synthetic MANO renders (gloves, blur, low light, steam) plus pseudo-labels from the slow pipeline, to fine-tune stage 2 | To write | Only after the rest works |
| E | Eval | ARCTIC, OakInk2, DexYCB; HOT3D later. Joint error, world error, occluded-frame error, jitter, penetration, sim tracking success | Dataset toolkits | Sign-ups needed |

## Where each stage runs

Checked from repo docs on 29 Nov 2026. Nothing has been run. Details are in the project doc's platform tables at the end of stages 4 and 8.

- **No stage needs Isaac Sim, and none needs Isaac Lab.** Only stage 8 route 2 (Omnigrasp/PHC) needs Isaac Gym.
- **Stages 1 to 4 need an NVIDIA GPU** for almost every candidate, because they compile CUDA kernels at install or need large VRAM.
  - DROID-SLAM, MegaSaM, ViPE, HaWoR, MINT and FoundationPose need NVIDIA.
  - SAM 3D Objects needs 32 GB of VRAM.
  - Mac-capable pieces: SAM 2, RTMW, and VGGT and Metric3D after small edits.
- **Stages 5 to 7 and stage 8's trajectory optimization can run on a Mac.** Training (the stage 5 prior, stage 8 RL) needs NVIDIA.
- **Proposed:** run stages 1 to 4 on a rented NVIDIA machine with 32 GB or more, once per clip. Save the outputs, then work on the Mac.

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
