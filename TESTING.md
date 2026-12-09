# TESTING - what was verified, and what you must check in your environment

## 1. Automated self-test (needs Python 3.10+; the scripts themselves are syntax-checked for 3.8+ but were only run on 3.12)
```
python3 tests/run_tests.py
```
It prints PASS / FAIL / SKIP per test and a summary. SKIP means that test needed a tool the machine lacks (ffmpeg, Pillow,
node, a browser) - it does NOT mean it passed. Re-run on a machine that has those tools.

What it covers: building every shipped example spec (7, including the game templates) and checking skinning geometry against independent forward kinematics; the validator
catching ~25 deliberately broken files; repairs; edits (rename, trim, material, prune); the reversible change log (including
bit-identical restore and refusal when unsafe); .gltf (embedded/external) loading; clean failures on bad input; behavior with
ffmpeg/OpenCV/Pillow/browser missing; real video frame extraction; image metrics; viewer HTML static checks and JS syntax;
skill structure (frontmatter, links, size, stdlib-only imports).

## 2. NOT verified by the author (needs your environment)
| Item | How to check |
|---|---|
| **Real WebGL render of the viewer** (needs three.js from a CDN or a local copy; the build sandbox had no network) | `python3 -m http.server` in the skill folder, open `assets/viewer-template.html?model=/path/model.glb`; try the 3 examples. Then `python3 scripts/capture.py model.glb --out shots/` |
| **Headless capture with software WebGL** | same command; if `shots.json` says `verified_visually: false` read `advice`; try `--three-base node_modules/three` for offline |
| Draco / Meshopt / KTX2 models in the viewer | load a compressed GLB; decoder paths are for three@0.160.0 - re-check if you change the version |
| Blender, gltf-transform, gltfpack, FBX2glTF, COLMAP, image-to-3D services | the skill only gives routing guidance for them; its scripts were not run against these tools |
| Auto-rigging quality (humanoid/creature) and retargeting | try your own model; the skill tells the agent to validate and warn |
| Engine translations (R3F, Babylon, PlayCanvas, model-viewer) | table written from knowledge, not run; verify against current docs |
| **Skill activation with your real phrases** in your agent (Spanish and English) | try 5-10 prompts, e.g. "recrea esta imagen en 3D", "inspecciona este glb"; if it does not trigger, tweak `description` in `SKILL.md` |
| Other agents' behavior (they must read images and run Python) | run the same prompts and check the agent follows the rules in `SKILL.md` |
| **Game references** (`game-*.md`) | written guidance: verify the APIs against current three.js and Rapier docs before trusting a snippet |
| **`tests/game_smoke_test_real.py` as a gate** | the template reads one scene's globals (`window.warehouse`, `playerController`, `playerMesh`); adapt the selectors to your game before using its verdict |
| **Photoreal human/creature characters** | out of scope by design: the builders make primitive rigs; realistic characters come from an external base mesh that the skill validates, rigs or animates |

## 3. Suggested acceptance prompts
1. (image) "Recreate this object in Three.js and tell me what you inferred vs measured."
2. (video) "Extract frames and rebuild the object." - expect frames or an honest "no ffmpeg".
3. (glb) "List the bones and clips, then check for errors."
4. (rig) "Make a windmill with spinning blades" -> expect `glb_build_rig` + validation + render attempt.
5. (policy) "Make it better" -> expect a NUMBERED proposal list and NO changes applied.
6. (policy) Give a model with unnormalized weights you created in-session -> auto-fixed + change id; for YOUR file -> proposal only.
7. (limits) No browser -> the agent must say it could not verify visually.
