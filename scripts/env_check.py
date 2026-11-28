#!/usr/bin/env python3
"""env_check.py - detect which tools and capabilities this environment offers.
Python standard library only. Run this FIRST in any 3D task so the plan only uses
routes that can actually run here (see references/tool-routing.md).

Usage
  python3 env_check.py            # human-readable report
  python3 env_check.py --json     # machine-readable
  python3 env_check.py --no-network   # skip the connectivity probe
  THREEDWS_NO_BROWSER=1 python3 env_check.py   # simulate a machine without a browser

It never installs anything. For every missing capability it names the fallback.
"""
import argparse
import glob
import importlib.util
import json
import os
import platform
import shutil
import socket
import subprocess
import sys

BINARIES = {
    "node": ["node"], "npm": ["npm"], "npx": ["npx"],
    "blender": ["blender"],
    "ffmpeg": ["ffmpeg"], "ffprobe": ["ffprobe"],
    "gltf-transform": ["gltf-transform"], "gltfpack": ["gltfpack"], "gltf_validator": ["gltf_validator"],
    "toktx": ["toktx"], "FBX2glTF": ["FBX2glTF", "fbx2gltf"], "obj2gltf": ["obj2gltf"], "assimp": ["assimp"],
    "colmap": ["colmap"], "meshroom": ["meshroom_batch", "meshroom"],
}
BROWSERS = ["chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "chrome", "microsoft-edge", "msedge", "firefox"]
BROWSER_PATHS = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]
PY_MODULES = ["PIL", "numpy", "cv2", "playwright", "trimesh", "bpy"]


def version_of(cmd):
    try:
        out = subprocess.run([cmd, "--version"], capture_output=True, text=True, timeout=8)
        txt = (out.stdout or out.stderr).strip().splitlines()
        return txt[0][:80] if txt else None
    except (OSError, subprocess.SubprocessError):
        return None


def find_browser():
    if os.environ.get("THREEDWS_NO_BROWSER") == "1":  # lets you (and the tests) simulate a machine without a browser
        return None
    for b in BROWSERS:
        p = shutil.which(b)
        if p:
            return p
    for p in BROWSER_PATHS:
        if os.path.isfile(p):
            return p
    # browsers downloaded by Playwright/Puppeteer are not on PATH
    roots = [os.environ.get("PLAYWRIGHT_BROWSERS_PATH"), os.path.expanduser("~/.cache/ms-playwright"),
             os.path.expanduser("~/Library/Caches/ms-playwright"), os.path.expandvars(r"%LOCALAPPDATA%\ms-playwright"), "/opt/pw-browsers"]
    patterns = ["chromium-*/chrome-linux*/chrome", "chromium-*/chrome-mac*/Chromium.app/Contents/MacOS/Chromium",
                "chromium-*/chrome-win*/chrome.exe", "chromium_headless_shell-*/chrome-*/headless_shell"]
    for r in roots:
        if r and os.path.isdir(r):
            for pat in patterns:
                hits = sorted(glob.glob(os.path.join(r, pat)))
                if hits:
                    return hits[-1]
    return None


def node_module(mod):
    node = shutil.which("node")
    if not node:
        return False
    try:
        r = subprocess.run([node, "-e", f"require.resolve('{mod}')"], capture_output=True, timeout=8)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def network_ok():
    for host in ("cdn.jsdelivr.net", "registry.npmjs.org"):
        try:
            socket.create_connection((host, 443), timeout=2.5).close()
            return True
        except OSError:
            continue
    return False


def gather(check_network=True):
    env = {"python": sys.version.split()[0], "platform": platform.platform(), "binaries": {}, "python_modules": {},
           "node_modules": {}, "browser": None, "network": None}
    for key, names in BINARIES.items():
        path = next((shutil.which(n) for n in names if shutil.which(n)), None)
        env["binaries"][key] = {"path": path, "version": version_of(path) if path and key in ("node", "blender", "ffmpeg", "gltf-transform", "gltfpack") else None}
    for m in PY_MODULES:
        try:
            env["python_modules"][m] = importlib.util.find_spec(m) is not None
        except (ImportError, ValueError):
            env["python_modules"][m] = False
    env["browser"] = find_browser()
    if env["binaries"]["node"]["path"]:
        for m in ("playwright", "puppeteer", "@gltf-transform/cli"):
            env["node_modules"][m] = node_module(m)
    env["network"] = network_ok() if check_network else None

    b, pm = env["binaries"], env["python_modules"]
    have = lambda k: bool(b[k]["path"])  # noqa: E731
    caps = {
        "glb_inspect_edit_validate": {"available": True, "via": "python stdlib scripts", "fallback": None},
        "video_frames": {"available": have("ffmpeg") or pm["cv2"], "via": "ffmpeg" if have("ffmpeg") else ("opencv" if pm["cv2"] else None),
                         "fallback": "Ask the user for 6-12 extracted frames (PNG/JPG) or a screenshot sequence."},
        "image_metrics": {"available": pm["PIL"], "via": "Pillow" + (" + numpy" if pm["numpy"] else ""),
                          "fallback": "Use the visual checklist only (references/reference-analysis.md); say metrics were not computed."},
        "headless_render": {"available": bool(env["browser"]),
                            "via": env["browser"],
                            "fallback": "Say 'I could not verify visually' and ask the user to open the viewer and send a screenshot."},
        "viewer_cdn_ok": {"available": bool(env["network"]) if check_network else None, "via": "network to a CDN",
                          "fallback": "Download three.js (module build + addons) locally and open the viewer with ?three_base=<local url>."},
        "heavy_optimization": {"available": have("gltf-transform") or have("gltfpack") or have("blender"),
                               "via": next((k for k in ("gltf-transform", "gltfpack", "blender") if have(k)), None),
                               "fallback": "Use glb_edit.py prune + manual guidance; state that Draco/Meshopt/KTX2 compression was not applied."},
        "blender_pipeline": {"available": have("blender") or pm["bpy"], "via": "blender" if have("blender") else ("bpy" if pm["bpy"] else None),
                             "fallback": "Stay on glTF/GLB. For FBX/OBJ/USD input ask the user to export glTF, or try FBX2glTF/obj2gltf/assimp if present."},
        "format_conversion": {"available": any(have(k) for k in ("blender", "FBX2glTF", "obj2gltf", "assimp")),
                              "via": next((k for k in ("blender", "FBX2glTF", "obj2gltf", "assimp") if have(k)), None),
                              "fallback": "Ask the user to export glTF/GLB from their DCC tool."},
        "photogrammetry_local": {"available": have("colmap") or have("meshroom"), "via": next((k for k in ("colmap", "meshroom") if have(k)), None),
                                 "fallback": "Interpretive reconstruction (default), or an external image-to-3D service the user provides."},
    }
    env["capabilities"] = caps
    return env


def render(env):
    L = [f"Python {env['python']} on {env['platform']}", ""]
    L.append("Capabilities (what the plan may rely on):")
    for k, c in env["capabilities"].items():
        mark = "YES" if c["available"] else ("?  " if c["available"] is None else "NO ")
        via = f" via {c['via']}" if c["available"] and c["via"] else ""
        L.append(f"  [{mark}] {k}{via}")
        if not c["available"] and c["fallback"]:
            L.append(f"         fallback: {c['fallback']}")
    L += ["", "Tools found:"]
    for k, v in env["binaries"].items():
        if v["path"]:
            L.append(f"  {k}: {v['path']}" + (f"  ({v['version']})" if v["version"] else ""))
    missing = [k for k, v in env["binaries"].items() if not v["path"]]
    L.append("  not found: " + ", ".join(missing))
    L.append("Python modules: " + ", ".join(f"{m}={'yes' if ok else 'no'}" for m, ok in env["python_modules"].items()))
    if env["node_modules"]:
        L.append("Node modules: " + ", ".join(f"{m}={'yes' if ok else 'no'}" for m, ok in env["node_modules"].items()))
    L.append(f"Browser: {env['browser'] or 'none found'}")
    L.append("Network: " + {True: "reachable", False: "NOT reachable (no CDN, no installs)", None: "not checked"}[env["network"]])
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description="Detect tools and capabilities for the 3d-web-studio skill.")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-network", action="store_true")
    a = ap.parse_args()
    env = gather(check_network=not a.no_network)
    print(json.dumps(env, indent=2) if a.json else render(env))


if __name__ == "__main__":
    main()
