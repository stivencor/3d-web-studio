# Game Architecture Patterns (Three.js + Rapier)

Contents: Philosophy · Game Loop · Input · Camera · ECS vs Inheritance · State Machine · Scene Graph · Plugin System · Performance Budgets

## Philosophy

This skill does not provide a game engine. It provides **patterns and templates** so the agent can write a correct, maintainable game architecture in Three.js + Rapier. Every pattern here is a starting point — the agent adapts it to the project.

Core principles:
- **Fixed timestep + interpolation** — physics and game logic run at a fixed rate; rendering interpolates.
- **Separation of concerns** — input, physics, rendering, game logic are decoupled.
- **Data-driven** — game objects are data; systems operate on data.
- **Determinism first** — same inputs → same outputs (critical for replay, rollback, testing).
- **Explicit over implicit** — dependencies are passed, not global.

## Game Loop (Fixed Timestep + Interpolation)

```js
// Minimal fixed-timestep loop with interpolation
const FIXED_DT = 1 / 60;           // 60 Hz physics/logic
let accumulator = 0;
let lastTime = performance.now();
let currentState = createInitialState();
let previousState = currentState;

function gameLoop(now) {
  const dt = (now - lastTime) / 1000;  // seconds
  lastTime = now;
  accumulator += dt;

  // Input is sampled once per frame
  const input = sampleInput();

  // Fixed steps
  while (accumulator >= FIXED_DT) {
    previousState = currentState;
    currentState = step(currentState, input, FIXED_DT);
    accumulator -= FIXED_DT;
  }

  // Interpolation factor for rendering
  const alpha = accumulator / FIXED_DT;
  const renderState = interpolate(previousState, currentState, alpha);

  render(renderState);
  requestAnimationFrame(gameLoop);
}

function step(state, input, dt) {
  // 1. Input → intent
  const intent = processInput(input, state);

  // 2. Physics step (Rapier)
  state.physicsWorld.step(FIXED_DT);

  // 3. Game logic (systems)
  state = runSystems(state, intent, FIXED_DT);

  return state;
}
```

Key points:
- **Physics and logic share the same fixed timestep** — no desync.
- **Interpolation only for rendering** — physics state is never interpolated.
- **Input sampled once per frame** — not inside the fixed loop.
- **Deterministic** — same inputs + same initial state = same result.

## Input System

```js
// Action map: logical action → keys/buttons
const ACTION_MAP = {
  moveForward: ['KeyW', 'ArrowUp'],
  moveBackward: ['KeyS', 'ArrowDown'],
  moveLeft: ['KeyA', 'ArrowLeft'],
  moveRight: ['KeyD', 'ArrowRight'],
  jump: ['Space'],
  sprint: ['ShiftLeft'],
  crouch: ['ControlLeft'],
  interact: ['KeyE'],
};

const keyState = new Map();  // keyCode → { pressed, justPressed, justReleased }

window.addEventListener('keydown', e => {
  if (!keyState.has(e.code)) keyState.set(e.code, { pressed: false, justPressed: false, justReleased: false });
  const s = keyState.get(e.code);
  if (!s.pressed) s.justPressed = true;
  s.pressed = true;
});

window.addEventListener('keyup', e => {
  const s = keyState.get(e.code);
  if (s) { s.pressed = false; s.justReleased = true; }
});

function sampleInput() {
  const actions = {};
  for (const [action, codes] of Object.entries(ACTION_MAP)) {
    actions[action] = codes.some(c => keyState.get(c)?.pressed ?? false);
    actions[action + 'JustPressed'] = codes.some(c => keyState.get(c)?.justPressed ?? false);
    actions[action + 'JustReleased'] = codes.some(c => keyState.get(c)?.justReleased ?? false);
  }
  // Clear transient flags
  for (const s of keyState.values()) { s.justPressed = false; s.justReleased = false; }
  return actions;
}
```

Key points:
- **Action map** decouples logical actions from physical keys.
- **Transient flags** (`justPressed`) are cleared after sampling — no double-trigger.
- **Remappable** — just change `ACTION_MAP`.

## Camera System

```js
class CameraController {
  constructor(camera, target) {
    this.camera = camera;
    this.target = target;  // object to follow
    this.offset = new THREE.Vector3(0, 1.8, 5);  // third-person default
    this.yaw = 0;
    this.pitch = 0;
    this.minPitch = -Math.PI / 2 + 0.1;
    this.maxPitch = Math.PI / 2 - 0.1;
    this.distance = 5;
    this.minDist = 1;
    this.maxDist = 15;
  }

  update(input, dt) {
    if (input.mouseLocked) {
      this.yaw -= input.mouseDeltaX * 0.002;
      this.pitch = THREE.MathUtils.clamp(this.pitch - input.mouseDeltaY * 0.002, this.minPitch, this.maxPitch);
    }
    if (input.wheelDelta) this.distance = THREE.MathUtils.clamp(this.distance - input.wheelDelta * 0.5, this.minDist, this.maxDist);

    // Spherical offset
    const offset = new THREE.Vector3();
    offset.x = this.distance * Math.sin(this.yaw) * Math.cos(this.pitch);
    offset.y = this.distance * Math.sin(this.pitch);
    offset.z = this.distance * Math.cos(this.yaw) * Math.cos(this.pitch);

    const targetPos = this.target.position.clone().add(new THREE.Vector3(0, 1.6, 0)); // eye level
    const desiredPos = targetPos.clone().add(offset);

    // Smooth follow
    this.camera.position.lerp(desiredPos, 1 - Math.exp(-dt * 10));
    this.camera.lookAt(targetPos);
  }

  setMode(mode) { /* first-person, third-person, cinematic */ }
}
```

Key points:
- **Smooth follow** with lerp + exponential decay (frame-rate independent).
- **Mode switching** (first/third person) changes offset and control scheme.
- **Target-relative** — camera follows any object.

## ECS vs Inheritance

| Approach | When to use |
|---|---|
| **Plain Three.js + objects** | Small projects, < 50 entities, simple logic |
| **Minimal ECS (bitecs, miniplex)** | Medium projects, 50–500 entities, clear system separation |
| **Full ECS (ECSY, bevy_ecs via WASM)** | Large projects, 500+ entities, complex queries, hot-reload |

**Recommendation for this skill**: **Plain Three.js + optional bitecs**. Start simple; add ECS when entity count or system complexity demands it. The skill provides patterns for both.

### Minimal ECS pattern (bitecs)

```js
import { defineComponent, defineQuery, createWorld } from 'bitecs';

const Position = defineComponent({ x: 'f32', y: 'f32', z: 'f32' });
const Velocity = defineComponent({ x: 'f32', y: 'f32', z: 'f32' });
const Player = defineComponent({ speed: 'f32' });

const world = createWorld();
const entity = addEntity(world);
Position.x[entity] = 0; Position.y[entity] = 1.5; Position.z[entity] = 0;
Velocity.x[entity] = 0; Velocity.y[entity] = 0; Velocity.z[entity] = 0;
Player.speed[entity] = 5;

const moveQuery = defineQuery([Position, Velocity, Player]);

function moveSystem(world, dt) {
  for (const entity of moveQuery(world)) {
    Position.x[entity] += Velocity.x[entity] * dt;
    Position.y[entity] += Velocity.y[entity] * dt;
    Position.z[entity] += Velocity.z[entity] * dt;
  }
}
```

## State Machine (Game States)

```js
const GameState = {
  LOADING: 'loading',
  MENU: 'menu',
  PLAYING: 'playing',
  PAUSED: 'paused',
  GAME_OVER: 'game_over',
};

class StateMachine {
  constructor(initialState) {
    this.current = initialState;
    this.previous = null;
    this.handlers = new Map();
  }

  addState(name, { enter, update, exit }) {
    this.handlers.set(name, { enter, update, exit });
  }

  transition(to) {
    const from = this.current;
    if (this.handlers.has(from) && this.handlers.get(from).exit) {
      this.handlers.get(from).exit(this);
    }
    this.previous = this.current;
    this.current = to;
    if (this.handlers.has(to) && this.handlers.get(to).enter) {
      this.handlers.get(to).enter(this);
    }
  }

  update(dt) {
    if (this.handlers.has(this.current) && this.handlers.get(this.current).update) {
      this.handlers.get(this.current).update(this, dt);
    }
  }
}
```

Key points:
- **Enter/Update/Exit** lifecycle per state.
- **Transition** runs exit → enter.
- **No implicit transitions** — explicit `transition()` calls.

## Scene Graph & Plugin System

```js
// Plugin interface
const Plugin = {
  name: 'plugin-name',
  init(world, assets) {},
  update(world, dt) {},
  cleanup() {},
};

// Core registers plugins
class GameCore {
  constructor() {
    this.plugins = [];
    this.world = createWorld();
  }

  register(plugin) {
    this.plugins.push(plugin);
    plugin.init(this.world, this.assets);
  }

  update(dt) {
    for (const p of this.plugins) p.update(this.world, dt);
  }
}
```

Use cases: loading screens, minimap, debug overlay, save system, audio manager — each as a plugin.

## Performance Budgets (Web)

| Metric | Desktop | Mobile |
|---|---|---|
| Frame time | ≤ 16.67 ms (60 fps) | ≤ 33.33 ms (30 fps) |
| Draw calls | ≤ 200 | ≤ 80 |
| Triangles | ≤ 500k | ≤ 150k |
| Texture memory | ≤ 256 MB | ≤ 100 MB |
| Draw call batches | ≤ 50 | ≤ 20 |
| Physics steps/frame | 1 (fixed 60 Hz) | 1 (fixed 30–60 Hz) |
| JS heap | ≤ 100 MB | ≤ 50 MB |

**Rule**: Measure first (`renderer.info`, `performance.now()`, Rapier `timestep`). Optimize only what exceeds budget.

---

## Integration Checklist (Agent)

When the user asks for a game architecture, the agent MUST:

1. Ask: **target platform** (desktop/mobile/VR), **scope** (prototype/vertical slice/full game).
2. Propose: **architecture style** (plain / bitecs / ECSY) + **physics engine** (Rapier recommended).
3. Deliver: **game loop** + **input** + **camera** + **state machine** + **plugin skeleton** as starter code.
4. Document: **performance budgets**, **determinism requirements**, **testing strategy**.
5. Verify: **smoke test** (character moves, collides, 60fps in empty scene).