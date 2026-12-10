# One-off measurements

Scripts that produced numbers quoted in `xray-rebuild-project.md`, kept so the numbers can be
re-derived. Each is run from `vision-pipeline/` and reads `outputs/oakink2-pilot/` (gitignored;
rebuilt by the box scripts and `pipeline/run_pilot_tables.sh`). They are not part of the pipeline.

| Script | What it measures |
|---|---|
| `depth_at_hand.py` | Metric3D depth at the true hand joints' pixels against their true depth |
| `gravity_table.py` | Every depth-based gravity estimate per sequence, in the ground-truth world |
| `grasp_lock_oracle.py` | Upper bound for a grasp-lock fill: true object poses and the true last-seen hand |
| `grasp_lock_oracle.py obj_pose_fp_<cond>.npz` | The same with estimated object poses from stage 4 (placed in the world with the true camera) |
| `dexycb_lost_stats.py` | DexYCB "lost" test: grasped object after the lift and table objects, per subject, for any list of pose files against a baseline, same frames in every row, interval by resampling sequences |
| `dexycb_objpose_stats.py` | DexYCB object pose breakdowns: grasped against on-table, before and after the lift, depth given against true depth, per object class |
| `holding_signal.py` | Stage 5: which hand is holding which object when it leaves view. Ceilings, features, and rules fitted on three scenes and applied to the fourth |
| `lock_error_split.py` | Stage 5: the grasp lock's error on true holds split into start error (along and across the viewing ray), the hand moving on the object, and the object-pose error |
| `grasp_lock_hawor.py` | The same with HaWoR's last-seen hand, and rules for deciding a hand is holding |
| `hands_below_table.py` | Stage 7 (found building the MuJoCo scene): hands under the table plane, whether truth is there too, and the error to truth before and after sliding each such hand up its viewing ray onto the plane |
| `occlusion_truth.py` | ARCTIC/OakInk2: which hand-frames are truly behind an object (true joints against a z-buffer of the true object points) and truly in the picture; writes `occl_gt.npz` |
| `score_hidden_hands.py` | Hidden against visible hand-frames (from `occl_gt.npz`): finger flicker, turn jitter, wrist-aligned and Procrustes error, per clip variant; also the hidden-hand test's precision and recall |
| `forearm_line_truth.py` | On truly hidden hand-frames: the true and the drawn hand's direction against the forearm's line from the arm mask, and the wrist against the line's end |
| `forearm_axis_truth.py` | ARCTIC (needs `body_gt.npz`): the forearm axis `hand_steady.py` fitted against the true elbow-to-wrist line in the picture: angle, the true wrist across and along it, how many hidden hand-frames with a true forearm in view got an axis, and how many without one did |
| `sim_views.py` | Stills of a stage 7 sim from outside at two angles a quarter turn apart, per frame asked for; `--boxes` adds the body's boxes and bone capsules with the skin off, `--pose_check` a first row with both elbows bent 90 degrees (forearms must point the way the face looks). Needs `MUJOCO_GL=egl` on the box |
| `mesh_vs_mask.py` | Each object's mesh drawn against its SAM 2 mask on six frames, with the overlap (intersection over union, hand pixels left out), one row per poses file; the runner's `overlay` step writes it as `mesh_vs_mask.jpg` |
| `forearm_axis_sheet.py` | Contact sheet of chosen hand-frames: arm mask outline, fitted axis, true forearm, one block per clip folder |
| `out_of_picture_truth.py` | Hand-frames truly out of the picture that are still drawn in it, and visible ones pushed out |
| `no_arm_gate.py` | The no-forearm test (arm mask at most N px, no detector shows the hand) against truly out-of-picture hand-frames |
| `setup_dyn_ab.sh`, `run_dyn_ab.sh`, `score_dyn_ab.sh` | The 8 Dec Dyn-HaMR against HaWoR full-pipeline comparison on the box: two folders per clip from the same sweep 3 upstream outputs, both rerun from stage 6 at HEAD, then eval_chain and eval_labels |
