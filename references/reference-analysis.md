# Reference analysis (image or video)

Contents: What a reference can and cannot give · No reference yet (acquire it) · Several views of the same space · Image · Video · Room-scale · Checklist · How to compare a render · Findings table · Questions to ask · Using metrics

## What a reference can and cannot give
- **One image** = one viewpoint under one lighting. Visible silhouette, colors, proportions *as seen in
  perspective*, apparent materials. NOT available: back side, true depth/thickness, hidden joints,
  real scale. Anything about those is a guess: label it **inferred**.
- **Several images / a video** add viewpoints, so depth and the back become partly measurable, but only for
  what the frames actually show.
- Perspective distorts proportions (wide-angle lenses, foreshortening). Say when proportions may be skewed.
- Lighting is baked into photos: separate "color of the object" from "color of the light" and flag the doubt.

## Several views of the same space (photo sets of one room)
When the reference is 2+ photos of the SAME room from different sides (a common way to send a room):
1. **Prove they are one space**: name the elements that appear in more than one photo (the same bed,
   the same shelf, the same LED cornice). Shared elements = same room; different rooms = ask.
2. **Merge, never duplicate**: each physical object exists ONCE in the build. A desk visible in both
   photos is one desk.
3. **Complementary visibility**: each photo shows what the other hides (one sees the desk wall, the
   other the bed wall). Build the union and mark per element which view(s) measured it.
4. **Camera per view**: reconstruct an approximate camera position/orientation for each photo - that
   list becomes the verification shot list (`workflow.md` step 5): the render must be compared from
   those same viewpoints.
5. **Distances** between elements are measured only within one photo's perspective; across photos they
   are inferred until the shared elements anchor them.

## No reference yet (acquire it before building)
When the request has NO image/video/model attached and the result must look like a real thing:
1. **Research**: search for the real object (product photos, official specs, the manufacturer's page)
   or ask the user to photograph the real one. Save what you find to `refs/` in the project as files.
2. **Tag the acquired reference**: mark in the findings table which properties are measured (visible
   in the found photos) and which stay inferred (angles nobody published).
3. **Build against it and compare against it** - the same verification loop applies. A build with no
   reference at any point is declared as such in the delivery; it is never compared against nothing
   and called correct.

## Image
1. View it fully (zoom into details if the tool allows). Note format, aspect, background (uniform or not).
2. Identify the object class and the parts. List parts from large to small.
3. Estimate proportions as ratios between parts (e.g. head:body = 1:3), not absolute units.

## Room-scale (a photo of a room, not an object)
Analyze by zones, then by object, then by light: (a) the shell - walls, floor, ceiling, openings
(door/window) with their materials; (b) every furniture and prop, largest to smallest, with its parts
(the parts table of `from-scratch.md` starts here); (c) light sources - fixtures, LED strips, screens,
lamps - with colour and direction; (d) textiles - rug, bedding, curtains - with their material and
drape. Every object in the room gets a row in the findings table: an object with no row was not
analyzed, and the inventory check in the comparison will fail later.

### Each object gets its own reference loop
The user's room photos show each object from the room's angles only. For every object in the row
list, run the per-object loop of `from-scratch.md` ("The reference loop, object by object"): search
the object's own views (front/side/back/detail), save them to `refs/<objeto>/vistas/`, and fill the
object's parts citing those views. The user's photos keep authority for LAYOUT (where things are);
the searched views supply SHAPE (what each object really looks like). A part measured only in a
searched view is tagged as such - never blended into one indistinguishable "measured".
4. Record the palette (3-6 dominant colors, hex) and what is flat color vs gradient vs texture.
5. Materials: matte/glossy/metal/glass/emissive/fabric. Cue: highlights, reflections, softness.
6. Lighting: key direction, softness, color temperature, rim light, shadows, environment.
7. Camera: apparent focal length (flat vs wide), height, framing.

## Video
1. `python3 scripts/extract_frames.py clip.mp4 --out frames/ --count 12` (uniform) or `--mode scene` for cuts
   or turnarounds. Exit code 3 = no ffmpeg/OpenCV: ask the user for frames; do not pretend you saw the video.
2. Pick the 4-8 frames that show the most different viewpoints/poses; ignore blurred or duplicate ones.
3. Analyze each as an image, then merge: which parts are confirmed from several angles (measured),
   which come from one frame (single-view), which are never visible (inferred).
4. Motion: describe what moves (part, axis, range, rhythm, loop or not). Frames are samples; motion between
   them is unobserved. If motion matters, ask for the intended speed/loop.
5. A video does NOT give you captured animation data. Reproducing the motion is a manual/procedural
   re-creation (see `animation.md`); markerless motion capture is out of scope unless the user supplies a tool.

## Checklist (used for analysis AND for every verification round)
| Item | Look at | Typical failure |
|---|---|---|
| Silhouette | outline from the same camera angle | missing/extra parts, wrong stance |
| Proportions | ratios between parts | stretched limbs, wrong head size |
| Palette | dominant colors, contrast | saturation too high, wrong hue |
| Materials | roughness/metalness, transparency, emissive | everything looks like plastic |
| Lighting | direction, softness, shadows, environment | flat lighting, wrong mood |
| Composition | framing, camera angle, background | object too small/cropped |
| Motion (if any) | axes, range, timing, loop seam | popping at the loop, wrong axis |

## How to compare a render with this checklist
- Build the shot list from the reference's own viewpoints (one still per view; for a photo set, see
  "Several views of the same space"). Capture the render from the SAME viewpoints (a still mode with
  camera URL params + a ready handshake, the pattern of `assets/viewer-template.html?capture=1`).
- Put reference and render side by side and walk the rows above ONE BY ONE. Tag each row:
  **measured** (visible difference: name it - "monitors black vs. code on screen"),
  **inferred** (this angle cannot tell) or **unknown** (hidden in both). A row is "OK" only when the
  side-by-side was actually done.
- **Inventory**: every object in the reference exists in the render, nothing is invented. A missing
  rug, PC, plant or a black screen where the reference shows content is a measured difference.
- Capture the render half with `capture.py` (GLB) or `still.py` (custom scene with a still mode);
  `compare_images.py` numbers are SUPPORT when both images are files on disk (save the reference
  first, even if it arrived in a chat); otherwise declare "visual comparison only".

## Findings table (produce this before building)
```
| Part / property | Value | Source |
| body width:height | 1 : 1.6 | measured (single view, perspective ~wide) |
| back side | symmetric, plain | inferred |
| main color | #c83c3c | measured (photo lighting warm; true color uncertain) |
| arm motion | swings +-25 deg around Z, ~2 s loop | measured from frames 3-7 |
```
Sources are exactly: **measured**, **inferred**, **unknown**. Never write an inferred value as if measured.

## Questions worth asking (only when the answer changes the build)
- "Is this a faithful copy or a starting point?" (mode)
- "Do you know the real size or the part that must stay exact?"
- "What does the back look like, or should I mirror/simplify it?"
- "Should it move? Which parts, loop or one-shot?"

## Using metrics (`compare_images.py`)
Needs Pillow. Compare reference vs render **from the same framing and on a plain background** or the
silhouette/palette numbers are unreliable (the script warns). IoU/SSIM/palette overlap tell you WHERE to
look; they cannot see depth, material quality or mood. A high score never replaces the checklist.
