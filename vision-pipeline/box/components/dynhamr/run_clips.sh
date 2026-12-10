. ~/xray/env.sh
D=$XRAY_FS/work/dynhamr; P=~/xray/envs/stage6/bin/python
prep() {  # $1 seq, $2 source folder with video/ and clip_hawor
  s=$1; A=$2
  mkdir -p $D/images/$s $D/dynhamr/cameras/$s/shot-0
  [ "$(ls $D/images/$s | wc -l)" -gt 0 ] || cp $A/video/extracted_images/*.jpg $D/images/$s/
  ln -sf $A/video.mp4 $D/videos/$s.mp4
  $P -W ignore -c "
import sys; sys.path.insert(0,\"/home/ubuntu/xray/pipeline\")
import numpy as np, clipdata
m,c=clipdata.load(\"$A/clip_hawor\"); K=np.asarray(c[\"cam_K\"]); w2c=np.linalg.inv(c[\"cam_T_world_cam\"])
Kf=K if K.ndim==3 else np.repeat(K[None],len(w2c),0); intr=np.stack([Kf[:,0,0],Kf[:,1,1],Kf[:,0,2],Kf[:,1,2]],1).astype(np.float32)
W,H=m[\"image_size\"]; np.savez(\"$D/dynhamr/cameras/$s/shot-0/cameras.npz\", height=H, width=W, focal=float(intr[:, :2].mean()), intrins=intr, w2c=w2c.astype(np.float32)); print(\"$s\", len(w2c), W, H)
"
}
run() {  # $1 seq, $2 exp name, $3 extra args
  ( . $XRAY_FS/envs/dynhamr/bin/activate; export PYOPENGL_PLATFORM=egl; cd $XRAY_FS/src/Dyn-HaMR/dyn-hamr
    python -u run_opt.py data=video_xray data.seq=$1 run_opt=True run_vis=False is_static=False exp_name=$2 $3 > $D/$2_$1.log 2>&1
    echo "$2 $1 exit $?" )
}
for s in scene_04__A005_a669eecc scene_04__A007_a4cf2a5e scene_04__A004_76fd939d; do
  prep $s ~/xray/scratch/oakink2/$s
  run $s oak_default ""
  run $s oak_prior "run_prior=True"
done
for s in s01__box_grab_01 s05__notebook_grab_01 s08__microwave_use_03; do
  prep $s ~/xray/scratch/arctic/$s
  run $s arctic_prior "run_prior=True"
done
echo QUEUE2_DONE
