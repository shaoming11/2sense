#!/usr/bin/env python3
"""Check that the sensor pads and the reader circuit fit each other, line by line.

Usage: python3 hardware/glove-model/interface_check.py
Reads the generated pad bundles in hardware/fpc/build/ and the bench board's pin map
(hardware/rev1-reader/pinmap.json). Writes out/taxel_map.json: for every taxel on the hand,
which drive line and which sense input reads it, under the agreed glove-board wiring.
Exits 1 if a check fails.
"""
import csv, io, json, pathlib, sys, zipfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
BUILD = ROOT / "hardware/fpc/build"
OUT = pathlib.Path(__file__).resolve().parent / "out"

# Which design each pad on the hand uses, and where its sense tail lands (agreed 2026-11-23, design doc 4.13 / 8.3):
# palm on mux A (inputs 0-15), thumb and index on B, middle and ring on C, little on D.
HAND = [("palm", "palm", 0), ("thumb", "finger_long", 16), ("index", "finger_long", 24), ("middle", "finger_long", 32), ("ring", "finger_long", 40), ("little", "finger_short", 48)]
CONNECTOR = {32: "THD0515-32CL-SN", 16: "FFC05001-16SBB124W5M", 8: None}          # 8 pin part not chosen
NEED = {32: dict(contact_len=4.0), 16: dict(contact_len=3.0)}   # src: generator profile, connector drawings. No 8 pin part is chosen, so nothing to check an 8 pin tail against

fails, notes = [], []
def check(ok, msg):
    print(("  ok   " if ok else "  FAIL ") + msg)
    if not ok: fails.append(msg)


def load(design):
    z = zipfile.ZipFile(BUILD / f"{design}__project_review_bundle.zip")
    pins = list(csv.DictReader(io.StringIO(z.read("pinout.csv").decode())))
    lay = json.loads(z.read("derived-layout.json"))
    boards = lay["boards"] if isinstance(lay["boards"], list) else list(lay["boards"].values())
    val = json.loads(z.read("validation.json")); man = json.loads(z.read("manifest.json"))
    return dict(pins=pins, boards=boards, ok=val["ok"] and not val["errors"], build=man["build_id"])


def main():
    OUT.mkdir(exist_ok=True)
    designs = {d: load(d) for d in sorted({d for _, d, _ in HAND})}
    summary = json.loads((BUILD / "summary.json").read_text())

    print("1. Pad designs")
    for d, x in designs.items():
        check(x["ok"], f"{d}: generator validation passes ({x['build']})")
        check(summary[d]["build_id"] == x["build"], f"{d}: bundle matches summary.json")

    print("2. Each tail against its connector")
    tails = {}
    for d, x in designs.items():
        for b in x["boards"]:
            t = b["tail"]; n = t["connector_pins"]; used = t["connector_channels"]
            role = "drive" if n == 32 else "sense"
            tails[(d, role)] = dict(pins=n, used=used, stack=b["id"].split("_")[0], length=t["length_mm"], width=t["width_mm"])
            check(abs(t["width_mm"] - 0.5 * (n + 1)) < 1e-6, f"{d} {role}: {n} pin tail is {t['width_mm']} mm wide = 0.5 x ({n}+1)")
            check(abs(t["connector_pitch_mm"] - 0.5) < 1e-9 and abs(t["contact_width_mm"] - 0.3) < 1e-9, f"{d} {role}: 0.5 mm pitch, 0.3 mm contacts")
            if n in NEED: check(t["contact_length_mm"] >= NEED[n]["contact_len"], f"{d} {role}: contacts {t['contact_length_mm']} mm long, connector needs {NEED[n]['contact_len']}")
            else: print(f"  --   {d} {role}: contact length and fit NOT CHECKED, no {n} pin connector part is chosen"); notes.append(f"{n} pin tails ({d}): no connector part chosen, fit unchecked")

    print("3. Line counts against the circuit (32 drive lines, 64 sense inputs)")
    drive_load = {k: 0 for k in range(1, 33)}; sense_owner = {}; taxels = []; per_pad = {}
    for pad, d, base in HAND:
        pins = designs[d]["pins"]
        role_of = {r: ("drive" if tails[(d, "drive")]["pins"] == 32 and sum(1 for p in pins if p["role"] == r) == 32 else "sense") for r in {p["role"] for p in pins}}
        dr = [(int(p["pin"]), int(p["logical_index"])) for p in pins if role_of[p["role"]] == "drive" and p["logical_index"]]
        se = [(int(p["pin"]), int(p["logical_index"])) for p in pins if role_of[p["role"]] == "sense" and p["logical_index"]]
        for pin, line in se:
            sns = base + pin - 1
            check(sns not in sense_owner, f"{pad}: sense input {sns} free") if sns in sense_owner else None
            sense_owner[sns] = pad
        for dpin, dline in dr:
            for spin, sline in se:
                taxels.append(dict(pad=pad, drive_line_on_pad=dline, sense_line_on_pad=sline, SC=dpin, SNS=base + spin - 1, mux="ABCD"[(base + spin - 1) // 16], channel=(base + spin - 1) % 16))
            drive_load[dpin] += len(se)
        per_pad[pad] = dict(design=d, drive_lines=len(dr), sense_lines=len(se), taxels=len(dr) * len(se), sense_inputs=f"{base}-{base + len(se) - 1}")
    for pad, v in per_pad.items(): print(f"       {pad:7s} {v['design']:12s} {v['drive_lines']:2d} drive x {v['sense_lines']:2d} sense = {v['taxels']:4d} taxels, sense inputs {v['sense_inputs']}")
    check(len(sense_owner) == 56 and max(sense_owner) <= 63, f"56 sense inputs used of 64, none shared between pads (highest {max(sense_owner)})")
    check(len({(t['SC'], t['SNS']) for t in taxels}) == len(taxels), f"every taxel has its own (drive line, sense input) pair: {len(taxels)} taxels")
    check(len(taxels) == sum(summary[d]["taxels"] for _, d, _ in HAND), "taxel count matches the pad summaries")
    used_sc = [k for k, v in drive_load.items() if v]
    check(len(used_sc) == 32, "all 32 drive lines are used by at least one pad")
    print(f"       taxels on one drive line: most {max(drive_load.values())} (lines {min(k for k, v in drive_load.items() if v == max(drive_load.values()))}-{max(k for k, v in drive_load.items() if v == max(drive_load.values()))}), fewest {min(drive_load.values())}")

    print("4. Which way up each tail reaches the board. Worked out, not measured: it follows from the mounting rule\n       (generator-bottom sheet against the glove) and the fold counts typed in below.")
    FOLDS = {"palm": 0, "thumb": 1, "index": 1, "middle": 1, "ring": 1, "little": 1}
    faces = {}
    for pad, d, _ in HAND:
        for role in ("drive", "sense"):
            # bottom sheet: copper faces away from the hand; each fold turns it over. Copper toward the hand = contacts down.
            copper_away = (tails[(d, role)]["stack"] == "bottom") ^ (FOLDS[pad] % 2 == 1)
            faces[(pad, role)] = "up" if copper_away else "down"
    check(all(faces[(p, "drive")] == "down" for p, _, _ in HAND), "all six drive tails arrive contacts-down: bottom-contact sockets on the top face")
    check(all(faces[(p, "sense")] == "up" for p, _, _ in HAND), "all six sense tails arrive contacts-up: sockets on the underside")

    print("5. The bench board that exists (hardware/rev1-reader), for comparison")
    pm = json.loads((ROOT / "hardware/rev1-reader/pinmap.json").read_text())
    conns = {}
    for s in pm["sense"]: conns.setdefault(s["connector"], []).append(s["pin"])
    n32 = len({k for k in pm["drive"][0] if k.endswith("_pin")}); n16 = sum(1 for c in conns.values() if len(c) == 16)
    need = {32: 6, 16: 1, 8: 5}
    print(f"       it has {n32} sockets of 32 pin and {n16} of 16 pin; the hand needs {need[32]} of 32 pin, {need[16]} of 16 pin, {need[8]} of 8 pin")
    check(n32 >= need[32] and n16 >= need[16] and False, "bench board can take the whole hand") if False else print("  --   bench board cannot take the whole hand: too few 32 pin sockets and no 8 pin sockets (known; it will not be ordered)")

    (OUT / "taxel_map.json").write_text(json.dumps(dict(note="Glove-board wiring as agreed 2026-11-23: every 32 pin socket wired pin n = drive line SC n; sense as listed. If a tail goes into its socket the other way round, its pin order reverses; regenerate with that pad reversed.",
        pads=per_pad, faces={f"{p} {r}": v for (p, r), v in faces.items()}, drive_line_load=drive_load, taxels=taxels), indent=0))
    print("\nnotes:"); [print("  -", n) for n in sorted(set(notes))]
    print("\n" + ("FAILED: " + "; ".join(fails) if fails else "all checks passed"))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
