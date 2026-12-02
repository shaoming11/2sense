# X-Ray rebuild

Monocular egocentric video to 3D hands and body, through occlusion, replayed in MuJoCo. It's a personal rebuild of Markov Robotics' X-Ray (27 Nov 2026). Two hand candidates (HaWoR, MINT) have been run and scored against ground truth on a small OakInk2 sample, and the metric code reproduces HaWoR's published DexYCB row to within 0.06 mm (xray-rebuild-project.md, Stage E; gpu-workflow.md, sections 10 and 11). Stages 3 to 8 have not been run.

**Rule:** no tool is chosen for any stage. Each stage lists candidates, and the eval picks.

| File | What it is |
|---|---|
| [xray-rebuild-pipeline.md](xray-rebuild-pipeline.md) | The pipeline on one page: stages, candidates, which stage backs which claim |
| [xray-rebuild-candidates.md](xray-rebuild-candidates.md) | Every candidate per stage checked against the plan: gap, extra layer needed, fit. Plus corrections to the project doc |
| [xray-rebuild-project.md](xray-rebuild-project.md) | Full scope: what exists, each stage in detail, who does what, open questions, sources |
| [gpu-workflow.md](gpu-workflow.md) | Working with the rented GPU boxes: which box per stage, what to save where, Claude login on a box, alerts |
| [box/](box/) | Scripts for a GPU box: `push.sh` (Mac to box), `setup.sh` (base layer), `run_job.sh` (log and alert on failure), `idle_check.sh`, `notify.sh`, and one folder per component under `components/` |
| [pipeline/](pipeline/) | The per-clip data format (`clipdata.py`, Proposed), the metric code (`metrics.py`, `world_metrics.py`), the clip scorer (`eval_clip_hands.py`) and a reprojection check, all numpy only. Also a hands-only first version of stage 6 (`stage6_hands.py`, Proposed) with its 2D keypoint detector, a plain-PyTorch MANO and a side-by-side renderer; those need PyTorch and run on the Mac. Stage 1: `gravity_plane.py`, `regravity_clip.py`. Stage 5: `fill_baselines.py`. Also `refocus_clip.py` for candidates that cannot be given intrinsics |
| [xray-rebuild-post.md](xray-rebuild-post.md) | Draft plan for the X thread |
| [xray-rebuild-blog.md](xray-rebuild-blog.md) | The blog post (the user writes it) |
| [research/defining-metrics.md](research/defining-metrics.md) | Research notes on what each claim means as a number, plus the test suite |
| [research/occlusion-datasets.md](research/occlusion-datasets.md) | Which datasets have a fully hidden, in-view hand with 3D ground truth, and substitutes for HOT3D |
| [research/bibliography.md](research/bibliography.md) | Every source, with how far it was read |
| [research/markov-xray/](research/markov-xray/) | Markov's thread verbatim, notes on their videos, frames. The videos themselves are gitignored |

## Decisions

| Date | Decision | Why |
|---|---|---|
| 2026-12-02 | Every hand table rerun on 24 OakInk2 sequences, nothing re-tuned | The 8-sequence conclusions hold: HaWoR and MINT level where the hand is seen (PA 7.9 and 7.3 mm, both about 6 cm too far); stage 6 removes jitter and does not fix depth; no hand-only fill beats the trivial ones; gravity is within 3 degrees on 14 of 23. Project doc, end of Stage E |
| 2026-12-02 | Stage 3 started: OmniEgoCap as the first body candidate, scored on OakInk2, which turned out to carry body ground truth. The pilot sample grew from 8 to 24 sequences by the same size rule | Elbows 140 mm with our inputs against 215 mm for a fixed arm; unseen wrists 363 mm against 515 and 585 mm for the trivial fills. Both pass the rules written beforehand, but a fairer baseline added afterwards (a constant resting position from the other recordings, 270 mm) beats the candidate on unseen arms. Floor height still comes from ground truth. Project doc, Stage 3 |
| 2026-12-02 | Proposed: stage 1 gravity from a fitted plane (v0) and a `gravity_plane` world frame; stage 5 trivial fills and a fill metric. A depth term for stage 6 was measured and not built | Gravity v0 misses its own 3 degree tolerance (3 to 6 degrees; SLAM-geometry planes are the better lead). Metric3D depth at the hand is no better than the candidates' own. Neither candidate's occlusion fill beats freezing the last seen hand, and freezing is itself 20 to 30 cm off, so the fill needs the body or the object. Numbers in the project doc, stages 1, 5 and 6 |
| 2026-12-02 | Proposed: a hands-only first version of stage 6 (2D reprojection to MediaPipe keypoints, smoothness, one shape per clip), built out of order and run on the Mac | The user saw jitter and a loose fit in the raw overlays. On OakInk2 it cuts acceleration error about tenfold for HaWoR and MINT and tightens the overlay, but does not fix metric depth for either. Numbers in the project doc, Stage 6 |
| 2026-12-02 | Proposed: DexYCB is used only to check the metric code against a published number, never to rank candidates. OakInk2 is the first set for candidate rows | HaWoR trained on DexYCB and the reproduction protocol gives it ground-truth boxes. OakInk2 is egocentric, open and not in HaWoR's stated training data |
| 2026-12-01 | First box launched and set up: an A100 40 GB, not the proposed A6000. Proposed: each component is a Docker image on the CUDA version its repo was tested with, saved to the filesystem. HaWoR's environment is built as the first candidate and runs its own demo clip end to end (135 s for 4 s of video). Its output converts to the per-clip format (`pipeline/clipdata.py`, Proposed), which passes I2 as written; the clip is still in the SLAM frame with an assumed focal length | The host image ships CUDA 13 and HaWoR is tested on 11.7. Details and measured times in gpu-workflow.md section 10 |
| 2026-12-01 | HOT3D parked until the user has access. The eval runs on ARCTIC, an OakInk2 sample and DexYCB. The stereo comparison, the hand-scan ablation and direct comparison with HaWoR's HOT3D numbers wait for HOT3D | The user doesn't have HOT3D yet. The pipeline itself never reads it. HOT3D-Clips are on Hugging Face without a gate, with a licence PDF |
| 2026-12-01 | Stage 5 gains three candidates, all Proposed: grasp lock, track-anchored lock, point-track-conditioned prior. A full-occlusion stratum (I11c) is added to the eval | No dataset labels fully hidden in-view hands, and no released fill uses the scene's motion |
| 2026-12-01 | Proposed: perception on one A6000 48 GB box for phases 1 to 3, several boxes only for the 100-clip run and stage 8. A small Lambda filesystem (wheels, weights, checkpoints, outputs); datasets downloaded to each box | Lambda offers no single A100 80GB or RTX 6000 Ada, so the doc's earlier picks don't exist. Parallel boxes cost the same GPU hours plus extra setup. A filesystem costs more than redoing setup, but keeps checkpoints and outputs safe |
