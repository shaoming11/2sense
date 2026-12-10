#!/usr/bin/env python3
"""Stills of one diagram's animation at chosen times, so the motion can be checked without watching it.

  python3 scripts/diagram_frames.py GravityPlane 0,2000,4000,6000 [--out DIR] [--base http://localhost:3460] [--path /]
  python3 scripts/diagram_frames.py GravityPlane 0 --reduced      # the still a reduced-motion reader gets

Loads the page in headless Chrome (the dev server must be running), finds the figure whose diagram is the named
component (by its order among the diagrams in content/writeup.mdx), holds every CSS animation inside it at each time
(milliseconds from the start of the cycle) and writes DIR/<name>-<ms>.png. Needs the `websockets` Python package.
"""
import argparse, asyncio, base64, json, pathlib, re, socket, subprocess, tempfile, time, urllib.request

import websockets

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
HERE = pathlib.Path(__file__).resolve().parent.parent


def order():
    src = (HERE / "content" / "writeup.mdx").read_text()
    names = set(p.stem for p in (HERE / "components" / "diagrams").glob("*.tsx"))
    return [m.group(1) for m in re.finditer(r"^\s*<([A-Z]\w+) />", src, re.M) if m.group(1) in names]


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name"); ap.add_argument("times")
    ap.add_argument("--out", default=str(pathlib.Path(tempfile.gettempdir()) / "diagram-frames"))
    ap.add_argument("--base", default="http://localhost:3460"); ap.add_argument("--path", default="/")
    ap.add_argument("--width", type=int, default=1100)
    ap.add_argument("--reduced", action="store_true", help="ask for reduced motion: one still per diagram, no animation should run")
    a = ap.parse_args()
    names = order()
    if a.name not in names: raise SystemExit(f"{a.name} is not one of {names}")
    idx = names.index(a.name)
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    proc = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={port}", f"--user-data-dir={tempfile.mkdtemp(prefix='dgf-')}",
                             f"--window-size={a.width},900", "--hide-scrollbars", "--no-first-run", "--disable-gpu", "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(80):
            try: urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1); break
            except Exception: time.sleep(0.25)
        tab = json.load(urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/json/new?about:blank", method="PUT")))
        async with websockets.connect(tab["webSocketDebuggerUrl"], max_size=None) as ws:
            n = 0
            async def call(method, **params):
                nonlocal n; n += 1; i = n
                await ws.send(json.dumps({"id": i, "method": method, "params": params}))
                while True:
                    m = json.loads(await ws.recv())
                    if m.get("id") == i:
                        if "error" in m: raise RuntimeError(m["error"])
                        return m["result"]
            async def js(expr):
                r = await call("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
                if "exceptionDetails" in r: raise RuntimeError(json.dumps(r["exceptionDetails"])[:1200])
                return r["result"].get("value")
            await call("Page.enable")
            await call("Emulation.setDeviceMetricsOverride", width=a.width, height=900, deviceScaleFactor=1.5, mobile=False)
            if a.reduced: await call("Emulation.setEmulatedMedia", features=[dict(name="prefers-reduced-motion", value="reduce")])
            await call("Page.navigate", url=a.base + a.path)
            for _ in range(160):
                await asyncio.sleep(0.25)
                if await js("document.readyState") == "complete" and await js("document.querySelectorAll('.diagram svg').length") > idx: break
            await asyncio.sleep(1.5)
            box = json.loads(await js(f"""(async () => {{
              document.documentElement.style.scrollBehavior = 'auto';
              const d = [...document.querySelectorAll('.diagram')][{idx}];
              scrollTo(0, d.getBoundingClientRect().top + scrollY - 20);
              d.setAttribute('data-armed', ''); d.setAttribute('data-run', '');
              await new Promise(r => setTimeout(r, 300));
              window.__d = d;
              const r = d.getBoundingClientRect();
              return JSON.stringify({{x: r.left + scrollX, y: r.top + scrollY, w: r.width, h: r.height, n: d.getAnimations({{subtree: true}}).length}});
            }})()"""))
            print(f"{a.name}: {box['n']} animations, figure {round(box['w'])}x{round(box['h'])} px")
            if a.reduced:
                # what must be true of the still: nothing animates, and nothing added only for the animation shows
                stray = await js("""(() => { const vis = e => { for (let x = e; x && x !== __d; x = x.parentElement) if (parseFloat(getComputedStyle(x).opacity) === 0) return false; return true; };
                  return [...__d.querySelectorAll('svg [aria-hidden="true"][class]')].filter(vis).map(e => e.getAttribute('class')).join(', '); })()""")
                print("  added-for-animation elements still showing:", stray or "none")
            for t in [int(x) for x in a.times.split(",")]:
                await js(f"__d.getAnimations({{subtree: true}}).forEach(x => {{ x.pause(); x.currentTime = {t}; }}); new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
                shot = await call("Page.captureScreenshot", format="png", clip=dict(x=box["x"], y=box["y"], width=box["w"], height=box["h"], scale=1))
                f = out / f"{a.name}-{t:05d}.png"; f.write_bytes(base64.b64decode(shot["data"])); print(f)
    finally:
        proc.kill()

asyncio.run(main())
