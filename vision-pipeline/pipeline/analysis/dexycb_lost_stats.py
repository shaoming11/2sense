"""DexYCB object pose: does a "lost" test with re-registration help? The table behind the
"lost test" results in the project doc.

    python pipeline/analysis/dexycb_lost_stats.py outputs/dexycb-pilot sensor sensor_lost_through sensor_lost_cover sensor_every true

The first condition is the baseline. Each condition is obj_pose_fp_<name>.npz in a video folder;
a condition written <method>:<name> reads obj_pose_<method>_<name>.npz (another pose method).
Only videos that have every condition are scored, and only frames where every condition gave a pose
for that object, so the rows are over the same frames. Printed per subject (03 is where the
thresholds were chosen, 04 is the test):
  grasped object after the lift (2 cm from where it started): frames, median centre error, share
      within 20 mm, tracks whose last 10 frames have a median over 100 mm, registrations (the
      first one included; one per track when there is no lost test)
  objects on the table: share within 20 mm, registrations
  the after-lift share against the baseline, with a 95% interval from resampling sequences
A condition run with --only_grasped has no table objects and shows "-" there.
"""
import glob, os, sys
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from eval_obj_pose import errors  # noqa: E402

root, conds = sys.argv[1], sys.argv[2:]


def fn(c):
    return "obj_pose_%s_%s.npz" % tuple(c.split(":")) if ":" in c else "obj_pose_fp_%s.npz" % c


rows = []
for d in sorted(glob.glob(root + "/*/")):
    if not all(os.path.exists(d + fn(c)) for c in conds):
        continue
    gt, og = np.load(d + "gt.npz"), np.load(d + "obj_gt.npz")
    po = {c: np.load(d + fn(c)) for c in conds}
    name = os.path.basename(d.rstrip("/")); T = po[conds[0]]["T_cam_obj"].shape[1]
    for i, oid in enumerate(og["obj_ids"]):
        Tg = og["obj_T_world"][i, :T]; held = str(oid) == str(gt["grasped"])
        have = [c for c in conds if np.isfinite(po[c]["T_cam_obj"][i]).any()]
        ok = (po[conds[0]]["vis_px"][i] >= 300) & np.isfinite(Tg).all((1, 2))
        for c in have:
            ok &= np.isfinite(po[c]["T_cam_obj"][i]).all((1, 2))
        if conds[0] not in have or not ok.any():
            continue
        pos = Tg[:, :3, 3]; moved = np.linalg.norm(pos - pos[0], axis=1) > 0.02
        first = int(np.argmax(moved)) if moved.any() else T
        base_ok = (po[conds[0]]["vis_px"][i] >= 300) & np.isfinite(Tg).all((1, 2)) & np.isfinite(po[conds[0]]["T_cam_obj"][i]).all((1, 2))
        fr = np.where(ok)[0]; r = dict(dropped=int(base_ok.sum() - ok.sum()), base=int(base_ok.sum()), subj=name.split("__")[0][-2:], seq=name.split("__")[1], held=held, after=fr >= first, c={}, re={})
        for c in have:
            r["c"][c] = errors(po[c]["T_cam_obj"][i][ok], Tg[ok], og["obj_points"][i][::4].astype(np.float64))["c"]
            r["re"][c] = int(po[c]["registered"][i].sum())        # registrations, the first one included
        rows.append(r)


def after_share(L, c):
    v = np.concatenate([x["c"][c][x["after"]] for x in L if c in x["c"]] or [np.zeros(0)])
    return v


rng = np.random.default_rng(0)
for s in sorted({x["subj"] for x in rows}):
    R = [x for x in rows if x["subj"] == s]; G = [x for x in R if x["held"]]; Tb = [x for x in R if not x["held"]]
    print("subject %s: tracks %d, grasped %d, on table %d; baseline frames left out because another condition had no pose: %d of %d" % (
        s, len(R), len(G), len(Tb), sum(x["dropped"] for x in R), sum(x["base"] for x in R)))
    print("  %-22s | grasped after lift: frames  median mm  <20mm  tracks ending >100mm  registrations | on table: frames  <20mm  registrations | gain in after-lift share vs %s (95%%)" % ("condition", conds[0]))
    seqs = sorted({x["seq"] for x in G})
    for c in conds:
        a = after_share(G, c); g = [x for x in G if c in x["c"]]
        end = sum(np.median(x["c"][c][-10:]) > 100 for x in g)
        tb = [x for x in Tb if c in x["c"]]
        tv = np.concatenate([x["c"][c] for x in tb]) if tb else np.zeros(0)
        line = "  %-22s | %6d  %6.1f  %5.1f%%  %3d of %3d  %5d | " % (c, len(a), np.median(a), 100 * (a < 20).mean(), end, len(g), sum(x["re"][c] for x in g))
        line += ("%6d  %5.1f%%  %5d | " % (len(tv), 100 * (tv < 20).mean(), sum(x["re"][c] for x in tb))) if len(tv) else "     -      -      - | "
        if c != conds[0]:
            byseq = {q: [x for x in g if x["seq"] == q and conds[0] in x["c"]] for q in seqs}
            diffs = []
            for _ in range(2000):
                L = [x for q in rng.choice(seqs, len(seqs)) for x in byseq[q]]
                diffs.append((after_share(L, c) < 20).mean() - (after_share(L, conds[0]) < 20).mean())
            L = [x for q in seqs for x in byseq[q]]
            line += "%+5.1f points (%+.1f to %+.1f)" % (100 * ((after_share(L, c) < 20).mean() - (after_share(L, conds[0]) < 20).mean()), *(100 * np.percentile(diffs, [2.5, 97.5])))
        print(line)
