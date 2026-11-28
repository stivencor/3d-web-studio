# Changelog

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