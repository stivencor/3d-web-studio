# Rigging router: classify first, then choose the route

Contents: Classify · Route M (mechanical/prop) · Route H (humanoid) · Route C (creature) · Validation · What to tell the user

## Classify (state the class and the confidence layer to the user)
| Class | Examples | Route | Confidence |
|---|---|---|---|
| Mechanical / prop | door, vehicle, robot arm, windmill, product with moving parts | **M** | Core (tested) |
| Stylized / simple creature built from parts | blob, tentacle, fish, simple bird | **M + chain skinning** | Core for parts-based; guided |
| Humanoid | person, avatar, game character | **H** | Guided |
| Creature / animal with organic mesh | quadruped, dragon, insect, anything non-standard | **C** | Best effort |
Unsure between classes? Ask one question ("is it a human-shaped character or a parts-based object?").

## Route M: mechanical / prop (reliable)
1. List moving parts and their pivots (axis, range). Everything that moves independently is a joint.
   The list is also the decomposition: shells, structure, fasteners. Pivots come first, but every part
   still needs finished geometry (thickness, bevels, its own material) - a pivot-exact box is not a model.
2. Write a spec for `scripts/glb_build_rig.py` (fields in `animation.md`): joints with pivot positions, parts attached
   to joints, animations as tracks. `mode: "nodes"` when parts are rigid and separate (simplest, cheapest),
   `mode: "skin"` when you want real bones (needed for runtime retargeting/IK or one merged mesh).
3. Build, then `glb_validate.py` (zero errors), render, compare (workflow step 5).
Pivots matter more than geometry: a door hinges at the hinge, a wheel spins at its axle center.
Existing mechanical model without a rig: group meshes under pivot nodes (Blender, or edit node hierarchy), then animate.

## Chain skinning (tentacles, tails, spines, ropes, simple creatures)
In `glb_build_rig.py` give a part `bind: {joints:[j0,j1,...], axis:"y", range:[a,b]}`: vertex weights blend smoothly
between consecutive joints along the axis (world units at rest pose). Use `height_segments` on cylinders so the
mesh has enough rings to bend. Travelling-wave animation = same oscillation with growing `phase_deg` per joint.

## Route H: humanoid (guided; depends on external tools)
- Standard skeletons: Mixamo (`mixamorig:Hips`...), VRM humanoid (`hips, spine, chest, neck, head, leftUpperArm...`),
  Blender Rigify (`DEF-*` deform bones), generic glTF avatars. Pick ONE convention and keep names consistent.
- Getting a rig: (a) the user's model already has one -> inspect/validate; (b) Blender + Rigify/auto-rig add-on (headless
  script, needs Blender); (c) an auto-rigging or image-to-3D service that returns a rigged GLB (verify it exists, ask
  consent before uploading, see `faithful-reconstruction.md`); (d) hand-built with `glb_build_rig.py` for a stylized
  blocky character (works, limited deformation).
- Reusing animations from another skeleton = retargeting: names, rest poses (T vs A pose), proportions and bone
  roll must match. It is fragile; verify visually and warn about foot sliding/arm intersections.
- Run `glb_validate.py`: look for orphan bones, unnormalized weights, unweighted vertices.

## Route C: creature / organic (best effort)
No universal skeleton exists. Options, in order: parts-based rig (Route M) if the style allows; custom skeleton built
for this model (spine chain + limbs + tail via chain skinning) with weights painted/assigned in Blender; image-to-3D
output with a service rig. Expect hand adjustment. Say so BEFORE promising a result.

## Validation (all routes)
1. `glb_validate.py`: no errors; read warnings.
2. Pose test: render at several animation times (`capture.py --anim NAME --t 0.5`). Look for: collapsed joints
   (elbows, shoulders), candy-wrapper twist, stretched triangles, parts flying away (wrong IBM/weights), mesh passing
   through itself, feet sliding, loop seam jump (first vs last frame).
3. Check scale/orientation: +Y up, +Z forward, meters; origin at the base/feet when it will stand on a floor.

## What to tell the user
"Class: <X>. Route: <M/H/C>. Confidence: <core/guided/best effort>. Verified: <validation only | validation + renders>.
Known limits: <deformation quality / retarget not tested / auto-rig not checked by eye>."
