#!/usr/bin/env python3
"""capture.py - take screenshots of a model in assets/viewer-template.html using a headless browser.
Python standard library (+ optional Playwright for Python). Needs a browser; see env_check.py.

Usage
  python3 capture.py model.glb --out shots/ [--views front,left,top,iso] [--anim NAME] [--t 1.5]
                     [--size 1024x768] [--bg 202428] [--three-base node_modules/three]

How it works: serves a temp folder over http://127.0.0.1 (file:// cannot fetch the model), opens the
viewer with ?capture=1, waits for window.__READY, saves one PNG per view and shots.json.
Engines (first available): Playwright for Python -> Chrome/Chromium/Edge headless CLI.
Exit codes: 0 ok | 2 error | 3 no browser (the message tells the agent what to say instead).

Honest limits: headless browsers often lack a GPU. This script asks for software WebGL
(SwiftShader) but it can still fail; the output then contains an error or a blank image and
shots.json says so. Never claim a visual check passed if shots.json has warnings.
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

VIEWER = os.path.join(HERE, "..", "assets", "viewer-template.html")
NO_BROWSER = """CAPABILITY MISSING: no headless browser found (looked for Chrome, Chromium, Edge, Firefox, Playwright).
Do NOT claim a visual verification. Say: "I could not render this to check it visually."
Then ask the user to open the viewer (python3 -m http.server in the folder, then
viewer-template.html?model=<file>.glb) and send a screenshot, or to share their own preview."""


def die(msg, code=2):
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(code)


class Handler(http.server.SimpleHTTPRequestHandler):
    three_dir = None

    def translate_path(self, path):
        p = urllib.parse.urlparse(path).path
        if self.three_dir and p.startswith("/__three/"):
            rel = os.path.normpath(urllib.parse.unquote(p[len("/__three/"):])).lstrip("/\\")
            if rel.startswith(".."):
                return os.devnull
            return os.path.join(self.three_dir, rel)
        return super().translate_path(path)

    def log_message(self, *a):
        pass


def serve(directory, three_dir):
    Handler.three_dir = three_dir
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
        pg.wait_for_function("window.__READY === true", timeout=timeout * 1000)
        err = pg.evaluate("window.__ERROR || null")
        info = pg.evaluate("window.__INFO || null")
        pg.screenshot(path=out)
        br.close()
    return err, info


def shot_cli(browser, url, out, w, h, timeout):
    name = os.path.basename(browser).lower()
    if "firefox" in name:
        cmd = [browser, "--headless", "--screenshot", out, f"--window-size={w},{h}", url]
    else:
        cmd = [browser, "--headless=new", "--no-sandbox", "--hide-scrollbars", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
               "--ignore-gpu-blocklist", f"--window-size={w},{h}", f"--virtual-time-budget={timeout * 1000}", f"--screenshot={out}", url]
    subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 30)
    return None, None


def main():
    ap = argparse.ArgumentParser(description="Headless screenshots of a model in the viewer.")
    ap.add_argument("model")
    ap.add_argument("--out", default="shots")
    ap.add_argument("--views", default="front,left,top,iso")
    ap.add_argument("--anim")
    ap.add_argument("--t", type=float)
    ap.add_argument("--size", default="1024x768")
    ap.add_argument("--bg", default="202428")
    ap.add_argument("--three-base", help="local folder of the three package (offline use) or a URL")
    ap.add_argument("--timeout", type=int, default=25)
    a = ap.parse_args()

    if not os.path.isfile(a.model):
        die(f"model not found: {a.model}")
    try:
        w, h = [int(x) for x in a.size.lower().split("x")]
    except ValueError:
        die("--size must look like 1024x768")
    use_pw = False
    try:
        import playwright  # noqa: F401
        use_pw = True
    except ImportError:
        pass
    browser = find_browser()
    use_pw = use_pw and bool(browser) and "firefox" not in browser.lower()
    if not browser:
        print(NO_BROWSER, file=sys.stderr)
        sys.exit(3)
    if not os.path.isfile(VIEWER):
        die("assets/viewer-template.html is missing from the skill folder.")

    tmp = tempfile.mkdtemp(prefix="3dws_")
    try:
        shutil.copy(VIEWER, os.path.join(tmp, "viewer.html"))
        mname = "model" + os.path.splitext(a.model)[1].lower()
        shutil.copy(a.model, os.path.join(tmp, mname))
        three_dir, three_base = None, a.three_base
        warnings = []
        if a.three_base and not a.three_base.startswith("http"):
            if not os.path.isdir(os.path.join(a.three_base, "build")):
                die(f"--three-base {a.three_base} must contain build/three.module.js and examples/jsm/")
            three_dir, three_base = os.path.abspath(a.three_base), None
        srv = serve(tmp, three_dir)
        port = srv.server_address[1]
        os.makedirs(a.out, exist_ok=True)
        results = []
        for view in [v.strip() for v in a.views.split(",") if v.strip()]:
            params = {"model": mname, "view": view, "capture": "1", "bg": a.bg}
            if a.anim is not None:
                params["anim"] = a.anim
            if a.t is not None:
                params["t"] = str(a.t)
            if three_dir:
                params["three_base"] = f"http://127.0.0.1:{port}/__three/"
            elif three_base:
                params["three_base"] = three_base
            url = f"http://127.0.0.1:{port}/viewer.html?" + urllib.parse.urlencode(params)
            out = os.path.join(a.out, f"{view.replace(',', '_')}.png")
            if os.path.exists(out):
                os.remove(out)
            entry = {"view": view, "file": out, "ok": False}
            try:
                err, info = shot_playwright(url, out, w, h, a.timeout, browser) if use_pw else shot_cli(browser, url, out, w, h, a.timeout)
                if err:
                    entry["error"] = err
                if info:
                    entry["info"] = info
                if not os.path.isfile(out):
                    entry["error"] = entry.get("error") or "browser produced no screenshot"
                elif looks_blank(out):
                    entry["warning"] = "image is blank/flat: the model may not have loaded (no network for the three.js CDN? no WebGL?)"
                else:
                    entry["ok"] = not err
            except Exception as e:  # noqa: BLE001 - report any browser failure honestly
                entry["error"] = f"{type(e).__name__}: {e}"
            results.append(entry)
        srv.shutdown()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    manifest = {"model": a.model, "engine": "playwright" if use_pw else browser, "size": [w, h], "shots": results,
                "verified_visually": all(r["ok"] for r in results) and bool(results)}
    if not manifest["verified_visually"]:
        manifest["advice"] = ("Some captures failed or look blank. Do not claim a visual check. Possible causes: no network for the CDN "
                              "(use --three-base with a local three package), no WebGL in this headless browser, or a model that failed to load.")
    with open(os.path.join(a.out, "shots.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    print(json.dumps(manifest, indent=2))
    sys.exit(0 if manifest["verified_visually"] else 2)


if __name__ == "__main__":
    main()
