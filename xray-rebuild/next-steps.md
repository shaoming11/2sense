# Next steps: hidden hands (Proposed)

Written 7 Dec 2026 from a discussion with the user. Nothing here is built. Everything is **Proposed** until agreed. Numbers are tagged **[bench]** (measured) or **[est]** (estimated).

## Where we are

- **Today's motion model** (stage 5.6, `pipeline/prior_model.py`, `prior_fill.py`) fills frames where a hand isn't seen. It's a diffusion model over 96-frame windows at 10 fps. Its inputs:
  - the camera's motion and which way is up;
  - up to two object centres;
  - one "observed" flag per hand per frame, and that hand's joints when it is observed.
- **It sees no pixels.** Under a towel or inside a bag it knows only where the hand was before and after, how the head moved, and where objects were.
- **Visibility is all or nothing per hand.** Two fingertips poking out of a towel are never used as a constraint. Either the hand estimator outputs a whole hand from them (the frame counts as observed, and the model leaves it alone), or the model fills the whole hand and ignores them.
- **How good it is** [bench]: on 8 OakInk2 clips, filled hand frames went from a median 395 mm off (hold still) to 153 mm; 83 mm on held-out validation sequences. Both are in-domain, so expect worse on the user's own footage.
- **Occlusion on OakInk2 is mild.** Only 1 of 24 pilot sequences has a hand at least half hidden while in the picture (`analysis/hidden_in_view.py`).
- **HOI4D:** the videos and hand poses are downloaded. The annotations (hand masks) are not: OneDrive cut the download off twice, and Chrome blocks every file the OneDrive page creates. See the project doc, "HOI4D for occlusion".

## Step 1: per-joint visibility and 2D fingertips (no images)

**Why:** fixes the "two fingers poking out" case cheaply.

**What:**
- Replace the per-hand observed flag with a per-joint flag (21 per hand).
- Train with random joint dropout, so the model learns to complete a hand from the parts it is given.
- At fill time, pull the visible joints toward their 2D keypoints (MediaPipe, already computed). A 2D point fixes the line from the camera the joint must lie on, not its depth. Apply it as a soft guidance term during sampling.

**Cost [est]:** a few days to build; training like today's model (about an hour per run on one A100).

## Step 2: a motion model that sees the image

**Why:** the hidden hand's effects are visible even when the hand isn't: a bulge under a towel, a bag deforming, the forearm and sleeve. Markov's only hint about X-Ray points the same way: "X-Ray uses the dynamics of the environment to continue tracking."

**What:**
- **Pixels in:** a frozen pretrained image encoder (DINOv2-style) per frame, on a crop around the hand's last known position. Features are precomputed once.
- **Model:** today's diffusion model over windows, with each frame's step also attending to that frame's image features. Keep the camera, up, objects and per-joint visibility inputs from step 1.
- **Output:** both hands for the whole window, using frames before and after any gap.

**Data, the real bottleneck.** The model can only learn "bulge → hand" from examples where the true hidden hand is known.

| Source | What it gives | Limit |
|---|---|---|
| OakInk2, ARCTIC, HOI4D, HOT3D | Real video, true hands, some occlusion (fingers behind objects; drawers and cabinets in HOI4D) | Few fully hidden hands; no cloth or bags |
| Synthetic occlusion on those | Patches pasted over visible hands; truth is known | A pasted patch doesn't move like real cloth over a hand |
| Rendered scenes | Simulated cloth over posed hands | Rendered-vs-real gap; a lot of work |
| Own capture | Hand under cloth seen from a second camera, or a sensor glove | Equipment and effort, but the only real source for cloth |

First version: public datasets plus synthetic occlusion.

**Cost [est]:**
- Feature extraction for 1,000–2,000 sequences at 10 fps: a few hours on one A100.
- Training: about 3–10 times today's model, a few hours to a day per run, several runs.
- Building: one to two weeks, mostly the data pipeline.

**Expectation:** good on tabletop clips including partial occlusion; on cloth and bags, still plausible guessing until there is training data with hands under cloth.

## Step 3: hidden-grasp rules for containers

**Why:** for "reach into a bag, grab, pull out", the evidence is mostly logical, not visual. A rules layer can use it now, before any new model.

**What (`hidden_grasp.py`):**
1. **Find the event:** the hand goes into a region (the bag's mask) with the forearm still visible at its edge, and an object not seen before comes out in the hand. That gives entry, exit, and an unknown grasp moment.
2. **Pin the ends:** the hand at entry; at exit, the hand and object, and so the grip (the object's pose relative to the hand), held fixed.
3. **Bound the space:** a rough 3D volume for the container, its outline extruded down to the table.
4. **Place the object before the grasp:** on the container's bottom under the opening, flat on its largest face, moving with the container when it is carried.
5. **Solve the path:** the wrist follows the visible forearm line, stays inside the volume, arrives at the object in the exit grip, then moves rigidly with it. The motion model is only a soft guide. The grasp moment is chosen by least strain.
6. **Run it in reverse** for putting an object back.
7. **Tag every frame:** seen, carried while hidden, guessed resting, inferred path. The simulation can then replay guessed stretches as kinematic targets, not physical contacts.

**Cost [est]:** steps 1, 2, 6 and 7 a few days; steps 3 and 5 are the real work.

**What it gives:** a consistent "reach in, grab off the bottom, pull out" with the right grip, not a measured path.

**Open question for the user:** does the simulation need the hand's path inside the container to be right, or only the grasp and the grip?

## How each step is judged

- Held-out sequences, scored separately on hidden-in-view, visible and out-of-view hand frames (`analysis/hands_hidden_vs_seen.py`).
- Compared against today's model, and step 2 against step 1, so the gain from the pixels is measured on its own.
- Each step's bar is written before it runs.
- The user's own clips (orange juice, towel, bag with eraser) are judged by eye; they have no ground truth.

## Related open items

- The user's three clips (`IMG_7757`, `IMG_7761`, `IMG_7764`): run 7 Dec with K from the iPhone metadata (unchecked). Two rules added on the way: unseen hands only where the image could hide them (`free_space.py`), and step 3's pull-out and put-back without the path solve (`hidden_grasp.py`). See the project doc, "The user's own clips under occlusion".
- HOI4D masks: either fix Chrome's download setting for the OneDrive page, or make our own hand masks on the box from the videos already downloaded.
