#!/usr/bin/env python3
"""game_smoke_test.py - structural smoke test for game character controller patterns.

This test validates that the character controller patterns in the skill are structurally sound:
- Character capsule template exists and is valid
- Rapier character controller patterns are documented
- Physics integration patterns are present
- Game architecture references exist
- No actual browser test (requires Playwright + browser)
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = os.path.join(ROOT, "scripts")


def check_file_exists(path, description):
    """Check if a file exists."""
    if not os.path.isfile(path):
        return False, f"{description} not found: {path}"
    return True, ""


def check_json_valid(path, description):
    """Check if a file is valid JSON."""
    try:
        with open(path, encoding="utf-8") as f:
            json.load(f)
        return True, ""
    except Exception as e:
        return False, f"{description} invalid JSON: {e}"


def check_glb_build_rig_has_character_template():
    """Check that glb_build_rig.py has character-capsule example."""
    spec_path = os.path.join(ROOT, "assets", "examples", "character-capsule.spec.json")
    ok, msg = check_file_exists(spec_path, "character-capsule.spec.json")
    if not ok:
        return False, msg
    ok, msg = check_json_valid(spec_path, "character-capsule.spec.json")
    if not ok:
        return False, msg
    with open(os.path.join(ROOT, "assets", "examples", "character-capsule.spec.json"), encoding="utf-8") as f:
        spec = json.load(f)
    # Validate key fields
    required = ["name", "mode", "joints", "parts", "animations"]
    for r in required:
        if r not in spec:
            return False, f"character-capsule.spec.json missing field: {r}"
    if spec.get("name") != "character-capsule":
        return False, "character-capsule.spec.json name mismatch"
    if spec.get("mode") != "skin":
        return False, "character-capsule.spec.json mode should be 'skin'"
    if len(spec.get("joints", [])) < 15:
        return False, "character-capsule.spec.json needs at least 15 joints for character"
    if len(spec.get("parts", [])) < 10:
        return False, "character-capsule.spec.json needs at least 10 parts for character"
    if len(spec.get("animations", [])) < 2:
        return False, "character-capsule.spec.json needs at least 2 animations (idle, walk)"
    return True, ""


def check_game_references_exist():
    """Check that game architecture and physics references exist."""
    refs = [
        ("references/game-architecture.md", "Game architecture reference"),
        ("references/game-physics.md", "Game physics (Rapier) reference"),
    ]
    for path, desc in refs:
        path = os.path.join(ROOT, path)
        ok, msg = check_file_exists(path, desc)
        if not ok:
            return False, msg
    return True, ""


def check_skill_references_game_patterns():
    """Check that SKILL.md references the new game patterns."""
    skill_path = os.path.join(ROOT, "SKILL.md")
    with open(skill_path, encoding="utf-8") as f:
        skill = f.read()
    required = [
        "game-architecture.md",
        "game-physics.md",
        "character-capsule",
        "Rapier",
        "character controller",
    ]
    for req in required:
        if req not in skill:
            return False, f"SKILL.md missing reference to: {req}"
    return True, ""


def run_checks():
    """Run all structural checks."""
    checks = [
        ("Character capsule template", check_glb_build_rig_has_character_template),
        ("Game references exist", check_game_references_exist),
        ("SKILL.md references game patterns", check_skill_references_game_patterns),
    ]

    results = []
    for name, check_fn in checks:
        ok, msg = check_fn()
        if ok:
            results.append(f"  PASS: {name}")
        else:
            results.append(f"  FAIL: {name} - {msg}")
    return results


def main():
    parser = argparse.ArgumentParser(description="Game patterns structural smoke test")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    results = run_checks()
    for r in results:
        print(r)

    failed = [r for r in results if r.startswith("  FAIL:")]
    if failed:
        print(f"\n{len(failed)} check(s) failed")
        return 1
    print("\nAll structural checks passed")
    return 0


if __name__ == "__main__":
    import argparse
    sys.exit(main())