#!/usr/bin/env python3
"""extract_frames.py - pull a small, useful set of frames from a video for analysis.
Python standard library; uses ffmpeg (preferred) or OpenCV if either is installed.

Usage
  python3 extract_frames.py clip.mp4 --out frames/ [--count 12] [--mode uniform|scene]
                            [--start S] [--end E] [--max-width 1280] [--format png|jpg]

Writes frames/frame_001.png ... and frames/frames.json (file + timestamp for each frame).
Exit codes: 0 ok | 2 error (bad input, extraction failed) | 3 capability missing
(no ffmpeg and no OpenCV: the message lists what to do instead - ask the user for frames).

Modes
  uniform  evenly spaced timestamps (default; predictable)
  scene    frames at visual changes (good for cuts or object turnarounds); falls back to uniform
           when fewer than 3 changes are detected.
A handful of frames shows several viewpoints; it does NOT capture motion between them.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")
MISSING_MSG = """CAPABILITY MISSING: neither ffmpeg nor OpenCV (cv2) is available, so video frames cannot be extracted here.
What to do instead (pick one):
  1. Ask the user for 6-12 frames (PNG/JPG), ideally from different viewpoints, or a few screenshots of the video.
  2. If the environment allows installs and has network: install ffmpeg (system package) or `pip install opencv-python-headless`.
  3. If the user can run commands: ffmpeg -i clip.mp4 -vf fps=1 frames/f_%03d.png
Do not pretend the video was analyzed. State plainly that no frames were extracted."""


def die(msg, code=2):
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(code)


def probe(video):
    info = {"duration_s": None, "width": None, "height": None, "fps": None}
    if shutil.which("ffprobe"):
        try:
            r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                "stream=width,height,r_frame_rate,duration:format=duration", "-of", "json", video],
                               capture_output=True, text=True, timeout=30)
            d = json.loads(r.stdout or "{}")
            st = (d.get("streams") or [{}])[0]
            info["width"], info["height"] = st.get("width"), st.get("height")
            rf = st.get("r_frame_rate", "0/1").split("/")
            if len(rf) == 2 and float(rf[1] or 0):
                info["fps"] = round(float(rf[0]) / float(rf[1]), 3)
            dur = st.get("duration") or d.get("format", {}).get("duration")
            info["duration_s"] = float(dur) if dur not in (None, "N/A") else None
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    if info["duration_s"] is None and shutil.which("ffmpeg"):
        r = subprocess.run(["ffmpeg", "-hide_banner", "-i", video], capture_output=True, text=True)
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.?\d*)", r.stderr)
        if m:
            info["duration_s"] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    return info


def ffmpeg_uniform(video, times, outdir, width, ext):
    frames = []
    for i, t in enumerate(times, 1):
        name = f"frame_{i:03d}.{ext}"
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{t:.3f}", "-i", video, "-frames:v", "1",
               "-vf", f"scale='min({width},iw)':-2", os.path.join(outdir, name)]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0 or not os.path.isfile(os.path.join(outdir, name)):
            continue
        frames.append({"file": name, "time_s": round(t, 3)})
    return frames


def ffmpeg_scene(video, count, outdir, width, ext, start, end):
    pattern = os.path.join(outdir, f"scene_%03d.{ext}")
    cmd = ["ffmpeg", "-hide_banner", "-y"]
    if start:
        cmd += ["-ss", str(start)]
    if end:
        cmd += ["-to", str(end)]
    cmd += ["-i", video, "-vf", f"select='gt(scene,0.3)',showinfo,scale='min({width},iw)':-2", "-vsync", "vfr", "-frames:v", str(count), pattern]
    r = subprocess.run(cmd, capture_output=True, text=True)
    stamps = [float(x) + (start or 0) for x in re.findall(r"pts_time:([0-9.]+)", r.stderr)]
    files = sorted(f for f in os.listdir(outdir) if f.startswith("scene_"))
    return [{"file": f, "time_s": round(stamps[i], 3) if i < len(stamps) else None} for i, f in enumerate(files)]


def cv2_uniform(video, times, outdir, width, ext):
    import cv2  # noqa: E402
    cap = cv2.VideoCapture(video)
    if not cap.isOpened():
        die(f"OpenCV could not open {video}")
    frames = []
    for i, t in enumerate(times, 1):
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, img = cap.read()
        if not ok:
            continue
        h, w = img.shape[:2]
        if w > width:
            img = cv2.resize(img, (width, int(h * width / w)))
        name = f"frame_{i:03d}.{ext}"
        cv2.imwrite(os.path.join(outdir, name), img)
        frames.append({"file": name, "time_s": round(t, 3)})
    cap.release()
    return frames


def cv2_duration(video):
    import cv2
    cap = cv2.VideoCapture(video)
    fps, n = cap.get(cv2.CAP_PROP_FPS) or 0, cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()
    return {"duration_s": round(n / fps, 3) if fps and n else None, "width": w or None, "height": h or None, "fps": round(fps, 3) or None}


def main():
    ap = argparse.ArgumentParser(description="Extract frames from a video.")
    ap.add_argument("video")
    ap.add_argument("--out", default="frames")
    ap.add_argument("--count", type=int, default=12)
    ap.add_argument("--mode", choices=["uniform", "scene"], default="uniform")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--end", type=float, default=None)
    ap.add_argument("--max-width", type=int, default=1280)
    ap.add_argument("--format", choices=["png", "jpg"], default="png")
    a = ap.parse_args()

    if not os.path.isfile(a.video):
        die(f"file not found: {a.video}")
    if not 1 <= a.count <= 60:
        die("--count must be between 1 and 60")
    if a.video.lower().endswith(IMAGE_EXT):
        print(json.dumps({"source": a.video, "note": "Input is already an image; no extraction needed.", "frames": [{"file": a.video, "time_s": None}]}, indent=2))
        return
    have_ff = bool(shutil.which("ffmpeg"))
    try:
        import cv2  # noqa: F401
        have_cv = True
    except ImportError:
        have_cv = False
    if not have_ff and not have_cv:
        print(MISSING_MSG, file=sys.stderr)
        sys.exit(3)

    info = probe(a.video) if have_ff else cv2_duration(a.video)
    dur = info["duration_s"]
    if not dur:
        die("could not read the video duration; the file may be corrupt or an unsupported codec.")
    start = max(0.0, a.start)
    end = min(a.end, dur) if a.end else dur
    if end <= start:
        die(f"empty time window (start {start}s, end {end}s, duration {dur:.2f}s)")
    os.makedirs(a.out, exist_ok=True)
    for f in os.listdir(a.out):  # clear stale frames from a previous run
        if re.match(r"(frame|scene)_\d+\.(png|jpg)$", f):
            os.remove(os.path.join(a.out, f))

    span = end - start
    times = [start + (i + 0.5) * span / a.count for i in range(a.count)]
    notes, engine, mode_used = [], "ffmpeg" if have_ff else "opencv", a.mode
    if a.mode == "scene":
        if have_ff:
            frames = ffmpeg_scene(a.video, a.count, a.out, a.max_width, a.format, start if start else None, a.end)
            if len(frames) < 3:
                notes.append(f"Only {len(frames)} scene change(s) detected; fell back to uniform sampling.")
                for f in frames:
                    os.remove(os.path.join(a.out, f["file"]))
                mode_used = "uniform"
                frames = ffmpeg_uniform(a.video, times, a.out, a.max_width, a.format)
        else:
            notes.append("scene mode needs ffmpeg; used uniform sampling with OpenCV.")
            mode_used = "uniform"
            frames = cv2_uniform(a.video, times, a.out, a.max_width, a.format)
    else:
        frames = ffmpeg_uniform(a.video, times, a.out, a.max_width, a.format) if have_ff else cv2_uniform(a.video, times, a.out, a.max_width, a.format)
    if not frames:
        die("no frames could be extracted (unsupported codec or corrupt file?).")
    manifest = {"source": a.video, "engine": engine, "mode": mode_used, "video": info, "frames": frames, "notes": notes + [
        "Frames are samples, not the whole motion. Anything that happens between frames is unobserved."]}
    with open(os.path.join(a.out, "frames.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
