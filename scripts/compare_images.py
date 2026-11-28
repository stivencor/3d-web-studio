#!/usr/bin/env python3
"""compare_images.py - SUPPORTING metrics to compare a reference image with a render.
Requires Pillow (numpy not needed). These numbers inform the visual checklist; they are
never a verdict: a render can score well and look wrong (and the reverse).

Usage
  python3 compare_images.py reference.png render.png [--size 128] [--diff-image diff.png] [--json]

Metrics (all on images resized to the same square canvas, letterboxed):
  silhouette_iou      overlap of foreground masks (needs a fairly uniform background)
  bbox                aspect ratio, fill ratio and centre offset of the foreground bounding box
  palette             dominant colours of each image + histogram intersection (0-1)
  mean_color_delta    distance between mean foreground colours (0 = same, ~441 = black vs white)
  ssim_gray           structural similarity of grayscale 64x64 versions (-1..1)
Exit codes: 0 ok | 2 error | 3 Pillow missing (message explains the fallback).
"""
import argparse
import json
import math
import sys

MISSING = """CAPABILITY MISSING: Pillow (PIL) is not installed, so numeric comparison is unavailable.
Fallback: compare the two images with the visual checklist in references/reference-analysis.md and say
explicitly that no metrics were computed. If installs are allowed: pip install pillow."""

try:
    from PIL import Image, ImageChops
except ImportError:
    Image = None


def pixels(im):
    """Flat pixel list; works on old Pillow (getdata) and new Pillow (get_flattened_data)."""
    return list(im.get_flattened_data()) if hasattr(im, "get_flattened_data") else list(im.getdata())


def die(msg, code=2):
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(code)


def load_square(path, size):
    try:
        im = Image.open(path)
        im.load()
    except (OSError, ValueError) as e:
        die(f"cannot open image {path}: {e}")
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        has_alpha = im.getchannel("A").getextrema()[0] < 250
        im = Image.alpha_composite(bg, im) if has_alpha else im
    im = im.convert("RGB")
    orig = im.size
    scale = size / max(im.size)
    w, h = max(1, round(im.size[0] * scale)), max(1, round(im.size[1] * scale))
    im = im.resize((w, h), Image.LANCZOS)
    canvas = Image.new("RGB", (size, size), (0, 0, 0))
    border = pixels(im.crop((0, 0, w, 1))) + pixels(im.crop((0, h - 1, w, h))) + \
        pixels(im.crop((0, 0, 1, h))) + pixels(im.crop((w - 1, 0, w, h)))
    med = tuple(sorted(c[k] for c in border)[len(border) // 2] for k in range(3))
    canvas.paste(Image.new("RGB", (size, size), med))
    canvas.paste(im, ((size - w) // 2, (size - h) // 2))
    spread = sum(math.sqrt(sum((c[k] - med[k]) ** 2 for k in range(3))) for c in border) / len(border)
    return canvas, orig, med, spread


def mask_of(im, bg, thr=40):
    px = pixels(im)
    return [math.sqrt(sum((p[k] - bg[k]) ** 2 for k in range(3))) > thr for p in px], px


def bbox(mask, size):
    xs = [i % size for i, m in enumerate(mask) if m]
    ys = [i // size for i, m in enumerate(mask) if m]
    if not xs:
        return None
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    w, h = x1 - x0 + 1, y1 - y0 + 1
    return {"aspect_w_over_h": round(w / h, 3), "fill_ratio": round(sum(mask) / (w * h), 3),
            "center": [round((x0 + x1) / 2 / size, 3), round((y0 + y1) / 2 / size, 3)],
            "size_frac": [round(w / size, 3), round(h / size, 3)]}


def dominant(px, mask, k=5):
    fg = [p for p, m in zip(px, mask) if m] or px
    if len(fg) > 4000:
        fg = fg[::len(fg) // 4000]
    strip = Image.new("RGB", (len(fg), 1))
    strip.putdata(fg)
    q = strip.quantize(colors=k, method=Image.MEDIANCUT)
    pal = q.getpalette()[:k * 3]
    counts = sorted(q.getcolors(), reverse=True)
    tot = sum(c for c, _ in counts)
    return [{"hex": "#%02x%02x%02x" % tuple(pal[i * 3:i * 3 + 3]), "share": round(c / tot, 3)} for c, i in counts]


def hist(px, mask, bins=4):
    h = {}
    fg = [p for p, m in zip(px, mask) if m] or px
    for r, g, b in fg:
        key = (r * bins // 256, g * bins // 256, b * bins // 256)
        h[key] = h.get(key, 0) + 1
    t = sum(h.values())
    return {k: v / t for k, v in h.items()}


def mean_color(px, mask):
    fg = [p for p, m in zip(px, mask) if m] or px
    return [sum(p[k] for p in fg) / len(fg) for k in range(3)]


def ssim_gray(a, b, n=64, win=8, step=4):
    ga = pixels(a.resize((n, n), Image.LANCZOS).convert("L"))
    gb = pixels(b.resize((n, n), Image.LANCZOS).convert("L"))
    C1, C2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    vals = []
    for y in range(0, n - win + 1, step):
        for x in range(0, n - win + 1, step):
            wa = [ga[(y + j) * n + x + i] for j in range(win) for i in range(win)]
            wb = [gb[(y + j) * n + x + i] for j in range(win) for i in range(win)]
            ma, mb = sum(wa) / len(wa), sum(wb) / len(wb)
            va = sum((v - ma) ** 2 for v in wa) / len(wa)
            vb = sum((v - mb) ** 2 for v in wb) / len(wb)
            cov = sum((p - ma) * (q - mb) for p, q in zip(wa, wb)) / len(wa)
            vals.append(((2 * ma * mb + C1) * (2 * cov + C2)) / ((ma * ma + mb * mb + C1) * (va + vb + C2)))
    return sum(vals) / len(vals)


def main():
    ap = argparse.ArgumentParser(description="Supporting image comparison metrics (not a verdict).")
    ap.add_argument("reference")
    ap.add_argument("render")
    ap.add_argument("--size", type=int, default=128)
    ap.add_argument("--diff-image")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if Image is None:
        print(MISSING, file=sys.stderr)
        sys.exit(3)
    if not 32 <= a.size <= 512:
        die("--size must be between 32 and 512")
    ra, oa, bga, spa = load_square(a.reference, a.size)
    rb, ob, bgb, spb = load_square(a.render, a.size)
    ma, pa = mask_of(ra, bga)
    mb, pb = mask_of(rb, bgb)
    inter = sum(1 for x, y in zip(ma, mb) if x and y)
    union = sum(1 for x, y in zip(ma, mb) if x or y)
    ha, hb = hist(pa, ma), hist(pb, mb)
    inter_h = sum(min(ha.get(k, 0), hb.get(k, 0)) for k in set(ha) | set(hb))
    mca, mcb = mean_color(pa, ma), mean_color(pb, mb)
    reliable = spa < 25 and spb < 25
    res = {
        "inputs": {"reference_size": list(oa), "render_size": list(ob), "background_estimate": {"reference": list(bga), "render": list(bgb)},
                   "background_uniform": reliable},
        "silhouette_iou": round(inter / union, 3) if union else None,
        "bbox": {"reference": bbox(ma, a.size), "render": bbox(mb, a.size)},
        "palette": {"reference": dominant(pa, ma), "render": dominant(pb, mb), "histogram_intersection": round(inter_h, 3)},
        "mean_color_delta": round(math.sqrt(sum((x - y) ** 2 for x, y in zip(mca, mcb))), 1),
        "ssim_gray": round(ssim_gray(ra, rb), 3),
        "warnings": [],
        "disclaimer": "Supporting metrics only. They cannot judge proportions in depth, materials, lighting mood or correctness. "
                      "Decide with the visual checklist; use these to spot what to look at.",
    }
    if not reliable:
        res["warnings"].append("Background is not uniform in at least one image: silhouette, bbox and palette are unreliable. Prefer the checklist, or render on a plain background.")
    if abs(oa[0] / oa[1] - ob[0] / ob[1]) > 0.05:
        res["warnings"].append("The two images have different aspect ratios; compare from the same camera framing for meaningful numbers.")
    if a.diff_image:
        diff = ImageChops.difference(ra, rb)
        sheet = Image.new("RGB", (a.size * 3, a.size))
        for i, im in enumerate((ra, rb, diff)):
            sheet.paste(im, (i * a.size, 0))
        sheet = sheet.resize((sheet.width * 2, sheet.height * 2), Image.NEAREST)
        sheet.save(a.diff_image)
        res["diff_image"] = a.diff_image + " (reference | render | absolute difference)"
    if a.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"silhouette IoU: {res['silhouette_iou']}   SSIM(gray): {res['ssim_gray']}   mean colour delta: {res['mean_color_delta']}   palette overlap: {res['palette']['histogram_intersection']}")
        for who in ("reference", "render"):
            print(f"{who:>9} bbox: {res['bbox'][who]}  palette: {[c['hex'] for c in res['palette'][who]]}")
        for w in res["warnings"]:
            print("WARNING: " + w)
        print(res["disclaimer"])


if __name__ == "__main__":
    main()
