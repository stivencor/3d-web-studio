# Animation: building clips in code, playing them, trimming them

Contents: Spec format (glb_build_rig.py) · Track types · Design tips · Playback in three.js · Runtime (no keyframes) · Editing clips · Verification

## Spec format for `glb_build_rig.py` (JSON)
```
{ "name": "robot-arm", "mode": "skin" | "nodes",
  "joints": [ {"name","parent": null|"name","translation":[x,y,z],"rotation_deg":[x,y,z]} ],   // rest pose; units = meters
  "parts":  [ {"name","joint","shape":"box|cylinder|cone|sphere", ...shape params...,
               "offset":[x,y,z], "rotation_deg":[x,y,z], "scale": n|[x,y,z],
               "color":"#rrggbb"|[r,g,b,a linear], "metallic":0-1, "roughness":0-1, "emissive":[r,g,b], "material":"name",
               "bind": {"joints":[...],"axis":"x|y|z","range":[a,b]},          // skin mode, smooth chain skinning
               "morphs": [ {"name","scale": n|[x,y,z]} | {"name","translate":[x,y,z]} ] } ],
  "animations": [ {"name","duration":s,"fps":30,"loop":true,"tracks":[...]} ] }
```
Shape params: box `size:[x,y,z]`; cylinder `radius|radius_top+radius_bottom, height, segments, height_segments, axis x|y|z, caps`;
cone `radius, height`; sphere `radius, segments, rings`. `offset/rotation/scale` are in the joint's local space.
Skin mode needs exactly ONE root joint (add a `root`). `python3 scripts/glb_build_rig.py --list-examples` and
`--example NAME` print working specs (robot-arm, windmill, tentacle). `--check` validates a spec without writing.

## Track types
| path | type | fields |
|---|---|---|
| rotation | oscillate | `axis, amplitude_deg, cycles, phase_deg` (swing around rest rotation) |
| rotation | spin | `axis, turns` (continuous rotation; loops when turns is an integer) |
| rotation | keyframes | `times:[...]`, `euler_deg:[[x,y,z],...]` or `quaternions` (relative to rest) |
| translation | oscillate / keyframes | `axis, amplitude, cycles, phase_deg` / `times, values` (offsets from rest) |
| scale | pulse / keyframes | `axis, amplitude` (e.g. [1,1,1]) / `times, values` |
| (morph) | oscillate / keyframes | `{"part","morph", amplitude, offset, cycles}` / `times, values` (weights 0-1) |
One track per (joint, path) per clip (glTF rule); combine movements with `keyframes` if you need more.

## Design tips
- Loops: use integer `cycles`/`turns` so the last key equals the first; check the seam visually.
- Natural feel: offset phase between neighboring joints (travelling waves), vary periods (e.g. 2 s and 3 s) so
  the motion does not look mechanical, keep amplitudes small for idle clips.
- Sampling is linear at `fps` (default 30) with slerp for rotations; the builder raises the sample count so no
  rotation step exceeds ~150 degrees. Ease curves come from the sine shapes; use `keyframes` for custom timing.
- Name clips by purpose (`idle`, `work`, `open`) so UIs and code can find them.

## Playback in three.js
```js
const mixer = new THREE.AnimationMixer(gltf.scene);
const clip = THREE.AnimationClip.findByName(gltf.animations, 'idle');
const action = mixer.clipAction(clip);
action.setLoop(THREE.LoopRepeat).play();           // LoopOnce + clampWhenFinished = true for one-shots
// each frame: mixer.update(clock.getDelta());
// switch clips: next.reset().play(); current.crossFadeTo(next, 0.3, false);
// morphs: mesh.morphTargetInfluences[ mesh.morphTargetDictionary['blink'] ] = 0.8;
// cleanup: mixer.stopAllAction(); mixer.uncacheRoot(gltf.scene);
```
Respect `prefers-reduced-motion` (start paused or reduce amplitude) - see `performance-a11y.md`.

## Runtime animation without keyframes
For simple behaviors (a spinning fan, hover bob, a gauge following data) it is fine to animate node transforms in the render
loop (`node.rotation.y += dt * speed`). Use keyframed clips when the motion must be authored, exported, retargeted
or reused by other tools.

## Editing existing clips (`glb_edit.py`)
`trim-clip --animation NAME --start S --end E [--new-name N] [--replace] [--keep-time]` cuts a window with interpolated
boundary keys (LINEAR/STEP; refuses CUBICSPLINE rather than corrupt tangents). `rename-animation`, `remove-animation`,
`rename-node` (e.g. `--strip-prefix mixamorig:`; refuses renames that create duplicates), then `prune` to drop orphaned data.
All edits are proposals unless they repair the agent's own defects (`improvements.md`).

## Verification
`glb_validate.py` (timing order, counts, unit quaternions, morph counts), then render at 3+ times of each clip
(`capture.py --anim NAME --t <s>`) and compare poses with the reference frames. A clip that validates can still look wrong.
