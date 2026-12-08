# Building a 3D web scene from scratch (no reference)

Contents: When this applies · Intake (brief) · The base loop · The reference loop, object by object · Integral decomposition · Assembly and spatial coherence · Recognizability gate · Mesh, detail and material quality · Realism ladder · Physics: three tiers · Patterns (hero, scroll, configurator, experience, data-viz) · State machine · Quality bars · Verification · Honesty notes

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
6. **The reference exists even when the user does not send one**: if the build has no reference file,
   RESEARCH the real object first (product photos, specs, the real thing if the user has it nearby),
   save the images to `refs/` in the project, and build against them. Building "from imagination"
   and comparing against nothing is how a room ends up as generic boxes - the reference is a step of
   the method, not an optional input (see `reference-analysis.md` "No reference yet").

## The reference loop, object by object (the internal browser)
Every object is processed ALONE, with its own reference set, before it is assembled. For each object
in the inventory (`references/reference-analysis.md` "Room-scale"):
1. **Search** with the agent's own tools first (browser / web search / fetch - whatever the host
   has). Only if none exists, `python3 scripts/search_refs.py --query "<objeto> <vista>" --out
   refs/<objeto>/vistas --count 4` (DuckDuckGo image search, stdlib only). If that also fails
   (no network, blocked), ASK the user for the images. Queries describe the object publicly
   ("silla gamer"): the user's files are never uploaded anywhere (Rule 6).
2. **Multiple views per object**: front, side, back, and a detail shot when the object has one
   (the hinge, the connectors, the mechanism). Three to five views is the working set.
3. **LOOK at what was saved** (vision): an image that does not show the object is DELETED and the
   manifest corrected - the tool downloads, the agent judges. What remains in `refs/<objeto>/vistas/`
   is the reference of record; views.json is its manifest.
4. **Fill the parts table from the views**: each part cites the view that measured it
   ("gas column - view02.jpg"). A part visible in NO view stays INFERRED and is said so.
5. **Build it piece by piece** (the parts table), then **compare**: the object's stills are captured
   from the same viewpoints as its views (the shot list reads `refs/<objeto>/views.json`) and
   compared side by side, row by row - the same mechanism as the room comparison, per object.
With a user reference (a room photo): the loop runs TOO - the user photos anchor the layout, and the
searched views supply what the photos do not show (the back of the monitor, the PC's side panel).
The searched reference never overrides the user's reference: it completes it.

## The base loop (same discipline as `workflow.md`, different start)
1. Run `env_check.py` first (browser for renders, node for tooling, network for CDN vs local three).
2. Build the SMALLEST thing that could work first: renderer + camera + light + one mesh + render loop.
   Verify it opens and renders (`capture.py` with the viewer, or ask for a screenshot) BEFORE adding
   interaction, polish or content.
3. Then grow: structure the file/s (named nodes, parameters at the top), add the interaction, add content.
4. Verify each increment; keep the delivery openable with ONE command (`assets/viewer-template.html`
   pattern or a local server). Deliver with: files, open command, confidence layer, what was verified,
   and numbered proposal list (`improvements.md`) - never apply taste changes unasked.

## Integral decomposition (build like a physical product)
Never interpret an object as one simplified figure. Before writing geometry, disassemble it on paper:
1. **Function first**: what is this object FOR? (a rack holds garments, a hoodie warms a head, a
   counter separates cashier from customer). Function names the parts.
2. **Parts list** - even for "simple" objects (a pencil is wood + graphite + ferrule + paint):
   external shells, internal structure, joints/fasteners, seams, movable parts, wear parts. Write the
   list down; a part missing from the list is a bug, not a simplification. The absence of an explicit
   instruction never licenses omitting a part the object needs.
3. **Per part**: geometry class (rigid / organic / mechanical), material, real thickness or section,
   how it attaches (slot, weld, hinge, seam, hanging hook), and its anchor (position/orientation/pivot).
4. **Assemble** respecting geometry, proportion, position, orientation and spatial relation of every
   part. Non-protagonist details (the inside of a pocket, the back of a sign) still get built when a
   camera can see them.
Complexity must be justified by the object, never by a simplification of the process.

### The parts table (mandatory before geometry)
Every object that has more than ONE material or function gets a table, filled BEFORE any mesh code:
| part | geometry class | material | real section/thickness | attaches to | detail level | **loads** |
|---|---|---|---|---|---|---|
| 5 wheels (one braked) | rigid, lathe/cylinder | hard plastic + rubber rim | 6 cm | star base, 3 axes | hero | start |
| star base | rigid, extruded 5-arm star | nylon + metal core | 3 cm | gas column | hero | start |
| gas column + cover | cylinder + plastic shroud | steel + ABS | 5 cm | seat pan | hero | start |
| seat pan + cushion | rounded box + slight organic | fabric over foam | 6 cm foam | column | hero | start |
| backrest + lumbar pillows | curved extrusion (s-shaped) | mesh fabric | 4 cm | seat frame | hero | start |
| drawer box (5 faces + rails) | rigid, thin panels | steel + laminate | 1 cm | drawer chest | prop | **on-interaction (open)** |
A worked second example - a desk PC: case (steel, tempered glass panel) + 3 RGB fans + PSU shroud +
3 monitors (bezel, stand, base, cable) + keyboard + mouse + mousepad + headphones + mic on a boom arm
+ cable management. Same table, same rules. A single-material box with a name on it is a SIGN, not an
object - if the table has one row, the object was not really looked at.

### Detail ladder (where the "smallest detail" goes)
- **Hero objects** (the thing the scene is about, first thing the camera sees): the full table plus
  micro-details - fasteners, seams, cables with slack, brand marks, screws, ribs, wear. This is where
  "down to the smallest detail" is owed.
- **Props** (secondary objects): silhouette + material + the 2-3 details that identify them.
- **Background** (distant or small): silhouette + material; no micro-detail (invisible = wasted polys).
- **Never-visible parts** (they STAY invisible: behind a fixed panel, inside a closed body that never
  opens): minimum thickness so nothing shows through, NO interior, NO micro-detail.
  (A room IS seen from inside: interiors of walkable spaces keep real walls / DoubleSide.)
The ladder is stated in the delivery so the user knows what was built at what level.

### Detail by distance and motion (three levels + prominence)
- **Prominence score** per piece decides its ladder level: distance from the entry camera x size on
  screen x whether the user's goal points at it. Score high -> hero treatment; score low -> prop or
  background.
- **Three distance levels** for repeated/proximal objects (near / mid / far) built ONCE and SWAPPED by
  camera distance: near = the full table, mid = silhouette + identifying details, far = silhouette +
  gross colour. The swap is a named, tested mechanism (not a fog trick): if the far level reads wrong
  at the near level's distance, the far level is too detailed or the near one too poor.
- **Motion-aware loading** (both layers): the EXPERIENCE preloads the next chunks toward where the
  user is walking (velocity direction x a few metres ahead) and unloads what is left behind; the
  BUILD PRIORITIZES what the user sees first (entry view, then the path, then the far zones). A
  detail that cannot be seen in the first 5 seconds is never the reason a scene stalls.

### Lazy parts, complete on interaction
"Not visible = not built" applies ONLY to parts that stay invisible. Parts that an INTERACTION reveals
(a drawer's box, a door leaf's inner face, a case panel and its interior, a lid and its underside,
an unfolding arm) are NOT optional: they load at the moment of the interaction, so the interaction
shows the whole object, not a loose panel.
- **The parts table says it**: every part carries a `loads` value - `start` or
  `on-interaction (<which one>)`. A part marked `on-interaction` exists only after that interaction
  has been triggered.
- **Load window**: the parts mount DURING the interaction's transition animation (the opening drawer
  builds its box while it slides). If the mounting cannot finish inside the transition, the
  interaction WAITS (loading state) - it does not play half an object.
- **Position parity**: the loaded parts are children of the moving group and occupy exactly the space
  the interaction expects (the drawer's sides slide WITH the front); nothing appears "somewhere else"
  or with a different scale than the closed state suggested.
- **Any object, not only drawers**: doors, cabinets, case panels, lids, covers, arms, trays. If the
  camera can see it after the action, it must exist after the action.
- **Verification**: the round report includes stills of the interaction (open state). A front panel
  that moves with no body behind it is a MEASURED defect (Rules 2 and 8) - the fix is the missing
  parts, not a slower animation.

## Assembly and spatial coherence (verify with numbers, not by eye)
- **Contact**: every part either rests on a surface or is attached to another part - MEASURED, not
  eyeballed: a tabletop at y=0.74 with 0.06 thickness means stacks START at 0.77; a shelf at
  0.42±0.025 means stacks start at 0.445. Gaps under ~5 mm read as contact; negative gaps
  (intersection) read as broken geometry.
- **Axes**: decide which axis runs along each dimension and keep it consistent - a 16 m baseboard
  along a wall runs on the wall's axis (BoxGeometry(0.06, 0.14, 16) for Z, not X); a rack that runs
  along X spreads its items along X. A wrong axis displaces the part by metres: check the numbers.
- **Interiors**: rooms built from planes need the face toward the camera or `side: DoubleSide` - a
  single-sided wall seen from behind is invisible and the room dissolves.
- **Instanced repetition**: repeated parts (rack legs, boxes, garments on a bar) share the same anchor
  math: spread = center + index * step, clamped to the parent's real extent.
- **Verified life**: if you declare L3 motion, PROVE it runs - vertex weights applied to indexed
  geometry silently do nothing (check the guard), and sway must not break contact (amplitudes in
  millimetres, anchored at the support).
- **Collision volumes**: obstacles get AABBs from the part's REAL footprint (smallest box containing
  it), not from the group's origin.

## Recognizability gate (before any delivery)
Look at your own render and ask, for EVERY object the copy names: **would a stranger name it
correctly?** (name test). A hoodie must read as a hoodie, not as a flat tag with a bump.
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

## Mesh, detail and material quality (the craft inside the gate)
- **Topology and density**: segments only where curvature needs them (`curveSegments` 8-12 for
  silhouettes, 4-8 for cylinders, `height_segments` where a part bends). Density follows the object:
  a flat panel does not need 500 faces; a curved hood does. Primitives are a STARTING point - they
  must be transformed (extruded outlines, lathes, tubes, boolean-free unions of parts) into the
  geometry the object actually has.
- **Edges and thickness**: bevel everything a hand would touch (~1-2% of the part's size); surfaces
  with two sides get real thickness (~10-20% of the silhouette's smaller dimension), never a single
  plane. Razor-sharp edges read as paper.
- **Normals and deformation**: after ANY vertex manipulation (ruffle, sway, crumble, taper) recompute
  normals (`computeVertexNormals`); movement without normals reads as flat paper. Zero-area triangles
  break normals - never generate them.
- **Overlaps**: details that sit on a surface offset ALONG the surface normal by a real epsilon
  (1-3 mm at scene scale); two surfaces at the same depth z-fight and flicker.
- **Organic vs rigid**: organic shapes (hoods, cushions, drape) read better from lathes/tubes/curved
  extrusions with enough rings to bend; mechanical parts (legs, bars, frames) read from boxes and
  cylinders WITH chamfers/fillets and correct sections.
- **Details that belong to the object** (seams, hems, ribbed cuffs, collars, plackets, zips, buttons,
  belts, back pockets, panels, moldings, baseboards) come from the object's nature and function -
  identified, not invented. Each must read at the default camera; if it does not read, it is not built.
- **Per-part materials**: cloth (roughness ~0.9 + weave normal/roughness maps), metal (metalness ~0.9,
  low roughness), wood (grain texture), glass (transmission or opacity + env) - every part gets the
  material that transmits ITS properties. Uniform flat colour needs a justification.
- **Contact shadows and occlusion**: `castShadow`/`receiveShadow` on the parts that touch; the default
  lighting rig is environment (RoomEnvironment/PMREM) + one key light with shadow + fill + ACES tone
  mapping. A scene with no contact shadow reads as a diagram.

## Realism ladder (any material: cloth, metal, glass, light)
| Level | What it is | Cost | Use when |
|---|---|---|---|
| L0 | Flat color (`MeshBasicMaterial`), no light | ~0 | wireframes, storyboards, posters |
| L1 | PBR + lighting: StandardMaterial, env map, key/fill, shadows, tone mapping | low | the page baseline; metal reads correct here |
| L2 | Material detail: roughness/normal maps, procedural wrinkle noise, small vertex displacement | low-med | product/scene "feels like a material", not plastic |
| L2.5 | Detail pass: seams, hems, ribs, zips, panels, moldings, baseboards; per-part materials; contact shadows | med | objects with named features (see the craft section) |
| L3 | Authored life: sway, travelling waves (chain-skinning - the `animation.md` / `glb_build_rig.py` pattern), idle loops | med | the DEFAULT TARGET for web scenes: alive without a physics engine |
| L4 | Real-time simulation: cloth (mass-spring/XPBD), rigid bodies, collisions | high | hero objects where it is VISIBLE (drape, inertia, falling); per-frame CPU, tuning, instability on mobile; only with the dependency protocol (see Physics) |
Rules: declare the level reached in the delivery. "Smooth on mobile" requires a measurement on the
target device (see Verification). L4 on mobile: propose, never assume.

## Physics: three tiers, decided per object (not per scene)
| Tier | What it means | When | Cost |
|---|---|---|---|
| **T1 - grounded (ALWAYS, no exceptions)** | nothing floats: every part rests on a surface or is attached, with MEASURED contact; colliders are the part's real footprint (AABB/sphere, not the group origin); nothing intersects; authored motion stays coherent (wheels spin when the chair rolls, the chair settles when sat on, the door swings on its hinge) | every object, every scene | ~0 |
| **T2 - real-time simulation (hero objects, when it is VISIBLE)** | cloth that drapes and wrinkles (curtains, bedding, a garment being tried on), objects with inertia that fall when pushed, wheels that keep rolling. Written as a minimal solver (mass-spring / XPBD, pinned grid) or a library - see the dependency protocol | only where the camera and the interaction actually show it | per-frame CPU, tuning, weak on mobile |
| **T3 - simulation on everything** | motor de físicas global | never as a default; only if the user explicitly asks and accepts the cost | high; instability on modest hardware |

T1 is not optional: a scene with floating objects fails the comparison regardless of its tier. T2 is
PROPOSED with before/after cost (see `improvements.md`), never applied silently. T3 is a proposal the
agent may recommend but does not implement unasked.

### Dependency protocol (physics or anything else - Rule 6)
When T2 (or any feature) would need an external package or service, the agent must, IN ONE MESSAGE:
1. name exactly what would be installed (package, version source, size),
2. why the alternative (a ~30-line in-house solver, authored motion) is not enough here,
3. what it costs (performance, mobile risk, maintenance),
4. ASK for explicit consent - and if the answer is no, implement the in-house version or stay at T1.
Installing without that message is a rule violation even if the install "works".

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

### State machine (any interactive scene - walk, sit, use, lie down)
When objects have multi-step interactions, model them as an explicit state machine, not as flags:
- **States**: exploring, walking, sitting-down, seated-at-desk, using-computer, seated-in-armchair,
  playing, lying-down, lying, standing-up, in-menu... one state at a time.
- **Transitions run to completion**: an action (walk to chair -> sit -> camera blend) is NOT
  cancelled halfway by a stray key; the input that would interrupt is IGNORED, not queued as a cut.
  Leaving an interaction is its own action (stand up) that returns control.
- **The transition is also the load window**: parts marked `on-interaction` mount during it (see
  "Lazy parts, complete on interaction"); if they cannot mount in time, the transition waits.
- **Incompatible actions**: while seated, "walk" does nothing (or is silently ignored); the state
  machine decides, not scattered if-statements.
- **Cursor modes**: captured while exploring, free over interfaces (computer, TV, menus), released
  in menus - one place owns the mode, the rest ask it.
- The round report exercises the main transitions (enter, complete, leave, re-enter) - an interaction
  that only works on the first try is reported as untested for the rest.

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
- **Optimize, never amputate**: repeated parts use instancing and shared geometries/materials; LODs
  for many-instance props; shadow maps sized to the target. Deleting a detail to save triangles is a
  regression, not an optimization - a simplification still has to pass the recognizability gate
  (`improvements.md` for the proposal format).

## Verification
- Render with `capture.py` (or the viewer + a screenshot request) and check composition, motion seams,
  interaction states, and the mobile layout as far as this environment allows.
- **Stills, not impressions**: a custom scene exposes a still mode and `scripts/still.py` walks the
  shot list (`python3 still.py --root . --views shots.json`). The canonical still mode (~15 lines):
  read the camera params from the URL, freeze the camera, hide the UI, and set
  `window.__READY = true` when the first frame is drawn:
  ```js
  const q = new URLSearchParams(location.search);
  const still = q.get('still') === '1';
  if (still) { /* camera.position.set(+q.get('cx'), +q.get('cy'), +q.get('cz'));
                 camera.lookAt(+q.get('tx')||0, +q.get('ty')||0, +q.get('tz')||0);
                 ui.hidden = true; */ }
  // after the first render: window.__READY = true;  (still.py waits for exactly this)
  ```
  shots.json records per shot ok/error/blank: a failed shot is NOT a comparison.
- If a reference/mock exists, the shot list is its viewpoints and the comparison is side by side,
  row by row (`reference-analysis.md` "How to compare"); `compare_images.py` numbers are support only.
- **Inventory row**: every object visible in the reference exists in the render and nothing is
  invented - a missing rug, PC, plant or a black screen where the reference shows content is a
  measured difference, not a detail for "later".
- **Interactions too**: the round report includes stills of each main interaction in its END state
  (drawer open, door open, case open). A moving panel with no body behind it is a measured defect.
- **Devices on when the reference shows them on**: a screen with no content reads as unbuilt.
- Performance claims ("smooth on mobile") require a measurement on the target device. Without one, say
  "not measured on mobile" - do not borrow a desktop result.
- **Fresh reports**: when the inputs change (the reference arrives as a file, a still mode is added,
  a defect is fixed), the verification text is REWRITTEN - a report that still says "the photo
  arrived in chat" while `refs/habitacion.jpg` sits on disk is a false claim (Rule 2).

## Honesty notes
- What you could not verify (no browser, no mobile, no network, no GPU) is stated plainly with the
  fallback the user can run - same rule as the reference path: a smaller honest result beats a claimed one.
- From-scratch design decisions are YOUR taste: present the direction, offer 2-3 alternatives when the
  goal allows, and keep the parameters on top of the file so the user can retune without you.
- Declare the realism level you reached (L0-L4) and never describe L4 behavior you did not build.
- Performance claims ("60fps", "smooth on mobile") need a measurement on the target device; without
  one, say "not measured on <device>".