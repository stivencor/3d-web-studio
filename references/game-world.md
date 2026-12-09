# Game World Systems (Three.js + Rapier)

Contents: World Architecture · Chunk System · Streaming · LODs · Impostors · Occlusion Culling · Portals · Origin Rebasing · World Composition · Performance Budgets

## World Architecture Philosophy

A game world is not a single giant scene. It is a **dynamic composition of chunks** that load/unload based on player position, with multiple detail levels and occlusion culling. The skill provides patterns — the agent implements the specific world.

Core principles:
- **Chunk-based** — world divided into fixed-size chunks; only nearby chunks exist in memory.
- **Streaming** — chunks load/unload asynchronously based on player position + velocity.
- **LODs everywhere** — geometry, textures, shaders, physics all have LODs.
- **Origin rebasing** — camera stays near origin; world shifts to avoid float precision loss.
- **Deterministic loading** — same seed = same world (for replay, multiplayer sync).

---

## Chunk System

### Chunk Definition

```js
const CHUNK_SIZE = 64;  // meters per chunk side
const CHUNK_HEIGHT = 64; // vertical extent

class Chunk {
  constructor(cx, cz) {
    this.coords = { x: cx, z: cz };
    this.bounds = {
      minX: cx * CHUNK_SIZE,
      maxX: (cx + 1) * CHUNK_SIZE,
      minZ: cz * CHUNK_SIZE,
      maxZ: (cz + 1) * CHUNK_SIZE,
    };
    this.state = 'unloaded';  // unloaded | loading | loaded | unloading
    this.entities = [];       // entities in this chunk
    this.physicsBodies = [];  // Rapier bodies in this chunk
    this.loadPromise = null;
  }

  get center() {
    return {
      x: this.bounds.minX + CHUNK_SIZE / 2,
      z: this.bounds.minZ + CHUNK_SIZE / 2,
    };
  }

  contains(x, z) {
    return x >= this.bounds.minX && x < this.bounds.maxX &&
           z >= this.bounds.minZ && z < this.bounds.maxZ;
  }

  distanceToSq(px, pz) {
    const dx = Math.max(this.bounds.minX - px, 0, px - this.bounds.maxX);
    const dz = Math.max(this.bounds.minZ - pz, 0, pz - this.bounds.maxZ);
    return dx * dx + dz * dz;
  }
}
```

### Chunk Manager

```js
class ChunkManager {
  constructor(world, scene, player) {
    this.world = world;
    this.scene = scene;
    this.player = player;
    this.chunks = new Map();  // "cx,cz" → Chunk
    this.loadRadius = 2;      // chunks around player
    this.unloadRadius = 4;    // chunks beyond this unload
    this.loadQueue = [];
    this.loading = 0;
    this.maxConcurrentLoads = 2;
  }

  getChunkKey(cx, cz) { return `${cx},${cz}`; }

  getChunkCoords(x, z) {
    return {
      cx: Math.floor(x / CHUNK_SIZE),
      cz: Math.floor(z / CHUNK_SIZE),
    };
  }

  update(playerPos) {
    const { cx, cz } = this.getChunkCoords(playerPos.x, playerPos.z);
    const playerChunk = this.getChunkKey(cx, cz);

    // 1. Determine needed chunks (square around player)
    const needed = new Set();
    for (let dx = -this.loadRadius; dx <= this.loadRadius; dx++) {
      for (let dz = -this.loadRadius; dz <= this.loadRadius; dz++) {
        needed.add(this.getChunkKey(cx + dx, cz + dz));
      }
    }

    // 2. Load missing
    for (const key of needed) {
      if (!this.chunks.has(key)) this.loadChunk(key);
    }

    // 3. Unload distant
    for (const [key, chunk] of this.chunks) {
      if (!needed.has(key) && chunk.state === 'loaded') {
        const distSq = chunk.distanceToSq(this.player.x, this.player.z);
        if (distSq > (this.unloadRadius * CHUNK_SIZE) ** 2) {
          this.unloadChunk(key);
        }
      }
    }

    // 4. Process load queue
    this.processLoadQueue();
  }

  loadChunk(key) {
    const [cx, cz] = key.split(',').map(Number);
    const chunk = new Chunk(cx, cz);
    this.chunks.set(key, chunk);
    chunk.state = 'loading';

    const promise = this.generateChunk(chunk).then(() => {
      chunk.state = 'loaded';
      this.loading--;
    }).catch(err => {
      console.error(`Chunk ${key} failed:`, err);
      chunk.state = 'failed';
      this.loading--;
    });

    chunk.loadPromise = promise;
    this.loading++;
    this.loadQueue.push({ key, promise });
  }

  async generateChunk(chunk) {
    // 1. Terrain heightmap (procedural or loaded)
    const heightmap = await this.generateHeightmap(chunk);

    // 2. Physics ground (Rapier heightfield or trimesh)
    const groundBody = this.createGroundPhysics(chunk, heightmap);

    // 3. Visual terrain (Three.js mesh with LODs)
    const terrainMesh = this.createTerrainMesh(chunk, heightmap);

    // 4. Props (trees, rocks, buildings) — instanced where possible
    const props = await this.generateProps(chunk);

    // 5. Entities (enemies, pickups, triggers)
    const entities = this.spawnEntities(chunk);

    chunk.groundBody = groundBody;
    chunk.terrainMesh = terrainMesh;
    chunk.props = props;
    chunk.entities = entities;
  }

  async processLoadQueue() {
    while (this.loading < this.maxConcurrentLoads && this.loadQueue.length) {
      const { promise } = this.loadQueue.shift();
      await promise;
    }
  }

  unloadChunk(key) {
    const chunk = this.chunks.get(key);
    if (!chunk || chunk.state !== 'loaded') return;

    chunk.state = 'unloading';

    // Remove physics
    if (chunk.groundBody) this.world.removeRigidBody(chunk.groundBody);
    for (const body of chunk.physicsBodies) this.world.removeRigidBody(body);

    // Remove visual
    if (chunk.terrainMesh) this.scene.remove(chunk.terrainMesh);
    for (const prop of chunk.props) this.scene.remove(prop);
    for (const entity of chunk.entities) entity.cleanup();

    chunk.state = 'unloaded';
    this.chunks.delete(key);
  }
}
```

---

## Streaming Strategy

### Priority-Based Loading

```js
function computeChunkPriority(chunk, playerPos, playerVel) {
  const dx = chunk.center.x - playerPos.x;
  const dz = chunk.center.z - playerPos.z;
  const distSq = dx * dx + dz * dz;

  // Predict where player will be in 2 seconds
  const futureX = playerPos.x + playerVel.x * 2;
  const futureZ = playerPos.z + playerVel.z * 2;
  const fdx = chunk.center.x - futureX;
  const fdz = chunk.center.z - futureZ;
  const futureDistSq = fdx * fdx + fdz * fdz;

  // Priority: closer = higher (lower number = higher priority)
  return Math.min(distSq, futureDistSq);
}

// Load queue sorted by priority
loadQueue.sort((a, b) => a.priority - b.priority);
```

### Streaming LODs (Geometry + Textures)

```js
// Per-chunk LODs
const LODS = [
  { distance: 0,    geometry: 'full',    texture: 'full',    physics: 'full' },
  { distance: 100,  geometry: 'medium',  texture: 'half',    physics: 'simple' },
  { distance: 250,  geometry: 'low',     texture: 'quarter', physics: 'none' },
  { distance: 500,  geometry: 'impostor', texture: 'thumb',   physics: 'none' },
};

function getLODForDistance(dist) {
  for (let i = LODS.length - 1; i >= 0; i--) {
    if (dist >= LODS[i].distance) return LODS[i];
  }
  return LODS[0];
}
```

---

## LODs (Level of Detail)

### Geometry LODs

```js
function createLODMesh(fullGeo, distances) {
  const lod = new THREE.LOD();
  const levels = [
    { distance: 0,    geometry: fullGeo,            reduction: 1.0 },
    { distance: 50,   geometry: simplify(fullGeo, 0.5), reduction: 0.5 },
    { distance: 150,  geometry: simplify(fullGeo, 0.2), reduction: 0.2 },
    { distance: 300,  geometry: simplify(fullGeo, 0.05), reduction: 0.05 },
  ];

  for (const l of levels) {
    const mesh = new THREE.Mesh(l.geometry, material);
    lod.addLevel(mesh, l.distance);
  }
  return lod;
}

// Simplification (using three.js SimplifyModifier or external)
function simplify(geometry, ratio) {
  const modifier = new THREE.SimplifyModifier();
  const count = Math.max(3, Math.floor(geometry.attributes.position.count * ratio));
  return modifier.modify(geometry, count);
}
```

### Texture LODs (Mipmaps + Resolution)

```js
// Mipmaps auto-generated by Three.js if texture.mipmaps = true
// Resolution LODs via texture atlas or virtual texturing

const TEXTURE_LODS = [
  { distance: 0,    resolution: '4k',   mipmap: true },
  { distance: 100,  resolution: '2k',   mipmap: true },
  { distance: 300,  resolution: '1k',   mipmap: true },
  { distance: 600,  resolution: '512',  mipmap: true },
];
```

### Physics LODs

```js
const PHYSICS_LODS = [
  { distance: 0,    type: 'full',     detail: 'trimesh/convex' },
  { distance: 100,  type: 'simple',   detail: 'convex hull' },
  { distance: 250,  type: 'primitive', detail: 'box/sphere/capsule' },
  { distance: 500,  type: 'none',     detail: 'none' },
};

function getPhysicsLOD(dist) {
  for (let i = PHYSICS_LODS.length - 1; i >= 0; i--) {
    if (dist >= PHYSICS_LODS[i].distance) return PHYSICS_LODS[i];
  }
  return PHYSICS_LODS[0];
}

// When chunk LOD changes, rebuild physics
function updateChunkPhysicsLOD(chunk, playerPos) {
  const dist = Math.hypot(chunk.center.x - playerPos.x, chunk.center.z - playerPos.z);
  const lod = getPhysicsLOD(dist);
  if (lod.type !== chunk.physicsLOD) {
    rebuildChunkPhysics(chunk, lod);
    chunk.physicsLOD = lod.type;
  }
}
```

---

## Impostors (Billboards for Far Objects)

```js
class Impostor {
  constructor(object, camera, resolution = 512) {
    this.object = object;
    this.camera = camera;
    this.resolution = resolution;
    this.canvas = document.createElement('canvas');
    this.canvas.width = this.canvas.height = resolution;
    this.ctx = this.canvas.getContext('2d');
    this.texture = new THREE.CanvasTexture(this.canvas);
    this.material = new THREE.SpriteMaterial({ map: this.texture, transparent: true });
    this.sprite = new THREE.Sprite(this.material);
    this.lastYaw = null;
    this.dirty = true;
  }

  update(camera) {
    const yaw = Math.atan2(this.object.position.x - camera.position.x,
                           this.object.position.z - camera.position.z);
    if (this.lastYaw === null || Math.abs(yaw - this.lastYaw) > 0.05) {
      this.dirty = true;
      this.lastYaw = yaw;
    }
    if (this.dirty) this.render(yaw);
    this.sprite.position.copy(this.object.position);
    this.sprite.scale.set(this.object.scale.x * 2, this.object.scale.y * 2, 1);
  }

  render(yaw) {
    // Render object to canvas from 8 angles (or just one for distant)
    // For true impostors: render 8 views and pick by camera angle
    this.dirty = false;
  }
}
```

---

## Occlusion Culling

### CPU-Side (Frustum + Distance + Layers)

```js
function cullObjects(camera, objects, layers) {
  const frustum = new THREE.Frustum();
  const projScreenMatrix = new THREE.Matrix4();
  projScreenMatrix.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse);
  frustum.setFromProjectionMatrix(projScreenMatrix);

  const visible = [];
  for (const obj of objects) {
    if (!obj.visible) continue;
    if (obj.layers && !layers.test(obj.layers.mask)) continue;
    if (obj.frustumCulled && !frustum.intersectsObject(obj)) continue;
    visible.push(obj);
  }
  return visible;
}
```

### GPU-Side (Occlusion Queries)

```js
// Three.js WebGLRenderer supports occlusion queries via extensions
function enableOcclusionQueries(renderer) {
  const gl = renderer.getContext();
  const ext = gl.getExtension('EXT_occlusion_query_boolean');
  if (!ext) return null;

  const queries = new Map();

  function beginQuery(object) {
    const query = ext.createQueryEXT();
    ext.beginQueryEXT(ext.ANY_SAMPLES_PASSED_EXT, query);
    queries.set(object, query);
  }

  function endQuery(object) {
    const query = queries.get(object);
    if (query) ext.endQueryEXT(ext.ANY_SAMPLES_PASSED_EXT);
  }

  function getResult(object) {
    const query = queries.get(object);
    if (!query) return true;
    return ext.getQueryResultEXT(query);
  }

  return { beginQuery, endQuery, getResult };
}
```

### Hierarchical Z-Buffer (Hi-Z) — Advanced

```js
// Build Hi-Z map from depth buffer
// Use for coarse culling of large object groups
// Implementation requires custom render pass + compute shader (WebGL 2)
```

---

## Portals & Zones (Indoor/Structured Worlds)

```js
class Portal {
  constructor(fromZone, toZone, polygon) {
    this.fromZone = fromZone;
    this.toZone = toZone;
    this.polygon = polygon; // THREE.Vector3[] in world space
    this.bounds = new THREE.Box3().setFromPoints(this.polygon);
  }

  isVisibleFrom(camera) {
    // Check if portal polygon is visible from camera
    // 1. Frustum cull portal bounds
    // 2. Check if camera is in fromZone
    // 3. Check if portal polygon faces camera (dot product)
  }

  getVisibleZones(camera) {
    if (!this.isVisibleFrom(camera)) return [];
    return [this.toZone];
  }
}

class Zone {
  constructor(name, bounds, portals = []) {
    this.name = name;
    this.bounds = bounds; // THREE.Box3
    this.portals = portals; // Portal[]
    this.objects = [];
  }

  getVisibleZones(camera) {
    const visible = [this.name];
    for (const portal of this.portals) {
      visible.push(...portal.getVisibleZones(camera));
    }
    return visible;
  }
}
```

---

## Origin Rebasing (Large Worlds)

```js
const REBASE_THRESHOLD = 10000; // meters from origin

function checkRebase(camera, scene, physicsWorld) {
  const pos = camera.position;
  const distSq = pos.x * pos.x + pos.z * pos.z;

  if (distSq > REBASE_THRESHOLD * REBASE_THRESHOLD) {
    const offset = new THREE.Vector3(-pos.x, 0, -pos.z);

    // 1. Shift camera (instant)
    camera.position.add(offset);

    // 2. Shift all scene objects
    scene.traverse(obj => {
      if (obj.position) obj.position.add(offset);
    });

    // 3. Shift physics bodies (Rapier)
    for (const body of physicsWorld.bodies()) {
      const pos = body.translation();
      body.setTranslation(
        pos.x + offset.x,
        pos.y + offset.y,
        pos.z + offset.z
      );
    }

    console.log(`Origin rebased by (${offset.x.toFixed(1)}, ${offset.z.toFixed(1)})`);
    return true;
  }
  return false;
}

// Call in render loop:
function renderLoop() {
  checkRebase(camera, scene, physicsWorld);
  // ... rest of loop
}
```

---

## World Composition (Biomes, Procedural, Hand-Placed)

```js
class WorldGenerator {
  constructor(seed) {
    this.seed = seed;
    this.random = new SeededRandom(seed);
    this.biomes = this.defineBiomes();
  }

  defineBiomes() {
    return [
      { name: 'plains',    weight: 0.4,  height: (x,z) => 0 + noise(x,z)*2,    trees: 0.01, grass: 0.8 },
      { name: 'hills',     weight: 0.3,  height: (x,z) => 5 + noise(x,z)*10,   trees: 0.05, grass: 0.5 },
      { name: 'mountains', weight: 0.2,  height: (x,z) => 20 + noise(x,z)*50,  trees: 0.02, grass: 0.1 },
      { name: 'water',     weight: 0.1,  height: (x,z) => -5,                   trees: 0,    grass: 0 },
    ];
  }

  getBiomeAt(x, z) {
    // Use noise + weights to pick biome
    const n = noise(x * 0.001, z * 0.001);
    let accum = 0;
    for (const b of this.biomes) {
      accum += b.weight;
      if (n < accum) return b;
    }
    return this.biomes[0];
  }

  generateChunk(chunk) {
    const biome = this.getBiomeAt(chunk.center.x, chunk.center.z);
    // Generate terrain, props, entities based on biome
  }
}
```

---

## Performance Budgets (World)

| Metric | Desktop | Mobile |
|---|---|---|
| Active chunks | ≤ 25 | ≤ 9 |
| Entities/chunk | ≤ 100 | ≤ 30 |
| Draw calls/chunk | ≤ 50 | ≤ 20 |
| Triangles/chunk | ≤ 50k | ≤ 15k |
| Physics bodies/chunk | ≤ 50 | ≤ 20 |
| Load time/chunk | ≤ 200 ms | ≤ 500 ms |
| Streaming bandwidth | ≤ 50 MB/s | ≤ 20 MB/s |

---

## Integration Checklist (Agent)

When building a game world, the agent MUST:

1. [ ] Define `CHUNK_SIZE` and `CHUNK_HEIGHT` for the project scale.
2. [ ] Implement `ChunkManager` with load/unload radii.
3. [ ] Implement priority-based chunk loading (player position + velocity).
4. [ ] Implement geometry LODs (at least 3 levels).
5. [ ] Implement texture LODs (mipmaps + resolution steps).
6. [ ] Implement physics LODs (full → simple → primitive → none).
7. [ ] Add frustum culling + distance culling.
7. [ ] If world > 10km: implement origin rebasing.
8. [ ] Profile chunk load time (< 200 ms) and memory per chunk.
9. [ ] Test streaming with player moving at max speed.
9. [ ] Document chunk format and biome definitions.