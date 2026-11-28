#!/usr/bin/env python3
"""glb_edit.py - modify a .glb/.gltf without Blender. Python standard library only.

Edits (change what the model is or looks like - normally need the user's approval)
  rename-node        --map "old=new,old2=new2" | --map-file m.json | --strip-prefix P | --add-prefix P
  rename-animation   --from OLD --to NEW
  remove-animation   --name NAME[,NAME2]
  trim-clip          --animation NAME --start S --end E [--new-name N] [--replace] [--keep-time]
  set-material       --material NAME|INDEX [--base-color r,g,b,a|#rrggbb] [--metallic F] [--roughness F]
                     [--emissive r,g,b] [--alpha-mode OPAQUE|MASK|BLEND] [--double-sided true|false] [--rename N]
Repairs (fix defects, do not change the intended design)
  normalize-weights  make skin weights sum to 1 per vertex (and clamp negatives)
  normalize-quats    make animation rotation keyframes unit quaternions
  fix-bounds         recompute min/max of POSITION and animation-input accessors
  flip-winding       --mesh NAME|INDEX|all [--what winding|normals|both]   (default: winding)
  prune              drop unreferenced accessors/bufferViews (smaller file; refuses compressed files)

Output
  --out PATH          write a new file (default: never overwrite the input)
  --in-place          overwrite the input AFTER taking a reversible snapshot (see change_log.py)
  --reason TEXT       stored in the change log      --kind auto-fix|approved|user-request
  --dry-run           report what would change, write nothing
Saving always produces a .glb. A summary of what changed is printed as JSON.
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import change_log  # noqa: E402
from _glb import (COMP, GlbError, add_accessor, die, load, quat_normalize, quat_slerp, read_accessor, save,  # noqa: E402
                  write_accessor_inplace)

FIX_CMDS = {"normalize-weights", "normalize-quats", "fix-bounds", "flip-winding", "prune"}
REFUSE_PRUNE = {"KHR_draco_mesh_compression", "EXT_meshopt_compression", "EXT_mesh_gpu_instancing"}


# --------------------------------------------------------------------------- helpers
def srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def parse_color(s):
    s = s.strip()
    if s.startswith("#"):
        h = s[1:]
        if len(h) not in (6, 8):
            raise GlbError(f"bad color '{s}', use #rrggbb or r,g,b,a (linear 0-1)")
        v = [int(h[i:i + 2], 16) / 255 for i in range(0, len(h), 2)]
        return [srgb_to_linear(x) for x in v[:3]] + [v[3] if len(v) == 4 else 1.0]
    try:
        v = [float(x) for x in s.split(",")]
    except ValueError:
        raise GlbError(f"bad color '{s}', use #rrggbb or r,g,b,a (linear 0-1)")
    if len(v) not in (3, 4):
        raise GlbError("color needs 3 or 4 numbers")
    return v + [1.0] if len(v) == 3 else v


def find_by_name(items, key, what):
    names = [i.get("name") for i in items]
    if str(key).lstrip("-").isdigit() and 0 <= int(key) < len(items) and key not in names:
        return int(key)
    if key in names:
        return names.index(key)
    raise GlbError(f"{what} '{key}' not found. Available: {[n for n in names if n] or 'none (use the numeric index)'}")


def is_compressed(g, acc_idx):
    a = g["accessors"][acc_idx]
    return "bufferView" in a and bool(g["bufferViews"][a["bufferView"]].get("extensions"))


# --------------------------------------------------------------------------- edits
def cmd_rename_node(doc, a):
    g = doc.gltf
    nodes = g.get("nodes", [])
    mapping = {}
    if a.map:
        for pair in a.map.split(","):
            if "=" not in pair:
                raise GlbError(f"--map entry '{pair}' must look like old=new")
            k, v = pair.split("=", 1)
            mapping[k.strip()] = v.strip()
    if a.map_file:
        with open(a.map_file, encoding="utf-8") as f:
            mapping.update(json.load(f))
    if not (mapping or a.strip_prefix or a.add_prefix):
        raise GlbError("give --map, --map-file, --strip-prefix or --add-prefix")
    old_names = [n.get("name") for n in nodes]
    new_names = list(old_names)
    for i, n in enumerate(old_names):
        if n is None:
            continue
        nn = mapping.get(n, n)
        if a.strip_prefix and nn.startswith(a.strip_prefix):
            nn = nn[len(a.strip_prefix):]
        if a.add_prefix:
            nn = a.add_prefix + nn
        new_names[i] = nn
    missing = [k for k in mapping if k not in old_names]
    if missing:
        raise GlbError(f"names in the mapping not found in the file: {missing[:10]}")
    changed = [(o, n) for o, n in zip(old_names, new_names) if o != n]
    dup_before = {x for x in old_names if x and old_names.count(x) > 1}
    dup_after = {x for x in new_names if x and new_names.count(x) > 1}
    if dup_after - dup_before:
        raise GlbError(f"rename would create duplicate node names: {sorted(dup_after - dup_before)[:10]}. Nothing was changed.")
    for n, nn in zip(nodes, new_names):
        if nn is not None:
            n["name"] = nn
    return {"changed": bool(changed), "renamed": len(changed), "examples": changed[:8]}


def cmd_rename_animation(doc, a):
    anims = doc.gltf.get("animations", [])
    i = find_by_name(anims, a.from_, "animation")
    if any(x.get("name") == a.to for j, x in enumerate(anims) if j != i):
        raise GlbError(f"an animation named '{a.to}' already exists")
    old = anims[i].get("name")
    anims[i]["name"] = a.to
    return {"changed": old != a.to, "from": old, "to": a.to}


def cmd_remove_animation(doc, a):
    g = doc.gltf
    anims = g.get("animations", [])
    idxs = sorted({find_by_name(anims, n.strip(), "animation") for n in a.name.split(",")}, reverse=True)
    removed = [anims[i].get("name") for i in idxs]
    for i in idxs:
        del anims[i]
    if not anims:
        g.pop("animations", None)
    return {"changed": True, "removed": removed, "note": "Their keyframe data stays in the file until you run 'prune'."}


def _sample(times, vals, t, path, interp):
    if t <= times[0]:
        return vals[0]
    if t >= times[-1]:
        return vals[-1]
    k = max(i for i in range(len(times)) if times[i] <= t)
    if times[k] == t:
        return vals[k]
    if interp == "STEP":
        return vals[k]
    f = (t - times[k]) / (times[k + 1] - times[k])
    A, B = vals[k], vals[k + 1]
    if path == "rotation":
        return quat_normalize(quat_slerp(tuple(A), tuple(B), f))
    return tuple(x + f * (y - x) for x, y in zip(A, B))


def cmd_trim_clip(doc, a):
    g = doc.gltf
    anims = g.get("animations", [])
    ai = find_by_name(anims, a.animation, "animation")
    src = anims[ai]
    s, e = a.start, a.end
    if s < 0 or e <= s:
        raise GlbError("need 0 <= start < end (seconds)")
    new = {"name": a.new_name or f"{src.get('name', 'clip')}_trim", "samplers": [], "channels": []}
    if any(x.get("name") == new["name"] for j, x in enumerate(anims) if not (a.replace and j == ai)):
        raise GlbError(f"an animation named '{new['name']}' already exists; use --new-name")
    maxt = 0.0
    for ch in src.get("channels", []):
        sm = src["samplers"][ch["sampler"]]
        if sm.get("interpolation", "LINEAR") == "CUBICSPLINE":
            raise GlbError("trim-clip does not support CUBICSPLINE samplers (tangents would be corrupted). Resample the clip in Blender or use LINEAR.")
        times = read_accessor(doc, sm["input"])
        maxt = max(maxt, times[-1])
    if s >= maxt:
        raise GlbError(f"start ({s}s) is at or after the end of the clip ({maxt:.3f}s)")
    end = min(e, maxt)
    clamped = end != e
    cache = {}
    for ch in src.get("channels", []):
        sm = src["samplers"][ch["sampler"]]
        interp = sm.get("interpolation", "LINEAR")
        times = read_accessor(doc, sm["input"])
        raw = read_accessor(doc, sm["output"])
        path = ch["target"]["path"]
        if path == "weights":
            n = len(raw) // len(times)
            vals = [tuple(raw[i * n:(i + 1) * n]) for i in range(len(times))]
        else:
            vals = [tuple(v) for v in raw]
        nt = [s] + [t for t in times if s < t < end] + [end]
        nv = [_sample(times, vals, t, path, interp) for t in nt]
        if not a.keep_time:
            nt = [t - s for t in nt]
        key = (sm["input"], tuple(nt))
        if key not in cache:
            cache[key] = add_accessor(doc, nt, 5126, "SCALAR", minmax=True)
        flat = [c for v in nv for c in v] if path == "weights" else nv
        out = add_accessor(doc, flat, 5126, "SCALAR" if path == "weights" else ("VEC4" if path == "rotation" else "VEC3"))
        new["samplers"].append({"input": cache[key], "output": out, "interpolation": interp})
        new["channels"].append({"sampler": len(new["samplers"]) - 1, "target": dict(ch["target"])})
    if a.replace:
        anims[ai] = new
    else:
        anims.append(new)
    return {"changed": True, "new_animation": new["name"], "window_s": [s, end], "new_duration_s": round(end - s if not a.keep_time else end, 4),
            "original_duration_s": round(maxt, 4), "end_clamped_to_clip_length": clamped, "replaced_original": bool(a.replace)}


def cmd_set_material(doc, a):
    g = doc.gltf
    mats = g.get("materials", [])
    if not mats:
        raise GlbError("the file has no materials")
    m = mats[find_by_name(mats, a.material, "material")]
    pbr = m.setdefault("pbrMetallicRoughness", {})
    ch = []
    if a.base_color:
        pbr["baseColorFactor"] = parse_color(a.base_color)
        ch.append("baseColorFactor")
    if a.metallic is not None:
        pbr["metallicFactor"] = a.metallic
        ch.append("metallicFactor")
    if a.roughness is not None:
        pbr["roughnessFactor"] = a.roughness
        ch.append("roughnessFactor")
    if a.emissive:
        m["emissiveFactor"] = parse_color(a.emissive)[:3]
        ch.append("emissiveFactor")
    if a.alpha_mode:
        m["alphaMode"] = a.alpha_mode
        ch.append("alphaMode")
    if a.double_sided is not None:
        m["doubleSided"] = a.double_sided.lower() in ("1", "true", "yes")
        ch.append("doubleSided")
    if a.rename:
        m["name"] = a.rename
        ch.append("name")
    if not ch:
        raise GlbError("nothing to change: pass at least one property option")
    return {"changed": True, "material": m.get("name"), "properties": ch}


# --------------------------------------------------------------------------- repairs
def cmd_normalize_weights(doc, a):
    g = doc.gltf
    fixed_vertices = unweighted = 0
    done = set()
    for mesh in g.get("meshes", []):
        for p in mesh.get("primitives", []):
            at = p.get("attributes", {})
            sets = sorted(int(k.split("_")[1]) for k in at if k.startswith("WEIGHTS_"))
            if not sets:
                continue
            accs = [at[f"WEIGHTS_{s}"] for s in sets]
            if tuple(accs) in done or any(is_compressed(g, x) or "bufferView" not in g["accessors"][x] for x in accs):
                continue
            done.add(tuple(accs))
            data = [read_accessor(doc, x) for x in accs]
            ints = [g["accessors"][x]["componentType"] in (5121, 5123) for x in accs]
            div = [COMP[g["accessors"][x]["componentType"]][2] for x in accs]
            new = [[] for _ in accs]
            dirty = False
            for vi in range(len(data[0])):
                rows = [[max(0.0, w) for w in d[vi]] for d in data]
                tot = sum(sum(r) for r in rows)
                if tot <= 1e-9:
                    unweighted += 1
                    for k in range(len(accs)):
                        new[k].append(tuple(data[k][vi]))
                    continue
                orig_tot = sum(sum(d[vi]) for d in data)
                if abs(orig_tot - 1.0) > 1e-6 or any(w < 0 for d in data for w in d[vi]):
                    rows = [[w / tot for w in r] for r in rows]
                    fixed_vertices += 1
                    dirty = True
                if any(ints):  # keep integer sum exact for normalized UNSIGNED_BYTE/SHORT weights
                    q = [[int(round(w * div[k])) for w in r] for k, r in enumerate(rows)]
                    target = int(round(div[[i for i, f in enumerate(ints) if f][0]]))
                    diff = target - sum(sum(r) for r in q)
                    if diff:
                        bk, bi = max(((k, i) for k, r in enumerate(q) for i in range(len(r))), key=lambda t: q[t[0]][t[1]])
                        q[bk][bi] += diff
                    rows = [[v / div[k] for v in r] for k, r in enumerate(q)]
                for k in range(len(accs)):
                    new[k].append(tuple(rows[k]))
            if dirty:
                for k, x in enumerate(accs):
                    write_accessor_inplace(doc, x, new[k])
    return {"changed": fixed_vertices > 0, "vertices_normalized": fixed_vertices, "vertices_with_zero_weight_left_untouched": unweighted,
            "note": "Vertices with zero total weight cannot be repaired automatically; bind them to a bone." if unweighted else None}


def cmd_normalize_quats(doc, a):
    g = doc.gltf
    fixed = 0
    done = set()
    for an in g.get("animations", []):
        for ch in an.get("channels", []):
            if ch.get("target", {}).get("path") != "rotation":
                continue
            sm = an["samplers"][ch["sampler"]]
            oi = sm["output"]
            if oi in done or is_compressed(g, oi):
                continue
            done.add(oi)
            vals = read_accessor(doc, oi)
            cub = sm.get("interpolation") == "CUBICSPLINE"
            out, dirty = [], False
            for k, q in enumerate(vals):
                if cub and k % 3 != 1:
                    out.append(tuple(q))
                    continue
                L = math.sqrt(sum(c * c for c in q))
                if abs(L - 1.0) > 1e-6:
                    q = quat_normalize(tuple(q))
                    fixed += 1
                    dirty = True
                out.append(tuple(q))
            if dirty:
                write_accessor_inplace(doc, oi, out)
    return {"changed": fixed > 0, "keyframes_normalized": fixed}


def cmd_fix_bounds(doc, a):
    g = doc.gltf
    targets = set()
    for mesh in g.get("meshes", []):
        for p in mesh.get("primitives", []):
            if "POSITION" in p.get("attributes", {}):
                targets.add(p["attributes"]["POSITION"])
    for an in g.get("animations", []):
        for sm in an.get("samplers", []):
            targets.add(sm["input"])
    updated = 0
    for ai in sorted(targets):
        acc = g["accessors"][ai]
        if "bufferView" not in acc or is_compressed(g, ai) or acc.get("sparse"):
            continue
        vals = read_accessor(doc, ai)
        if not vals:
            continue
        n = len(acc["min"]) if "min" in acc else (1 if acc["type"] == "SCALAR" else {"VEC2": 2, "VEC3": 3, "VEC4": 4}.get(acc["type"], 0))
        if n == 0:
            continue
        cols = [[(v if n == 1 else v[k]) for v in vals] for k in range(n)]
        cast = float if acc["componentType"] == 5126 else int
        lo, hi = [cast(min(c)) for c in cols], [cast(max(c)) for c in cols]
        if acc.get("min") != lo or acc.get("max") != hi:
            acc["min"], acc["max"] = lo, hi
            updated += 1
    return {"changed": updated > 0, "accessors_updated": updated}


def cmd_flip_winding(doc, a):
    g = doc.gltf
    meshes = g.get("meshes", [])
    if a.mesh == "all":
        sel = list(range(len(meshes)))
    else:
        sel = [find_by_name(meshes, a.mesh, "mesh")]
    what = a.what
    idx_done, nrm_done = set(), set()
    flipped_prims = 0
    for mi in sel:
        for p in meshes[mi].get("primitives", []):
            if p.get("mode", 4) != 4:
                continue
            if what in ("winding", "both"):
                if "indices" in p:
                    ia = p["indices"]
                    if ia in idx_done:
                        continue
                    if is_compressed(g, ia):
                        raise GlbError("indices are compressed (Draco/Meshopt); decompress first")
                    idx = read_accessor(doc, ia)
                    sw = []
                    for t in range(0, len(idx) - 2, 3):
                        sw += [idx[t], idx[t + 2], idx[t + 1]]
                    write_accessor_inplace(doc, ia, sw)
                    idx_done.add(ia)
                else:
                    vc = g["accessors"][p["attributes"]["POSITION"]]["count"]
                    sw = []
                    for t in range(0, vc - 2, 3):
                        sw += [t, t + 2, t + 1]
                    p["indices"] = add_accessor(doc, sw, 5125 if vc > 65535 else 5123, "SCALAR", 34963)
                flipped_prims += 1
            if what in ("normals", "both") and "NORMAL" in p.get("attributes", {}):
                na = p["attributes"]["NORMAL"]
                if na not in nrm_done:
                    if is_compressed(g, na):
                        raise GlbError("normals are compressed; decompress first")
                    write_accessor_inplace(doc, na, [tuple(-c for c in v) for v in read_accessor(doc, na)])
                    nrm_done.add(na)
                    if what == "normals":
                        flipped_prims += 1
    return {"changed": flipped_prims > 0, "primitives_changed": flipped_prims, "what": what,
            "note": "Tangents (if any) were not modified." if any("TANGENT" in p.get("attributes", {}) for m in meshes for p in m.get("primitives", [])) else None}


def cmd_prune(doc, a):
    g = doc.gltf
    ext = set(g.get("extensionsUsed", []))
    if ext & REFUSE_PRUNE or doc.multi_buffer:
        raise GlbError(f"prune refuses files using {sorted(ext & REFUSE_PRUNE) or 'several buffers'}: it cannot track their buffer references. Use gltf-transform prune instead.")
    for m in g.get("meshes", []):
        for p in m.get("primitives", []):
            if p.get("extensions"):
                raise GlbError("a primitive carries extensions that may reference buffers; use gltf-transform prune instead.")
    accs = g.get("accessors", [])
    used = set()
    for m in g.get("meshes", []):
        for p in m.get("primitives", []):
            used.update(p.get("attributes", {}).values())
            if "indices" in p:
                used.add(p["indices"])
            for t in p.get("targets", []):
                used.update(t.values())
    for s in g.get("skins", []):
        if "inverseBindMatrices" in s:
            used.add(s["inverseBindMatrices"])
    for an in g.get("animations", []):
        for sm in an.get("samplers", []):
            used.update((sm["input"], sm["output"]))
    amap = {old: new for new, old in enumerate(sorted(used))}
    used_bv = set()
    for old in used:
        ac = accs[old]
        if "bufferView" in ac:
            used_bv.add(ac["bufferView"])
        sp = ac.get("sparse")
        if sp:
            used_bv.add(sp["indices"]["bufferView"])
            used_bv.add(sp["values"]["bufferView"])
    for im in g.get("images", []):
        if "bufferView" in im:
            used_bv.add(im["bufferView"])
    bvs = g.get("bufferViews", [])
    bvmap, newbin, newbvs = {}, bytearray(), []
    for old in sorted(used_bv):
        bv = dict(bvs[old])
        off, ln = bv.get("byteOffset", 0), bv["byteLength"]
        newbin.extend(b"\0" * (-len(newbin) % 4))
        bv["byteOffset"] = len(newbin)
        newbin.extend(doc.bin[off:off + ln])
        bvmap[old] = len(newbvs)
        newbvs.append(bv)
    before = len(doc.bin)
    new_accs = []
    for old in sorted(used):
        ac = dict(accs[old])
        if "bufferView" in ac:
            ac["bufferView"] = bvmap[ac["bufferView"]]
        if ac.get("sparse"):
            sp = json.loads(json.dumps(ac["sparse"]))
            sp["indices"]["bufferView"] = bvmap[sp["indices"]["bufferView"]]
            sp["values"]["bufferView"] = bvmap[sp["values"]["bufferView"]]
            ac["sparse"] = sp
        new_accs.append(ac)
    for m in g.get("meshes", []):
        for p in m.get("primitives", []):
            p["attributes"] = {k: amap[v] for k, v in p["attributes"].items()}
            if "indices" in p:
                p["indices"] = amap[p["indices"]]
            if "targets" in p:
                p["targets"] = [{k: amap[v] for k, v in t.items()} for t in p["targets"]]
    for s in g.get("skins", []):
        if "inverseBindMatrices" in s:
            s["inverseBindMatrices"] = amap[s["inverseBindMatrices"]]
    for an in g.get("animations", []):
        for sm in an.get("samplers", []):
            sm["input"], sm["output"] = amap[sm["input"]], amap[sm["output"]]
    for im in g.get("images", []):
        if "bufferView" in im:
            im["bufferView"] = bvmap[im["bufferView"]]
    removed_acc = len(accs) - len(new_accs)
    removed_bv = len(bvs) - len(newbvs)
    g["accessors"] = new_accs
    g["bufferViews"] = newbvs
    doc.bin = newbin
    for k in ("accessors", "bufferViews"):
        if not g[k]:
            g.pop(k)
    return {"changed": removed_acc > 0 or removed_bv > 0 or len(newbin) != before, "accessors_removed": removed_acc,
            "bufferViews_removed": removed_bv, "binary_bytes_before": before, "binary_bytes_after": len(newbin)}


# --------------------------------------------------------------------------- cli
def build_parser():
    ap = argparse.ArgumentParser(description="Edit/repair a .glb/.gltf (see module docstring).", formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("input")
        p.add_argument("--out")
        p.add_argument("--in-place", action="store_true")
        p.add_argument("--reason", default="")
        p.add_argument("--kind", choices=change_log.KINDS)
        p.add_argument("--dry-run", action="store_true")

    p = sub.add_parser("rename-node"); common(p)
    p.add_argument("--map"); p.add_argument("--map-file"); p.add_argument("--strip-prefix"); p.add_argument("--add-prefix")
    p = sub.add_parser("rename-animation"); common(p)
    p.add_argument("--from", dest="from_", required=True); p.add_argument("--to", required=True)
    p = sub.add_parser("remove-animation"); common(p)
    p.add_argument("--name", required=True)
    p = sub.add_parser("trim-clip"); common(p)
    p.add_argument("--animation", required=True); p.add_argument("--start", type=float, required=True)
    p.add_argument("--end", type=float, required=True); p.add_argument("--new-name")
    p.add_argument("--replace", action="store_true"); p.add_argument("--keep-time", action="store_true")
    p = sub.add_parser("set-material"); common(p)
    p.add_argument("--material", required=True); p.add_argument("--base-color"); p.add_argument("--metallic", type=float)
    p.add_argument("--roughness", type=float); p.add_argument("--emissive"); p.add_argument("--alpha-mode", choices=["OPAQUE", "MASK", "BLEND"])
    p.add_argument("--double-sided"); p.add_argument("--rename")
    for name in ("normalize-weights", "normalize-quats", "fix-bounds", "prune"):
        common(sub.add_parser(name))
    p = sub.add_parser("flip-winding"); common(p)
    p.add_argument("--mesh", required=True); p.add_argument("--what", choices=["winding", "normals", "both"], default="winding")
    return ap


HANDLERS = {"rename-node": cmd_rename_node, "rename-animation": cmd_rename_animation, "remove-animation": cmd_remove_animation,
            "trim-clip": cmd_trim_clip, "set-material": cmd_set_material, "normalize-weights": cmd_normalize_weights,
            "normalize-quats": cmd_normalize_quats, "fix-bounds": cmd_fix_bounds, "flip-winding": cmd_flip_winding, "prune": cmd_prune}


def main():
    a = build_parser().parse_args()
    kind = a.kind or ("auto-fix" if a.cmd in FIX_CMDS else "approved")
    if not a.dry_run:
        if a.in_place and a.out:
            die("use either --in-place or --out, not both")
        if not a.in_place and not a.out:
            die("choose where to write: --out NEW.glb (safe) or --in-place (snapshot + overwrite). Use --dry-run to only preview.")
        if a.out and os.path.abspath(a.out) == os.path.abspath(a.input):
            die("--out is the same as the input; use --in-place so a snapshot is taken first.")
    try:
        doc = load(a.input)
        if a.in_place and doc.source_format != "glb" and not a.dry_run:
            die("--in-place on a .gltf would silently convert it to .glb; use --out instead.")
        res = HANDLERS[a.cmd](doc, a)
        res = {k: v for k, v in res.items() if v is not None}
        res["command"] = a.cmd
        if a.dry_run:
            res["dry_run"] = True
        elif not res.get("changed"):
            res["written"] = False
            res["message"] = "Nothing needed changing; no file written and no snapshot taken."
        elif a.in_place:
            sid = change_log.snapshot(a.input, kind, a.reason, a.cmd)
            save(doc, a.input)
            change_log.finalize(a.input, sid)
            res.update({"written": a.input, "change_id": sid, "undo": f"python3 change_log.py revert {a.input} --id {sid}"})
        else:
            save(doc, a.out)
            res["written"] = a.out
        print(json.dumps(res, indent=2, ensure_ascii=False))
    except (GlbError, change_log.LogError) as e:
        die(str(e))
    except (OSError, ValueError, KeyError, IndexError) as e:
        die(f"{type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
