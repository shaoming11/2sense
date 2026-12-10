"""Helpers shared by the label rows (L.1 contact segments, L.2 action segments) and their scorer."""
import numpy as np


def runs(x):
    """Inclusive (start, end) of each run of True in a 1-D bool array."""
    x = np.asarray(x, bool)
    if not x.any():
        return []
    d = np.diff(np.r_[0, x.astype(int), 0])
    return list(zip(np.where(d == 1)[0], np.where(d == -1)[0] - 1))


def smooth_runs(x, min_len):
    """Merge runs (of True or of False) shorter than min_len into their neighbours, shortest first."""
    x = np.asarray(x, bool).copy()
    if min_len <= 1 or len(x) == 0:
        return x
    while True:
        b = np.r_[0, np.where(np.diff(x.astype(int)) != 0)[0] + 1, len(x)]
        lens = np.diff(b)
        inner = [i for i in range(len(lens)) if lens[i] < min_len and 0 < i < len(lens) - 1]   # runs at either end are kept
        if not inner:
            return x
        i = min(inner, key=lambda i: lens[i])
        x[b[i]:b[i + 1]] = ~x[b[i]]


def label_runs(lab):
    """Inclusive (start, end, value) of each run of equal values in a 1-D int array."""
    lab = np.asarray(lab)
    if not len(lab):
        return []
    b = np.r_[0, np.where(np.diff(lab) != 0)[0] + 1, len(lab)]
    return [(int(b[i]), int(b[i + 1] - 1), lab[b[i]]) for i in range(len(b) - 1)]


def seg_iou(a, b):
    i = min(a[1], b[1]) - max(a[0], b[0]) + 1
    return max(i, 0) / float(max(a[1], b[1]) - min(a[0], b[0]) + 1)


def seg_f1(pred, true, thr):
    """Segment F1 at an IoU threshold, one-to-one greedy matching by IoU (temporal action segmentation's F1@k,
    here with no class check: boundaries only). pred and true are lists of (start, end)."""
    pairs = sorted(((seg_iou(p, t), i, j) for i, p in enumerate(pred) for j, t in enumerate(true)), reverse=True)
    up, ut, tp = set(), set(), 0
    for iou, i, j in pairs:
        if iou < thr:
            break
        if i in up or j in ut:
            continue
        up.add(i); ut.add(j); tp += 1
    p = tp / max(len(pred), 1); r = tp / max(len(true), 1)
    return 2 * p * r / max(p + r, 1e-9), tp


def boundary_error(pred, true):
    """Median frames from each true boundary (starts and ends) to the nearest predicted one; None if either has none."""
    tb = [x for s, e in true for x in (s, e)]; pb = np.array([x for s, e in pred for x in (s, e)])
    if not tb or not len(pb):
        return None
    return float(np.median([np.abs(pb - x).min() for x in tb]))


def close_gaps(x, gap):
    """Fill runs of False shorter than gap that lie between two runs of True. Outer edges are not moved."""
    x = np.asarray(x, bool).copy()
    r = runs(x)
    for (s0, e0), (s1, e1) in zip(r[:-1], r[1:]):
        if s1 - e0 - 1 < gap:
            x[e0 + 1:s1] = True
    return x


def drop_short(x, n):
    """Remove runs of True shorter than n frames."""
    x = np.asarray(x, bool).copy()
    for s, e in runs(x):
        if e - s + 1 < n:
            x[s:e + 1] = False
    return x
