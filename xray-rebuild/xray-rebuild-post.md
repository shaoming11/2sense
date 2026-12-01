# X-Ray rebuild: the X post

Status: **Proposed draft.** Nothing is posted. Every number is a placeholder until the eval produces it.

## Rules for the post

- It is a rebuild, and it says so. "X-Ray" is Markov Robotics' name; the post credits them and links their thread.
- No accuracy claim without a measured number from the eval behind it. No "mm accurate", no "rivals stereo", no "never fails" unless the numbers support the exact wording.
- Inferred joints are drawn differently from observed joints in every clip. That is what makes the occlusion claim checkable by eye.
- At least one clip shows a failure.
- All footage in the post is self-recorded (decided 29 Nov 2026). Benchmark datasets are used for the numbers only; none of their video appears in the clips.
- MANO and SMPL-X are research-licensed. Say non-commercial. Do not ship their model files in the repo.

## Name

Open. Options: keep it descriptive ("an open rebuild of X-Ray"), or give it its own name. **Proposed:** descriptive for the post, own name only for the repo.

## Thread

Five posts, same shape as Markov's thread so the comparison is direct.

### Post 1: the result

> Markov Robotics showed X-Ray on 27 Nov: 3D hand pose from any egocentric video, through full occlusion. I rebuilt it from open research code.
>
> One head-mounted camera in. Hands and forearms out, on every frame, plus 100 simulated humans redoing the tasks in MuJoCo.
>
> [link to their thread]

**Clip 1 (hero), about 30 to 40 s.**

| Time | Shot |
|---|---|
| 0 to 8 s | One ego clip, full frame, with the overlay. Hand goes behind an object; joints stay on and change to the inferred style |
| 8 to 16 s | Split screen. Left: the same ego clip. Right: one MuJoCo human doing the same task, same timing |
| 16 to 30 s | Camera pulls back in the MuJoCo scene to show all 100 humans, each doing a different task |
| 30 to 40 s | Grid of 6 to 9 ego clips with overlays, each paired with its simulated human |

### Post 2: occlusion

> When a hand goes behind an object, the camera has nothing. The object still moves, and something has to be moving it. The tracker uses that.
>
> Solid joints are seen. Hollow joints are inferred.

**Clip 2, about 40 s.** Three or four contact-heavy sequences (reaching into a box, carrying something large, hands under a cloth). Each plays twice: once as the baseline per-frame tracker, which drops out, and once as the full pipeline. A small bar at the bottom shows what fraction of the frames are inferred.

### Post 3: hard conditions

> Gloves, tools, low light, motion blur, steam.

**Clip 3, about 30 s.** One short sequence per condition, labelled. Only include conditions that work. If gloves do not work yet, the post says "no gloves yet" and does not show them.

### Post 4: jitter, with numbers

> The whole clip is solved at once, so there is no frame-to-frame jitter. On [dataset]: [X] mm joint error after alignment, [Y] mm in world space, [Z] mm on hidden frames. Baseline: [numbers].

**Clip 4, about 20 s.** Fast motion and overlapping hands. Under the video, a live plot of one fingertip's position over time: baseline (noisy) against the pipeline (smooth).

**Image:** one table of eval numbers, baseline against the pipeline, with the dataset and metric names spelled out.

### Post 5: how it works and where it breaks

> How it works: camera and metric depth, per-frame hand estimates, body from head motion, object tracking, a motion prior for the gaps, one global solve, then a physics policy in MuJoCo that has to actually move the objects.
>
> Where it breaks: [the real failure cases].
>
> Built on [credits]. Non-commercial. Code: [repo link]

**Image or clip 5.** The pipeline diagram, followed by 10 s of the worst failures.

## Overlay look

| Element | Drawn as |
|---|---|
| Finger joints, observed | Filled dot, one colour per finger |
| Finger joints, inferred | Hollow dot, same colour |
| Bones | Lines between joints, dashed when inferred |
| Forearm | One line from elbow to wrist per arm, with a dot at the elbow |
| Left and right | Distinguishable at a glance (warm colours and cool colours) |
| Corner label | Frame number and "inferred" when any joint on screen is inferred |

## MuJoCo scene look

Reference: Markov's video 1, about 3 to 12 s (described in section 1 of the project doc). **Proposed** look, matching it:

- Start on one clip as a flat panel, lift the hands out into 3D, grow the body from them, then pull back.
- 100 humans on one shared floor, in jittered rows, each facing its own way, each with its source clip as a panel at its head-camera pose.
- Grey untextured bodies with articulated fingers, all playing their own clips at the same time.
- Unlike the reference, each human has its clip's table or counter and its objects, and is driven by physics (decided 30 Nov 2026, project doc question 9). This is the part that goes beyond Markov's demo, so the camera move should show it close up.
- If any humans are physics-driven, the post says how many.

## Before posting

- [ ] Eval numbers filled in and reproducible from the repo
- [ ] Every clip checked frame by frame for the observed/inferred styling
- [ ] Every clip is self-recorded, with no other people identifiable in frame
- [ ] Credits list complete (every model and dataset used)
- [ ] Failure clip included
- [ ] Count of physics-driven against playback humans stated
