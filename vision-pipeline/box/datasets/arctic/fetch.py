"""Download part of ARCTIC to the box's root disk, with the user's own ARCTIC login.

    set -a; . ~/xray/.env; set +a
    ~/xray/envs/geocalib/bin/python fetch.py --repo ~/xray/src/arctic --out ~/xray/datasets/arctic --every 20

Uses the URL lists that ship in the ARCTIC repo (bash/assets/urls/). Always fetched:
misc.txt (camera and object metadata) and mocap.txt (raw ground-truth sequences).
Of the 338 per-sequence cropped-image zips it takes every Nth line of the list, a
rule that looks only at the list's order.

Differences from ARCTIC's own scripts_data/download_data.py, on purpose:
  * TLS certificates ARE verified (theirs passes verify=False, which would send the
    password to whoever answers). If verification fails this stops; it does not retry without.
  * The response is streamed to disk, not held in memory.
  * The login is read from the environment inside this process. It is never printed,
    logged or put on a command line.
Needs `requests`. A first version used urllib and the site answered every request with its
sign-in page even though the login was right [bench: 2 Dec 2026]; with requests, the client
ARCTIC's own script uses, the same login works. Do not read a sign-in page as a wrong password.
"""
import argparse, os, sys

import requests

ap = argparse.ArgumentParser()
ap.add_argument("--repo", required=True); ap.add_argument("--out", required=True)
ap.add_argument("--every", type=int, default=20)
ap.add_argument("--lists", nargs="*", default=["misc", "mocap", "cropped_images"])
a = ap.parse_args()
user, pw = os.environ.get("ARCTIC_USERNAME"), os.environ.get("ARCTIC_PASSWORD")
if not user or not pw:
    sys.exit("ARCTIC_USERNAME / ARCTIC_PASSWORD are not set in the environment")
body = {"username": user, "password": pw}

def urls(name):
    with open(os.path.join(os.path.expanduser(a.repo), "bash/assets/urls", name + ".txt")) as f:
        return [u.strip() for u in f if u.strip()]

jobs = []
for name in a.lists:
    u = urls(name)
    if name == "cropped_images":
        u = sorted(u)[::a.every]
    for x in u:
        rel = x.split("sfile=")[-1].split("/v1_0/")[-1]          # e.g. data/cropped_images_zips/s01/box_grab_01.zip
        jobs.append((x, os.path.join(os.path.expanduser(a.out), rel)))
print("%d files" % len(jobs), flush=True)
for url, dest in jobs:
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        print("have ", os.path.relpath(dest, os.path.expanduser(a.out)), flush=True); continue
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    try:
        with requests.post(url, data=body, stream=True, allow_redirects=True, timeout=120) as r, open(dest + ".part", "wb") as f:
            ctype = r.headers.get("Content-Type", "")
            n = 0
            for chunk in r.iter_content(1 << 20):
                f.write(chunk); n += len(chunk)
    except Exception as e:                       # never echo the request: it holds the login
        sys.exit("FAILED %s: %s" % (os.path.basename(dest), type(e).__name__))
    if "text/html" in ctype or n < 1000:
        os.remove(dest + ".part")
        sys.exit("FAILED %s: got a %d-byte %s reply, not a file (the site sent a page instead: login refused, terms not accepted, or it rejected this client)" % (os.path.basename(dest), n, ctype))
    os.rename(dest + ".part", dest)
    print("got   %s  %.1f MB" % (os.path.relpath(dest, os.path.expanduser(a.out)), n / 1e6), flush=True)
print("ALL DONE")
