# Both arms, runner at HEAD; the Dyn-HaMR arm with arm masks and the forearm-aligned hidden hands.
export XRAY_FS=/lambda/nfs/shao/xray; P=~/xray/envs/stage6/bin/python; DST=~/xray/scratch/chain/dyn8
DOWN=stage6,gravity,support_surfaces,metric_depth,objects_in_solve,hands_from_boxes,stage5,motion_prior,contact_labels,contact_segments,action_cleanup
arm() {  # $1 arm $2 clip
  O=$DST/$1/$2
  if [ $1 = dynhamr ]; then
    ( cd $O && rm -rf clip_dynhamr clip_dynhamr_st clip_dynhamr_shown clip_dynhamr_s6g clip_s6b clip_s5 clip_final clip_s6_objects gravity_tracks.npz support.npz depth_metric3d_rs.npz obj_pose_s6.npz contact_labels.npz contact_segments.json action_segments_clean.json )
    XRAY_PY=$P $P ~/xray/pipeline/run_clip.py $O --hands dynhamr --only dynhamr,arm_masks,hidden_hands,$DOWN > $O/run.log 2>&1
  else
    [ -f $O/action_segments_clean.json ] && { echo "hawor $2 have"; return; }
    XRAY_PY=$P $P ~/xray/pipeline/run_clip.py $O --hands hawor --only $DOWN > $O/run.log 2>&1
  fi
  echo "$1 $2 exit $? $(grep -c '^FAILED' $O/run.log) failed $(grep -c '^blocked' $O/run.log) blocked"
}
until grep -q AB_DONE ~/xray/logs/run_ab.log; do sleep 30; done
OLD="scene_04__A005_a669eecc scene_04__A007_a4cf2a5e scene_04__A004_76fd939d"
NEW="scene_01__A001_c635c44e scene_02__A004_2bbf9a16 scene_03__A007_847bac76 scene_02__A001_6c4203e3 scene_03__A001_e7eb22a1"
for s in $OLD; do arm dynhamr $s; done
echo V2_FIRST3_DONE
bash ~/xray/scratch/own/setup_ab.sh $NEW
for s in $NEW; do arm dynhamr $s; arm hawor $s; done
echo V2_DONE
