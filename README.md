# 3D Web Studio

**An agent skill for 3D on the web**: reproduce a visual reference, build an interactive scene from a
brief, read and repair GLB/glTF files, rig and animate by code, and verify the result honestly - with a
small Python toolkit that runs locally.

![The bounded loop: reference, analyze, route, build, verify, deliver](assets/docs/pipeline.svg)

| | |
|---|---|
| **What it is** | Instructions (`SKILL.md` + 18 references) and 12 Python tools for an AI agent |
| **Host** | Any agent that reads images and runs Python (OpenCode, Claude Code, Codex, Gemini CLI, Cursor...) |
| **Core dependency** | Python 3.8+ standard library only |
| **Optional** | ffmpeg/OpenCV, Pillow, a headless browser, Node, Blender, gltf-transform |
| **Version** | 0.1.0 |
| **License** | MIT |

---

## What it is - and what it is not

It is a **method plus local tooling**. The skill tells the agent how to analyze a reference, how to
decompose an object into parts before drawing geometry, how to assemble it, how to verify the result
against the reference, and how to report what it did not verify. The scripts give it real capabilities
instead of guesses: inspect a GLB, repair it, build a rig from a spec, render fixed viewpoints.

It is **not**:

- a 3D editor, a DCC replacement or a render farm;
- a model generator that produces photorealistic organic characters from a text prompt;
- an autonomous app: it runs inside your agent, and the agent is the one executing the method;
- a guarantee: rules can be ignored by a host agent, and templates are limited by design.

The honest one-liner: **it makes a web 3D result reproducible, inspectable and honestly verified - it
does not make modelling skill appear out of nowhere.**

---

## Who it is for

- Developers and designers who have a reference (photo, video, existing model) and want a web 3D
  result that actually looks like it.
- Teams that need 3D work to be reviewable: fixed viewpoints, round reports, reversible edits.
- Agents and agent frameworks that need a disciplined 3D workflow instead of improvised code.
- People shipping **interactive 3D pages** (hero sections, scroll-driven stories, configurators,
  data visualizations) or **web games** (architecture, physics, assets, world streaming guidance).

## Who it is not for

- Photoreal human/creature characters built from scratch (see [Limitations](#known-limitations)).
- CAD-precision engineering, sculpting, or production animation authoring in a DCC.
- Anyone expecting a one-click "image to final game" button.
- Projects that cannot run Python or open a browser: verification degrades to "not verified".

---

## Capabilities and confidence layers

Every task is delivered with its confidence layer stated. This is deliberate: it prevents a guided
result from being sold as a tested one.

| Task | Route | Confidence |
|---|---|---|
| Analyze an image/video reference, separate measured from inferred | `reference-analysis.md` | **Core** |
| Build an interactive Three.js scene from a brief | `from-scratch.md` | **Core** |
| Inspect, validate, repair, edit a GLB/glTF | `glb_inspect` / `glb_validate` / `glb_edit` | **Core** |
| Parts-based rigs + code animation for props and machines | `glb_build_rig` + `rigging-router.md` | **Core** |
| Verify renders against the reference at fixed viewpoints | `capture.py` / `still.py` | **Core** (needs a browser) |
| Humanoid rigs, retargeting, engine translation | `rigging-router.md`, `engine-translation.md` | **Guided** |
| Creatures, auto-rigging, photogrammetry, splats, image-to-3D | `faithful-reconstruction.md` | **Best effort** |
| Game architecture, physics, assets, world, netcode | six `game-*.md` references | **Guidance** (not executed by the skill) |

---

## How it works

1. **Know the environment** - `scripts/env_check.py` reports what this machine can actually do
   (video frames, image metrics, headless render, optimization, Blender, network). The plan uses only
   what exists; missing tools come with their fallback.
2. **Settle the basics** - one short message asks only what the request does not answer: follow or
   improve, target, engine, device. No interrogation.
3. **Analyze** - every finding about the reference is tagged **measured**, **inferred** or **unknown**.
   One image is one viewpoint; the back is a guess until a second view exists.
4. **Route** - from-scratch scene, GLB edit, mechanical rig, humanoid rig, creature, faithful
   reconstruction. The route decides which reference file is loaded.
5. **Build** - a **parts table** per object (part, geometry class, material, section, attachment,
   detail level, `loads`) before any geometry exists.
6. **Verify and deliver** - render the same viewpoints as the reference, compare side by side, report
   row by row, fix in a bounded loop (3 rounds default, 5 max), then deliver with undo ids and a
   numbered list of proposed improvements.

---

## The rules that define it

1. **Measured vs inferred vs unknown** on every finding. Guesses stated as facts are the main way
   these results mislead.
2. **Never claim a verification that was not done.** File validation is not visual verification. A
   checklist row marked "OK" without a side-by-side render is not verification.
3. **Improvements are proposed, never applied without approval** (numbered list, you pick). Defects
   the agent itself introduced in the session are fixed, logged and reversible.
4. **Every automatic change is reversible** - `glb_edit.py --in-place` is preceded by
   `change_log.py snapshot`, and the ids are reported.
5. **State the confidence layer**: Core, Guided or Best effort.
6. **Dependency protocol** - external packages and services are proposed with name, why the in-house
   alternative is not enough, the cost, and an explicit ask. Never installed silently.
7. **Bounded loop** - 3 rounds by default, 5 max, one report per round, then stop and list what still
   differs.
8. **If you build it, it must read as it** - every named object passes the name test in the render,
   built by integral decomposition and measured assembly. With no reference supplied, the reference is
   **researched** and saved to `refs/` first; building from imagination and comparing against nothing
   is not allowed.
9. **Leave the workspace clean** - scratch scripts, fixtures, probes and downloaded samples created
   only to test something live outside the project (system temp dir) or in `_scratch/`, and are deleted
   before delivery; the removed files are reported. A file that duplicates an existing one is deleted,
   not delivered twice. Only real outputs (`refs/`, `shots/`, models, analysis and verification
   documents) stay.

---

## Requirements

| | |
|---|---|
| **Python** | 3.8+ for the core scripts (tested on 3.12); 3.10+ for the self-test |
| **Optional** | ffmpeg or OpenCV (video frames) · Pillow (image metrics) · a browser such as Chrome/Edge for renders · Node / Blender / gltf-transform for heavy optimization and conversion |
| **Network** | the viewer loads three.js from a CDN; offline it uses a local copy (`?three_base=`) |
| **Disk** | no build step, no `node_modules` required |

`env_check.py` detects every optional tool and prints the fallback. Nothing is assumed.

---

## Install

Per-agent paths and copy-paste commands: **[`INSTALL.md`](INSTALL.md)**.

The short version (OpenCode, Windows):

```powershell
git clone https://github.com/stivencor/3d-web-studio.git $env:USERPROFILE\src\3d-web-studio
Copy-Item -Recurse -Force $env:USERPROFILE\src\3d-web-studio "$env:USERPROFILE\.config\opencode\skills\3d-web-studio"
```

The folder name must match `name:` in the frontmatter (`3d-web-studio`). For agents without a skills
folder, point the agent at `SKILL.md` first.

---

## Quick start

Run scripts **from the skill folder** (paths are relative to it).

```bash
python3 scripts/env_check.py                          # what this environment can do
python3 scripts/glb_build_rig.py --list-examples      # example specs
python3 scripts/glb_build_rig.py assets/examples/robot-arm.spec.json -o arm.glb
python3 scripts/glb_validate.py arm.glb --json        # 0 errors expected
python3 scripts/capture.py arm.glb --out shots/       # headless renders + shots.json
python3 tests/run_tests.py                            # PASS / FAIL / SKIP per test
```

View a model interactively:

```bash
python3 -m http.server 8000        # in the skill folder
# open http://localhost:8000/assets/viewer-template.html?model=/path/to/model.glb
```

Game assets and validation:

```bash
python3 scripts/search_refs.py --game-asset zombie --out refs/zombie/vistas
python3 scripts/glb_validate.py assets/player.glb --game --json
```

---

## Scripts

Python standard library unless noted. All support `--help`. Exit codes are uniform:
**0** ok · **1** validation errors · **2** usage/error · **3** capability missing.

| Script | What it does |
|---|---|
| `env_check.py` | Detects tools and capabilities, prints the fallback for each missing one |
| `glb_inspect.py FILE [--json]` | Nodes, meshes, bones, clips, morphs, textures, budgets |
| `glb_validate.py FILE [--json] [--game]` | Structure, skin, weights, animation, normals; `--game` adds collider/LOD/texture/physics checks |
| `glb_edit.py CMD FILE (--out F ...)` | `rename-node`, `rename-animation`, `remove-animation`, `trim-clip`, `set-material`, `normalize-weights`, `normalize-quats`, `fix-bounds`, `prune`, `flip-winding` |
| `glb_build_rig.py SPEC -o OUT.glb` | Builds a rigged, animated GLB from a JSON spec (`--list-examples`, `--example NAME`, `--check`) |
| `change_log.py` | Snapshot / list / revert changes (bit-identical restore) |
| `extract_frames.py VIDEO --out DIR` | Frames from a video (needs ffmpeg or OpenCV) |
| `compare_images.py REF RENDER` | Supporting metrics and a diff sheet (needs Pillow; never the verdict) |
| `capture.py MODEL --out DIR` | Fixed-viewpoint renders of a GLB in `assets/viewer-template.html` (needs a browser) |
| `still.py --root DIR --views shots.json` | Reproducible stills of a **custom** scene that implements the canonical still mode (needs a browser) |
| `search_refs.py` | Fallback reference-image search/download into `refs/<object>/vistas/` with a `views.json` manifest; presets with `--game-asset` (needs network; native browser/search tools come first) |
| `_glb.py` | Shared GLB reader/writer used by the other scripts (not a CLI) |

The viewer, `assets/viewer-template.html`, is a single-file three.js page: clips, morph sliders,
skeleton, capture mode and a WebGL fallback.

---

## What is in `references/`

Loaded only when the task needs them, never all at once.

| Reference | Read it when |
|---|---|
| `workflow.md` | Any task driven by a reference: phases, loop, report template |
| `reference-analysis.md` | Analyzing an image/video; room-scale photo sets; how to compare a render |
| `tool-routing.md` | Choosing engines, formats, tools; converting FBX/OBJ/USD |
| `glb-format.md` | Opening, understanding or repairing a GLB/glTF |
| `rigging-router.md` | The object needs bones: classify mechanical / humanoid / creature |
| `animation.md` | Creating or editing clips, morphs, playback code |
| `improvements.md` | The user asks "make it better": proposal format |
| `engine-translation.md` | The project uses R3F, Babylon, PlayCanvas or model-viewer |
| `performance-a11y.md` | Speed, mobile, accessibility, loading, fallbacks |
| `faithful-reconstruction.md` | An exact mesh from photos/video/AI is requested (consent, methods, cleanup) |
| `from-scratch.md` | No reference: scenes, pages, configurators, plus the per-object reference loop |
| `game-architecture.md` | Game loop, input, camera, ECS vs inheritance, budgets |
| `game-physics.md` | Rapier setup, character controller, collision layers, fixed timestep |
| `game-animation.md` | State machines, blending, root motion, IK, foot placement |
| `game-assets.md` | glTF conventions, collision shapes, LODs, textures, streaming, validation |
| `game-world.md` | Chunks, streaming, impostors, occlusion, portals, origin rebasing |
| `game-systems.md` | Complete character controller, camera, input, save/load, HUD, audio, particles |
| `game-netcode.md` | Transports, authority, prediction, reconciliation, interpolation, anti-cheat |

---

## Modelling rules the skill enforces

- **Parts table before geometry.** Every multi-part object gets a row per part: geometry class,
  material, section, attachment and detail level. A one-row table means the object was not really
  looked at.
- **`loads` column.** Parts are `start` or `on-interaction (<which>)`: a drawer box, a door's inner
  face or a cabinet interior loads **when the interaction reveals it**, with position parity and
  verification in the end state. Only parts that stay invisible may stay minimal.
- **Detail by distance and visibility.** A prominence score per piece plus three distance levels, and
  chunk loading that follows the camera's motion. Never-visible parts get anti-see-through thickness
  only.
- **Realism ladder L0-L4.** Flat → PBR + lighting → material detail → authored life (default target
  L3) → real-time simulation (L4, opt-in, costed). Declared level must be visible in the render.
- **Physics in three tiers.** **T1 grounded** is always mandatory (measured rest contact, real
  colliders, coherent motion). **T2 simulation** only for hero objects where it is visible, proposed
  with cost and consent. **T3 global simulation** is never a default.
- **Recognizability gate.** Every object the copy names must read as that object at the default
  camera. A thin extrusion reads as cardboard from the side.

---

## Output quality you can expect

| Output | What you get | Example |
|---|---|---|
| Mechanical rig from a spec | Clean primitive parts, correct skinning, code animation | below |
| Interactive scene from a brief | Assembled scene, parts tables, stills, round report | verified with `still.py` |
| GLB inspection/repair | Real structural checks and bit-identical revert | `change_log.py` ids |
| Humanoid character | **Primitive rig at best** - blocks and spheres on a skeleton | see the limitation below |

![Real capture of the robot-arm example: a parts-based rig built from a JSON spec](assets/docs/robot-arm-iso.png)

*Real capture, not a mockup: `glb_build_rig.py assets/examples/robot-arm.spec.json` then
`capture.py arm.glb --views iso` (Chrome headless, `shots.json` says `verified_visually: true`).*

This is the honest level of the code-built examples: **clean, rigged, animatable primitives**, not
sculpted meshes.

---

## Games: what you get, and what you do not

The six `game-*.md` references are **design and implementation guidance** for building games in
Three.js + Rapier: architecture, physics, animation, assets, world streaming, systems and netcode.
They cover real problems (fixed timestep, capsule controllers, collision layers, LODs, chunks,
prediction) with code sketches.

What the skill **does not** do:

- it does not generate gameplay code, levels or a playable game;
- it does not force the agent to follow the guidance - a host agent can write custom physics instead
  of Rapier, and the skill cannot detect that;
- `tests/game_smoke_test_real.py` is a **template tied to a scene API** (`window.warehouse`,
  `playerController`, `playerMesh`). Against another project it will report failures; adapt the
  selectors before using it as a gate;
- `glb_validate.py --game` is a **heuristic** linter (collider extension, LOD hints, KTX2/ORM hints),
  not a gameplay test.

Use the game references as a checklist for your own implementation, and the smoke test as a starting
point, not as a universal verdict.

---

## Verification, honestly

- **GLB**: `capture.py` renders the viewer at the reference's viewpoints; `shots.json` records `ok`,
  blank or error per shot.
- **Custom scene**: the scene implements the canonical still mode (camera in URL params, UI hidden,
  `window.__READY` when the first frame is drawn) and `still.py` reproduces the same shots across
  rounds.
- **Comparison**: side by side, row by row, tagged measured/inferred/unknown. Metrics from
  `compare_images.py` support the comparison; they never replace it.
- **Fresh reports**: if the inputs change, the report is rewritten. A stale report is a false claim.
- **Bounded**: 3 rounds by default, 5 max, then stop and list what still differs.

Known honest failure modes: headless browsers may lack a GPU (the scripts ask for SwiftShader and say
so when it fails), and no browser at all means "I could not verify visually - send a screenshot".

---

## Known limitations

1. **Organic, photoreal characters are out of reach.** The builders create primitives on a skeleton.
   For a realistic human, bring a base mesh (MakeHuman, Mixamo, Kenney, a licensed asset) and use the
   skill to **validate, repair, rig and animate it** - do not expect the skill to sculpt one.

   ![The character-capsule example: a primitive rig, not a realistic human](assets/docs/character-capsule-front.png)

   *`character-capsule.spec.json` rendered by `capture.py`. This is a placeholder rig for controller
   work, not a character model.*

2. **Game references are guidance, not enforcement.** An agent can ignore them; the skill cannot
   prove Rapier was used or that the character controller follows the spec.
3. **`--game` validation is heuristic.** It flags missing collider metadata, LOD hints and texture
   format, but it cannot test gameplay.
4. **Visual verification needs a browser.** Headless rendering can fail without a GPU; the honest
   answer is then "not verified".
5. **Reference search can be blocked.** `search_refs.py` uses DuckDuckGo as a fallback; engines change
   and rate-limit. The agent's own browser/search tools are preferred, and user-supplied images are
   always the best source.
6. **Metrics need Pillow; video needs ffmpeg/OpenCV.** Without them the skill says so and falls back to
   the visual checklist.
7. **Engine translations (R3F, Babylon, PlayCanvas, model-viewer) are written from knowledge**, not
   executed. Verify against current docs.
8. **No CI pipeline.** The self-test runs locally; SKIP is not PASS.
9. **Host behavior varies.** Skill activation, file permissions and tool access depend on the agent
   host, not on this repository.
10. **`game_smoke_test_real.py` is scene-specific** (see [Games](#games-what-you-get-and-what-you-do-not)).

---

## Problems users hit

| Symptom | Why | What to do |
|---|---|---|
| "The character looks like a capsule with floating boxes" | That is the primitive rig the builder makes | Use it for controller prototypes; bring a real base mesh for anything visible |
| "My game ignores Rapier / the game-physics reference" | References are guidance; the agent wrote its own code | Ask the agent to follow `game-physics.md`, or review the physics module yourself |
| "The minimap is inverted / camera axes fight each other" | That is the game's code, not the skill | Fix it in the project; the skill does not own gameplay logic |
| "The skill did not activate" | Description, folder name or host config | Folder must equal `name:`; `SKILL.md` exact case; try 5-10 real prompts |
| "Viewer is blank / CORS error" | Opened via `file://`, or the CDN is blocked | Serve over `http://`; offline use `?three_base=/path/to/three` |
| "`search_refs.py` found nothing" | Search engine blocked or network down (exit 3) | Use the host's browser/search tool, or drop images into `refs/` yourself |
| "Tests show SKIP" | A tool is missing (ffmpeg, Pillow, Playwright) | Read the skip line; install it, or accept the honest gap |
| "`still.py` produced blank shots" | Headless GPU/WebGL failure | Run with a visible browser, or send a manual screenshot |
| "The agent changed my model without asking" | Rule 3 violated by the host agent | It must be a numbered proposal; use `change_log.py revert <id>` |
| "An example does not build" | Spec error or unsupported shape | Run `glb_validate.py --json`; read the error code, do not patch the validator |

---

## Performance and accessibility

The skill ships a checklist rather than a promise: measure first, start from budgets (draw calls,
triangles, texture memory, frame time), prefer LODs and instancing over deletion, pack ORM textures,
respect `prefers-reduced-motion`, keep keyboard navigation and focus states, and provide a fallback
when WebGL is unavailable. Details: `references/performance-a11y.md`.

---

## Self-test

```bash
python3 tests/run_tests.py
```

Measured on the machine that built this repository (Windows, Python 3.12.13):
**30 PASS / 0 FAIL / 4 SKIP**. Your counts may differ with the tools you have installed. Skips are honest
capability gaps, not passes:

| Skipped test | Needs |
|---|---|
| `t24_extract_frames_real_video` | ffmpeg |
| `t25_compare_images_metrics_behave` | Pillow |
| `t32_still_without_handshake_fails_honestly` | Playwright (Python) |
| `t35_game_smoke_test_real_structural` | Playwright (Python) |

The suite covers: example rigs and independent forward-kinematics checks; the validator catching
deliberately broken files; repairs; edits; bit-identical revert; `.gltf` variants; clean failures on
bad input; behavior with optional tools missing; frame extraction; image metrics; viewer static checks;
skill structure, links, size and stdlib-only imports.

What it does **not** prove: real WebGL rendering quality, headless capture on your machine, engine
translations, auto-rigging quality, or your agent's behavior. See [`TESTING.md`](TESTING.md).

---

## Versioning

Documentation-only changes land under `Unreleased` in [`CHANGELOG.md`](CHANGELOG.md); releases are
numbered when published. The skill frontmatter carries the current version.

## Contributing

Changes are welcome if they keep the honesty rules intact: measured vs inferred, no claimed
verification, proposals before visual changes, reversible edits, and no new dependency without the
consent protocol. Run `python3 tests/run_tests.py` before opening a pull request.

## License and credits

MIT - see [`LICENSE`](LICENSE).

Built on the work of others: [three.js](https://threejs.org) (MIT) for the viewer and examples;
[Rapier](https://rapier.rs) (Apache-2.0) as the physics engine recommended by the game references;
`glTF` 2.0 specification (Khronos). No third-party assets are bundled - the example rigs are generated
from JSON specs.

## Language

Instructions and references are written in English because API and 3D terminology is. The agent replies
in the language the user writes in. Human guide in Spanish: [`README.es.md`](README.es.md).
