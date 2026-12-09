# Game Physics with Rapier (Three.js)

Contents: Why Rapier · Installation · World Setup · Character Controller · Collision Layers · Broadphase · Contact Callbacks · Deterministic Fixed Timestep · Debug Rendering · Performance · Common Pitfalls

## Why Rapier

| Engine | Language | Deterministic | Character Controller | WASM | Size |
|---|---|---|---|---|---|
| **Rapier** | Rust → WASM | ✅ Yes | ✅ Native (`CharacterController`) | ✅ | ~500 KB gz |
| Cannon-es | JS | ❌ No | ❌ Manual | ❌ | ~150 KB |
| Ammo.js | C++ → WASM | ✅ Yes* | ❌ Manual | ✅ | ~2 MB |

\* Ammo is deterministic if configured carefully, but API is lower-level.

**Rapier wins** for games: native character controller, deterministic, fast, small, maintained.

## Installation

```bash
# npm
npm install @dimforge/rapier3d-compat

# or via CDN (for quick prototypes)
<script type="module">
  import { RAPIER } from 'https://cdn.jsdelivr.net/npm/@dimforge/rapier3d-compat@0.14.0/+esm';
</script>
```

```js
// ES Module
import { RAPIER } from '@dimforge/rapier3d-compat';

// Or async init (required for WASM)
const RAPIER = await import('@dimforge/rapier3d-compat');
await RAPIER.init();
```

**Note**: Rapier's WASM must be initialized async before any physics calls.

## World Setup

```js
import * as THREE from 'three';
import { RAPIER } from '@dimforge/rapier3d-compat';

async function createPhysicsWorld() {
  await RAPIER.init();

  const gravity = new RAPIER.Vector3(0, -9.81, 0);
  const world = new RAPIER.World(gravity);

  // Optional: tune broadphase
  world.setBroadPhaseCallback({
    // Custom broadphase filtering if needed
  });

  return world;
}
```

### Gravity
- Default: `-9.81 m/s²` (Earth)
- Platformer: `-20 to -30` for snappier jumps
- Space: `0` or custom per-body

### Time Step

```js
const FIXED_DT = 1 / 60;  // 60 Hz — Rapier prefers fixed timestep

function physicsStep(world, dt) {
  // Clamp to avoid spiral of death
  const clampedDt = Math.min(dt, 1 / 30);
  let accumulated = dt;

  while (accumulated >= FIXED_DT) {
    world.step(FIXED_DT);
    accumulated -= FIXED_DT;
  }
}
```

**Determinism**: Always use fixed timestep. Variable timestep breaks determinism and Rapier's CCD.

## Rigid Bodies

```js
// Dynamic body (moves, affected by forces)
const bodyDesc = RAPIER.RigidBodyDesc.dynamic()
  .setTranslation(x, y, z)
  .setRotation({ x, y, z, w })  // quaternion
  .setLinvel(vx, vy, vz)
  .setAngvel(wx, wy, wz)
  .setCcdEnabled(true)           // Continuous collision detection
  .setCcdMaxDist(0.5)            // max distance per step for CCD
  .setSleeping(true)             // allow sleeping
  .setMass(1.0)                  // explicit mass (optional)
  .setAdditionalMass(0.5);       // add to computed mass

const body = world.createRigidBody(bodyDesc);

// Collider (shape)
const colliderDesc = RAPIER.ColliderDesc.cuboid(hx, hy, hz)  // half-extents
  .setDensity(1.0)             // mass = density * volume
  .setFriction(0.6)
  .setRestitution(0.1)
  .setCollisionGroups(0b0001)  // collision layers
  .setSolverGroups(0b0001)     // solver groups
  .setActiveEvents(RAPIER.ActiveEvents.CONTACT_EVENTS); // contact callbacks

world.createCollider(colliderDesc, body);
```

### Body Types

| Type | Use case |
|---|---|
| `dynamic` | Moves, affected by gravity/forces |
| `kinematicPosition` | Moved by code, pushes dynamic bodies |
| `kinematicVelocity` | Moved by velocity, pushes dynamic bodies |
| `fixed` | Static world geometry (walls, floor) |

**Kinematic vs Fixed**: Kinematic bodies are moved by you but still push dynamic bodies. Fixed bodies are immovable and cheaper.

## Character Controller (Rapier Native)

Rapier provides a **native character controller** — use it instead of rolling your own.

```js
const ccDesc = RAPIER.CharacterControllerDesc
  .setSlopeLimit(45 * Math.PI / 180)      // max slope angle (radians)
  .setStepOffset(0.15)                    // auto-step height (meters)
  .setMinSlideAngle(10 * Math.PI / 180)   // min angle to slide
  .setMaxPenetrationCorrection(0.01)      // de-penetration
  .setApplyImpulsesToDynamicBodies(true)  // push dynamic bodies
  .setSnapToGroundDistance(0.05);         // snap to ground when close

const controller = world.createCharacterController(ccDesc);
```

### Character Controller Loop

```js
function updateCharacter(controller, input, dt, cameraYaw) {
  // 1. Compute desired movement direction (relative to camera)
  const forward = new RAPIER.Vector3(
    -Math.sin(cameraYaw),
    0,
    -Math.cos(cameraYaw)
  );
  const right = new RAPIER.Vector3(
    Math.cos(cameraYaw),
    0,
    -Math.sin(cameraYaw)
  );

  let move = new RAPIER.Vector3(0, 0, 0);
  if (input.moveForward) move = move.add(forward);
  if (input.moveBackward) move = move.sub(forward);
  if (input.moveLeft) move = move.sub(right);
  if (input.moveRight) move = move.add(right);

  // Normalize
  const len = Math.hypot(move.x, move.z);
  if (len > 0) {
    move.x /= len; move.z /= len;
  }

  // 2. Apply speed
  const speed = input.sprint ? 8 : 5;  // m/s
  const velocity = new RAPIER.Vector3(move.x * speed, 0, move.z * speed);

  // 3. Apply to character controller
  controller.computeColliderMovement(velocity);

  // 4. Jump
  if (input.jumpJustPressed && isGrounded(controller)) {
    controller.jump({ x: 0, y: 8, z: 0 }, true);  // impulse
  }

  // 5. Step (must be called AFTER computeColliderMovement)
  controller.step();

  // 6. Sync Three.js mesh
  const pos = controller.position();
  mesh.position.set(pos.x, pos.y, pos.z);
}

function isGrounded(controller) {
  // Rapier doesn't expose "grounded" directly; check recent contact
  // Common pattern: raycast down 0.1m or check controller.velocity().y near 0
  return Math.abs(controller.velocity().y) < 0.01;
}
```

### Key Character Controller Settings

| Setting | Typical Value | Effect |
|---|---|---|
| `slopeLimit` | 45° | Max walkable slope |
| `stepOffset` | 0.15–0.2 m | Auto-step height |
| `minSlideAngle` | 10° | Below this, character stops on slope |
| `ccdEnabled` | true | Prevents tunneling at high speed |
| `snapToGroundDistance` | 0.05 | Snap to ground when close |

### Sync with Three.js

```js
// After controller.step()
const pos = controller.position();
mesh.position.set(pos.x, pos.y, pos.z);

// Optional: rotate mesh to face movement direction
if (moveLen > 0.1) {
  const targetYaw = Math.atan2(-velocity.x, -velocity.z);
  mesh.quaternion.slerp(new THREE.Quaternion().setFromAxisAngle(UP, targetYaw), 0.15);
}
```

## Collision Layers (Groups)

Rapier uses 32-bit bitmasks for collision filtering.

```js
// Define layers (bit positions)
const LAYER = {
  DEFAULT:      0b00000001,  // 1
  PLAYER:       0b00000010,  // 2
  ENEMY:        0b00000100,  // 4
  WORLD:        0b00001000,  // 8
  TRIGGER:      0b00010000,  // 16
  PROJECTILE:   0b00100000,  // 32
  PICKUP:       0b01000000,  // 64
};

// Collider creation
const colliderDesc = RAPIER.ColliderDesc.cuboid(1, 1, 1)
  .setCollisionGroups(LAYER.PLAYER)           // I am PLAYER
  .setSolverGroups(LAYER.WORLD | LAYER.ENEMY) // I collide with WORLD + ENEMY
  .setActiveEvents(RAPIER.ActiveEvents.CONTACT_EVENTS);

// Query filter (raycasts, shape casts)
const filter = RAPIER.QueryFilterFlags.EXCLUDE_SENSORS;
filter.groups = LAYER.WORLD | LAYER.ENEMY;  // only hit these
```

### Layer Design Rules

1. **Player** collides with World + Enemies + Pickups
2. **Enemies** collide with World + Player + Projectiles
3. **Projectiles** hit Enemies + World (not Player if friendly fire off)
4. **Triggers** (pickups, zones) use sensor flag + collision events
4. **Ragdoll parts** collide with World only (not each other)

## Broadphase & Performance

```js
// Default: SAP (Sweep and Prune) — good for most scenes
// For many static bodies: Grid or QuadTree
world.setBroadPhaseCallback({
  // custom if needed
});

// Narrow phase: Rapier uses GJK/EPA — automatic

// Sleep threshold (default: 0.01 m/s linear, 0.01 rad/s angular)
world.sleepThreshold = 0.01;

// Gravity per body (override world gravity)
body.setGravityScale(0);  // zero gravity for this body
body.setGravityScale(2);  // double gravity
```

### Performance Tips

| Tip | Why |
|---|---|
| Use simple colliders (cuboid, ball, capsule) | Convex mesh is expensive |
| Enable sleeping (`setSleeping(true)`) | Static bodies cost ~0 |
| Enable CCD only on fast bodies | CCD is expensive |
| Group static geometry in one collider | Fewer broadphase pairs |
| Use `setActiveEvents` only when needed | Events have overhead |
| Reuse `Ray`/`ShapeCast` objects | Avoid GC pressure |

## Contact Callbacks (Events)

```js
// Enable events on collider
const colliderDesc = RAPIER.ColliderDesc.ball(0.5)
  .setActiveEvents(RAPIER.ActiveEvents.CONTACT_EVENTS);

// In your fixed step loop
world.step(FIXED_DT);

const events = world.contactEvents();
for (const event of events) {
  const { collider1, collider2, started, stopped } = event;

  if (started) {
    // Contact began
    const entity1 = colliderEntityMap.get(collider1);
    const entity2 = colliderEntityMap.get(collider2);
    if (entity1 && entity2) onContactStart(entity1, entity2);
  }
  if (stopped) {
    // Contact ended
  }
}
```

### Contact Data

```js
const manifold = world.contactManifolds().get(collider1, collider2);
if (manifold) {
  for (const contact of manifold.contactPoints()) {
    const point = contact.point;      // world position
    const normal = contact.normal;    // normal (from collider1 → collider2)
    const depth = contact.dist;       // penetration depth
    const impulse = contact.impulse;  // impulse applied
  }
}
```

## Deterministic Fixed Timestep (Critical)

```js
const FIXED_DT = 1 / 60;
const MAX_SUBSTEPS = 4;

function stepPhysics(world, dt) {
  // Clamp to prevent spiral of death
  const clampedDt = Math.min(dt, FIXED_DT * MAX_SUBSTEPS);

  // Rapier's step() advances simulation by FIXED_DT internally
  // We call it multiple times if dt > FIXED_DT
  let remaining = dt;
  while (remaining >= FIXED_DT) {
    world.step(FIXED_DT);
    remaining -= FIXED_DT;
  }
}
```

### Determinism Checklist

- [ ] Fixed timestep (`1/60`) — never variable
- [ ] Same input → same output (test with replay)
- [ ] No `Math.random()` in physics callbacks
- [ ] Rapier initialized with same seed (if using raycast with random)
- [ ] Fixed iteration counts (Rapier defaults are deterministic)
- [ ] No variable-time operations in fixed step

## Debug Rendering

```js
// Rapier debug render (simple, no Three.js dependency)
const debugRender = world.debugRender();

// Or custom Three.js debug
function createDebugMesh(world) {
  const group = new THREE.Group();
  const material = new THREE.MeshBasicMaterial({ color: 0x00ff00, wireframe: true });

  for (const collider of world.colliders()) {
    const shape = collider.shape();
    const geo = shapeToThreeGeometry(shape);
    const mesh = new THREE.Mesh(geo, material);
    const pos = collider.translation();
    const rot = collider.rotation();
    mesh.position.set(pos.x, pos.y, pos.z);
    mesh.quaternion.set(rot.x, rot.y, rot.z, rot.w);
    group.add(mesh);
  }
  return group;
}

function shapeToThreeGeometry(shape) {
  // Map Rapier shapes to Three.js geometries
  // Ball → SphereGeometry, Cuboid → BoxGeometry, Capsule → CylinderGeometry (approx)
}
```

## Common Pitfalls

| Problem | Cause | Fix |
|---|---|---|
| Character sinks into floor | `stepOffset` too small / gravity too high | Increase `stepOffset` or reduce gravity |
| Character slides on slight slopes | `minSlideAngle` too low | Increase `minSlideAngle` |
| Tunneling through walls at high speed | CCD disabled | Enable `ccdEnabled: true` on body |
| Jitter on slopes | Physics vs render interpolation mismatch | Ensure interpolation only for render |
| Jitter at rest | Sleep threshold too low | Increase sleep threshold |
| Character gets stuck on edges | Capsule collider hitting sharp corners | Add small bevel to level geometry or use `autostep` |
| Rapier throws "index out of bounds" | Using body/collider after removal | Remove from world before destroying references |
| Non-deterministic replay | Variable timestep / Math.random in callbacks | Fixed timestep, no randomness in physics |

## Integration with Three.js (Minimal Template)

```js
import * as THREE from 'three';
import { RAPIER } from '@dimforge/rapier3d-compat';

async function init() {
  await RAPIER.init();

  const gravity = new RAPIER.Vector3(0, -9.81, 0);
  const world = new RAPIER.World(gravity);

  // Ground
  const groundBody = world.createRigidBody(RAPIER.RigidBodyDesc.fixed().setTranslation(0, -0.5, 0));
  world.createCollider(RAPIER.ColliderDesc.cuboid(50, 0.5, 50), groundBody);

  // Player
  const ccDesc = RAPIER.CharacterControllerDesc
    .setSlopeLimit(45 * Math.PI / 180)
    .setStepOffset(0.15)
    .setMinSlideAngle(10 * Math.PI / 180);
  const controller = world.createCharacterController(ccDesc);

  const playerBody = world.createRigidBody(RAPIER.RigidBodyDesc.kinematicPosition()
    .setTranslation(0, 1, 0));
  world.createCollider(RAPIER.ColliderDesc.capsule(0.5, 0.4), playerBody);

  // Three.js scene
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(75, innerWidth / innerHeight, 0.1, 100);
  camera.position.set(0, 1.6, 5);

  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setSize(innerWidth, innerHeight);
  document.body.appendChild(renderer.domElement);

  const FIXED_DT = 1 / 60;
  let accumulator = 0;
  let lastTime = performance.now();

  function gameLoop(now) {
    const dt = (now - lastTime) / 1000;
    lastTime = now;
    accumulator += dt;

    // Input sampling (once per frame)
    const input = sampleInput();

    while (accumulator >= 1/60) {
      // Character movement
      const cameraYaw = camera.rotation.y;
      updateCharacter(controller, input, 1/60, cameraYaw);
      controller.step();

      // Physics step
      world.step(1/60);
      accumulator -= 1/60;
    }

    // Sync Three.js meshes
    const pos = controller.position();
    playerMesh.position.set(pos.x, pos.y, pos.z);

    // Interpolated render
    renderer.render(scene, camera);
    requestAnimationFrame(gameLoop);
  }

  requestAnimationFrame(gameLoop);
}
```

---

## Integration Checklist (Agent)

When adding physics to a project, the agent MUST:

1. **Choose Rapier** — explain why (deterministic, character controller, WASM).
2. **Set up fixed timestep** (1/60) with interpolation for render.
3. **Use native `CharacterController`** — not a custom capsule + forces.
4. **Define collision layers** before creating any bodies.
5. **Enable CCD** on fast-moving bodies (player, projectiles).
6. **Sync Three.js meshes AFTER `controller.step()`**, not before.
5. **Add debug rendering** during development (wireframe colliders).
6. **Test determinism** — same input sequence → same positions.
7. **Profile** — `world.step()` should be < 2ms for typical scenes.

---

## Quick Reference: Rapier API Cheatsheet

```js
// Init
await RAPIER.init();
const world = new RAPIER.World(gravity);

// Bodies
const body = world.createRigidBody(RAPIER.RigidBodyDesc.dynamic().setTranslation(x,y,z));
body.setTranslation(x,y,z);
body.setRotation(quat);
body.setLinvel(vx,vy,vz);
body.setAngvel(wx,wy,wz);
body.applyImpulse(impulse, true);  // wake up
body.applyForce(force, true);

// Colliders
world.createCollider(RAPIER.ColliderDesc.cuboid(hx,hy,hz), body);
world.createCollider(RAPIER.ColliderDesc.ball(r), body);
world.createCollider(RAPIER.ColliderDesc.capsule(h, r), body);
world.createCollider(RAPIER.ColliderDesc.convexHull(points), body);
world.createCollider(RAPIER.ColliderDesc.trimesh(vertices, indices), body);

// Character Controller
const cc = world.createCharacterController(RAPIER.CharacterControllerDesc
  .setSlopeLimit(rad).setStepOffset(m).setMinSlideAngle(rad));
cc.computeColliderMovement(vel);
cc.step();
cc.position();  // → {x,y,z}
cc.velocity();  // → {x,y,z}

// Queries
world.castRay(origin, dir, maxToi, filter);
world.castShape(shape, pos, rot, dir, maxToi, filter);
world.intersectionTest(shape, pos, rot, filter);

// Events
world.step(dt);
for (const e of world.contactEvents()) { /* e.collider1, e.collider2, e.started */ }
for (const e of world.intersectionEvents()) { /* e.collider1, e.collider2, e.started */ }

// Debug
world.debugRender();
```

---

## Integration Checklist (Agent)

When adding Rapier physics to a project, the agent MUST:

1. [ ] Install `@dimforge/rapier3d-compat` and await `RAPER.init()`
2. [ ] Create world with gravity, set fixed timestep (1/60)
3. [ ] Define collision layers **before** creating bodies
3. [ ] Use `CharacterController` for player — not custom capsule + forces
4. [ ] Enable `ccdEnabled: true` on dynamic bodies that move fast
5. [ ] Call `controller.step()` AFTER `computeColliderMovement()`
6. [ ] Sync Three.js mesh AFTER `controller.step()`
6. [ ] Add debug rendering (wireframe colliders) during development
7. [ ] Test determinism: same input sequence → same positions
8. [ ] Profile `world.step()` — should be < 2ms for typical scenes