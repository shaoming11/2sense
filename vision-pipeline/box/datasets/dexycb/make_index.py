"""Build a flat index of a DexYCB split, with the ground truth the eval needs.

Run where numpy and yaml exist (the HaWoR container has both):

    python /xray/box/datasets/dexycb/make_index.py --root /data/dexycb --out /work/dexycb/s0_test_index.npz

It follows the DexYCB toolkit's own ordering (dex_ycb.py) so that row i here is
sample i there: subjects in order, each subject's sequences sorted and filtered
by the split rule, then for each camera all frames. That makes the `id` column
valid as the toolkit's image id, which its evaluator expects.

If some subjects are not downloaded yet, pass --subjects to index only those
(a pilot). The ids are then NOT the toolkit's, and the file says so.

Only s0 is implemented: seen subjects, cameras and objects; test = subjects 03 to
10, every fifth sequence (index % 5 == 4).
"""
import argparse
import os
import sys

import numpy as np
import yaml

SUBJECTS = ['20200709-subject-01', '20200813-subject-02', '20200820-subject-03', '20200903-subject-04',
            '20200908-subject-05', '20200918-subject-06', '20200928-subject-07', '20201002-subject-08',
            '20201015-subject-09', '20201022-subject-10']
SERIALS = ['836212060125', '839512060362', '840412060917', '841412060263',
           '932122060857', '932122060861', '932122061900', '932122062010']
S0 = {
    "train": (list(range(10)), lambda i: i % 5 != 4),
    "val": ([0, 1], lambda i: i % 5 == 4),
    "test": ([2, 3, 4, 5, 6, 7, 8, 9], lambda i: i % 5 == 4),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--split", default="test", choices=sorted(S0))
    ap.add_argument("--subjects", default="", help="comma-separated subject numbers (e.g. 3,4) for a pilot")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    subject_ind, keep_seq = S0[args.split]
    partial = False
    if args.subjects:
        pick = sorted(int(x) - 1 for x in args.subjects.split(","))
        if not set(pick) <= set(subject_ind):
            sys.exit("subjects %s are not all in s0 %s" % (args.subjects, args.split))
        partial = pick != subject_ind
        subject_ind = pick

    intr = []
    for s in SERIALS:
        with open(os.path.join(args.root, "calibration", "intrinsics", "%s_640x480.yml" % s)) as f:
            text = f.read()
        # The file carries a "!!python/tuple" tag that only yaml's unsafe loaders accept.
        # The tuple (the depth-to-colour extrinsics) is not needed, so the tag is dropped.
        intr.append(yaml.safe_load(text.replace("!!python/tuple", ""))["color"])

    rows = []            # (sequence path, serial index, frame, mano side, grasped ycb id, its index)
    for si in subject_ind:
        subj = SUBJECTS[si]
        seqs = sorted(os.listdir(os.path.join(args.root, subj)))
        if len(seqs) != 100:
            sys.exit("%s has %d sequences, expected 100 (still unpacking?)" % (subj, len(seqs)))
        for q in [s for i, s in enumerate(seqs) if keep_seq(i)]:
            with open(os.path.join(args.root, subj, q, "meta.yml")) as f:
                meta = yaml.safe_load(f)
            side = 1 if meta["mano_sides"][0] == "right" else 0
            ycb = meta["ycb_ids"][meta["ycb_grasp_ind"]]
            for c in range(len(SERIALS)):
                for fr in range(meta["num_frames"]):
                    rows.append((os.path.join(subj, q), c, fr, side, ycb, meta["ycb_grasp_ind"]))

    n = len(rows)
    joint_3d = np.full((n, 21, 3), np.nan, dtype=np.float32)
    joint_2d = np.full((n, 21, 2), np.nan, dtype=np.float32)
    valid = np.zeros(n, dtype=bool)
    color = []
    for i, (seq, c, fr, _, _, _) in enumerate(rows):
        d = os.path.join(seq, SERIALS[c])
        color.append(os.path.join(d, "color_%06d.jpg" % fr))
        with np.load(os.path.join(args.root, d, "labels_%06d.npz" % fr)) as lab:
            j3 = lab["joint_3d"].reshape(21, 3)
            if not np.all(j3 == -1):                 # the toolkit's own "no hand label" test
                joint_3d[i] = j3
                joint_2d[i] = lab["joint_2d"].reshape(21, 2)
                valid[i] = True
        if i % 10000 == 0:
            print("  read %d / %d labels" % (i, n), flush=True)

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    np.savez_compressed(
        args.out,
        setup="s0", split=args.split, partial=partial,
        id=np.arange(n) if not partial else np.full(n, -1),
        color_file=np.array(color),
        sequence=np.array([r[0] for r in rows]),
        serial_index=np.array([r[1] for r in rows], dtype=np.int16),
        frame=np.array([r[2] for r in rows], dtype=np.int32),
        mano_side=np.array([r[3] for r in rows], dtype=np.int8),          # 0 left, 1 right
        ycb_grasp_id=np.array([r[4] for r in rows], dtype=np.int16),
        ycb_grasp_ind=np.array([r[5] for r in rows], dtype=np.int16),   # index into the label's pose_y
        fx=np.array([intr[r[1]]["fx"] for r in rows], dtype=np.float32),
        fy=np.array([intr[r[1]]["fy"] for r in rows], dtype=np.float32),
        ppx=np.array([intr[r[1]]["ppx"] for r in rows], dtype=np.float32),
        ppy=np.array([intr[r[1]]["ppy"] for r in rows], dtype=np.float32),
        joint_3d=joint_3d,       # metres, camera frame; NaN where there is no hand label
        joint_2d=joint_2d,       # pixels
        valid=valid,
    )
    videos = len({(r[0], r[1]) for r in rows})
    print("s0 %s%s: %d frames, %d with a hand label, %d videos, left %d / right %d frames" % (
        args.split, " (PARTIAL: ids are not the toolkit's)" if partial else "", n, int(valid.sum()), videos,
        sum(1 for r in rows if r[3] == 0), sum(1 for r in rows if r[3] == 1)))
    print("wrote", args.out)


if __name__ == "__main__":
    main()
