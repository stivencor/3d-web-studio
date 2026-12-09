# Game Animation Systems (Three.js + Rapier)

Contents: Animation Architecture · State Machines · Blending · Root Motion · Procedural IK · Procedural Animation · Foot Placement · Animation Events · Performance · Integration Checklist

## Animation Architecture Philosophy

Animation in games is not just playback — it is **state-driven, blended, and often procedural**. The skill provides patterns so the agent writes correct, performant animation systems.

Core principles:
- **State machine first** — every animated entity has an explicit state machine.
- **Blending is mandatory** — hard cuts look broken; crossfade, additive, and sync groups are standard.
- **Root motion vs in-place** — choose per animation; root motion drives capsule, in-place drives visual only.
- **Procedural over baked** — IK, foot placement, procedural walk cycles beat baked keys for adaptability.
- **Events over polling** — animation events (footstep, hit, land) drive gameplay, not frame polling.

---

## Animation State Machine

### State Definition

```js
const AnimState = {
  IDLE: 'idle',
  WALK: 'walk',
  RUN: 'run',
  JUMP_START: 'jump_start',
  JUMP_AIR: 'jump_air',
  JUMP_LAND: 'jump_land',
  FALL: 'fall',
  CROUCH: 'crouch',
  CROUCH_WALK: 'crouch_walk',
  ATTACK: 'attack',
  HIT: 'hit',
  DEATH: 'death',
  INTERACT: 'interact',
};

const StateTransitions = {
  [AnimState.IDLE]:       ['walk', 'run', 'jump_start', 'crouch', 'attack', 'interact'],
  [AnimState.WALK]:       ['idle', 'run', 'jump_start', 'crouch', 'attack'],
  [AnimState.RUN]:        ['idle', 'walk', 'jump_start', 'attack'],
  [AnimState.JUMP_START]: ['jump_air'],
  [AnimState.JUMP_AIR]:   ['jump_land', 'fall'],
  [AnimState.JUMP_LAND]:  ['idle', 'walk', 'run'],
  [AnimState.FALL]:       ['jump_land'],
  [AnimState.CROUCH]:     ['idle', 'crouch_walk'],
  [AnimState.CROUCH_WALK]:['crouch', 'idle'],
  [AnimState.ATTACK]:     ['idle', 'hit'],
  [AnimState.HIT]:        ['idle', 'death'],
  [AnimState.DEATH]:      [],
  [AnimState.INTERACT]:   ['idle'],
};
```

### State Machine Implementation

```js
class AnimStateMachine {
  constructor(animator) {
    this.animator = animator;  // Three.js AnimationMixer wrapper
    this.currentState = AnimState.IDLE;
    this.previousState = null;
    this.transitionTime = 0.2;  // default crossfade
    this.stateStartTime = 0;
    this.callbacks = new Map(); // state → { enter, update, exit }
  }

  setTransitionTime(time) { this.transitionTime = time; }

  addState(name, { enter, update, exit, transitions = [] }) {
    this.callbacks.set(name, { enter, update, exit, transitions });
  }

  canTransition(to) {
    const allowed = this.callbacks.get(this.currentState)?.transitions ?? [];
    return allowed.includes(to);
  }

  requestState(to, transitionTime = null) {
    if (!this.canTransition(to)) {
      console.warn(`Invalid transition: ${this.currentState} → ${to}`);
      return false;
    }
    this.transition(to, transitionTime ?? this.transitionTime);
    return true;
  }

  transition(to, duration) {
    this.previousState = this.currentState;
    this.currentState = to;
    this.stateStartTime = performance.now() / 1000;

    // Crossfade animation
    const fromAction = this.animator.getAction(this.previousState);
    const toAction = this.animator.getAction(to);
    if (fromAction && toAction) {
      fromAction.crossFadeTo(toAction, duration, true);
      toAction.reset().play();
    } else if (toAction) {
      toAction.reset().play();
    }

    // Callbacks
    if (this.callbacks.has(this.previousState) && this.callbacks.get(this.previousState).exit) {
      this.callbacks.get(this.previousState).exit(this);
    }
    if (this.callbacks.has(this.currentState) && this.callbacks.get(this.currentState).enter) {
      this.callbacks.get(this.currentState).enter(this);
    }
  }

  update(dt) {
    if (this.callbacks.has(this.currentState) && this.callbacks.get(this.currentState).update) {
      this.callbacks.get(this.currentState).update(this, dt);
    }

    // Handle animation events
    const action = this.animator.getAction(this.currentState);
    if (action) {
      const mixer = this.animator.mixer;
      // Check for events (requires THREE.AnimationAction event system or custom)
    }
  }

  getStateTime() {
    return performance.now() / 1000 - this.stateStartTime;
  }
}
```

### Usage Example

```js
const fsm = new AnimStateMachine(animator);

fsm.addState(AnimState.IDLE, {
  transitions: ['walk', 'run', 'jump_start', 'crouch'],
  enter: (fsm) => { console.log('Entering idle'); },
});

fsm.addState(AnimState.WALK, {
  transitions: ['idle', 'run', 'jump_start'],
  enter: (fsm) => { console.log('Entering walk'); },
});

fsm.addState(AnimState.JUMP_START, {
  transitions: ['jump_air'],
  enter: (fsm) => {
    fsm.animator.getAction(AnimState.JUMP_START).setLoop(THREE.LoopOnce);
    fsm.animator.getAction(AnimState.JUMP_START).clampWhenFinished = true;
  },
});

fsm.addState(AnimState.JUMP_AIR, {
  transitions: ['jump_land', 'fall'],
  enter: (fsm) => { /* wait for landing */ },
  update: (fsm, dt) => {
    if (fsm.animator.isGrounded()) fsm.requestState(AnimState.JUMP_LAND);
    else if (fsm.getStateTime() > 2) fsm.requestState(AnimState.FALL); // safety
  },
});

// Request transitions
if (input.moveForward) fsm.requestState(input.sprint ? AnimState.RUN : AnimState.WALK);
else fsm.requestState(AnimState.IDLE);

if (input.jumpJustPressed && fsm.canTransition(AnimState.JUMP_START)) {
  fsm.requestState(AnimState.JUMP_START);
}
```

---

## Blending Techniques

### Crossfade (Standard)

```js
function crossfade(fromAction, toAction, duration = 0.2) {
  if (!fromAction || !toAction) return;
  fromAction.crossFadeTo(toAction, duration, true);
  toAction.reset().play();
}
```

### Additive Blending (Layering)

```js
// Base layer: locomotion (walk/run)
// Additive layer: upper body (aim, reload, gesture)

const baseAction = animator.getAction('walk');
const additiveAction = animator.getAction('aim');

baseAction.play();
additiveAction.play();
additiveAction.weight = 1.0;  // full additive weight
additiveAction.blendMode = THREE.AdditiveAnimationBlendMode;
```

### Sync Groups (Footstep Synchronization)

```js
// Multiple animations that must stay in sync (e.g., walk + weapon sway)
const walkAction = animator.getAction('walk');
const swayAction = animator.getAction('weapon_sway');

walkAction.syncWith(swayAction); // Three.js r150+

// Or manual sync via time
function syncAnimations(actions, masterAction) {
  const masterTime = masterAction.time;
  for (const action of actions) {
    if (action !== masterAction) {
      action.time = masterTime % action.getClip().duration;
    }
  }
}
```

### Blend Trees (2D/1D)

```js
// 1D Blend Tree: speed → animation
const walkAction = animator.getAction('walk');
const runAction = animator.getAction('run');

function updateLocomotionBlend(speed) {
  const walkWeight = THREE.MathUtils.clamp((4 - speed) / 4, 0, 1);  // walk up to 4 m/s
  const runWeight = THREE.MathUtils.clamp((speed - 2) / 4, 0, 1);   // run from 2 m/s

  walkAction.setEffectiveWeight(walkWeight);
  runAction.setEffectiveWeight(runWeight);
}

// 2D Blend Tree: speed + direction → animation
// Requires 4 animations: walk_fwd, walk_back, walk_left, walk_right
function update2DBlend(speed, direction) {
  // direction: -1 (back) to 1 (fwd), lateral: -1 (left) to 1 (right)
  const fwdWeight = THREE.MathUtils.clamp((direction + 1) / 2, 0, 1);
  const latWeight = THREE.MathUtils.clamp((lateral + 1) / 2, 0, 1);
  // Blend 4 animations based on weights...
}
```

---

## Root Motion vs In-Place

| Approach | When to Use | Pros | Cons |
|---|---|---|---|
| **Root Motion** | Locomotion (walk, run, jump), cinematic | Capsule driven by animation; natural foot locking | Harder to blend, physics sync needed |
| **In-Place** | Upper body, gestures, combat, idle | Easy blending, full code control | Foot sliding if not careful |

### Root Motion with Rapier

```js
function applyRootMotion(controller, animationDelta, dt) {
  // animationDelta: { translation: [x,y,z], rotation: quat } from animation
  // Apply to Rapier character controller
  const movement = new RAPIER.Vector3(
    animationDelta.translation[0],
    0,  // vertical handled by jump/gravity
    animationDelta.translation[2]
  );
  controller.computeColliderMovement(movement);
}

// Sync capsule rotation
controller.computeColliderMovement(new RAPIER.Vector3(0, 0, 0));
const rot = controller.rotation(); // quaternion
mesh.quaternion.slerp(new THREE.Quaternion(rot.x, rot.y, rot.z, rot.w), 0.1);
```

### Root Motion Extraction (from glTF)

```js
function extractRootMotion(animationClip, rootJointName = 'Hips') {
  const tracks = animationClip.tracks.filter(t => t.name.startsWith(rootJointName));
  const translationTrack = tracks.find(t => t.name.endsWith('.position'));
  const rotationTrack = tracks.find(t => t.name.endsWith('.quaternion'));

  const frames = [];
  const times = translationTrack.times;
  for (let i = 0; i < times.length; i++) {
    const t = times[i];
    const posIdx = i * 3;
    const rotIdx = i * 4;
    frames.push({
      time: t,
      translation: [
        translationTrack.values[posIdx],
        translationTrack.values[posIdx + 1],
        translationTrack.values[posIdx + 2]
      ],
      rotation: [
        rotationTrack.values[rotIdx],
        rotationTrack.values[rotIdx + 1],
        rotationTrack.values[rotIdx + 2],
        rotationTrack.values[rotIdx + 3]
      ]
    });
  }
  return frames;
}
```

---

## Procedural IK (Inverse Kinematics)

### Two-Bone IK (Legs, Arms)

```js
function solveTwoBoneIK(target, hip, knee, ankle, poleTarget = null) {
  // hip, knee, ankle: THREE.Object3D (joints)
  // target: THREE.Vector3 (world position where foot should be)
  // poleTarget: optional THREE.Vector3 for knee direction

  const hipPos = new THREE.Vector3();
  const kneePos = new THREE.Vector3();
  const anklePos = new THREE.Vector3();
  hip.getWorldPosition(hipPos);
  knee.getWorldPosition(kneePos);
  ankle.getWorldPosition(anklePos);

  const upperLen = hipPos.distanceTo(kneePos);
  const lowerLen = kneePos.distanceTo(anklePos);
  const totalLen = upperLen + lowerLen;

  const targetPos = target.clone();
  const hipToTarget = targetPos.clone().sub(hipPos);
  const dist = hipPos.distanceTo(targetPos);

  // Clamp to reachable range
  const maxReach = totalLen * 0.99;
  const minReach = Math.abs(upperLen - lowerLen) * 1.01;
  const clampedDist = THREE.MathUtils.clamp(dist, minReach, maxReach);

  // Law of cosines for knee angle
  const cosKnee = (upperLen * upperLen + lowerLen * lowerLen - clampedDist * clampedDist) / (2 * upperLen * lowerLen);
  const kneeAngle = Math.acos(THREE.MathUtils.clamp(cosKnee, -1, 1));

  // Hip angle (law of cosines)
  const cosHip = (upperLen * upperLen + clampedDist * clampedDist - lowerLen * lowerLen) / (2 * upperLen * clampedDist);
  const hipAngle = Math.acos(THREE.MathUtils.clamp(cosHip, -1, 1));

  // Build rotation quaternions
  const hipToTargetDir = targetPos.clone().sub(hipPos).normalize();
  const hipAxis = new THREE.Vector3(0, 1, 0).cross(hipToTargetDir).normalize();
  const hipAngleRad = hipPos.angleTo(targetPos);

  // Apply rotations (simplified — use proper IK solver in production)
  // This is a simplified version; use FABRIK or CCD for production

  return { hipAngle, kneeAngle };
}
```

### FABRIK (Forward And Backward Reaching IK)

```js
function solveFABRIK(joints, target, tolerance = 0.01, maxIter = 10) {
  // joints: array of { position: THREE.Vector3, length: number }
  // target: THREE.Vector3
  // Modifies joints in place

  const rootPos = joints[0].position.clone();
  const targetDist = joints[0].position.distanceTo(target);

  // Check reachability
  const totalLength = joints.reduce((sum, j) => sum + j.length, 0);
  if (target.distanceTo(joints[0].position) > totalLength) {
    // Target unreachable — stretch toward target
    for (let i = 1; i < joints.length; i++) {
      const dir = joints[i].position.clone().sub(joints[i - 1].position).normalize();
      joints[i].position.copy(joints[i - 1].position).add(dir.multiplyScalar(joints[i].length));
    }
    return;
  }

  for (let iter = 0; iter < maxIter; iter++) {
    // Forward reaching
    joints[joints.length - 1].position.copy(target);
    for (let i = joints.length - 2; i >= 0; i--) {
      const dir = joints[i].position.clone().sub(joints[i + 1].position).normalize();
      joints[i].position.copy(joints[i + 1].position).add(dir.multiplyScalar(joints[i + 1].length));
    }

    // Backward reaching
    joints[0].position.copy(rootPos);
    for (let i = 1; i < joints.length; i++) {
      const dir = joints[i].position.clone().sub(joints[i - 1].position).normalize();
      joints[i].position.copy(joints[i - 1].position).add(dir.multiplyScalar(joints[i].length));
    }

    if (joints[joints.length - 1].position.distanceTo(target) < tolerance) break;
  }
}
```

### Foot Placement (IK + Raycast)

```js
function placeFoot(controller, footBone, hipBone, kneeBone, ankleBone, rayOrigin, rayDir, maxDist = 1.5) {
  // 1. Raycast from hip down to find ground
  const rayOrigin = hipBone.getWorldPosition(new THREE.Vector3());
  rayOrigin.y += 0.5; // slightly above hip
  const rayDir = new THREE.Vector3(0, -1, 0);

  // Rapier raycast
  const hit = physicsWorld.castRay(rayOrigin, rayDir, 2.0, filter);
  if (!hit) return false; // no ground

  const groundPoint = new THREE.Vector3().copy(rayOrigin).addScaledVector(rayDir, hit.toi);

  // 2. Solve IK for this foot
  const hip = hipBone.getWorldPosition(new THREE.Vector3());
  const target = groundPoint.clone();
  target.y += 0.05; // slight offset above ground

  solveTwoBoneIK(target, hipBone, kneeBone, ankleBone);

  // 3. Orient foot to ground normal
  const normal = hit.normal; // from Rapier
  const up = new THREE.Vector3(0, 1, 0);
  const quat = new THREE.Quaternion().setFromUnitVectors(up, normal);
  ankleBone.quaternion.slerp(quat, 0.5);

  return true;
}
```

---

## Procedural Animation

### Walk Cycle (Procedural)

```js
class ProceduralWalk {
  constructor(character, config = {}) {
    this.character = character;
    this.speed = config.speed || 5;
    this.stride = config.stride || 1.0;
    this.height = config.height || 0.1;
    this.phase = 0;
    this.leftFoot = character.getBone('left_foot');
    this.rightFoot = character.getBone('right_foot');
    this.leftKnee = character.getBone('left_knee');
    this.rightKnee = character.getBone('right_knee');
    this.hips = character.getBone('hips');
    this.spine = character.getBone('spine');
  }

  update(dt, speed, controller) {
    if (speed < 0.1) return; // idle

    this.phase += dt * speed * 2; // cycles per second

    const leftPhase = this.phase;
    const rightPhase = this.phase + Math.PI;

    // Foot positions
    const leftY = Math.max(0, Math.sin(leftPhase * 2)) * this.height;
    const rightY = Math.max(0, Math.sin(rightPhase * 2)) * this.height;

    const leftX = Math.sin(leftPhase) * this.stride * 0.5;
    const rightX = Math.sin(rightPhase) * this.stride * 0.5;

    // Apply via IK
    this.placeFoot(this.leftFoot, leftX, leftY, 0);
    this.placeFoot(this.rightFoot, rightX, rightY, 0);

    // Hip sway
    const hipSway = Math.sin(this.phase * 2) * 0.05;
    this.hips.position.x = hipSway;

    // Spine counter-rotation
    this.spine.rotation.z = -hipSway * 0.5;
  }

  placeFoot(foot, x, y, z) {
    // Use IK to place foot at relative position
  }
}
```

### Look-at / Head Tracking

```js
function lookAt(target, headBone, chestBone, headWeight = 1.0, chestWeight = 0.3) {
  const headPos = headBone.getWorldPosition(new THREE.Vector3());
  const dir = target.clone().sub(headPos).normalize();

  const headQuat = new THREE.Quaternion().setFromUnitVectors(
    new THREE.Vector3(0, 0, 1), dir
  );
  headBone.quaternion.slerp(headQuat, headWeight);

  if (chestBone) {
    const chestQuat = new THREE.Quaternion().setFromUnitVectors(
      new THREE.Vector3(0, 0, 1), dir
    );
    chestBone.quaternion.slerp(chestQuat, chestWeight);
  }
}
```

---

## Animation Events (Gameplay Integration)

```js
// Define events in animation data
const animationEvents = {
  'walk': [
    { time: 0.25, name: 'footstep_left', data: { foot: 'left' } },
    { time: 0.75, name: 'footstep_right', data: { foot: 'right' } },
  ],
  'attack': [
    { time: 0.3, name: 'hitbox_enable', data: { damage: 25 } },
    { time: 0.5, name: 'hitbox_disable' },
    { time: 0.8, name: 'attack_end' },
  ],
};

// Event listener in game loop
function checkAnimationEvents(animator, dt) {
  for (const action of animator.mixer._actions) {
    if (!action.isRunning()) continue;
    const clip = action.getClip();
    const events = animationEvents[clip.name];
    if (!events) continue;

    const prevTime = action.time - dt;
    const currTime = action.time;

    for (const event of events) {
      if (event.time > prevTime && event.time <= currTime) {
        dispatchAnimationEvent(event.name, event.data);
      }
    }
  }
}

// Event handlers
function dispatchAnimationEvent(name, data) {
  switch (name) {
    case 'footstep_left': playFootstepSound('left', data); break;
    case 'footstep_right': playFootstepSound('right', data); break;
    case 'hitbox_enable': enableHitbox(data.damage); break;
    case 'hitbox_disable': disableHitbox(); break;
    case 'attack_end': onAttackEnd(); break;
  }
}
```

---

## Performance & Optimization

| Technique | When to Use |
|---|---|
| **GPU Skinning** | Always (Three.js default) |
| **Animation Instancing** | Many identical animated meshes (crowds) |
| **Animation Compression** | Large clips (quantize times, remove redundant keys) |
| **LOD Animations** | Distant characters → fewer bones, lower fps |
| **Culling Animations** | Don't update animations for culled meshes |
| **Async Loading** | Load clips off main thread (Web Workers) |

### Animation Culling

```js
function updateAnimations(mixer, camera, dt) {
  const frustum = new THREE.Frustum();
  const projScreenMatrix = new THREE.Matrix4().multiplyMatrices(
    camera.projectionMatrix, camera.matrixWorldInverse
  );
  frustum.setFromProjectionMatrix(projScreenMatrix);

  for (const action of mixer._actions) {
    if (!action.isRunning()) continue;
    const root = action.getClip().tracks[0].name.split('.')[0];
    const rootObj = scene.getObjectByName(root);
    if (rootObj && rootObj.frustumCulled && !frustum.intersectsObject(rootObj)) {
      // Option 1: pause (saves CPU)
      // action.paused = true;
      // Option 2: keep running but don't blend (for sync)
    }
  }
}
```

---

## Integration Checklist (Agent)

When adding animation to a project, the agent MUST:

1. [ ] Define state machine with explicit transitions.
2. [ ] Use crossfade for all transitions (no hard cuts).
3. [ ] Choose root motion vs in-place per animation.
4. [ ] Implement procedural IK for feet (two-bone or FABRIK).
4. [ ] Add animation events for gameplay (footsteps, hitboxes).
5. [ ] Use additive layers for upper body (aim, reload).
5. [ ] Implement look-at for head/chest.
6. [ ] Test blending at transition boundaries (no pops).
7. [ ] Profile animation update time (< 2 ms).
8. [ ] Test transitions at boundary speeds (walk↔run, jump↔land).
8. [ ] Document state machine diagram and transition rules.