#!/usr/bin/env python3
"""Copy the writeup into the personal website, where it is the /mocap page (and /mocap/notebook).

  python3 scripts/port_to_site.py ~/Documents/GitHub/personal-website            # or a worktree of it

What it does, all of it safe to repeat:
  content/writeup.mdx   -> app/mocap/writeup.mdx     media, component and notebook links repointed
  content/notebook.mdx  -> app/mocap/notebook.mdx    the same
  components/**         -> components/mocap/**       Cite.tsx reads the site's copy of the text; media paths repointed
  app/globals.css       -> app/mocap/mocap.css       everything from "page layout" down, nested inside .xr { }
  public/media/**       -> public/mocap/media/**     new and changed files that a page shows

Kept by hand in the site, because they differ on purpose: app/mocap/page.tsx, app/mocap/layout.tsx,
app/mocap/notebook/page.tsx, and the head of mocap.css (the tokens on .xr, Geist Mono as the mono font).
Nothing is committed or pushed.
"""
import filecmp, pathlib, shutil, sys

HERE = pathlib.Path(__file__).resolve().parent.parent
if len(sys.argv) != 2: raise SystemExit(__doc__)
SITE = pathlib.Path(sys.argv[1]).expanduser()
if not (SITE / "app" / "mocap" / "mocap.css").exists(): raise SystemExit(f"{SITE} has no app/mocap/mocap.css")
changed = []


def put(dst, text):
    if not dst.exists() or dst.read_text() != text:
        dst.parent.mkdir(parents=True, exist_ok=True); dst.write_text(text); changed.append(str(dst.relative_to(SITE)))


def text_for_site(s):
    return s.replace("/media/", "/mocap/media/").replace("@/components/", "@/components/mocap/").replace("](/notebook)", "](/mocap/notebook)")


for name in ("writeup.mdx", "notebook.mdx"):
    put(SITE / "app" / "mocap" / name, text_for_site((HERE / "content" / name).read_text()))

for f in sorted((HERE / "components").rglob("*")):
    if not f.is_file() or f.name.startswith("."): continue
    s = f.read_text()
    if f.name == "Cite.tsx":
        old = 'path.join(process.cwd(), "content", "writeup.mdx")'
        assert old in s, "Cite.tsx no longer reads content/writeup.mdx the way this script expects"
        s = s.replace(old, 'path.join(process.cwd(), "app", "mocap", "writeup.mdx")')
    if f.name == "refs.ts": s = s.replace("in content/writeup.mdx", "in app/mocap/writeup.mdx")
    s = s.replace('"/media/', '"/mocap/media/')      # pictures a diagram draws (ObjectTracking, Retarget)
    put(SITE / "components" / "mocap" / f.relative_to(HERE / "components"), s)
gone = [p for p in (SITE / "components" / "mocap").rglob("*") if p.is_file() and not (HERE / "components" / p.relative_to(SITE / "components" / "mocap")).exists()]
if gone: print("in the site but no longer in the writeup (remove by hand if unused):", *[str(p.relative_to(SITE)) for p in gone], sep="\n  ")

MARK = "/* ---------- page layout ---------- */"
g = (HERE / "app" / "globals.css").read_text()
m = (SITE / "app" / "mocap" / "mocap.css").read_text()
assert MARK in g and ("  " + MARK) in m
tail = "\n".join(("  " + line if line.strip() else line) for line in g[g.index(MARK):].rstrip("\n").split("\n"))
assert "@keyframes" not in tail and "@font-face" not in tail, "these cannot sit inside .xr { }: keep them in a component's own .css file"
put(SITE / "app" / "mocap" / "mocap.css", m[:m.index("  " + MARK)] + tail + "\n}\n")

used = "".join((HERE / "content" / n).read_text() for n in ("writeup.mdx", "notebook.mdx")) + "".join(f.read_text() for f in (HERE / "components").rglob("*.tsx"))
for f in sorted((HERE / "public" / "media").rglob("*")):
    if not f.is_file() or f.name.startswith("."): continue
    if "/media/" + str(f.relative_to(HERE / "public" / "media")) not in used: continue   # a file neither page shows
    dst = SITE / "public" / "mocap" / "media" / f.relative_to(HERE / "public" / "media")
    if not dst.exists() or not filecmp.cmp(f, dst, shallow=False):
        dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(f, dst); changed.append(str(dst.relative_to(SITE)))

print(f"{len(changed)} file(s) written:" if changed else "nothing to do: the site already matches")
for c in changed: print("  " + c)
