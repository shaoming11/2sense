#!/bin/bash
# usage: objfix_chain.sh <sweep3 clip name>   shape match -> mask fit (other objects hide) -> rest poses -> clean-up -> hinge -> render into trackview
cd ~/xray; export OMP_NUM_THREADS=12; PY=envs/stage6/bin/python; s=$1; B=scratch/chain/sweep3/$s; S=scratch/oakink2/$s; V=scratch/chain/trackview/$s
A="--clip $B/clip_hawor_s6g --points $B/obj_points.npz --masks $B/obj_masks_clean.npz --hand_masks $B/hand_masks_sam2.npz"
$PY pipeline/obj_shape_match.py $A --poses $B/obj_pose_fit4_occ0.npz --out $B/obj_pose_shape5.npz > $B/shape5.log 2>&1
$PY pipeline/object_mask_fit.py $A --poses $B/obj_pose_shape5.npz --depth $B/depth_metric3d_rs.npz --others_occlude 1 --out $B/obj_pose_fit5.npz --gt $S > $B/fit5.log 2>&1
$PY pipeline/obj_rest_pose.py $A --poses $B/obj_pose_fit5.npz --out $B/obj_pose_rest5.npz --gt $S > $B/rest5.log 2>&1
$PY pipeline/obj_drop_arms.py --masks $B/obj_masks_clean.npz --hand_masks $B/hand_masks_sam2.npz --poses $B/obj_pose_rest5.npz --out $B/obj_pose_rest5_kept.npz > $B/drop5.log 2>&1
$PY pipeline/obj_hinge.py $A --poses $B/obj_pose_rest5_kept.npz --out $B/obj_pose_hinge.npz --gt $S --sheet $B/joint.png --jobs 28 > $B/hinge.log 2>&1
rm -f $V/obj_pose_fit.npz $V/overlay.mp4 $V/obj_masks_meshed.npz; ln -s $(realpath $B/obj_pose_hinge.npz) $V/obj_pose_fit.npz; ln -s $(realpath $B/obj_masks_clean.npz) $V/obj_masks_meshed.npz
$PY pipeline/render_chain.py $V > /dev/null 2>&1
$PY pipeline/eval_obj_jitter.py $B --poses obj_pose_rest5_kept.npz obj_pose_hinge.npz --gt $S > $B/jit5.log 2>&1
grep -v "^  object\|round\|frames with a mask" $B/fit5.log | tail -3; cat $B/rest5.log; grep -v 'every 10th' $B/hinge.log; tail -3 $B/jit5.log; touch $B/fit5.done
