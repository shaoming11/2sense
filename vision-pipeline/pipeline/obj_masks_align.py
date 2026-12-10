"""The cleaned object tracks, one per meshed object, in the track file's layout.

    python pipeline/obj_masks_align.py <run folder> [--tracks obj_masks_clean.npz] [--meshed obj_masks_meshed.npz] [--out obj_masks_objs.npz]

clean_tracks.py keeps every track (a dropped one is emptied); the mesh step meshes the rigid tracks and writes their
numbers as obj_masks_meshed.npz "index". The object tools after it (reseed_see_through.py,
obj_see_through.py, obj_shape_match.py, object_mask_fit.py, obj_rest_pose.py, obj_hinge.py) want one mask track per
object, in the order of the poses, with the track file's fields. This writes that.
"""
import argparse, os
import numpy as np

ap = argparse.ArgumentParser(); ap.add_argument("run"); ap.add_argument("--tracks", default="obj_masks_clean.npz")
ap.add_argument("--meshed", default="obj_masks_meshed.npz"); ap.add_argument("--out", default="obj_masks_objs.npz"); a = ap.parse_args()
z = np.load(os.path.join(a.run, a.tracks), allow_pickle=True); m = np.load(os.path.join(a.run, a.meshed), allow_pickle=True)
idx = np.asarray(m["index"], int) if "index" in m.files else np.arange(len(m["masks"])); N = len(z["masks"])
out = {k: (z[k][idx] if getattr(z[k], "ndim", 0) >= 1 and len(z[k]) == N else z[k]) for k in z.files}
out["track_index"] = idx                                   # masks: the cleaned tracks' own (z["masks"][idx], taken above)
np.savez_compressed(os.path.join(a.run, a.out), **out); print("%d objects from tracks %s -> %s" % (len(idx), idx.tolist(), a.out))
