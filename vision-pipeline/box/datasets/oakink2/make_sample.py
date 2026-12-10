"""Pick an OakInk2 sample by rule, from file sizes alone (nothing about content or results).

    python3 make_sample.py --per_scene 6 > sample_list.txt

Rule (same as the first pilot of 8, which is --per_scene 2): in each of the four
scenes, the sequences whose image tarball is nearest that scene's 25th-percentile
size. It leans towards shorter sequences on purpose (SLAM memory, box time).
Sizes come from the Hugging Face file listing of kelvin34501/OakInk-v2.
"""
import argparse, json, urllib.request, urllib.parse

ap = argparse.ArgumentParser()
ap.add_argument("--per_scene", type=int, default=2)
args = ap.parse_args()
url = "https://huggingface.co/api/datasets/kelvin34501/OakInk-v2/tree/main/data?limit=1000"
files = []
while url:
    with urllib.request.urlopen(url) as r:
        files += json.load(r)
        link = r.headers.get("Link", "")
    url = link[link.index("<") + 1:link.index(">")] if 'rel="next"' in link else None
by_scene = {}
for f in files:
    name = f["path"].split("/")[-1]
    if not name.endswith(".tar"):
        continue
    size = (f.get("lfs") or {}).get("size", f.get("size"))
    by_scene.setdefault(name.split("__")[0], []).append((size, name[:-4]))
for scene in sorted(by_scene):
    v = sorted(by_scene[scene])
    sizes = sorted(s for s, _ in v)
    q = sizes[int(round(0.25 * (len(sizes) - 1)))]
    for s, n in sorted(v, key=lambda x: (abs(x[0] - q), x[1]))[:args.per_scene]:
        print(n)
