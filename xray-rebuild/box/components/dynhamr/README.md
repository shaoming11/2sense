# Dyn-HaMR on the box (row 2.1 default since 8 Dec 2026, the user's choice)

Dyn-HaMR (CVPR 2025; MIT code, non-commercial weights), commit `fa9cd74`, at `$XRAY_FS/src/Dyn-HaMR`. It tracks hands with
YOLO and HaMeR, fits them in the world in two stages (root_fit, smooth_fit), and can add the HMP motion prior on top.
After the ARCTIC side by side the user chose it over HaWoR ("dynhamr is better. keep that"). HaWoR still runs first:
its camera goes in as Dyn-HaMR's camera, and its boxes prompt the SAM 2 hand masks.

**In the runner** (`pipeline/run_clip.py`, step `dynhamr`, `--hands dynhamr` is the default; `--hands hawor` is the old
chain):
1. `run_clip.sh <clip folder>`: Dyn-HaMR with the windowed HMP prior, then `to_clip.py` → `clip_dynhamr_raw`.
2. `pipeline/hand_steady.py`: where MediaPipe shows no hand, the fingers and the hand's turn are held rather than
   re-guessed each frame → `clip_dynhamr_st`. This is the fix for the hand behind the box lid.
3. `pipeline/fit_mano_joints.py`: MANO parameters on every frame (stage 6 needs them) → `clip_dynhamr`. HaWoR's
   `check_det_boxes.npz` is copied in.

## Install (what was run, in order; no Dockerfile yet)

The box has no CUDA 11 compiler, so DROID-SLAM is not built. Our own cameras go in instead (`cameras.npz`,
`data.use_cams=True`), which skips SLAM.

1. `uv venv --python 3.10 $XRAY_FS/envs/dynhamr`. Then install the repo's `requirements.txt` without configer,
   chumpy, setuptools and mmcv, followed by `pip install -e .` and `third-party/hamer` with `--no-deps`.
2. Re-pin after the requirements pull in a newer torch:
   - `torch==1.13.1+cu117`, `torchvision==0.14.1+cu117`
   - `pytorch-lightning==1.9.5`, `torchmetrics<1.0`
   - `numpy==1.23.5`, `pandas==1.5.3`
   - `setuptools<70`, `plyfile<1.1`, `scikit-image<0.22`
3. Install with the venv's own `python -m pip` (`--no-build-isolation` or `--no-deps` as noted):
   - configer and chumpy (from git, `--no-build-isolation`)
   - torch-scatter (pyg wheel for torch 1.13 + cu117)
   - MANO (`git+https://github.com/otaheri/MANO`)
   - loguru, fvcore, iopath
   - pytorch3d 0.7.3 (wheel `py310_cu117_pyt1131`)
4. Clone `human_body_prior` into `dyn-hamr/src/human_body_prior`.
5. Weights:
   - HaMeR demo data
   - `_DATA/hmp_model` (HMP)
   - the WiLoR `detector.pt`
   - our licensed `MANO_RIGHT.pkl` and `MANO_LEFT.pkl` copied into `_DATA/data/mano`
6. BMC files (`_DATA/BMC`), computed from Hand-BMC-pytorch's `joints.zip`:
   - run `calculate_bmc.py`;
   - run `calculate_convex_hull.py`, patched to be headless (no `figManager`, `plt.close`) and to save an object
     array, under numpy<2.

## Files

- **`run_clip.sh`**: the runner's call for one clip folder (needs `video.mp4`, `video/extracted_images`, `clip_hawor`).
  Inputs go under `$XRAY_FS/work/dynhamr` as `<folder name>_<hash of its path>`, so two sweeps of one clip don't collide.
  Finished smooth_fit and prior results are reused.
- **`run_clips.sh`**: writes `cameras.npz` from a clip's HaWoR camera (w2c and intrinsics), then runs `run_opt.py`
  per sequence, with and without `run_prior=True`. With the prior on, `run_opt.py` fails on any clip that is not
  exactly 128 frames, after saving smooth_fit. Use it for the default fit, then `run_prior_win.py`.
- **`run_prior_win.py`**: the HMP prior on clips longer than 128 frames.
  - **Why:** the released `HMP/fitting.py` asserts exactly 128 frames and reshapes to `(.., 128, ..)`.
  - **What it does:** runs the prior per hand on 128-frame windows (stride 112, so 16 frames overlap) and stitches
    them back. Windows where that hand is seen on fewer than 16 frames keep smooth_fit. The betas stay smooth_fit's.
  - **Output:** `<log dir>/prior/<seq>_000000_world_results.npz`.
  - Root and smooth fit resume from their checkpoints. Delete a stale `prior/` folder first, or `run_opt` skips the
    stage.
- **`prior_win_check.py`**: checks one window against smooth_fit on the same frames (wrist gap, 2D gap, jitter).
- **`to_clip.py`**: Dyn-HaMR world results to our clip format.
  - Each track is mapped to a hand by `is_right`.
  - Joints go through the camera frame with `cam_R` and the unscaled `cam_t`, then into our world with the source
    clip's camera.
  - `PHASE=prior` reads the stitched prior file; `--smooth` adds Dyn-HaMR's render smoothing.
- **`prior_all.sh`**: the prior on the six dataset clips, then conversion, a check that the prior clip differs from
  the default one, and scoring.
