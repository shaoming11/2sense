# X-Ray rebuild: presentation notes

One egocentric video from one head camera (colour only: no depth sensor, no IMU) → 3D hands, objects and scene through the whole clip → replayed in MuJoCo.

Numbers are from the repo's own runs on OakInk2 clips (scored against the dataset's ground truth). Most are from one clip or a small sweep. Say which when you quote them.

---

## 1. World frame: camera path, gravity, surfaces

**Goal:** know where the camera is on every frame, which way is down, and where the table is. Everything after this is placed in that frame.

| Step | Model / method | How it works |
|---|---|---|
| Camera path | **DROID-SLAM** (the copy bundled inside HaWoR) | Tracks dense optical flow between frames and jointly solves for every camera pose and per-pixel depth (bundle adjustment). Output: camera position and rotation per frame. |
| Metric scale | **Metric3D** (inside HaWoR) | SLAM from one camera only knows shape, not size. Metric3D predicts depth in metres from a single image; HaWoR uses it to set the SLAM path's scale. |
| Gravity | **Plane fit on feature tracks** (`gravity_tracks.py`) | Track corner points with KLT optical flow (points on hands dropped), triangulate them using the camera path, RANSAC a plane through them. On a tabletop clip that plane is the table, and its normal is "up". |
| Surfaces | **Same plane** (`support_surfaces.py`) | The table is the support surface objects rest on. |

**Why geometry and not a depth model for gravity:** a single-image depth map tilts flat surfaces by a few degrees; triangulation only uses the camera motion and how points move.

**Results [bench]:**
- Camera path: 2 to 57 mm error (median 12) on 23 OakInk2 clips; scale within ±20% on 18 of 23.
- Gravity: within 3° on 14 of 23 OakInk2 clips. 0.9° on the main demo clip.
- Tried and dropped: ViPE, VGGT (no metric scale), GeoCalib for gravity (80° off), masking hands out of SLAM (broke gravity).

---

## 2. Hands

**Goal:** a full 3D hand mesh (MANO) for each hand on every frame, at the right size, the right distance, and without shake.

**Pipeline:**

1. **Detect + 3D hand per frame: HaWoR.** A transformer that takes the hand crops and outputs MANO parameters directly (wrist pose, 15 finger joint rotations, hand shape). Since its output is already MANO, we don't fit MANO from scratch. HaWoR uses the camera path from step 1 to place hands in the world.
2. **Hands HaWoR misses: Hands23 boxes** (`hands_from_boxes.py`). A second hand detector. Where it sees a hand HaWoR dropped, the hand is placed along the ray through the box, at the distance from the nearest frames that had one. Wrists over 0.9 m from the camera are thrown out (out of arm's reach).
3. **2D keypoints: MediaPipe Hands.** 21 joints per hand in pixels, from an independent model. Its job is to correct HaWoR: fitting a model to its own output can't fix it.
4. **Global solve** (`stage6_hands.py`): MANO is fitted over the **whole clip at once**, pulled by:
   - **2D term:** projected joints land on the MediaPipe keypoints.
   - **Outline term:** the drawn hand mesh fills the hand's **SAM 2** mask and stays inside it. This is what sees the hand's size on screen, so it sets the distance.
   - **Anchor:** stay near HaWoR (holds the depth along the ray and the hidden fingers).
   - **Smoothness:** low joint acceleration in world space.
   - **One hand shape per clip:** the hand can't change size between frames.
5. **Distance from size** (`--footprint_depth`): the hand is slid along its camera ray until its projected size matches the 2D keypoints' spread. Seen-hand error 74 → 46 mm on 8 clips.
6. **Size to the mask** (`hand_mask_size.py`, Proposed, not in the main runner yet): scale + shift each hand so its outline matches its SAM 2 mask (cut at the wrist), smoothed over time. Mask/mesh size goes from 0.91–1.18 to 0.96–1.03; 91 → 67 mm on 14 clips.
7. **Hands out of view: a learned motion prior** (`prior_model.py`). A small diffusion model we trained on OakInk2 + ARCTIC motion capture. It fills the gap between the last and next seen frame, conditioned on the head path and object paths. Out-of-view error 395 → 153 mm on 8 clips.

**Anti-jitter mechanism:** the smoothness term + one shape per clip, in the joint solve over the full clip (not frame by frame). **Jitter score 16.9 → 1.2** on 23 OakInk2 clips, with the fastest frames not made worse.

**Masks:** SAM 2.1 large (video predictor), prompted with one box per hand. *(Not SAM 3: access to SAM 3 was requested and still pending. SAM 3**D** Objects is used, for object meshes, in section 3.)*

**End result [bench]:** mean joint error 124 mm median over 16 clips no fix was tuned on (47 to 170). The biggest remaining parts: seen hands placed too far along the ray, and hands out of view.

---

## 3. Objects

**Goal:** for each object the hands touch: a mesh, and its 6D pose (position + rotation) on every frame, including frames where it's hidden.

**The idea:** you have masks of everything across the video. Identify which ones are objects, build each one's shape, and place it on every frame. When it's hidden, you know which object it is and where it should be from the frames before and after, and from what it's attached to.

| Step | Model / script | How it works |
|---|---|---|
| Which objects are handled | **Hands23** | Per hand: contact state ("holding an object") and a box + mask of the touched object. |
| Masks through the video | **SAM 2.1** video predictor (`discover_objects.py`) | Hands23's object mask is the prompt; SAM 2 carries it **forwards and backwards** through the whole clip. Each new unexplained detection starts a new object. Tracks bigger than 8% of the image are surfaces (table, mat), not objects. |
| Clean the tracks | `clean_tracks.py`, `obj_drop_arms.py` | Drops a track seeded on two objects, cuts a look-alike that was there before the object arrived, drops tracks that are really a sleeve/forearm, drops duplicates. |
| Shape | **SAM 3D Objects** | Single image + mask (+ our depth as a point map) → full 3D mesh, including the back you can't see. Made from one clean, hand-free frame. |
| Starting pose | **MegaPose** | Render-and-compare: renders the mesh at many poses, picks the one that matches the image. Used **once**, to start each object. |
| Pose every frame | **Point tracker** (`obj_track.py`) | Corner points inside the object's mask are pinned to the mesh. They're followed with KLT optical flow **forwards to the end and backwards to the start**; each frame's pose is the one that puts those mesh points on their pixels. Fresh guesses every frame shake; following points doesn't (image step 11.7 → 5.6 px). |
| Fit to the mask | `object_mask_fit.py` | One solve per object over the whole clip: size and path fit its SAM 2 mask, ignoring pixels under a hand. |
| Still objects | `obj_rest_pose.py` | An object that never moves gets one pose. |
| Hinged objects | `obj_hinge.py` | Finds the hinge in the mesh (e.g. clamp jaws) and reads an opening angle from the mask per frame. |
| Glass objects | `obj_see_through.py` | See below. |

**The occlusion logic (the test tube example):**
- **Find it from its first sighting.** SAM 2 is re-seeded on the tube where it first appears, standing in the rack, and carried forward. Seeded on a held frame it never finds the tube in the rack. *(Seed is what matters: rack frames with a mask 7% → 100% at the start.)*
- **Attached to the rack:** while it's in the rack, the tube is pinned **upright in a rack slot**, from the rack's own mesh frame. The slot is where the ray through the tube's mask hits the rack's middle plane; start and end of the clip agree on the same slot from separate frames. It holds there until it's seen leaving, and again from its return.
- **Attached to the hand:** while carried, the tube's distance comes from the **hand holding it** (the 5 nearest hand joints), not the depth map. Glass gives no depth; the hand holding it does (1.13 of true distance vs 2.22 from depth).
- **Shape stays the same:** the mesh is held at its own size; only its pose moves.

**Results [bench: the clip it was built on]:** tube has a pose on 1,029 of 1,031 frames (was 568); centre error 367 → 93 mm. All objects on that clip: 238 → 185 mm.

---

## 4. Retarget to MuJoCo *(planned, not built yet)*

**Goal:** put everything in one simulated scene.

- **Frame:** from the camera path + gravity (section 1), every hand, object and surface is moved from camera coordinates into one gravity-aligned world frame. Static objects get one fixed pose; moving objects and hands get 3D trajectories.
- **Objects:** the **SAM 3D meshes** (not raw point clouds), at their estimated poses; split into convex pieces for collision, with mass.
- **Surfaces:** the table plane from section 1.
- **Human + hands:** MANO hand pose → **SMPL-X** body model → **MJCF** (MuJoCo's model format, not URDF) using **SMPLSim's** generator with finger joints turned on (`freeze_hand=False`). ~159 DoF per human.
- **Check:** kinematic playback first: the MuJoCo fingertips must land on the stage 6 fingertips, and no object starts inside another.
- **Later (stage 8):** a physics tracker that drives the simulated hand to follow the reference and actually move the objects. No pretrained one exists for a fingered human in MuJoCo; this is the largest open piece.

---

## 5. Improvements I tried

### a) The glass isn't visible → boost contrast before the pipeline

**Tried:** `enhance_contrast.py` (CLAHE on lightness), mild and strong settings; overlay always drawn on the original video.

**Result: tested per stage and end to end, and not used.**
- SAM 2 with mild boost: more tube frames at the start (40 → 100%) but fewer at the end (99 → 88%). Strong boost worse everywhere.
- Metric3D on the boosted frames: worse, never better (still reads through the glass).
- End to end: tube centre error **135 mm boosted vs 93 mm original**; half the poses lost while the clamp holds the tube.
- What actually fixed the masks was **where SAM 2 is seeded** (the tube's first sighting in the rack), not contrast.

**Lesson:** a fix that helps one stage's own score can hurt the end result. Test end to end.

### b) The tube's first and last positions (in the rack) were wrong: drawn far too small

**Why:** in the rack the tube's mask is a thin sliver, so the fit pushed the whole tube 1.8 to 3.1× too far away to shrink it into the sliver. And the depth model reads through glass (1.87× too far on the held tube).

**Fix:** don't trust the depth map on glass. Pin it to the thing it's attached to (rack slot, upright; holding hand while carried) and keep the mesh at its own size.

| Frames | Before | After |
|---|---|---|
| Start, in rack: pose on | 8 of 151 | 151 of 151 |
| Start, in rack: offset from rack vs truth | 338 mm | 79 mm |
| Carried: centre error | 359 mm | 61 mm |
| End, in rack: centre error | 1,171 mm | 181 mm |

**Still wrong:**
- In the rack it sits about **a third of its length too low** (stood on the lowest points of the rack mesh; the real tube rests on the base board).
- The rack itself is placed 1.36× too far, and the tube with it.
- Carried, the tube draws **2.17× too wide**. Diagnosed: the mesh is the wrong shape (37 mm wide vs 16 true), because SAM 3D was given a mask of only the bottom quarter of the tube at a depth read 2.19× too far through the glass. Fix idea: take the width from the mask on carried frames at the hand's distance (about 3% accurate).

---

## If asked

- **Why no depth sensor?** The rig is colour only by choice. On DexYCB with a real depth sensor, object error is 9 mm vs 98 mm with Metric3D; that's the price.
- **How do you know it's right?** Every step is scored against OakInk2 / ARCTIC ground truth; the metric code reproduces HaWoR's published DexYCB number to 0.06 mm.
- **Weakest parts today:** finding which objects are handled (Hands23 found 1 of 3 on the first clip), object pose (≈150 mm median), seen hands sitting 5 to 20% too far.
- **Principle:** when something can't be measured directly, measure what it's attached to (glass → the hand and the rack).
