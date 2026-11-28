# Changelog

## Unreleased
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