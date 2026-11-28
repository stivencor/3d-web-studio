# Building a 3D web scene from scratch (no reference)

Contents: When this applies · Intake (brief) · The base loop · Recognizability gate · Realism ladder · Physics: when it is needed · Patterns (hero, scroll, configurator, experience, data-viz) · Quality bars · Verification · Honesty notes

## When this applies
No image, video, design or existing model: the user asks for an interactive 3D page, section or tool
("quiero una landing con 3D", "un configurador de producto", "una escena que reaccione al scroll",
"una página que no se vea genérica"). The reference-driven rules still apply everywhere else
(measured/inferred/unknown, bounded verification, propose-never-impose).

## Intake (ask only what changes the work, in ONE short message)
1. **Goal**: what must the scene DO? (show a product, tell a story, let the user configure, visualize data,
   be an experience). The goal decides the pattern below.
2. **Interaction**: orbit only / clickable parts / scroll-driven / drag-and-drop / full input (experience).
3. **Engine**: Three.js by default (see `engine-translation.md` for R3F/Babylon/PlayCanvas/model-viewer).
4. **Device and budget**: desktop only or mobile too (numbers in `performance-a11y.md`).
5. **Realism expected**: "looks fine" (L1) or "looks real" (L2-L3)? Never promise L4 without asking (see
   the ladder below). Default target: L3 for web scenes.

## The base loop (same discipline as `workflow.md`, different start)
1. Run `env_check.py` first (browser for renders, node for tooling, network for CDN vs local three).
2. Build the SMALLEST thing that could work first: renderer + camera + light + one mesh + render loop.
   Verify it opens and renders (`capture.py` with the viewer, or ask for a screenshot) BEFORE adding
   interaction, polish or content.
3. Then grow: structure the file/s (named nodes, parameters at the top), add the interaction, add content.
4. Verify each increment; keep the delivery openable with ONE command (`assets/viewer-template.html`
   pattern or a local server). Deliver with: files, open command, confidence layer, what was verified,
   and numbered proposal list (`improvements.md`) - never apply taste changes unasked.

## Recognizability gate (before any delivery)
Look at your own render and ask, for EVERY object the copy names: **would a stranger name it
correctly?** (name test). "Un buzo" must read as a hoodie, not as a flat tag with a bump.
- **Flat-ish recognizable objects** (garments, bags, signage, panels): ONE extruded 2D silhouette -
  but with VOLUME: depth ~10-20% of the silhouette's smaller dimension, plus a bevel. A thin plank
  reads as cardboard, and the orbit camera shows exactly that thin edge. Add a back panel / shoulder
  slope when the object has two sides.
- **Details must read at scene scale**: a hood, pocket or placket occupying <10% of the silhouette is
  invisible at normal viewing distance. Scale details until they survive the default camera.
- **Material is half of realism**: one flat `MeshStandardMaterial` = plastic/cardboard. Metal reads
  well cheaply (metalness ~0.9, low roughness, env map); cloth needs roughness ~0.9 PLUS subtle
  wrinkle (normal map or procedural noise + small vertex displacement); glass needs
  transmission/opacity, not a grey box. Light it: environment (RoomEnvironment/PMREM) + key light
  with shadow + fill + tone mapping (ACES).
- **Gravity basics**: objects rest ON surfaces and cast a contact shadow; nothing floats unless the
  scene says so. A stack of folded clothes must sit, not hover.
- **Claims**: the copy may describe only what the render shows. "Con capucha" requires a capucha that
  is visible from the default view - otherwise build it bigger or delete the claim (Rule 2).

## Realism ladder (any material: cloth, metal, glass, light)
| Level | What it is | Cost | Use when |
|---|---|---|---|
| L0 | Flat color (`MeshBasicMaterial`), no light | ~0 | wireframes, storyboards, posters |
| L1 | PBR + lighting: StandardMaterial, env map, key/fill, shadows, tone mapping | low | the page baseline; metal reads correct here |
| L2 | Material detail: roughness/normal maps, procedural wrinkle noise, small vertex displacement | low-med | product/scene "feels like a material", not plastic |
| L3 | Authored life: sway, travelling waves (chain-skinning - the `animation.md` / `glb_build_rig.py` pattern), idle loops | med | the DEFAULT TARGET for web scenes: alive without a physics engine |
| L4 | Real-time simulation: cloth (mass-spring/XPBD), rigid bodies, collisions | high | only when the interaction REQUIRES it (try-on, falling, stacking); per-frame CPU, tuning, instability; never add a physics dependency without asking (Rule 6) |
Rules: declare the level reached in the delivery. "Smooth on mobile" requires a measurement on the
target device (see Verification). L4 on mobile: propose, never assume.

## Physics: when it is needed and when it is a lie
| Need | Cheap honest version | Full version |
|---|---|---|
| Gravity | rest objects on surfaces + contact shadow | rigid-body solver |
| Friction | nothing moves unless authored | friction inside the solver |
| Collision (few objects) | authored rest poses + AABB/sphere checks | collision engine |
| Collision (many objects) | - | engine (dependency: ask first) |
| Cloth drape | authored wrinkles (normal map + rest pose) at L2 | L4 cloth simulation |
A scene that only shows and configures does NOT need a physics engine: rest poses with good lighting
and shadows read as real. Add L4 only when the user's interaction breaks the authored poses (drag a
garment, drop it, stack it) - and say what it costs.

## Patterns

### Hero / 3D section on a landing page
- Composition: frame from the model's bounding box (the viewer template's `frame()` does this); decide
  fore/background separation (lighting rim, shadow, backdrop), then the idle motion (small, slow).
- Lighting that reads on the web: key + fill + rim, environment for PBR reflections; flat lighting is the
  #1 "generic look" cause. Palette: 1 dominant + accents, not rainbow.
- Motion: a short looping idle clip or runtime transforms; honor `prefers-reduced-motion` (paused or
  reduced amplitude). Pause the loop when the section is off-screen (`IntersectionObserver`).
- Fallback: static poster image + text when WebGL is missing or the model fails (`performance-a11y.md`).

### Scroll-driven / narrative
- Drive from ONE source: scroll progress (0..1 per section) -> a timeline of camera/transform values.
  Interpolate in the single rAF loop with damping (lerp), NOT per scroll event.
- Boundaries: define what the scene shows at each section start/end; check the seams (jump = missing key).
- Mobile: scroll-jacking hurts; prefer scenes that react without hijacking page scroll (`touch-action`).
- Reduced motion: degrade to a static composition per section, not a no-op page.

### Product configurator
- One source of truth: an options object {color, material, parts[]}; the scene reads it. Configure by
  swapping preloaded variants/materials, not by rebuilding the scene per click.
- The HERO option must be recognizable at first load (see the recognizability gate): the configurator
  sells the product; a flat tag sells nothing.
- Shareable state: encode the config in URL parameters (the viewer template shows the pattern).
- Costs: variants multiply draw calls and textures - measure with `glb_inspect.py` when the output is a
  GLB; propose optimizations, do not silently degrade quality (that is a visual change).
- Style changes to the user's product look = proposals only; your own code defects = auto-fix + log.

### Interactive experience / small game
- Fixed-timestep logic update + render interpolation; input handled once, not per frame leaked into state.
- Keep game state in plain data; the scene is a view of it. Pause on tab hidden; cleanup listeners and
  objects on unmount (memory shows in `renderer.info.memory`).

### Data visualization in 3D
- Pipeline: data -> geometry/instancing. Use instancing for repeats (thousands of items) and keep scales
  explicit: state the units and that 3D foreshortening distorts magnitude comparisons (bars lie).
- Accessibility of the data: text table / labels next to the canvas, colorblind-safe palettes, keyboard
  access to the values. A 3D chart that cannot be read without vision has failed.

## Quality bars
- Budgets and techniques: `performance-a11y.md` (triangles, draw calls, textures, loading, a11y items).
- Any GLB you produce (via `glb_build_rig.py` or a converter) gets `glb_validate.py` (zero errors) and
  `glb_inspect.py` (budgets) before delivery.
- Engine translation for React/Babylon/PlayCanvas/model-viewer targets: `engine-translation.md`.

## Verification
- Render with `capture.py` (or the viewer + a screenshot request) and check composition, motion seams,
  interaction states, and the mobile layout as far as this environment allows.
- `compare_images.py` only helps when a mock/reference exists; from scratch, the checklist is the verdict
  and metrics are support (`reference-analysis.md` "Using metrics").
- Performance claims ("smooth on mobile") require a measurement on the target device. Without one, say
  "not measured on mobile" - do not borrow a desktop result.

## Honesty notes
- What you could not verify (no browser, no mobile, no network, no GPU) is stated plainly with the
  fallback the user can run - same rule as the reference path: a smaller honest result beats a claimed one.
- From-scratch design decisions are YOUR taste: present the direction, offer 2-3 alternatives when the
  goal allows, and keep the parameters on top of the file so the user can retune without you.
- Declare the realism level you reached (L0-L4) and never describe L4 behavior you did not build.
- Performance claims ("60fps", "smooth on mobile") need a measurement on the target device; without
  one, say "not measured on <device>".