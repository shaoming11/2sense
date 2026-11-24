#!/usr/bin/env python3
"""Parts list of the forearm board, from plan.json. No prices or stock: none were checked."""
import collections, csv, json, pathlib
HERE = pathlib.Path(__file__).resolve().parent
plan = json.loads((HERE / "plan.json").read_text())
val = {}
for p in plan["pads"]:
    if p.get("value"): val[p["ref"]] = p["value"]
for q in plan["parts"]: val[q["ref"]] = q["value"]
groups = collections.defaultdict(list)
for ref, v in val.items(): groups[v].append(ref)
NOTE = {"THD0515-32CL-SN": "32 pin 0.5 mm FFC socket, bottom contact, LCSC C283153 [src]", "THD0515-16CL-SN": "16 pin, same series; LCSC number not looked up",
        "THD0515-08CL-SN": "8 pin, same series, LCSC C283141 [src]; stock not checked", "74HC595 TSSOP-16": "e.g. SN74HC595PWR (TI, active) [src]",
        "74HC4067 TSSOP-24": "e.g. CD74HC4067PWR (TI, active) or 74HC4067PW [src]", "10k (value open)": "0402 sense pulldown; value set after the Velostat measurement",
        "10k": "0402, output-enable pull-up", "100n": "0402, one per chip", "10u": "0603, bulk"}
key = lambda r: (r.rstrip("0123456789"), int("".join(c for c in r if c.isdigit()) or 0))
with open(HERE / "fab/bom.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["References", "Qty", "Part", "Note"])
    for v, refs in sorted(groups.items(), key=lambda kv: key(sorted(kv[1], key=key)[0])):
        refs = sorted(refs, key=key); w.writerow([" ".join(refs) if len(refs) <= 8 else f"{refs[0]}..{refs[-1]}", len(refs), v, NOTE.get(v, "")])
    w.writerow(["(for A1)", 2, "2x12 female pin socket, 2.54 mm", "the WeAct STM32G431CBU6 board plugs into these (top face)"])
print("fab/bom.csv written:", {v: len(r) for v, r in groups.items()})
