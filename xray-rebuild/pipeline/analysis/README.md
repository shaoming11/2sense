# One-off measurements

Scripts that produced numbers quoted in `xray-rebuild-project.md`, kept so the numbers can be
re-derived. Each is run from `xray-rebuild/` and reads `outputs/oakink2-pilot/` (gitignored;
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
