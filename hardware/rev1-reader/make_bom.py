#!/usr/bin/env python3
"""Group bom_raw.json (written by gen_board.py) into fab/bom.csv."""
import collections, csv, json, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
bom = json.load(open(os.path.join(HERE, "bom_raw.json")))
g = collections.OrderedDict()
for ref, val, fp, note in bom:
    if ref.startswith("H") or (ref.startswith("TP") and "THT" not in fp):
        continue  # mounting holes and bare test pads need no part
    g.setdefault((val, fp, note), []).append(ref)
key = lambda r: (re.match(r"([A-Z]+)(\d+)", r).group(1), int(re.match(r"([A-Z]+)(\d+)", r).group(2)))
rows = []
for (val, fp, note), refs in g.items():
    refs = sorted(refs, key=key)
    rows.append([", ".join(refs) if len(refs) <= 6 else f"{refs[0]}..{refs[-1]}", len(refs), val, fp, note])
rows.append(["(for A1)", 2, "2x12 female pin socket, 2.54 mm pitch", "PinSocket 2x12 P2.54mm vertical",
             "the dev board plugs into these"])
os.makedirs(os.path.join(HERE, "fab"), exist_ok=True)
with open(os.path.join(HERE, "fab", "bom.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Reference", "Qty", "Value / part", "Footprint", "Note"])
    w.writerows(rows)
