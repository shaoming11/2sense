# Two arms per clip from the same sweep 3 upstream outputs: hands from HaWoR or from Dyn-HaMR; everything from stage 6 on rerun at HEAD.
export XRAY_FS=/lambda/nfs/shao/xray; LOGS=$XRAY_FS/src/Dyn-HaMR/outputs/logs/video-custom; D=$XRAY_FS/work/dynhamr
SRC=~/xray/scratch/chain/sweep3; DST=~/xray/scratch/chain/dyn8
KEEP="video.mp4 inputs.json cam_to_head.npy hand_betas_given.npy clip_hawor hands23.npz obj_masks_found.npz kp2d_mediapipe.npz hand_masks_sam2.npz depth_metric3d.npz objects_found.json obj_masks_meshed.npz obj_points.npz meshes obj_pose_megapose_rgb.npz"
for s in "$@"; do
  for arm in hawor dynhamr; do
    O=$DST/$arm/$s; mkdir -p $O
    for f in $KEEP; do [ -e $O/$f ] || cp -r $SRC/$s/$f $O/; done
    [ -e $O/video ] || ln -s $SRC/$s/video $O/video
    [ -e $O/action_segments.json ] || cp $SRC/$s/action_segments_32b.json $O/action_segments.json   # Qwen3-VL-32B, the runner default; video only
  done
  # Dyn-HaMR already ran on these three clips (oak_prior, same windowed prior): reuse it under the runner's name
  O=$DST/dynhamr/$s; S=$(basename $O)_$(echo "$(cd $O && pwd)" | md5sum | cut -c1-6)
  if [ -d $LOGS/oak_prior/$s-all-shot-0-0--1 ] && [ ! -e $LOGS/runner/$S-all-shot-0-0--1 ]; then
    mkdir -p $LOGS/runner; ln -s $LOGS/oak_prior/$s-all-shot-0-0--1 $LOGS/runner/$S-all-shot-0-0--1
    mkdir -p $D/images; [ -e $D/images/$S ] || ln -s $D/images/$s $D/images/$S
    mkdir -p $D/dynhamr/cameras; [ -e $D/dynhamr/cameras/$S ] || ln -s $D/dynhamr/cameras/$s $D/dynhamr/cameras/$S
    echo "reusing Dyn-HaMR for $s as $S"
  fi
done
