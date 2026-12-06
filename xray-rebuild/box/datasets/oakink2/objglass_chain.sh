#!/bin/bash
# usage: objglass_chain.sh <sweep3 clip name>   boosted frames -> tube followed again -> frames in a holder blanked -> shape match -> mask fit -> rest poses -> clean-up -> see-through / in holder -> hinge -> render
cd ~/xray; . ~/xray/env.sh; export OMP_NUM_THREADS=12; PY=envs/stage6/bin/python; s=$1; B=scratch/chain/sweep3/$s; S=scratch/oakink2/$s; V=scratch/chain/trackview/$s
[ -d $S/video_enh3 ] || $PY pipeline/enhance_contrast.py --frames $S/video/extracted_images --out $S/video_enh3 --clip 3
[ -s $B/obj_masks_glass.npz ] || envs/sam2/bin/python box/components/sam2/reseed_see_through.py $S $B --poses obj_pose_rest5_kept.npz > $B/reseed_glass.log 2>&1
G="--clip $B/clip_hawor_s6g --points $B/obj_points.npz --masks $B/obj_masks_glass.npz --hand_masks $B/hand_masks_sam2.npz --depth $B/depth_metric3d_rs.npz --gravity $B/gravity_tracks.npz"
# which objects stand still and where the holder is come from the pass before this one (obj_pose_rest5_kept.npz)
$PY pipeline/obj_see_through.py --mode frames $G --poses $B/obj_pose_rest5_kept.npz --out $B/obj_masks_glass_free.npz > $B/glass_frames.log 2>&1
A="--clip $B/clip_hawor_s6g --points $B/obj_points.npz --masks $B/obj_masks_glass_free.npz --hand_masks $B/hand_masks_sam2.npz"
$PY pipeline/obj_shape_match.py $A --poses $B/obj_pose_fit4_occ0.npz --out $B/obj_pose_shape6.npz > $B/shape6.log 2>&1
$PY pipeline/object_mask_fit.py $A --poses $B/obj_pose_shape6.npz --depth $B/depth_metric3d_rs.npz --hands_clip $B/clip_final_mano_sized --others_occlude 1 --out $B/obj_pose_fit6.npz --gt $S > $B/fit6.log 2>&1
$PY pipeline/obj_rest_pose.py $A --poses $B/obj_pose_fit6.npz --out $B/obj_pose_rest6.npz --gt $S > $B/rest6.log 2>&1
$PY pipeline/obj_drop_arms.py --masks $B/obj_masks_glass_free.npz --hand_masks $B/hand_masks_sam2.npz --poses $B/obj_pose_rest6.npz --out $B/obj_pose_rest6_kept.npz > $B/drop6.log 2>&1
$PY pipeline/obj_see_through.py $G --hands_clip $B/clip_final_mano_sized --poses $B/obj_pose_rest6_kept.npz --out $B/obj_pose_glass.npz --gt $S --gt_pairs 4:1,1:4 > $B/glass.log 2>&1
export OMP_NUM_THREADS=1
$PY pipeline/obj_hinge.py --clip $B/clip_hawor_s6g --points $B/obj_points.npz --masks $B/obj_masks_glass.npz --hand_masks $B/hand_masks_sam2.npz --poses $B/obj_pose_glass.npz --out $B/obj_pose_hinge6.npz --gt $S --jobs 28 > $B/hinge6.log 2>&1
rm -f $V/obj_pose_fit.npz $V/overlay.mp4 $V/obj_masks_meshed.npz; ln -s $(realpath $B/obj_pose_hinge6.npz) $V/obj_pose_fit.npz; ln -s $(realpath $B/obj_masks_glass.npz) $V/obj_masks_meshed.npz
$PY pipeline/render_chain.py $V > /dev/null 2>&1
$PY pipeline/eval_obj_jitter.py $B --poses obj_pose_hinge.npz obj_pose_hinge6.npz --gt $S > $B/jit6.log 2>&1
cat $B/glass_frames.log $B/shape6.log; grep -v "^  object\|round\|frames with a mask" $B/fit6.log | tail -3; cat $B/rest6.log | tail -8; cat $B/glass.log; grep -v "every 10th\|0206" $B/hinge6.log; tail -3 $B/jit6.log; touch $B/glass.done
