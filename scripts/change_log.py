#!/usr/bin/env python3
"""change_log.py - reversible log for automatic corrections and approved edits.
Python standard library only. Works on ANY file type (it stores full-file backups).

Every time the agent changes a user's model on its own (kind=auto-fix) or after approval
(kind=approved / user-request), it takes a snapshot first. The log lives next to the file:

  <folder of the file>/.3dws/changelog.jsonl
  <folder of the file>/.3dws/backups/<id>-<filename>

Usage
  python3 change_log.py snapshot model.glb --kind auto-fix --reason "normalized weights"   # prints the id
  python3 change_log.py finalize model.glb 0001            # records the hash of the file AFTER the edit
  python3 change_log.py list model.glb [--json]
  python3 change_log.py revert model.glb                   # undo the latest active change
  python3 change_log.py revert model.glb --id 0002 --force # also undoes any later changes

glb_edit.py --in-place calls snapshot/finalize for you. Use this script directly when the
file is changed by other tools (Blender, gltf-transform, a manual edit).
"""
import argparse
import datetime
import hashlib
import json
import os
import shutil
import sys

KINDS = ("auto-fix", "approved", "user-request")


class LogError(Exception):
    pass


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def _paths(path):
    d = os.path.join(os.path.dirname(os.path.abspath(path)), ".3dws")
    return d, os.path.join(d, "changelog.jsonl"), os.path.join(d, "backups")


def _events(path):
    _, log, _ = _paths(path)
    if not os.path.isfile(log):
        return []
    out = []
    with open(log, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
    return out


def _append(path, ev):
    d, log, _ = _paths(path)
    os.makedirs(d, exist_ok=True)
    with open(log, "a", encoding="utf-8") as f:
        f.write(json.dumps(ev, ensure_ascii=False) + "\n")


def _now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def entries(path):
    """Fold the event stream into one dict per snapshot for this file."""
    base = os.path.basename(path)
    by_id = {}
    order = []
    for ev in _events(path):
        if ev.get("event") == "snapshot":
            by_id[ev["id"]] = {**ev, "status": "pending", "after_sha256": None}
            order.append(ev["id"])
        elif ev.get("event") == "finalize" and ev["id"] in by_id:
            by_id[ev["id"]]["after_sha256"] = ev.get("after_sha256")
            by_id[ev["id"]]["status"] = "applied"
        elif ev.get("event") == "revert":
            for i in [ev["id"]] + ev.get("cascade", []):
                if i in by_id:
                    by_id[i]["status"] = "reverted"
    return [by_id[i] for i in order if by_id[i]["file"] == base]


def snapshot(path, kind="auto-fix", reason="", op=None):
    if kind not in KINDS:
        raise LogError(f"kind must be one of {KINDS}")
    if not os.path.isfile(path):
        raise LogError(f"file not found: {path}")
    n = sum(1 for e in _events(path) if e.get("event") == "snapshot") + 1
    sid = f"{n:04d}"
    _, _, bdir = _paths(path)
    os.makedirs(bdir, exist_ok=True)
    rel = os.path.join("backups", f"{sid}-{os.path.basename(path)}")
    shutil.copy2(path, os.path.join(os.path.dirname(bdir), rel))
    _append(path, {"event": "snapshot", "id": sid, "time": _now(), "file": os.path.basename(path), "kind": kind,
                   "reason": reason, "op": op, "backup": rel, "before_sha256": _sha(path)})
    return sid


def finalize(path, sid):
    if not any(e["id"] == sid for e in entries(path)):
        raise LogError(f"unknown change id {sid} for {os.path.basename(path)}")
    _append(path, {"event": "finalize", "id": sid, "time": _now(), "after_sha256": _sha(path)})


def revert(path, sid=None, force=False):
    es = entries(path)
    active = [e for e in es if e["status"] != "reverted"]
    if not active:
        raise LogError("nothing to revert: no active changes are recorded for this file.")
    if sid is None:
        target = active[-1]
    else:
        match = [e for e in active if e["id"] == sid]
        if not match:
            raise LogError(f"change {sid} is unknown or already reverted.")
        target = match[0]
    later = [e["id"] for e in active if e["id"] > target["id"]]
    if later and not force:
        raise LogError(f"change {target['id']} is not the latest. Reverting it would also discard later changes {later}. Re-run with --force to do that.")
    latest = active[-1]
    if os.path.isfile(path) and latest.get("after_sha256") and _sha(path) != latest["after_sha256"] and not force:
        raise LogError("the file was modified outside this log after the last recorded change. Re-run with --force to overwrite it with the backup anyway.")
    d, _, _ = _paths(path)
    backup = os.path.join(d, target["backup"])
    if not os.path.isfile(backup):
        raise LogError(f"backup file is missing: {backup}")
    tmp = path + ".revert.tmp"
    shutil.copy2(backup, tmp)
    os.replace(tmp, path)
    _append(path, {"event": "revert", "id": target["id"], "cascade": later, "time": _now(), "restored_sha256": _sha(path)})
    return target, later


def main():
    ap = argparse.ArgumentParser(description="Reversible change log for model edits.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("snapshot")
    s.add_argument("file")
    s.add_argument("--kind", default="auto-fix", choices=KINDS)
    s.add_argument("--reason", default="")
    s.add_argument("--op", default=None)
    f = sub.add_parser("finalize")
    f.add_argument("file")
    f.add_argument("id")
    l = sub.add_parser("list")
    l.add_argument("file")
    l.add_argument("--json", action="store_true")
    r = sub.add_parser("revert")
    r.add_argument("file")
    r.add_argument("--id")
    r.add_argument("--force", action="store_true")
    a = ap.parse_args()
    try:
        if a.cmd == "snapshot":
            print(snapshot(a.file, a.kind, a.reason, a.op))
        elif a.cmd == "finalize":
            finalize(a.file, a.id)
            print("ok")
        elif a.cmd == "list":
            es = entries(a.file)
            if a.json:
                print(json.dumps(es, indent=2))
            elif not es:
                print("No changes recorded for this file.")
            else:
                for e in es:
                    print(f"{e['id']}  {e['status']:<8} {e['kind']:<12} {e['time']}  {e.get('op') or ''}  {e['reason']}")
        elif a.cmd == "revert":
            t, later = revert(a.file, a.id, a.force)
            print(f"Reverted change {t['id']} ({t['reason'] or t.get('op') or 'no reason recorded'})." + (f" Also discarded later changes: {later}." if later else ""))
    except LogError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
