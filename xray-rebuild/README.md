# X-Ray rebuild

Monocular egocentric video to 3D hands and body, through occlusion, replayed in MuJoCo. It's a personal rebuild of Markov Robotics' X-Ray (27 Nov 2026). Nothing has been run yet.

**Rule:** no tool is chosen for any stage. Each stage lists candidates, and the eval picks.

| File | What it is |
|---|---|
| [xray-rebuild-pipeline.md](xray-rebuild-pipeline.md) | The pipeline on one page: stages, candidates, which stage backs which claim |
| [xray-rebuild-candidates.md](xray-rebuild-candidates.md) | Every candidate per stage checked against the plan: gap, extra layer needed, fit. Plus corrections to the project doc |
| [xray-rebuild-project.md](xray-rebuild-project.md) | Full scope: what exists, each stage in detail, who does what, open questions, sources |
| [gpu-workflow.md](gpu-workflow.md) | Working with the rented GPU boxes: which box per stage, what to save where, Claude login on a box, alerts |
| [xray-rebuild-post.md](xray-rebuild-post.md) | Draft plan for the X thread |
| [xray-rebuild-blog.md](xray-rebuild-blog.md) | The blog post (the user writes it) |
| [research/defining-metrics.md](research/defining-metrics.md) | Research notes on what each claim means as a number, plus the test suite |
| [research/occlusion-datasets.md](research/occlusion-datasets.md) | Which datasets have a fully hidden, in-view hand with 3D ground truth, and substitutes for HOT3D |
| [research/bibliography.md](research/bibliography.md) | Every source, with how far it was read |
| [research/markov-xray/](research/markov-xray/) | Markov's thread verbatim, notes on their videos, frames. The videos themselves are gitignored |

## Decisions

| Date | Decision | Why |
|---|---|---|
| 2026-12-01 | HOT3D parked until the user has access. The eval runs on ARCTIC, an OakInk2 sample and DexYCB. The stereo comparison, the hand-scan ablation and direct comparison with HaWoR's HOT3D numbers wait for HOT3D | The user doesn't have HOT3D yet. The pipeline itself never reads it. HOT3D-Clips are on Hugging Face without a gate, with a licence PDF |
| 2026-12-01 | Stage 5 gains three candidates, all Proposed: grasp lock, track-anchored lock, point-track-conditioned prior. A full-occlusion stratum (I11c) is added to the eval | No dataset labels fully hidden in-view hands, and no released fill uses the scene's motion |
| 2026-12-01 | Proposed: perception on one A6000 48 GB box for phases 1 to 3, several boxes only for the 100-clip run and stage 8. A small Lambda filesystem (wheels, weights, checkpoints, outputs); datasets downloaded to each box | Lambda offers no single A100 80GB or RTX 6000 Ada, so the doc's earlier picks don't exist. Parallel boxes cost the same GPU hours plus extra setup. A filesystem costs more than redoing setup, but keeps checkpoints and outputs safe |
