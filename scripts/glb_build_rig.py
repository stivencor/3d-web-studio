#!/usr/bin/env python3
"""glb_build_rig.py - build a rigged, animated GLB from a small JSON spec (route B1).

Good for mechanical objects, props, simple creatures and stylized characters:
primitive shapes (box, cylinder/cone, sphere) attached to a joint hierarchy, optional
smooth skinning along a chain of joints, morph targets, and procedural animation
(oscillate, spin, keyframes) sampled into real glTF keyframes.

Usage
  python3 glb_build_rig.py spec.json -o out.glb
  python3 glb_build_rig.py --list-examples
  python3 glb_build_rig.py --example robot-arm > spec.json
  python3 glb_build_rig.py spec.json --check          # validate the spec only

Spec (JSON) - see ../references/animation.md for the full field list:
  mode: "skin" (one skinned mesh + real bones) or "nodes" (each part is a mesh on a node)
  joints: [{name, parent|null, translation, rotation_deg?}]
  parts:  [{name, joint, shape, ..., offset?, rotation_deg?, scale?, color?, metallic?, roughness?,
            bind?: {joints:[...], axis:"y", range:[a,b]}, morphs?: [{name, scale?|translate?}]}]
  animations: [{name, duration, fps?, loop?, tracks:[...]}]
Python standard library only.
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _glb import (Doc, GlbError, add_accessor, die, mat_apply, mat_inverse, quat_from_axis_angle,  # noqa: E402
                  quat_from_euler_deg, quat_mul, quat_normalize, quat_rotate, save, world_matrices)

EXAMPLES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "examples")
TWO_PI = 2 * math.pi


# --------------------------------------------------------------------------- geometry
def gen_box(p):
    sx, sy, sz = [v / 2 for v in p.get("size", [1, 1, 1])]
    faces = [
        ((1, 0, 0), [(1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1)]),
        ((-1, 0, 0), [(-1, -1, -1), (-1, -1, 1), (-1, 1, 1), (-1, 1, -1)]),
        ((0, 1, 0), [(-1, 1, -1), (-1, 1, 1), (1, 1, 1), (1, 1, -1)]),
        ((0, -1, 0), [(-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1)]),
        ((0, 0, 1), [(-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]),
        ((0, 0, -1), [(-1, -1, -1), (-1, 1, -1), (1, 1, -1), (1, -1, -1)]),
    ]
    pos, nrm, idx = [], [], []
    for n, corners in faces:
        base = len(pos)
        for c in corners:
            pos.append((c[0] * sx, c[1] * sy, c[2] * sz))
            nrm.append(n)
        idx += [base, base + 1, base + 2, base, base + 2, base + 3]
    return pos, nrm, idx


def gen_cylinder(p):
    rt = p.get("radius_top", p.get("radius", 0.5))
    rb = p.get("radius_bottom", p.get("radius", 0.5))
    h = p.get("height", 1.0)
    seg = max(3, int(p.get("segments", 24)))
    hs = max(1, int(p.get("height_segments", 1)))
    pos, nrm, idx = [], [], []
    slope = (rb - rt) / h if h else 0.0
    for i in range(hs + 1):
        f = i / hs
        y = -h / 2 + h * f
        r = rb + (rt - rb) * f
        for j in range(seg + 1):
            a = TWO_PI * j / seg
            pos.append((r * math.cos(a), y, r * math.sin(a)))
            n = (math.cos(a), slope, math.sin(a))
            L = math.sqrt(sum(c * c for c in n))
            nrm.append(tuple(c / L for c in n))
    for i in range(hs):
        for j in range(seg):
            a = i * (seg + 1) + j
            b, c = a + 1, a + seg + 1
            d = c + 1
            idx += [a, c, b, b, c, d]
    for top, r, y, ny in ((True, rt, h / 2, 1.0), (False, rb, -h / 2, -1.0)):
        if r <= 1e-9 or p.get("caps", True) is False:
            continue
        c0 = len(pos)
        pos.append((0.0, y, 0.0))
        nrm.append((0.0, ny, 0.0))
        for j in range(seg + 1):
            a = TWO_PI * j / seg
            pos.append((r * math.cos(a), y, r * math.sin(a)))
            nrm.append((0.0, ny, 0.0))
        for j in range(seg):
            r0, r1 = c0 + 1 + j, c0 + 2 + j
            idx += [c0, r1, r0] if top else [c0, r0, r1]
    return pos, nrm, idx


def gen_sphere(p):
    r = p.get("radius", 0.5)
    seg = max(3, int(p.get("segments", 24)))
    rings = max(2, int(p.get("rings", max(2, seg // 2))))
    pos, nrm, idx = [], [], []
    for i in range(rings + 1):
        ph = math.pi * i / rings
        for j in range(seg + 1):
            th = TWO_PI * j / seg
            n = (math.sin(ph) * math.cos(th), math.cos(ph), math.sin(ph) * math.sin(th))
            nrm.append(n)
            pos.append((r * n[0], r * n[1], r * n[2]))
    for i in range(rings):
        for j in range(seg):
            a = i * (seg + 1) + j
            b, c = a + 1, a + seg + 1
            d = c + 1
            idx += [a, b, c, b, d, c]
    return pos, nrm, idx


SHAPES = {"box": gen_box, "cylinder": gen_cylinder, "cone": lambda p: gen_cylinder({**p, "radius_top": 0.0, "radius_bottom": p.get("radius", 0.5)}),
          "sphere": gen_sphere}


def part_geometry(part):
    """Vertices in the part's joint-local space (shape -> scale -> rotate -> offset)."""
    shape = part.get("shape")
    if shape not in SHAPES:
        raise GlbError(f"part '{part.get('name')}': unknown shape '{shape}'. Use one of {sorted(SHAPES)}.")
    pos, nrm, idx = SHAPES[shape](part)
    q = quat_from_euler_deg(*part.get("rotation_deg", [0, 0, 0]))
    if shape in ("cylinder", "cone"):
        axis = part.get("axis", "y")
        if axis == "x":
            q = quat_mul(q, quat_from_axis_angle((0, 0, 1), -math.pi / 2))
        elif axis == "z":
            q = quat_mul(q, quat_from_axis_angle((1, 0, 0), math.pi / 2))
        elif axis != "y":
            raise GlbError(f"part '{part.get('name')}': axis must be x, y or z")
    sc = part.get("scale", [1, 1, 1])
    if isinstance(sc, (int, float)):
        sc = [sc] * 3
    off = part.get("offset", [0, 0, 0])
    P = [tuple(a + b for a, b in zip(quat_rotate(q, (x * sc[0], y * sc[1], z * sc[2])), off)) for x, y, z in pos]
    N = []
    for x, y, z in nrm:
        v = quat_rotate(q, (x / (sc[0] or 1), y / (sc[1] or 1), z / (sc[2] or 1)))
        L = math.sqrt(sum(c * c for c in v)) or 1.0
        N.append(tuple(c / L for c in v))
    # drop zero-area triangles (sphere poles, cone tip) so the output has no degenerate faces
    keep = []
    for t in range(0, len(idx), 3):
        a, b, c = P[idx[t]], P[idx[t + 1]], P[idx[t + 2]]
        u = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        v = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
        cr = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        if cr[0] ** 2 + cr[1] ** 2 + cr[2] ** 2 > 1e-18:
            keep += idx[t:t + 3]
    return P, N, keep


# --------------------------------------------------------------------------- helpers
def srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def parse_color(c):
    if c is None:
        return [0.8, 0.8, 0.8, 1.0]
    if isinstance(c, str):
        h = c.lstrip("#")
        if len(h) not in (6, 8):
            raise GlbError(f"bad color '{c}', use #rrggbb")
        v = [int(h[i:i + 2], 16) / 255 for i in range(0, len(h), 2)]
        rgb = [srgb_to_linear(x) for x in v[:3]]
        return rgb + [v[3] if len(v) == 4 else 1.0]
    c = list(c)
    return c + [1.0] if len(c) == 3 else c  # arrays are taken as linear RGB(A)


def vec_dir(m, v):
    """Transform a direction (ignores translation)."""
    return (m[0] * v[0] + m[4] * v[1] + m[8] * v[2], m[1] * v[0] + m[5] * v[1] + m[9] * v[2],
            m[2] * v[0] + m[6] * v[1] + m[10] * v[2])


def axis_index(a):
    if a not in ("x", "y", "z"):
        raise GlbError(f"axis must be 'x', 'y' or 'z', got {a!r}")
    return "xyz".index(a)


# --------------------------------------------------------------------------- build
def build(spec):
    mode = spec.get("mode", "skin")
    if mode not in ("skin", "nodes"):
        raise GlbError("mode must be 'skin' or 'nodes'")
    joints = spec.get("joints") or []
    parts = spec.get("parts") or []
    if not joints:
        raise GlbError("spec needs at least one joint")
    names = [j.get("name") for j in joints]
    if any(not n for n in names) or len(set(names)) != len(names):
        raise GlbError("every joint needs a unique name")
    jidx = {n: i for i, n in enumerate(names)}

    g = {"asset": {"version": "2.0", "generator": "3d-web-studio glb_build_rig.py"},
         "scene": 0, "scenes": [{"nodes": []}], "nodes": []}
    doc = Doc(g)
    nodes = g["nodes"]
    rest_q = {}
    for i, j in enumerate(joints):
        n = {"name": j["name"]}
        if j.get("translation") and any(j["translation"]):
            n["translation"] = [float(v) for v in j["translation"]]
        if j.get("rotation_deg") and any(j["rotation_deg"]):
            q = quat_from_euler_deg(*j["rotation_deg"])
            n["rotation"] = [float(v) for v in q]
        rest_q[i] = tuple(n.get("rotation", (0.0, 0.0, 0.0, 1.0)))
        nodes.append(n)
    roots = []
    for i, j in enumerate(joints):
        par = j.get("parent")
        if par is None:
            roots.append(i)
        else:
            if par not in jidx:
                raise GlbError(f"joint '{j['name']}' has unknown parent '{par}'")
            nodes[jidx[par]].setdefault("children", []).append(i)
    if not roots:
        raise GlbError("joint hierarchy has no root (parent: null) - probably a cycle")
    for i in range(len(joints)):  # cycle check: walk up from every joint
        seen, cur = set(), i
        while joints[cur].get("parent") is not None:
            if cur in seen:
                raise GlbError(f"joint hierarchy contains a cycle through '{joints[cur]['name']}'")
            seen.add(cur)
            cur = jidx[joints[cur]["parent"]]
    W = world_matrices(doc)
    if mode == "skin" and len(roots) != 1:
        raise GlbError("skin mode needs exactly one root joint (parent: null); add a 'root' joint above the others")
    g["scenes"][0]["nodes"] = list(roots)

    materials, mat_key = [], {}

    def material_index(part):
        col = parse_color(part.get("color"))
        key = (tuple(round(c, 5) for c in col), part.get("metallic", 0.0), part.get("roughness", 0.6),
               tuple(part.get("emissive", [0, 0, 0])), part.get("material"))
        if key not in mat_key:
            m = {"name": part.get("material") or f"mat_{len(materials)}",
                 "pbrMetallicRoughness": {"baseColorFactor": col, "metallicFactor": float(key[1]), "roughnessFactor": float(key[2])}}
            if any(key[3]):
                m["emissiveFactor"] = list(key[3])
            if col[3] < 1.0:
                m["alphaMode"] = "BLEND"
            materials.append(m)
            mat_key[key] = len(materials) - 1
        return mat_key[key]

    # ---- evaluate parts
    P = []  # processed parts
    for part in parts:
        pname = part.get("name")
        if not pname:
            raise GlbError("every part needs a name")
        bind = part.get("bind")
        jn = part.get("joint") or (bind["joints"][0] if bind else None)
        if jn not in jidx:
            raise GlbError(f"part '{pname}' references unknown joint '{jn}'")
        pos, nrm, idx = part_geometry(part)
        morphs = []
        for m in part.get("morphs", []):
            if "scale" in m:
                s = m["scale"]
                s = [s] * 3 if isinstance(s, (int, float)) else s
                c = part.get("offset", [0, 0, 0])
                d = [((p[0] - c[0]) * (s[0] - 1), (p[1] - c[1]) * (s[1] - 1), (p[2] - c[2]) * (s[2] - 1)) for p in pos]
            elif "translate" in m:
                d = [tuple(m["translate"])] * len(pos)
            else:
                raise GlbError(f"morph '{m.get('name')}' in part '{pname}' needs 'scale' or 'translate'")
            morphs.append((m["name"], d))
        P.append({"part": part, "joint": jidx[jn], "pos": pos, "nrm": nrm, "idx": idx, "morphs": morphs,
                  "mat": material_index(part)})

    meshes, skins, tri_total = [], [], 0
    mesh_node_for_part = {}
    morph_index = {}  # (part, morph) -> (node, index in that node's weights)
    node_weights_len = {}

    if mode == "nodes":
        for e in P:
            part = e["part"]
            prim = {"attributes": {"POSITION": add_accessor(doc, e["pos"], 5126, "VEC3", 34962, minmax=True),
                                   "NORMAL": add_accessor(doc, e["nrm"], 5126, "VEC3", 34962)},
                    "indices": add_accessor(doc, e["idx"], 5125 if len(e["pos"]) > 65535 else 5123, "SCALAR", 34963),
                    "material": e["mat"], "mode": 4}
            if e["morphs"]:
                prim["targets"] = [{"POSITION": add_accessor(doc, d, 5126, "VEC3", 34962, minmax=True)} for _, d in e["morphs"]]
            mesh = {"name": part["name"], "primitives": [prim]}
            if e["morphs"]:
                mesh["weights"] = [0.0] * len(e["morphs"])
                mesh["extras"] = {"targetNames": [m for m, _ in e["morphs"]]}
            meshes.append(mesh)
            nodes.append({"name": part["name"], "mesh": len(meshes) - 1})
            ni = len(nodes) - 1
            nodes[e["joint"]].setdefault("children", []).append(ni)
            mesh_node_for_part[part["name"]] = ni
            for k, (mn, _) in enumerate(e["morphs"]):
                morph_index[(part["name"], mn)] = (ni, k)
            node_weights_len[ni] = len(e["morphs"])
            tri_total += len(e["idx"]) // 3
    else:
        all_morphs = [(e["part"]["name"], mn) for e in P for mn, _ in e["morphs"]]
        groups = {}
        for e in P:
            groups.setdefault(e["mat"], []).append(e)
        jtype = 5121 if len(joints) <= 255 else 5123
        prims = []
        for mat, es in groups.items():
            gp, gn, gj, gw, gi = [], [], [], [], []
            gm = [[] for _ in all_morphs]
            for e in es:
                part = e["part"]
                Wj = W[e["joint"]]
                base = len(gp)
                wp = [mat_apply(Wj, p) for p in e["pos"]]
                gp += wp
                gn += [vec_dir(Wj, n) for n in e["nrm"]]
                gi += [base + i for i in e["idx"]]
                bind = part.get("bind")
                if bind:
                    chain = [jidx[x] for x in bind["joints"]]
                    ax = axis_index(bind.get("axis", "y"))
                    lo, hi = bind["range"]
                    for p in wp:
                        s = 0.0 if hi == lo else max(0.0, min(1.0, (p[ax] - lo) / (hi - lo)))
                        if len(chain) == 1:
                            gj.append((chain[0], 0, 0, 0)); gw.append((1.0, 0.0, 0.0, 0.0))
                            continue
                        k = s * (len(chain) - 1)
                        i0 = min(int(k), len(chain) - 2)
                        f = k - i0
                        gj.append((chain[i0], chain[i0 + 1], 0, 0))
                        gw.append((1.0 - f, f, 0.0, 0.0))
                else:
                    gj += [(e["joint"], 0, 0, 0)] * len(wp)
                    gw += [(1.0, 0.0, 0.0, 0.0)] * len(wp)
                own = {mn: d for mn, d in e["morphs"]}
                for mi, (pn, mn) in enumerate(all_morphs):
                    if pn == part["name"]:
                        gm[mi] += [vec_dir(Wj, v) for v in own[mn]]
                    else:
                        gm[mi] += [(0.0, 0.0, 0.0)] * len(wp)
            prim = {"attributes": {"POSITION": add_accessor(doc, gp, 5126, "VEC3", 34962, minmax=True),
                                   "NORMAL": add_accessor(doc, gn, 5126, "VEC3", 34962),
                                   "JOINTS_0": add_accessor(doc, gj, jtype, "VEC4", 34962),
                                   "WEIGHTS_0": add_accessor(doc, gw, 5126, "VEC4", 34962)},
                    "indices": add_accessor(doc, gi, 5125 if len(gp) > 65535 else 5123, "SCALAR", 34963),
                    "material": mat, "mode": 4}
            if all_morphs:
                prim["targets"] = [{"POSITION": add_accessor(doc, d, 5126, "VEC3", 34962, minmax=True)} for d in gm]
            prims.append(prim)
            tri_total += len(gi) // 3
        mesh = {"name": spec.get("name", "model") + "_mesh", "primitives": prims}
        if all_morphs:
            mesh["weights"] = [0.0] * len(all_morphs)
            mesh["extras"] = {"targetNames": [f"{p}/{m}" for p, m in all_morphs]}
        meshes.append(mesh)
        ibms = [mat_inverse(W[i]) for i in range(len(joints))]
        flat = [tuple(m) for m in ibms]
        skin = {"name": spec.get("name", "model") + "_skin", "joints": list(range(len(joints))),
                "skeleton": roots[0], "inverseBindMatrices": add_accessor(doc, flat, 5126, "MAT4")}
        skins.append(skin)
        nodes.append({"name": mesh["name"], "mesh": 0, "skin": 0})
        g["scenes"][0]["nodes"].append(len(nodes) - 1)
        ni = len(nodes) - 1
        for k, (pn, mn) in enumerate(all_morphs):
            morph_index[(pn, mn)] = (ni, k)
        node_weights_len[ni] = len(all_morphs)

    if materials:
        g["materials"] = materials
    g["meshes"] = meshes
    if skins:
        g["skins"] = skins

    # ---- animations
    anims = []
    for a in spec.get("animations", []):
        anims.append(build_animation(doc, a, jidx, rest_q, nodes, morph_index, node_weights_len))
    if anims:
        g["animations"] = anims
    return doc, {"mode": mode, "joints": len(joints), "parts": len(parts), "triangles": tri_total,
                 "materials": len(materials), "animations": [a["name"] for a in anims]}


def _wave(t, duration, cycles, phase_deg):
    return math.sin(TWO_PI * cycles * t / duration + math.radians(phase_deg))


def _lerp_series(times, values, t):
    if t <= times[0]:
        return values[0]
    if t >= times[-1]:
        return values[-1]
    for i in range(len(times) - 1):
        if times[i] <= t <= times[i + 1]:
            f = (t - times[i]) / (times[i + 1] - times[i])
            a, b = values[i], values[i + 1]
            if isinstance(a, (tuple, list)):
                return tuple(x + f * (y - x) for x, y in zip(a, b))
            return a + f * (b - a)
    return values[-1]


def build_animation(doc, a, jidx, rest_q, nodes, morph_index, node_weights_len):
    name = a.get("name") or "clip"
    dur = float(a.get("duration", 2.0))
    if dur <= 0:
        raise GlbError(f"animation '{name}': duration must be > 0")
    fps = float(a.get("fps", 30))
    tracks = a.get("tracks", [])
    if not tracks:
        raise GlbError(f"animation '{name}' has no tracks")
    n = max(2, int(round(dur * fps)))
    for tr in tracks:  # make sure rotation steps stay below ~170 degrees so slerp never takes the long way round
        if tr.get("path") == "rotation":
            if tr.get("type") == "spin":
                ang = abs(tr.get("turns", 1)) * 360.0
            elif tr.get("type") == "oscillate":
                ang = abs(tr.get("amplitude_deg", 30)) * 4 * max(1, abs(tr.get("cycles", 1)))
            else:
                ang = 0
            n = max(n, int(math.ceil(ang / 150.0)) + 1)
    times = [dur * i / n for i in range(n + 1)]
    input_acc = add_accessor(doc, times, 5126, "SCALAR", minmax=True)
    samplers, channels = [], []
    used = set()
    weights_by_node = {}

    def add_channel(node_i, path, out_vals, type_, inp=input_acc):
        key = (node_i, path)
        if key in used:
            raise GlbError(f"animation '{name}': two tracks drive {path} of '{nodes[node_i]['name']}'. Merge them into one track (type keyframes) - glTF allows one channel per node+path.")
        used.add(key)
        out = add_accessor(doc, out_vals, 5126, type_)
        samplers.append({"input": inp, "output": out, "interpolation": "LINEAR"})
        channels.append({"sampler": len(samplers) - 1, "target": {"node": node_i, "path": path}})

    for tr in tracks:
        typ = tr.get("type", "oscillate")
        path = tr.get("path")
        if "morph" in tr:
            key = (tr.get("part"), tr["morph"])
            if key not in morph_index:
                raise GlbError(f"animation '{name}': unknown morph {key[0]}/{key[1]}")
            ni, k = morph_index[key]
            if typ == "oscillate":
                vals = [max(0.0, min(1.0, tr.get("offset", 0.5) + tr.get("amplitude", 0.5) * _wave(t, dur, tr.get("cycles", 1), tr.get("phase_deg", 0)))) for t in times]
            elif typ == "keyframes":
                vals = [_lerp_series(tr["times"], tr["values"], t) for t in times]
            else:
                raise GlbError(f"morph track type must be oscillate or keyframes, got {typ}")
            weights_by_node.setdefault(ni, {})[k] = vals
            continue
        jn = tr.get("joint")
        if jn not in jidx:
            raise GlbError(f"animation '{name}': track references unknown joint '{jn}'")
        ji = jidx[jn]
        if path == "rotation":
            q0 = rest_q[ji]
            ts, qs = times, []
            if typ == "oscillate":
                ax, amp = tr.get("axis", [0, 0, 1]), math.radians(tr.get("amplitude_deg", 30))
                for t in times:
                    qs.append(quat_normalize(quat_mul(q0, quat_from_axis_angle(ax, amp * _wave(t, dur, tr.get("cycles", 1), tr.get("phase_deg", 0))))))
            elif typ == "spin":
                ax, turns = tr.get("axis", [0, 1, 0]), tr.get("turns", 1)
                for t in times:
                    qs.append(quat_normalize(quat_mul(q0, quat_from_axis_angle(ax, TWO_PI * turns * t / dur))))
            elif typ == "keyframes":
                ts = tr["times"]
                if "euler_deg" in tr:
                    qs = [quat_normalize(quat_mul(q0, quat_from_euler_deg(*e))) for e in tr["euler_deg"]]
                else:
                    qs = [quat_normalize(q) for q in tr["quaternions"]]
                if len(ts) != len(qs):
                    raise GlbError(f"animation '{name}': times and values differ in length")
            else:
                raise GlbError(f"unknown rotation track type '{typ}'")
            inp = input_acc if ts is times else add_accessor(doc, ts, 5126, "SCALAR", minmax=True)
            add_channel(ji, "rotation", [tuple(q) for q in qs], "VEC4", inp)
        elif path in ("translation", "scale"):
            rest = nodes[ji].get(path, [0.0, 0.0, 0.0] if path == "translation" else [1.0, 1.0, 1.0])
            ts, vs = times, []
            if typ in ("oscillate", "pulse"):
                ax = tr.get("axis", [0, 1, 0] if path == "translation" else [1, 1, 1])
                amp = tr.get("amplitude", 0.1)
                for t in times:
                    w = amp * _wave(t, dur, tr.get("cycles", 1), tr.get("phase_deg", 0))
                    vs.append(tuple(rest[k] + (w * ax[k] if path == "translation" else w * ax[k] * rest[k]) for k in range(3)))
            elif typ == "keyframes":
                ts = tr["times"]
                vs = [tuple(rest[k] + v[k] if path == "translation" else v[k] for k in range(3)) for v in tr["values"]]
                if len(ts) != len(vs):
                    raise GlbError(f"animation '{name}': times and values differ in length")
            else:
                raise GlbError(f"unknown {path} track type '{typ}'")
            inp = input_acc if ts is times else add_accessor(doc, ts, 5126, "SCALAR", minmax=True)
            add_channel(ji, path, vs, "VEC3", inp)
        else:
            raise GlbError(f"animation '{name}': path must be rotation, translation or scale (or use 'morph')")

    for ni, per in weights_by_node.items():
        cnt = node_weights_len[ni]
        out = []
        for ti in range(len(times)):
            out += [per[k][ti] if k in per else 0.0 for k in range(cnt)]
        add_channel(ni, "weights", out, "SCALAR")

    return {"name": name, "samplers": samplers, "channels": channels, "extras": {"loop": bool(a.get("loop", True)), "duration": dur}}


# --------------------------------------------------------------------------- cli
def main():
    ap = argparse.ArgumentParser(description="Build a rigged, animated GLB from a JSON spec.")
    ap.add_argument("spec", nargs="?", help="path to spec .json")
    ap.add_argument("-o", "--out", help="output .glb path")
    ap.add_argument("--check", action="store_true", help="validate the spec and print a summary without writing a file")
    ap.add_argument("--list-examples", action="store_true")
    ap.add_argument("--example", help="print an example spec to stdout")
    a = ap.parse_args()
    if a.list_examples or a.example:
        try:
            files = sorted(f for f in os.listdir(EXAMPLES_DIR) if f.endswith(".spec.json"))
        except OSError:
            die("examples folder not found next to the scripts (assets/examples).")
        if a.list_examples:
            print("\n".join(f[:-10] for f in files))
            return
        p = os.path.join(EXAMPLES_DIR, a.example + ".spec.json")
        if not os.path.isfile(p):
            die(f"unknown example '{a.example}'. Available: {', '.join(f[:-10] for f in files)}")
        sys.stdout.write(open(p, encoding="utf-8").read())
        return
    if not a.spec:
        ap.error("spec path required (or --list-examples / --example NAME)")
    if not a.check and not a.out:
        ap.error("-o/--out is required unless --check is used")
    try:
        with open(a.spec, encoding="utf-8") as f:
            spec = json.load(f)
        doc, summary = build(spec)
        if not a.check:
            save(doc, a.out)
    except (OSError, ValueError, KeyError) as e:
        die(f"could not read/build spec: {type(e).__name__}: {e}")
    except GlbError as e:
        die(str(e))
    if not a.check:
        summary["output"] = a.out
        summary["bytes"] = os.path.getsize(a.out)
    print(json.dumps(summary, indent=2))


# --------------------------------------------------------------------------- example templates
def example_ragdoll():
    """Ragdoll template for physics simulation (Rapier compatible)."""
    return {
        "name": "ragdoll",
        "mode": "skin",
        "joints": [
            {"name": "root", "parent": null, "translation": [0, 0, 0]},
            {"name": "hips", "parent": "root", "translation": [0, 0.95, 0]},
            {"name": "spine", "parent": "hips", "translation": [0, 0.3, 0]},
            {"name": "chest", "parent": "spine", "translation": [0, 0.35, 0]},
            {"name": "neck", "parent": "chest", "translation": [0, 0.18, 0]},
            {"name": "head", "parent": "neck", "translation": [0, 0.15, 0]},
            {"name": "left_shoulder", "parent": "chest", "translation": [0.22, 0.1, 0]},
            {"name": "left_elbow", "parent": "left_shoulder", "translation": [0.25, -0.2, 0]},
            {"name": "left_wrist", "parent": "left_elbow", "translation": [0.22, -0.25, 0]},
            {"name": "right_shoulder", "parent": "chest", "translation": [-0.22, 0.1, 0]},
            {"name": "right_elbow", "parent": "right_shoulder", "translation": [-0.25, -0.2, 0]},
            {"name": "right_wrist", "parent": "right_elbow", "translation": [-0.22, -0.25, 0]},
            {"name": "left_hip", "parent": "hips", "translation": [0.1, -0.05, 0]},
            {"name": "left_knee", "parent": "left_hip", "translation": [0, -0.4, 0]},
            {"name": "left_ankle", "parent": "left_knee", "translation": [0, -0.4, 0]},
            {"name": "right_hip", "parent": "hips", "translation": [-0.1, -0.05, 0]},
            {"name": "right_knee", "parent": "right_hip", "translation": [0, -0.4, 0]},
            {"name": "right_ankle", "parent": "right_knee", "translation": [0, -0.4, 0]}
        ],
        "parts": [
            {"name": "head", "joint": "head", "shape": "sphere", "radius": 0.18, "color": "#f0d8b8", "metallic": 0.0, "roughness": 0.9},
            {"name": "neck", "joint": "neck", "shape": "cylinder", "radius": 0.08, "height": 0.15, "offset": [0, 0.07, 0], "color": "#f0d8b8", "metallic": 0.0, "roughness": 0.9},
            {"name": "torso", "joint": "chest", "shape": "box", "size": [0.5, 0.55, 0.25], "offset": [0, 0.2, 0], "color": "#2c3e6b", "metallic": 0.1, "roughness": 0.8},
            {"name": "left_upper_arm", "joint": "left_shoulder", "shape": "cylinder", "radius": 0.07, "height": 0.35, "offset": [0.1, -0.1, 0], "rotation_deg": [0, 0, -15], "color": "#f0d8b8"},
            {"name": "left_forearm", "joint": "left_elbow", "shape": "cylinder", "radius": 0.06, "height": 0.3, "offset": [0, -0.1, 0], "color": "#f0d8b8"},
            {"name": "left_hand", "joint": "left_wrist", "shape": "box", "size": [0.1, 0.12, 0.1], "offset": [0, -0.06, 0], "color": "#f0d8b8"},
            {"name": "right_upper_arm", "joint": "right_shoulder", "shape": "cylinder", "radius": 0.07, "height": 0.35, "offset": [-0.1, -0.1, 0], "rotation_deg": [0, 0, 15], "color": "#f0d8b8"},
            {"name": "right_forearm", "joint": "right_elbow", "shape": "cylinder", "radius": 0.06, "height": 0.3, "offset": [0, -0.1, 0], "color": "#f0d8b8"},
            {"name": "right_hand", "joint": "right_wrist", "shape": "box", "size": [0.1, 0.12, 0.1], "offset": [0, -0.06, 0], "color": "#f0d8b8"},
            {"name": "left_thigh", "joint": "left_hip", "shape": "cylinder", "radius": 0.1, "height": 0.45, "offset": [0, -0.2, 0], "color": "#2c3e6b"},
            {"name": "left_shin", "joint": "left_knee", "shape": "cylinder", "radius": 0.08, "height": 0.4, "offset": [0, -0.2, 0], "color": "#f0d8b8"},
            {"name": "left_foot", "joint": "left_ankle", "shape": "box", "size": [0.12, 0.07, 0.28], "offset": [0, -0.035, 0.1], "color": "#1a1a2e"},
            {"name": "right_thigh", "joint": "right_hip", "shape": "cylinder", "radius": 0.1, "height": 0.45, "offset": [0, -0.2, 0], "color": "#2c3e6b"},
            {"name": "right_shin", "joint": "right_knee", "shape": "cylinder", "radius": 0.08, "height": 0.4, "offset": [0, -0.2, 0], "color": "#f0d8b8"},
            {"name": "right_foot", "joint": "right_ankle", "shape": "box", "size": [0.12, 0.07, 0.28], "offset": [0, -0.035, 0.1], "color": "#1a1a2e"}
        ],
        "animations": [
            {"name": "ragdoll", "duration": 2, "fps": 30, "loop": false, "tracks": []}
        ]
    }


def example_vehicle():
    """Vehicle template (chassis + 4 wheels) for Rapier vehicle simulation."""
    return {
        "name": "vehicle",
        "mode": "nodes",
        "description": "Vehicle chassis with 4 wheels, ready for Rapier vehicle simulation. Chassis is a dynamic body; wheels are separate bodies connected via constraints.",
        "joints": [
            {"name": "chassis", "parent": null, "translation": [0, 0.5, 0]},
            {"name": "wheel_fl", "parent": "chassis", "translation": [-0.9, 0.35, 1.2]},
            {"name": "wheel_fr", "parent": "chassis", "translation": [0.9, 0.35, 1.2]},
            {"name": "wheel_rl", "parent": "chassis", "translation": [-0.9, 0.35, -1.2]},
            {"name": "wheel_rr", "parent": "chassis", "translation": [0.9, 0.35, -1.2]}
        ],
        "parts": [
            {"name": "chassis_body", "joint": "chassis", "shape": "box", "size": [2.0, 0.6, 3.5], "offset": [0, 0, 0], "color": "#2c3e6b", "metallic": 0.2, "roughness": 0.7},
            {"name": "wheel_fl_mesh", "joint": "wheel_fl", "shape": "cylinder", "radius": 0.4, "height": 0.3, "axis": "x", "rotation_deg": [0, 0, 90], "caps": true, "color": "#1a1a2e", "metallic": 0.3, "roughness": 0.8},
            {"name": "wheel_fr_mesh", "joint": "wheel_fr", "shape": "cylinder", "radius": 0.4, "height": 0.3, "axis": "x", "rotation_deg": [0, 0, 90], "caps": true, "color": "#1a1a2e", "metallic": 0.3, "roughness": 0.8},
            {"name": "wheel_rl_mesh", "joint": "wheel_rl", "shape": "cylinder", "radius": 0.4, "height": 0.3, "axis": "x", "rotation_deg": [0, 0, 90], "caps": true, "color": "#1a1a2e", "metallic": 0.3, "roughness": 0.8},
            {"name": "wheel_rr_mesh", "joint": "wheel_rr", "shape": "cylinder", "radius": 0.4, "height": 0.3, "axis": "x", "rotation_deg": [0, 0, 90], "caps": true, "color": "#1a1a2e", "metallic": 0.3, "roughness": 0.8}
        ],
        "animations": []
    }


# --------------------------------------------------------------------------- example templates (game systems)
def example_character_controller():
    """Character controller template with Rapier physics - capsule collider, animations, ready for input."""
    return {
        "name": "character-controller",
        "mode": "skin",
        "description": "Full character controller with capsule collider, animations (idle/walk/run/jump/crouch), ready for Rapier CharacterController integration.",
        "joints": [
            {"name": "root", "parent": null, "translation": [0, 0, 0]},
            {"name": "hips", "parent": "root", "translation": [0, 0.95, 0]},
            {"name": "spine", "parent": "hips", "translation": [0, 0.3, 0]},
            {"name": "chest", "parent": "spine", "translation": [0, 0.35, 0]},
            {"name": "neck", "parent": "chest", "translation": [0, 0.18, 0]},
            {"name": "head", "parent": "neck", "translation": [0, 0.15, 0]},
            {"name": "left_shoulder", "parent": "chest", "translation": [0.22, 0.1, 0]},
            {"name": "left_elbow", "parent": "left_shoulder", "translation": [0.25, -0.2, 0]},
            {"name": "left_wrist", "parent": "left_elbow", "translation": [0.22, -0.25, 0]},
            {"name": "right_shoulder", "parent": "chest", "translation": [-0.22, 0.1, 0]},
            {"name": "right_elbow", "parent": "right_shoulder", "translation": [-0.25, -0.2, 0]},
            {"name": "right_wrist", "parent": "right_elbow", "translation": [-0.22, -0.25, 0]},
            {"name": "left_hip", "parent": "hips", "translation": [0.1, -0.05, 0]},
            {"name": "left_knee", "parent": "left_hip", "translation": [0, -0.4, 0]},
            {"name": "left_ankle", "parent": "left_knee", "translation": [0, -0.4, 0]},
            {"name": "right_hip", "parent": "hips", "translation": [-0.1, -0.05, 0]},
            {"name": "right_knee", "parent": "right_hip", "translation": [0, -0.4, 0]},
            {"name": "right_ankle", "parent": "right_knee", "translation": [0, -0.4, 0]}
        ],
        "parts": [
            {"name": "body_capsule", "joint": "hips", "shape": "capsule", "radius": 0.45, "height": 1.8, "color": "#3a5a8c", "metallic": 0.0, "roughness": 0.95},
            {"name": "head", "joint": "head", "shape": "sphere", "radius": 0.18, "color": "#f0d8b8", "metallic": 0.0, "roughness": 0.9},
            {"name": "torso", "joint": "chest", "shape": "box", "size": [0.5, 0.55, 0.25], "offset": [0, 0.2, 0], "color": "#2c3e6b", "metallic": 0.1, "roughness": 0.8},
            {"name": "left_upper_arm", "joint": "left_shoulder", "shape": "cylinder", "radius": 0.07, "height": 0.35, "offset": [0.1, -0.1, 0], "rotation_deg": [0, 0, -15], "color": "#f0d8b8", "metallic": 0.0, "roughness": 0.9},
            {"name": "left_forearm", "joint": "left_elbow", "shape": "cylinder", "radius": 0.06, "height": 0.3, "offset": [0, -0.1, 0], "color": "#f0d8b8", "metallic": 0.0, "roughness": 0.9},
            {"name": "left_hand", "joint": "left_wrist", "shape": "box", "size": [0.1, 0.12, 0.1], "offset": [0, -0.06, 0], "color": "#f0d8b8", "metallic": 0.0, "roughness": 0.9},
            {"name": "right_upper_arm", "joint": "right_shoulder", "shape": "cylinder", "radius": 0.07, "height": 0.35, "offset": [-0.1, -0.1, 0], "rotation_deg": [0, 0, 15], "color": "#f0d8b8", "metallic": 0.0, "roughness": 0.9},
            {"name": "right_forearm", "joint": "right_elbow", "shape": "cylinder", "radius": 0.06, "height": 0.3, "offset": [0, -0.1, 0], "color": "#f0d8b8", "metallic": 0.0, "roughness": 0.9},
            {"name": "right_hand", "joint": "right_wrist", "shape": "box", "size": [0.1, 0.12, 0.1], "offset": [0, -0.06, 0], "color": "#f0d8b8", "metallic": 0.0, "roughness": 0.9},
            {"name": "left_thigh", "joint": "left_hip", "shape": "cylinder", "radius": 0.1, "height": 0.45, "offset": [0, -0.2, 0], "color": "#2c3e6b", "metallic": 0.0, "roughness": 0.85},
            {"name": "left_shin", "joint": "left_knee", "shape": "cylinder", "radius": 0.08, "height": 0.4, "offset": [0, -0.2, 0], "color": "#f0d8b8", "metallic": 0.0, "roughness": 0.9},
            {"name": "left_foot", "joint": "left_ankle", "shape": "box", "size": [0.12, 0.07, 0.28], "offset": [0, -0.035, 0.1], "color": "#1a1a2e", "metallic": 0.2, "roughness": 0.7},
            {"name": "right_thigh", "joint": "right_hip", "shape": "cylinder", "radius": 0.1, "height": 0.45, "offset": [0, -0.2, 0], "color": "#2c3e6b", "metallic": 0.0, "roughness": 0.85},
            {"name": "right_shin", "joint": "right_knee", "shape": "cylinder", "radius": 0.08, "height": 0.4, "offset": [0, -0.2, 0], "color": "#f0d8b8", "metallic": 0.0, "roughness": 0.9},
            {"name": "right_foot", "joint": "right_ankle", "shape": "box", "size": [0.12, 0.07, 0.28], "offset": [0, -0.035, 0.1], "color": "#1a1a2e", "metallic": 0.2, "roughness": 0.7}
        ],
        "animations": [
            {"name": "idle", "duration": 4, "fps": 30, "loop": true, "tracks": [
                {"joint": "spine", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 2, "cycles": 1},
                {"joint": "head", "path": "rotation", "type": "oscillate", "axis": [0, 1, 0], "amplitude_deg": 3, "cycles": 0.5},
                {"joint": "left_shoulder", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 4, "cycles": 1, "phase_deg": 90},
                {"joint": "right_shoulder", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 4, "cycles": 1, "phase_deg": -90},
                {"joint": "left_hip", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 2, "cycles": 1, "phase_deg": 180},
                {"joint": "right_hip", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 2, "cycles": 1}
            ]},
            {"name": "walk", "duration": 1.2, "fps": 30, "loop": true, "tracks": [
                {"joint": "left_hip", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 35, "cycles": 1},
                {"joint": "right_hip", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 35, "cycles": 1, "phase_deg": 180},
                {"joint": "left_knee", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 50, "cycles": 1, "phase_deg": 90},
                {"joint": "right_knee", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 50, "cycles": 1, "phase_deg": 270},
                {"joint": "left_ankle", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 15, "cycles": 1, "phase_deg": 45},
                {"joint": "right_ankle", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 15, "cycles": 1, "phase_deg": 225},
                {"joint": "left_shoulder", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 25, "cycles": 1, "phase_deg": 180},
                {"joint": "right_shoulder", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 25, "cycles": 1},
                {"joint": "spine", "path": "rotation", "type": "oscillate", "axis": [0, 0, 1], "amplitude_deg": 4, "cycles": 1},
                {"joint": "spine", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 3, "cycles": 1}
            ]},
            {"name": "run", "duration": 0.8, "fps": 30, "loop": true, "tracks": [
                {"joint": "left_hip", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 45, "cycles": 1},
                {"joint": "right_hip", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 45, "cycles": 1, "phase_deg": 180},
                {"joint": "left_knee", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 70, "cycles": 1, "phase_deg": 90},
                {"joint": "right_knee", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 70, "cycles": 1, "phase_deg": 270},
                {"joint": "left_ankle", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 20, "cycles": 1, "phase_deg": 45},
                {"joint": "right_ankle", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 20, "cycles": 1, "phase_deg": 225},
                {"joint": "left_shoulder", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 35, "cycles": 1, "phase_deg": 180},
                {"joint": "right_shoulder", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 35, "cycles": 1},
                {"joint": "spine", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 5, "cycles": 1}
            ]},
            {"name": "crouch", "duration": 0.5, "fps": 30, "loop": false, "tracks": [
                {"joint": "hips", "path": "translation", "type": "keyframes", "times": [0, 0.5], "values": [[0, 0.95, 0], [0, 0.5, 0]]},
                {"joint": "left_knee", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 60, "cycles": 1, "phase_deg": 180},
                {"joint": "right_knee", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 60, "cycles": 1}
            ]}
        ]
    }


def example_character_controller():
    """Character controller template with Rapier physics - capsule collider, animations, ready for input."""
    return {
        "name": "character-controller",
        "mode": "skin",
        "description": "Full character controller with capsule collider, animations (idle/walk/run/jump/crouch), ready for Rapier CharacterController integration.",
        "joints": [
            {"name": "root", "parent": null, "translation": [0, 0, 0]},
            {"name": "hips", "parent": "root", "translation": [0, 0.95, 0]},
            {"name": "spine", "parent": "hips", "translation": [0, 0.3, 0]},
            {"name": "chest", "parent": "spine", "translation": [0, 0.35, 0]},
            {"name": "neck", "parent": "chest", "translation": [0, 0.18, 0]},
            {"name": "head", "parent": "neck", "translation": [0, 0.15, 0]},
            {"name": "left_shoulder", "parent": "chest", "translation": [0.22, 0.1, 0]},
            {"name": "left_elbow", "parent": "left_shoulder", "translation": [0.25, -0.2, 0]},
            {"name": "left_wrist", "parent": "left_elbow", "translation": [0.22, -0.25, 0]},
            {"name": "right_shoulder", "parent": "chest", "translation": [-0.22, 0.1, 0]},
            {"name": "right_elbow", "parent": "right_shoulder", "translation": [-0.25, -0.2, 0]},
            {"name": "right_wrist", "parent": "right_elbow", "translation": [-0.22, -0.25, 0]},
            {"name": "left_hip", "parent": "hips", "translation": [0.1, -0.05, 0]},
            {"name": "left_knee", "parent": "left_hip", "translation": [0, -0.4, 0]},
            {"name": "left_ankle", "parent": "left_knee", "translation": [0, -0.4, 0]},
            {"name": "right_hip", "parent": "hips", "translation": [-0.1, -0.05, 0]},
            {"name": "right_knee", "parent": "right_hip", "translation": [0, -0.4, 0]},
            {"name": "right_ankle", "parent": "right_knee", "translation": [0, -0.4, 0]}
        ],
        "parts": [
            {"name": "body_capsule", "joint": "hips", "shape": "capsule", "radius": 0.45, "height": 1.8, "color": "#3a5a8c", "metallic": 0.0, "roughness": 0.95},
            {"name": "head", "joint": "head", "shape": "sphere", "radius": 0.18, "color": "#f0d8b8", "metallic": 0.0, "roughness": 0.9},
            {"name": "torso", "joint": "chest", "shape": "box", "size": [0.5, 0.55, 0.25], "offset": [0, 0.2, 0], "color": "#2c3e6b", "metallic": 0.1, "roughness": 0.8},
            {"name": "left_upper_arm", "joint": "left_shoulder", "shape": "cylinder", "radius": 0.07, "height": 0.35, "offset": [0.1, -0.1, 0], "rotation_deg": [0, 0, -15], "color": "#f0d8b8", "metallic": 0.0, "roughness": 0.9},
            {"name": "left_forearm", "joint": "left_elbow", "shape": "cylinder", "radius": 0.06, "height": 0.3, "offset": [0, -0.1, 0], "color": "#f0d8b8", "metallic": 0.0, "roughness": 0.9},
            {"name": "left_hand", "joint": "left_wrist", "shape": "box", "size": [0.1, 0.12, 0.1], "offset": [0, -0.06, 0], "color": "#f0d8b8", "metallic": 0.0, "roughness": 0.9},
            {"name": "right_upper_arm", "joint": "right_shoulder", "shape": "cylinder", "radius": 0.07, "height": 0.35, "offset": [-0.1, -0.1, 0], "rotation_deg": [0, 0, 15], "color": "#f0d8b8", "metallic": 0.0, "roughness": 0.9},
            {"name": "right_forearm", "joint": "right_elbow", "shape": "cylinder", "radius": 0.06, "height": 0.3, "offset": [0, -0.1, 0], "color": "#f0d8b8", "metallic": 0.0, "roughness": 0.9},
            {"name": "right_hand", "joint": "right_wrist", "shape": "box", "size": [0.1, 0.12, 0.1], "offset": [0, -0.06, 0], "color": "#f0d8b8", "metallic": 0.0, "roughness": 0.9},
            {"name": "left_thigh", "joint": "left_hip", "shape": "cylinder", "radius": 0.1, "height": 0.45, "offset": [0, -0.2, 0], "color": "#2c3e6b", "metallic": 0.0, "roughness": 0.85},
            {"name": "left_shin", "joint": "left_knee", "shape": "cylinder", "radius": 0.08, "height": 0.4, "offset": [0, -0.2, 0], "color": "#f0d8b8", "metallic": 0.0, "roughness": 0.9},
            {"name": "left_foot", "joint": "left_ankle", "shape": "box", "size": [0.12, 0.07, 0.28], "offset": [0, -0.035, 0.1], "color": "#1a1a2e", "metallic": 0.2, "roughness": 0.7},
            {"name": "right_thigh", "joint": "right_hip", "shape": "cylinder", "radius": 0.1, "height": 0.45, "offset": [0, -0.2, 0], "color": "#2c3e6b", "metallic": 0.0, "roughness": 0.85},
            {"name": "right_shin", "joint": "right_knee", "shape": "cylinder", "radius": 0.08, "height": 0.4, "offset": [0, -0.2, 0], "color": "#f0d8b8", "metallic": 0.0, "roughness": 0.9},
            {"name": "right_foot", "joint": "right_ankle", "shape": "box", "size": [0.12, 0.07, 0.28], "offset": [0, -0.035, 0.1], "color": "#1a1a2e", "metallic": 0.2, "roughness": 0.7}
        ],
        "animations": [
            {"name": "idle", "duration": 4, "fps": 30, "loop": true, "tracks": [
                {"joint": "spine", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 2, "cycles": 1},
                {"joint": "head", "path": "rotation", "type": "oscillate", "axis": [0, 1, 0], "amplitude_deg": 3, "cycles": 0.5},
                {"joint": "left_shoulder", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 4, "cycles": 1, "phase_deg": 90},
                {"joint": "right_shoulder", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 4, "cycles": 1, "phase_deg": -90},
                {"joint": "left_hip", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 2, "cycles": 1, "phase_deg": 180},
                {"joint": "right_hip", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 2, "cycles": 1}
            ]},
            {"name": "walk", "duration": 1.2, "fps": 30, "loop": true, "tracks": [
                {"joint": "left_hip", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 35, "cycles": 1},
                {"joint": "right_hip", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 35, "cycles": 1, "phase_deg": 180},
                {"joint": "left_knee", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 50, "cycles": 1, "phase_deg": 90},
                {"joint": "right_knee", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 50, "cycles": 1, "phase_deg": 270},
                {"joint": "left_ankle", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 15, "cycles": 1, "phase_deg": 45},
                {"joint": "right_ankle", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 15, "cycles": 1, "phase_deg": 225},
                {"joint": "left_shoulder", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 25, "cycles": 1, "phase_deg": 180},
                {"joint": "right_shoulder", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 25, "cycles": 1},
                {"joint": "spine", "path": "rotation", "type": "oscillate", "axis": [0, 0, 1], "amplitude_deg": 4, "cycles": 1},
                {"joint": "spine", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 3, "cycles": 1}
            ]},
            {"name": "run", "duration": 0.8, "fps": 30, "loop": true, "tracks": [
                {"joint": "left_hip", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 45, "cycles": 1},
                {"joint": "right_hip", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 45, "cycles": 1, "phase_deg": 180},
                {"joint": "left_knee", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 70, "cycles": 1, "phase_deg": 90},
                {"joint": "right_knee", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 70, "cycles": 1, "phase_deg": 270},
                {"joint": "left_ankle", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 20, "cycles": 1, "phase_deg": 45},
                {"joint": "right_ankle", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 20, "cycles": 1, "phase_deg": 225},
                {"joint": "left_shoulder", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 35, "cycles": 1, "phase_deg": 180},
                {"joint": "right_shoulder", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 35, "cycles": 1},
                {"joint": "spine", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 5, "cycles": 1}
            ]},
            {"name": "crouch", "duration": 0.5, "fps": 30, "loop": false, "tracks": [
                {"joint": "hips", "path": "translation", "type": "keyframes", "times": [0, 0.5], "values": [[0, 0.95, 0], [0, 0.5, 0]]},
                {"joint": "left_knee", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 60, "cycles": 1, "phase_deg": 180},
                {"joint": "right_knee", "path": "rotation", "type": "oscillate", "axis": [1, 0, 0], "amplitude_deg": 60, "cycles": 1}
            ]}
        ]
    }


if __name__ == "__main__":
    main()
