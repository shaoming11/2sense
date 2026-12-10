# windowed motion prior on all six clips, then convert, check it moved, and score
export XRAY_FS=/lambda/nfs/shao/xray; D=$XRAY_FS/work/dynhamr; LOGS=$XRAY_FS/src/Dyn-HaMR/outputs/logs/video-custom
P=~/xray/envs/stage6/bin/python; PIPE=~/xray/pipeline
run() { ( . $XRAY_FS/envs/dynhamr/bin/activate; export PYOPENGL_PLATFORM=egl; cd $XRAY_FS/src/Dyn-HaMR/dyn-hamr
  rm -rf $(ls -d $LOGS/$2/$1-*)/prior
  python -u ~/xray/scratch/own/run_prior_win.py data=video_xray data.seq=$1 run_opt=True run_vis=False is_static=False exp_name=$2 run_prior=True > $D/win_$2_$1.log 2>&1
  echo "$2 $1 exit $? $(grep -c ": prior" $D/win_$2_$1.log) prior windows" ) }
conv() { ( . $XRAY_FS/envs/dynhamr/bin/activate; export DYN=$XRAY_FS/src/Dyn-HaMR/dyn-hamr PHASE=prior; python -W ignore ~/xray/scratch/own/dynhamr_to_clip2.py "$@" 2>&1 | grep -E "reading|wrote|Error" ) }
moved() { $P -c "
import sys; sys.path.insert(0,\"$PIPE\"); import clipdata, numpy as np
a=clipdata.load(\"$1\")[1][\"hand_joints\"]; b=clipdata.load(\"$2\")[1][\"hand_joints\"]; m=np.isfinite(a).all((2,3))&np.isfinite(b).all((2,3))
d=np.linalg.norm(a-b,axis=-1).mean(-1)[m]*1000; print(\"moved vs default: mean %.1f mm, frames >1mm %.0f%%\"%(d.mean(),100*(d>1).mean())); assert d.mean()>0.5, \"prior clip equals default\"
"; }
for s in scene_04__A005_a669eecc scene_04__A007_a4cf2a5e scene_04__A004_76fd939d; do run $s oak_prior; done
for s in s01__box_grab_01 s05__notebook_grab_01 s08__microwave_use_03; do run $s arctic_prior; done
for s in scene_04__A005_a669eecc scene_04__A007_a4cf2a5e scene_04__A004_76fd939d; do O=~/xray/scratch/oakink2/$s
  rm -rf $O/clip_dyn_prior; conv $(ls -d $LOGS/oak_prior/$s-*) $O/clip_dyn_prior $O/clip_hawor; moved $O/clip_dyn_default $O/clip_dyn_prior || exit 1; done
for s in s01__box_grab_01 s05__notebook_grab_01 s08__microwave_use_03; do A=~/xray/scratch/arctic/$s
  rm -rf $A/clip_dynhamr_prior; conv $(ls -d $LOGS/arctic_prior/$s-*) $A/clip_dynhamr_prior $A/clip_hawor; moved $A/clip_dynhamr $A/clip_dynhamr_prior || exit 1; done
. ~/xray/env.sh
for s in scene_04__A005_a669eecc scene_04__A007_a4cf2a5e scene_04__A004_76fd939d; do R=~/xray/scratch/labels_dyn/${s}_dyn_prior; G=$XRAY_FS/outputs/oakink2-pilot/$s
  rm -f $R/hands; ln -sfn ~/xray/scratch/oakink2/$s/clip_dyn_prior $R/hands
  ( cd $R && $P -W ignore $PIPE/contact_labels.py --clip hands --poses obj_pose_s6.npz --points obj_points.npz --out contact_labels.npz >/dev/null 2>&1
    $P -W ignore $PIPE/contact_segments.py . --source h23_else_geom --min_len 15 --h23_kinds held,used >/dev/null
    $P -W ignore $PIPE/eval_labels.py --clip . --gt $G --contacts contact_segments.json --actions action_segments_32b_clean.json > eval.txt 2>&1
    $P -W ignore $PIPE/contact_segments.py . --source geom --min_len 15 --out cs_geom.json >/dev/null
    $P -W ignore $PIPE/eval_labels.py --clip . --gt $G --contacts cs_geom.json --actions action_segments_32b_clean.json > eval_geom.txt 2>&1 )
  echo "== $s dyn_prior committed"; grep -E "L.1 contact frames|segments F1@0.50|timing" $R/eval.txt
  echo "== $s dyn_prior geom-only"; grep -E "L.1 contact frames|segments F1@0.50|timing" $R/eval_geom.txt
done
cd $PIPE
echo "=== ARCTIC clip_dynhamr_prior"; $P -W ignore eval_clip_hands.py --work ~/xray/scratch/arctic --clip clip_dynhamr_prior --out /tmp/eva_p.json --only s01__box_grab_01 s05__notebook_grab_01 s08__microwave_use_03 2>&1 | grep -A3 "^ALL\|^coverage"
echo "=== OAKINK2 clip_dyn_prior"; $P -W ignore eval_clip_hands.py --work ~/xray/scratch/oakink2 --clip clip_dyn_prior --out /tmp/evo_p.json --only scene_04__A005_a669eecc scene_04__A007_a4cf2a5e scene_04__A004_76fd939d 2>&1 | grep -A3 "^ALL\|^coverage"
echo QUEUE3_DONE
