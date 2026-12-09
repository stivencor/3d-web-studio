#!/usr/bin/env python3
"""run_tests.py - self-test for the 3d-web-studio skill. Python standard library only
(Pillow / ffmpeg / node tests are skipped, and reported as skipped, when those tools are missing).

Usage:  python3 tests/run_tests.py [-v]
Exit code 0 = all executed tests passed. Skipped tests are listed so nothing is claimed that did not run.
"""
import ast
import base64
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import traceback
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = os.path.join(ROOT, "scripts")
sys.path.insert(0, S)
import _glb as G  # noqa: E402

PY = sys.executable
TMP = tempfile.mkdtemp(prefix="3dws_tests_")
RESULTS = []
VERBOSE = "-v" in sys.argv


def run(script, *args, env=None, expect=None):
    e = dict(os.environ)
    if env:
        e.update(env)
    r = subprocess.run([PY, os.path.join(S, script), *map(str, args)], capture_output=True, text=True, env=e, timeout=300)
    if expect is not None and r.returncode != expect:
        raise AssertionError(f"{script} {args} exit {r.returncode} (expected {expect})\nSTDOUT:{r.stdout[-800:]}\nSTDERR:{r.stderr[-800:]}")
    return r


def test(fn):
    name = fn.__name__
    try:
        fn()
        RESULTS.append((name, "PASS", ""))
    except SkipTest as e:
        RESULTS.append((name, "SKIP", str(e)))
    except Exception:  # noqa: BLE001
        RESULTS.append((name, "FAIL", traceback.format_exc(limit=4)))
    return fn


class SkipTest(Exception):
    pass


def build_example(name):
    out = os.path.join(TMP, name + ".glb")
    if not os.path.exists(out):
        run("glb_build_rig.py", os.path.join(ROOT, "assets", "examples", name + ".spec.json"), "-o", out, expect=0)
    return out


def copy_of(path, tag):
    dst = os.path.join(TMP, f"{tag}.glb")
    shutil.copy(path, dst)
    return dst


def issues(path):
    r = run("glb_validate.py", path, "--json")
    d = json.loads(r.stdout)
    return {i["code"] for i in d["issues"]}, d, r.returncode


def approx(a, b, tol=1e-4):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


# ---------------------------------------------------------------- pose evaluator (independent check of skinning)
def sample_channel(doc, anim, ch, t):
    sm = anim["samplers"][ch["sampler"]]
    times = G.read_accessor(doc, sm["input"])
    vals = G.read_accessor(doc, sm["output"])
    path = ch["target"]["path"]
    t = min(max(t, times[0]), times[-1])
    k = max(i for i in range(len(times)) if times[i] <= t)
    if k == len(times) - 1:
        return vals[k]
    f = (t - times[k]) / (times[k + 1] - times[k])
    if path == "rotation":
        return G.quat_slerp(tuple(vals[k]), tuple(vals[k + 1]), f)
    return tuple(a + f * (b - a) for a, b in zip(vals[k], vals[k + 1]))


def skinned_positions(doc, anim_name, t):
    g = doc.gltf
    anim = next(a for a in g["animations"] if a["name"] == anim_name)
    ov = {}
    for ch in anim["channels"]:
        if ch["target"]["path"] in ("translation", "rotation", "scale"):
            ov.setdefault(ch["target"]["node"], {})[ch["target"]["path"]] = list(sample_channel(doc, anim, ch, t))
    W = G.world_matrices(doc, ov)
    skin = g["skins"][0]
    ibm = G.read_accessor(doc, skin["inverseBindMatrices"])
    M = [G.mat_mul(W[j], list(ibm[k])) for k, j in enumerate(skin["joints"])]
    out = []
    for p in g["meshes"][0]["primitives"]:
        pos = G.read_accessor(doc, p["attributes"]["POSITION"])
        J = G.read_accessor(doc, p["attributes"]["JOINTS_0"])
        Wt = G.read_accessor(doc, p["attributes"]["WEIGHTS_0"])
        for v, jv, wv in zip(pos, J, Wt):
            acc = [0.0, 0.0, 0.0]
            for ji, wi in zip(jv, wv):
                if wi:
                    q = G.mat_apply(M[ji], v)
                    for c in range(3):
                        acc[c] += wi * q[c]
            out.append((tuple(acc), tuple(jv), tuple(wv)))
    return out


# ================================================================ tests
@test
def t01_examples_build_and_validate():
    """Every shipped example spec must build and validate clean - a broken example is a broken promise."""
    examples = os.path.join(ROOT, "assets", "examples")
    names = sorted(f[:-len(".spec.json")] for f in os.listdir(examples) if f.endswith(".spec.json"))
    assert len(names) >= 7, names
    for n in names:
        p = build_example(n)
        codes, d, rc = issues(p)
        assert rc == 0 and d["counts"]["ERROR"] == 0, (n, d["issues"])
        assert d["counts"]["WARN"] == 0, (n, d["issues"])


@test
def t02_inspect_reports_expected_structure():
    rep = json.loads(run("glb_inspect.py", build_example("tentacle"), "--json", expect=0).stdout)
    assert rep["skins"][0]["joint_count"] == 4
    assert rep["totals"]["morph_targets_max"] == 2
    assert [a["name"] for a in rep["animations"]] == ["wave"]
    assert rep["meshes"][0]["morph_target_names"] == ["eye/blink", "eye/grow"]
    rep2 = json.loads(run("glb_inspect.py", build_example("robot-arm"), "--json", expect=0).stdout)
    assert rep2["skins"][0]["joints"][:3] == ["root", "turret", "shoulder"]
    assert {a["name"] for a in rep2["animations"]} == {"work", "idle"}


@test
def t03_skinning_is_geometrically_correct_robot_arm():
    """Independent forward-kinematics check: wrist ball centre after the 'work' clip at t=1 s."""
    doc = G.load(build_example("robot-arm"))
    pts = skinned_positions(doc, "work", 1.0)
    wrist_idx = [j["name"] for j in [doc.gltf["nodes"][i] for i in doc.gltf["skins"][0]["joints"]]].index("wrist")
    ball = [p for p, j, w in pts if j[0] == wrist_idx and w[0] > 0.99]
    assert len(ball) > 100
    c = [sum(p[k] for p in ball) / len(ball) for k in range(3)]
    # rest-pose centroid of the same vertices (the sphere has a duplicated seam, so its centroid is slightly off-centre: use it as the rigid point)
    rest = skinned_positions(doc, "idle", 0.0)
    c0 = [sum(p[k] for p, j, w in rest if j[0] == wrist_idx and w[0] > 0.99) / len(ball) for k in range(3)]
    d = math.pi / 180
    sh, el = 25 * d, (-40) * d  # shoulder 25deg*sin(pi/2); elbow 40deg*sin(2pi*2/4+90deg)=-40deg
    ex, ey = -0.8 * math.sin(sh), 0.5 + 0.8 * math.cos(sh)
    tot = sh + el
    wx, wy = ex - 0.7 * math.sin(tot), ey + 0.7 * math.cos(tot)
    ox, oy, oz = c0[0] - 0.0, c0[1] - 2.0, c0[2] - 0.0            # offset from the wrist joint at rest
    rx, ry, rz = ox * math.cos(tot) - oy * math.sin(tot), ox * math.sin(tot) + oy * math.cos(tot), oz  # Rz(tot)
    px, py, pz = wx + rx, wy + ry, rz
    expected = (pz, py, -px)                                      # yaw 90deg about Y: (x,y,z)->(z,y,-x)
    assert approx(c, expected, 1e-4), (c, expected)


@test
def t04_rest_pose_equals_bind_pose_no_deformation():
    doc = G.load(build_example("robot-arm"))
    rest = skinned_positions(doc, "idle", 0.0)  # idle starts at identity-ish (sin(0)=0)
    raw = []
    for p in doc.gltf["meshes"][0]["primitives"]:
        raw += G.read_accessor(doc, p["attributes"]["POSITION"])
    assert all(approx(a[0], b, 1e-4) for a, b in zip(rest, raw))


@test
def t05_chain_skinning_weights_blend():
    doc = G.load(build_example("tentacle"))
    body = doc.gltf["meshes"][0]["primitives"][0]
    pos = G.read_accessor(doc, body["attributes"]["POSITION"])
    J = G.read_accessor(doc, body["attributes"]["JOINTS_0"])
    W = G.read_accessor(doc, body["attributes"]["WEIGHTS_0"])
    lo = [i for i, p in enumerate(pos) if p[1] < 0.01]
    hi = [i for i, p in enumerate(pos) if p[1] > 1.49]
    mid = [i for i, p in enumerate(pos) if abs(p[1] - 0.75) < 0.01]
    assert lo and hi and mid
    assert all(J[i][0] == 0 and W[i][0] > 0.999 for i in lo)
    assert all(J[i][1] == 3 and W[i][1] > 0.999 for i in hi) or all(J[i][0] == 2 and J[i][1] == 3 and W[i][1] > 0.999 for i in hi)
    assert all(W[i][0] > 0.01 and W[i][1] > 0.01 and abs(sum(W[i]) - 1) < 1e-6 for i in mid)


@test
def t06_morph_target_changes_geometry_as_specified():
    doc = G.load(build_example("tentacle"))
    prim = doc.gltf["meshes"][0]["primitives"][1]  # eye material group
    pos = G.read_accessor(doc, prim["attributes"]["POSITION"])
    blink = G.read_accessor(doc, prim["targets"][0]["POSITION"])
    ys = [p[1] for p in pos]
    ys2 = [p[1] + d[1] for p, d in zip(pos, blink)]
    ratio = (max(ys2) - min(ys2)) / (max(ys) - min(ys))
    assert abs(ratio - 0.15) < 0.01, ratio


@test
def t07_validator_catches_unnormalized_weights_and_edit_fixes_them():
    p = copy_of(build_example("tentacle"), "w_bad")
    doc = G.load(p)
    prim = doc.gltf["meshes"][0]["primitives"][0]
    ai = prim["attributes"]["WEIGHTS_0"]
    G.write_accessor_inplace(doc, ai, [tuple(c * 0.5 for c in w) for w in G.read_accessor(doc, ai)])
    G.save(doc, p)
    codes, d, rc = issues(p)
    assert "W_WEIGHTS_NOT_NORMALIZED" in codes
    run("glb_edit.py", "normalize-weights", p, "--in-place", "--reason", "test", expect=0)
    codes, d, rc = issues(p)
    assert "W_WEIGHTS_NOT_NORMALIZED" not in codes and rc == 0, d["issues"]


@test
def t08_validator_catches_orphan_bone():
    p = copy_of(build_example("robot-arm"), "orphan")
    doc = G.load(p)
    g = doc.gltf
    names = [n["name"] for n in g["nodes"]]
    ci = names.index("claw_r")
    wi = names.index("wrist")
    g["nodes"][wi]["children"].remove(ci)
    g["scenes"][0]["nodes"].append(ci)
    G.save(doc, p)
    codes, d, rc = issues(p)
    assert "E_SKIN_NO_COMMON_ROOT" in codes and rc == 1
    msg = [i["message"] for i in d["issues"] if i["code"] == "E_SKIN_NO_COMMON_ROOT"][0]
    assert "claw_r" in msg


@test
def t09_validator_catches_structural_breakage():
    base = build_example("robot-arm")
    cases = {}
    # IBM count
    doc = G.load(base)
    doc.gltf["accessors"][doc.gltf["skins"][0]["inverseBindMatrices"]]["count"] -= 1
    cases["E_SKIN_IBM_COUNT"] = doc
    # index out of range
    doc = G.load(base)
    ia = doc.gltf["meshes"][0]["primitives"][0]["indices"]
    base_off, stride, elem, n, fmt, _ = G.accessor_layout(doc, ia)
    doc.bin[base_off:base_off + 2] = struct.pack("<H", 60000)
    cases["E_INDEX_RANGE"] = doc
    # bufferView out of bounds
    doc = G.load(base)
    doc.gltf["bufferViews"][0]["byteLength"] += 10_000_000
    cases["E_BUFFERVIEW_OOB"] = doc
    # animation times not increasing
    doc = G.load(base)
    anim = doc.gltf["animations"][0]
    ti = anim["samplers"][0]["input"]
    ts = G.read_accessor(doc, ti)
    ts[5], ts[6] = ts[6], ts[5]
    G.write_accessor_inplace(doc, ti, ts)
    cases["E_ANIM_TIME_ORDER"] = doc
    # output count mismatch
    doc = G.load(base)
    doc.gltf["accessors"][doc.gltf["animations"][0]["samplers"][0]["output"]]["count"] -= 1
    cases["E_ANIM_COUNT"] = doc
    # duplicate channel
    doc = G.load(base)
    a0 = doc.gltf["animations"][0]
    a0["channels"].append(dict(a0["channels"][0]))
    cases["E_ANIM_DUP_CHANNEL"] = doc
    # animated node with matrix
    doc = G.load(base)
    tgt = doc.gltf["animations"][0]["channels"][0]["target"]["node"]
    doc.gltf["nodes"][tgt]["matrix"] = list(G.IDENTITY)
    for k in ("translation", "rotation", "scale"):
        doc.gltf["nodes"][tgt].pop(k, None)
    cases["E_ANIM_TARGET_MATRIX"] = doc
    # NaN position
    doc = G.load(base)
    pa = doc.gltf["meshes"][0]["primitives"][0]["attributes"]["POSITION"]
    off = G.accessor_layout(doc, pa)[0]
    doc.bin[off:off + 4] = struct.pack("<f", float("nan"))
    cases["E_NAN_POSITION"] = doc
    # morph weights length
    doc = G.load(build_example("tentacle"))
    doc.gltf["meshes"][0]["weights"] = [0.0]
    cases["E_MORPH_WEIGHTS_LEN"] = doc
    # missing reference
    doc = G.load(base)
    doc.gltf["nodes"][0]["mesh"] = 99
    cases["E_REF_MESH"] = doc
    for code, doc in cases.items():
        p = os.path.join(TMP, f"case_{code}.glb")
        G.save(doc, p)
        found, d, rc = issues(p)
        assert code in found, (code, sorted(found))
        assert rc == 1, (code, rc)


@test
def t10_quaternions_and_bounds_repairs():
    p = copy_of(build_example("robot-arm"), "q_bad")
    doc = G.load(p)
    anim = doc.gltf["animations"][0]
    ch = next(c for c in anim["channels"] if c["target"]["path"] == "rotation")
    oi = anim["samplers"][ch["sampler"]]["output"]
    G.write_accessor_inplace(doc, oi, [tuple(c * 1.3 for c in q) for q in G.read_accessor(doc, oi)])
    pa = doc.gltf["meshes"][0]["primitives"][0]["attributes"]["POSITION"]
    doc.gltf["accessors"][pa]["max"][0] += 5
    G.save(doc, p)
    codes, _, _ = issues(p)
    assert "W_ANIM_QUAT_NOT_UNIT" in codes and "W_MINMAX_MISMATCH" in codes, codes
    run("glb_edit.py", "normalize-quats", p, "--in-place", expect=0)
    run("glb_edit.py", "fix-bounds", p, "--in-place", expect=0)
    codes, d, rc = issues(p)
    assert not ({"W_ANIM_QUAT_NOT_UNIT", "W_MINMAX_MISMATCH"} & codes) and rc == 0, d["issues"]


@test
def t11_inverted_winding_and_inverted_normals_are_diagnosed_and_fixed():
    for what, expect_hint in (("winding", "winding is inside-out"), ("normals", "normals point inward")):
        p = copy_of(build_example("windmill"), f"flip_{what}")
        run("glb_edit.py", "flip-winding", p, "--mesh", "tower", "--what", what, "--in-place", "--reason", "break on purpose", "--kind", "approved", expect=0)
        codes, d, rc = issues(p)
        assert "W_NORMALS_INVERTED" in codes, (what, d["issues"])
        msg = [i["message"] for i in d["issues"] if i["code"] == "W_NORMALS_INVERTED"][0]
        assert expect_hint in msg, (what, msg)
        run("glb_edit.py", "flip-winding", p, "--mesh", "tower", "--what", what, "--in-place", expect=0)
        codes, d, rc = issues(p)
        assert "W_NORMALS_INVERTED" not in codes, d["issues"]


@test
def t12_edit_rename_and_collision_protection():
    src = build_example("robot-arm")
    out = os.path.join(TMP, "renamed.glb")
    run("glb_edit.py", "rename-node", src, "--map", "claw_l=claw_left", "--out", out, expect=0)
    names = [n["name"] for n in G.load(out).gltf["nodes"]]
    assert "claw_left" in names and "claw_l" not in names
    r = run("glb_edit.py", "rename-node", src, "--map", "claw_l=claw_r", "--out", os.path.join(TMP, "x.glb"))
    assert r.returncode == 2 and "duplicate" in r.stderr
    r = run("glb_edit.py", "rename-node", src, "--map", "nope=zzz", "--out", os.path.join(TMP, "x.glb"))
    assert r.returncode == 2 and "not found" in r.stderr
    out2 = os.path.join(TMP, "prefixed.glb")
    run("glb_edit.py", "rename-node", src, "--add-prefix", "mixamorig:", "--out", out2, expect=0)
    run("glb_edit.py", "rename-node", out2, "--strip-prefix", "mixamorig:", "--out", os.path.join(TMP, "unprefixed.glb"), expect=0)
    assert [n["name"] for n in G.load(os.path.join(TMP, "unprefixed.glb")).gltf["nodes"]] == [n["name"] for n in G.load(src).gltf["nodes"]]


@test
def t13_trim_clip_values_and_validity():
    src = build_example("robot-arm")
    out = os.path.join(TMP, "trim.glb")
    run("glb_edit.py", "trim-clip", src, "--animation", "work", "--start", "1.0", "--end", "2.0", "--new-name", "work_1s", "--out", out, expect=0)
    codes, d, rc = issues(out)
    assert rc == 0 and d["counts"]["WARN"] == 0, d["issues"]
    doc = G.load(out)
    anim = next(a for a in doc.gltf["animations"] if a["name"] == "work_1s")
    orig = G.load(src)
    oanim = next(a for a in orig.gltf["animations"] if a["name"] == "work")
    for ch, och in zip(anim["channels"], oanim["channels"]):
        times = G.read_accessor(doc, anim["samplers"][ch["sampler"]]["input"])
        assert abs(times[0]) < 1e-9 and abs(times[-1] - 1.0) < 1e-6
        v0 = G.read_accessor(doc, anim["samplers"][ch["sampler"]]["output"])[0]
        ref = sample_channel(orig, oanim, och, 1.0)
        assert approx(v0, ref, 1e-4), (v0, ref)
        vl = G.read_accessor(doc, anim["samplers"][ch["sampler"]]["output"])[-1]
        assert approx(vl, sample_channel(orig, oanim, och, 2.0), 1e-4)
    r = run("glb_edit.py", "trim-clip", src, "--animation", "work", "--start", "3", "--end", "2", "--out", os.path.join(TMP, "y.glb"))
    assert r.returncode == 2
    r = run("glb_edit.py", "trim-clip", src, "--animation", "missing", "--start", "0", "--end", "1", "--out", os.path.join(TMP, "y.glb"))
    assert r.returncode == 2 and "Available" in r.stderr


@test
def t14_remove_animation_then_prune_shrinks_and_stays_valid():
    src = build_example("robot-arm")
    a = os.path.join(TMP, "noanim.glb")
    b = os.path.join(TMP, "pruned.glb")
    run("glb_edit.py", "remove-animation", src, "--name", "work", "--out", a, expect=0)
    run("glb_edit.py", "prune", a, "--out", b, expect=0)
    assert os.path.getsize(b) < os.path.getsize(a) < os.path.getsize(src) + 1
    assert os.path.getsize(b) < os.path.getsize(src) * 0.9
    codes, d, rc = issues(b)
    assert rc == 0 and d["counts"]["WARN"] == 0, d["issues"]
    rep = json.loads(run("glb_inspect.py", b, "--json", expect=0).stdout)
    assert [x["name"] for x in rep["animations"]] == ["idle"]
    doc = G.load(b)  # skin still evaluates correctly after the accessor remap
    pts = skinned_positions(doc, "idle", 0.0)
    assert pts


@test
def t15_set_material():
    src = build_example("windmill")
    out = os.path.join(TMP, "mat.glb")
    run("glb_edit.py", "set-material", src, "--material", "mat_0", "--base-color", "#ff0000", "--metallic", "0.9", "--out", out, expect=0)
    m = G.load(out).gltf["materials"][0]["pbrMetallicRoughness"]
    assert m["metallicFactor"] == 0.9 and abs(m["baseColorFactor"][0] - 1.0) < 1e-6 and m["baseColorFactor"][1] == 0.0
    r = run("glb_edit.py", "set-material", src, "--material", "mat_0", "--out", os.path.join(TMP, "z.glb"))
    assert r.returncode == 2 and "nothing to change" in r.stderr


@test
def t16_change_log_snapshot_revert_and_safety():
    d = os.path.join(TMP, "logtest")
    os.makedirs(d)
    p = os.path.join(d, "m.glb")
    shutil.copy(build_example("tentacle"), p)
    sha0 = G.sha256_file(p)
    r1 = json.loads(run("glb_edit.py", "set-material", p, "--material", "mat_0", "--roughness", "0.1", "--in-place", "--reason", "user asked", expect=0).stdout)
    r2 = json.loads(run("glb_edit.py", "set-material", p, "--material", "mat_0", "--roughness", "0.9", "--in-place", "--reason", "second", expect=0).stdout)
    assert r1["change_id"] == "0001" and r2["change_id"] == "0002"
    sha2 = G.sha256_file(p)
    assert sha2 != sha0
    # reverting an older change without --force must be refused and must not touch the file
    r = run("change_log.py", "revert", p, "--id", "0001")
    assert r.returncode == 2 and "--force" in r.stderr and G.sha256_file(p) == sha2
    # latest revert works and restores the exact previous bytes
    run("change_log.py", "revert", p, expect=0)
    assert G.load(p).gltf["materials"][0]["pbrMetallicRoughness"]["roughnessFactor"] == 0.1
    run("change_log.py", "revert", p, expect=0)
    assert G.sha256_file(p) == sha0  # bit-identical to the original
    r = run("change_log.py", "revert", p)
    assert r.returncode == 2 and "nothing to revert" in r.stderr
    lst = run("change_log.py", "list", p, expect=0).stdout
    assert lst.count("reverted") == 2
    # file edited outside the log is protected
    run("glb_edit.py", "set-material", p, "--material", "mat_0", "--roughness", "0.3", "--in-place", expect=0)
    with open(p, "ab") as f:
        f.write(b"\0\0\0\0")
    r = run("change_log.py", "revert", p)
    assert r.returncode == 2 and "outside this log" in r.stderr
    run("change_log.py", "revert", p, "--force", expect=0)
    assert G.sha256_file(p) == sha0


@test
def t17_edit_safety_rules():
    os.makedirs(os.path.join(TMP, "fresh"), exist_ok=True)
    src = os.path.join(TMP, "fresh", "t.glb")
    shutil.copy(build_example("tentacle"), src)
    r = run("glb_edit.py", "fix-bounds", src)
    assert r.returncode == 2 and "choose where to write" in r.stderr
    r = run("glb_edit.py", "fix-bounds", src, "--out", src)
    assert r.returncode == 2
    before = G.sha256_file(src)
    r = run("glb_edit.py", "set-material", src, "--material", "mat_0", "--roughness", "0.2", "--dry-run", expect=0)
    assert json.loads(r.stdout)["dry_run"] and G.sha256_file(src) == before
    r = json.loads(run("glb_edit.py", "normalize-weights", src, "--in-place", expect=0).stdout)
    assert r.get("written") is False  # no-op repair writes nothing and takes no snapshot
    assert not os.path.exists(os.path.join(os.path.dirname(src), ".3dws"))


def _gltf_embedded(glb_path, out_path, with_external=False):
    doc = G.load(glb_path)
    g = json.loads(json.dumps(doc.gltf))
    if with_external:
        open(out_path.replace(".gltf", ".bin"), "wb").write(bytes(doc.bin))
        g["buffers"] = [{"uri": os.path.basename(out_path).replace(".gltf", ".bin"), "byteLength": len(doc.bin)}]
    else:
        g["buffers"] = [{"uri": "data:application/octet-stream;base64," + base64.b64encode(bytes(doc.bin)).decode(), "byteLength": len(doc.bin)}]
    json.dump(g, open(out_path, "w"))


@test
def t18_gltf_text_variants_load_and_convert():
    src = build_example("windmill")
    for ext, flag in (("emb", False), ("ext", True)):
        p = os.path.join(TMP, f"v_{ext}.gltf")
        _gltf_embedded(src, p, flag)
        rep = json.loads(run("glb_inspect.py", p, "--json", expect=0).stdout)
        assert rep["totals"]["triangles_unique_meshes"] > 0
        codes, d, rc = issues(p)
        assert rc == 0, d["issues"]
        out = os.path.join(TMP, f"conv_{ext}.glb")
        run("glb_edit.py", "rename-animation", p, "--from", "spin", "--to", "rotate", "--out", out, expect=0)
        assert G.load(out).source_format == "glb"
        r = run("glb_edit.py", "fix-bounds", p, "--in-place")
        assert r.returncode == 2 and "silently convert" in r.stderr


def _png(w, h, rgb):
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))

    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


@test
def t19_gltf_with_external_image_reports_dimensions():
    doc = G.load(build_example("windmill"))
    g = json.loads(json.dumps(doc.gltf))
    g["buffers"] = [{"uri": "data:application/octet-stream;base64," + base64.b64encode(bytes(doc.bin)).decode(), "byteLength": len(doc.bin)}]
    g["images"] = [{"uri": "tex.png"}]
    g["samplers"] = [{}]
    g["textures"] = [{"source": 0, "sampler": 0}]
    g["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"] = {"index": 0}
    open(os.path.join(TMP, "tex.png"), "wb").write(_png(64, 32, (255, 0, 0)))
    p = os.path.join(TMP, "withtex.gltf")
    json.dump(g, open(p, "w"))
    rep = json.loads(run("glb_inspect.py", p, "--json", expect=0).stdout)
    assert rep["textures"]["images"][0]["dimensions"] == [64, 32]
    assert rep["textures"]["gpu_mb_estimate_uncompressed"] > 0
    codes, d, rc = issues(p)
    assert rc == 0, d["issues"]


@test
def t20_bad_inputs_fail_cleanly():
    for args in (["glb_inspect.py", "/nonexistent.glb"], ["glb_validate.py", "/nonexistent.glb"], ["glb_edit.py", "prune", "/nonexistent.glb", "--out", "/tmp/x.glb"]):
        r = run(*args)
        assert r.returncode == 2 and r.stderr.startswith("ERROR:") and "Traceback" not in r.stderr, (args, r.stderr)
    junk = os.path.join(TMP, "junk.glb")
    open(junk, "wb").write(b"not a model at all")
    r = run("glb_inspect.py", junk)
    assert r.returncode == 2 and "Traceback" not in r.stderr
    good = open(build_example("windmill"), "rb").read()
    trunc = os.path.join(TMP, "trunc.glb")
    open(trunc, "wb").write(good[: len(good) // 2])
    r = run("glb_validate.py", trunc)
    assert r.returncode == 2 and "truncated" in r.stderr.lower()
    r = run("glb_build_rig.py", os.path.join(TMP, "nospec.json"), "-o", os.path.join(TMP, "x.glb"))
    assert r.returncode == 2 and "Traceback" not in r.stderr


@test
def t21_builder_rejects_bad_specs_with_clear_messages():
    base = json.load(open(os.path.join(ROOT, "assets", "examples", "robot-arm.spec.json")))
    cases = {
        "unknown shape": (lambda s: s["parts"][0].update(shape="torus"), "unknown shape"),
        "unknown parent": (lambda s: s["joints"][1].update(parent="ghost"), "unknown parent"),
        "two roots in skin mode": (lambda s: s["joints"][1].update(parent=None), "exactly one root"),
        "cycle": (lambda s: (s["joints"][0].update(parent="claw_r")), "cycle"),
        "duplicate track": (lambda s: s["animations"][0]["tracks"].append(dict(s["animations"][0]["tracks"][0])), "one channel per node+path"),
        "unknown joint in track": (lambda s: s["animations"][0]["tracks"][0].update(joint="nope"), "unknown joint"),
    }
    for label, (mut, msg) in cases.items():
        s = json.loads(json.dumps(base))
        mut(s)
        p = os.path.join(TMP, "badspec.json")
        json.dump(s, open(p, "w"))
        r = run("glb_build_rig.py", p, "--check")
        assert r.returncode == 2 and msg in r.stderr and "Traceback" not in r.stderr, (label, r.stderr)


@test
def t22_missing_capabilities_fail_with_instructions():
    # simulate no ffmpeg + no OpenCV, and no Pillow, without touching the real environment
    blk = os.path.join(TMP, "blockers")
    for m in ("cv2", "PIL"):
        os.makedirs(os.path.join(blk, m), exist_ok=True)
        open(os.path.join(blk, m, "__init__.py"), "w").write("raise ImportError('blocked for test')\n")
    video = os.path.join(TMP, "dummy.mp4")
    open(video, "wb").write(b"\0" * 64)
    r = run("extract_frames.py", video, "--out", os.path.join(TMP, "fr"), env={"PATH": "/nonexistent", "PYTHONPATH": blk})
    assert r.returncode == 3 and "CAPABILITY MISSING" in r.stderr and "ask the user for" in r.stderr.lower()
    img = os.path.join(TMP, "i.png")
    open(img, "wb").write(_png(8, 8, (1, 2, 3)))
    r = run("compare_images.py", img, img, env={"PYTHONPATH": blk})
    assert r.returncode == 3 and "Pillow" in r.stderr and "checklist" in r.stderr
    r = run("capture.py", build_example("windmill"), "--out", os.path.join(TMP, "shots_none"), env={"THREEDWS_NO_BROWSER": "1", "PATH": "/nonexistent", "PYTHONPATH": blk})
    assert r.returncode == 3 and "could not render" in r.stderr and "screenshot" in r.stderr
    d = json.loads(run("env_check.py", "--json", "--no-network", env={"THREEDWS_NO_BROWSER": "1", "PATH": "/nonexistent"}, expect=0).stdout)
    assert d["capabilities"]["headless_render"]["available"] is False


@test
def t23_env_check_output():
    d = json.loads(run("env_check.py", "--json", "--no-network", expect=0).stdout)
    assert d["capabilities"]["glb_inspect_edit_validate"]["available"] is True
    assert "video_frames" in d["capabilities"] and "headless_render" in d["capabilities"]
    r = run("env_check.py", "--no-network", env={"PATH": "/nonexistent"}, expect=0)
    assert "[NO ] video_frames" in r.stdout or "[YES] video_frames via opencv" in r.stdout
    assert "fallback:" in r.stdout


@test
def t24_extract_frames_real_video():
    if not shutil.which("ffmpeg"):
        raise SkipTest("ffmpeg not installed")
    vid = os.path.join(TMP, "v.mp4")
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=duration=4:size=320x180:rate=25", vid], check=True)
    out = os.path.join(TMP, "frames")
    m = json.loads(run("extract_frames.py", vid, "--out", out, "--count", "6", expect=0).stdout)
    assert len(m["frames"]) == 6 and abs(m["video"]["duration_s"] - 4.0) < 0.1
    assert all(os.path.getsize(os.path.join(out, f["file"])) > 500 for f in m["frames"])
    times = [f["time_s"] for f in m["frames"]]
    assert times == sorted(times) and 0 < times[0] < 1 and times[-1] < 4
    r = run("extract_frames.py", vid, "--out", out, "--count", "999")
    assert r.returncode == 2
    r = run("extract_frames.py", "/nope.mp4", "--out", out)
    assert r.returncode == 2
    img = _png(4, 4, (9, 9, 9))
    p = os.path.join(TMP, "still.png")
    open(p, "wb").write(img)
    assert "already an image" in run("extract_frames.py", p, expect=0).stdout


@test
def t25_compare_images_metrics_behave():
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        raise SkipTest("Pillow not installed")

    def mk(path, col, shift=0, shape="ellipse"):
        im = Image.new("RGB", (400, 300), (240, 240, 240))
        d = ImageDraw.Draw(im)
        getattr(d, shape)((120 + shift, 70, 280 + shift, 230), fill=col)
        im.save(path)
    mk(os.path.join(TMP, "a.png"), (200, 60, 60))
    mk(os.path.join(TMP, "b.png"), (200, 60, 60))
    mk(os.path.join(TMP, "c.png"), (200, 60, 60), shift=70)
    mk(os.path.join(TMP, "d.png"), (60, 60, 200))

    def metrics(x):
        return json.loads(run("compare_images.py", os.path.join(TMP, "a.png"), os.path.join(TMP, x), "--json", expect=0).stdout)
    same, shifted, recolor = metrics("b.png"), metrics("c.png"), metrics("d.png")
    assert same["silhouette_iou"] == 1.0 and same["ssim_gray"] > 0.99 and same["mean_color_delta"] == 0
    assert shifted["silhouette_iou"] < 0.5 and shifted["ssim_gray"] < same["ssim_gray"]
    assert recolor["silhouette_iou"] > 0.95 and recolor["mean_color_delta"] > 100 and recolor["palette"]["histogram_intersection"] < 0.2
    assert "Supporting metrics only" in same["disclaimer"]
    noisy = Image.new("RGB", (400, 300))
    dn = ImageDraw.Draw(noisy)
    for x in range(0, 400, 20):
        for y in range(0, 300, 20):
            dn.rectangle((x, y, x + 19, y + 19), fill=(30, 30, 30) if (x // 20 + y // 20) % 2 else (225, 225, 225))
    noisy.save(os.path.join(TMP, "n.png"))
    w = json.loads(run("compare_images.py", os.path.join(TMP, "n.png"), os.path.join(TMP, "a.png"), "--json", expect=0).stdout)
    assert any("not uniform" in x for x in w["warnings"])


@test
def t26_capture_fails_honestly_without_three():
    """Needs a browser. Without network/local three the viewer cannot start: capture must say so, not pretend."""
    sys.path.insert(0, S)
    from env_check import find_browser
    if not find_browser():
        raise SkipTest("no browser available")
    out = os.path.join(TMP, "shots")
    r = run("capture.py", build_example("windmill"), "--out", out, "--views", "front", "--timeout", "14", "--size", "320x240",
            "--three-base", "http://127.0.0.1:9/nothing/")
    m = json.loads(r.stdout)
    assert m["verified_visually"] is False and r.returncode == 2 and "Do not claim a visual check" in m["advice"]


@test
def t31_still_captures_fixed_viewpoints():
    """still.py: reproducible shots from a page WITH the canonical still mode (any browser engine)."""
    sys.path.insert(0, S)
    from env_check import find_browser
    if not find_browser():
        raise SkipTest("no browser available")
    good = os.path.join(TMP, "still_good")
    os.makedirs(good, exist_ok=True)
    with open(os.path.join(good, "index.html"), "w", encoding="utf-8") as f:
        f.write("""<!doctype html><html><body style="margin:0;background:#123">
<script>
const q = new URLSearchParams(location.search);
if (q.get('still') === '1') document.body.style.background = '#123';
const c = document.createElement('canvas'); c.width = 320; c.height = 240;
const x = c.getContext('2d');
for (let i = 0; i < 400; i++) { // detail like a real scene: keeps the PNG well above the no-PIL size floor
  x.fillStyle = 'hsl(' + (i * 7 % 360) + ',60%,' + (30 + (i % 5) * 10) + '%)';
  x.fillRect((i * 37) % 300, (i * 53) % 200, 12 + (i % 9), 8 + (i % 7));
}
document.body.appendChild(c);
window.__READY = true;
</script></body></html>""")
    out = os.path.join(TMP, "shots_still")
    r = run("still.py", "--root", good, "--view", "front=?cx=1", "--view", "back=?cx=-1", "--out", out,
            "--size", "320x240", "--timeout", "12")
    m = json.loads(r.stdout)
    assert m["verified_visually"] is True and r.returncode == 0, m
    assert len(m["shots"]) == 2 and all(os.path.isfile(s["file"]) for s in m["shots"]), m


@test
def t32_still_without_handshake_fails_honestly():
    """A page with no still mode must NOT yield a claimed shot (needs the wait_for_function engine)."""
    sys.path.insert(0, S)
    from env_check import find_browser
    if not find_browser():
        raise SkipTest("no browser available")
    try:
        import playwright  # noqa: F401
    except ImportError:
        raise SkipTest("playwright not installed: the CLI engine cannot detect a missing __READY")
    bad = os.path.join(TMP, "still_bad")
    os.makedirs(bad, exist_ok=True)
    with open(os.path.join(bad, "index.html"), "w", encoding="utf-8") as f:
        f.write("<!doctype html><html><body style='background:#123'>no still mode here</body></html>")
    r2 = run("still.py", "--root", bad, "--view", "front=?cx=1", "--out", os.path.join(TMP, "shots_still_bad"),
             "--size", "320x240", "--timeout", "4", expect=2)
    m2 = json.loads(r2.stdout)
    assert m2["verified_visually"] is False and "still mode" in m2["advice"], m2


@test
def t33_search_refs_downloads_and_fails_honestly():
    """search_refs.py: downloads URL lists into views.json; without network it says so, it does not pretend."""
    import http.server as hs
    import threading

    def noisy_png(w, h, seed):
        raw = bytearray()
        v = seed & 0xFF
        for y in range(h):
            raw.append(0)  # filter none
            for x in range(w * 3):
                v = (v * 1103515245 + 12345) & 0x7FFFFFFF
                raw.append((v >> 16) & 0xFF)

        def chunk(tag, data):
            body = tag + data
            return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
        ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))

    served = {"a.png": noisy_png(256, 256, 7), "b.png": noisy_png(256, 256, 99),
              "page.html": b"<html><body>" + b"not an image " * 400 + b"</body></html>"}

    class H(hs.BaseHTTPRequestHandler):
        def do_GET(self):
            name = self.path.lstrip("/")
            if name in served:
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.end_headers()
                self.wfile.write(served[name])
            else:
                self.send_error(404)

        def log_message(self, *a):
            pass

    srv = hs.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        port = srv.server_address[1]
        urls_file = os.path.join(TMP, "found.txt")
        with open(urls_file, "w", encoding="utf-8") as f:
            f.write(f"http://127.0.0.1:{port}/a.png\nnot a url\n"
                    f"http://127.0.0.1:{port}/b.png\nhttp://127.0.0.1:{port}/page.html\n")
        out = os.path.join(TMP, "refs_silla_vistas")
        r = run("search_refs.py", "--urls-file", urls_file, "--out", out)
        m = json.loads(r.stdout)
        assert m["saved"] == 2 and r.returncode == 0, m
        man = json.loads(open(os.path.join(out, "views.json"), encoding="utf-8").read())
        assert [v["file"] for v in man["views"]] == ["view01.png", "view02.png"], man
        assert os.path.getsize(os.path.join(out, "view01.png")) > 2048
        # an HTML error page is not an image: it must be skipped, never saved with an image extension
        assert not [f for f in os.listdir(out) if f.startswith("view03")], os.listdir(out)
        # genre presets expand into the real queries of their sub-presets
        sys.path.insert(0, S)
        import search_refs
        assert len(search_refs.get_game_queries("zombie_game")) > len(search_refs.get_game_queries("zombie"))
        assert "zombie front view" in search_refs.get_game_queries("zombie_game")
        # search against an unreachable host: exit 3 with the honest fallback, no fabricated files
        r2 = run("search_refs.py", "--query", "silla gamer", "--out", os.path.join(TMP, "refs_none"),
                 "--timeout", "4", expect=3, env={"THREEDWS_DDG_HOST": "http://127.0.0.1:9"})
        assert ("could not reach the network" in r2.stderr or "could not search for reference images" in r2.stderr), r2.stderr
        assert not os.path.isdir(os.path.join(TMP, "refs_none")) or not os.listdir(os.path.join(TMP, "refs_none"))
    finally:
        srv.shutdown()
    # usage errors exit 2 with a clear message
    r3 = run("search_refs.py", "--out", os.path.join(TMP, "refs_x"), expect=2)
    assert "pass --query" in r3.stderr, r3.stderr


@test
def t27_viewer_html_static_checks():
    html = open(os.path.join(ROOT, "assets", "viewer-template.html"), encoding="utf-8").read()
    for needle in ("importmap", "GLTFLoader", "AnimationMixer", "prefers-reduced-motion", "window.__READY", "WebGL is not available",
                   "morphTargetInfluences", "SkeletonHelper", "three_base", "DRACOLoader", "MeshoptDecoder", "KTX2Loader", "aria-label"):
        assert needle in html, needle
    assert html.count("<script") == html.count("</script>")
    if not shutil.which("node"):
        raise SkipTest("node not installed: JS syntax not checked (HTML needles checked)")
    mods = re.findall(r'<script type="module">(.*?)</script>', html, re.S)
    classic = re.findall(r"<script>(.*?)</script>", html, re.S)
    assert len(mods) == 1 and len(classic) == 1
    for name, code, ext in (("mod", mods[0], ".mjs"), ("classic", classic[0], ".js")):
        p = os.path.join(TMP, "viewer_" + name + ext)
        open(p, "w").write(code)
        r = subprocess.run(["node", "--check", p], capture_output=True, text=True)
        assert r.returncode == 0, (name, r.stderr)


@test
def t28_skill_structure_and_portability():
    md = open(os.path.join(ROOT, "SKILL.md"), encoding="utf-8").read()
    m = re.match(r"^---\n(.*?)\n---\n", md, re.S)
    assert m, "frontmatter missing"
    fm = {}
    for line in m.group(1).splitlines():
        if ":" in line and not line.startswith(" "):
            k, v = line.split(":", 1)
            fm[k.strip()] = v.strip()
    assert set(fm) <= {"name", "description", "license", "allowed-tools", "metadata", "compatibility"}, set(fm)
    assert fm["name"] == "3d-web-studio" == os.path.basename(ROOT) or fm["name"] == "3d-web-studio"
    assert re.match(r"^[a-z0-9-]+$", fm["name"])
    assert 0 < len(fm["description"]) <= 1024, len(fm["description"])
    assert "<" not in fm["description"] and ">" not in fm["description"]
    desc = fm["description"].lower()
    for kw in ("diseño 3d", "huesos", "glb", "three.js", "animations", "reconstruir"):
        assert kw in desc, kw
    assert len(fm.get("compatibility", "")) <= 500
    assert md.count("\n") < 500, "SKILL.md too long"
    # every reference file exists and is linked from SKILL.md; every link target exists
    refs = sorted(os.listdir(os.path.join(ROOT, "references")))
    for r in refs:
        assert f"references/{r}" in md, f"{r} not routed from SKILL.md"
    for link in set(re.findall(r"`(references/[\w.-]+\.md)`", md)):
        assert os.path.isfile(os.path.join(ROOT, link)), link
    for script in set(re.findall(r"`(\w+\.py)", md)):
        assert os.path.isfile(os.path.join(S, script)), script
    assert len([p for p in os.walk(ROOT) for f in p[2] if f == "SKILL.md" and "evals" not in p[0]]) == 1
    # references mention only scripts that exist
    for r in refs:
        txt = open(os.path.join(ROOT, "references", r), encoding="utf-8").read()
        for script in set(re.findall(r"(?:scripts/)?\b((?:glb_\w+|extract_frames|compare_images|change_log|env_check|capture)\.py)", txt)):
            assert os.path.isfile(os.path.join(S, script)), (r, script)
        assert "contents" in txt[:400].lower() or "Contents" in txt[:400], f"{r} lacks a contents line"
    for name in ("README.es.md", "TESTING.md"):
        assert os.path.isfile(os.path.join(ROOT, name)), name
    for ex in os.listdir(os.path.join(ROOT, "assets", "examples")):
        json.load(open(os.path.join(ROOT, "assets", "examples", ex)))


@test
def t29_core_scripts_use_only_the_standard_library_and_have_help():
    std = set(sys.stdlib_module_names)
    local = {"_glb", "change_log", "env_check"}
    optional_allowed = {"extract_frames.py": {"cv2"}, "compare_images.py": {"PIL"}, "capture.py": {"playwright", "PIL"}, "still.py": {"playwright", "PIL"}, "search_refs.py": set(), "game_smoke_test.py": {"playwright"}, "game_smoke_test_real.py": {"playwright"}, "env_check.py": set()}
    for f in sorted(os.listdir(S)):
        if not f.endswith(".py"):
            continue
        tree = ast.parse(open(os.path.join(S, f), encoding="utf-8").read())
        mods = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                mods |= {a.name.split(".")[0] for a in n.names}
            elif isinstance(n, ast.ImportFrom) and n.module:
                mods.add(n.module.split(".")[0])
        extra = mods - std - local - optional_allowed.get(f, set())
        assert not extra, (f, extra)
        if f != "_glb.py":
            r = run(f, "--help")
            assert r.returncode == 0 and "usage" in r.stdout.lower(), (f, r.stderr)
        subprocess.run([PY, "-m", "py_compile", os.path.join(S, f)], check=True)
    # the core (inspect/validate/edit/build/log) must not need optional libs at all
    for f in ("glb_inspect.py", "glb_validate.py", "glb_edit.py", "glb_build_rig.py", "change_log.py", "_glb.py"):
        src = open(os.path.join(S, f), encoding="utf-8").read()
        assert "import PIL" not in src and "import numpy" not in src and "import cv2" not in src, f


@test
def t35_game_smoke_test_real_structural():
    """game_smoke_test_real.py: structural validation of the real Playwright test."""
    if not shutil.which("npx"):
        raise SkipTest("npx not installed")
    try:
        subprocess.run(["npx", "playwright", "--version"], capture_output=True, check=True, timeout=10)
    except Exception:
        raise SkipTest("playwright not installed")
    # Verify the test file has the right structure
    r = run("game_smoke_test_real.py", "--help", expect=2)
    assert "Game smoke test" in r.stderr or "usage" in r.stderr.lower(), r.stderr
    # Check that the test file imports correctly
    r = run("game_smoke_test_real.py", "--url", "http://localhost:8099", "--duration", "1", "--headless", expect=3)
    # Should fail with missing playwright or connection refused, not with import errors
    assert "playwright not installed" in r.stderr.lower() or "connection refused" in r.stderr.lower() or "import" not in r.stderr.lower(), r.stderr


@test
def t30_core_runs_with_optional_libs_blocked():
    blk = os.path.join(TMP, "blockers2")
    for m in ("PIL", "numpy", "cv2", "playwright"):
        os.makedirs(os.path.join(blk, m), exist_ok=True)
        open(os.path.join(blk, m, "__init__.py"), "w").write("raise ImportError('blocked')\n")
    env = {"PYTHONPATH": blk, "PATH": "/nonexistent"}
    out = os.path.join(TMP, "blocked_build.glb")
    run("glb_build_rig.py", os.path.join(ROOT, "assets", "examples", "robot-arm.spec.json"), "-o", out, env=env, expect=0)
    run("glb_validate.py", out, env=env, expect=0)
    run("glb_inspect.py", out, env=env, expect=0)
    run("glb_edit.py", "fix-bounds", out, "--dry-run", env=env, expect=0)


if __name__ == "__main__":
    width = max(len(n) for n, _, _ in RESULTS)
    fails = 0
    for n, st, info in RESULTS:
        print(f"{st:<5} {n:<{width}} {info.splitlines()[-1] if st == 'SKIP' else ''}")
        if st == "FAIL":
            fails += 1
            print("      " + info.replace("\n", "\n      "))
    passed = sum(1 for _, s, _ in RESULTS if s == "PASS")
    skipped = [n for n, s, _ in RESULTS if s == "SKIP"]
    print(f"\n{passed} passed, {fails} failed, {len(skipped)} skipped ({', '.join(skipped) if skipped else 'none'})")
    shutil.rmtree(TMP, ignore_errors=True)
    sys.exit(1 if fails else 0)
