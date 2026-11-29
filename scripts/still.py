#!/usr/bin/env python3
"""still.py - capture reproducible stills from a custom 3D scene (the from-scratch route).

The verification loop needs the SAME viewpoints more than once: before a fix, after a fix, and
across rounds. A scene that cannot freeze at a given camera cannot be compared against a
reference. This script serves a scene folder (or uses a running server), walks a shot list of
camera positions and saves one PNG per shot plus shots.json - the render half of the
render-vs-reference comparison. The verdict is still the agent's side-by-side checklist.

Python standard library (+ optional Playwright for Python). Needs a browser; see env_check.py.

Usage
  python3 still.py --root DIR --views views.json --out shots/ [--entry index.html]
  python3 still.py --url http://localhost:5173/ --views views.json --out shots/
  python3 still.py --root . --view front="?cx=2&cy=1.6&cz=4&yaw=0" [--view detail="..."] ...

views.json (a list, one entry per shot):
  [ {"name": "ref-front", "params": "cx=2&cy=1.6&cz=4&yaw=0.4"},
    {"name": "ref-back",  "params": "cx=-2&cy=1.6&cz=-4&yaw=-2.7"} ]

The scene must read those params (the canonical still mode: fix the camera, hide the UI, set
window.__READY = true when the first frame is drawn) - see references/from-scratch.md.
Exit codes: 0 ok | 2 error | 3 no browser (the message tells the agent what to say instead).

Honest limits: headless browsers often lack a GPU; this script asks for software WebGL
(SwiftShader) but it can still fail. shots.json then says so - never claim a comparison was made
if the shots failed or are blank. The tool produces the RENDER; the side-by-side comparison
against the reference remains the agent's job (SKILL.md Rule 2).
"""
import argparse
import functools
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from env_check import find_browser  # noqa: E402

NO_BROWSER = """CAPABILITY MISSING: no headless browser found (looked for Chrome, Chromium, Edge, Firefox, Playwright).
Do NOT claim a visual verification. Say: "I could not render the scene to compare it with the reference."
Then ask the user to open the scene and send screenshots from the viewpoints in the shot list."""

READY_JS = "window.__READY === true"


def die(msg, code=2):
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(code)


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve(directory):
    h = functools.partial(Handler, directory=directory)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def looks_blank(path):
    try:
        from PIL import Image
        ex = Image.open(path).convert("RGB").resize((32, 32)).getextrema()
        return all(lo == hi for lo, hi in ex)
    except ImportError:
        return os.path.getsize(path) < 3000  # crude: tiny PNG is almost certainly one flat colour


def shot_playwright(url, out, w, h, timeout, executable=None):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=executable, args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        pg = br.new_page(viewport={"width": w, "height": h})
        pg.goto(url)
        pg.wait_for_function(READY_JS, timeout=timeout * 1000)
        err = pg.evaluate("window.__ERROR || null")
        pg.screenshot(path=out)
        br.close()
    return err, None


def shot_cli(browser, url, out, w, h, timeout):
    name = os.path.basename(browser).lower()
    if "firefox" in name:
        cmd = [browser, "--headless", "--screenshot", out, f"--window-size={w},{h}", url]
    else:
        cmd = [browser, "--headless=new", "--no-sandbox", "--hide-scrollbars", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
               "--ignore-gpu-blocklist", f"--window-size={w},{h}", f"--virtual-time-budget={timeout * 1000}", f"--screenshot={out}", url]
    subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 30)
    return None, None


def load_views(args):
    """Shot list from a JSON file and/or --view name=params pairs."""
    views = []
    if args.views:
        try:
            with open(args.views, encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:  # noqa: BLE001 - report any file/JSON problem plainly
            die(f"--views file unreadable ({type(e).__name__}: {e}) - expected a JSON list of "
                '{"name": "...", "params": "cx=..&cy=.."}')
        if isinstance(data, dict):
            data = [{"name": k, "params": v} for k, v in data.items()]
        for i, v in enumerate(data):
            if not isinstance(v, dict) or "name" not in v:
                die(f"--views entry {i} must be an object with at least a 'name'")
            views.append((str(v["name"]), str(v.get("params", ""))))
    for pair in args.view or []:
        if "=" not in pair:
            die(f"--view expects name=params (got {pair!r})")
        name, params = pair.split("=", 1)
        views.append((name, params))
    if not views:
        die("no shot list: pass --views views.json or one or more --view name=params")
    names = [n for n, _ in views]
    if len(set(names)) != len(names):
        die("shot names must be unique (one PNG per name)")
    return views


def main():
    ap = argparse.ArgumentParser(description="Headless stills of a custom 3D scene at fixed viewpoints "
                                             "(render half of the render-vs-reference comparison).")
    ap.add_argument("--root", help="folder to serve (contains the scene entry file)")
    ap.add_argument("--entry", default="index.html", help="entry file inside --root (default index.html)")
    ap.add_argument("--url", help="already-running scene URL (alternative to --root)")
    ap.add_argument("--views", help="JSON file with the shot list")
    ap.add_argument("--view", action="append", help='one shot as name="?params" (repeatable)')
    ap.add_argument("--out", default="shots")
    ap.add_argument("--size", default="1280x720")
    ap.add_argument("--timeout", type=int, default=25)
    a = ap.parse_args()

    if not a.url and not a.root:
        die("pass --root DIR (served locally) or --url (already running)")
    if a.url and a.root:
        die("pass either --root or --url, not both")
    try:
        w, h = [int(x) for x in a.size.lower().split("x")]
    except ValueError:
        die("--size must look like 1280x720")
    views = load_views(a)

    browser = find_browser()
    if not browser:
        print(NO_BROWSER, file=sys.stderr)
        sys.exit(3)
    use_pw = False
    try:
        import playwright  # noqa: F401
        use_pw = True
    except ImportError:
        pass
    use_pw = use_pw and bool(browser) and "firefox" not in browser.lower()

    srv = None
    tmp = None
    base = a.url
    try:
        if a.root:
            if not os.path.isdir(a.root):
                die(f"--root is not a folder: {a.root}")
            if not os.path.isfile(os.path.join(a.root, a.entry)):
                die(f"entry file not found: {os.path.join(a.root, a.entry)}")
            tmp = a.root
            srv = serve(tmp)
            port = srv.server_address[1]
            base = f"http://127.0.0.1:{port}/{a.entry}"
        os.makedirs(a.out, exist_ok=True)
        results = []
        for name, params in views:
            sep = "&" if "?" in base else "?"
            url = base + sep + params.lstrip("?&")
            safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in name)
            out = os.path.join(a.out, safe + ".png")
            if os.path.exists(out):
                os.remove(out)
            entry = {"shot": name, "params": params, "file": out, "ok": False}
            try:
                err, _ = shot_playwright(url, out, w, h, a.timeout, browser) if use_pw else shot_cli(browser, url, out, w, h, a.timeout)
                if err:
                    entry["error"] = err
                if not os.path.isfile(out):
                    entry["error"] = entry.get("error") or "browser produced no screenshot"
                elif looks_blank(out):
                    entry["warning"] = ("image is blank/flat: the scene may not have started (no still mode in the page? "
                                        "no WebGL in this headless browser? CDN unreachable?)")
                else:
                    entry["ok"] = not err
            except Exception as e:  # noqa: BLE001 - report any browser failure honestly
                entry["error"] = f"{type(e).__name__}: {e}"
            results.append(entry)
    finally:
        if srv:
            srv.shutdown()
    manifest = {"base": base, "engine": "playwright" if use_pw else browser, "size": [w, h],
                "shots": results, "verified_visually": all(r["ok"] for r in results) and bool(results)}
    if not manifest["verified_visually"]:
        manifest["advice"] = ("Some shots failed or look blank. Do NOT claim a render-vs-reference comparison. "
                              "Causes: the page has no still mode (camera params + window.__READY), no WebGL in this "
                              "headless browser, or a CDN import that failed offline. Fix the still mode or ask the user "
                              "for screenshots from the same viewpoints.")
    with open(os.path.join(a.out, "shots.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    print(json.dumps(manifest, indent=2))
    sys.exit(0 if manifest["verified_visually"] else 2)


if __name__ == "__main__":
    main()