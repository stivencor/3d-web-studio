#!/usr/bin/env python3
"""glb_inspect.py - read a .glb/.gltf and report its structure. Python standard library only.

Reports: file info, node hierarchy (bones marked), meshes (vertices/triangles/attributes/
morph targets), materials, textures (size, dimensions, estimated GPU memory), skins
(joint list, influence limits), animations (duration, channels, targets), extensions,
and totals useful for performance budgets (triangles, draw-call estimate).

Usage
  python3 glb_inspect.py model.glb
  python3 glb_inspect.py model.glb --json
  python3 glb_inspect.py model.glb --sections skins,animations
  python3 glb_inspect.py model.glb --max-nodes 80

Counts come from accessor metadata, so Draco/Meshopt-compressed files can still be summarised.
"""
import argparse
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _glb import GlbError, die, load, read_accessor, scene_roots  # noqa: E402

SECTIONS = ["file", "nodes", "meshes", "materials", "textures", "skins", "animations", "totals"]
TEX_SLOTS = ["baseColorTexture", "metallicRoughnessTexture", "normalTexture", "occlusionTexture", "emissiveTexture"]


def image_dims(data):
    """Best-effort (w, h) from PNG, JPEG or KTX2 headers. Returns None if unknown."""
    try:
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            return struct.unpack(">II", data[16:24])
        if data[:12] == b"\xabKTX 20\xbb\r\n\x1a\n":
            return struct.unpack("<II", data[20:28])
        if data[:2] == b"\xff\xd8":
            i = 2
            while i + 9 < len(data):
                if data[i] != 0xFF:
                    i += 1
                    continue
                m = data[i + 1]
                if m in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    h, w = struct.unpack(">HH", data[i + 5:i + 9])
                    return (w, h)
                if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7:
                    i += 2
                    continue
                i += 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            if data[12:16] == b"VP8X":
                w = 1 + int.from_bytes(data[24:27], "little")
                h = 1 + int.from_bytes(data[27:30], "little")
                return (w, h)
            if data[12:16] == b"VP8 ":
                w, h = struct.unpack("<HH", data[26:30])
                return (w & 0x3FFF, h & 0x3FFF)
    except (struct.error, IndexError):
        return None
    return None


def safe_count(g, idx):
    try:
        return g["accessors"][idx]["count"]
    except (KeyError, IndexError, TypeError):
        return 0


def collect(doc, max_nodes):
    g = doc.gltf
    nodes = g.get("nodes", [])
    names = [n.get("name") or f"<node {i}>" for i, n in enumerate(nodes)]
    skins = g.get("skins", [])
    joint_set = {}
    for si, s in enumerate(skins):
        for j in s.get("joints", []):
            joint_set.setdefault(j, []).append(si)

    rep = {}
    size = os.path.getsize(doc.path) if doc.path and os.path.exists(doc.path) else None
    rep["file"] = {
        "path": doc.path, "bytes": size, "source_format": doc.source_format,
        "gltf_version": g.get("asset", {}).get("version"), "generator": g.get("asset", {}).get("generator"),
        "extensionsUsed": g.get("extensionsUsed", []), "extensionsRequired": g.get("extensionsRequired", []),
        "notes": doc.notes,
    }

    # nodes
    tree, seen = [], set()

    def walk(i, depth):
        if i in seen or i >= len(nodes):
            return
        seen.add(i)
        n = nodes[i]
        flags = []
        if i in joint_set:
            flags.append("bone")
        if "mesh" in n:
            flags.append(f"mesh:{g['meshes'][n['mesh']].get('name', n['mesh'])}" if n["mesh"] < len(g.get("meshes", [])) else "mesh:?")
        if "skin" in n:
            flags.append(f"skin:{n['skin']}")
        if "camera" in n:
            flags.append("camera")
        for k, tag in (("translation", "T"), ("rotation", "R"), ("scale", "S"), ("matrix", "M")):
            if k in n:
                flags.append(tag)
        tree.append({"index": i, "name": names[i], "depth": depth, "flags": flags})
        for c in n.get("children", []):
            walk(c, depth + 1)

    for r in scene_roots(doc):
        walk(r, 0)
    rep["nodes"] = {"count": len(nodes), "scenes": len(g.get("scenes", [])), "tree": tree[:max_nodes],
                    "tree_truncated": len(tree) > max_nodes, "unreachable": len(nodes) - len(seen)}

    # meshes
    meshes_out, tri_total, vert_total = [], 0, 0
    for mi, m in enumerate(g.get("meshes", [])):
        prims = []
        mt = 0
        mv = 0
        for p in m.get("primitives", []):
            attrs = p.get("attributes", {})
            vc = safe_count(g, attrs["POSITION"]) if "POSITION" in attrs else 0
            ic = safe_count(g, p["indices"]) if "indices" in p else vc
            mode = p.get("mode", 4)
            tris = ic // 3 if mode == 4 else max(ic - 2, 0) if mode in (5, 6) else 0
            exts = list((p.get("extensions") or {}).keys())
            prims.append({"mode": mode, "vertices": vc, "triangles": tris, "indexed": "indices" in p,
                          "attributes": sorted(attrs.keys()), "material": p.get("material"),
                          "morph_targets": len(p.get("targets", [])), "extensions": exts})
            mt += tris
            mv += vc
        tn = (m.get("extras") or {}).get("targetNames")
        meshes_out.append({"index": mi, "name": m.get("name"), "primitives": prims, "triangles": mt, "vertices": mv,
                           "morph_target_names": tn})
        tri_total += mt
        vert_total += mv
    rep["meshes"] = meshes_out

    # materials
    mats = []
    for i, m in enumerate(g.get("materials", [])):
        pbr = m.get("pbrMetallicRoughness", {})
        tex = [s for s in TEX_SLOTS if s in pbr or s in m]
        mats.append({"index": i, "name": m.get("name"), "baseColorFactor": pbr.get("baseColorFactor", [1, 1, 1, 1]),
                     "metallic": pbr.get("metallicFactor", 1.0), "roughness": pbr.get("roughnessFactor", 1.0),
                     "emissiveFactor": m.get("emissiveFactor"), "alphaMode": m.get("alphaMode", "OPAQUE"),
                     "doubleSided": m.get("doubleSided", False), "textures": tex,
                     "extensions": list((m.get("extensions") or {}).keys())})
    rep["materials"] = mats

    # textures / images
    imgs, mem = [], 0
    for i, im in enumerate(g.get("images", [])):
        info = {"index": i, "name": im.get("name"), "mime": im.get("mimeType"), "bytes": None, "dimensions": None}
        if "bufferView" in im:
            try:
                bv = g["bufferViews"][im["bufferView"]]
                off, ln = bv.get("byteOffset", 0), bv["byteLength"]
                info["bytes"] = ln
                info["dimensions"] = image_dims(bytes(doc.bin[off:off + ln]))
            except (KeyError, IndexError):
                pass
        elif "uri" in im:
            info["uri"] = im["uri"][:80]
        if info["dimensions"] and info["mime"] != "image/ktx2":
            w, h = info["dimensions"]
            info["gpu_mb_estimate"] = round(w * h * 4 * 1.33 / 1048576, 2)
            mem += w * h * 4 * 1.33
        imgs.append(info)
    rep["textures"] = {"textures": len(g.get("textures", [])), "images": imgs, "samplers": len(g.get("samplers", [])),
                       "gpu_mb_estimate_uncompressed": round(mem / 1048576, 2)}

    # skins
    sk_out = []
    for si, s in enumerate(skins):
        js = s.get("joints", [])
        users = [i for i, n in enumerate(nodes) if n.get("skin") == si]
        max_inf = 4
        for u in users:
            mesh = nodes[u].get("mesh")
            if mesh is not None and mesh < len(g.get("meshes", [])):
                for p in g["meshes"][mesh].get("primitives", []):
                    if "JOINTS_1" in p.get("attributes", {}):
                        max_inf = 8
        sk_out.append({"index": si, "name": s.get("name"), "joint_count": len(js),
                       "joints": [names[j] if j < len(names) else f"<node {j}>" for j in js][:300],
                       "skeleton_root": names[s["skeleton"]] if "skeleton" in s and s["skeleton"] < len(names) else None,
                       "has_inverse_bind_matrices": "inverseBindMatrices" in s, "used_by_nodes": [names[u] for u in users],
                       "max_influences_per_vertex": max_inf})
    rep["skins"] = sk_out

    # animations
    an_out = []
    for ai, a in enumerate(g.get("animations", [])):
        samplers = a.get("samplers", [])
        dur, paths, interp, targets, keys = 0.0, {}, {}, set(), []
        for ch in a.get("channels", []):
            t = ch.get("target", {})
            paths[t.get("path")] = paths.get(t.get("path"), 0) + 1
            if "node" in t and t["node"] < len(names):
                targets.add(names[t["node"]])
            try:
                sm = samplers[ch["sampler"]]
                interp[sm.get("interpolation", "LINEAR")] = interp.get(sm.get("interpolation", "LINEAR"), 0) + 1
                acc = g["accessors"][sm["input"]]
                keys.append(acc["count"])
                if acc.get("max"):
                    dur = max(dur, acc["max"][0])
                else:
                    vals = read_accessor(doc, sm["input"])
                    dur = max(dur, max(vals) if vals else 0)
            except (KeyError, IndexError, GlbError):
                continue
        an_out.append({"index": ai, "name": a.get("name"), "duration_s": round(dur, 4), "channels": len(a.get("channels", [])),
                       "paths": paths, "interpolation": interp, "targets_count": len(targets),
                       "targets_sample": sorted(targets)[:12], "keyframes_min": min(keys) if keys else 0,
                       "keyframes_max": max(keys) if keys else 0,
                       "approx_fps": round((max(keys) - 1) / dur, 1) if keys and dur > 0 else None})
    rep["animations"] = an_out

    # totals
    draw = 0
    seen2 = set()

    def count_draw(i):
        nonlocal draw
        if i in seen2 or i >= len(nodes):
            return
        seen2.add(i)
        m = nodes[i].get("mesh")
        if m is not None and m < len(g.get("meshes", [])):
            draw += len(g["meshes"][m].get("primitives", []))
        for c in nodes[i].get("children", []):
            count_draw(c)

    for r in scene_roots(doc):
        count_draw(r)
    inst_tris = 0
    seen3 = set()

    def inst(i):
        nonlocal inst_tris
        if i in seen3 or i >= len(nodes):
            return
        seen3.add(i)
        m = nodes[i].get("mesh")
        if m is not None and m < len(meshes_out):
            inst_tris += meshes_out[m]["triangles"]
        for c in nodes[i].get("children", []):
            inst(c)

    for r in scene_roots(doc):
        inst(r)
    rep["totals"] = {"triangles_unique_meshes": tri_total, "triangles_rendered_in_scene": inst_tris,
                     "vertices_unique_meshes": vert_total, "draw_calls_estimate": draw, "materials": len(mats),
                     "images": len(imgs), "bones": sum(s["joint_count"] for s in sk_out), "animations": len(an_out),
                     "morph_targets_max": max([p["morph_targets"] for m in meshes_out for p in m["primitives"]] or [0]),
                     "gpu_mb_estimate_uncompressed": rep["textures"]["gpu_mb_estimate_uncompressed"]}
    return rep


def fmt_bytes(n):
    if n is None:
        return "?"
    return f"{n/1048576:.2f} MB" if n >= 1048576 else f"{n/1024:.1f} KB"


def render(rep, sections):
    out = []

    def h(t):
        out.append("")
        out.append(f"== {t} ==")

    if "file" in sections:
        f = rep["file"]
        h("FILE")
        out.append(f"{f['path']}  ({fmt_bytes(f['bytes'])}, glTF {f['gltf_version']}, source {f['source_format']})")
        if f["generator"]:
            out.append(f"generator: {f['generator']}")
        if f["extensionsUsed"]:
            out.append("extensionsUsed: " + ", ".join(f["extensionsUsed"]))
        if f["extensionsRequired"]:
            out.append("extensionsRequired: " + ", ".join(f["extensionsRequired"]) + "  (the viewer/loader must support these)")
        for n in f["notes"]:
            out.append("note: " + n)
    if "nodes" in sections:
        n = rep["nodes"]
        h(f"NODES ({n['count']}, scenes {n['scenes']})")
        for t in n["tree"]:
            out.append("  " * t["depth"] + f"- {t['name']}" + (f"  [{', '.join(t['flags'])}]" if t["flags"] else ""))
        if n["tree_truncated"]:
            out.append("... (truncated, use --max-nodes or --json)")
        if n["unreachable"]:
            out.append(f"{n['unreachable']} node(s) not reachable from the scene roots")
    if "meshes" in sections:
        h(f"MESHES ({len(rep['meshes'])})")
        for m in rep["meshes"]:
            out.append(f"- [{m['index']}] {m['name']}: {m['vertices']} verts, {m['triangles']} tris, {len(m['primitives'])} primitive(s)")
            for p in m["primitives"]:
                extra = f", morph targets: {p['morph_targets']}" if p["morph_targets"] else ""
                ext = f", ext: {','.join(p['extensions'])}" if p["extensions"] else ""
                out.append(f"    prim mode {p['mode']}, material {p['material']}, attrs {','.join(p['attributes'])}{extra}{ext}")
            if m["morph_target_names"]:
                out.append(f"    targetNames: {m['morph_target_names']}")
    if "materials" in sections:
        h(f"MATERIALS ({len(rep['materials'])})")
        for m in rep["materials"]:
            col = ",".join(f"{c:.2f}" for c in m["baseColorFactor"])
            out.append(f"- [{m['index']}] {m['name']}: color({col}) metal {m['metallic']} rough {m['roughness']} {m['alphaMode']}"
                       + (" doubleSided" if m["doubleSided"] else "") + (f" tex:{','.join(m['textures'])}" if m["textures"] else "")
                       + (f" ext:{','.join(m['extensions'])}" if m["extensions"] else ""))
    if "textures" in sections:
        t = rep["textures"]
        h(f"TEXTURES ({t['textures']} textures, {len(t['images'])} images)")
        for im in t["images"]:
            d = f"{im['dimensions'][0]}x{im['dimensions'][1]}" if im["dimensions"] else "?"
            out.append(f"- [{im['index']}] {im['mime'] or '?'} {d} {fmt_bytes(im['bytes'])}" + (f" ~{im['gpu_mb_estimate']} MB GPU" if "gpu_mb_estimate" in im else ""))
        out.append(f"estimated GPU memory (uncompressed, with mipmaps): {t['gpu_mb_estimate_uncompressed']} MB")
    if "skins" in sections:
        h(f"SKINS ({len(rep['skins'])})")
        for s in rep["skins"]:
            out.append(f"- [{s['index']}] {s['name']}: {s['joint_count']} joints, root {s['skeleton_root']}, IBM {'yes' if s['has_inverse_bind_matrices'] else 'no'}, max influences {s['max_influences_per_vertex']}")
            out.append("    joints: " + ", ".join(s["joints"][:60]) + (" ..." if s["joint_count"] > 60 else ""))
    if "animations" in sections:
        h(f"ANIMATIONS ({len(rep['animations'])})")
        for a in rep["animations"]:
            out.append(f"- [{a['index']}] {a['name']}: {a['duration_s']}s, {a['channels']} channels {a['paths']}, interp {a['interpolation']}, "
                       f"keys {a['keyframes_min']}-{a['keyframes_max']} (~{a['approx_fps']} fps), {a['targets_count']} targets")
            if a["targets_sample"]:
                out.append("    targets: " + ", ".join(a["targets_sample"]))
    if "totals" in sections:
        t = rep["totals"]
        h("TOTALS")
        out.append(f"triangles (unique meshes): {t['triangles_unique_meshes']}   rendered in scene: {t['triangles_rendered_in_scene']}")
        out.append(f"vertices: {t['vertices_unique_meshes']}   draw calls (estimate): {t['draw_calls_estimate']}   materials: {t['materials']}")
        out.append(f"images: {t['images']}   bones: {t['bones']}   animations: {t['animations']}   max morph targets: {t['morph_targets_max']}")
        out.append(f"texture GPU memory (uncompressed estimate): {t['gpu_mb_estimate_uncompressed']} MB")
    return "\n".join(out).lstrip("\n")


def main():
    ap = argparse.ArgumentParser(description="Inspect a .glb/.gltf file.")
    ap.add_argument("file")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--sections", default=",".join(SECTIONS), help="comma list: " + ",".join(SECTIONS))
    ap.add_argument("--max-nodes", type=int, default=200)
    a = ap.parse_args()
    secs = [s.strip() for s in a.sections.split(",") if s.strip()]
    bad = [s for s in secs if s not in SECTIONS]
    if bad:
        die(f"unknown section(s): {', '.join(bad)}. Valid: {', '.join(SECTIONS)}")
    try:
        doc = load(a.file)
        rep = collect(doc, a.max_nodes)
    except GlbError as e:
        die(str(e))
    if a.json:
        print(json.dumps({k: v for k, v in rep.items() if k in secs}, indent=2))
    else:
        print(render(rep, secs))


if __name__ == "__main__":
    main()
