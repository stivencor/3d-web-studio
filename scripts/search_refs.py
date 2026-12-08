#!/usr/bin/env python3
"""search_refs.py - find and save reference images of an object for the 3D build.

The per-object reference loop (references/from-scratch.md "Reference acquisition, object by
object") needs reference IMAGES to build against. Preferred: the agent's own browser/search
tools. This script is the FALLBACK when the host has none (or to download URLs the agent already
found). Python standard library only; needs network (see env_check.py).

Usage
  python3 search_refs.py --query "silla gamer" --out refs/silla/vistas [--count 4] [--min-width 400]
  python3 search_refs.py --urls-file found.txt --out refs/monitor/vistas   # download URLs the agent found

What it writes: one image per found URL into --out, plus views.json - the manifest the still.py
shot list and the build read ({"views": [{"file": ..., "source": ..., "title": ..., "w": ..., "h": ...}]}).

Honesty rules built in:
- It never invents, renames or fabricates an image: every saved file comes from a real URL.
- It CANNOT judge whether the image actually shows the object - that is the agent's job (look at
  each saved image, delete the wrong ones and re-save the manifest).
- Search engines change and block: any failure exits 3 with the exact message to tell the user.
Exit codes: 0 ok (>=1 image saved) | 2 usage error | 3 no network / search blocked.
"""
import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
DDG_HOST = os.environ.get("THREEDWS_DDG_HOST", "https://duckduckgo.com")


def die(msg, code=2):
    print(("ERROR: " if code == 2 else "CAPABILITY MISSING: ") + msg, file=sys.stderr)
    sys.exit(code)


def get(url, timeout, data=None, headers=None):
    h = {"User-Agent": UA}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, data=data, headers=h)
    return urllib.request.urlopen(req, timeout=timeout).read()


def search_images(query, count, min_width, timeout):
    """DuckDuckGo image search: vqd token from the html page, then the i.js JSON endpoint."""
    page = get(DDG_HOST + "/?q=" + urllib.parse.quote(query) + "&iax=images&ia=images", timeout).decode("utf-8", "replace")
    m = re.search(r'vqd=["\']?([\d-]+)["\']?', page)
    if not m:
        die("the search page did not expose a token (DuckDuckGo may have changed or blocked this network). "
            "Tell the user: \"I could not search for reference images from here.\" "
            "Options: enable the agent's browser/search tool, or send the images yourself into refs/.", 3)
    vqd = m.group(1)
    url = (DDG_HOST + "/i.js?l=es-en&o=json&q=" + urllib.parse.quote(query) +
           "&vqd=" + urllib.parse.quote(vqd) + "&f=,,,&p=1")
    raw = get(url, timeout, headers={"Referer": DDG_HOST + "/"}).decode("utf-8", "replace")
    data = json.loads(raw)
    out = []
    for r in data.get("results", []):
        try:
            w, h = int(r.get("width", 0)), int(r.get("height", 0))
        except (TypeError, ValueError):
            continue
        if w < min_width:
            continue
        out.append({"image": r.get("image"), "title": r.get("title", ""), "w": w, "h": h})
        if len(out) >= count:
            break
    return out


def download(url, path, timeout):
    body = get(url, timeout)
    if len(body) < 2048:  # tiny body is almost never a usable image
        return False
    with open(path, "wb") as f:
        f.write(body)
    return True


def ext_for(url):
    p = urllib.parse.urlparse(url).path.lower()
    for e in (".jpg", ".jpeg", ".png", ".webp"):
        if p.endswith(e):
            return e
    return ".jpg"


def main():
    ap = argparse.ArgumentParser(description="Find (or download) reference images of an object and save them "
                                             "with a views.json manifest for the 3D build.")
    ap.add_argument("--query", help="what to search (e.g. 'silla gamer')")
    ap.add_argument("--urls-file", help="text file with image URLs, one per line (the agent already found them)")
    ap.add_argument("--out", required=True, help="folder to save the images into (e.g. refs/silla/vistas)")
    ap.add_argument("--count", type=int, default=4)
    ap.add_argument("--min-width", type=int, default=400, help="skip images narrower than this (pixels)")
    ap.add_argument("--timeout", type=int, default=20)
    a = ap.parse_args()

    if not a.query and not a.urls_file:
        die("pass --query (search) or --urls-file (download URLs already found)")
    if a.query and a.urls_file:
        die("pass either --query or --urls-file, not both")
    if a.count < 1:
        die("--count must be >= 1")

    try:
        entries = []
        if a.urls_file:
            if not os.path.isfile(a.urls_file):
                die(f"urls file not found: {a.urls_file}")
            with open(a.urls_file, encoding="utf-8") as f:
                urls = [ln.strip() for ln in f if ln.strip()]
            if not urls:
                die(f"no URLs in {a.urls_file}")
            entries = [{"image": u, "title": "", "w": 0, "h": 0} for u in urls]
        else:
            entries = search_images(a.query, a.count, a.min_width, a.timeout)
    except urllib.error.URLError as e:
        die(f"network failure ({e.reason}). Tell the user: \"I could not reach the network to search references.\" "
            "Fallback: the user sends the images, saved into the --out folder.", 3)
    except Exception as e:  # noqa: BLE001 - report any search/engine problem honestly
        die(f"search failed ({type(e).__name__}: {e}). Tell the user: \"The reference search did not work here.\" "
            "Fallback: the user sends the images.", 3)

    if not entries:
        die("the search returned no usable image (nothing at or above --min-width). "
            "Retry with another query or --min-width lower, or ask the user for the images.", 3)

    os.makedirs(a.out, exist_ok=True)
    views = []
    saved = 0
    for e in entries:
        name = f"view{saved + 1:02d}{ext_for(e['image'])}"
        path = os.path.join(a.out, name)
        try:
            ok = download(e["image"], path, a.timeout)
        except Exception as ex:  # noqa: BLE001 - one bad URL must not sink the rest
            print(f"skip {e['image']}: {type(ex).__name__}: {ex}", file=sys.stderr)
            ok = False
        if ok:
            saved += 1
            views.append({"file": name, "source": e["image"], "title": e.get("title", ""),
                          "w": e.get("w", 0), "h": e.get("h", 0)})
    manifest = {"query": a.query or "(urls file)", "count_requested": a.count, "views": views,
                "saved": len(views)}
    with open(os.path.join(a.out, "views.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    print(json.dumps(manifest, indent=2, ensure_ascii=False))
    if not views:
        die("no image could be downloaded (all failed or were too small). "
            "Tell the user: \"I could not get the reference images.\" Fallback: the user sends them.", 3)
    sys.exit(0)


if __name__ == "__main__":
    main()