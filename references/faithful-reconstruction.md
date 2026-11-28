# Faithful reconstruction (optional route): real meshes from photos, video or images

Contents: Consent · Methods · Flow · Cleanup · Reporting

Use only when the user asks for fidelity beyond an interpretive recreation AND a tool/service is actually available.
Otherwise stay interpretive (`workflow.md`). Names below are examples that existed when the skill was written;
verify availability, current version, input limits and license before using (`tool-routing.md`).


## Consent and privacy (mandatory)
Uploading the user's images/videos to a third-party service shares their data. Name the service, say what is sent,
and wait for a yes. Never send files silently. Prefer local tools when the user cares about privacy.

## Methods
| Method | Input | Output | Rig/animation | Compute | Typical problems |
|---|---|---|---|---|---|
| Photogrammetry (COLMAP + MVS, Meshroom/AliceVision, RealityCapture, Polycam...) | 30-200+ overlapping photos or a slow orbit video; static subject; good light | textured dense mesh | none | CPU/GPU heavy | shiny/transparent/featureless surfaces fail; holes; huge triangle counts; scale unknown |
| Gaussian splatting / NeRF | many views (video orbit) | splat/radiance field, NOT a mesh | none | GPU to train | not editable as mesh; web viewers need support; mesh export is lossy |
| Image-to-3D models/services (single or few images) | 1-4 images, clean subject, plain background | textured mesh | usually none (some services add rigs) | GPU or hosted API | back side invented; baked lighting in textures; messy topology; wrong proportions in depth |
| Depth/relief from one image | 1 image | heightfield/relief | none | light | only a front surface; good for panels, not objects |
A single image can never be "measured" in depth: whatever a model generates for hidden parts is a guess. Say so.

## Flow
1. Confirm what the user wants (mesh to edit? visual match? rigged?) and which methods are available (`env_check.py`).
2. Check the input fits the method (count/coverage of views, subject type). If not, say why it will likely fail.
3. Get consent if a hosted service is involved. Run the method; keep the raw output untouched.
4. Convert to GLB. Inspect (`glb_inspect.py`): triangles, textures, scale, orientation (+Y up, meters, origin at base).
5. Clean (propose or do in your own pipeline, then log): decimate, fix normals, remove floating fragments, resize textures,
   center/scale. Anything altering the user's reconstruction is a proposal unless it repairs your own conversion defect.
6. Validate (`glb_validate.py`), render (`capture.py`), compare with the reference views (checklist + metrics as support).
7. Rigging after reconstruction: `rigging-router.md`. Auto-rig on dirty topology often fails; warn and validate weights.

## Cleanup targets (starting points)
Web hero model: 20k-100k triangles; textures 1024-2048; merged materials; no hidden interior geometry.
Photogrammetry meshes often exceed 1M triangles: simplify and bake detail into a normal map (Blender/gltf-transform).

## Reporting
State: method + version used, inputs, what is measured (visible geometry/texture) vs inferred (hidden/generated parts),
known artifacts, file size/triangles, and the fallback (interpretive recreation) if the fidelity route was unavailable.
