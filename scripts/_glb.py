#!/usr/bin/env python3
"""_glb.py - minimal glTF 2.0 / GLB reader and writer. Python standard library only.

Shared by the other scripts in this folder. Not meant to be run directly.

Conventions
- Matrices are flat lists of 16 floats in column-major order (same as glTF).
- Quaternions are (x, y, z, w).
- read_accessor() returns a list of scalars for SCALAR accessors and a list of
  tuples for everything else.
- Any user-facing problem raises GlbError with a message that says what is wrong.
"""
import base64
import hashlib
import json
import math
import os
import struct
import sys
import urllib.parse

try:  # let `| head` work without a BrokenPipe traceback (POSIX only)
    import signal
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)
except (ImportError, AttributeError, ValueError):
    pass

GLB_MAGIC = 0x46546C67  # 'glTF'
CH_JSON = 0x4E4F534A
CH_BIN = 0x004E4942

# componentType -> (struct format, byte size, divisor used when normalized)
COMP = {
    5120: ("b", 1, 127.0),
    5121: ("B", 1, 255.0),
    5122: ("h", 2, 32767.0),
    5123: ("H", 2, 65535.0),
    5125: ("I", 4, None),
    5126: ("f", 4, None),
}
NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}
MIME_BY_EXT = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
               ".webp": "image/webp", ".ktx2": "image/ktx2"}


class GlbError(Exception):
    """User-facing error: the message should explain the problem and, if possible, the fix."""


def eprint(*a):
    print(*a, file=sys.stderr)


def die(msg, code=2):
    eprint("ERROR: " + str(msg))
    sys.exit(code)


class Doc:
    def __init__(self, gltf, binary=b"", path=None, source_format="glb", notes=None, multi_buffer=False):
        self.gltf = gltf
        self.bin = bytearray(binary)
        self.path = path
        self.source_format = source_format
        self.notes = notes or []
        self.multi_buffer = multi_buffer


# --------------------------------------------------------------------------- loading
def _read_uri(uri, base_dir):
    if uri.startswith("data:"):
        try:
            header, payload = uri.split(",", 1)
        except ValueError:
            raise GlbError("Malformed data URI in glTF.")
        if ";base64" in header:
            return base64.b64decode(payload)
        return urllib.parse.unquote_to_bytes(payload)
    if "://" in uri:
        raise GlbError(f"Remote URI not supported offline: {uri[:80]}")
    p = os.path.join(base_dir, urllib.parse.unquote(uri))
    if not os.path.isfile(p):
        raise GlbError(f"External file referenced by the glTF is missing: {p}")
    with open(p, "rb") as f:
        return f.read()


def _merge_gltf_buffers(gltf, base_dir, notes):
    """Merge all external/data-URI buffers (and image files) into a single binary blob."""
    merged = bytearray()
    offsets = []
    for b in gltf.get("buffers", []):
        if "uri" not in b:
            raise GlbError("A buffer in this .gltf has no uri.")
        blob = _read_uri(b["uri"], base_dir)
        merged.extend(b"\0" * (-len(merged) % 4))
        offsets.append(len(merged))
        merged.extend(blob)
    for bv in gltf.get("bufferViews", []):
        bi = bv.get("buffer", 0)
        bv["byteOffset"] = bv.get("byteOffset", 0) + (offsets[bi] if bi < len(offsets) else 0)
        bv["buffer"] = 0
    for img in gltf.get("images", []):
        if "uri" in img:
            try:
                data = _read_uri(img["uri"], base_dir)
            except GlbError as e:
                notes.append(f"Image left as external reference: {e}")
                continue
            ext = os.path.splitext(img["uri"].split("?")[0])[1].lower()
            mime = img.get("mimeType") or MIME_BY_EXT.get(ext)
            if img["uri"].startswith("data:"):
                mime = mime or img["uri"][5:].split(";")[0]
            merged.extend(b"\0" * (-len(merged) % 4))
            gltf.setdefault("bufferViews", []).append(
                {"buffer": 0, "byteOffset": len(merged), "byteLength": len(data)})
            merged.extend(data)
            img["bufferView"] = len(gltf["bufferViews"]) - 1
            if mime:
                img["mimeType"] = mime
            del img["uri"]
    gltf["buffers"] = [{"byteLength": len(merged)}] if merged else []
    return bytes(merged)


def load(path):
    """Load a .glb or .gltf file into a Doc. External resources are merged into one buffer."""
    if not os.path.isfile(path):
        raise GlbError(f"File not found: {path}")
    with open(path, "rb") as f:
        raw = f.read()
    notes = []
    if raw[:4] == b"glTF":
        if len(raw) < 20:
            raise GlbError("File is too small to be a valid GLB.")
        _, version, length = struct.unpack_from("<III", raw, 0)
        if version != 2:
            raise GlbError(f"Only glTF 2.0 is supported (file declares version {version}).")
        if length != len(raw):
            notes.append(f"GLB header length ({length}) differs from file size ({len(raw)}).")
        off, gltf, binary = 12, None, b""
        while off + 8 <= len(raw):
            clen, ctype = struct.unpack_from("<II", raw, off)
            off += 8
            chunk = raw[off:off + clen]
            if len(chunk) < clen:
                raise GlbError("GLB is truncated (a chunk is shorter than declared).")
            if ctype == CH_JSON and gltf is None:
                try:
                    gltf = json.loads(chunk.decode("utf-8"))
                except ValueError as e:
                    raise GlbError(f"GLB JSON chunk is not valid JSON: {e}")
            elif ctype == CH_BIN and not binary:
                binary = chunk
            off += clen
        if gltf is None:
            raise GlbError("GLB has no JSON chunk.")
        multi = len(gltf.get("buffers", [])) > 1
        if multi:
            notes.append("File has several buffers (e.g. a meshopt fallback). Geometry reading/editing may be incomplete.")
        return Doc(gltf, binary, path, "glb", notes, multi)
    stripped = raw.lstrip()[:1]
    if path.lower().endswith(".gltf") or stripped == b"{":
        try:
            gltf = json.loads(raw.decode("utf-8"))
        except ValueError as e:
            raise GlbError(f"Not valid glTF JSON: {e}")
        binary = _merge_gltf_buffers(gltf, os.path.dirname(os.path.abspath(path)), notes)
        notes.append("Source was .gltf; resources were merged. Saving always writes a .glb.")
        return Doc(gltf, binary, path, "gltf", notes)
    raise GlbError("Unrecognized format. Expected .glb or .gltf (convert FBX/OBJ/USD to glTF first, see references/tool-routing.md).")


def save(doc, path):
    """Write the Doc as a .glb (atomic: temp file then rename)."""
    if doc.multi_buffer:
        raise GlbError("Refusing to save: the file has several buffers, which this tool would collapse and corrupt. Use gltf-transform or Blender for this file.")
    g = doc.gltf
    binb = bytes(doc.bin)
    if binb:
        g["buffers"] = [{"byteLength": len(binb)}]
    else:
        g.pop("buffers", None)
    js = json.dumps(g, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    js += b" " * (-len(js) % 4)
    binb += b"\0" * (-len(binb) % 4)
    total = 12 + 8 + len(js) + (8 + len(binb) if binb else 0)
    out = bytearray(struct.pack("<III", GLB_MAGIC, 2, total))
    out += struct.pack("<II", len(js), CH_JSON) + js
    if binb:
        out += struct.pack("<II", len(binb), CH_BIN) + binb
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(out)
    os.replace(tmp, path)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


# --------------------------------------------------------------------------- accessors
def _acc(doc, idx):
    try:
        acc = doc.gltf["accessors"][idx]
    except (KeyError, IndexError, TypeError):
        raise GlbError(f"accessor {idx} does not exist")
    if acc.get("componentType") not in COMP or acc.get("type") not in NCOMP:
        raise GlbError(f"accessor {idx} has an invalid componentType/type")
    return acc


def accessor_layout(doc, idx):
    """Return (base_offset, stride, elem_size, n_components, fmt, norm_div) for an accessor with a bufferView."""
    acc = _acc(doc, idx)
    fmt, size, div = COMP[acc["componentType"]]
    n = NCOMP[acc["type"]]
    try:
        bv = doc.gltf["bufferViews"][acc["bufferView"]]
    except (KeyError, IndexError):
        raise GlbError(f"accessor {idx} points to a missing bufferView")
    base = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    elem = size * n
    stride = bv.get("byteStride") or elem
    return base, stride, elem, n, fmt, div


def read_accessor(doc, idx):
    acc = _acc(doc, idx)
    fmt, size, div = COMP[acc["componentType"]]
    n = NCOMP[acc["type"]]
    count = acc.get("count", 0)
    if "bufferView" in acc:
        base, stride, elem, _, _, _ = accessor_layout(doc, idx)
        end = base + (count - 1) * stride + elem if count else base
        if end > len(doc.bin):
            raise GlbError(f"accessor {idx} reads past the end of the binary buffer")
        st = struct.Struct("<" + fmt * n)
        out = [st.unpack_from(doc.bin, base + i * stride) for i in range(count)]
    else:
        out = [(0,) * n for _ in range(count)]
    sp = acc.get("sparse")
    if sp:
        out = [list(t) for t in out]
        ib = doc.gltf["bufferViews"][sp["indices"]["bufferView"]]
        vb = doc.gltf["bufferViews"][sp["values"]["bufferView"]]
        ifmt, isz, _ = COMP[sp["indices"]["componentType"]]
        ioff = ib.get("byteOffset", 0) + sp["indices"].get("byteOffset", 0)
        voff = vb.get("byteOffset", 0) + sp["values"].get("byteOffset", 0)
        st = struct.Struct("<" + fmt * n)
        for k in range(sp["count"]):
            (ix,) = struct.unpack_from("<" + ifmt, doc.bin, ioff + k * isz)
            out[ix] = list(st.unpack_from(doc.bin, voff + k * size * n))
        out = [tuple(t) for t in out]
    if acc.get("normalized") and div:
        out = [tuple(max(v / div, -1.0) for v in t) for t in out]
    if n == 1:
        return [t[0] for t in out]
    return out


def _pack(values, comp, type_, normalized=False):
    fmt, size, div = COMP[comp]
    n = NCOMP[type_]
    st = struct.Struct("<" + fmt * n)
    buf = bytearray()
    for v in values:
        t = (v,) if n == 1 and not isinstance(v, (tuple, list)) else tuple(v)
        if len(t) != n:
            raise GlbError(f"value {t} does not have {n} components")
        if normalized and div:
            lo = -div if fmt in "bh" else 0
            t = tuple(int(max(lo, min(div, round(x * div)))) for x in t)
        elif fmt != "f":
            t = tuple(int(x) for x in t)
        else:
            t = tuple(float(x) for x in t)
        buf += st.pack(*t)
    return bytes(buf)


def write_accessor_inplace(doc, idx, values):
    """Overwrite an existing accessor's data, honouring byteStride and normalization."""
    acc = _acc(doc, idx)
    if acc.get("sparse"):
        raise GlbError(f"accessor {idx} is sparse; in-place write is not supported")
    base, stride, elem, n, fmt, div = accessor_layout(doc, idx)
    if len(values) != acc["count"]:
        raise GlbError("in-place write needs the same element count")
    packed = _pack(values, acc["componentType"], acc["type"], acc.get("normalized", False))
    for i in range(acc["count"]):
        o = base + i * stride
        doc.bin[o:o + elem] = packed[i * elem:(i + 1) * elem]


def add_buffer_view(doc, data, target=None):
    doc.bin.extend(b"\0" * (-len(doc.bin) % 4))
    bv = {"buffer": 0, "byteOffset": len(doc.bin), "byteLength": len(data)}
    if target:
        bv["target"] = target
    doc.bin.extend(data)
    doc.gltf.setdefault("bufferViews", []).append(bv)
    return len(doc.gltf["bufferViews"]) - 1


def add_accessor(doc, values, comp, type_, target=None, minmax=False, normalized=False):
    data = _pack(values, comp, type_, normalized)
    bvi = add_buffer_view(doc, data, target)
    acc = {"bufferView": bvi, "componentType": comp, "type": type_, "count": len(values)}
    if normalized:
        acc["normalized"] = True
    if minmax and len(values):
        n = NCOMP[type_]
        cols = [[(v if n == 1 and not isinstance(v, (tuple, list)) else v[k]) for v in values] for k in range(n)]
        cast = float if comp == 5126 else int
        acc["min"] = [cast(min(c)) for c in cols]
        acc["max"] = [cast(max(c)) for c in cols]
    doc.gltf.setdefault("accessors", []).append(acc)
    return len(doc.gltf["accessors"]) - 1


# --------------------------------------------------------------------------- scene graph
def parent_map(doc):
    pm = {}
    for i, n in enumerate(doc.gltf.get("nodes", [])):
        for c in n.get("children", []):
            pm.setdefault(c, []).append(i)
    return pm  # child -> list of parents (should have length 1)


def scene_roots(doc):
    g = doc.gltf
    scenes = g.get("scenes", [])
    if scenes:
        si = g.get("scene", 0)
        if 0 <= si < len(scenes):
            return list(scenes[si].get("nodes", []))
    pm = parent_map(doc)
    return [i for i in range(len(g.get("nodes", []))) if i not in pm]


def node_name(doc, i):
    try:
        n = doc.gltf["nodes"][i]
    except (KeyError, IndexError):
        return f"<node {i}>"
    return n.get("name") or f"<node {i}>"


# --------------------------------------------------------------------------- math
IDENTITY = [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]


def mat_mul(a, b):
    out = [0.0] * 16
    for c in range(4):
        for r in range(4):
            out[c * 4 + r] = sum(a[k * 4 + r] * b[c * 4 + k] for k in range(4))
    return out


def mat_inverse(m):
    a = [[m[c * 4 + r] for c in range(4)] for r in range(4)]
    inv = [[1.0 if i == j else 0.0 for j in range(4)] for i in range(4)]
    for i in range(4):
        piv = max(range(i, 4), key=lambda r: abs(a[r][i]))
        if abs(a[piv][i]) < 1e-12:
            raise GlbError("singular matrix (a bone or node has zero scale)")
        a[i], a[piv] = a[piv], a[i]
        inv[i], inv[piv] = inv[piv], inv[i]
        d = a[i][i]
        a[i] = [x / d for x in a[i]]
        inv[i] = [x / d for x in inv[i]]
        for r in range(4):
            if r != i and a[r][i]:
                f = a[r][i]
                a[r] = [x - f * y for x, y in zip(a[r], a[i])]
                inv[r] = [x - f * y for x, y in zip(inv[r], inv[i])]
    return [inv[r][c] for c in range(4) for r in range(4)]


def mat_apply(m, p):
    x, y, z = p
    return (m[0] * x + m[4] * y + m[8] * z + m[12],
            m[1] * x + m[5] * y + m[9] * z + m[13],
            m[2] * x + m[6] * y + m[10] * z + m[14])


def quat_normalize(q):
    n = math.sqrt(sum(c * c for c in q))
    if n < 1e-12:
        return (0.0, 0.0, 0.0, 1.0)
    return tuple(c / n for c in q)


def quat_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def quat_from_axis_angle(axis, angle):
    ax, ay, az = axis
    n = math.sqrt(ax * ax + ay * ay + az * az)
    if n < 1e-12:
        return (0.0, 0.0, 0.0, 1.0)
    s = math.sin(angle / 2) / n
    return (ax * s, ay * s, az * s, math.cos(angle / 2))


def quat_from_euler_deg(x, y, z):
    """Intrinsic XYZ (same as three.js Euler 'XYZ'): q = qx * qy * qz."""
    d = math.pi / 180
    qx = quat_from_axis_angle((1, 0, 0), x * d)
    qy = quat_from_axis_angle((0, 1, 0), y * d)
    qz = quat_from_axis_angle((0, 0, 1), z * d)
    return quat_normalize(quat_mul(quat_mul(qx, qy), qz))


def quat_slerp(a, b, t):
    dot = sum(x * y for x, y in zip(a, b))
    if dot < 0:
        b = tuple(-x for x in b)
        dot = -dot
    if dot > 0.9995:
        return quat_normalize(tuple(x + t * (y - x) for x, y in zip(a, b)))
    th = math.acos(max(-1.0, min(1.0, dot)))
    s = math.sin(th)
    wa, wb = math.sin((1 - t) * th) / s, math.sin(t * th) / s
    return tuple(wa * x + wb * y for x, y in zip(a, b))


def quat_rotate(q, v):
    x, y, z, w = q
    vx, vy, vz = v
    # v' = v + 2w(q x v) + 2 q x (q x v)
    cx, cy, cz = y * vz - z * vy, z * vx - x * vz, x * vy - y * vx
    dx, dy, dz = y * cz - z * cy, z * cx - x * cz, x * cy - y * cx
    return (vx + 2 * (w * cx + dx), vy + 2 * (w * cy + dy), vz + 2 * (w * cz + dz))


def trs_matrix(t=(0, 0, 0), q=(0, 0, 0, 1), s=(1, 1, 1)):
    x, y, z, w = q
    xx, yy, zz = x * x, y * y, z * z
    xy, xz, yz = x * y, x * z, y * z
    wx, wy, wz = w * x, w * y, w * z
    return [
        (1 - 2 * (yy + zz)) * s[0], (2 * (xy + wz)) * s[0], (2 * (xz - wy)) * s[0], 0.0,
        (2 * (xy - wz)) * s[1], (1 - 2 * (xx + zz)) * s[1], (2 * (yz + wx)) * s[1], 0.0,
        (2 * (xz + wy)) * s[2], (2 * (yz - wx)) * s[2], (1 - 2 * (xx + yy)) * s[2], 0.0,
        t[0], t[1], t[2], 1.0,
    ]


def node_local_matrix(node):
    if "matrix" in node:
        return list(node["matrix"])
    return trs_matrix(node.get("translation", (0, 0, 0)), node.get("rotation", (0, 0, 0, 1)),
                      node.get("scale", (1, 1, 1)))


def world_matrices(doc, overrides=None):
    """World matrix for every node. `overrides` maps node index -> dict with optional
    translation/rotation/scale used instead of the stored values (for pose evaluation)."""
    nodes = doc.gltf.get("nodes", [])
    pm = parent_map(doc)
    cache = {}

    def local(i):
        n = dict(nodes[i])
        if overrides and i in overrides:
            n.pop("matrix", None)
            n.update(overrides[i])
        return node_local_matrix(n)

    def world(i, depth=0):
        if i in cache:
            return cache[i]
        if depth > 10000:
            raise GlbError("node hierarchy contains a cycle")
        m = local(i)
        parents = pm.get(i)
        if parents:
            m = mat_mul(world(parents[0], depth + 1), m)
        cache[i] = m
        return m

    return {i: world(i) for i in range(len(nodes))}
