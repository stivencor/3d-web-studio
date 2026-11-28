# Building a 3D web scene from scratch (no reference)

Contents: When this applies · Intake (brief) · The base loop · Patterns (hero, scroll, configurator, experience, data-viz) · Quality bars · Verification · Honesty notes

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

## The base loop (same discipline as `workflow.md`, different start)
1. Run `env_check.py` first (browser for renders, node for tooling, network for CDN vs local three).
2. Build the SMALLEST thing that could work first: renderer + camera + light + one mesh + render loop.
   Verify it opens and renders (`capture.py` with the viewer, or ask for a screenshot) BEFORE adding
   interaction, polish or content.
3. Then grow: structure the file/s (named nodes, parameters at the top), add the interaction, add content.
4. Verify each increment; keep the delivery openable with ONE command (`assets/viewer-template.html`
   pattern or a local server). Deliver with: files, open command, confidence layer, what was verified,
   and numbered proposal list (`improvements.md`) - never apply taste changes unasked.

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