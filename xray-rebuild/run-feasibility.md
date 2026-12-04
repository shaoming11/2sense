# Can it actually run? Access, licences, GPU and builds for every tool and dataset in the spec

**Checked 4 Dec 2026.** For every row of [pipeline-spec.md](pipeline-spec.md): can the code and weights be downloaded today, under what licence, on what GPU, and with what build. Tags: **[bench]** built or run on our box; **[src]** read in the repo, model card, site or issue on 4 Dec (five subagents read through the GitHub API; the claims that change a verdict were re-read by hand and say so); **[check]** from `box/check_access.sh`. Nothing new was installed for this check.

**Re-run the download check before any box job:**

```
box/check_access.sh                 # from the Mac: every download, TLS verification on, nothing downloaded
HF_TOKEN=... box/check_access.sh    # on the box: also confirms the token opens the gated repos
```

On 4 Dec it reached 59 of 62 addresses. The three it did not reach are all expected: Hands23's server fails TLS verification, and SAM 3D and VGGT-1B-Commercial are gated (checking them needs a token) **[check]**.

## Bottom line

1. **Everything runs on one A100 40 GB**, with two cautions. SAM 2's video predictor needs chunking on clips of a few minutes. MegaSaM has open out-of-memory reports on long sequences.
2. **The whole pipeline is research-only, non-commercial**, whatever tool is picked. MANO, SMPL-H and SMPL-X are needed by every hand and body step and are non-commercial. ARCTIC and DexYCB are non-commercial. HaWoR's weights are CC BY-NC-ND. Fine for this project and its writeup. It would not be fine for a product without new licences (commercial MANO and SMPL-X licences are sold by Max Planck Innovation [src: smpl-x.is.tue.mpg.de]). Not legal advice.
3. **Things that need you:**
   - The Hands23 weights: fetch them on the Mac and copy them to the box. Your browser download already works.
   - Your HF token on the box, for SAM 3D. Your account already has access [src: HF page, 4 Dec].
   - The ARCTIC, MANO and SMPL-X logins you already hold.
   - Nothing else needs a login or a request.
4. **Not runnable as published:**
   - EgoHandWorld: its hand detector file is not public.
   - WHOLE: not released.
   - 100DOH: its weights are deleted.
   - EgoAllo, without a non-Aria loader we write.
5. **Old software stacks that need their own container:**
   - DROID-SLAM, and HaWoR, which carries it.
   - MegaSaM.
   - EgoHOS.
   - Hands23: detectron2 on CUDA 12 is not confirmed.
   - HaWoR, FoundationPose and OmniEgoCap already run in containers on the box **[bench]**.

## Datasets and licensed models

| Item | Licence | Login | Download reachable | Note |
|---|---|---|---|---|
| OakInk2 | CC BY-SA 4.0 (HF card) [src] | None | HF dataset, not gated [check] | ShareAlike applies to derived data |
| ARCTIC | Non-commercial scientific research, personal, non-transferable [src: LICENSE] | Yes: ARCTIC, MANO and SMPL-X accounts | download.is.tue.mpg.de answers [check]; account works [bench] | Fetch with `requests`, not `urllib` (gpu-workflow.md) |
| DexYCB | CC BY-NC 4.0 [src: dex-ycb.github.io]; toolkit GPL-3.0 [src] | None | Drive files for calibration, models and subjects 03 and 04 answer [check] | Drive's daily quota cannot be checked without downloading; `fetch.sh` already detects a quota page |
| MANO | Non-commercial research, education, art [src: site] | Yes | Site answers [check] | Required by every hand tool. No repo redistributes it [src] |
| SMPL-X, SMPL-H | Non-commercial; commercial licence on request [src: site] | Yes | Site answers [check] | SMPL-H terms not read; same Max Planck family |
| YCB object models | Not found | — | ycbbenchmarks.com answers [src] | Check before redistributing any mesh |
| HOT3D (later) | Sign-up at projaria.com; links expire after 14 days [src: hot3d README] | Yes | Not checked | Not in stages 1 to 6 |

## Tools, in spec order

"Fits 40 GB" means the stated or measured need is below 40 GB. "Not stated" means no figure was found in the README, docs or issues.

| Row | Tool | Code / weights licence | Weights: reachable, gated | GPU memory | Build | What will bite |
|---|---|---|---|---|---|---|
| 0b.1, 0b.2 | SAM 2.1 large | Apache-2.0 / Apache-2.0 [src] | HF, not gated [check] | Grows with clip length: one user reports about 60 GB for 2.5 min, 21 GB with frame offload [src: issue #196, read by hand]. Our object masks use both offload options [bench: `object_masks.py`] | pip, torch ≥ 2.5.1, no compile needed [src]; built [bench] | **Chunk clips of a few minutes.** Issue #780 (open): with state offload, the mask *returned by the prompt call* can be stale. Our script ignores that return value and only reads the tracked masks, so it is not affected [read by hand] |
| 0b.1 alt, 4.1 alt | EgoHOS | MIT / not stated [src] | Drive, live [check; browser] | Not stated | **PyTorch 1.11, mmcv-full 1.6, CUDA 11.3** [src, read by hand]; no mmcv-full 1.x wheel for torch 2.4 [src: openmmlab index] | Legacy container |
| 1.1 | HaWoR's SLAM (masked DROID-SLAM) | CC BY-NC-ND 4.0 for HaWoR [src: license.txt]; DROID-SLAM BSD-3 | HF and Drive, live [check] | Fits [bench: A100] | PyTorch 1.13 cu117, compiled lietorch [src]; built [bench] | **Issue #34:** with no `--img_focal` it uses 600 px and writes that to `est_focal.txt` for later runs [read by hand]. Our `run_hawor.sh` always passes `--img_focal`, so our runs are not affected |
| 1.1 alt | ViPE (`nv-tlabs/vipe`; `NVlabs/vipe` is a 404) | Apache-2.0; third-party default models (MoGe-2, UniDepth, GeoCalib, Grounding DINO, SAM) under their own terms, not checked [src] | pip source package only, so it compiles [check] | `pose_only_long` preset caps keyframes at 512 [src]; issue #66 reports 300 to 400 GB host RAM on long runs | Python ≥ 3.11, cu128, compiles cuda_corr, cuda_ba, lietorch [src]; built and run [bench: sweep commit c43a3f8] | **Issue #105:** known intrinsics cannot be given through `vipe infer` [read by hand]. It always estimates its own, so row 1.2 for ViPE is its own estimate |
| 1.1 alt | DROID-SLAM (standalone) | BSD-3 / not stated | Drive (via HaWoR), live [check] | `--buffer` 512 keyframes bounds memory [src] | PyTorch 1.10, CUDA 11.3; compile errors on new PyTorch (issue #149) [src] | No pixel mask in `track()` (#97). Use HaWoR's masked copy rather than a second build |
| 1.1 alt | MegaSaM | Apache-2.0 code; **vendors UniDepth (CC BY-NC)** [src, read by hand] | Depth Anything V1 (HF space) and RAFT (Drive folder, five files, live in browser) [check] | Open out-of-memory issues on long sequences (#20, #43) [src]; the 1000-frame cap is in `test_demo.py` (30 Nov read) | **PyTorch 2.0.1, CUDA 11.8**, compiled `base` [src] | Own container; chunk long clips |
| 1.1 alt | VGGT | Custom VGGT License v1 (Meta) / **VGGT-1B CC BY-NC**; VGGT-1B-Commercial gated, not requested (not needed for research) [src; check] | HF, not gated [check] | Not quantified; issue #470: out of memory from a forced square resize [src] | requirements pin torch 2.3.1, but the code is plain PyTorch; built and run [bench: c43a3f8] | Metric or up to scale is not stated (#471 unanswered); the sweep found no usable scale [bench: c43a3f8]. No mask argument |
| 1.3 | Metric3D v2 ViT-L | BSD-2 / not stated; "commercial inquiries, contact" [src] | Drive, live [check] | Fits [bench: about 2 fps on A100] | Inside HaWoR's container [bench] | Needs intrinsics for metric; `.cuda()` hard-coded |
| 1.3 alt | Depth Pro | Apple sample-code licence, no non-commercial clause [read by hand] | Apple CDN and HF, open [check] | Not stated; one image at a time, so it does not grow with clip length | torch, timm, numpy < 2; no compile [src] | Not built |
| 1.3 alt | UniDepth V2 | **CC BY-NC 4.0** [read by hand] / not stated | HF, not gated [check] | Not stated | torch ≥ 2.4, xformers; one compiled op (sm 7.5 to 8.6) [src] | Not built |
| 1.3 alt | Video-Depth-Anything | Apache-2.0 code; Large weights CC BY-NC [src] | HF, not gated [src] | Large 26.7 GB FP32 at 32 frames of 518² on A100 [src: README] | Pins torch 2.1.1, xformers 0.0.23 [src] | Not in the spec's rows; listed because MegaSaM's family uses it |
| 1.5 | GeoCalib | Apache-2.0 / CC BY 4.0 [bench] | — | Fits [bench] | Built [bench] | Dropped for gravity (80° off on this footage) [bench] |
| 2.1 | HaWoR | CC BY-NC-ND / same [src] | HF, not gated [check]; detector from the WiLoR space (CC BY-NC) | Fits [bench] | Old stack: torch 1.13, mmcv 1.3.9, pytorch3d from git [src]; built [bench] | ND: modified weights cannot be redistributed. Ultralytics detector dependency is AGPL (not checked further) |
| 2.1 alt | MINT | MIT / not stated; notices say checkpoint terms "to be confirmed" [src] | HF, not gated [check] | **24 GB minimum** [src: README] | torch 2.8 cu128, Python 3.10 only [src]; built [bench] | Smooths by default: run `--hand-mode hard` [src, confirmed]. Fixed 378×518 input. Fisheye unanswered (#7, closed without reply) |
| 2.1 alt | ACE-Ego-Hand (`ggxxii/ACE-Ego-Hand`) | MIT / **CC BY-NC** (HF card) [src] | HF, not gated [src]; also needs Wan2.2-Fun-5B (Apache-2.0, open) | Not stated (5B video backbone) | torch 2.5.1, CUDA 12.1 [src] | Pinhole only. Hidden frames are NaN. A second HF owner in WEIGHTS.md did not resolve cleanly; use the ACERobotics repo |
| 2.1 alt | EgoHandWorld | **No licence** in the repo [src] | nvidia/EgoHand-v1 open, but **`hand_detector.onnx` is not public** ("relayed from server 45") [read by hand: `scripts/fetch_weights.sh`] | Not stated | Two environments (torch 2.1 and 2.6), mmcv 1.3.9 [src] | **Not runnable without its authors** |
| 2.2 | MediaPipe Hands | Apache-2.0 / model licence not in the repo [src] | Google storage, live [src] | CPU-capable | pip | Default `num_hands` is 1; our `kp2d_mediapipe.py` sets 2 [read by hand] |
| 3.1 | OmniEgoCap | MIT / **CC BY-NC 4.0** [bench] | Drive, live [check] | Fits [bench] | Built: CUDA 11.8, theseus from source [bench] | — |
| 3.1 alt | EgoAllo | MIT / not stated | Drive, live [src] | Not stated | Python ≥ 3.12, torch 2.7.1, JAX cuda12 [src] | Aria-only loader (needs our own); one hand detection per frame (#27) |
| 3.3 | RTMW (rtmlib) | Apache-2.0 / not stated | openmmlab, live [check] | Light (onnxruntime) | No PyTorch | Trained on 14 datasets with their own terms |
| 3.3 alt | easy_ViTPose | Apache-2.0 / not stated | HF, not gated [check] | Not stated | torch > 2.0, no mmcv [src] | — |
| 3.3 alt | MediaPipe Pose | Apache-2.0 | Bundled | CPU-capable | Pin 0.10.21: the newest release has no Linux wheels [src] | No statement about a head-camera view |
| 4.1 | Hands23 | MIT / not stated | UMich server: **TLS fails** [check]; file downloads in a browser (the user, 4 Dec) | Not stated | torch 2.0, CUDA 11.8, detectron2 from source; no confirmed CUDA 12 build [src] | Fetch on the Mac. Detectron2 build is the risk |
| 4.3 | SAM 3D Objects | SAM License / gated **manual**; **the user's account has access** [src: HF page] | HF [check] | **32 GB minimum** [src: doc/setup.md]; fits 40 GB with nothing else loaded | cu121 with spconv, kaolin, gsplat, pytorch3d, flash-attn from source [src] | The build |
| 4.4 | MegaPose (HappyPose) | BSD-2 / not stated | Inria mirror, open [check] | Not stated | Installed [bench: c43a3f8] | `refiner-rgbd` needs depth; use the RGB models |
| 4.4 alt | FoundationPose | **NVIDIA non-commercial** [src] | Drive folder, live [check] | Fits [bench] | Built (authors' image) [bench] | Needs depth every frame; pytorch3d has no CUDA 12.8 build (#398), so stay on the authors' image |
| 5.6 alt | WHOLE | — | **Not released** ("Code (Coming Soon)") [src: browser; the user] | — | — | — |
| 5.6 alt | HaWoR infiller | as HaWoR | as HaWoR | Fits [bench] | Built [bench] | 120-frame windows |

## Not checked

- The licences of ViPE's default third-party models. DROID-SLAM's weight licence. YCB's mesh licence. SMPL-H's own page.
- GPU memory where "not stated" above. It is learned at first run.
- Whether Drive's daily download quota is hit for DexYCB, which only shows during a download. `fetch.sh` reports it.
- Lambda capacity on the day, which can only be seen in the dashboard.
