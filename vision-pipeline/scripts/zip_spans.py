"""Fetch parts of a remote zip by byte range, when the whole file will not come down in one piece. PROPOSED.

Used for HOI4D_annotations.zip (22.3 GB on OneDrive; Chrome cut the download off twice, at 7.2 and 4.2 GB, and the
link works only in a browser). The zip's central directory (its index, at the end) is fetched on its own; from it
this script picks the entries wanted and groups them into contiguous byte spans; the browser fetches those spans by
HTTP Range and saves them in batches; this script then unpacks the entries from the batches.

    python scripts/zip_spans.py plan   --cd hoi4d_ann_cd.bin --cd_offset 21966109650 --match /2Dseg/mask/ \
                                       --skip_below 7239393280 --out spans.json [--max_gap 65536]
    python scripts/zip_spans.py unpack --cd hoi4d_ann_cd.bin --batches 'hoi4d_spans_*.bin' --dest <folder> [--strip 1]

plan: one span per run of wanted entries whose local data lie within --max_gap of each other; entries starting below
--skip_below are already on disk (the cut-off prefix) and are left out. Writes [[start, end_inclusive], ...].
unpack: each batch file is the spans' bytes back to back, in the order of its sidecar <batch>.json ([[start, end], ...]);
every wanted entry inside is read from its local header and inflated (stored or deflate).
"""
import argparse, glob, json, os, struct, sys, zlib


def central_directory(path):
    """[(name, method, comp_size, size, local_offset)] from a raw central directory dump (zip64 aware)"""
    b = open(path, "rb").read(); i = 0; out = []
    while i + 46 <= len(b) and b[i:i + 4] == b"PK\x01\x02":
        (method, _t, _d, _crc, csz, usz, nlen, xlen, clen, _dn, _ia, _ea, loff) = struct.unpack("<HHHIIIHHHHHII", b[i + 10:i + 46])
        name = b[i + 46:i + 46 + nlen].decode("utf-8", "replace"); x = b[i + 46 + nlen:i + 46 + nlen + xlen]; j = 0
        while j + 4 <= len(x):                                           # zip64 extra: the fields that overflowed, in order
            hid, hlen = struct.unpack("<HH", x[j:j + 4])
            if hid == 1:
                vals = list(struct.unpack("<%dQ" % (hlen // 8), x[j + 4:j + 4 + 8 * (hlen // 8)])); k = 0
                if usz == 0xFFFFFFFF:
                    usz = vals[k]; k += 1
                if csz == 0xFFFFFFFF:
                    csz = vals[k]; k += 1
                if loff == 0xFFFFFFFF:
                    loff = vals[k]; k += 1
            j += 4 + hlen
        out.append((name, method, csz, usz, loff)); i += 46 + nlen + xlen + clen
    return out


def plan(a):
    E = [e for e in central_directory(a.cd) if a.match in e[0] and not e[0].endswith("/") and e[4] >= a.skip_below]
    E.sort(key=lambda e: e[4]); spans = []
    for name, _m, csz, _u, off in E:
        end = off + 30 + len(name.encode()) + 256 + csz                  # local header + name + a margin for its extra field
        if spans and off - spans[-1][1] <= a.max_gap:
            spans[-1][1] = max(spans[-1][1], end)
        else:
            spans.append([off, end])
    json.dump(spans, open(a.out, "w"))
    print("%d entries matching %r above byte %d; %d spans, %.2f GB" % (len(E), a.match, a.skip_below, len(spans), sum(e - s + 1 for s, e in spans) / 1e9))


def unpack(a):
    want = {e[4]: e for e in central_directory(a.cd)}; n = 0; missing = 0
    for bf in sorted(glob.glob(a.batches)):
        data = open(bf, "rb").read(); spans = json.load(open(bf[:-4] + ".json")); pos = 0
        for s, e in spans:
            chunk = data[pos:pos + e - s + 1]; pos += e - s + 1
            for off in sorted(k for k in want if s <= k <= e):
                name, method, csz, _u, _ = want[off]; i = off - s
                if chunk[i:i + 4] != b"PK\x03\x04":
                    missing += 1; continue
                nlen, xlen = struct.unpack("<HH", chunk[i + 26:i + 30]); d0 = i + 30 + nlen + xlen; raw = chunk[d0:d0 + csz]
                if len(raw) < csz:
                    missing += 1; continue
                body = raw if method == 0 else zlib.decompress(raw, -15)
                rel = "/".join(name.split("/")[a.strip:]); dst = os.path.join(a.dest, rel); os.makedirs(os.path.dirname(dst), exist_ok=True)
                open(dst, "wb").write(body); n += 1
    print("unpacked %d entries, %d could not be read" % (n, missing))


ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="cmd", required=True)
p = sub.add_parser("plan"); p.add_argument("--cd", required=True); p.add_argument("--cd_offset", type=int, default=0); p.add_argument("--match", required=True)
p.add_argument("--skip_below", type=int, default=0); p.add_argument("--max_gap", type=int, default=65536); p.add_argument("--out", required=True)
u = sub.add_parser("unpack"); u.add_argument("--cd", required=True); u.add_argument("--batches", required=True); u.add_argument("--dest", required=True); u.add_argument("--strip", type=int, default=1)
a = ap.parse_args()
plan(a) if a.cmd == "plan" else unpack(a)
