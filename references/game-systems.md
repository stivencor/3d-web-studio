# Game Systems (Three.js + Rapier)

Contents: Character Controller Complete · Camera System · Input System · Game Loop · Save/Load · UI/HUD · Audio · Particles · Debug Tools · Performance · Integration Checklist

## Character Controller Complete (Rapier)

### Full Character Controller Class

```js
class CharacterController {
  constructor(world, config = {}) {
    this.world = world;
    this.config = {
      height: config.height || 1.8,
      radius: config.radius || 0.45,
      stepOffset: config.stepOffset || 0.15,
      slopeLimit: config.slopeLimit || 45,
      minSlideAngle: config.minSlideAngle || 10,
      maxSpeed: config.maxSpeed || 5,
      sprintMultiplier: config.sprintMultiplier || 1.6,
      jumpImpulse: config.jumpImpulse || 10,
      coyoteTime: config.coyoteTime || 0.1,
      jumpBuffer: config.jumpBuffer || 0.1,
      airControl: config.airControl || 0.3,
      gravity: config.gravity || -9.81,
      ...config,
    };

    this.controller = null;
    this.body = null;
    this.mesh = null;
    this.camera = null;

    // State
    this.velocity = new THREE.Vector3();
    this.input = {
      forward: false, backward: false, left: false, right: false,
      jump: false, sprint: false, crouch: false,
    };
    this.inputBuffer = {
      jump: 0,
      jumpPressed: false,
    };
    this.coyoteTimer = 0;
    this.isGrounded = false;
    this.wasGrounded = false;
    this.crouching = false;
    this.crouchHeight = this.config.height * 0.5;

    // Camera
    this.cameraOffset = new THREE.Vector3(0, 1.6, 0);
    this.cameraYaw = 0;
    this.cameraPitch = 0;

    // Animation
    this.animator = null;
    this.animState = 'idle';

    // Callbacks
    this.onLand = null;
    this.onJump = null;
    this.onHit = null;
  }

  async init(threeScene, camera, rapierWorld) {
    this.scene = threeScene;
    this.camera = camera;
    this.world = rapierWorld;

    // Create Rapier character controller
    const ccDesc = RAPIER.CharacterControllerDesc
      .setSlopeLimit(this.config.slopeLimit * Math.PI / 180)
      .setStepOffset(this.config.stepOffset)
      .setMinSlideAngle(this.config.minSlideAngle * Math.PI / 180)
      .setMaxPenetrationCorrection(0.01)
      .setApplyImpulsesToDynamicBodies(true)
      .setSnapToGroundDistance(0.05);

    this.controller = rapierWorld.createCharacterController(ccDesc);

    // Kinematic body for visual representation
    this.body = rapierWorld.createRigidBody(
      RAPIER.RigidBodyDesc.kinematicPosition()
        .setTranslation(0, this.config.height / 2, 0)
    );
    this.collider = rapierWorld.createCollider(
      RAPIER.ColliderDesc.capsule(this.config.height / 2 - this.config.radius, this.config.radius),
      this.body
    );

    // Visual mesh
    this.createVisualMesh();

    // Camera setup
    this.cameraOffset.y = this.config.height * 0.9;
  }

  createVisualMesh() {
    const geo = new THREE.CapsuleGeometry(0.45, 0.9, 8, 16);
    const mat = new THREE.MeshStandardMaterial({ color: 0x3a5a8c, roughness: 0.95 });
    this.mesh = new THREE.Mesh(geo, mat);
    this.mesh.castShadow = true;
    this.mesh.receiveShadow = true;
  }

  update(input, dt, camera) {
    this.input = { ...input };
    this.camera = camera;

    // Handle jump buffering
    if (this.input.jump) this.inputBuffer.jump = this.config.jumpBuffer;
    else this.inputBuffer.jump = Math.max(0, this.inputBuffer.jump - dt);

    // Coyote time
    if (this.isGrounded) this.coyoteTimer = this.config.coyoteTime;
    else this.coyoteTimer = Math.max(0, this.coyoteTimer - dt);

    // Crouch handling
    if (this.input.crouch && !this.crouching) this.startCrouch();
    else if (!this.input.crouch && this.crouching) this.endCrouch();

    // Movement
    this.computeMovement();

    // Jump
    if (this.inputBuffer.jump > 0 && this.canJump()) {
      this.jump();
      this.inputBuffer.jump = 0;
    }

    // Step character controller
    this.controller.step();

    // Update grounded state
    this.wasGrounded = this.isGrounded;
    this.isGrounded = this.checkGrounded();

    // Sync visual mesh
    this.syncVisual();

    // Update camera
    this.updateCamera();

    // Animation state
    this.updateAnimationState();
  }

  computeMovement() {
    const forward = new RAPIER.Vector3(
      -Math.sin(this.camera.rotation.y),
      0,
      -Math.cos(this.camera.rotation.y)
    );
    const right = new RAPIER.Vector3(
      Math.cos(this.camera.rotation.y),
      0,
      -Math.sin(this.camera.rotation.y)
    );

    let moveX = 0, moveZ = 0;
    if (this.input.forward) { moveX += forward.x; moveZ += forward.z; }
    if (this.input.backward) { moveX -= forward.x; moveZ -= forward.z; }
    if (this.input.left) { moveX -= right.x; moveZ -= right.z; }
    if (this.input.right) { moveX += right.x; moveZ += right.z; }

    const len = Math.hypot(moveX, moveZ);
    if (len > 0) { moveX /= len; moveZ /= len; }

    const speed = this.input.sprint ? this.config.maxSpeed * this.config.sprintMultiplier : this.config.maxSpeed;
    const airMult = this.isGrounded ? 1 : this.config.airControl;

    const velocity = new RAPIER.Vector3(
      moveX * speed * airMult,
      0,
      moveZ * speed * airMult
    );

    this.controller.computeColliderMovement(velocity);
  }

  canJump() {
    return (this.isGrounded || this.coyoteTimer > 0) && !this.crouching;
  }

  jump() {
    this.controller.jump({ x: 0, y: this.config.jumpImpulse, z: 0 }, true);
    this.coyoteTimer = 0;
    this.inputBuffer.jump = 0;
    if (this.onJump) this.onJump();
  }

  startCrouch() {
    this.crouching = true;
    // Reduce capsule height
    this.controller.setSlopeLimit(this.config.slopeLimit * Math.PI / 180);
    // Adjust camera height
    this.cameraOffset.y = this.config.height * 0.5;
  }

  endCrouch() {
    // Check if we can stand up (raycast up)
    if (this.canStandUp()) {
      this.crouching = false;
      this.cameraOffset.y = this.config.height * 0.9;
    }
  }

  canStandUp() {
    // Raycast up from head
    const ray = new RAPIER.Ray(
      new RAPIER.Vector3(this.body.translation().x, this.body.translation().y + this.config.height * 0.5, this.body.translation().z),
      new RAPIER.Vector3(0, 1, 0)
    );
    const hit = this.world.castRay(ray, 0.5, RAPIER.QueryFilterFlags.EXCLUDE_SENSORS);
    return !hit;
  }

  checkGrounded() {
    // Rapier doesn't expose grounded directly; check velocity and recent contact
    return Math.abs(this.controller.velocity().y) < 0.05;
  }

  syncVisual() {
    const pos = this.controller.position();
    this.mesh.position.set(pos.x, pos.y, pos.z);
    this.body.setTranslation(pos.x, pos.y, pos.z);
  }

  updateCamera() {
    const pos = this.controller.position();
    const targetPos = new THREE.Vector3(
      pos.x + this.cameraOffset.x,
      pos.y + this.cameraOffset.y,
      pos.z + this.cameraOffset.z
    );
    this.camera.position.lerp(targetPos, 0.15);
    this.camera.lookAt(pos.x, pos.y + this.config.height * 0.5, pos.z);
  }

  updateAnimationState() {
    const speed = this.controller.velocity();
    const horizontalSpeed = Math.hypot(speed.x, speed.z);

    if (!this.isGrounded) {
      this.setAnimState(speed.y > 0 ? 'jump' : 'fall');
    } else if (this.crouching) {
      this.setAnimState('crouch');
    } else if (horizontalSpeed > 0.5) {
      this.setAnimState(this.input.sprint ? 'run' : 'walk');
    } else {
      this.setAnimState('idle');
    }
  }

  setAnimState(state) {
    if (this.animState !== state && this.animator) {
      this.animState = state;
      const action = this.animator.getAction(state);
      if (action) {
        const current = this.animator.getAction(this.animState);
        if (current) current.crossFadeTo(action, 0.2, true);
        else action.play();
      }
    }
  }

  // Input handling
  setInput(key, value) {
    if (key in this.input) this.input[key] = value;
  }

  // Camera control
  setCameraYaw(yaw) { this.cameraYaw = yaw; }
  setCameraPitch(pitch) { this.cameraPitch = Math.max(-Math.PI/2 + 0.1, Math.min(Math.PI/2 - 0.1, pitch)); }

  // Damage/knockback
  applyKnockback(force, direction) {
    const impulse = new RAPIER.Vector3(
      direction.x * force,
      direction.y * force,
      direction.z * force
    );
    this.controller.computeColliderMovement(impulse);
  }

  // Interaction
  interact() {
    // Raycast forward
    const ray = new RAPIER.Ray(
      new RAPIER.Vector3(this.camera.position.x, this.camera.position.y, this.camera.position.z),
      new RAPIER.Vector3(
        -Math.sin(this.camera.rotation.y),
        0,
        -Math.cos(this.camera.rotation.y)
      )
    );
    const hit = this.world.castRay(ray, 3.0, RAPIER.QueryFilterFlags.EXCLUDE_SENSORS);
    return hit;
  }
}
```

---

## Camera System (Complete)

```js
class CameraSystem {
  constructor(camera, config = {}) {
    this.camera = camera;
    this.target = null;
    this.mode = config.mode || 'third'; // 'first', 'third', 'cinematic'
    this.offset = new THREE.Vector3(0, 1.6, 5);
    this.yaw = 0;
    this.pitch = 0;
    this.minPitch = -Math.PI / 2 + 0.1;
    this.maxPitch = Math.PI / 2 - 0.1;
    this.distance = 5;
    this.minDist = 1;
    this.maxDist = 15;
    this.smoothing = 0.15;
    this.fov = 75;
    this.shake = { intensity: 0, decay: 0.9, offset: new THREE.Vector3() };
  }

  setTarget(target) { this.target = target; }

  setMode(mode) {
    this.mode = mode;
    if (mode === 'first') {
      this.offset.set(0, 1.6, 0);
    } else if (mode === 'third') {
      this.offset.set(0, 1.6, 5);
    }
  }

  update(input, dt) {
    if (!this.target) return;

    // Input rotation
    if (input.mouseLocked) {
      this.yaw -= input.mouseDeltaX * 0.002;
      this.pitch = THREE.MathUtils.clamp(this.pitch - input.mouseDeltaY * 0.002, this.minPitch, this.maxPitch);
    }

    if (input.wheelDelta) {
      this.distance = THREE.MathUtils.clamp(this.distance - input.wheelDelta * 0.5, this.minDist, this.maxDist);
    }

    // Camera shake
    if (this.shake.intensity > 0.01) {
      this.shake.offset.set(
        (Math.random() - 0.5) * this.shake.intensity,
        (Math.random() - 0.5) * this.shake.intensity,
        0
      );
      this.shake.intensity *= this.shake.decay;
    }

    this.updateCameraPosition();
  }

  updateCameraPosition() {
    if (!this.target) return;

    const targetPos = this.target.position.clone();
    if (this.target.getWorldPosition) this.target.getWorldPosition(targetPos);

    if (this.mode === 'first') {
      this.camera.position.copy(targetPos);
      this.camera.rotation.y = this.yaw;
      this.camera.rotation.x = this.pitch;
    } else {
      const offset = new THREE.Vector3();
      offset.x = this.distance * Math.sin(this.yaw) * Math.cos(this.pitch);
      offset.y = this.distance * Math.sin(this.pitch);
      offset.z = this.distance * Math.cos(this.yaw) * Math.cos(this.pitch);

      const desiredPos = targetPos.clone().add(offset).add(this.shake.offset);
      this.camera.position.lerp(desiredPos, this.smoothing);
      this.camera.lookAt(targetPos);
    }
  }

  shake(intensity, decay = 0.9) {
    this.shake.intensity = intensity;
    this.shake.decay = decay;
  }

  getDirection() {
    return new THREE.Vector3(
      -Math.sin(this.yaw) * Math.cos(this.pitch),
      Math.sin(this.pitch),
      -Math.cos(this.yaw) * Math.cos(this.pitch)
    );
  }
}
```

---

## Input System (Complete)

```js
class InputManager {
  constructor(config = {}) {
    this.keyMap = {
      moveForward: ['KeyW', 'ArrowUp'],
      moveBackward: ['KeyS', 'ArrowDown'],
      moveLeft: ['KeyA', 'ArrowLeft'],
      moveRight: ['KeyD', 'ArrowRight'],
      jump: ['Space'],
      sprint: ['ShiftLeft'],
      crouch: ['ControlLeft'],
      interact: ['KeyE'],
      pause: ['Escape'],
      ...config.keyMap,
    };

    this.keyState = new Map();
    this.mouseState = { x: 0, y: 0, deltaX: 0, deltaY: 0, locked: false };
    this.gamepadIndex = 0;

    this.bindEvents();
  }

  bindEvents() {
    window.addEventListener('keydown', e => this.onKeyDown(e));
    window.addEventListener('keyup', e => this.onKeyUp(e));
    document.addEventListener('mousemove', e => this.onMouseMove(e));
    document.addEventListener('mousedown', e => this.onMouseDown(e));
    document.addEventListener('mouseup', e => this.onMouseUp(e));
    document.addEventListener('wheel', e => this.onWheel(e));
    document.addEventListener('pointerlockchange', () => this.onPointerLockChange());

    // Gamepad
    window.addEventListener('gamepadconnected', e => this.onGamepadConnected(e));
    window.addEventListener('gamepaddisconnected', e => this.onGamepadDisconnected(e));
  }

  onKeyDown(e) {
    const k = e.code.toLowerCase();
    if (!this.keyState.has(k)) this.keyState.set(k, { pressed: false, justPressed: false, justReleased: false });
    const state = this.keyState.get(k);
    if (!state.pressed) state.justPressed = true;
    state.pressed = true;
  }

  onKeyUp(e) {
    const k = e.code.toLowerCase();
    const state = this.keyState.get(k);
    if (state) {
      state.pressed = false;
      state.justReleased = true;
    }
  }

  onMouseMove(e) {
    if (this.mouseState.locked) {
      this.mouseState.deltaX = e.movementX;
      this.mouseState.deltaY = e.movementY;
    }
    this.mouseState.x = e.clientX;
    this.mouseState.y = e.clientY;
  }

  onMouseDown(e) { this.mouseState.pressed = true; }
  onMouseUp(e) { this.mouseState.pressed = false; }
  onWheel(e) { this.wheelDelta = e.deltaY * 0.001; }
  onPointerLockChange() { this.mouseState.locked = document.pointerLockElement === document.body; }

  onGamepadConnected(e) { this.gamepadIndex = e.gamepad.index; }
  onGamepadDisconnected(e) { this.gamepadIndex = -1; }

  getAction(action) {
    const codes = this.keyMap[action];
    if (!codes) return false;
    return codes.some(code => this.keyState.get(code.toLowerCase())?.pressed ?? false);
  }

  getActionJustPressed(action) {
    const codes = this.keyMap[action];
    if (!codes) return false;
    return codes.some(code => this.keyState.get(code.toLowerCase())?.justPressed ?? false);
  }

  getActionJustReleased(action) {
    const codes = this.keyMap[action];
    if (!codes) return false;
    return codes.some(code => this.keyState.get(code.toLowerCase())?.justReleased ?? false);
  }

  getAxis2D() {
    let x = 0, y = 0;
    if (this.getAction('moveRight')) x += 1;
    if (this.getAction('moveLeft')) x -= 1;
    if (this.getAction('moveForward')) y -= 1;
    if (this.getAction('moveBackward')) y += 1;
    return { x, y };
  }

  getMouseDelta() {
    const d = { x: this.mouseState.deltaX, y: this.mouseState.deltaY };
    this.mouseState.deltaX = 0;
    this.mouseState.deltaY = 0;
    return d;
  }

  getWheelDelta() {
    const d = this.wheelDelta;
    this.wheelDelta = 0;
    return d;
  }

  isMouseLocked() { return this.mouseState.locked; }

  setMouseLock(locked) {
    if (locked) document.body.requestPointerLock();
    else document.exitPointerLock();
  }

  update() {
    // Clear transient flags
    for (const state of this.keyState.values()) {
      state.justPressed = false;
      state.justReleased = false;
    }
    this.wheelDelta = 0;
  }

  getGamepad() {
    const gp = navigator.getGamepads()[this.gamepadIndex];
    if (!gp) return null;
    return {
      axes: gp.axes,
      buttons: gp.buttons.map(b => ({ pressed: b.pressed, value: b.value })),
    };
  }
}
```

---

## Game Loop (Fixed Timestep + Interpolation)

```js
class GameLoop {
  constructor(config = {}) {
    this.fixedDt = config.fixedDt || 1/60;
    this.maxSubsteps = config.maxSubsteps || 4;
    this.fixedTime = 0;
    this.frameTime = 0;
    this.running = false;
    this.paused = false;

    this.systems = [];
    this.fixedSystems = [];
    this.renderSystems = [];

    this.accumulator = 0;
    this.lastTime = performance.now();
    this.frameCount = 0;
  }

  addSystem(system, type = 'fixed') {
    if (type === 'fixed') this.fixedSystems.push(system);
    else if (type === 'render') this.renderSystems.push(system);
    else this.systems.push(system);
  }

  start() {
    this.running = true;
    this.lastTime = performance.now();
    requestAnimationFrame(this.tick.bind(this));
  }

  stop() { this.running = false; }

  pause() { this.paused = true; }
  resume() { this.paused = false; }

  tick(now) {
    if (!this.running) return;

    const dt = Math.min(0.1, (now - this.lastTime) / 1000);
    this.lastTime = now;
    this.frameCount++;

    if (this.paused) {
      requestAnimationFrame(this.tick.bind(this));
      return;
    }

    this.accumulator += dt;

    // Fixed timestep loop
    while (this.accumulator >= this.fixedDt) {
      const fixedDt = this.fixedDt;
      this.fixedTime += fixedDt;
      this.accumulator -= fixedDt;

      // Run fixed systems (physics, game logic)
      for (const sys of this.fixedSystems) {
        sys.update(fixedDt, this.fixedTime);
      }
    }

    // Interpolation factor for rendering
    const alpha = this.accumulator / this.fixedDt;

    // Run render systems (interpolated)
    for (const sys of this.renderSystems) {
      sys.update(this.accumulator / this.fixedDt, this.frameTime);
    }

    this.frameTime = performance.now() - now;

    requestAnimationFrame(this.tick.bind(this));
  }

  getFixedDt() { return this.fixedDt; }
  getFrameCount() { return this.frameCount; }
  getFixedTime() { return this.fixedTime; }
}
```

---

## Save/Load System

```js
class SaveSystem {
  constructor(config = {}) {
    this.saveKey = config.saveKey || 'game_save';
    this.version = config.version || 1;
    this.autoSaveInterval = config.autoSaveInterval || 300000; // 5 min
    this.maxSaves = config.maxSaves || 10;
  }

  save(state) {
    const saveData = {
      version: this.version,
      timestamp: Date.now(),
      checksum: this.computeChecksum(state),
      data: state,
    };

    try {
      const existing = this.getAllSaves();
      existing.unshift(saveData);
      if (existing.length > this.maxSaves) existing.pop();
      localStorage.setItem(this.saveKey, JSON.stringify(existing));
      return true;
    } catch (e) {
      console.error('Save failed:', e);
      return false;
    }
  }

  load(index = 0) {
    try {
      const saves = this.getAllSaves();
      if (!saves.length) return null;
      const save = saves[index];
      if (save.version !== this.version) {
        console.warn('Save version mismatch, migrating...');
        return this.migrate(save);
      }
      if (save.checksum !== this.computeChecksum(save.data)) {
        console.error('Save checksum mismatch!');
        return null;
      }
      return save.data;
    } catch (e) {
      console.error('Load failed:', e);
      return null;
    }
  }

  getAllSaves() {
    try {
      const data = localStorage.getItem('game_saves');
      return data ? JSON.parse(data) : [];
    } catch { return []; }
  }

  computeChecksum(data) {
    let hash = 0;
    const str = JSON.stringify(data);
    for (let i = 0; i < str.length; i++) {
      hash = ((hash << 5) - hash) + str.charCodeAt(i);
      hash |= 0;
    }
    return hash.toString(16);
  }

  migrate(save) {
    // Implement version migrations here
    return save.data;
  }

  autoSave(state) {
    if (Date.now() - this.lastAutoSave > this.autoSaveInterval) {
      this.save(state);
      this.lastAutoSave = Date.now();
    }
  }
}
```

---

## UI/HUD System

```js
class HUD {
  constructor(config = {}) {
    this.container = document.createElement('div');
    this.container.id = 'hud';
    this.container.style.cssText = `
      position: fixed; top: 0; left: 0; width: 100%; height: 100%;
      pointer-events: none; z-index: 100; font-family: monospace;
    `;
    document.body.appendChild(this.container);

    this.elements = {
      health: this.createBar('health', 'Health', '#ff4444', '#ff8888'),
      stamina: this.createBar('stamina', 'Stamina', '#44ff44', '#88ff88'),
      ammo: this.createText('ammo', 'Ammo: --', '#ffffff'),
      crosshair: this.createCrosshair(),
      minimap: this.createMinimap(),
    };

    this.container.append(...Object.values(this.elements));
  }

  createBar(id, label, color, bgColor) {
    const wrap = document.createElement('div');
    wrap.style.cssText = `position: absolute; bottom: 20px; left: 20px; width: 200px; height: 20px; background: ${bgColor}; border-radius: 4px; overflow: hidden;`;
    const bar = document.createElement('div');
    bar.id = id;
    bar.style.cssText = `width: 100%; height: 100%; background: ${color}; transition: width 0.1s;`;
    wrap.appendChild(bar);
    return wrap;
  }

  createText(id, text, color) {
    const el = document.createElement('div');
    el.id = id;
    el.style.cssText = `position: absolute; bottom: 50px; right: 20px; color: ${color}; font-size: 18px; text-shadow: 0 0 4px #000;`;
    el.textContent = text;
    return el;
  }

  createCrosshair() {
    const el = document.createElement('div');
    el.style.cssText = `
      position: absolute; top: 50%; left: 50%; transform: translate(-50%, -50%);
      width: 20px; height: 20px; pointer-events: none;
    `;
    el.innerHTML = `
      <div style="width: 2px; height: 12px; background: white; position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%);"></div>
      <div style="width: 12px; height: 2px; background: white; position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%);"></div>
    `;
    return el;
  }

  createMinimap() {
    const el = document.createElement('canvas');
    el.width = 150; el.height = 150;
    el.style.cssText = 'position: absolute; top: 20px; right: 20px; border: 2px solid #333; border-radius: 4px;';
    return el;
  }

  update(state) {
    if (state.health !== undefined) {
      const pct = Math.max(0, state.health / 100);
      this.elements.health.firstChild.style.width = `${pct * 100}%`;
    }
    if (state.stamina !== undefined) {
      const pct = Math.max(0, state.stamina / 100);
      this.elements.stamina.firstChild.style.width = `${pct * 100}%`;
    }
    if (state.ammo !== undefined) {
      this.elements.ammo.textContent = `Ammo: ${state.ammo}`;
    }
  }
}
```

---

## Audio System

```js
class AudioSystem {
  constructor(config = {}) {
    this.context = new (window.AudioContext || window.webkitAudioContext)();
    this.masterGain = this.context.createGain();
    this.masterGain.connect(this.context.destination);
    this.masterGain.gain.value = config.masterVolume || 0.7;

    this.sounds = new Map();
    this.playing = new Map();
    this.listener = this.context.listener;
  }

  async loadSound(name, url, config = {}) {
    const response = await fetch(url);
    const arrayBuffer = await response.arrayBuffer();
    const buffer = await this.context.decodeAudioData(arrayBuffer);
    this.sounds.set(name, { buffer, config: { loop: false, volume: 1, ...config } });
  }

  play(name, options = {}) {
    const sound = this.sounds.get(name);
    if (!sound) return null;

    const source = this.context.createBufferSource();
    source.buffer = sound.buffer;
    source.loop = options.loop ?? sound.config.loop;

    const gain = this.context.createGain();
    gain.gain.value = (options.volume ?? sound.config.volume) * this.masterGain.gain.value;
    if (options.fadeIn) {
      gain.gain.setValueAtTime(0, this.context.currentTime);
      gain.gain.linearRampToValueAtTime(sound.config.volume, this.context.currentTime + options.fadeIn);
    }

    source.connect(gain).connect(this.masterGain);
    source.start(0, options.offset || 0);

    const id = `${name}_${Date.now()}`;
    this.playing.set(id, { source, gain, stop: () => source.stop() });
    return id;
  }

  stop(id) {
    const playing = this.playing.get(id);
    if (playing) {
      playing.stop();
      this.playing.delete(id);
    }
  }

  stopAll() {
    for (const [, p] of this.playing) p.stop();
    this.playing.clear();
  }

  setMasterVolume(vol) { this.masterGain.gain.value = Math.max(0, Math.min(1, vol)); }

  setListenerPosition(x, y, z) {
    this.listener.positionX.value = x;
    this.listener.positionY.value = y;
    this.listener.positionZ.value = z;
  }

  setListenerOrientation(forward, up) {
    this.listener.forwardX.value = forward.x;
    this.listener.forwardY.value = forward.y;
    this.listener.forwardZ.value = forward.z;
    this.listener.upX.value = up.x;
    this.listener.upY.value = up.y;
    this.listener.upZ.value = up.z;
  }
}
```

---

## Particle System

```js
class ParticleSystem {
  constructor(scene, config = {}) {
    this.scene = scene;
    this.particles = [];
    this.maxParticles = config.maxParticles || 1000;
    this.geometry = new THREE.BufferGeometry();
    this.positions = new Float32Array(this.maxParticles * 3);
    this.colors = new Float32Array(this.maxParticles * 3);
    this.sizes = new Float32Array(this.maxParticles);
    this.lifetimes = new Float32Array(this.maxParticles);
    this.ages = new Float32Array(this.maxParticles);
    this.velocities = [];

    this.geometry.setAttribute('position', new THREE.BufferAttribute(this.positions, 3));
    this.geometry.setAttribute('color', new THREE.BufferAttribute(this.colors, 3));
    this.geometry.setAttribute('size', new THREE.BufferAttribute(this.sizes, 1));

    this.material = new THREE.PointsMaterial({
      size: 0.1,
      vertexColors: true,
      transparent: true,
      opacity: 0.8,
      sizeAttenuation: true,
      depthWrite: false,
    });

    this.points = new THREE.Points(this.geometry, this.material);
    this.scene.add(this.points);
    this.count = 0;
  }

  emit(position, config = {}) {
    if (this.count >= this.maxParticles) return;

    const i = this.count++;
    const idx = i * 3;

    this.positions[idx] = config.x ?? 0;
    this.positions[idx + 1] = config.y ?? 0;
    this.positions[idx + 2] = config.z ?? 0;

    this.colors[idx] = config.r ?? 1;
    this.colors[idx + 1] = config.g ?? 1;
    this.colors[idx + 2] = config.b ?? 1;

    this.sizes[i] = config.size ?? 0.1;
    this.lifetimes[i] = config.lifetime || 2;
    this.ages[i] = 0;

    this.velocities[i] = new THREE.Vector3(
      (config.vx ?? 0) + (Math.random() - 0.5) * (config.spread || 0),
      (config.vy ?? 2) + Math.random() * (config.spread || 0),
      (config.vz ?? 0) + (Math.random() - 0.5) * (config.spread || 0)
    );
  }

  update(dt) {
    let alive = 0;
    for (let i = 0; i < this.count; i++) {
      this.ages[i] += dt;
      if (this.ages[i] >= this.lifetimes[i]) {
        // Swap with last
        if (i !== this.count - 1) this.swapParticles(i, this.count - 1);
        this.count--;
        i--;
        continue;
      }

      const idx = i * 3;
      const vel = this.velocities[i];
      this.positions[idx] += vel.x * dt;
      this.positions[idx + 1] += vel.y * dt;
      this.positions[idx + 2] += vel.z * dt;

      // Fade out
      const lifeRatio = this.ages[i] / this.lifetimes[i];
      const sizeIdx = i;
      const colorIdx = i * 3;
      this.sizes[sizeIdx] *= (1 - lifeRatio * 0.5);
      this.colors[colorIdx + 3] = 1 - lifeRatio; // alpha in color.w (if using)
    }

    this.geometry.attributes.position.needsUpdate = true;
    this.geometry.attributes.color.needsUpdate = true;
    this.geometry.attributes.size.needsUpdate = true;
    this.geometry.setDrawRange(0, this.count);
  }

  swapParticles(i, j) {
    // Swap all particle data
    for (const arr of [this.positions, this.colors, this.sizes, this.lifetimes, this.ages]) {
      const itemSize = arr === this.positions || arr === this.colors ? 3 : 1;
      for (let k = 0; k < itemSize; k++) {
        const t = arr[i * itemSize + k];
        arr[i * itemSize + k] = arr[j * itemSize + k];
        arr[j * itemSize + k] = t;
      }
      if (this.velocities[i]) {
        const t = this.velocities[i];
        this.velocities[i] = this.velocities[j];
        this.velocities[j] = t;
      }
    }
  }

  emitBurst(position, count, config) {
    for (let i = 0; i < count; i++) {
      this.emit(position, {
        ...config,
        x: position.x + (Math.random() - 0.5) * (config.spread || 0),
        y: position.y + (Math.random() - 0.5) * (config.spread || 0),
        z: position.z + (Math.random() - 0.5) * (config.spread || 0),
      });
    }
  }
}
```

---

## Debug Tools

```js
class DebugTools {
  constructor(scene, physicsWorld, camera) {
    this.scene = scene;
    this.physicsWorld = physicsWorld;
    this.camera = camera;
    this.enabled = false;
    this.stats = { enabled: false };
    this.gui = null;
  }

  toggle() {
    this.enabled = !this.enabled;
    if (this.enabled) this.initGUI();
    else this.destroyGUI();
  }

  initGUI() {
    // Using dat.gui or custom
    if (typeof dat !== 'undefined') {
      this.gui = new dat.GUI();
      this.gui.add(this, 'enabled').name('Debug');
      // Add physics debug, stats, etc.
    }
  }

  destroyGUI() {
    if (this.gui) this.gui.destroy();
  }

  update() {
    if (!this.enabled) return;
    // Render physics debug
    if (this.physicsWorld) {
      // Rapier debug render
    }
  }

  log(msg, type = 'log') {
    const prefix = `[${new Date().toISOString()}] `;
    console[type](prefix + msg);
  }

  assert(condition, msg) {
    if (!condition) throw new Error(`Assertion failed: ${msg}`);
  }
}
```

---

## Performance Monitoring

```js
class PerformanceMonitor {
  constructor(config = {}) {
    this.history = { frameTime: [], fps: [], drawCalls: [], triangles: [], physicsTime: [] };
    this.maxHistory = 120;
    this.lastTime = performance.now();
    this.frameCount = 0;
    this.lastFpsUpdate = 0;
    this.currentFps = 0;
  }

  beginFrame() {
    this.frameStart = performance.now();
  }

  endFrame(renderer, physicsWorld) {
    const now = performance.now();
    const frameTime = now - this.frameStart;
    this.history.frameTime.push(frameTime);
    if (this.history.frameTime.length > this.maxHistory) this.history.frameTime.shift();

    this.frameCount++;
    if (now - this.lastFpsUpdate >= 1000) {
      this.currentFps = this.frameCount;
      this.history.fps.push(this.currentFps);
      if (this.history.fps.length > this.maxHistory) this.history.fps.shift();
      this.frameCount = 0;
      this.lastFpsUpdate = Date.now();
    }

    if (renderer && renderer.info) {
      this.history.drawCalls.push(renderer.info.render.calls);
      this.history.triangles.push(renderer.info.render.triangles);
      if (this.history.drawCalls.length > this.maxHistory) {
        this.history.drawCalls.shift();
        this.history.triangles.shift();
      }
    }

    if (physicsWorld) {
      // Rapier doesn't expose step time directly; measure manually
    }
  }

  getStats() {
    const avgFrameTime = this.history.frameTime.reduce((a, b) => a + b, 0) / this.history.frameTime.length || 0;
    const avgFps = this.history.fps.reduce((a, b) => a + b, 0) / this.history.fps.length || 0;
    const avgDrawCalls = this.history.drawCalls.reduce((a, b) => a + b, 0) / this.history.drawCalls.length || 0;
    const avgTriangles = this.history.triangles.reduce((a, b) => a + b, 0) / this.history.triangles.length || 0;

    return {
      avgFrameTime: avgFrameTime.toFixed(2),
      avgFps: avgFps.toFixed(1),
      avgDrawCalls: Math.round(avgDrawCalls),
      avgTriangles: Math.round(avgTriangles),
      currentFps: this.currentFps,
    };
  }

  checkBudgets(budgets) {
    const stats = this.getStats();
    const warnings = [];
    if (stats.currentFps < (budgets.targetFps || 55)) warnings.push(`FPS below target: ${stats.currentFps}`);
    if (stats.avgDrawCalls > (budgets.maxDrawCalls || 200)) warnings.push(`Draw calls high: ${stats.avgDrawCalls}`);
    if (stats.avgTriangles > (budgets.maxTriangles || 500000)) warnings.push(`Triangles high: ${stats.avgTriangles}`);
    return warnings;
  }
}
```

---

## Integration Checklist (Agent)

When building game systems, the agent MUST:

1. [ ] Implement character controller with Rapier native `CharacterController`.
2. [ ] Use fixed timestep (1/60) with interpolation for rendering.
3. [ ] Implement input system with action mapping + gamepad support.
4. [ ] Implement camera system (first/third person, smooth follow, shake).
5. [ ] Implement save/load with checksums and version migration.
6. [ ] Implement HUD (health, stamina, ammo, crosshair, minimap).
7. [ ] Implement audio system (spatial, master volume, listener).
8. [ ] Implement particle system (emission, lifetime, pooling).
9. [ ] Implement debug tools (GUI, physics debug, assertions).
10. [ ] Implement performance monitor (FPS, draw calls, triangles, budgets).
11. [ ] Test: character moves, jumps, collides, crouches, interacts.
12. [ ] Test: save/load preserves state across sessions.
13. [ ] Test: 60 FPS maintained in target scene.
14. [ ] Document all systems and their configuration options.