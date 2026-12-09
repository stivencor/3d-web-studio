# Workflow: reference -> analysis -> reconstruction -> verification -> delivery

Read this first on any task that starts from an image, a video, or an existing model.
Contents: 0 Setup · 1 Intake · 2 Analyze · 3 Route · 4 Build · 5 Verify loop · 6 Deliver · Report template

## 0. Setup (always)
Run `python3 scripts/env_check.py`. The result decides which routes exist in THIS environment
(video frames, metrics, headless render, optimization, Blender). Plan only with what is available and
say so when a capability is missing. Skipping this is how agents promise a render they cannot produce.

## 1. Intake (ask only what changes the work)
Settle these four things. Infer what the request already answers; ask the rest in ONE short message.
1. **Mode**: *Follow* (reproduce the reference/design faithfully, no creative changes) or *Improve*
   (reproduce, then propose improvements). Default when unclear: ask. Even in Improve mode, nothing is
   applied without approval (see `improvements.md`).
2. **Target**: web page section, product viewer, game asset, visualization, or just the model file.
3. **Engine**: Three.js by default; R3F/Babylon/PlayCanvas/model-viewer if the project uses them
   (`engine-translation.md`).
4. **Audience/device**: desktop only or mobile too (sets budgets, `performance-a11y.md`).
No reference at all (the user wants a 3D scene/page built from nothing)? Ask the four brief questions
in `from-scratch.md` (goal, interaction, engine, device) instead.
If the reference is someone else's copyrighted character, logo or product and the result will be
published, mention it once and ask about usage rights; do not present a copy as an original.

## 2. Analyze the reference
Follow `reference-analysis.md`. Output a table where every finding is tagged **measured**, **inferred**
or **unknown**. One image = one viewpoint: depth, back side and thickness are inferred, say so.

## 3. Route
- Existing model (.glb/.gltf): inspect + validate first (`glb_inspect.py`, `glb_validate.py`).
  Other formats: `tool-routing.md` (convert to glTF).
- Rig/animation needed: `rigging-router.md` classifies the object (mechanical / humanoid / creature)
  and picks the route and the confidence layer.
- Reconstruction: **interpretive by default** (primitives, procedural geometry, shaders, lights built in
  code from the analysis). **Faithful** (photogrammetry, splats, image-to-3D) only if the user wants it AND
  tools/services are actually available (`faithful-reconstruction.md`).
- No reference (scene, 3D page or configurator from scratch): `from-scratch.md` (brief -> **the
  per-object reference loop in the browser** -> smallest scene first -> grow -> verify each increment).
- With a reference: run the per-object reference loop TOO - the user photos anchor the layout, the
  searched views complete each object's shape (`reference-analysis.md` "Each object gets its own
  reference loop").

## 4. Build
- Interpretive: decompose the reference into parts (see analysis table). Build each PART (geometry
  class, material, thickness, anchor - the discipline in `from-scratch.md` "Integral decomposition")
  with Three.js or with `glb_build_rig.py` when a rig/animation is needed, then ASSEMBLE with measured
  contact and consistent axes ("Assembly and spatial coherence"). Apply palette and materials from the
  analysis - per part, not one flat material.
- Every object with more than one material or function gets its PARTS TABLE filled first
  (`from-scratch.md`): part, geometry class, material, real section, attachment, detail level
  (hero/prop/background). One-row tables mean the object was not really looked at.
- Build order follows what the user sees first (entry view, path, far zones); detail by distance uses
  three levels swapped by camera distance, and the experience preloads chunks toward the walking
  direction (`from-scratch.md` "Detail by distance and motion"). Never-visible parts carry minimum
  thickness only.
- Start from `assets/viewer-template.html` to view results; never leave the user without a way to open them.
- Keep the result editable: named nodes, named materials, parameters at the top of the file.

## 5. Verify loop (max 5 iterations, default 3)
Each round:
1. Render into `shots/`:
   - GLB/model: `python3 scripts/capture.py model.glb --out shots/ --views front,left,top,iso`.
   - Custom scene (code-built room/page): the scene MUST expose a still mode - camera position and
     orientation as URL parameters plus a "first frame drawn" handshake, the same pattern as
     `assets/viewer-template.html?capture=1` (`window.__READY`). Then
     `python3 scripts/still.py --root . --views shots.json` walks the shot list. Without a still
     mode the same viewpoint cannot be reproduced and the comparison below is not repeatable.
   - If no browser: say "I could not verify visually", give the user the viewer command, ask for a screenshot.
2. **Compare render against reference, shot by shot** (this is the core of the loop, not an extra):
   - The shot list comes from the reference's own viewpoints (one still per perspective; see
     `reference-analysis.md` "Several views of the same space"). Compare SIDE BY SIDE from the SAME
     viewpoint - a render compared from a different angle proves nothing.
   - Walk the checklist row by row (silhouette, proportions, palette, materials, lighting,
     composition, motion) and tag every row **measured** (visible difference), **inferred** (cannot
     tell from this angle) or **unknown**. A row marked "OK" without a side-by-side comparison is NOT
     verification (Rule 2).
   - Metrics are SUPPORT, never a verdict: `compare_images.py` needs BOTH images on disk - save the
     reference first (including one that arrived in the chat) as a file. If it cannot be saved,
     declare "visual comparison only" and say so in the report.
3. Validate the file: `glb_validate.py` (errors must be zero before delivery).
4. Write the round report (template below), fix the largest differences, repeat.
Stop when the checklist shows no major differences or the iteration limit is reached; then list what still
differs. Do not keep polishing silently past the limit.

## 6. Deliver
- Files + how to open them (one command). State confidence layer (core / guided / best effort).
- State what is measured vs inferred, what could not be verified, and any automatic corrections
  (with the change-log ids so they can be undone).
- Improvement proposals as a numbered list (`improvements.md`). Reply in the user's language.
- **Git hygiene (when the project is a git repository)**: make sure `.gitignore` covers what the
  skill generates - `refs/` (searched reference images) and `shots/` (verification stills), which are
  regenerable receipts, not deliverables. The update is ADDITIVE and ANNOUNCED: create the file if it
  does not exist, NEVER remove the user's existing lines, and print exactly which lines were added.
  The analysis and verification documents stay tracked - they are the project's record. If the folder
  is not a git repository, say so and do nothing (no .git folder is created by the skill).
- **Workspace hygiene**: anything written only to test (scratch script, fixture, probe, downloaded
  sample) is temporary - keep it outside the project (system temp dir) or in `_scratch/`, and delete
  it before delivery. Never deliver a second copy of a file that already exists. List what you removed
  next to the deliverables; only the outputs the user asked for (`refs/`, `shots/`, models, analysis
  and verification documents) stay.

## Round report template
```
Round N/limit
Changed: <what you changed since last round>
Still differs: <silhouette | proportions | palette | materials | lighting | composition> -> <detail>
Measured: <numbers from tools>   Inferred: <what the reference could not show>
Verification: <render + checklist | file validation only | not verified (reason)>
```
