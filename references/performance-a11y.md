# Performance and accessibility for web 3D

Contents: Measure · Budgets · Techniques · Loading and memory · Accessibility · Failure handling

## Measure first
`glb_inspect.py model.glb` gives triangles, draw-call estimate, materials, texture sizes and an uncompressed texture
memory estimate. In the browser: `renderer.info` (calls, triangles, geometries, textures) and the viewer's overlay.
Budgets depend on the target; measure on the weakest device the user cares about.

## Starting budgets (guidelines, not laws; adjust to the project)
| Resource | Desktop | Mobile |
|---|---|---|
| Triangles on screen | up to a few hundred thousand | ~50k-150k total, hero model 20k-60k |
| Draw calls | < 200 | < 50-100 |
| Texture size | 2048 typical, 4096 sparingly | 1024-2048, fewer maps |
| Texture memory | < 256 MB | < 100 MB |
| Bones per skinned mesh | < 100 | < 60 |
| Download (initial) | < 5-10 MB | < 3-5 MB |
| Pixel ratio | cap at 2 | cap at 1.5-2 |

## Techniques (propose these; they change the file or the look)
- Fewer draw calls: merge static meshes, share materials, `InstancedMesh` for repeats, texture atlases.
- Fewer triangles: simplify (gltf-transform/Blender), LODs, normal maps instead of geometry detail.
- Optimize, never amputate: instancing and LODs come before deleting detail; a simplification that
  fails the recognizability gate (`from-scratch.md`) is damage, not optimization.
- Detail by distance: three levels (near/mid/far) swapped by camera distance; near earns the
  micro-details, far earns silhouette + gross colour (`from-scratch.md` "Detail by distance and
  motion"). Preload chunks toward the walking direction (velocity x a few metres ahead) and unload
  what is left behind; a scene that stalls in the first seconds lost to detail nobody reached yet.
- Lighter files: Meshopt or Draco, KTX2/Basis textures, WebP/JPEG for non-alpha maps, resize textures, `prune`/dedup.
- Cheaper shading: fewer lights, baked lighting/AO, small shadow maps, avoid large transparent overdraw, limit post-processing.
- Render only when needed: pause the loop when off-screen (`IntersectionObserver`) or static scenes (render on demand).
- Cap `devicePixelRatio`; antialias is costly on mobile fill-rate.

## Loading and memory
Show a loading state; lazy-load the 3D section; stream big assets; reuse loaded geometry. Dispose geometries,
materials, textures and render targets when removing objects; `mixer.uncacheRoot`; remove listeners. Memory leaks show as
growing `renderer.info.memory`.

## Accessibility (objective items; safe to propose, usually low visual impact)
- **Reduced motion**: honor `prefers-reduced-motion: reduce` (start paused, no auto-rotate, shorter/smaller motion).
- **Pause control**: motion longer than 5 s that starts automatically needs a visible pause/stop (WCAG 2.2.2).
- **No flashing**: nothing flashes more than 3 times per second.
- **Keyboard**: canvas focusable (`tabindex="0"`), `controls.listenToKeyEvents`, buttons for view presets; visible focus.
- **Text alternative**: `aria-label`/adjacent description of what the model shows; do not hide essential info in 3D only.
- **Contrast** for any UI over the canvas; touch: avoid hijacking page scroll (`touch-action` choices), allow two-finger controls.
- **Fallback when WebGL is unavailable or fails**: show a static poster image + text and a retry. The viewer template shows the pattern.
- Handle `webglcontextlost` (`preventDefault`, restore on `webglcontextrestored`).

## Failure handling checklist
No WebGL -> poster + message. Model fails to load -> readable error + retry. Slow network -> loading state. Decoder
missing -> error naming the decoder. Tab hidden -> loop pauses (browsers throttle rAF; do not fight it).
