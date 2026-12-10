"""Run HaWoR's demo.py on a box with no display, and keep its numbers.

HaWoR's demo.py is unchanged. This wrapper changes two things around it:

1. demo.py opens an interactive Qt window to show the result, which crashes on a
   headless box. Here the viewer is forced into aitviewer's headless renderer,
   which writes a video file instead.
2. demo.py keeps the final hand estimate only in memory. Here it is also saved
   to <video folder>/<video name>/hawor_pred.npz.

Run inside the container, from /opt/HaWoR, with demo.py's own arguments:

    xvfb-run -a python /xray/hawor/demo_headless.py --video_path /work/clip.mp4 --vis_mode cam

xvfb-run gives it a virtual display: aitviewer's headless renderer still opens an
X11 OpenGL context.

This is not the section 3.1 data format (task I2). It is the raw HaWoR output,
saved so that I2 has something to convert.
"""
import os
import runpy
import sys

import numpy as np

sys.path.insert(0, os.getcwd())

# --- 1. headless viewer --------------------------------------------------------
import lib.vis.viewer as viewer_utils  # noqa: E402

_viewer_init = viewer_utils.ARCTICViewer.__init__


def _headless_init(self, render_types=("video",), interactive=False, size=(2024, 2024)):
    # Whatever demo.py asked for, render off-screen to a video.
    _viewer_init(self, render_types=["video"], interactive=False, size=size)


viewer_utils.ARCTICViewer.__init__ = _headless_init

# --- 2. save the estimate ------------------------------------------------------
import scripts.scripts_test_video.hawor_video as hawor_video  # noqa: E402

_infiller = hawor_video.hawor_infiller


def _to_numpy(x):
    return x.detach().cpu().numpy() if hasattr(x, "detach") else np.asarray(x)


def _saving_infiller(args, start_idx, end_idx, frame_chunks_all):
    out = _infiller(args, start_idx, end_idx, frame_chunks_all)
    pred_trans, pred_rot, pred_hand_pose, pred_betas, pred_valid = out
    seq_folder = os.path.splitext(args.video_path)[0]
    path = os.path.join(seq_folder, "hawor_pred.npz")
    np.savez(
        path,
        # Axis 0 is the hand: 0 = left, 1 = right (demo.py's hand2idx). Axis 1 is the frame.
        pred_trans=_to_numpy(pred_trans),
        pred_rot=_to_numpy(pred_rot),
        pred_hand_pose=_to_numpy(pred_hand_pose),
        pred_betas=_to_numpy(pred_betas),
        # HaWoR's own flag per hand and frame, written after its infiller ran.
        pred_valid=_to_numpy(pred_valid),
        start_idx=start_idx,
        end_idx=end_idx,
    )
    print(f"[demo_headless] saved {path}")
    return out


hawor_video.hawor_infiller = _saving_infiller

# --- run HaWoR's own demo ------------------------------------------------------
runpy.run_path("demo.py", run_name="__main__")
