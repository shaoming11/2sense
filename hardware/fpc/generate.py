#!/usr/bin/env python3
"""Build the hand-pad FPCs from designs/*.json with flexitac-gen.

Usage: python3 hardware/fpc/generate.py
Needs references/ (run scripts/fetch_refs.sh). Writes Gerber ZIPs, previews,
summary.json and 1:1 A4 print sheets (SVG, plus PDF if rsvg-convert is
installed) to hardware/fpc/build/.
"""
import json, pathlib, shutil, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
GEN = HERE.parents[1] / "references/FlexiTac/flexitac-gen"
sys.path.insert(0, str(GEN))
from engine import generate_design  # noqa: E402
from exporters import build_exports  # noqa: E402
from engine.profile import load_profile  # noqa: E402

# The generator caps tails at 200 mm (its own setting; its fab outline limit is 234 x 490 mm). The forearm board needs up to
# 300 mm, so the cap is lifted here, in a copy of the profile, without touching references/. [src: profile jlc_fpc_surface_v1]
TAIL_CAP_MM = 320.0

BUILD = HERE / "build"
# how many of each pad one hand needs, and which digits
USE = {"finger_long": (3, "index, middle, ring"), "thumb": (1, "thumb"), "finger_short": (1, "little"), "palm": (1, "palm")}


def ring_path(pts, ox, oy, h):
    return "M" + " L".join(f"{ox + x:.2f},{oy + h - y:.2f}" for x, y in pts) + " Z"


def main():
    BUILD.mkdir(exist_ok=True)
    summary, sheets = {}, []
    for f in sorted((HERE / "designs").glob("*.json")):
        key = f.stem
        design = json.loads(f.read_text()); prof = load_profile(design["template_id"]); prof["limits"]["maximum_tail_length_mm"] = TAIL_CAP_MM
        r = generate_design(design, profile=prof)
        if not r["ok"]:
            sys.exit(f"{key}: " + "; ".join(e["code"] + " " + e["message"] for e in r["validation"]["errors"]))
        m = r["design"]["matrix"]
        s = {"qty_per_hand": USE[key][0], "digits": USE[key][1], "rows": m["rows"], "columns": m["columns"],
             "taxels": m["rows"] * m["columns"], "build_id": r["manifest"].get("build_id"),
             "warnings": [w["code"] for w in r["validation"]["warnings"]], "boards": {}}
        for role, b in r["boards"].items():
            g = b["grid_registration"]["active_region"]
            t = b["tail"]
            s["boards"][role] = {
                "id": b["id"], "outline_mm": [round(b["metrics"]["outline_width_mm"], 2), round(b["metrics"]["outline_height_mm"], 2)],
                "field_mm": [round(g["width"], 2), round(g["height"], 2)],
                "field_origin_mm": [round(g["x"], 2), round(g["y"], 2)],
                "tail_length_mm": t["length_mm"], "tail_width_mm": t["width_mm"],
                "pins": t["connector_pins"], "channels": t["connector_channels"],
                "drc_all_checks_passed": b["verification"]["all_checks_passed"],
            }
            (BUILD / f"{key}_{role}.svg").write_text(b["svg"])
            sheets.append((key, role, b))
        for name, blob in build_exports(r).items():
            out = BUILD / (f"{key}__{name}".removesuffix("_zip") + ".zip")
            out.write_bytes(blob if isinstance(blob, bytes) else blob["bytes"])
        summary[key] = s
    (BUILD / "summary.json").write_text(json.dumps(summary, indent=2))

    # 1:1 print sheets, A4, mm units: outline + taxel field of the drive-side board, one copy per pad on the hand.
    def sheet(name, placed):
        W, H, parts = 210.0, 297.0, []  # A4
        for key, b, ox, oy in placed:
            h = b["metrics"]["outline_height_mm"]
            g = b["grid_registration"]["active_region"]
            parts.append(f'<path d="{ring_path(b["outline"]["points"], ox, oy, h)}" fill="none" stroke="black" stroke-width="0.2"/>')
            parts.append(f'<rect x="{ox + g["x"]:.2f}" y="{oy + h - g["y"] - g["height"]:.2f}" width="{g["width"]:.2f}" height="{g["height"]:.2f}" fill="#ddd" stroke="none"/>')
            parts.append(f'<text x="{ox + g["x"] + 2:.2f}" y="{oy + h - g["y"] - g["height"] + 5:.2f}" font-size="3">{key}</text>')
        parts.append(f'<path d="M150,{H - 12} h50 m0,-2 v4 m-50,-4 v4" stroke="black" stroke-width="0.3" fill="none"/><text x="120" y="{H - 16}" font-size="3">This bar is 50 mm. Print at 100% and measure it.</text>')
        out = BUILD / f"print_1to1_{name}.svg"
        out.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}mm" height="{H}mm" viewBox="0 0 {W} {H}" font-family="sans-serif">' + "".join(parts) + "</svg>")
        return out

    drive = {key: b for key, role, b in sheets if (role == "row") == (key == "palm")}  # the board with the wider tail
    w = lambda k: drive[k]["metrics"]["outline_width_mm"]
    pages = [
        sheet("page1", [("palm", drive["palm"], 6, 6), ("finger_long", drive["finger_long"], 6 + w("palm") + 4, 6)]),
        sheet("page2", [("finger_long", drive["finger_long"], 6, 6), ("finger_long", drive["finger_long"], 6 + w("finger_long") + 4, 6)]),
        sheet("page3", [("finger_short", drive["finger_short"], 6, 6), ("finger_long", drive["finger_long"], 6 + w("finger_short") + 4, 6)]),
    ]
    if shutil.which("rsvg-convert"):  # one three-page PDF
        subprocess.run(["rsvg-convert", "-f", "pdf", "-o", str(BUILD / "print_1to1_hand.pdf"), *map(str, pages)], check=True)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
