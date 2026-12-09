# Game Assets Pipeline (Three.js + Rapier + glTF)

Contents: Asset Standards · glTF Extensions · Collision Shapes · LODs · Texture Pipeline · Streaming · Virtual Texturing · Pipeline Automation · Validation · Performance Budgets

## Asset Standards Philosophy

Assets are not just files — they are **runtime-ready data** with validated structure, correct physics representation, and performance guarantees. The skill provides standards and validation; the agent enforces them.

Core principles:
- **glTF 2.0 is the interchange format** — everything exports to glTF 2.0 with extensions.
- **Collision shapes are first-class** — not an afterthought; defined in the asset.
- **LODs are mandatory** — every asset has at least 3 geometry LODs.
- **Textures are atlased** — minimal draw calls, GPU-friendly.
- **Validation is automated** — `glb_validate.py` catches errors before runtime.

---

## glTF 2.0 Extensions (Game-Required)

### Core Extensions (Mandatory Support)

| Extension | Purpose | Required |
|---|---|---|
| `KHR_materials_unlit` | UI, particles, emissive | ✅ |
| `KHR_materials_pbrSpecularGlossiness` | Legacy PBR workflow | ✅ |
| `KHR_materials_clearcoat` | Car paint, varnish, wet surfaces | ✅ |
| `KHR_materials_sheen` | Fabric, cloth | ✅ |
| `KHR_materials_transmission` | Glass, water, gems | ✅ |
| `KHR_materials_volume` | Thick glass, liquids, subsurface | ✅ |
| `KHR_materials_ior` | Index of refraction | ✅ |
| `KHR_materials_emissive_strength` | Bright emissive | ✅ |
| `KHR_materials_iridescence` | Soap bubbles, oil slicks | ✅ |
| `KHR_materials_anisotropy` | Brushed metal, hair | ✅ |
| `KHR_texture_transform` | UV offset/scale/rotation | ✅ |
| `KHR_texture_basisu` | KTX2/BasisU compressed textures | ✅ |
| `KHR_mesh_quantization` | Quantized attributes (smaller) | ✅ |
| `EXT_mesh_gpu_instancing` | GPU instancing | ✅ |
| `EXT_meshopt_compression` | Meshopt compression | ✅ |
| `EXT_texture_webp` | WebP textures | ✅ |

### Physics Extensions (Game-Critical)

| Extension | Purpose | Status |
|---|---|---|
| `KHR_physics_rigid_bodies` | Rigid body properties in glTF | 📝 Draft |
| `KHR_physics_collision_shapes` | Collider definitions in glTF | 📝 Draft |
| `KHR_physics_joints` | Joints/constraints in glTF | 📝 Draft |
| `EXT_physics_rigid_bodies` | Alternative physics extension | 📝 Draft |

**Current practice**: Physics data stored in **custom extensions** or **separate .physics.json** until standards stabilize.

```json
// Custom physics extension (example)
"extensions": {
  "EXT_physics_rigid_body": {
    "mass": 1.5,
    "bodyType": "dynamic",
    "collisionShape": "capsule",
    "collisionGroup": 2,
    "collisionMask": 13,
    "linearDamping": 0.1,
    "angularDamping": 0.9
  }
}
```

---

## Collision Shapes in Assets

### Shape Hierarchy (Performance → Accuracy)

```
Primitive (fastest)
  ├── Sphere
  ├── Box (Cuboid)
  ├── Capsule
  ├── Cylinder
  ├── Cone
Convex Hull (medium)
  ├── Convex decomposition (V-HACD)
Triangle Mesh (slowest, most accurate)
  ├── Triangle mesh (trimesh)
  ├── Heightfield (terrain)
```

### Authoring Rules

| Object Type | Collision Shape | Notes |
|---|---|---|
| Player capsule | Capsule | Native Rapier CharacterController |
| Static props (boxes, crates) | Box | Cheap, exact |
| Round objects (balls, pillars) | Sphere | Perfect fit |
| Cylindrical objects | Capsule/Cylinder | Capsule for characters |
| Complex static (rocks, statues) | Convex hull | V-HACD, ≤ 64 verts |
| Complex dynamic (vehicles) | Compound (primitives) | Multiple simple shapes |
| Terrain | Heightfield / Trimesh | Heightfield for heightmaps |
| Ragdoll parts | Capsule/Box | Simple shapes per bone |
| Triggers/Volumes | Box/Sphere + sensor flag | No collision response |

### glTF Collision Metadata (Custom)

```json
{
  "meshes": [{
    "name": "character_body",
    "primitives": [...],
    "extensions": {
      "EXT_physics_collider": {
        "shape": "capsule",
        "radius": 0.45,
        "height": 1.8,
        "offset": [0, 0.9, 0],
        "rotation": [0, 0, 0, 1]
      }
    }
  }]
}
```

---

## LODs (Level of Detail) — Mandatory

### Geometry LODs (Minimum 3 Levels)

| LOD | Distance | Triangles | Use Case |
|---|---|---|---|
| LOD0 | 0–30m | 100% | Hero, close interaction |
| LOD1 | 30–80m | 30–50% | Mid-range |
| LOD2 | 80–200m | 10–20% | Far |
| LOD3 (optional) | 200m+ | Billboard/Impostor | Very far |

### LOD Creation Pipeline

```bash
# Using gltf-transform (CLI)
npx gltf-transform lod input.glb output.glb \
  --levels 3 \
  --ratio 0.5 \
  --ratio 0.2 \
  --ratio 0.05
```

### LOD Switching (Three.js)

```js
function createLODMesh(geometries, material) {
  const lod = new THREE.LOD();
  const distances = [0, 30, 100, 300];

  for (let i = 0; i < geometries.length; i++) {
    const mesh = new THREE.Mesh(geometries[i], material);
    lod.addLevel(mesh, distances[i]);
  }
  return lod;
}

// Auto-switch based on camera distance
lod.update(camera);
```

### LOD Rules

| Rule | Enforcement |
|---|---|
| LOD0 = original geometry | Required |
| Each LOD ≤ 50% triangles of previous | Enforced by validation |
| UVs preserved across LODs | Required for texture continuity |
| Normals recomputed per LOD | Required |
| Same material across LODs | Required (or atlas) |
| Impostor at max distance | For vegetation/props |

---

## Texture Pipeline

### Texture Standards

| Property | Standard |
|---|---|
| Format | KTX2 (BasisU) > WebP > PNG |
| Color space | sRGB for albedo/emissive, linear for normal/ORM |
| Mipmaps | Required (auto-generated) |
| Anisotropy | 16x for ground, 4x for props |
| Compression | BasisU (ETC1S/UASTC) |
| Resolution | Power of 2 (512, 1024, 2048, 4096) |

### Texture Sets (PBR)

| Map | Channels | Purpose |
|---|---|---|
| Albedo (BaseColor) | RGB | Surface color |
| Normal | RGB | Surface detail |
| ORM (Occlusion/Roughness/Metallic) | R/G/B | Packed |
| Emissive | RGB | Self-illumination |
| Clearcoat | R | Clearcoat weight |
| Clearcoat Roughness | G | Clearcoat roughness |
| Clearcoat Normal | RGB | Clearcoat normal |
| Transmission | R | Glass/liquid thickness |
| Sheen | RGB | Fabric color |
| Sheen Roughness | R | Fabric roughness |

### Texture Atlasing (Draw Call Reduction)

```js
// Atlas layout (automated via gltf-transform)
npx gltf-transform atlas input.glb output.glb \
  --width 2048 --height 2048 \
  --texture-width 1024 --texture-height 1024

// Result: single texture atlas, single draw call for multiple meshes
```

### Texture LODs (Mipmaps + Resolution)

```js
const TEXTURE_LODS = [
  { distance: 0,    resolution: '4k',   mipmap: true },
  { distance: 100,  resolution: '2k',   mipmap: true },
  { distance: 300,  resolution: '1k',   mipmap: true },
  { distance: 600,  resolution: '512',  mipmap: true },
];

function getTextureLOD(dist) {
  for (let i = TEXTURE_LODS.length - 1; i >= 0; i--) {
    if (dist >= TEXTURE_LODS[i].distance) return TEXTURE_LODS[i];
  }
  return TEXTURE_LODS[0];
}

// At runtime: swap texture based on distance (or use mipmaps)
```

### KTX2/BasisU Pipeline

```bash
# Convert to KTX2 (BasisU ETC1S for RGB, UASTC for RGBA)
npx gltf-transform ktx2 input.glb output.glb \
  --encode etc1s \
  --generate-mipmaps

# For normal maps: UASTC (higher quality)
npx gltf-transform ktx2 input.glb output.glb \
  --encode uastc \
  --generate-mipmaps
```

---

## glTF Optimization Pipeline

### Automated Optimization (CLI)

```bash
# Full optimization pipeline
npx gltf-transform optimize input.glb output.glb \
  --compress draco \
  --compress meshopt \
  --ktx2 etc1s \
  --texture-compress etc1s \
  --weld \
  --dedup \
  --prune \
  --quantize \
  --center \
  --bounds

# Individual steps
npx gltf-transform weld input.glb output.glb          # Merge duplicate vertices
npx gltf-transform dedup input.glb output.glb         # Remove duplicate accessors
npx gltf-transform prune input.glb output.glb         # Remove unused
npx gltf-transform quantize input.glb output.glb      # Quantize attributes (10-16 bit)
npx gltf-transform center input.glb output.glb        # Center at origin
npx gltf-transform bounds input.glb output.glb        # Add min/max to accessors
```

### Draco Compression (Geometry)

```bash
# Draco for geometry (lossy but small)
npx gltf-transform draco input.glb output.glb \
  --level 7 \
  --quantize-position 14 \
  --quantize-normal 10 \
  --quantize-texcoord 12 \
  --quantize-color 8 \
  --quantize-generic 8
```

### Meshopt Compression (Geometry + Animation)

```bash
# Meshopt (lossless-ish, fast decode)
npx gltf-transform meshopt input.glb output.glb \
  --level 4 \
  --filter octahedral \
  --simplify 0.5
```

---

## Streaming & Virtual Texturing

### Asset Streaming (Progressive Loading)

```js
class AssetStreamer {
  constructor(scene, camera) {
    this.scene = scene;
    this.camera = camera;
    this.loadQueue = [];
    this.loading = 0;
    this.maxConcurrent = 3;
    this.loaded = new Map(); // url → { gltf, refCount }
  }

  async loadAsset(url, priority = 0) {
    if (this.loaded.has(url)) {
      this.loaded.get(url).refCount++;
      return this.loaded.get(url).gltf;
    }

    const entry = { url, priority, promise: null };
    this.loadQueue.push(entry);
    this.loadQueue.sort((a, b) => a.priority - b.priority);

    entry.promise = this.loadAssetInternal(url);
    this.loading++;
    try {
      const gltf = await entry.promise;
      this.loaded.set(url, { gltf, refCount: 1 });
      return gltf;
    } finally {
      this.loading--;
    }
  }

  async loadAssetInternal(url) {
    const loader = new THREE.GLTFLoader();
    const gltf = await loader.loadAsync(url);
    return gltf;
  }

  unload(url) {
    const entry = this.loaded.get(url);
    if (!entry) return;
    entry.refCount--;
    if (entry.refCount <= 0) {
      // Dispose geometries, materials, textures
      this.disposeGLTF(entry.gltf);
      this.loaded.delete(url);
    }
  }
}
```

### Progressive Mesh Loading (Meshlets)

```js
// Meshlets: small batches of triangles (64-128 tris) for fine-grained culling/streaming
// Requires EXT_mesh_gpu_instancing or custom meshlet format

// glTF extension (draft):
"extensions": {
  "EXT_mesh_gpu_instancing": {
    "meshlets": [
      { "offset": 0, "count": 64, "bounds": { "min": [...], "max": [...] } },
      { "offset": 64, "count": 64, "bounds": { "min": [...], "max": [...] } }
    ]
  }
}
```

### Virtual Texturing (Large Worlds)

```js
// Virtual texturing: stream texture tiles on demand
// Requires custom shader + feedback buffer (WebGL 2)

class VirtualTexture {
  constructor(tileSize = 256, maxTiles = 1024) {
    this.tileSize = tileSize;
    this.maxTiles = maxTiles;
    this.tileCache = new Map(); // key → { texture, lastUsed }
    this.feedbackBuffer = null; // WebGL feedback buffer
  }

  async getTile(x, y, level) {
    const key = `${level}/${x}/${y}`;
    if (this.tileCache.has(key)) {
      this.tileCache.get(key).lastUsed = Date.now();
      return this.tileCache.get(key).texture;
    }

    // Load tile from server
    const url = `/vt/${level}/${x}/${y}.ktx2`;
    const texture = await this.loadKtx2(url);
    this.addToCache(key, texture);
    return texture;
  }

  addToCache(key, texture) {
    if (this.tileCache.size >= this.maxTiles) {
      this.evictLRU();
    }
    this.tileCache.set(key, { texture, lastUsed: Date.now() });
  }

  evictLRU() {
    let oldest = null, oldestKey = null;
    for (const [key, entry] of this.tileCache) {
      if (!oldest || entry.lastUsed < oldest) {
        oldest = entry.lastUsed;
        oldestKey = key;
      }
    }
    if (oldestKey) this.tileCache.delete(oldestKey);
  }
}
```

---

## Asset Validation (`glb_validate.py` Extensions)

### Extended Validation Rules

```python
# Extended validation for game assets
GAME_VALIDATION_RULES = [
    # Collision shapes
    ("EXT_physics_collider", "Every mesh must have collision metadata"),
    ("collider_type_valid", "Collider type must be: sphere, box, capsule, cylinder, convex, trimesh"),
    ("collider_size_valid", "Collider dimensions > 0"),

    # LODs
    ("lod_count", "Must have at least 3 LODs (LOD0, LOD1, LOD2)"),
    ("lod_triangle_ratio", "LOD1 ≤ 50% LOD0, LOD2 ≤ 20% LOD0"),
    ("lod_uv_preserved", "UV coordinates preserved across LODs"),
    ("lod_normals_recomputed", "Normals recomputed per LOD"),

    # Textures
    ("texture_ktx2", "Textures must be KTX2/BasisU"),
    ("texture_mipmaps", "Mipmaps required"),
    ("texture_atlas", "Atlased textures for props"),
    ("texture_resolution_pow2", "Power of 2 resolutions"),

    # Materials
    ("material_pbr", "PBR metallic-roughness workflow"),
    ("material_orm_packed", "ORM packed in single texture"),

    # Animations
    ("animation_root_motion_flag", "Root motion declared in extras"),
    ("animation_events", "Gameplay events documented"),

    # Physics
    ("physics_collider_valid", "Collider shape matches visual (within 10%)"),
    ("physics_mass_valid", "Mass > 0 for dynamic bodies"),
    ("physics_layers", "Collision layers defined"),
]

# Validation severity
SEVERITY = {
    "missing_collider": "ERROR",
    "lod_missing": "ERROR",
    "texture_not_ktx2": "WARN",
    "missing_animation_events": "INFO",
}
```

### Validation Output

```bash
$ python3 scripts/glb_validate.py character.glb --game
PASS  collider_present
PASS  lod_count (3 LODs)
WARN  texture_not_ktx2: 3 textures use PNG
ERROR missing_collider: mesh "sword" has no collision data
FAIL  validation failed with 1 error, 1 warning
```

---

## Asset Pipeline Automation

### Build Script (CI/CD)

```bash
#!/bin/bash
# build_assets.sh — full asset pipeline

set -e

INPUT_DIR="assets/source"
OUTPUT_DIR="assets/build"

echo "=== Asset Pipeline ==="

# 1. Convert to glTF 2.0
echo "Converting source assets..."
for f in assets/source/*.{fbx,obj,blend}; do
  blender -b "$f" -P export_gltf.py -o "assets/interim/$(basename "$f" .fbx).glb"
done

# 2. Optimize glTF
for f in assets/interim/*.glb; do
  npx gltf-transform optimize "$f" "assets/optimized/$(basename "$f")"
done

# 3. Generate LODs
for f in assets/optimized/*.glb; do
  npx gltf-transform lod "$f" "assets/lod/$(basename "$f")" --levels 3
done

# 3. Compress textures (KTX2)
for f in assets/lod/*.glb; do
  npx gltf-transform ktx2 "$f" "assets/final/$(basename "$f")" --encode etc1s --generate-mipmaps
done

# 4. Meshopt compression
for f in assets/final/*.glb; do
  npx gltf-transform meshopt "$f" "assets/final/$(basename "$f")"
done

# 5. Validation
for f in assets/final/*.glb; do
  python3 scripts/glb_validate.py "$f" --game || exit 1
done

# 6. Generate manifest
python3 scripts/generate_manifest.py assets/final > assets/manifest.json

echo "=== Asset Pipeline Complete ==="
```

---

## Performance Budgets (Assets)

| Asset Type | Desktop Budget | Mobile Budget |
|---|---|---|
| Character (hero) | 15k tris, 4k tex | 8k tris, 2k tex |
| Character (NPC) | 8k tris, 2k tex | 4k tris, 1k tex |
| Prop (hero) | 5k tris, 2k tex | 3k tris, 1k tex |
| Prop (background) | 2k tris, 1k tex | 1k tris, 512 tex |
| Foliage (tree) | 2k tris, 2k tex | 1k tris, 1k tex |
| Terrain chunk | 10k tris, 4k tex | 5k tris, 2k tex |
| Vehicle | 20k tris, 4k tex | 10k tris, 2k tex |
| Weapon (FPS) | 10k tris, 4k tex | 5k tris, 2k tex |

### Draw Call Budgets

| Scene Type | Desktop | Mobile |
|---|---|---|
| Indoor | ≤ 200 | ≤ 80 |
| Outdoor | ≤ 300 | ≤ 120 |
| Battle (many chars) | ≤ 400 | ≤ 150 |

### Texture Memory

| Platform | Budget |
|---|---|
| Desktop (dedicated GPU) | ≤ 2 GB |
| Desktop (integrated) | ≤ 1 GB |
| Mobile (high-end) | ≤ 512 MB |
| Mobile (mid) | ≤ 256 MB |

---

## Integration Checklist (Agent)

When processing game assets, the agent MUST:

1. [ ] Export to glTF 2.0 with required extensions.
2. [ ] Add collision metadata (custom or `KHR_physics_*` when stable).
3. [ ] Generate 3+ LODs (triangle ratios enforced).
4. [ ] Convert textures to KTX2/BasisU with mipmaps.
5. [ ] Pack ORM (Occlusion/Roughness/Metallic) into single texture.
6. [ ] Atlas textures for props (single draw call).
6. [ ] Run `gltf-transform optimize` + `meshopt` + `draco` + `ktx2`.
7. [ ] Run `glb_validate.py --game` — zero errors required.
8. [ ] Generate manifest with file hashes, sizes, LOD info.
9. [ ] Profile in target scene (draw calls, triangles, texture memory).
9. [ ] Document asset in manifest (hash, size, LODs, collision shapes).