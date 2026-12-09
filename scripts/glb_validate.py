#!/usr/bin/env python3
"""glb_validate.py - check a .glb/.gltf for structural and rigging/animation defects.
Python standard library only. It is a pragmatic checker, NOT a replacement for the
official Khronos glTF-Validator (use that when available, see references/tool-routing.md).

Usage
  python3 glb_validate.py model.glb
  python3 glb_validate.py model.glb --json
  python3 glb_validate.py model.glb --strict          # warnings also give exit code 1
  python3 glb_validate.py model.glb --max-per-code 10

Exit code: 0 = no errors, 1 = errors found (or warnings with --strict), 2 = could not read file.
Each issue has a severity (ERROR / WARN / INFO), a stable code, a location and, when a
script here can repair it, a `fix` hint (see glb_edit.py).
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _glb import (COMP, GlbError, die, load, mat_inverse, mat_mul, parent_map, read_accessor,  # noqa: E402
                  scene_roots, world_matrices)

ANIM_PATHS = ("translation", "rotation", "scale", "weights")
EXPECT = {"translation": ("VEC3", 3), "rotation": ("VEC4", 4), "scale": ("VEC3", 3)}


class Report:
    def __init__(self):
        self.items = []

    def add(self, sev, code, where, msg, fix=None):
        self.items.append({"severity": sev, "code": code, "where": where, "message": msg, "fix": fix})

    def error(self, *a, **k):
        self.add("ERROR", *a, **k)

    def warn(self, *a, **k):
        self.add("WARN", *a, **k)

    def info(self, *a, **k):
        self.add("INFO", *a, **k)


def nm(g, i):
    try:
        return g["nodes"][i].get("name") or f"node {i}"
    except (KeyError, IndexError, TypeError):
        return f"node {i}"


def is_compressed_bv(g, bvi):
    try:
        return bool(g["bufferViews"][bvi].get("extensions"))
    except (KeyError, IndexError):
        return False


# --------------------------------------------------------------------------- structure
def check_references(doc, R):
    g = doc.gltf
    n_nodes = len(g.get("nodes", []))
    n_meshes, n_skins = len(g.get("meshes", [])), len(g.get("skins", []))
    n_acc, n_bv = len(g.get("accessors", [])), len(g.get("bufferViews", []))
    n_mat, n_tex, n_img = len(g.get("materials", [])), len(g.get("textures", [])), len(g.get("images", []))
    if g.get("asset", {}).get("version") != "2.0":
        R.error("E_VERSION", "asset", "asset.version must be '2.0'.")
    for si, s in enumerate(g.get("scenes", [])):
        for n in s.get("nodes", []):
            if not 0 <= n < n_nodes:
                R.error("E_REF_NODE", f"scenes[{si}]", f"scene lists node {n} which does not exist.")
    pm = parent_map(doc)
    for i, n in enumerate(g.get("nodes", [])):
        for c in n.get("children", []):
            if not 0 <= c < n_nodes:
                R.error("E_REF_NODE", f"nodes[{i}] '{nm(g, i)}'", f"child {c} does not exist.")
        if "mesh" in n and not 0 <= n["mesh"] < n_meshes:
            R.error("E_REF_MESH", f"nodes[{i}] '{nm(g, i)}'", f"mesh {n['mesh']} does not exist.")
        if "skin" in n and not 0 <= n["skin"] < n_skins:
            R.error("E_REF_SKIN", f"nodes[{i}] '{nm(g, i)}'", f"skin {n['skin']} does not exist.")
        if "skin" in n and "mesh" not in n:
            R.error("E_SKIN_WITHOUT_MESH", f"nodes[{i}] '{nm(g, i)}'", "node has a skin but no mesh.")
        if "matrix" in n and any(k in n for k in ("translation", "rotation", "scale")):
            R.error("E_MATRIX_AND_TRS", f"nodes[{i}] '{nm(g, i)}'", "node has both matrix and TRS properties.")
        s = n.get("scale")
        if s and any(abs(v) < 1e-9 for v in s):
            R.warn("W_ZERO_SCALE", f"nodes[{i}] '{nm(g, i)}'", "scale has a zero component (non-invertible transform).")
        elif s and any(v < 0 for v in s):
            R.info("I_NEGATIVE_SCALE", f"nodes[{i}] '{nm(g, i)}'", "negative scale flips triangle winding; check that faces still render correctly.")
    for c, ps in pm.items():
        if len(ps) > 1:
            R.error("E_NODE_MULTI_PARENT", f"nodes[{c}] '{nm(g, c)}'", f"node has {len(ps)} parents; the hierarchy must be a forest.")
    # cycles
    for i in range(n_nodes):
        seen, cur = set(), i
        while cur in pm and pm[cur]:
            if cur in seen:
                R.error("E_NODE_CYCLE", f"nodes[{i}]", "node hierarchy contains a cycle.")
                break
            seen.add(cur)
            cur = pm[cur][0]
    for mi, m in enumerate(g.get("meshes", [])):
        ntargets = None
        for pi, p in enumerate(m.get("primitives", [])):
            w = f"meshes[{mi}].primitives[{pi}]"
            for k, a in p.get("attributes", {}).items():
                if not 0 <= a < n_acc:
                    R.error("E_REF_ACCESSOR", w, f"attribute {k} uses accessor {a} which does not exist.")
            if "indices" in p and not 0 <= p["indices"] < n_acc:
                R.error("E_REF_ACCESSOR", w, f"indices accessor {p['indices']} does not exist.")
            if "material" in p and not 0 <= p["material"] < n_mat:
                R.error("E_REF_MATERIAL", w, f"material {p['material']} does not exist.")
            if "POSITION" not in p.get("attributes", {}) and "KHR_draco_mesh_compression" not in (p.get("extensions") or {}):
                R.warn("W_NO_POSITION", w, "primitive has no POSITION attribute.")
            t = len(p.get("targets", []))
            if ntargets is None:
                ntargets = t
            elif t != ntargets:
                R.error("E_MORPH_COUNT_MISMATCH", f"meshes[{mi}]", "primitives of one mesh must have the same number of morph targets.")
        if "weights" in m and ntargets is not None and len(m["weights"]) != ntargets:
            R.error("E_MORPH_WEIGHTS_LEN", f"meshes[{mi}] '{m.get('name')}'", f"mesh.weights has {len(m['weights'])} values but {ntargets} morph targets.")
        tn = (m.get("extras") or {}).get("targetNames")
        if tn is not None and ntargets is not None and len(tn) != ntargets:
            R.warn("W_MORPH_NAMES_LEN", f"meshes[{mi}]", f"extras.targetNames has {len(tn)} names for {ntargets} targets.")
    for mi, m in enumerate(g.get("materials", [])):
        pbr = m.get("pbrMetallicRoughness", {})
        for slot in ("baseColorTexture", "metallicRoughnessTexture"):
            if slot in pbr and not 0 <= pbr[slot].get("index", -1) < n_tex:
                R.error("E_REF_TEXTURE", f"materials[{mi}]", f"{slot} uses a texture that does not exist.")
        for slot in ("normalTexture", "occlusionTexture", "emissiveTexture"):
            if slot in m and not 0 <= m[slot].get("index", -1) < n_tex:
                R.error("E_REF_TEXTURE", f"materials[{mi}]", f"{slot} uses a texture that does not exist.")
    for ti, t in enumerate(g.get("textures", [])):
        if "source" in t and not 0 <= t["source"] < n_img:
            R.error("E_REF_IMAGE", f"textures[{ti}]", f"source image {t['source']} does not exist.")
    for ai, a in enumerate(g.get("accessors", [])):
        if "bufferView" in a and not 0 <= a["bufferView"] < n_bv:
            R.error("E_REF_BUFFERVIEW", f"accessors[{ai}]", f"bufferView {a['bufferView']} does not exist.")


def check_bounds(doc, R):
    g = doc.gltf
    blen = len(doc.bin)
    if doc.multi_buffer:
        R.info("I_BOUNDS_SKIPPED", "buffers", "several buffers present; byte-range checks skipped.")
        return
    for bi, bv in enumerate(g.get("bufferViews", [])):
        if bv.get("extensions"):
            continue
        end = bv.get("byteOffset", 0) + bv.get("byteLength", 0)
        if end > blen:
            R.error("E_BUFFERVIEW_OOB", f"bufferViews[{bi}]", f"range ends at byte {end} but the binary buffer has {blen} bytes.")
    for ai, a in enumerate(g.get("accessors", [])):
        if a.get("componentType") not in COMP or a.get("type") not in ("SCALAR", "VEC2", "VEC3", "VEC4", "MAT2", "MAT3", "MAT4"):
            R.error("E_ACCESSOR_TYPE", f"accessors[{ai}]", "invalid componentType or type.")
            continue
        if "bufferView" not in a or not 0 <= a["bufferView"] < len(g.get("bufferViews", [])):
            continue
        bv = g["bufferViews"][a["bufferView"]]
        if bv.get("extensions"):
            continue
        try:
            from _glb import accessor_layout
            base, stride, elem, _, _, _ = accessor_layout(doc, ai)
        except GlbError as e:
            R.error("E_ACCESSOR_OOB", f"accessors[{ai}]", str(e))
            continue
        cnt = a.get("count", 0)
        need = (cnt - 1) * stride + elem if cnt else 0
        bv_end = bv.get("byteOffset", 0) + bv.get("byteLength", 0)
        if base + need > bv_end:
            R.error("E_ACCESSOR_OOB", f"accessors[{ai}]", f"accessor needs bytes up to {base + need} but its bufferView ends at {bv_end}.")
        if (base % COMP[a["componentType"]][1]) != 0:
            R.warn("W_ACCESSOR_ALIGN", f"accessors[{ai}]", "accessor offset is not aligned to its component size.")


def minmax_check(doc, R, ai, where, required):
    g = doc.gltf
    a = g["accessors"][ai]
    if "min" not in a or "max" not in a:
        if required:
            R.warn("W_NO_MINMAX", where, f"accessor {ai} has no min/max (required by the spec).", fix="glb_edit.py fix-bounds")
        return
    try:
        vals = read_accessor(doc, ai)
    except GlbError:
        return
    if not vals:
        return
    n = len(a["min"])
    cols = [[(v if n == 1 else v[k]) for v in vals] for k in range(n)]
    for k in range(n):
        lo, hi = min(cols[k]), max(cols[k])
        tol = 1e-5 * max(1.0, abs(lo), abs(hi))
        if abs(lo - a["min"][k]) > tol or abs(hi - a["max"][k]) > tol:
            R.warn("W_MINMAX_MISMATCH", where, f"accessor {ai} min/max do not match its data (culling/bounds will be wrong).", fix="glb_edit.py fix-bounds")
            return


# --------------------------------------------------------------------------- geometry
def check_geometry(doc, R, sample_tris=4000):
    g = doc.gltf
    for mi, m in enumerate(g.get("meshes", [])):
        for pi, p in enumerate(m.get("primitives", [])):
            w = f"meshes[{mi}].primitives[{pi}]"
            attrs = p.get("attributes", {})
            if "POSITION" not in attrs:
                continue
            pa = g["accessors"][attrs["POSITION"]] if 0 <= attrs["POSITION"] < len(g.get("accessors", [])) else None
            if pa is None or "bufferView" not in pa or is_compressed_bv(g, pa["bufferView"]):
                R.info("I_GEOMETRY_SKIPPED", w, "geometry is compressed or sparse; vertex-level checks skipped.")
                continue
            try:
                pos = read_accessor(doc, attrs["POSITION"])
                minmax_check(doc, R, attrs["POSITION"], w, True)
                if any(not math.isfinite(c) for v in pos for c in v):
                    R.error("E_NAN_POSITION", w, "POSITION contains NaN or infinite values.")
                    continue
                vc = len(pos)
                idx = read_accessor(doc, p["indices"]) if "indices" in p else list(range(vc))
                if idx and max(idx) >= vc:
                    R.error("E_INDEX_RANGE", w, f"an index ({max(idx)}) points past the last vertex ({vc - 1}).")
                    continue
                if p.get("mode", 4) != 4:
                    continue
                if "NORMAL" not in attrs:
                    R.info("I_NO_NORMALS", w, "no NORMAL attribute; viewers will use flat shading.")
                    continue
                nrm = read_accessor(doc, attrs["NORMAL"])
            except GlbError as e:
                R.error("E_MALFORMED", w, str(e))
                continue
            tris = len(idx) // 3
            if tris == 0:
                continue
            step = max(1, tris // sample_tris)
            neg = posn = degenerate = checked = 0
            for t in range(0, tris, step):
                i0, i1, i2 = idx[3 * t], idx[3 * t + 1], idx[3 * t + 2]
                a, b, c = pos[i0], pos[i1], pos[i2]
                u = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
                v = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
                fn = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
                L = math.sqrt(fn[0] ** 2 + fn[1] ** 2 + fn[2] ** 2)
                checked += 1
                if L < 1e-12:
                    degenerate += 1
                    continue
                avg = [nrm[i0][k] + nrm[i1][k] + nrm[i2][k] for k in range(3)]
                d = sum(fn[k] * avg[k] for k in range(3))
                if d < 0:
                    neg += 1
                elif d > 0:
                    posn += 1
            used = neg + posn
            if checked and degenerate / checked > 0.05:
                R.warn("W_DEGENERATE_TRIS", w, f"{degenerate}/{checked} sampled triangles have zero area.")
            if used >= 8:
                ratio = neg / used
                vol = None
                if tris <= 300000:
                    vol = 0.0
                    for t in range(tris):
                        a, b, c = pos[idx[3 * t]], pos[idx[3 * t + 1]], pos[idx[3 * t + 2]]
                        vol += (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) + a[2] * (b[0] * c[1] - b[1] * c[0]))
                if ratio > 0.85:
                    hint = ""
                    if vol is not None:
                        hint = (" Signed volume is negative: triangle winding is inside-out (flip winding)." if vol < 0
                                else " Signed volume is positive: winding looks fine, so the vertex normals point inward (flip normals).")
                    R.warn("W_NORMALS_INVERTED", w, f"{ratio:.0%} of sampled triangles have vertex normals opposite to their winding.{hint} Volume check is only meaningful for closed meshes.",
                           fix="glb_edit.py flip-winding --mesh <name> --what winding|normals (pick per the volume hint)")
                elif ratio > 0.15:
                    R.info("I_NORMALS_MIXED", w, f"{ratio:.0%} of sampled triangles disagree between normals and winding (mixed; may be hard edges or a partly flipped mesh).")


# --------------------------------------------------------------------------- skins
def check_skins(doc, R):
    g = doc.gltf
    nodes = g.get("nodes", [])
    pm = parent_map(doc)
    for si, s in enumerate(g.get("skins", [])):
        w = f"skins[{si}] '{s.get('name', '')}'"
        joints = s.get("joints", [])
        if not joints:
            R.error("E_SKIN_NO_JOINTS", w, "skin has no joints.")
            continue
        bad = [j for j in joints if not 0 <= j < len(nodes)]
        if bad:
            R.error("E_SKIN_JOINT_REF", w, f"joint node(s) {bad[:5]} do not exist.")
            continue
        if len(set(joints)) != len(joints):
            R.error("E_SKIN_JOINT_DUP", w, "the same node appears twice in joints.")
        if "inverseBindMatrices" in s:
            ia = s["inverseBindMatrices"]
            if 0 <= ia < len(g.get("accessors", [])):
                if g["accessors"][ia].get("count") != len(joints) or g["accessors"][ia].get("type") != "MAT4":
                    R.error("E_SKIN_IBM_COUNT", w, f"inverseBindMatrices has {g['accessors'][ia].get('count')} entries for {len(joints)} joints (must be MAT4, one per joint).")
            else:
                R.error("E_REF_ACCESSOR", w, "inverseBindMatrices accessor does not exist.")

        def top(i):
            seen = set()
            while i in pm and pm[i] and i not in seen:
                seen.add(i)
                i = pm[i][0]
            return i

        tops = {}
        for j in joints:
            tops.setdefault(top(j), []).append(j)
        if len(tops) > 1:
            main = max(tops, key=lambda t: len(tops[t]))
            orphans = [nm(g, j) for t, js in tops.items() if t != main for j in js]
            R.error("E_SKIN_NO_COMMON_ROOT", w, f"joints are split across {len(tops)} separate hierarchies; disconnected (orphan) bones: {orphans[:10]}. All joints must share one root.",
                    fix="re-parent the orphan bones under the skeleton root (Blender or glb_build_rig.py)")
        if "skeleton" in s:
            sk = s["skeleton"]
            for j in joints:
                cur, ok, seen = j, False, set()
                while True:
                    if cur == sk:
                        ok = True
                        break
                    if cur in seen or cur not in pm or not pm[cur]:
                        break
                    seen.add(cur)
                    cur = pm[cur][0]
                if not ok:
                    R.warn("W_SKIN_SKELETON", w, f"skin.skeleton '{nm(g, sk)}' is not an ancestor of joint '{nm(g, j)}'.")
                    break
        names = [nm(g, j) for j in joints]
        if len(set(names)) != len(names):
            R.warn("W_DUP_BONE_NAMES", w, "duplicate bone names; name-based retargeting and animation binding will be ambiguous.")
        # rest/bind consistency (info)
        if "inverseBindMatrices" in s and 0 <= s["inverseBindMatrices"] < len(g.get("accessors", [])):
            try:
                ibm = read_accessor(doc, s["inverseBindMatrices"])
                W = world_matrices(doc)
                worst = 0.0
                for k, j in enumerate(joints):
                    prod = mat_mul(W[j], list(ibm[k]))
                    ident = [1.0 if c == r else 0.0 for c in range(4) for r in range(4)]
                    worst = max(worst, max(abs(a - b) for a, b in zip(prod, ident)))
                if worst > 1e-3:
                    R.info("I_REST_NOT_BIND", w, f"node rest pose differs from the bind pose (max matrix delta {worst:.3f}). Normal if the rig is exported in a posed state, but it makes the model look deformed until an animation plays.")
            except GlbError:
                pass
        # which nodes use this skin
        users = [i for i, n in enumerate(nodes) if n.get("skin") == si]
        used = set()
        any_data = False
        for u in users:
            mesh_i = nodes[u].get("mesh")
            if mesh_i is None or not 0 <= mesh_i < len(g.get("meshes", [])):
                continue
            n = nodes[u]
            if any(k in n for k in ("translation", "rotation", "scale", "matrix")):
                R.info("I_SKINNED_NODE_TRANSFORM", f"nodes[{u}] '{nm(g, u)}'", "transform on a skinned mesh node is ignored by the spec; viewers differ. Prefer an identity transform.")
            for pi, p in enumerate(g["meshes"][mesh_i].get("primitives", [])):
                at = p.get("attributes", {})
                pw = f"meshes[{mesh_i}].primitives[{pi}]"
                if "JOINTS_0" not in at or "WEIGHTS_0" not in at:
                    R.error("E_SKIN_ATTRS_MISSING", pw, "node uses a skin but the primitive lacks JOINTS_0/WEIGHTS_0.")
                    continue
                if "JOINTS_1" in at:
                    R.info("I_MORE_THAN_4_INFLUENCES", pw, "uses 8 influences per vertex (JOINTS_1); heavier on mobile and not supported by every engine.")
                ja, wa = g["accessors"][at["JOINTS_0"]], g["accessors"][at["WEIGHTS_0"]]
                if "bufferView" not in ja or is_compressed_bv(g, ja["bufferView"]):
                    continue
                try:
                    J = read_accessor(doc, at["JOINTS_0"])
                    Wt = read_accessor(doc, at["WEIGHTS_0"])
                except GlbError as e:
                    R.error("E_MALFORMED", pw, str(e))
                    continue
                any_data = True
                nj = len(joints)
                oob = neg = unw = unn = 0
                worst = 0.0
                for jv, wv in zip(J, Wt):
                    tot = sum(wv)
                    if any(x < -1e-6 for x in wv):
                        neg += 1
                    if tot <= 1e-6:
                        unw += 1
                        continue
                    if abs(tot - 1.0) > 0.01:
                        unn += 1
                        worst = max(worst, abs(tot - 1.0))
                    for ji, wi in zip(jv, wv):
                        if wi > 1e-6:
                            if ji >= nj:
                                oob += 1
                            else:
                                used.add(ji)
                if oob:
                    R.error("E_SKIN_JOINT_INDEX", pw, f"{oob} influence(s) use a joint index >= {nj}.")
                if neg:
                    R.error("E_WEIGHTS_NEGATIVE", pw, f"{neg} vertices have negative weights.")
                if unw:
                    R.warn("W_VERTEX_UNWEIGHTED", pw, f"{unw} vertices have zero total weight; they collapse toward the origin when skinned.")
                if unn:
                    R.warn("W_WEIGHTS_NOT_NORMALIZED", pw, f"{unn} vertices have weights that do not sum to 1 (worst deviation {worst:.3f}); the mesh will shrink or stretch.", fix="glb_edit.py normalize-weights")
        if any_data:
            jset = set(range(len(joints)))
            child_of = {}
            for k, j in enumerate(joints):
                for c in nodes[j].get("children", []):
                    if c in joints:
                        child_of.setdefault(k, []).append(joints.index(c))

            def effective(k, seen=()):
                if k in used:
                    return True
                return any(effective(c) for c in child_of.get(k, []) if c not in seen)

            dead = [nm(g, joints[k]) for k in sorted(jset) if not effective(k)]
            if dead:
                R.info("I_BONE_NO_INFLUENCE", w, f"{len(dead)} bone(s) influence no vertex (nor do their children): {dead[:12]}. Fine for IK/end/control bones, wasteful otherwise.")


# --------------------------------------------------------------------------- animations
def check_animations(doc, R):
    g = doc.gltf
    nodes = g.get("nodes", [])
    pm = parent_map(doc)
    for ai, a in enumerate(g.get("animations", [])):
        w = f"animations[{ai}] '{a.get('name', '')}'"
        samplers = a.get("samplers", [])
        if not a.get("channels"):
            R.warn("W_ANIM_EMPTY", w, "animation has no channels.")
        seen = set()
        for ci, ch in enumerate(a.get("channels", [])):
            cw = f"{w}.channels[{ci}]"
            t = ch.get("target", {})
            path = t.get("path")
            if path not in ANIM_PATHS:
                if path == "pointer":
                    continue
                R.error("E_ANIM_PATH", cw, f"unknown path '{path}'.")
                continue
            ni = t.get("node")
            if ni is None or not 0 <= ni < len(nodes):
                R.error("E_ANIM_NODE", cw, f"target node {ni} does not exist.")
                continue
            if "matrix" in nodes[ni]:
                R.error("E_ANIM_TARGET_MATRIX", cw, f"node '{nm(g, ni)}' uses a matrix and cannot be animated; convert it to TRS.")
            key = (ni, path)
            if key in seen:
                R.error("E_ANIM_DUP_CHANNEL", cw, f"two channels animate {path} of '{nm(g, ni)}' in the same animation.")
            seen.add(key)
            si = ch.get("sampler")
            if si is None or not 0 <= si < len(samplers):
                R.error("E_ANIM_SAMPLER", cw, f"sampler {si} does not exist.")
                continue
            sm = samplers[si]
            interp = sm.get("interpolation", "LINEAR")
            try:
                times = read_accessor(doc, sm["input"])
                out = read_accessor(doc, sm["output"])
            except (GlbError, KeyError) as e:
                R.error("E_ANIM_DATA", cw, f"cannot read sampler data: {e}")
                continue
            n = len(times)
            if n == 0:
                R.error("E_ANIM_EMPTY_SAMPLER", cw, "sampler has no keyframes.")
                continue
            if g["accessors"][sm["input"]].get("type") != "SCALAR":
                R.error("E_ANIM_INPUT_TYPE", cw, "sampler input must be SCALAR.")
                continue
            minmax_check(doc, R, sm["input"], cw, True)
            if times[0] < 0:
                R.error("E_ANIM_TIME_NEGATIVE", cw, f"first keyframe time is {times[0]} (must be >= 0).")
            if any(b <= a_ for a_, b in zip(times, times[1:])):
                R.error("E_ANIM_TIME_ORDER", cw, "keyframe times are not strictly increasing.")
            if any(not math.isfinite(x) for x in times):
                R.error("E_ANIM_NAN", cw, "keyframe times contain NaN/inf.")
            mult = 3 if interp == "CUBICSPLINE" else 1
            if path == "weights":
                mesh_i = nodes[ni].get("mesh")
                nt = None
                if mesh_i is not None and 0 <= mesh_i < len(g.get("meshes", [])):
                    pr = g["meshes"][mesh_i].get("primitives", [])
                    nt = len(pr[0].get("targets", [])) if pr else 0
                if nt is None:
                    R.error("E_ANIM_WEIGHTS_TARGET", cw, f"weights animation targets '{nm(g, ni)}' which has no mesh.")
                elif nt == 0:
                    R.error("E_ANIM_WEIGHTS_TARGET", cw, f"weights animation targets a mesh with no morph targets.")
                elif len(out) != n * nt * mult:
                    R.error("E_ANIM_COUNT", cw, f"weights output has {len(out)} values; expected {n} keys x {nt} targets x {mult} = {n * nt * mult}.")
                vals = out
            else:
                typ, comps = EXPECT[path]
                if g["accessors"][sm["output"]].get("type") != typ:
                    R.error("E_ANIM_OUTPUT_TYPE", cw, f"{path} output must be {typ}.")
                    continue
                if len(out) != n * mult:
                    R.error("E_ANIM_COUNT", cw, f"{path} output has {len(out)} values for {n} keyframes ({interp}); expected {n * mult}.")
                vals = [c for v in out for c in v]
                if path == "rotation" and len(out) == n * mult:
                    for k, q in enumerate(out):
                        if mult == 3 and k % 3 != 1:
                            continue
                        L = math.sqrt(sum(c * c for c in q))
                        if abs(L - 1.0) > 1e-3:
                            R.warn("W_ANIM_QUAT_NOT_UNIT", cw, f"rotation keyframe {k // mult} is not a unit quaternion (length {L:.4f}); viewers may distort the pose.", fix="glb_edit.py normalize-quats")
                            break
            if any(not math.isfinite(c) for c in vals):
                R.error("E_ANIM_NAN", cw, "output contains NaN/inf.")
        # duplicate names among animated targets
        targets = {c.get("target", {}).get("node") for c in a.get("channels", [])}
        counts = {}
        for t in targets:
            if t is not None and 0 <= t < len(nodes):
                counts.setdefault(nm(g, t), []).append(t)
        dup = [k for k, v in counts.items() if len(v) > 1]
        if dup:
            R.warn("W_ANIM_TARGET_DUP_NAMES", w, f"animated nodes share names {dup[:5]}; name-based binding (three.js) may drive the wrong node.")
    names = {}
    for i, n in enumerate(nodes):
        if n.get("name"):
            names.setdefault(n["name"], []).append(i)
    dups = {k: v for k, v in names.items() if len(v) > 1}
    if dups and g.get("animations"):
        R.info("I_DUP_NODE_NAMES", "nodes", f"{len(dups)} duplicated node name(s), e.g. {list(dups)[:5]}.")
    if not g.get("animations") and g.get("skins"):
        R.info("I_SKIN_NO_ANIMATION", "animations", "model has a skeleton but no animation clips.")


# --------------------------------------------------------------------------- game asset validation
def check_game_assets(doc, R):
    """Game-specific validation: collision meshes, LODs, physics metadata, textures."""
    g = doc.gltf
    nodes = g.get("nodes", [])
    meshes = g.get("meshes", [])
    accessors = g.get("accessors", [])
    bufferViews = g.get("bufferViews", [])

    # 1. Collision metadata (custom extension or EXT_physics_collider)
    for mi, mesh in enumerate(meshes):
        mesh_name = mesh.get("name", f"mesh_{mi}")
        has_collider = False
        for pi, prim in enumerate(mesh.get("primitives", [])):
            exts = prim.get("extensions", {})
            # Check for physics collider extension (custom or KHR_physics_*)
            if "EXT_physics_collider" in exts or "KHR_physics_collider" in exts:
                has_collider = True
                collider = exts.get("EXT_physics_collider") or exts.get("KHR_physics_collider")
                shape = collider.get("shape")
                valid_shapes = {"sphere", "box", "capsule", "cylinder", "convex", "trimesh", "heightfield"}
                if shape not in valid_shapes:
                    R.error("E_GAME_INVALID_COLLIDER_SHAPE", f"meshes[{mi}].primitives", f"collider shape '{shape}' is not valid; must be one of {valid_shapes}.")
                # Validate dimensions
                if shape in ("sphere",):
                    if collider.get("radius", 0) <= 0:
                        R.error("E_GAME_INVALID_COLLIDER_SIZE", f"meshes[{mi}].primitives", "sphere radius must be > 0")
                elif shape in ("box",):
                    if any(v <= 0 for v in collider.get("halfExtents", [0,0,0])):
                        R.error("E_GAME_INVALID_COLLIDER_SIZE", f"meshes[{mi}].primitives", "box halfExtents must be > 0")
                elif shape in ("capsule", "cylinder"):
                    if collider.get("radius", 0) <= 0 or collider.get("height", 0) <= 0:
                        R.error("E_GAME_INVALID_COLLIDER_SIZE", f"meshes[{mi}].primitives", f"{shape} radius/height must be > 0")
                elif shape in ("convex", "trimesh"):
                    # No specific validation needed here
                    pass
                else:
                    R.warn("W_GAME_UNKNOWN_COLLIDER_SHAPE", f"meshes[{mi}].primitives", f"collider shape '{shape}' is not a standard game shape.")

    # 2. LOD validation (at least 3 LODs for hero objects)
    # Check if mesh has LODs (via extensions or naming convention)
    for mi, mesh in enumerate(meshes):
        mesh_name = mesh.get("name", f"mesh_{mi}")
        # Check for LODs via KHR_lod or custom extensions
        lod_count = 1
        if "extensions" in mesh:
            if "KHR_lod" in mesh["extensions"]:
                lod_count = len(mesh["extensions"]["KHR_lod"].get("levels", []))
            elif "KHR_lod" in mesh:
                lod_count = len(mesh["KHR_lod"].get("levels", []))
        if "LOD0" in mesh.get("name", "").upper() or "LOD0" in str(mesh.get("extras", {})).upper():
            # Heuristic: count LODs by naming convention
            pass
        
        # For now, warn if no LOD structure detected for complex meshes (>1000 tris)
        for pi, prim in enumerate(mesh.get("primitives", [])):
            if "indices" in prim:
                idx_acc = prim["indices"]
                if 0 <= idx_acc < len(accessors):
                    acc = accessors[idx_acc]
                    if "count" in acc and acc["count"] > 1000:
                        # Heuristic: check if mesh name suggests LOD0
                        if not any(x in mesh_name.upper() for x in ["LOD0", "LOD_0", "HI", "HIGH"]):
                            R.info("I_GAME_LOD_SUGGESTED", f"meshes[{mi}]", f"mesh has {accessors[prim['indices']].get('count', 0)} triangles; consider adding LODs (LOD0, LOD1, LOD2).")

    # 3. Texture validation - KTX2/BasisU preferred
    images = g.get("images", [])
    for ii, img in enumerate(images):
        uri = img.get("uri", "")
        mime = img.get("mimeType", "")
        if uri and not any(uri.lower().endswith(ext) for ext in (".ktx2", ".ktx", ".basis")):
            if not any(uri.lower().endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".webp")):
                R.warn("W_GAME_TEXTURE_FORMAT", f"images[{ii}]", f"texture uses non-standard format; consider KTX2/BasisU for GPU efficiency.")
            if not uri.lower().endswith((".ktx2", ".ktx", ".basis")):
                R.warn("W_GAME_TEXTURE_NOT_KTX2", f"images[{ii}]", "texture is not KTX2/BasisU; GPU upload will be slower and memory usage higher.")

    # 4. ORM packed texture check
    for mi, mesh in enumerate(meshes):
        for pi, prim in enumerate(mesh.get("primitives", [])):
            mat_idx = prim.get("material")
            if mat_idx is not None and 0 <= mat_idx < len(g.get("materials", [])):
                mat = g["materials"][mat_idx]
                # Check if ORM is packed (R=Occlusion, G=Roughness, B=Metallic)
                pbr = mat.get("pbrMetallicRoughness", {})
                if "occlusionTexture" in pbr and "roughnessTexture" in pbr and "metallicTexture" in pbr:
                    ot = pbr["occlusionTexture"]
                    rt = pbr["roughnessTexture"]
                    mt = pbr["metallicTexture"]
                    if ot.get("index") == rt.get("index") == mt.get("index"):
                        # Check if channels are packed
                        if ot.get("texCoord") == rt.get("texCoord") == mt.get("texCoord"):
                            # Likely ORM packed - good
                            pass
                        else:
                            R.info("I_GAME_ORM_PACKED", f"materials[{mi}]", "occlusion/roughness/metallic appear to use separate textures; consider packing into single ORM texture.")

    # 5. Physics metadata validation
    # Check for physics extensions (custom or KHR_physics_*)
    for mi, mesh in enumerate(meshes):
        for pi, prim in enumerate(mesh.get("primitives", [])):
            exts = prim.get("extensions", {})
            if "EXT_physics_rigid_body" in exts or "KHR_physics_rigid_body" in exts:
                rb = exts.get("EXT_physics_rigid_body") or exts.get("KHR_physics_rigid_body")
                mass = rb.get("mass", 0)
                if mass <= 0:
                    R.warn("W_GAME_PHYSICS_MASS", f"meshes[{mi}].primitives[{pi}]", "rigid body mass should be > 0 for dynamic bodies")
                body_type = rb.get("bodyType", "dynamic")
                if body_type not in ("dynamic", "kinematic", "static"):
                    R.warn("W_GAME_PHYSICS_BODYTYPE", f"meshes[{mi}].primitives[{pi}]", f"unknown bodyType '{rb.get('bodyType')}'")

# 2. Texture validation - KTX2/BasisU preferred
# (already covered in check_game_assets)


def run(path, game_mode=False):
    doc = load(path)
    R = Report()
    for n in doc.notes:
        R.info("I_NOTE", "file", n)
    steps = [check_references, check_bounds, check_geometry, check_skins, check_animations]
    if game_mode:
        steps.append(check_game_assets)
    for step in steps:
        try:
            step(doc, R)
        except GlbError as e:
            R.error("E_MALFORMED", step.__name__, str(e))
        except (KeyError, IndexError, TypeError, ValueError) as e:
            R.error("E_MALFORMED", step.__name__, f"structure is too broken to check further ({type(e).__name__}: {e}). Fix the reported reference errors first.")
    return doc, R


def main():
    ap = argparse.ArgumentParser(description="Validate a .glb/.gltf (structure, rigging, animation, game assets).")
    ap.add_argument("file")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--strict", action="store_true", help="exit 1 on warnings too")
    ap.add_argument("--game", action="store_true", help="enable game asset validation (collision, LODs, textures, physics)")
    ap.add_argument("--max-per-code", type=int, default=5)
    a = ap.parse_args()
    try:
        doc, R = run(a.file, game_mode=a.game)
    except GlbError as e:
        die(str(e))
    items = R.items
    counts = {"ERROR": 0, "WARN": 0, "INFO": 0}
    for i in items:
        counts[i["severity"]] += 1
    if a.json:
        print(json.dumps({"file": a.file, "counts": counts, "issues": items}, indent=2))
    else:
        shown = {}
        for sev in ("ERROR", "WARN", "INFO"):
            for it in items:
                if it["severity"] != sev:
                    continue
                shown[it["code"]] = shown.get(it["code"], 0) + 1
                if shown[it["code"]] <= a.max_per_code:
                    print(f"[{sev}] {it['code']} @ {it['where']}: {it['message']}" + (f"\n        fix: {it['fix']}" if it["fix"] else ""))
        for code, n in shown.items():
            if n > a.max_per_code:
                print(f"  ... {n - a.max_per_code} more {code}")
        print(f"\nSummary: {counts['ERROR']} error(s), {counts['WARN']} warning(s), {counts['INFO']} info. "
              + ("VALID (by this checker)." if counts["ERROR"] == 0 else "INVALID."))
    sys.exit(1 if counts["ERROR"] or (a.strict and counts["WARN"]) else 0)


if __name__ == "__main__":
    main()
