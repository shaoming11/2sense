"""Score the label rows over a sweep: one line per clip and the medians. Runs on a Mac.

    python pipeline/analysis/score_labels_sweep.py <folder of clip folders> [--actions action_segments.json]
        [--contacts none] [--program outputs/oakink2-program/program] [--gt_sub gt]

Each clip folder holds the label files and <gt_sub>/labels_gt.json and labels_gt.npz (box/datasets/oakink2/
make_label_gt.py). Calls eval_labels.py per clip; names by embedding, or with --llm_names from <actions>.names.json (map_names.py).
"""
import argparse, json, os, subprocess, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("folder"); ap.add_argument("--actions", default="action_segments.json")
    ap.add_argument("--contacts", default="none"); ap.add_argument("--program", default=""); ap.add_argument("--gt_sub", default="gt"); ap.add_argument("--llm_names", action="store_true"); ap.add_argument("--judge", action="store_true")
    a = ap.parse_args(); rows = []
    for c in sorted(os.listdir(a.folder)):
        d = os.path.join(a.folder, c)
        if not os.path.isfile(os.path.join(d, a.gt_sub, "labels_gt.json")):
            continue
        out = os.path.join(d, "label_scores_%s.json" % os.path.splitext(a.actions)[0])
        cmd = [sys.executable, os.path.join(HERE, "..", "eval_labels.py"), "--clip", d, "--gt", os.path.join(d, a.gt_sub),
               "--contacts", a.contacts, "--actions", a.actions, "--json", out] + (["--program", a.program] if a.program else []) + (["--llm_names"] if a.llm_names else []) + (["--judge"] if a.judge else [])
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        r = json.load(open(out))
        def get(prefix):
            v = [x for k, x in r.items() if k.startswith(prefix)]
            return float(v[0].split()[0]) if v else np.nan
        rows.append((c, get("L.2 action segments, no names, F1@0.25"), get("L.2 action segments, no names, F1@0.50"), get("L.2 action names"),
                     get("L.1 contact frames"), get("L.2 action names, judged")))
        print("%-26s F1@0.25 %.2f  F1@0.5 %.2f  names %.2f  judged %.2f" % (rows[-1][:4] + rows[-1][5:]))
    A = np.array([r[1:4] + r[5:] for r in rows], float)
    print("%d clips: median F1@0.25 %.2f, F1@0.5 %.2f, names %.2f, judged %.2f; F1@0.25 >= 0.6 on %d, names >= 0.5 on %d, judged >= 0.5 on %d" % (
        len(A), *np.nanmedian(A, 0), (A[:, 0] >= 0.6).sum(), (A[:, 2] >= 0.5).sum(), (A[:, 3] >= 0.5).sum()))


if __name__ == "__main__":
    main()
