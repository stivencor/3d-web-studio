# Game Netcode (WebSockets / WebRTC / WebTransport)

Contents: Architecture · Transport · Authority · State Synchronization · Client-Side Prediction · Server Reconciliation · Lag Compensation · Entity Interpolation · Bandwidth Optimization · Security · Testing · Integration Checklist

## Netcode Architecture Philosophy

Networking is not an afterthought — it shapes the entire architecture. The skill provides patterns for **authoritative server** with **client-side prediction** and **server reconciliation**, the gold standard for competitive games.

Core principles:
- **Server authoritative** — clients predict, server validates.
- **Deterministic simulation** — same inputs → same outputs (fixed timestep, same physics).
- **Prediction + Reconciliation** — client predicts immediately, server corrects.
- **Entity interpolation** — other players rendered smoothly between updates.
- **Lag compensation** — server rewinds time for hit detection.
- **Bandwidth respect** — delta compression, priority, interest management.

---

## Transport Layer

### WebSocket (Reliable, Ordered)

```js
class WebSocketTransport {
  constructor(url, config = {}) {
    this.url = url;
    this.config = { reconnect: true, maxRetries: 5, retryDelay: 1000, ...config };
    this.ws = null;
    this.state = 'disconnected';
    this.messageId = 0;
    this.pending = new Map(); // id → { resolve, reject, timeout }
    this.handlers = new Map(); // type → callback[]
    this.sendQueue = [];
    this.sending = false;
  }

  connect() {
    return new Promise((resolve, reject) => {
      this.ws = new WebSocket(this.url);
      this.ws.binaryType = 'arraybuffer';

      this.ws.onopen = () => {
        this.state = 'connected';
        this.flushQueue();
        resolve();
      };

      this.ws.onclose = () => {
        this.state = 'disconnected';
        if (this.config.reconnect) this.scheduleReconnect();
      };

      this.ws.onerror = (err) => reject(err);

      this.ws.onmessage = (event) => this.handleMessage(event.data);
    });
  }

  send(type, payload, options = {}) {
    const id = ++this.messageId;
    const message = { id, type, payload, timestamp: Date.now(), ...options };

    return new Promise((resolve, reject) => {
      const timeout = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error('Message timeout'));
      }, options.timeout || 5000);

      this.pending.set(id, { resolve, reject, timeout });

      if (this.ws?.readyState === WebSocket.OPEN) {
        this.sendRaw(message);
      } else {
        this.sendQueue.push(message);
      }
    });
  }

  sendRaw(message) {
    const data = msgpack.encode(message); // or JSON
    this.ws.send(data);
  }

  flushQueue() {
    while (this.sendQueue.length) this.sendRaw(this.sendQueue.shift());
  }

  on(type, callback) {
    if (!this.handlers.has(type)) this.handlers.set(type, []);
    this.handlers.get(type).push(callback);
  }

  handleMessage(data) {
    const message = msgpack.decode(data);
    if (message.id && this.pending.has(message.id)) {
      const { resolve, timeout } = this.pending.get(message.id);
      clearTimeout(timeout);
      this.pending.delete(message.id);
      if (message.error) reject(new Error(message.error));
      else resolve(message.payload);
    } else if (message.type) {
      const handlers = this.handlers.get(message.type) || [];
      for (const cb of handlers) cb(message.payload, message);
    }
  }

  disconnect() {
    this.ws?.close();
    this.state = 'disconnected';
  }
}
```

### WebRTC (Unreliable, Low Latency, P2P)

```js
class WebRTCTransport {
  constructor(config = {}) {
    this.config = { iceServers: [{ urls: 'stun:stun.l.google.com:19302' }], ...config };
    this.peer = null;
    this.dataChannel = null;
    this.state = 'disconnected';
    this.handlers = new Map();
  }

  async createOffer() {
    this.peer = new RTCPeerConnection(this.config);
    this.dataChannel = this.peer.createDataChannel('game', { ordered: false, maxRetransmits: 0 });

    this.dataChannel.onopen = () => { this.state = 'connected'; };
    this.dataChannel.onclose = () => { this.state = 'disconnected'; };
    this.dataChannel.onmessage = (e) => this.handleMessage(e.data);

    this.peer.onicecandidate = e => { if (e.candidate) this.onIceCandidate(e.candidate); };
    this.peer.onconnectionstatechange = () => { /* handle state changes */ };

    const offer = await this.peer.createOffer();
    await this.peer.setLocalDescription(offer);
    return offer;
  }

  async handleOffer(offer) {
    this.peer = new RTCPeerConnection(this.config);
    this.peer.ondatachannel = e => {
      this.dataChannel = e.channel;
      this.dataChannel.onopen = () => { this.state = 'connected'; };
      this.dataChannel.onmessage = e => this.handleMessage(e.data);
    };
    this.peer.onicecandidate = e => { if (e.candidate) this.onIceCandidate(e.candidate); };

    await this.peer.setRemoteDescription(offer);
    const answer = await this.peer.createAnswer();
    await this.peer.setLocalDescription(answer);
    return answer;
  }

  async handleAnswer(answer) {
    await this.peer.setRemoteDescription(answer);
  }

  async handleIceCandidate(candidate) {
    await this.peer.addIceCandidate(candidate);
  }

  send(type, payload) {
    if (this.dataChannel?.readyState === 'open') {
      this.dataChannel.send(msgpack.encode({ type, payload, timestamp: Date.now() }));
    }
  }

  on(type, callback) { /* ... */ }
  handleMessage(data) { /* ... */ }
}
```

### WebTransport (HTTP/3, Low Latency, Reliable + Unreliable)

```js
class WebTransportTransport {
  constructor(url, config = {}) {
    this.url = url;
    this.transport = null;
    this.streams = new Map();
    this.datagrams = { send: null, receive: null };
  }

  async connect() {
    this.transport = new WebTransport(this.url);
    await this.transport.ready;

    // Reliable streams
    this.streams.set('reliable', await this.transport.createBidirectionalStream());

    // Unreliable datagrams
    this.datagrams.send = this.transport.datagrams.writable.getWriter();
    this.datagrams.receive = this.transport.datagrams.readable.getReader();

    this.readDatagrams();
  }

  sendReliable(type, payload) {
    const writer = this.streams.get('reliable').writable.getWriter();
    writer.write(msgpack.encode({ type, payload }));
  }

  sendUnreliable(type, payload) {
    if (this.datagrams.send) {
      this.datagrams.send.write(msgpack.encode({ type, payload }));
    }
  }

  async readDatagrams() {
    while (true) {
      const { value, done } = await this.datagrams.receive.read();
      if (done) break;
      this.handleMessage(msgpack.decode(value));
    }
  }
}
```

---

## Server Authority Model

### Authoritative Server (Standard)

```
Client A          Server (Authoritative)          Client B
    |                    |                          |
    |--- Input(t) ----->|                          |
    |                    |  Simulate(t)             |
    |                    |  State(t+1)              |
    |<-- State(t+1) ----|                          |
    |                    |                          |-- State(t+1) -->
    |                    |                          |
```

### Server Loop (Authoritative)

```js
class GameServer {
  constructor(config = {}) {
    this.tickRate = config.tickRate || 60;
    this.fixedDt = 1 / this.tickRate;
    this.maxPlayers = config.maxPlayers || 64;
    this.players = new Map(); // id → { input, state, acknowledgedTick }
    this.entities = new Map(); // id → entity
    this.tick = 0;
    this.world = createPhysicsWorld();
  }

  async start() {
    setInterval(() => this.tick(), 1000 / this.tickRate);
  }

  tick() {
    this.tick++;

    // 1. Collect inputs
    for (const [id, player] of this.players) {
      if (player.pendingInputs.length) {
        // Process in order
        for (const input of player.pendingInputs) {
          this.applyInput(id, input);
        }
        player.pendingInputs = [];
      }
    }

    // 2. Step physics
    this.world.step(1/60);

    // 3. Run game logic
    this.runGameLogic();

    // 4. Broadcast state
    this.broadcastState();
  }

  applyInput(playerId, input) {
    const player = this.players.get(playerId);
    if (!player) return;
    player.lastInput = input;
    player.acknowledgedTick = this.tick;
    // Apply to character controller / physics
  }

  broadcastState() {
    const snapshot = {
      tick: this.tick,
      timestamp: Date.now(),
      entities: [],
    };

    for (const [id, entity] of this.entities) {
      snapshot.entities.push({
        id,
        position: entity.position,
        rotation: entity.rotation,
        velocity: entity.velocity,
        animation: entity.animState,
      });
    }

    const data = msgpack.encode({ type: 'state', payload: snapshot });
    for (const [id, player] of this.players) {
      if (player.ws.readyState === WebSocket.OPEN) {
        player.ws.send(snapshot);
      }
    }
  }

  handleClientInput(ws, message) {
    const player = this.getPlayerByWs(ws);
    if (!player) return;
    player.pendingInputs.push({ ...message, tick: this.tick });
  }
}
```

---

## Client-Side Prediction

### Prediction Loop (Client)

```js
class PredictionManager {
  constructor(localPlayer, network) {
    this.localPlayer = localPlayer;
    this.network = network;
    this.pendingInputs = []; // Unacknowledged inputs
    this.predictedState = null;
    this.serverState = null;
    this.tick = 0;
  }

  // Called each frame with current input
  predict(input) {
    this.tick++;

    // 1. Store input for server reconciliation
    this.pendingInputs.push({
      tick: this.network.tick,
      input,
      timestamp: Date.now(),
    });

    // 2. Apply locally (immediate response)
    this.localPlayer.applyInput(input);

    // 3. Send to server
    this.network.send('input', { tick: this.network.tick, input });

    // Keep only unacknowledged inputs
    if (this.pendingInputs.length > 120) this.pendingInputs.shift(); // 2 seconds at 60Hz
  }

  // Called when server state arrives
  reconcile(serverState) {
    this.serverState = serverState;

    // Find the tick the server acknowledged
    const ackedTick = serverState.acknowledgedTick;
    if (!ackedTick) return;

    // Remove acknowledged inputs
    this.pendingInputs = this.pendingInputs.filter(i => i.tick > ackedTick);

    // Re-simulate from server state
    this.replayFromServerState(serverState);
  }

  replayFromServerState(serverState) {
    // 1. Set authoritative state
    this.localPlayer.setState(serverState);

    // 2. Re-apply unacknowledged inputs
    for (const input of this.pendingInputs) {
      this.localPlayer.applyInput(input.input);
    }
  }
}
```

### Input Structure

```js
// Client sends
{
  tick: 12345,
  input: {
    forward: true,
    backward: false,
    left: false,
    right: true,
    jump: true,
    sprint: false,
    crouch: false,
    yaw: 1.23,
    pitch: -0.1,
  },
  timestamp: 1234567890
}

// Server responds
{
  type: 'state',
  tick: 12345,
  acknowledgedTick: 12340,
  entities: [
    { id: 'player1', position: [0,1,0], velocity: [0,0,0], animation: 'walk' }
  ]
}
```

---

## Server Reconciliation

### Rewind + Re-simulate (Lag Compensation)

```js
class LagCompensation {
  constructor(world) {
    this.world = world;
    this.history = new Map(); // entityId → [ { tick, position, rotation, velocity } ]
    this.maxHistory = 120; // 2 seconds at 60Hz
  }

  record(entityId, state) {
    if (!this.history.has(entityId)) this.history.set(entityId, []);
    const hist = this.history.get(entityId);
    hist.push({ tick: currentTick, ...state });
    if (hist.length > this.maxHistory) hist.shift();
  }

  // Rewind entity to tick, run hit test, restore
  rewindAndTest(attackerId, targetId, ray, tick) {
    const attackerHist = this.history.get(attackerId);
    const targetHist = this.history.get(targetId);
    if (!attackerHist || !targetHist) return null;

    // Find states at tick
    const attackerState = this.findStateAtTick(attackerHist, tick);
    const targetState = this.findStateAtTick(targetHist, tick);
    if (!attackerState || !targetState) return null;

    // Save current
    const savedAttacker = this.saveEntity(attackerId);
    const savedTarget = this.saveEntity(targetId);

    // Rewind
    this.restoreEntity(attackerId, attackerState);
    this.restoreEntity(targetId, targetState);

    // Run hit test
    const hit = this.raycast(attackerState.position, rayDirection, maxDist);

    // Restore
    this.restoreEntity(attackerId, savedAttacker);
    this.restoreEntity(targetId, savedTarget);

    return hit;
  }

  findStateAtTick(history, tick) {
    // Binary search or linear (history is small)
    for (let i = history.length - 1; i >= 0; i--) {
      if (history[i].tick <= tick) return history[i];
    }
    return history[0];
  }
}
```

### Server-Side Hit Validation

```js
function validateHit(server, attackerId, targetId, shotData) {
  const attacker = server.entities.get(attackerId);
  const target = server.entities.get(targetId);
  if (!attacker || !target) return { valid: false, reason: 'entity_missing' };

  // 1. Distance check
  const dist = attacker.position.distanceTo(target.position);
  if (dist > shotData.maxRange + 0.5) {
    return { valid: false, reason: 'out_of_range' };
  }

  // 2. Line of sight (raycast)
  const hit = server.world.castRay(
    attacker.eyePosition,
    shotData.direction,
    shotData.maxRange,
    { collisionGroups: [LAYER.WORLD, LAYER.PLAYER] }
  );
  if (!hit || hit.collider.entityId !== targetId) {
    return { valid: false, reason: 'no_line_of_sight' };
  }

  // 3. Time validation (anti-cheat)
  const latency = Date.now() - shotData.clientTimestamp;
  if (latency > 500) { // 500ms max plausible latency
    return { valid: false, reason: 'latency_too_high' };
  }

  // 4. Apply damage
  target.health -= shotData.damage;
  if (target.health <= 0) target.die();

  return { valid: true, damage: shotData.damage };
}
```

---

## Entity Interpolation (Client Rendering)

```js
class EntityInterpolator {
  constructor() {
    this.buffer = new Map(); // entityId → [ { tick, position, rotation, velocity, time } ]
    this.bufferSize = 20; // ~333ms at 60Hz
  }

  addSnapshot(entityId, snapshot) {
    if (!this.buffer.has(entityId)) this.buffer.set(entityId, []);
    const buf = this.buffer.get(entityId);
    buf.push({ ...snapshot, receiveTime: Date.now() });
    if (buf.length > this.bufferSize) buf.shift();
  }

  interpolate(entityId, renderTime) {
    const buf = this.buffer.get(entityId);
    if (!buf || buf.length < 2) return null;

    // Find two snapshots surrounding renderTime
    let i = 0;
    while (i < buf.length - 1 && buf[i + 1].timestamp <= renderTime) i++;

    if (i === buf.length - 1) return buf[i]; // Latest

    const a = buf[i];
    const b = buf[i + 1];
    const t = (renderTime - a.timestamp) / (b.timestamp - a.timestamp);

    return {
      position: lerp(a.position, b.position, t),
      rotation: slerp(a.rotation, b.rotation, t),
      velocity: lerp(a.velocity, b.velocity, t),
    };
  }
}

// Usage in render loop
function render() {
  const renderTime = Date.now() - 100; // 100ms interpolation delay
  for (const entity of entities) {
    const interp = interpolator.interpolate(entity.id, renderTime);
    if (interp) {
      entity.mesh.position.lerp(interp.position, 1);
      entity.mesh.quaternion.slerp(interp.rotation, 1);
    }
  }
}
```

---

## Bandwidth Optimization

### Delta Compression

```js
function deltaCompress(prev, current) {
  const delta = {};
  for (const key of Object.keys(current)) {
    const prevVal = prev[key];
    const currVal = current[key];
    if (!deepEqual(prevVal, currVal)) {
      delta[key] = currVal;
    }
  }
  return delta;
}

function applyDelta(base, delta) {
  return { ...base, ...delta };
}

// For arrays (entities)
function deltaEntities(prev, current) {
  const map = new Map(prev.map(e => [e.id, e]));
  const changes = { created: [], updated: [], deleted: [] };

  for (const curr of current) {
    const prev = map.get(curr.id);
    if (!prev) changes.created.push(curr);
    else if (!deepEqual(prev, curr)) changes.updated.push(curr);
    map.delete(curr.id);
  }
  for (const [, prev] of map) changes.deleted.push(prev.id);

  return changes;
}
```

### Interest Management (PVS)

```js
class InterestManager {
  constructor(world, config = {}) {
    this.world = world;
    this.range = config.range || 100; // meters
    this.updateInterval = config.interval || 1000; // ms
  }

  getRelevantEntities(player) {
    const pos = player.position;
    const entities = [];

    for (const entity of this.world.entities) {
      if (entity.id === player.id) continue;
      const dist = entity.position.distanceTo(player.position);
      if (dist <= this.range) entities.push(entity);
    }
    return entities;
  }

  buildSnapshot(player) {
    const relevant = this.getRelevantEntities(player);
    return relevant.map(e => ({
      id: e.id,
      position: e.position,
      rotation: e.rotation,
      velocity: e.velocity,
      anim: e.animState,
    }));
  }
}
```

### Bandwidth Budget

| Message Type | Frequency | Size | Bits/sec (60Hz) |
|---|---|---|---|
| Input (client→server) | 60 Hz | ~50 bytes | 24 kbps |
| State (server→client) | 20 Hz | ~200 bytes/entity | 320 kbps (10 entities) |
| Events (shots, hits) | Variable | ~30 bytes | ~5 kbps |
| **Total** | | | **~350 kbps** |

### Compression

```js
// msgpack (binary JSON) - 30-50% smaller than JSON
import msgpack from 'msgpack';

// Protocol Buffers (smaller, schema required)
// WebSocket compression (permessage-deflate)
ws = new WebSocket(url, { compression: 'deflate' });
```

---

## Security (Anti-Cheat)

### Server-Side Validation

```js
class AntiCheat {
  constructor(config = {}) {
    this.maxSpeed = config.maxSpeed || 10; // m/s
    this.maxJumpHeight = config.maxJumpHeight || 3;
    this.maxFireRate = config.maxFireRate || 10; // Hz
    this.positionHistory = new Map(); // playerId → [pos, time]
  }

  validateMovement(playerId, newPos, dt) {
    const hist = this.positionHistory.get(playerId) || [];
    if (hist.length) {
      const last = hist[hist.length - 1];
      const dist = newPos.distanceTo(last.pos);
      const maxDist = this.maxSpeed * dt * 1.1; // 10% tolerance
      if (dist > maxDist) {
        return { valid: false, reason: 'speed_hack' };
      }
    }
    hist.push({ pos: newPos, time: Date.now() });
    if (hist.length > 60) hist.shift();
    return { valid: true };
  }

  validateFireRate(playerId, now) {
    const shots = this.fireHistory.get(playerId) || [];
    const recent = shots.filter(t => now - t < 1000);
    if (recent.length >= this.maxFireRate) {
      return { valid: false, reason: 'fire_rate' };
    }
    recent.push(now);
    this.fireHistory.set(playerId, recent);
    return { valid: true };
  }

  validateHit(hit) {
    // Distance, line of sight, time validation
  }
}
```

### Client-Side Obfuscation (Not Security)

```js
// Obfuscate protocol (not real security, just deterrent)
const PROTOCOL = {
  INPUT: 0x01,
  STATE: 0x02,
  EVENT: 0x03,
  ACK: 0x04,
};

function encode(message) {
  return new Uint8Array([PROTOCOL[message.type], ...msgpack.encode(message.payload)]);
}

function decode(data) {
  const type = Object.keys(PROTOCOL).find(k => PROTOCOL[k] === data[0]);
  return { type, payload: msgpack.decode(data.slice(1)) };
}
```

---

## Testing Netcode

### Unit Tests

```js
// Determinism test
function testDeterminism() {
  const input = generateRandomInputSequence(1000);
  const state1 = simulate(input);
  const state2 = simulate(input);
  assert.deepEqual(state1, state2);
}

// Reconciliation test
function testReconciliation() {
  const server = createServer();
  const client = createClient();

  for (let i = 0; i < 1000; i++) {
    const input = randomInput();
    client.predict(input);
    server.processInput(input);
    client.reconcile(server.getState());
    assert(client.position.equals(server.position));
  }
}

// Lag compensation test
function testLagCompensation() {
  const server = createServer();
  const shooter = server.addPlayer();
  const target = server.addPlayer();

  // Shooter shoots at target with 100ms latency
  server.simulateLatency(shooter, 100);
  const hit = shooter.shoot(target);
  assert(hit.valid);
}
```

### Load Testing

```bash
# Simulate 100 clients
for i in {1..100}; do
  node stress_test_client.js &
done

# Monitor server CPU, memory, bandwidth
```

---

## Integration Checklist (Agent)

When adding netcode, the agent MUST:

1. [ ] Choose transport (WebSocket / WebRTC / WebTransport) based on game type.
2. [ ] Implement authoritative server with fixed timestep.
3. [ ] Implement client-side prediction with input buffering.
4. [ ] Implement server reconciliation (rewind + replay).
5. [ ] Implement entity interpolation (100ms buffer).
6. [ ] Implement lag compensation (rewind + raycast).
7. [ ] Implement delta compression + interest management.
8. [ ] Add anti-cheat (speed, fire rate, hit validation).
9. [ ] Profile bandwidth (target < 500 kbps).
10. [ ] Test with simulated latency (100ms, 200ms, 500ms).
11. [ ] Test packet loss (1%, 5%, 10%).
12. [ ] Test reconnection + state resync.
13. [ ] Document protocol, message types, and state machine.