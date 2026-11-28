# Translating a Three.js solution to other engines

Contents: Mapping table · Differences that bite · Delivery rule

Three.js is the base. Translate the CONCEPTS below, then verify every call against the engine's current docs
before delivering (APIs change; this table is a map, not a reference). If an item is marked "verify" you must check it.

| Concept | Three.js | React Three Fiber (+drei) | Babylon.js | PlayCanvas | `<model-viewer>` |
|---|---|---|---|---|---|
| Setup | `WebGLRenderer`, `Scene`, `PerspectiveCamera`, `renderer.setAnimationLoop` | `<Canvas>` (creates all three) | `Engine`, `Scene`, `engine.runRenderLoop` | `pc.Application` + entities | `<model-viewer src=...>` |
| Load GLB | `GLTFLoader.load` (+Draco/Meshopt/KTX2 loaders) | `useGLTF(url)` (drei) in `<Suspense>` | `SceneLoader.ImportMeshAsync` / `LoadAssetContainerAsync` | asset registry, `container` asset -> instantiate (verify) | `src` attribute |
| Orbit camera | `OrbitControls` | `<OrbitControls/>` (drei) | `ArcRotateCamera` | camera script (orbit) | built in: `camera-controls` |
| Lights / env | lights, `scene.environment` (PMREM/RoomEnvironment) | `<Environment/>`, light components | `HemisphericLight`, `createDefaultEnvironment` | light components, skybox/env asset | `environment-image`, `exposure` |
| Materials | `MeshStandardMaterial` (glTF imports PBR) | `<meshStandardMaterial>` | `PBRMaterial` | `StandardMaterial` (metalness workflow) | from the glTF |
| Play clip | `AnimationMixer.clipAction(clip).play()` + `mixer.update(dt)` | `useAnimations(animations, ref)` -> `actions.name.play()` | `scene.animationGroups[i].start(loop)` | `anim` component / state graph (verify) | `animation-name`, `autoplay` |
| Morph targets | `mesh.morphTargetInfluences[i]` (names: `morphTargetDictionary`) | same, via ref | `mesh.morphTargetManager.getTarget(i).influence` | morph instance weights (verify) | not exposed |
| Skeleton debug | `SkeletonHelper` | `<primitive object={new SkeletonHelper(..)}/>` | `skeleton` viewer / Inspector | debug draw lines | - |
| Per-frame logic | render loop callback | `useFrame((state, dt) => ...)` | `scene.onBeforeRenderObservable` | `app.on('update', dt => ...)` | events only |
| Resize | handle `resize` (see viewer) | automatic | `engine.resize()` | `app.resizeCanvas()` | automatic |
| Cleanup | `geometry/material/texture.dispose()`, `mixer.uncacheRoot` | R3F disposes on unmount | `scene.dispose()`, `mesh.dispose()` | `entity.destroy()`, asset unload | remove element |

Handy: `npx gltfjsx model.glb` generates an R3F component from a GLB (verify the CLI/options first; needs Node + network to install).

## Differences that bite
- **Handedness**: three.js and glTF are right-handed. Babylon is left-handed by default; its glTF loader compensates with a
  root node, so check orientation/mirroring and `scene.useRightHandedSystem` before debugging "mirrored" models.
- **Color management**: all of them expect sRGB textures/linear lighting by default now; verify the engine/version setting
  if colors look washed out or too dark.
- **Animation names and node names** come from the glTF; keep them stable across engines.
- **Decoders** (Draco/Meshopt/KTX2) must be configured per engine; the three viewer shows the pattern.
- **Loop/render control**: R3F can render on demand (`frameloop="demand"`); three needs you to stop `setAnimationLoop`.

## Delivery rule
When translating, say: "Translated from the Three.js version; verified against <docs/version> | not run here".
If the engine cannot be run in this environment, state that the translation is unexecuted.
