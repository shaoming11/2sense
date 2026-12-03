"""DexYCB object pose: the breakdowns behind the results table.

Run in the FoundationPose container:

    python /xray/pipeline/analysis/dexycb_objpose_stats.py /work/dexycb_obj

Per condition: object tracks whose median centre error is under 20 mm (all, grasped, on the table);
the depth given at the object against the true depth (ratio, holes); per-object-class medians;
and, for the grasped object, the error before and after it is lifted.
"""
import glob, os, sys
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from eval_obj_pose import errors  # noqa: E402

root = sys.argv[1]
conds = ["true", "sensor", "metric3d", "none"]
rows = {c: [] for c in conds}
for d in sorted(glob.glob(root + "/*/")):
    gt, og = np.load(d + "gt.npz"), np.load(d + "obj_gt.npz")
    grasped = str(gt["grasped"])
    for c in conds:
        po = np.load(d + "obj_pose_fp_%s.npz" % c)
        T = po["T_cam_obj"].shape[1]
        for i, oid in enumerate(po["obj_ids"]):
            Tg = og["obj_T_world"][i, :T]
            ok = (po["vis_px"][i] >= 300) & np.isfinite(po["T_cam_obj"][i]).all((1, 2)) & np.isfinite(Tg).all((1, 2))
            if not ok.any():
                continue
            e = errors(po["T_cam_obj"][i][ok], Tg[ok], og["obj_points"][i][::4].astype(np.float64))
            pos = Tg[:, :3, 3]; moved = np.linalg.norm(pos - pos[0], axis=1) > 0.02       # lifted: 2 cm from where it started
            first = int(np.argmax(moved)) if moved.any() else T
            fr = np.where(ok)[0]
            rows[c].append(dict(seq=os.path.basename(d.rstrip("/")), obj=str(oid), grasped=str(oid) == grasped, c=e["c"], rot=e["rot"], adds=e["adds"],
                                before=e["c"][fr < first], after=e["c"][fr >= first],
                                ratio=po["depth_ratio"][i][ok], hole=po["depth_hole"][i][ok], dz=e["dz"],
                                occl=1 - po["vis_px"][i][ok] / np.maximum(po["full_px"][i][ok], 1)))
med = lambda x: float(np.median(x)) if len(x) else float("nan")  # noqa: E731
print("object tracks with median centre error under 20 mm")
for c in conds:
    r = rows[c]; g = [x for x in r if x["grasped"]]; s = [x for x in r if not x["grasped"]]
    f = lambda L: "%4d of %4d" % (sum(med(x["c"]) < 20 for x in L), len(L))  # noqa: E731
    print("  %-9s all %s   grasped %s   on table %s" % (c, f(r), f(g), f(s)))
print("grasped object, centre error median (share of frames under 20 mm): before it is lifted | after")
for c in conds:
    g = [x for x in rows[c] if x["grasped"]]
    b = np.concatenate([x["before"] for x in g]); a = np.concatenate([x["after"] for x in g])
    print("  %-9s before %5.1f (%3.0f%%, %d frames) | after %5.1f (%3.0f%%, %d frames); tracks with a good start (median before < 20) that end bad (last 10 frames median > 20): %d of %d" % (
        c, med(b), 100 * (b < 20).mean(), len(b), med(a), 100 * (a < 20).mean(), len(a),
        sum(med(x["before"]) < 20 and med(x["c"][-10:]) > 20 for x in g if len(x["before"])), sum(med(x["before"]) < 20 for x in g if len(x["before"]))))
print("depth given at the object's true pixels / true depth")
for c in ("sensor", "metric3d"):
    r = rows[c]
    ra = np.concatenate([x["ratio"] for x in r]); ho = np.concatenate([x["hole"] for x in r]); ra = ra[np.isfinite(ra)]; ho = ho[np.isfinite(ho)]
    per = np.array([med(x["ratio"][np.isfinite(x["ratio"])]) for x in r]); dzr = np.array([med(x["dz"]) for x in r]); cc = np.array([med(x["c"]) for x in r])
    k = np.isfinite(per)
    print("  %-9s ratio median %.3f (5%% %.3f, 95%% %.3f)   holes mean %.1f%%   per-track |ratio-1| median %.3f   corr(track ratio, track dz) %.2f" % (
        c, np.median(ra), np.percentile(ra, 5), np.percentile(ra, 95), 100 * ho.mean(), np.median(np.abs(per[k] - 1)), np.corrcoef(per[k], dzr[k])[0, 1]))
print("sensor depth: failing tracks (median centre error >= 20 mm) against hand cover and holes")
r = rows["sensor"]; bad = [x for x in r if med(x["c"]) >= 20]; good = [x for x in r if med(x["c"]) < 20]
for name, L in (("good", good), ("bad", bad)):
    print("  %-4s n %4d  grasped %3d  mean hidden share %.2f  mean holes %.2f  track depth ratio median %.3f" % (
        name, len(L), sum(x["grasped"] for x in L), np.mean([x["occl"].mean() for x in L]), np.nanmean([np.nanmean(x["hole"]) for x in L]),
        np.nanmedian([np.nanmedian(x["ratio"]) for x in L])))
tr = {(x["seq"], x["obj"]): med(x["c"]) for x in rows["true"]}
print("  of the %d bad sensor tracks, %d are also bad with true depth" % (len(bad), sum(tr.get((x["seq"], x["obj"]), 0) >= 20 for x in bad)))
print("per object class: tracks, median centre error mm (true | sensor | metric3d | none), median rotation deg (true | sensor)")
for o in sorted({x["obj"] for x in rows["true"]}):
    L = {c: [x for x in rows[c] if x["obj"] == o] for c in conds}
    print("  %-22s %4d   %5.1f | %5.1f | %5.1f | %5.1f     %5.1f | %5.1f" % (
        o, len(L["true"]), *[med(np.concatenate([x["c"] for x in L[c]])) for c in conds], *[med(np.concatenate([x["rot"] for x in L[c]])) for c in ("true", "sensor")]))
