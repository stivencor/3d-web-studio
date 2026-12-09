#!/usr/bin/env python3
"""search_refs.py - find and save reference images of an object for the 3D build.

The per-object reference loop (references/from-scratch.md "Reference acquisition, object by
object") needs reference IMAGES to build against. Preferred: the agent's own browser/search
tools. This script is the FALLBACK when the host has none (or to download URLs the agent already
found). Python standard library only; needs network (see env_check.py).

Usage
  python3 search_refs.py --query "silla gamer" --out refs/silla/vistas [--count 4] [--min-width 400]
  python3 search_refs.py --urls-file found.txt --out refs/monitor/vistas   # download URLs the agent found
  python3 search_refs.py --game-asset zombie_game --out refs/zombie_game/vistas [--count 8]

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


def sniff_image(body):
    """Return the real image extension from magic bytes, or None. An HTML error page is not an image."""
    if body[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if body[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if body[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if body[:4] == b"RIFF" and body[8:12] == b"WEBP":
        return ".webp"
    if body[:2] == b"BM":
        return ".bmp"
    return None


def download(url, out_dir, base_name, timeout):
    """Fetch one URL and save it only if the bytes really are an image. Returns the saved file name or None."""
    body = get(url, timeout)
    ext = sniff_image(body)
    if not ext or len(body) < 2048:  # tiny body or a non-image (error page, redirect HTML)
        return None
    name = base_name + ext
    with open(os.path.join(out_dir, name), "wb") as f:
        f.write(body)
    return name


# --------------------------------------------------------------------------- game asset query presets
GAME_ASSET_QUERIES = {
    # Enemies
    "zombie": [
        "zombie front view", "zombie side view", "zombie back view",
        "zombie walking animation reference", "zombie attack pose",
        "zombie crawling", "zombie dead", "zombie head closeup"
    ],
    "zombie_horde": [
        "zombie horde top down", "zombie crowd perspective", "zombie swarm",
        "zombie apocalypse street", "zombie horde night"
    ],
    "mutant": [
        "mutant creature design", "mutant monster concept art",
        "mutant humanoid anatomy", "mutant boss design"
    ],
    # Weapons
    "pistol": [
        "pistol side view reference", "pistol top view", "pistol grip detail",
        "pistol reload animation reference", "handgun anatomy"
    ],
    "rifle": [
        "assault rifle side view", "rifle top view", "rifle iron sights",
        "AR15 anatomy", "AK47 reference", "tactical rifle"
    ],
    "shotgun": [
        "shotgun side view", "shotgun pump action", "shotgun barrel detail",
        "combat shotgun reference"
    ],
    "melee_weapon": [
        "baseball bat reference", "axe weapon reference", "machete side view",
        "crowbar weapon", "fire axe reference", "sword reference"
    ],
    "grenade": [
        "fragmentation grenade reference", "grenade pin detail", "grenade explosion reference"
    ],
    # Vehicles
    "car": [
        "car side view reference", "car top view", "car front view", "car rear view",
        "sedan anatomy", "car wheel detail", "car interior reference"
    ],
    "truck": [
        "pickup truck side view", "truck top view", "truck bed detail",
        "semi truck reference", "military truck"
    ],
    "motorcycle": [
        "motorcycle side view", "motorcycle top view", "motorcycle engine detail",
        "dirt bike reference", "sport bike reference"
    ],
    "helicopter": [
        "helicopter side view", "helicopter top view", "helicopter rotor detail",
        "attack helicopter reference", "transport helicopter"
    ],
    # Environment
    "building": [
        "building exterior reference", "building interior reference",
        "abandoned building", "hospital interior", "school hallway",
        "apartment interior", "office interior", "warehouse interior"
    ],
    "street": [
        "urban street reference", "abandoned street", "post apocalyptic street",
        "street with cars", "alleyway reference", "crosswalk reference"
    ],
    "forest": [
        "forest ground reference", "tree bark texture", "forest floor",
        "dense forest reference", "dead forest", "pine forest"
    ],
    "interior_room": [
        "room interior reference", "living room reference", "bedroom reference",
        "kitchen reference", "bathroom reference", "basement reference"
    ],
    # Props
    "furniture": [
        "chair reference", "table reference", "desk reference", "bed reference",
        "cabinet reference", "shelf reference", "couch reference"
    ],
    "medical": [
        "first aid kit reference", "medkit reference", "bandage reference",
        "syringe reference", "pill bottle reference", "defibrillator reference"
    ],
    "ammo": [
        "ammo box reference", "bullet reference", "magazine reference",
        "ammo belt reference", "shell casing reference"
    ],
    "food": [
        "canned food reference", "water bottle reference", "MRE reference",
        "ration pack reference", "energy bar reference"
    ],
    # Game genre presets
    "zombie_game": [
        "zombie", "zombie_horde", "mutant",
        "pistol", "rifle", "shotgun", "melee_weapon", "grenade",
        "car", "truck", "motorcycle",
        "building", "street", "forest", "interior_room",
        "medical", "ammo", "food"
    ],
    "survival_game": [
        "building", "street", "forest", "interior_room",
        "car", "truck", "motorcycle",
        "medical", "ammo", "food",
        "campfire reference", "tent reference", "backpack reference"
    ],
    "fps_game": [
        "pistol", "rifle", "shotgun", "grenade",
        "building", "street", "interior_room",
        "medical", "ammo"
    ],
    "rpg_game": [
        "building", "street", "forest", "interior_room",
        "furniture", "medical", "food",
        "sword reference", "shield reference", "armor reference",
        "potion reference", "chest reference"
    ],
}


def get_game_queries(asset_type, _depth=0):
    """Expand a preset into search queries. Genre presets name other presets; expand those too."""
    key = (asset_type or "").strip().lower()
    items = GAME_ASSET_QUERIES.get(key)
    if items is None or _depth > 2:
        return [asset_type]
    out = []
    for item in items:
        for q in get_game_queries(item, _depth + 1) if item.strip().lower() in GAME_ASSET_QUERIES else [item]:
            if q not in out:
                out.append(q)
    return out


def search_game_asset(asset_type, out_dir, count=4, min_width=400, timeout=20):
    """Search several views of a game asset type and save them with a views.json manifest."""
    if count < 1:
        die("--count must be >= 1")
    queries = get_game_queries(asset_type)
    per_query = max(1, min(count, count // max(1, len(queries)) + 1))
    all_entries = []

    for query in queries:
        print(f"Searching: {query}")
        try:
            all_entries.extend(search_images(query, per_query, min_width, timeout))
        except SystemExit:
            raise
        except Exception as e:  # noqa: BLE001 - one blocked query must not sink the rest
            print(f"  Warning: search failed for '{query}': {e}")
        if len(all_entries) >= count * 3:  # enough candidates: do not walk 100 queries for nothing
            break

    seen = set()
    unique = []
    for e in all_entries:
        url = e.get("image", "")
        if url and url not in seen:
            seen.add(url)
            unique.append(e)

    os.makedirs(out_dir, exist_ok=True)
    views = []
    saved = 0
    for e in unique[:max(count * 2, count)]:
        try:
            name = download(e["image"], out_dir, f"view{saved + 1:02d}", timeout)
        except Exception:  # noqa: BLE001 - one bad URL must not sink the rest
            name = None
        if name:
            saved += 1
            views.append({"file": name, "source": e["image"], "title": e.get("title", ""),
                          "w": e.get("w", 0), "h": e.get("h", 0)})
        if saved >= count:
            break

    manifest = {"asset_type": asset_type, "queries_used": queries, "views": views, "saved": len(views)}
    with open(os.path.join(out_dir, "views.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    print(json.dumps(manifest, indent=2, ensure_ascii=False))

    if not views:
        die(f"no images could be downloaded for {asset_type} "
            f"(the search returned nothing usable above {min_width}px, or every download failed). "
            "Tell the user: \"I could not get reference images for this asset.\" "
            "Options: use the agent's browser/search tool, or send the images into the --out folder.", 3)


def main():
    ap = argparse.ArgumentParser(description="Find (or download) reference images of an object and save them "
                                             "with a views.json manifest for the 3D build. "
                                             "Includes game asset presets (--game-asset).")
    ap.add_argument("--query", help="what to search (e.g. 'silla gamer')")
    ap.add_argument("--game-asset", help="game asset preset (zombie, pistol, rifle, car, building, zombie_game, survival_game, fps_game, rpg_game, etc.)")
    ap.add_argument("--urls-file", help="text file with image URLs, one per line (the agent already found them)")
    ap.add_argument("--out", required=True, help="folder to save the images into (e.g. refs/silla/vistas)")
    ap.add_argument("--count", type=int, default=4)
    ap.add_argument("--min-width", type=int, default=400, help="skip images narrower than this (pixels)")
    ap.add_argument("--timeout", type=int, default=20)
    a = ap.parse_args()

    chosen = [x for x in (a.query, a.game_asset, a.urls_file) if x]
    if not chosen:
        die("pass --query (search), --game-asset (preset), or --urls-file (download URLs already found)")
    if len(chosen) > 1:
        die("pass exactly one of --query, --game-asset, or --urls-file")
    if a.count < 1:
        die("--count must be >= 1")

    if a.game_asset:
        search_game_asset(a.game_asset, a.out, a.count, a.min_width, a.timeout)
        return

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
        try:
            name = download(e["image"], a.out, f"view{saved + 1:02d}", a.timeout)
        except Exception as ex:  # noqa: BLE001 - one bad URL must not sink the rest
            print(f"skip {e['image']}: {type(ex).__name__}: {ex}", file=sys.stderr)
            name = None
        if name:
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