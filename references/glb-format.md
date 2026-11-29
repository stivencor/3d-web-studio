# glTF / GLB essentials (what the scripts read and write)

Contents: File layout · Conventions · Meshes · Skins · Animations · Morph targets · Validator codes · Pitfalls

## File layout
GLB = 12-byte header (`glTF`, version 2, length) + JSON chunk + optional BIN chunk (4-byte aligned).
`.gltf` = JSON + external `.bin`/images (or base64 data URIs). Scripts load both and always SAVE `.glb`.
JSON top level: `scenes, nodes, meshes, materials, textures, images, samplers, skins, animations, accessors, bufferViews, buffers, cameras, extensions*`.

## Conventions
Right-handed, +Y up, +Z is the front of the asset, meters. Quaternions are `(x, y, z, w)`. Matrices are
column-major. A node's transform is either `matrix` or `translation/rotation/scale` (never both); only TRS
nodes can be animated.

## Meshes
mesh -> primitives; each primitive: `attributes` (`POSITION`, `NORMAL`, `TANGENT`, `TEXCOORD_n`, `COLOR_n`,
`JOINTS_n`, `WEIGHTS_n`), optional `indices`, `material`, `mode` (4 = triangles), optional `targets`.
Accessor = typed view: `componentType` 5120 i8, 5121 u8, 5122 i16, 5123 u16, 5125 u32, 5126 f32; `type`
SCALAR/VEC2/VEC3/VEC4/MAT4; `normalized` ints map to 0..1/-1..1; `min/max` required on POSITION and animation inputs.
Triangle count = index count / 3 (or vertex count / 3 if not indexed). Draw calls ~ number of primitives rendered.

## Skins (bones)
`skin.joints` = node indices (bones are ordinary nodes). `inverseBindMatrices` = one MAT4 per joint (inverse of
the joint's world matrix in bind pose). Vertex skinning: `v' = sum_i w_i * (jointWorld_i * IBM_i) * v`.
Per vertex 4 influences (`JOINTS_0/WEIGHTS_0`), optionally 8 (`_1`). Weights must sum to 1.
All joints must share a common root; `skin.skeleton` (optional) is that root. The transform of the mesh node
that uses the skin is ignored by the spec; keep it identity.
Rest vs bind: if every `jointWorld * IBM` is identity the nodes are in bind pose (validator reports I_REST_NOT_BIND otherwise).

## Animations
`animation.samplers[]`: `input` (SCALAR seconds, strictly increasing, >= 0, with min/max), `output`,
`interpolation` LINEAR | STEP | CUBICSPLINE (cubic output has 3 values per key: in-tangent, value, out-tangent).
`channels[]`: `sampler` + `target {node, path}`, path = `translation | rotation | scale | weights`.
At most one channel per (node, path) in one animation. Rotation outputs must be unit quaternions (use slerp, not lerp).
Duration = max input time. glTF has no "loop" flag; looping is the player's choice (this skill stores a hint in `extras.loop`).

## Morph targets (blend shapes)
`primitive.targets[]` = per-target attribute deltas (usually `POSITION`, optionally `NORMAL`). All primitives of a
mesh must have the same target count. Default weights in `mesh.weights`. Names are NOT in the core spec;
the common convention is `mesh.extras.targetNames` (three.js exposes it as `morphTargetDictionary`).
Weights are animated through a `weights` channel on the node with the mesh: output holds N weights per key.

## Validator codes (`glb_validate.py`)
Severity ERROR = invalid or will break; WARN = likely visual/behavior problem; INFO = worth knowing.
| Code | Meaning | Repair |
|---|---|---|
| E_REF_* | index points to something that doesn't exist | rebuild the reference (manual) |
| E_BUFFERVIEW_OOB / E_ACCESSOR_OOB | data runs past its buffer | file is truncated/corrupt: regenerate |
| E_INDEX_RANGE | triangle index >= vertex count | regenerate geometry |
| E_NAN_POSITION / E_ANIM_NAN | NaN/inf values | regenerate |
| E_SKIN_NO_COMMON_ROOT | orphan bones in a separate hierarchy | re-parent under the skeleton root |
| E_SKIN_IBM_COUNT | inverse bind matrices != joints | rebuild skin |
| E_SKIN_JOINT_INDEX | weights use a joint index >= joints | rebuild skin binding |
| E_WEIGHTS_NEGATIVE | negative weight | `glb_edit.py normalize-weights` |
| E_ANIM_TIME_ORDER | times not strictly increasing | resample/sort keyframes |
| E_ANIM_COUNT | output count != keys (x3 cubic, x targets weights) | rebuild the channel |
| E_ANIM_DUP_CHANNEL | two channels on same node+path | merge channels |
| E_ANIM_TARGET_MATRIX | animated node uses `matrix` | convert node to TRS |
| E_MORPH_* | mismatched morph target/weight counts | rebuild mesh targets |
| W_WEIGHTS_NOT_NORMALIZED | weights don't sum to 1 | `normalize-weights` |
| W_VERTEX_UNWEIGHTED | vertex bound to nothing (collapses) | bind in Blender / rebuild |
| W_ANIM_QUAT_NOT_UNIT | non-unit rotation keyframes | `normalize-quats` |
| W_MINMAX_MISMATCH / W_NO_MINMAX | wrong/missing bounds | `fix-bounds` |
| W_NORMALS_INVERTED | normals disagree with winding | `flip-winding --what winding` or `--what normals` (follow the volume hint) |
| W_DEGENERATE_TRIS | zero-area triangles | drop them in your generator |
| I_BONE_NO_INFLUENCE | bone moves nothing | fine for IK/end bones |
`--json` gives the same data for programmatic use.

## Pitfalls
- Duplicate node names break name-based animation binding and retargeting.
- Bone names with `:`/`.` are sanitized by three.js; keep naming consistent across skeleton and clips.
- Non-uniform scale on bones skews children: prefer uniform scale.
- Deleting an animation or trimming a clip leaves its data in the BIN until `glb_edit.py prune`.
- `glb_edit.py` refuses files with several buffers (e.g. Meshopt fallback) instead of corrupting them.
- Interiors and two-sided surfaces: a plane seen from behind is invisible (`side: DoubleSide` or the
  face toward the camera); build rooms and shells with real thickness, not single planes.
- After deforming vertices (sway, ruffle, crumble) recompute normals; movement without normals reads
  flat, and zero-area triangles break them.
