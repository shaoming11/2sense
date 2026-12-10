"""Score the label rows against OakInk2 truth (box/datasets/oakink2/make_label_gt.py). Runs on a Mac.

    python pipeline/eval_labels.py --clip <run folder> --gt <folder with labels_gt.json, gt.npz, obj_gt.npz>
        [--contacts contact_segments.json] [--actions action_segments.json] [--program <OakInk2 program folder>]
        [--json out.json]

L.1 contact segments, per hand, pooled over both hands:
    frame precision / recall / F1 (the 5.5 numbers, after smoothing);
    segment F1 at IoU 0.25 and 0.5 (one-to-one matching, boundaries only);
    grasp and release timing: median frames from each true start or end to the nearest estimated one;
    object right: share of matched segments whose found object is the true one (found objects are tied to
    true ones by the nearest centre over the clip, median distance under 0.10 m, from obj_pose_s6.npz).
L.2 action segments, per hand, pooled:
    boundaries with no names: segment F1 at IoU 0.1, 0.25 and 0.5 against the true segments (frames with
    no action are not a segment), and the median boundary error in frames;
    names: each estimated segment is mapped to one of OakInk2's 69 primitives, and frame accuracy is the share
    of truly labelled frames whose mapped name equals the true primitive. Default mapping: the nearest primitive by
    sentence embedding against the dataset's own descriptions (--program; needs sentence-transformers). With
    --llm_names, a language model's choice (<actions file>.names.json, box/components/vlm/map_names.py). The
    labeller never sees the list either way. Read the name number with care: on the 16 sweep 3 clips the same
    labeller output scores 0.35 (embedding), 0.23 (model names freely) and 0.10 (model picks a number), with
    ceilings (truth fed back in) of 0.84 and 0.81. The mapping onto 69 dataset names is itself that noisy.
    --judge adds a second name number with no list: for each true segment, a language model says whether the
    best-overlapping estimate describes the same action (box/components/vlm/judge_names.py); the share of true
    action frames covered by an estimate judged same.
"""
import argparse, glob, json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from label_common import runs, seg_f1, boundary_error  # noqa: E402

HANDS = ("left", "right")


def segs(lst, hand):
    return [(s["start"], s["end"]) for s in lst if s["hand"] == hand]


def object_map(run, gt_dir):
    """found index -> true object id, by nearest centre (camera frame), median over frames both exist."""
    p = os.path.join(run, "obj_pose_s6.npz")
    if not os.path.exists(p):
        return {}
    P = np.load(p)["T_cam_obj"][:, :, :3, 3]
    gt = np.load(os.path.join(gt_dir, "gt.npz")); og = np.load(os.path.join(gt_dir, "obj_gt.npz"), allow_pickle=True)
    C = np.einsum("tij,otjk->otik", gt["cam_T_cam_world"], og["obj_T_world"])[:, :, :3, 3]
    n = min(P.shape[1], C.shape[1]); m = {}
    for i in range(len(P)):
        d = [np.nanmedian(np.linalg.norm(P[i, :n] - C[j, :n], axis=1)) for j in range(len(C))]
        if np.isfinite(d).any() and np.nanmin(d) < 0.10:
            m[i] = str(og["obj_ids"][int(np.nanargmin(d))])
    return m


def prototypes(program):
    """primitive -> list of English descriptions, from every sequence's desc_info."""
    out = {}
    for f in glob.glob(os.path.join(program, "program_info", "*.json")):
        pi = json.load(open(f)); di = json.load(open(f.replace("program_info", "desc_info")))
        for k, v in pi.items():
            for prim in {v["primitive"], v.get("primitive_lh"), v.get("primitive_rh")} - {None}:
                d = di.get(k, {}).get("seg_desc", "")
                if d and prim == v["primitive"]:
                    out.setdefault(prim, set()).add(d)
                out.setdefault(prim, set()).add(prim.replace("_", " "))
    return {k: sorted(v) for k, v in out.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clip", required=True); ap.add_argument("--gt", required=True)
    ap.add_argument("--contacts", default="contact_segments.json"); ap.add_argument("--actions", default="action_segments.json")
    ap.add_argument("--program", default=""); ap.add_argument("--json", default="")
    ap.add_argument("--judge", action="store_true", help="also score names with <actions>.judge.json from judge_names.py (pairwise same-action judge)")
    ap.add_argument("--llm_names", action="store_true", help="map names with <actions>.names.json from map_names.py instead of embeddings")
    a = ap.parse_args()
    G = json.load(open(os.path.join(a.gt, "labels_gt.json"))); T = G["n_frames"]; rows = {}

    def row(k, v, bar=""):
        rows[k] = v; print("%-58s %-28s %s" % (k, v if isinstance(v, str) else json.dumps(v), bar))

    cp = os.path.join(a.clip, a.contacts)
    if os.path.exists(cp):
        E = json.load(open(cp)); om = object_map(a.clip, a.gt)
        tp = fp = fn = 0; bt = []; right = tot = 0
        F = {0.25: [0, 0, 0], 0.5: [0, 0, 0]}
        for h in HANDS:
            ts, es = segs(G["contacts"], h), segs(E["contacts"], h)
            tm = np.zeros(T, bool); em = np.zeros(T, bool)
            for s, e in ts: tm[s:e + 1] = True
            for s, e in es: em[s:e + 1] = True
            tp += (tm & em).sum(); fp += (~tm & em).sum(); fn += (tm & ~em).sum()
            for k in F:
                _, m = seg_f1(es, ts, k); F[k][0] += m; F[k][1] += len(es); F[k][2] += len(ts)
            b = boundary_error(es, ts)
            if b is not None: bt.append(b)
            for t in [s for s in G["contacts"] if s["hand"] == h]:
                best = max([s for s in E["contacts"] if s["hand"] == h], default=None,
                           key=lambda s: min(s["end"], t["end"]) - max(s["start"], t["start"]))
                if best is not None and min(best["end"], t["end"]) >= max(best["start"], t["start"]):
                    tot += 1; right += int(om.get(best.get("object", -1)) == t["object"])
        p, r = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
        row("L.1 contact frames: precision / recall / F1", "%.2f / %.2f / %.2f" % (p, r, 2 * p * r / max(p + r, 1e-9)), "bar F1 0.7")
        for k, (m, ne, nt) in F.items():
            pp, rr = m / max(ne, 1), m / max(nt, 1)
            row("L.1 contact segments F1@%.2f (est %d, true %d)" % (k, F[k][1], F[k][2]), "%.2f" % (2 * pp * rr / max(pp + rr, 1e-9)), "bar F1@0.5 0.7" if k == 0.5 else "")
        row("L.1 grasp/release timing, median frames off (per hand)", " ".join("%.0f" % b for b in bt) or "n/a", "bar 5 frames")
        row("L.1 touched object right, of true segments overlapped", "%d of %d" % (right, tot), "")

    ap_ = os.path.join(a.clip, a.actions)
    if os.path.exists(ap_):
        E = json.load(open(ap_)); F = {0.1: [0, 0, 0], 0.25: [0, 0, 0], 0.5: [0, 0, 0]}; bt = []
        for h in HANDS:
            ts, es = segs(G["actions"], h), segs(E["actions"], h)
            for k in F:
                _, m = seg_f1(es, ts, k); F[k][0] += m; F[k][1] += len(es); F[k][2] += len(ts)
            b = boundary_error(es, ts)
            if b is not None: bt.append(b)
        for k, (m, ne, nt) in F.items():
            pp, rr = m / max(ne, 1), m / max(nt, 1)
            row("L.2 action segments, no names, F1@%.2f (est %d, true %d)" % (k, ne, nt), "%.2f" % (2 * pp * rr / max(pp + rr, 1e-9)), "bar F1@0.25 0.6" if k == 0.25 else "")
        row("L.2 action boundary, median frames off (per hand)", " ".join("%.0f" % b for b in bt) or "n/a", "")
        side = ap_ + ".names.json"                      # language-model mapping (box/components/vlm/map_names.py), only with --llm_names
        mapper = None
        if a.llm_names and os.path.exists(side):
            llm = json.load(open(side)); idx = {id(s): k for k, s in enumerate(E["actions"])}
            mapper, how = (lambda s: llm[idx[id(s)]]), "language-model mapping"
        elif a.program:
            try:
                from sentence_transformers import SentenceTransformer
                pro = prototypes(a.program); keys = sorted(pro)
                st = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
                pe = [st.encode(pro[k], normalize_embeddings=True) for k in keys]

                def mapper(s):
                    v = st.encode([s.get("desc") or s.get("verb", "")], normalize_embeddings=True)[0]
                    return keys[int(np.argmax([float((p @ v).max()) for p in pe]))]
                how = "embedding mapping"
            except ImportError:
                print("no names file and sentence-transformers not installed: name accuracy left out")
        if mapper is not None:
            lab = np.load(os.path.join(a.gt, "labels_gt.npz")); names = list(lab["action_names"]); hit = n = 0; mapped = []
            for h, hn in enumerate(HANDS):
                est = np.full(T, "", object)
                for s in [s for s in E["actions"] if s["hand"] == hn]:
                    k = mapper(s); est[s["start"]:s["end"] + 1] = k
                    mapped.append((hn, s["start"], s["end"], s.get("desc") or s.get("verb", ""), k))
                on = lab["action"][h] > 0
                hit += sum(est[t] == names[lab["action"][h][t]] for t in np.where(on)[0]); n += on.sum()
            row("L.2 action names, frame accuracy on labelled frames (%s)" % how, "%.2f (%d frames)" % (hit / max(n, 1), n), "bar 0.5")
            rows["mapped"] = [list(map(str, m)) for m in mapped]
        for jp, lab_ in ((ap_ + ".judgeseq.json", "L.2 action names, judged same with finer steps allowed"),):
            if a.judge and os.path.exists(jp):
                J = json.load(open(jp)); hit = n = 0
                for o in J:
                    t = G["actions"][o["true"]]; n += t["end"] - t["start"] + 1
                    if o["same"]:
                        cov = np.zeros(T, bool)
                        for jj in o.get("ests") or ([o["est"]] if o["est"] is not None else []):
                            e = E["actions"][jj]; cov[e["start"]:e["end"] + 1] = True
                        hit += cov[t["start"]:t["end"] + 1].sum()
                row(lab_, "%.2f (%d of %d segments)" % (hit / max(n, 1), sum(o["same"] for o in J), len(J)), "")
        jp = ap_ + ".judge.json"
        if a.judge and os.path.exists(jp):
            J = json.load(open(jp)); hit = n = 0
            for o in J:
                t = G["actions"][o["true"]]; n += t["end"] - t["start"] + 1
                if o["same"] and o["est"] is not None:
                    e = E["actions"][o["est"]]; hit += max(0, min(t["end"], e["end"]) - max(t["start"], e["start"]) + 1)
            row("L.2 action names, judged same, share of true action frames", "%.2f (%d frames; %d of %d segments)" % (
                hit / max(n, 1), n, sum(o["same"] for o in J), len(J)), "bar 0.5")
    if a.json:
        json.dump(rows, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
