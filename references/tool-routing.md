# Tool routing: pick tools by criteria, verify versions before use

Contents: Rules · Runtime engines · Formats · Processing · Reconstruction · Version & offline policy

## Rules
1. Run `env_check.py` first. Use only routes whose capability is available; otherwise state the fallback.
2. glTF/GLB is the working format. Convert everything else to it before inspecting/editing.
3. The ecosystem changes fast (esp. AI reconstruction). Names below are examples that existed when this
   skill was written. Before relying on one: check it exists, its current version/flags (`--help`, docs, `npm view <pkg> version`),
   and its license. Do not hard-code API details from memory for fast-moving tools.
4. Never install software or send the user's files to an external service without telling them first.

## Runtime engines (web)
| Need | Choose | Why / cost |
|---|---|---|
| General, custom, any framework, smallest dependency | **Three.js** (default) | Max flexibility, huge ecosystem; you write more code |
| React app | **React Three Fiber** (+ drei) | Declarative, state-friendly; needs a build setup |
| Game/tooling with physics, GUI, inspector built in | **Babylon.js** | Batteries included; heavier, left-handed by default |
| Team using a visual editor | **PlayCanvas** | Editor workflow; engine API differs from three |
| Product/model viewer, AR, minimal code | **`<model-viewer>`** | One tag; limited custom rendering |
Translation between them: `engine-translation.md`.

## Formats
| Format | Treat as | Route |
|---|---|---|
| glTF / GLB | working format | scripts here work directly |
| FBX | proprietary binary | Blender import -> glTF export, or FBX2glTF if installed; no reliable stdlib reader |
| OBJ / STL / PLY | static geometry, no rig/animation | obj2gltf, Blender, trimesh (if installed) |
| USD / USDZ | scene interchange / Apple AR | Blender or USD tools -> glTF |
| VRM | humanoid avatar (glTF + extension) | glTF-compatible; keep VRM extension data if the user needs VRM |
| Gaussian splat (.ply/.splat/.spz) | point-based, NOT a mesh | splat viewer libs; no bones; converting to mesh loses quality |

## Processing and optimization
| Task | Tool (if available) | Fallback here |
|---|---|---|
| Inspect/validate/edit GLB | `glb_*.py` (stdlib) | - |
| Official spec validation | Khronos glTF-Validator | `glb_validate.py` (pragmatic subset) |
| Prune, dedup, weld, simplify, resize textures, compress | gltf-transform CLI (Node) | `glb_edit.py prune` only |
| Mesh/animation compression + quantization | gltfpack (Meshopt) / gltf-transform | none: say not applied |
| Geometry compression | Draco (via gltf-transform/Blender) | none |
| Texture compression (GPU) | KTX2/Basis via toktx or gltf-transform | none |
| Heavy edits, rigging, retopology, FBX | Blender headless (`blender -b -P script.py`) | state limitation |
Compressed files (Draco/Meshopt/KTX2) need decoders at runtime; the viewer template already wires them.

## Reconstruction
Default is **interpretive** (code). Faithful routes: `faithful-reconstruction.md`.

## Version & offline policy
- Pin exact versions in delivered code (the viewer pins a three.js build; bump deliberately and re-check
  decoder paths). Prefer a release at least a couple of weeks old.
- No network: CDN imports fail. Use a local three package (`--three-base node_modules/three`) or tell the user.
- Record the versions you used in the delivery message so the result is reproducible.
