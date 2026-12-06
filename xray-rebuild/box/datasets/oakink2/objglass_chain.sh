#!/bin/bash
# usage: objglass_chain.sh <sweep3 clip name> [tag] [frames folder under the sequence, default the original frames; video_enh3 = the contrast-boosted copy]   a tag keeps a second run's files apart and skips the render
#   tube followed again from its first sighting -> frames in a holder blanked -> shape match -> mask fit -> rest poses -> clean-up -> see-through / in holder -> hinge -> render
cd ~/xray; . ~/xray/env.sh; export OMP_NUM_THREADS=12; PY=envs/stage6/bin/python; s=$1; X=${2:-}; FR=${3:-video/extracted_images}; B=scratch/chain/sweep3/$s; S=scratch/oakink2/$s; V=scratch/chain/trackview/$s
[ $FR != video_enh3 ] || [ -d $S/video_enh3 ] || $PY pipeline/enhance_contrast.py --frames $S/video/extracted_images --out $S/video_enh3 --clip 3
[ -s $B/obj_masks_glass$X.npz ] || envs/sam2/bin/python box/components/sam2/reseed_see_through.py $S $B --frames $FR --out obj_masks_glass$X.npz --poses obj_pose_rest5_kept.npz > $B/reseed_glass$X.log 2>&1
# the fresh track has lost clean_tracks.py's cuts (a look-alike that was already there: the flask behind the tube); cut again, without re-seeding
[ -s $B/obj_masks_glass_cut$X.npz ] || envs/sam2/bin/python box/components/sam2/clean_tracks.py $B --masks obj_masks_glass$X.npz --reseed 0 --out obj_masks_glass_cut$X.npz > $B/clean_glass_cut$X.log 2>&1
PT=$B/obj_points_glass$X.npz
G="--clip $B/clip_hawor_s6g --points $PT --masks $B/obj_masks_glass_cut$X.npz --hand_masks $B/hand_masks_sam2.npz --depth $B/depth_metric3d_rs.npz --gravity $B/gravity_tracks.npz"
# which objects stand still and where the holder is come from the pass before this one (obj_pose_rest5_kept.npz)
$PY pipeline/obj_see_through.py --mode frames --clip $B/clip_hawor_s6g --points $B/obj_points.npz --masks $B/obj_masks_glass_cut$X.npz --hand_masks $B/hand_masks_sam2.npz --depth $B/depth_metric3d_rs.npz --gravity $B/gravity_tracks.npz --hands_clip $B/clip_final_mano_sized --out_points $PT --poses $B/obj_pose_rest5_kept.npz --out $B/obj_masks_glass_free$X.npz > $B/glass_frames$X.log 2>&1
A="--clip $B/clip_hawor_s6g --points $PT --masks $B/obj_masks_glass_free$X.npz --hand_masks $B/hand_masks_sam2.npz"
$PY pipeline/obj_shape_match.py $A --poses $B/obj_pose_fit4_occ0.npz --out $B/obj_pose_shape6$X.npz > $B/shape6$X.log 2>&1
$PY pipeline/object_mask_fit.py $A --poses $B/obj_pose_shape6$X.npz --depth $B/depth_metric3d_rs.npz --hands_clip $B/clip_final_mano_sized --others_occlude 1 --out $B/obj_pose_fit6$X.npz --gt $S > $B/fit6$X.log 2>&1
$PY pipeline/obj_rest_pose.py $A --poses $B/obj_pose_fit6$X.npz --out $B/obj_pose_rest6$X.npz --gt $S > $B/rest6$X.log 2>&1
$PY pipeline/obj_drop_arms.py --masks $B/obj_masks_glass_free$X.npz --hand_masks $B/hand_masks_sam2.npz --poses $B/obj_pose_rest6$X.npz --out $B/obj_pose_rest6_kept$X.npz > $B/drop6$X.log 2>&1
$PY pipeline/obj_see_through.py $G --hands_clip $B/clip_final_mano_sized --poses $B/obj_pose_rest6_kept$X.npz --out $B/obj_pose_glass$X.npz --gt $S --gt_pairs 4:1,1:4 > $B/glass$X.log 2>&1
export OMP_NUM_THREADS=1
$PY pipeline/obj_hinge.py --clip $B/clip_hawor_s6g --points $PT --masks $B/obj_masks_glass_cut$X.npz --hand_masks $B/hand_masks_sam2.npz --poses $B/obj_pose_glass$X.npz --out $B/obj_pose_hinge6$X.npz --gt $S --jobs 28 > $B/hinge6$X.log 2>&1
[ -z "$X" ] && { rm -f $V/obj_pose_fit.npz $V/overlay.mp4 $V/obj_masks_meshed.npz; ln -s $(realpath $B/obj_pose_hinge6$X.npz) $V/obj_pose_fit.npz; ln -s $(realpath $B/obj_masks_glass_cut$X.npz) $V/obj_masks_meshed.npz; rm -f $V/obj_points.npz; ln -s $(realpath $PT) $V/obj_points.npz
$PY pipeline/render_chain.py $V > /dev/null 2>&1; }
$PY pipeline/eval_obj_jitter.py $B --poses obj_pose_hinge.npz obj_pose_hinge6$X.npz --gt $S > $B/jit6$X.log 2>&1
cat $B/glass_frames$X.log $B/shape6$X.log; grep -v "^  object\|round\|frames with a mask" $B/fit6$X.log | tail -3; cat $B/rest6$X.log | tail -8; cat $B/glass$X.log; grep -v "every 10th\|0206" $B/hinge6$X.log; tail -3 $B/jit6$X.log; touch $B/glass$X.done
