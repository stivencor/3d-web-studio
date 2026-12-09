# Changelog

## Unreleased
- Documentation and example integrity (honest-audit round):
  - `README.md` rewritten as a full guide (scope, who it is for / not for, capabilities with confidence
    layers, scripts, references, modelling rules, expected output quality, games, verification,
    limitations, user-reported problems) and `README.es.md` kept as a section-by-section mirror.
  - Images are real captures, not mockups: `assets/docs/robot-arm-iso.png` and
    `assets/docs/character-capsule-front.png` come from `capture.py` (Chrome headless,
    `verified_visually: true`); `assets/docs/pipeline.svg` is the loop diagram.
  - The character-capsule capture is published on purpose: it shows the primitive level of the
    code-built rigs, so "realistic human" stops being an implicit promise.
- Fixed: `assets/examples/character-capsule.spec.json` had two `rotation` tracks on `spine` in `walk`
  (glTF allows one channel per node+path), so the only character example did not build. The duplicate
  pitch track was removed; the example now builds and validates clean.
- Fixed: the game templates (`ragdoll`, `vehicle`, `character-controller`) were unreachable dead code -
  never called, written with JSON literals (`null`, `false`), an unsupported `capsule` shape and
  duplicate spine channels. They are now real specs in `assets/examples/` (`ragdoll.spec.json`,
  `vehicle.spec.json`, `character-controller.spec.json`), build and validate clean (ragdoll carries
  no clip, by design), and the dead functions were removed. `--list-examples` now lists 7 specs.
- `tests/run_tests.py` t01 discovers every shipped spec instead of three hardcoded names, and asserts
  at least 7, so a broken example fails the suite instead of shipping.
- `SKILL.md`: `--game` (glb_validate) and `--game-asset` (search_refs) documented; "When something
  cannot be done" states two limits plainly - photoreal organic characters are out of scope, and the
  gameplay smoke test is a template tied to one scene's globals.
- `TESTING.md`: coverage list updated (7 examples) and three honest "not verified" rows added (game
  references, the game smoke test as a gate, photoreal characters).
- `scripts/search_refs.py`: genre presets now expand into the queries of their sub-presets (previously
  `--game-asset zombie_game` searched the literal word "zombie"); `--count` is validated before the
  preset branch and takes priority over the query count; `--min-width` and `--timeout` are honored for
  presets; a downloaded file is saved only when its magic bytes prove it is an image (an HTML error
  page is skipped instead of being stored as `.jpg`); the search stops once enough candidates exist;
  the no-image failure exits 3 with the same honest fallback as `--query`. Test t33 covers the fake
  image and the preset expansion.
- New rule 9, "Leave the workspace clean": scratch scripts, fixtures, probes and downloaded samples
  created only to test something live outside the project (system temp dir) or in `_scratch/`, and are
  deleted before delivery with the removals reported; a file that duplicates an existing one is
  deleted instead of delivered twice. Mirrored in `README.md`, `README.es.md` and the delivery phase
  of `references/workflow.md`.
- Fase 3: Game Systems + Netcode (test #5 follow-up):
  - `references/game-systems.md`: Character controller completo (Rapier), camera, input, game loop, save/load, UI/HUD, audio, particles, debug, performance
  - `references/game-netcode.md`: WebSocket/WebRTC/WebTransport, server authority, client prediction, server reconciliation, entity interpolation, lag compensation, bandwidth optimization, anti-cheat
  - `glb_build_rig.py`: `example_character_controller()` template con animations (idle/walk/run/crouch)
  - `tests/game_smoke_test.py`: test estructural para patrones de juego
  - SKILL.md routing actualizado con game-systems.md, game-netcode.md
- Git hygiene in delivery: if the project is a git repository, the skill updates `.gitignore`
  ADDITIVELY (creates it if missing, NEVER removes user lines, prints what was added) to cover the
  generated `refs/` and `shots/`; analysis and verification documents stay tracked. Not a git repo:
  the skill says so and does nothing.
- Lazy parts, complete on interaction (acceptance test follow-up):
  - The parts table gains a **loads** column: `start` vs `on-interaction (<which>)`. Parts an
    interaction REVEALS (drawer box, door leaf inner face, case panel + interior, lid underside,
    unfolding arm) load AT the interaction - "not visible = not built" applies only to parts that
    STAY invisible.
  - Load window = the transition animation: parts mount while the drawer slides/opens; if they
    cannot mount in time, the interaction waits (loading state) instead of playing a loose panel.
    Position parity: loaded parts are children of the moving group and occupy the expected space.
  - Verification: round-report stills of each main interaction in its END state - a moving front
    panel with no body behind it is a measured defect (Rules 2 and 8).
- Browser-aided per-object construction (user decisions, same architecture):
  - `scripts/search_refs.py` (new): fallback reference-image search + download into
    `refs/<objeto>/vistas/` with a views.json manifest (native browser/search tools FIRST - the
    script only runs when the host has none, and fails honestly with exit 3 when there is no
    network). Test t33 (real downloads through a local server, no internet needed).
  - **The reference loop, object by object** (`from-scratch.md`): search -> multiple views per object
    (front/side/back/detail) -> LOOK at what was saved (delete wrong, fix manifest) -> fill the parts
    table citing the view that measured each part -> build piece by piece -> compare the object's
    stills against its own views. With a user room photo the loop runs TOO: user photos anchor the
    layout, searched views complete each object's shape; a part measured only in a searched view is
    tagged as such.
  - **Detail by distance and motion**: prominence score per piece + three distance levels swapped by
    camera distance + motion-aware chunk loading on BOTH layers (the experience preloads toward the
    walking direction; the build prioritizes the entry view, path, far zones). Never-visible parts:
    minimum anti-see-through thickness only, no interior, no micro-detail (rooms keep DoubleSide).
  - reference-analysis.md (each object gets its own loop), workflow.md (route + build order),
    performance-a11y.md (distance levels + velocity prefetch), SKILL.md (script + routing).
- Physics in three tiers + dependency protocol (user decision after test #4):
  - **T1 grounded physics is ALWAYS mandatory**: measured rest contact, colliders from the real
    footprint, no floats/intersections, authored motion stays coherent (wheels spin when rolling,
    the chair settles when sat on).
  - **T2 real-time simulation only for hero objects where it is visible** (drape, inertia, falling),
    proposed with cost, implemented as a minimal in-house solver or a library ONLY with consent.
  - **T3 simulation on everything is never a default** - recommendable, never unasked.
  - **Dependency protocol**: name the package, why the in-house alternative is not enough, the cost,
    then ASK; if declined, in-house solver or stay at T1. Rule 6 in SKILL.md points to it.
- Object-level realism (acceptance test #4 follow-up, same architecture):
  - **Parts table mandatory** before geometry for every multi-material object, with a WORKED EXAMPLE
    (gamer chair: 5 wheels, star base, gas column, seat pan, S-curve backrest, armrests, headrest
    pillow; desk PC: case + glass panel + RGB fans, 3 monitors + stands, keyboard/mouse/headphones/
    boom mic, cable management) - one-row tables mean the object was not really looked at.
  - **Detail ladder** (hero = micro-details: fasteners, seams, cables, brand marks; prop = identifying
    details; background = silhouette + material) so "the smallest detail" is owed where it is seen.
  - **Reference acquisition**: no reference -> research the real object, save to `refs/`, build and
    verify against it; a build with no reference at any point is declared, never compared against nothing.
  - `references/reference-analysis.md`: "No reference yet" procedure + "Room-scale" analysis (shell ->
    furniture with parts -> light sources -> textiles; every object gets a findings row).
  - workflow.md Route/Build and SKILL.md Rule 8 updated with the parts table and the research-first rule.
- Verification mechanism + interaction architecture (P0/P1 from the skill review; acceptance test #3
  follow-up):
  - **`scripts/still.py`** (new): serves a scene folder (or uses a running URL) and captures a shot
    list of fixed viewpoints (camera URL params + `window.__READY` handshake), writing shots.json
    with the same honesty conventions as capture.py (ok / blank / error, exit 3 without a browser).
    Tests t31 (end-to-end capture) and t32 (a page with no still mode fails honestly - needs
    Playwright).
  - Canonical **still-mode template** (~15 lines) in `references/from-scratch.md`, plus
    **inventory row** (every reference object present, nothing invented), **devices on when the
    reference shows them on** (a black screen reads as unbuilt) and **fresh reports** (a report whose
    inputs changed is rewritten - the stale "photo arrived in chat" while `refs/` exists is a false
    claim).
  - **State machine pattern** in `from-scratch.md` (exploring/walking/seated/using/lying/menu):
    transitions run to completion, incompatible inputs ignored, cursor modes in one owner, round
    report exercises enter/complete/leave/re-enter.
  - SKILL.md: `still.py` in the scripts table, Rule 2 names the tools and the report-freshness rule;
    workflow/reference-analysis verification steps use still.py and the inventory row.
- Mandatory render-vs-reference comparison (from acceptance test #3, same architecture):
  - `references/workflow.md` Verify loop: shot list built from the reference's own viewpoints;
    custom scenes MUST expose a still mode (camera URL params + ready handshake, the pattern of
    `assets/viewer-template.html?capture=1`) so viewpoints are reproducible; comparison is side by
    side from the same viewpoint, row by row, tagged measured/inferred/unknown; metrics are support
    only and need both images on disk (save a chat reference first) - otherwise declare "visual
    comparison only".
  - `references/reference-analysis.md`: new "Several views of the same space" (merge photo sets into
    one room, no duplicated furniture, camera per view becomes the shot list) and "How to compare a
    render with this checklist".
  - `references/from-scratch.md` Verification: stills, not impressions - default shot list (wide,
    hero, detail), round report cites the still file.
  - SKILL.md Rule 2: a checklist row marked "OK" without a side-by-side comparison is not
    verification.
- 3D modeling craft raise (from acceptance test #2, same architecture):
  - `references/from-scratch.md` gains **Integral decomposition** (function -> parts list -> per-part
    geometry/material/thickness/anchor -> assembly; a missing part is a bug, not a simplification),
    **Assembly and spatial coherence** (measured contact, axis discipline, DoubleSide interiors,
    instanced anchor math, verified motion, AABBs from the real footprint), and **Mesh, detail and
    material quality** (topology/density, bevels and real thickness, normals after deformation,
    overlap epsilon, organic vs rigid, object-native details, per-part materials, contact shadows).
  - New realism rung **L2.5 (detail pass)**; "Optimize, never amputate" rule in Quality bars.
  - `references/workflow.md` Build: every part built and assembled per the same discipline.
  - `references/rigging-router.md` Route M: pivots first, but finished geometry per part.
  - `references/performance-a11y.md` / `improvements.md`: simplification must pass the
    recognizability gate; LOD/instancing before deletion.
  - `references/glb-format.md` Pitfalls: double-sided interiors, normals after vertex deformation.
  - SKILL.md Rule 8 extended: integral decomposition, measured assembly, verified realism and motion.
- Acceptance test #1 ("landing 3D interactiva para un almacén de ropa", no reference) exposed two gaps
  in the from-scratch route; both are now covered in `references/from-scratch.md`:
  - **Recognizability gate**: name test before delivery (would a stranger name each object correctly?),
    extruded-silhouette volume rules (thin extrusion reads as cardboard from the side), details must
    read at scene scale, material is half of realism, gravity basics (rest on surfaces, contact
    shadow), and claims may describe only what the render shows.
  - **Realism ladder L0-L4** for any material (cloth, metal, glass, light): flat -> PBR+lighting ->
    material detail -> authored life (default target L3) -> real-time simulation (L4, opt-in, costed,
    no dependency without asking). Physics table: when a solver is needed vs authored rest poses.
  - New intake question (realism expected); configurator pattern now requires the hero option to be
    recognizable at first load.
- SKILL.md gains Rule 8 (recognizability + declared realism level).

## 0.1.0 - 2026-11-28

### Added
- **From-scratch route** (`references/from-scratch.md`): interactive 3D web scenes with no reference -
  hero sections, scroll-driven narratives, product configurators, experiences, 3D data visualizations.
- Public packaging: `LICENSE` (MIT), `README.md` (English), `INSTALL.md` (per-agent install guide for
  OpenCode, Claude Code, Codex, Gemini CLI, Antigravity, Cursor and any SKILL.md-reading agent),
  `.gitignore`, `.gitattributes`, `CHANGELOG.md`.
- Portable frontmatter: `license: MIT` and `metadata:` (version, repository) - only fields all supported
  hosts accept.
- Activation triggers in the skill description for the from-scratch cases (Spanish and English).

### Unchanged
- All reference-driven workflows, the honest-verification rules, and the stdlib-only core scripts and
  self-test (28 PASS / 0 FAIL / 2 SKIP on the author's machine; see `TESTING.md`).