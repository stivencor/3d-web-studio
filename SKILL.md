---
name: 3d-web-studio
description: Web 3D design, reconstruction and improvement from an image, video, design or existing 3D model (diseño 3D web, reconstruir, recrear, mejorar, modelo 3D). Use whenever the user wants to rebuild or follow a visual reference in 3D for the web, inspect or edit GLB/glTF files, work with meshes, materials, bones/rigging/skeleton (huesos, rig), animations, morph targets, or build Three.js, React Three Fiber, Babylon, PlayCanvas or model-viewer scenes, even if they do not say "3D" explicitly (e.g. "recréalo en 3D", "anima este modelo", "optimiza este glb", "analiza esta imagen y hazla en three.js"). Covers analysis, reconstruction, rigging, animation, verification and improvement proposals. Also use for building interactive 3D web scenes from scratch - hero sections, scroll-driven stories, product configurators, 3D experiences and 3D data visualizations - with no reference file (three.js desde cero, escena 3D interactiva, configurador 3D, pagina con 3D). Reply in the user's language.
compatibility: Core scripts need only Python 3.8+ (standard library; tested on 3.12). Optional - ffmpeg or OpenCV (video), Pillow (image metrics), a headless browser (renders), Node/Blender/gltf-transform (heavy optimization, conversion). Missing tools are detected and reported, never assumed.
license: MIT
metadata:
  version: 0.1.0
  repo: https://github.com/stivencor/3d-web-studio
---

# 3D Web Studio

Turns a visual reference (image, video, design, or an existing 3D file) into a working web 3D result, verifies
it, and proposes improvements. It works with any agent that can read images and run Python; every optional
capability degrades with a clear message instead of failing silently.

**Language**: always reply in the language the user writes in. This file and the references are in English
because API and 3D terms are; that does not change the language of your answers.

## Step 0 - Know your environment (always)
```
python3 scripts/env_check.py
```
It reports which routes exist here (video frames, image metrics, headless render, optimization, Blender, network).
Plan only with what is available. If something needed is missing, say what, and use the fallback it names.
Run scripts from this skill's folder (paths below are relative to it).

## Step 1 - Settle the mode and the basics
Ask ONE short message only for what the request does not already answer (details: `references/workflow.md`):
- **Follow** (reproduce faithfully) or **Improve** (reproduce, then propose changes)?
- Target (page section, product viewer, game asset, visualization), engine (default Three.js), mobile or desktop.
- No image/video/model reference? Ask the four brief questions in `references/from-scratch.md` (goal, interaction, engine, device) instead.
Do not interrogate. If the user already said enough, start.

## Rules that define this skill (and why)
1. **Measured vs inferred.** Tag every finding about the reference as *measured*, *inferred* or *unknown*. A single image
   shows one viewpoint; depth and the back are guesses. Stating guesses as facts is the most common way these results mislead.
2. **Never claim a verification you did not do.** Visual check = a real render compared with the reference, side by side, from the reference's own viewpoints, walking the checklist row by row (GLB: `capture.py`; custom scene: `still.py` against its still mode). A checklist row marked "OK" without that comparison is not verification - and a report whose inputs changed is rewritten, not left stale. If no browser or render is possible say "I could not verify visually" and ask for a screenshot. File validation is not visual verification.
3. **Improvements are proposed, never applied without approval** (numbered list, user picks). Exceptions: defects in what
   YOU built this session are fixed automatically, logged and reported. Unsure whether you made it? Treat it as existing and propose.
   Details and formats: `references/improvements.md`. "Approve-all" mode exists only if the user switches it on.
4. **Every automatic change is reversible**: use `--in-place` of `glb_edit.py` or `change_log.py snapshot` first. Report the ids.
5. **Say which confidence layer you are in**: *Core* (tested: GLB inspect/validate/edit, parts-based rigs, code animation),
   *Guided* (humanoid rigs, retargeting, engine translation), *Best effort* (creatures, auto-rigging, photogrammetry/splats/image-to-3D).
6. **Ask before sending the user's files to any external service**, and never install software unasked. When a result would be better with an external package or service, say exactly what, why the in-house alternative is not enough, what it costs, and ASK (`from-scratch.md` "Dependency protocol").
7. **Verification loop is bounded**: 3 rounds by default, 5 max, one report per round (template in `workflow.md`), then stop and list what still differs.
8. **If you build it, it must read as it**: every object the copy names passes the name test in the render (a buzo reads as a buzo at the default camera), and the copy describes only what the render shows. Objects are built by integral decomposition - a parts table per object before geometry (part, geometry class, material, section, attachment, detail level) - and assembled with measured contact and consistent axes. If nothing real was sent as reference, the reference is RESEARCHED and saved to `refs/` first; building from imagination and comparing against nothing is not allowed. Declared realism (L0-L4) and declared motion are verified running, not assumed (`from-scratch.md`).
9. **Leave the workspace clean.** Scratch scripts, fixtures, probes and downloaded samples you created only to test something live outside the project (system temp dir) or in a `_scratch/` folder, and are deleted before you finish; report what was created and removed. A file you wrote that duplicates an existing one gets deleted, not delivered twice. Real outputs (`refs/`, `shots/`, models, analysis and verification documents) stay and are announced - the user's project must not gain files they did not ask for.

## Routing - what to read for which task
| Situation | Read |
|---|---|
| Any task from a reference | `references/workflow.md` (phases, loop, report template) |
| Analyzing an image or video | `references/reference-analysis.md` (checklist, findings table, frames) |
| Choosing engine/tools/formats, converting FBX/OBJ/USD | `references/tool-routing.md` |
| Opening, understanding, repairing a .glb/.gltf | `references/glb-format.md` |
| Needs bones, skeleton, rig (classify the object first) | `references/rigging-router.md` |
| Creating or editing animation, morphs, playback code | `references/animation.md` |
| User wants improvements or asks "make it better" | `references/improvements.md` |
| Project uses React/Babylon/PlayCanvas/model-viewer | `references/engine-translation.md` |
| Speed, mobile, accessibility, fallbacks | `references/performance-a11y.md` |
| User wants an exact mesh from photos/video/AI | `references/faithful-reconstruction.md` |
| No reference: 3D scene / page / configurator from scratch | `references/from-scratch.md` (per-object reference loop in the browser first) |
| Building a game (architecture, physics, character controller) | `references/game-architecture.md`, `references/game-physics.md` |
| Game animation (state machine, blending, IK, procedural) | `references/game-animation.md` |
| Game assets pipeline (glTF, collision, LODs, textures, streaming) | `references/game-assets.md` |
| Game world (chunks, streaming, LODs, impostors, portals, origin rebasing) | `references/game-world.md` |
| Game systems (character controller, camera, input, game loop, save/load, UI, audio, particles) | `references/game-systems.md` |
| Game netcode (WebSocket/WebRTC/WebTransport, prediction, reconciliation, interpolation) | `references/game-netcode.md` |
Read only what the task needs; each file has a contents line at the top.

## Scripts (Python standard library unless noted; all support `--help`)
| Script | Use | Needs |
|---|---|---|
| `env_check.py` | detect tools and capabilities | - |
| `glb_inspect.py FILE [--json]` | nodes, meshes, bones, clips, morphs, textures, budgets | - |
| `glb_validate.py FILE [--json] [--game]` | structure, skin, weights, animation, normals; `--game` adds collider, LOD, texture and physics hints; exit 1 on errors | - |
| `glb_edit.py CMD FILE (--out F or --in-place)` | rename, trim clips, materials, repairs, prune | - |
| `glb_build_rig.py SPEC -o OUT.glb` | parts-based rig + procedural animation (`--list-examples`: 7 specs; `--example robot-arm`) | - |
| `change_log.py` | snapshot / list / revert changes | - |
| `extract_frames.py VIDEO --out DIR` | frames from a video (exit 3 = capability missing) | ffmpeg or OpenCV |
| `compare_images.py REF RENDER` | supporting metrics, diff sheet (exit 3 = missing) | Pillow |
| `capture.py MODEL --out DIR` | headless renders of `assets/viewer-template.html` | browser (+ network or local three) |
| `still.py --root DIR --views shots.json` | reproducible stills of a custom scene at fixed viewpoints (render half of the render-vs-reference comparison; the scene needs the canonical still mode) | browser |
| `search_refs.py --query X --out refs/o/vistas` | fallback reference-image search when the host has no browser/search tool (native tools first); `--game-asset NAME` picks multi-view queries for an asset (zombie, pistol, car, building, ...) | network |
`assets/viewer-template.html` is a single-file three.js viewer (clips, morph sliders, skeleton, capture mode, WebGL fallback).
Serve it over http; for offline use `?three_base=` with a local three package. Exit codes: 0 ok, 1 validation errors, 2 error, 3 capability missing.

## Core loop in one screen
1. `env_check` -> intake -> analysis table (measured/inferred/unknown).
2. Existing model: `glb_inspect` + `glb_validate` first. Reference only: build interpretively (Three.js code, or `glb_build_rig` when a rig/animation is needed).
3. Render -> compare with the reference side by side from its own viewpoints (GLB: `capture.py`; custom scene: its still mode / user screenshot) (+ metrics as support) -> validate -> round report -> fix -> repeat (bounded).
4. Deliver: files, one command to open them, confidence layer, measured/inferred, unverified items, auto-corrections with undo ids, numbered improvement proposals, and the scratch files you removed (rule 9). If the project is a git repo: .gitignore updated ADDITIVELY (never removing user lines, announcing what was added) to cover the generated `refs/` and `shots/`.
5. No reference? Brief -> smallest-scene-first loop in `from-scratch.md`; the same rules still apply.

## When something cannot be done
Say it plainly, name the cause, offer the fallback: no ffmpeg -> ask for frames; no browser -> ask for a screenshot;
no Blender -> stay in glTF or ask for an export; no GPU/service for faithful reconstruction -> interpretive recreation.
A smaller honest result beats a large claimed one.
Two limits to state before they become a surprise:
- **A photoreal organic character cannot be produced here.** The builders make primitive rigs on a skeleton - fine
  for controller work, not for a visible hero. Say so, and offer to validate, rig and animate a base mesh the user brings.
- **A gameplay gate is not automatic.** `tests/game_smoke_test_real.py` is a template tied to one scene's globals; adapt
  its selectors before calling its verdict a pass or a fail.
