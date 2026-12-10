# vision-pipeline

**From one head-camera video to 3D hands, objects, contact and action labels, and a replay in MuJoCo.**

A person wears a camera on their head and works with their hands: in the test clips, things like moving a glass tube between a rack and a clamp, or moving a jar and its lid. This pipeline takes that one ordinary colour video, plus the camera's focal length and centre, and gives back, for every frame:

- **both hands in 3D**, every finger joint, in millimetres, including while a hand is hidden behind an object or has left the picture;
- **the objects they handle**: a 3D mesh of each and where it is and how it is turned;
- **who touches what, and when**: contact per hand and object, with grasp and release moments;
- **what is going on**, in words: action segments named in plain words, with start and end;
- **the whole scene replayed in MuJoCo** (a physics simulator) on a human body model. The replay is kinematic: it moves the body to the measured poses and does not simulate forces yet.

No depth sensor and no motion sensor (IMU): colour video only. For the body and the sim it also needs where the camera sits on the head; without that, the run stops after the hands, objects and labels.

It is a personal rebuild of Markov Robotics' X-Ray (27 Nov 2026), and was called `xray-rebuild` until 10 Dec 2026. Some names still carry that: the `xray-rebuild-*.md` docs, the `~/xray` folder on the GPU boxes and the `~/xray-rebuild.env` secrets file on the Mac. It lives in the touchy repo but is separate from the glove hardware.

**Status:** personal research code, not a library. It runs end to end from one command on a rented GPU box. Object pose is the weakest part. Everything is still open to change.

## How it works

The pipeline is a chain of stages. Each stage is a slot, not a fixed tool: it lists candidate tools (published research models), and an evaluation picks between them by how much each one lowers the **final** error on the same test clips, never by a paper's own reported numbers. [pipeline-spec.md](pipeline-spec.md) holds one row per step of each stage, with its current default, the alternatives, the dataset it is tested on, the bar it must meet and its status.

| Stage | What it answers | Current default (and the job it does) |
|---|---|---|
| 1. Camera | Where is the head camera, and which way is down? | HaWoR's SLAM (tracks the camera through the room); gravity and the table plane from tracked points; Metric3D for per-pixel depth |
| 2. Hands | Where is each hand, finger by finger? | Dyn-HaMR (a hand-pose model with a learnt sense of how hands move), MediaPipe 2D keypoints, SAM 2 hand and forearm masks |
| 3. Body | Where are the arms and torso the camera cannot see? | OmniEgoCap, from the head's path and the wrists |
| 4. Objects | What is being handled, its shape and its pose? | Hands23 finds touched objects, SAM 2 follows them, SAM 3D Objects builds a mesh, MegaPose poses it |
| 5. Hidden hands | Where is a hand while nothing of it shows? | A held object carries the hand with it; otherwise a learnt motion prior fills the gap |
| 6. One fit | Make all of the above agree over the whole clip | One optimisation: hands match their keypoints and outlines, keep one size, move smoothly, stay within arm's reach |
| L. Labels | Who touches what; what action is happening | Contact from Hands23 and distances; actions named by a vision-language model (Qwen3-VL) |
| 7. Sim | Replay it on a body | MuJoCo model per clip: a standing human whose arms move within joint limits to the hands; the objects |
| E. Score | How far off is it? | Every stage against ground truth from public datasets (only at test time) |

A few terms used throughout:

- **Egocentric**: filmed from the wearer's own head.
- **MANO / SMPL-X**: standard 3D models of a hand and of a whole body. They are licensed, so this repo does not contain them.
- **Joint error (mm)**: the average distance between each estimated hand joint and the true one, in millimetres. Lower is better.
- **Tags**: numbers are marked **[bench]** (measured here, with the sample size), **[est]** (an estimate) or **[src]** (from a cited source).

Ground truth comes from OakInk2 (24 pilot sequences), ARCTIC and DexYCB. DexYCB is used only to check the metric code against a published number. No step that produces the output reads ground truth; only the scorers do.

## What it does today

- **Runs end to end from one command** on a clip folder: 45 steps, from the camera path to the MuJoCo playback (`pipeline/run_clip.py`).
- **Hands:** Dyn-HaMR with its motion prior, then a repair for hidden hands that follows the forearm. Truly hidden hand-frames: 57 mm (HaWoR) to 40 mm (Dyn-HaMR) to 31 mm (with the repair) **[bench: 3 ARCTIC clips, 8 Dec]**.
- **Whole chain against the old one:** final hand error 123 to 95 mm, median of 8 OakInk2 clips **[bench, 8 Dec; measured before the object steps changed and not redone]**.
- **Left and right:** checked on every clip. The default hands are on the wrong side on 0.8% of seen hand-frames, in short runs where hands cross **[bench: 8 OakInk2 clips, 9 Dec]**. The check reports; it does not fix.
- **Objects:** a mesh from one or several frames (SAM 3D), posed by MegaPose, then matched to its mask over the clip. On the hardest clip tried (five objects, a clear tube, a clamp) the tube ends 84 mm from the truth **[bench: 1 clip, 9 Dec]**. Object pose is the weakest part.
- **Labels over time:** contact with grasp and release; open-vocabulary action segments from a vision-language model. Action boundaries F1@0.25 0.69 (16 clips) and 0.76 (8 held out) **[bench, 8 Dec]**.
- **Sim:** kinematic playback in MuJoCo. The body stands in one fixed pose; only the arms move, inside joint limits and outside boxes around the body. The cost is reach: the arm stops over 50 mm short of the hand on about an eighth of frames **[bench: 1 clip, 9 Dec]**.

**Not built:** physics in the sim (stage 8), deformable objects in the sim, camera intrinsics from the video (they must be given), acting on a left/right dispute.

## Read more

- **The story with pictures:** the writeup, [writeup/](writeup/) (a one-page Next.js site).
- **Why each choice was made:** [decisions.md](decisions.md), every decision with the measurement behind it.
- **What was tried, dated, dead ends included:** [../docs/notebook.md](../docs/notebook.md).
- **Where things stand right now and what is next:** [../docs/HANDOFF.md](../docs/HANDOFF.md).

## Run it

Everything heavy runs on a rented GPU box with the layout under `~/xray` that [box/setup.sh](box/setup.sh) and the folders in [box/components/](box/components/) build (one environment or container per tool; [gpu-workflow.md](gpu-workflow.md)). MANO and SMPL-X are licensed: download them yourself and point the run at them. Nothing in this repo contains them.

A clip is a folder under `~/xray/scratch/` holding `video.mp4` and `inputs.json`:

```json
{
  "K": [fx, fy, cx, cy],
  "mano_dir": "/path/to/mano",
  "cam_to_head": "cam_to_head.npy",
  "hand_betas": "hand_betas_given.npy",
  "object_labels": {"found_2": "deformable"},
  "sim_leave_out": ["found_3"],
  "truth": "/path/to/dataset/sequence"
}
```

Only `K` and `mano_dir` are required. Without `cam_to_head` (a handheld phone) the run stops before the body and the sim. `truth` is read by the last step only.

```bash
. ~/xray/env.sh
python pipeline/run_clip.py ~/xray/scratch/<clip>            # everything
python pipeline/run_clip.py --steps                          # list the steps
python pipeline/run_clip.py <clip> --from mask_fit           # from one step on
python pipeline/run_clip.py <clip> --only sim,overlay --force
```

A step whose outputs exist is skipped unless `--force`. `manifest.json` in the clip folder records, per step: done, blocked (an input is missing), failed or absent (not built), with the command that ran. `--hands hawor` runs the older hand chain; `--mesh-views 1` takes one mesh per object instead of the best of five.

To look at a run: `overlay.mp4` (hands, objects and labels over the video), `mesh_vs_mask.jpg` (each object's mesh against its mask), `scene3d.mp4` (the scene from outside with the camera's path), `sim/playback.mp4` (source, the sim through the head camera, the sim from outside), `left_right.json`, and with `truth` given `eval_chain.txt` and `eval_labels.txt`.

## The steps, in order

Taken from `run_clip.py --steps`. "Row" is the row of [pipeline-spec.md](pipeline-spec.md).

| Step | Row | What it does |
|---|---|---|
| `intrinsics` | 1.2 | Given in `inputs.json`; estimating them is not built |
| `hawor` | 1.1, 2.1 | HaWoR: the camera path (metric, from its SLAM) and a first set of hands and hand boxes |
| `find_objects` | 4.1, 4.2 | Hands23 finds what the hands touch; SAM 2 follows each object through the clip |
| `masks_to_slam` | 0b.3 | SLAM again with hands and objects hidden. Off: measured worse |
| `kp2d` | 2.2 | MediaPipe 2D hand keypoints |
| `dynhamr` | 2.1 | Dyn-HaMR with its motion prior, on HaWoR's camera: the default hands |
| `hand_masks`, `arm_masks` | 0b.1, 2.4 | SAM 2 masks of the hands and of the forearms |
| `hidden_hands` | 2.4 | Where no hand shows: fingers held, the hand kept on the forearm's line and sized to the forearm; no forearm in the picture means the hand is out of it |
| `stage6` | 6.1 to 6.3 | One fit over the whole clip: keypoints, outline, one hand size, smooth in time |
| `gravity`, `support_surfaces` | 1.5 to 1.7, 4.5 | Which way is down and where the table is, from tracked points |
| `metric_depth` | 1.3 | Metric3D depth per frame, rescaled to the camera path's scale |
| `left_right` | 2.5 | Each seen hand's left/right label against three independent sources; reports disputes |
| `classify_objects` | 4.2b | Rigid, hinged or deformable; a towel or a bag gets no mesh |
| `mesh` | 4.3 | SAM 3D Objects mesh per rigid object, from up to five frames |
| `obj_pose`, `objects_in_solve` | 4.4, 6.5 | MegaPose per frame; poses put into the hand solve's world |
| `clean_tracks` | 4.2c | Object tracks cleaned (look-alikes cut, one pixel one object) |
| `mask_fit_first` | 6.6 | First pass: each mesh fitted to its mask over the clip |
| `pick_mesh` | 4.3c | Best of the several meshes by outline overlap. |
| `see_through` | 6.6c | A clear object is followed again from its first sighting and takes its distance from what holds it |
| `shape_match`, `mask_fit` | 6.6 | The mesh turned and cut to match its mask; the final fit |
| `obj_rest_drop`, `obj_glass_hinge` | 6.6e, 6.6f | An object that did not move gets one pose; duplicates and arms dropped; a clear tube pinned in its rack; a hinge found and opened |
| `hand_mask_size` | 6.2b | Each hand moved along its ray until its mesh fills its mask |
| `hands_from_boxes` | 2.1 | Hands the estimator missed, placed from Hands23's boxes |
| `stage5` | 5.1 to 5.4 | A hidden hand that holds an object follows the object |
| `motion_prior` | 5.6 | A learnt motion prior fills what is still missing |
| `hidden_in_containers` | 5.7, 5.8 | Towel and bag rules: an object taken into or out of one stays with the hand. |
| `contact_labels`, `contact_segments` | 5.5, L.1 | Which hand touches which object, per frame, then as segments with grasp and release |
| `action_segments`, `action_cleanup` | L.2 | A vision-language model names what each hand does and when; idle segments dropped |
| `body_inputs`, `body` | 3.1, 3.2 | OmniEgoCap body from the head's path and the wrists |
| `hand_reach`, `wrist_body_tie` | 6.4 | An unseen hand is kept within arm's reach; the body's wrists tied to the hands |
| `left_right_final` | 2.5 | The left/right check again on the final hands |
| `sim` | 7 | MuJoCo scene and kinematic playback: fixed standing body, arms with joint limits, kept out of the body |
| `overlay`, `scene3d` | view | The videos and the mesh-against-mask sheet |
| `score` | E | Only with `truth`: every row against the dataset, and the labels against its labels |

Off by default, measured worse: `masks_to_slam` (`--masked-slam`) and `elbows_2d` (`--image-elbows`). Recorded as decided against, never runs: `unseen_wrists_from_body`.

## Where things are

| Path | What it is |
|---|---|
| [pipeline/](pipeline/) | The runner and every CPU step; `clipdata.py` is the per-clip file format; `eval_*.py` are the scorers; `analysis/` holds one-off measurements and views |
| [box/](box/) | What runs on the GPU box: `setup.sh`, `push.sh`, alerts, `components/<tool>/` (build and run scripts per tool), `datasets/<set>/` (truth made into one format) |
| [pipeline-spec.md](pipeline-spec.md) | Every row: default, candidates, datasets, check, bar, status |
| [writeup/](writeup/) | The writeup site (Next.js, one MDX file, media under `public/media/`) |
| [outputs/](outputs/) | Videos and sheets pulled from the box; not in the repo |
| [research/](research/) | Metric definitions, datasets with hidden hands, bibliography, Markov's thread |
| [gpu-workflow.md](gpu-workflow.md), [run-feasibility.md](run-feasibility.md) | Working on the rented boxes |
| [xray-rebuild-pipeline.md](xray-rebuild-pipeline.md), [xray-rebuild-candidates.md](xray-rebuild-candidates.md) | The early one-page plan and candidate review; the spec has superseded them where they differ |
| [xray-rebuild-project.md](xray-rebuild-project.md), [next-steps.md](next-steps.md), [presentation-notes.md](presentation-notes.md) | Full scope and open questions; what was planned next; notes for presenting it |
| [xray-rebuild-post.md](xray-rebuild-post.md), [xray-rebuild-blog.md](xray-rebuild-blog.md) | Drafts for the thread and the blog post |
| [decisions.md](decisions.md) | The decision log: what was chosen, when, and the measurement behind it |

Truth is used only by the scorers and by `score`; no step the output depends on reads it. Datasets: OakInk2 (24 pilot sequences), ARCTIC, DexYCB (to check the metric code against a published number only).
