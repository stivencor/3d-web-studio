# Install 3d-web-studio (multi-agent)

This skill is a folder with a `SKILL.md` plus scripts and references. Any agent that reads `SKILL.md`
first works with it; several agents also have a conventional skills folder where copying the folder is
enough. Pick your agent below.

**Evidence markers:** ✅ path verified on the author's machine · 📄 from the vendor's official docs ·
⚠️ version-dependent - check in your version.

## 0. Before you start

| Requirement | Notes |
|---|---|
| Python 3.8+ | core scripts (standard library only); self-test needs 3.10+ |
| `python` vs `python3` | on Windows use `python` if `python3` is not on PATH |
| Optional tools | ffmpeg/OpenCV, Pillow, headless browser, Node/Blender - all detected, never assumed (`scripts/env_check.py`) |

## 1. Where each agent looks for skills

| Agent | Global / user path | Project path | Evidence |
|---|---|---|---|
| **OpenCode** | `~/.config/opencode/skills/3d-web-studio/` | `.opencode/skills/3d-web-studio/` | ✅ / 📄 |
| **Claude Code** | `~/.claude/skills/3d-web-studio/` | `.claude/skills/3d-web-studio/` | ✅ / 📄 |
| **Codex** | `~/.codex/skills/3d-web-studio/` (`$CODEX_HOME/skills`) | `.agents/skills/3d-web-studio/` | ✅ / 📄 |
| **Gemini CLI** | `~/.gemini/skills/3d-web-studio/` | `.gemini/skills/` or `.agents/skills/` | 📄 |
| **Antigravity** (IDE + CLI) | ⚠️ `~/.gemini/config/skills/` (IDE) / `~/.gemini/antigravity-cli/skills/` (CLI) | `.agents/skills/3d-web-studio/` (all surfaces read it) | 📄 / ⚠️ |
| **Cursor** | ⚠️ check your version | `.cursor/skills/3d-web-studio/` (folder name must match `name:`) | 📄 / ⚠️ |
| **Any agent** (no skills folder) | anywhere on disk | then: "read SKILL.md in this folder first" | ✅ |

OpenCode also reads `~/.claude/skills/` and `~/.agents/skills/` as global compatibility paths, and
`.claude/skills/` / `.agents/skills/` inside a project (📄). Installing once into `~/.agents/skills/`
therefore covers Gemini CLI, Antigravity and OpenCode together.

Frontmatter uses only fields all these hosts accept (`name`, `description`, `license`, `metadata`) -
no Claude-only substitutions, so the folder copies as-is.

## 2. Install - method A: git clone + copy (recommended)

Keeping the clone makes updates a `git pull`. Replace the destination with any path from the table.

**Windows (PowerShell):**
```powershell
git clone https://github.com/stivencor/3d-web-studio.git $env:USERPROFILE\src\3d-web-studio
Copy-Item -Recurse -Force $env:USERPROFILE\src\3d-web-studio "$env:USERPROFILE\.config\opencode\skills\3d-web-studio"
```

**macOS / Linux (bash):**
```bash
git clone https://github.com/stivencor/3d-web-studio.git ~/src/3d-web-studio
cp -R ~/src/3d-web-studio ~/.config/opencode/skills/3d-web-studio
```

Update later:
```powershell
git -C $env:USERPROFILE\src\3d-web-studio pull
Copy-Item -Recurse -Force $env:USERPROFILE\src\3d-web-studio\* "$env:USERPROFILE\.config\opencode\skills\3d-web-studio"
```

## 3. Install - method B: the universal skills CLI

If you have the Vercel skills CLI (`npx skills`), one command installs into `~/.agents/skills/`, which
Gemini CLI, Antigravity and OpenCode all read:

```bash
npx skills add stivencor/3d-web-studio --skill 3d-web-studio            # this project
npx skills add stivencor/3d-web-studio --skill 3d-web-studio --global   # user scope
```
⚠️ This repo ships the skill at its root; if your CLI version asks for a skill path inside the repo,
pass `.` (root) or check `npx skills --help`.

## 4. Install - method C: ZIP

Download the repo ZIP from GitHub, unzip, and copy the extracted `3d-web-studio/` folder (the one
containing `SKILL.md`) into one of the paths in the table above.

## 5. Verify the install (2 minutes)

```powershell
# 1. scripts run from the skill folder (paths are relative to it)
cd "$env:USERPROFILE\.config\opencode\skills\3d-web-studio"
python scripts/env_check.py        # prints what THIS environment can do

# 2. the agent picks the skill up - try any of these:
#    ES: "recrea esta imagen en 3D con three.js" / "inspecciona este glb y dime los huesos"
#        "quiero una landing con una escena 3D interactiva"
#    EN: "inspect this GLB and list the bones" / "build a product configurator in three.js"

# 3. self-test (needs Python 3.10+)
python tests/run_tests.py          # PASS / FAIL / SKIP per test
```

`SKIP` in the self-test means the test needed a tool the machine lacks - it is not a pass. See
[`TESTING.md`](TESTING.md) for what still needs checking in your environment.

## 6. Claude Desktop / claude.ai

These apps have no folder-based skills: upload the folder as a ZIP in Settings (Capabilities/Skills) if
your plan offers it, or paste the contents of `SKILL.md` into a Project's knowledge ⚠️ (menu names vary
by version). Claude Code is the native route.

## 7. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| "file not found: scripts/env_check.py" | run from the skill folder; the paths are relative to it |
| `python3` not found | Windows: use `python` (or `py`) |
| Skill does not activate | folder name must equal `name:` in the frontmatter (`3d-web-studio`); `SKILL.md` exactly (case); at most one directory deep |
| Viewer shows nothing / CORS | serve over http (`python -m http.server`) instead of `file://` |
| Viewer blank without network | three.js CDN blocked: use a local copy with `?three_base=/path/to/three` |
| Tests SKIP | optional tool missing - READ the skip line; it names what to install |
| Merge conflicts on update | you edited a copy inside the skills dir: patch the clone in `~/src` instead, then re-copy |