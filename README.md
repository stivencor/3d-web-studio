# 3d-web-studio

An agent skill for **3D on the web**: turn a visual reference (image, video, design or existing 3D model)
into a working web 3D result - or **build an interactive 3D scene from scratch** - verify it honestly,
and propose improvements instead of imposing them.

It works with any agent that can read images and run Python. The core needs nothing but the Python
standard library; every optional capability (ffmpeg, Pillow, a headless browser, Node, Blender) is
detected and reported, never assumed. Guía en español: [`README.es.md`](README.es.md).

## What it does

1. **Analyze** the reference and separate *measured* from *inferred* (one image shows one viewpoint).
2. **Reconstruct** on the web: interpretive recreation in code by default (Three.js); faithful routes
   (photogrammetry, splats, image-to-3D) only when the user asks and the tools actually exist.
3. **Read and edit GLB/glTF**: meshes, materials, bones, weights, animations, morph targets.
4. **Create rigs and animations**: mechanical/props reliably by code; humanoids and creatures on
   guided / best-effort routes with explicit confidence layers.
5. **Build from scratch**: interactive 3D pages - hero sections, scroll-driven stories, product
   configurators, experiences, 3D data visualizations.
6. **Per-object reference loop**: for every object (chair, monitor, bed, drawer, PC, plant...),
   the skill searches the web for multi-view references, builds a parts table, constructs piece
   by piece, and compares the result against the gathered views.
7. **Lazy parts, complete on interaction**: drawers, doors, cabinets, lids, panels load **when
   opened** (complete body behind the panel), not before. Parts that stay invisible stay minimal.
8. **Verify** with a bounded loop (render -> compare -> validate -> report) and **propose**
   improvements as a numbered list; nothing visual changes without approval.

## The rules that define it

- **Measured vs inferred vs unknown** on every finding about a reference.
- **Never claim a verification you did not do** - file validation is not visual verification.
- **Improvements are proposed, never applied without approval**; your own in-session defects are fixed
  automatically and logged reversibly.
- **Lazy parts, complete on interaction**: parts an interaction reveals (drawer box, door leaf,
  cabinet interior) load at the interaction; "not visible = not built" applies only to parts that
  stay invisible.
- **Physics in three tiers**: T1 grounded (always: measured rest contact, real colliders, coherent
  motion); T2 real-time simulation for hero objects where visible (proposed with cost, consent);
  T3 global simulation never by default.
- **Dependency protocol**: external packages are proposed with name, why in-house is not enough,
  cost, and **explicit consent** - never installed silently.
- **A smaller honest result beats a large claimed one.**

## Requirements

| | |
|---|---|
| Python | 3.8+ for the core scripts (tested on 3.12); 3.10+ for the self-test |
| Optional | ffmpeg or OpenCV (video frames), Pillow (image metrics), a headless browser (renders), Node / Blender / gltf-transform (heavy optimization, conversion) |
| Network | the viewer loads three.js from a CDN; offline it uses a local copy (`?three_base=`) |

Missing tools are detected by `scripts/env_check.py` and reported with the fallback - never assumed.

## Quick start

```bash
python3 scripts/env_check.py            # what this environment can do (use `python` on Windows if needed)
python3 scripts/glb_build_rig.py --list-examples   # code-built rig examples
python3 scripts/search_refs.py --query "silla gamer" --out refs/silla/vistas  # fallback reference search
python3 tests/run_tests.py              # self-test: PASS / FAIL / SKIP per test
```

Open `assets/viewer-template.html?model=/path/to/model.glb` over http
(`python3 -m http.server` in the skill folder) to view a model with clips, morph sliders and a skeleton.

## Install

See [`INSTALL.md`](INSTALL.md) - copy-paste commands for OpenCode, Claude Code, Codex, Gemini CLI,
Antigravity, Cursor and any agent that reads `SKILL.md` first, plus the universal
`npx skills add stivencor/3d-web-studio` route.

## Layout

```
3d-web-studio/
├── SKILL.md                   short router: modes, rules, routing table
├── README.es.md               human guide in Spanish
├── TESTING.md                 what was verified and what you must check
├── INSTALL.md                 per-agent installation guide
├── references/                loaded only when needed (workflow, analysis, rigging, glTF, game-architecture, game-physics, game-animation, game-assets, game-world, game-systems, game-netcode, ...)
├── scripts/                   Python standard library: env_check, glb_inspect, glb_validate,
│                              glb_edit, glb_build_rig, change_log, extract_frames,
│                              compare_images, capture, still, search_refs, _glb (shared GLB
│                              reader/writer)
├── assets/viewer-template.html   single-file three.js viewer (clips, morphs, capture mode, fallback)
├── assets/examples/           5 rig specs (robot-arm, windmill, tentacle, character-capsule, ragdoll, vehicle)
└── tests/run_tests.py         autonomous self-test
```

## Self-test status

`python3 tests/run_tests.py` reports PASS / FAIL / SKIP per test. SKIP means the test needed a tool the
machine lacks - it does **not** mean it passed. See [`TESTING.md`](TESTING.md) for the exact coverage and
the list of things that need checking in your environment (real WebGL render, headless capture, engine
translations, auto-rigging quality).

## Language

Instructions and references are in English (API and 3D terminology); the agent replies in the language
the user writes in. `README.es.md` is the human guide in Spanish.

## License

MIT - see [`LICENSE`](LICENSE).