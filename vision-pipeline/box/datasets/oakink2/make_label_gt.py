"""Ground truth for the label rows (L.1 contact segments, L.2 action segments) of one OakInk2 sequence.

    python box/datasets/oakink2/make_label_gt.py --gt <folder with gt.npz and obj_gt.npz> \
        --program <folder holding program_info/ and desc_info/> [--out <folder>] [--thr 0.010] [--min_len 3]

Actions come from OakInk2's own annotation (program.tar on the dataset's Hugging Face page, fetched by
fetch_program.sh): per segment a frame interval for each hand (or none), the primitive each hand does
("hold", "heat_test_tube", ...; 69 names over the 627 sequences), the objects (dataset ids, the same
ids as obj_gt.npz) and a one-line English description. The intervals are in the dataset's frame ids,
the same ids as gt.npz's frame_ids (video frame i shows frame id frame_ids[i]), so a video frame is in
a segment when its id falls inside the interval. Frames no segment covers are "none".

Contact is not annotated in OakInk2. It is drawn from the true hands and true object meshes with the
rule row 5.5 is scored by: a hand is in contact on a frame when any fingertip is within --thr of the
object's surface. Runs shorter than --min_len frames (either way) are merged into their neighbours,
so a fingertip grazing the threshold does not make a segment. Each segment carries the touched object.

Writes <out>/labels_gt.json:
    {"sequence", "n_frames", "fps",
     "actions":  [{"hand": "left"|"right", "start", "end" (video frames, inclusive), "primitive",
                   "objects": [ids], "desc", "interaction_mode"}],
     "contacts": [{"hand", "start", "end", "object": id}],
     "contact_rule": {...}}
and <out>/labels_gt.npz: action (2, T) index into action_names (0 = none), action_names,
contact (2, T) bool, contact_obj (2, T) index into obj_ids (-1 none), obj_ids.
"""
import argparse, ast, json, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "pipeline"))
import contact_labels as cl  # noqa: E402
from label_common import runs, smooth_runs  # noqa: E402

HANDS = ("left", "right")


def find(folder, seq):
    hits = [f for f in os.listdir(folder) if f.startswith(seq)]
    if len(hits) != 1:
        sys.exit("%s: %d files for %s" % (folder, len(hits), seq))
    with open(os.path.join(folder, hits[0])) as f:
        return json.load(f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gt", required=True); ap.add_argument("--program", required=True); ap.add_argument("--out", default="")
    ap.add_argument("--thr", type=float, default=0.010); ap.add_argument("--min_len", type=int, default=3)
    a = ap.parse_args(); out = a.out or a.gt
    gt = np.load(os.path.join(a.gt, "gt.npz"), allow_pickle=True); og = np.load(os.path.join(a.gt, "obj_gt.npz"), allow_pickle=True)
    seq = str(gt["sequence"]); fid = gt["frame_ids"]; T = len(fid); fps = float(gt["fps"])
    prog = find(os.path.join(a.program, "program_info"), seq); desc = find(os.path.join(a.program, "desc_info"), seq)

    names = ["none"]; act = np.zeros((2, T), int); actions = []
    for key, v in prog.items():
        ivs = ast.literal_eval(key)                                   # (left interval or None, right interval or None)
        for h, iv in enumerate(ivs):
            if iv is None:
                continue
            prim = v["primitive_" + ("lh", "rh")[h]] or v["primitive"]
            objs = v["obj_list_" + ("lh", "rh")[h]] or v["obj_list"]
            on = np.where((fid >= iv[0]) & (fid <= iv[1]))[0]
            if not len(on):
                continue
            if prim not in names:
                names.append(prim)
            act[h, on] = names.index(prim)
            actions.append(dict(hand=HANDS[h], start=int(on[0]), end=int(on[-1]), primitive=prim, objects=list(objs or []),
                                desc=desc.get(key, {}).get("seg_desc", ""), interaction_mode=v["interaction_mode"]))
    actions.sort(key=lambda s: (s["start"], s["hand"]))

    G = gt["cam_T_cam_world"]
    tips = np.einsum("tij,htnj->htni", G[:, :3, :3], gt["hand_joints_world"][:, :, cl.TIPS]) + G[None, :, None, :3, 3]
    d, who = cl.tip_dists(tips, np.einsum("tij,otjk->otik", G, og["obj_T_world"]), og["obj_points"])
    con = np.zeros((2, T), bool); cobj = np.full((2, T), -1); contacts = []
    for h in (0, 1):
        raw = np.isfinite(d[h]).all(1) & (np.nan_to_num(d[h], nan=1.0) < a.thr).any(1)
        con[h] = smooth_runs(raw, a.min_len)
        for s, e in runs(con[h]):
            ob = who[h, s:e + 1]; ob = ob[ob >= 0]
            k = int(np.bincount(ob).argmax()) if len(ob) else -1
            cobj[h, s:e + 1] = k
            contacts.append(dict(hand=HANDS[h], start=int(s), end=int(e), object=str(og["obj_ids"][k]) if k >= 0 else None))
    contacts.sort(key=lambda s: (s["start"], s["hand"]))

    rule = dict(thr_m=a.thr, min_len=a.min_len, what="any fingertip within thr of the true object surface, true hand and object poses")
    with open(os.path.join(out, "labels_gt.json"), "w") as f:
        json.dump(dict(sequence=seq, n_frames=T, fps=fps, actions=actions, contacts=contacts, contact_rule=rule), f, indent=1)
    np.savez_compressed(os.path.join(out, "labels_gt.npz"), action=act, action_names=np.array(names), contact=con, contact_obj=cobj, obj_ids=og["obj_ids"])
    print("%s: %d frames, %d action segments (%d names), %d contact segments; frames with an action L %d%% R %d%%, in contact L %d%% R %d%%" % (
        seq[:40], T, len(actions), len(names) - 1, len(contacts), 100 * (act[0] > 0).mean(), 100 * (act[1] > 0).mean(), 100 * con[0].mean(), 100 * con[1].mean()))


if __name__ == "__main__":
    main()
