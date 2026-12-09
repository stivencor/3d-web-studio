# 3D Web Studio

**Una skill de agente para 3D en la web**: reproducir una referencia visual, construir una escena
interactiva desde un brief, leer y reparar archivos GLB/glTF, crear rigs y animaciones por código, y
verificar el resultado con honestidad - con un pequeño kit de herramientas Python que corre localmente.

![El bucle acotado: referencia, analizar, enrutar, construir, verificar, entregar](assets/docs/pipeline.svg)

| | |
|---|---|
| **Qué es** | Instrucciones (`SKILL.md` + 18 referencias) y 12 herramientas Python para un agente de IA |
| **Anfitrión** | Cualquier agente que lea imágenes y ejecute Python (OpenCode, Claude Code, Codex, Gemini CLI, Cursor...) |
| **Dependencia del núcleo** | Solo la biblioteca estándar de Python 3.8+ |
| **Opcionales** | ffmpeg/OpenCV, Pillow, un navegador headless, Node, Blender, gltf-transform |
| **Versión** | 0.1.0 |
| **Licencia** | MIT |

---

## Qué es - y qué no es

Es un **método más herramientas locales**. La skill le indica al agente cómo analizar una referencia,
cómo descomponer un objeto en piezas antes de dibujar geometría, cómo ensamblarlo, cómo verificar el
resultado contra la referencia y cómo reportar lo que no verificó. Los scripts le dan capacidades
reales en lugar de suposiciones: inspeccionar un GLB, repararlo, construir un rig desde una spec,
renderizar puntos de vista fijos.

**No** es:

- un editor 3D, un reemplazo de un DCC ni una granja de render;
- un generador de modelos que produce personajes orgánicos fotorrealistas desde un prompt;
- una aplicación autónoma: corre dentro de tu agente, y el agente es quien ejecuta el método;
- una garantía: un agente anfitrión puede ignorar las reglas, y las plantillas son limitadas por diseño.

La frase honesta: **hace que un resultado 3D web sea reproducible, inspeccionable y verificado con
honestidad - no hace aparecer habilidad de modelado de la nada.**

---

## Para quién es

- Desarrolladores y diseñadores que tienen una referencia (foto, video, modelo existente) y quieren un
  resultado 3D web que de verdad se parezca a ella.
- Equipos que necesitan que el trabajo 3D sea revisable: puntos de vista fijos, reportes por ronda,
  ediciones reversibles.
- Agentes y frameworks de agentes que necesitan un flujo 3D disciplinado en lugar de código improvisado.
- Quien publica **páginas 3D interactivas** (secciones hero, narrativas con scroll, configuradores,
  visualizaciones de datos) o **juegos web** (guía de arquitectura, física, assets, streaming de mundo).

## Para quién no es

- Personajes humanos/criaturas fotorrealistas construidos desde cero (ver [Limitaciones](#limitaciones-conocidas)).
- Precisión de ingeniería tipo CAD, escultura o autoría de animación de producción en un DCC.
- Quien espera un botón "imagen a juego final" en un clic.
- Proyectos que no pueden ejecutar Python ni abrir un navegador: la verificación se degrada a "no verificado".

---

## Capacidades y capas de confianza

Cada tarea se entrega declarando su capa de confianza. Es deliberado: evita vender un resultado guiado
como si fuera uno probado.

| Tarea | Ruta | Confianza |
|---|---|---|
| Analizar una referencia de imagen/video y separar medido de inferido | `reference-analysis.md` | **Núcleo** |
| Construir una escena Three.js interactiva desde un brief | `from-scratch.md` | **Núcleo** |
| Inspeccionar, validar, reparar y editar un GLB/glTF | `glb_inspect` / `glb_validate` / `glb_edit` | **Núcleo** |
| Rigs por piezas y animación por código para props y máquinas | `glb_build_rig` + `rigging-router.md` | **Núcleo** |
| Verificar renders contra la referencia en puntos de vista fijos | `capture.py` / `still.py` | **Núcleo** (requiere navegador) |
| Rigs humanoides, retargeting, traducción de motor | `rigging-router.md`, `engine-translation.md` | **Guiada** |
| Criaturas, auto-rigging, fotogrametría, splats, image-to-3D | `faithful-reconstruction.md` | **Mejor esfuerzo** |
| Arquitectura de juego, física, assets, mundo, netcode | seis referencias `game-*.md` | **Guía** (la skill no la ejecuta) |

---

## Cómo funciona

1. **Conocer el entorno** - `scripts/env_check.py` informa qué puede hacer realmente esta máquina
   (frames de video, métricas de imagen, render headless, optimización, Blender, red). El plan usa solo
   lo que existe; cada herramienta ausente viene con su alternativa.
2. **Aclarar lo básico** - un mensaje corto pregunta solo lo que el pedido no responde: seguir o
   mejorar, objetivo, motor, dispositivo. Sin interrogatorio.
3. **Analizar** - cada hallazgo sobre la referencia se etiqueta **medido**, **inferido** o
   **desconocido**. Una imagen es un punto de vista; la espalda es una suposición hasta que exista una
   segunda vista.
4. **Enrutar** - escena desde cero, edición de GLB, rig mecánico, rig humanoide, criatura,
   reconstrucción fiel. La ruta decide qué referencia se carga.
5. **Construir** - una **tabla de piezas** por objeto (pieza, clase de geometría, material, sección,
   anclaje, nivel de detalle, `loads`) antes de que exista geometría.
6. **Verificar y entregar** - renderizar los mismos puntos de vista que la referencia, comparar lado a
   lado, reportar fila por fila, corregir en un bucle acotado (3 rondas por defecto, 5 máximo) y
   entregar con ids de deshacer y una lista numerada de mejoras propuestas.

---

## Las reglas que la definen

1. **Medido vs inferido vs desconocido** en cada hallazgo. Suposiciones dichas como hechos son la
   principal forma en que estos resultados engañan.
2. **Nunca afirmar una verificación que no se hizo.** Validar el archivo no es verificación visual. Una
   fila del checklist marcada "OK" sin un render lado a lado no es verificación.
3. **Las mejoras se proponen, nunca se aplican sin aprobación** (lista numerada, tú eliges). Los
   defectos que el propio agente introdujo en la sesión se corrigen, se registran y son reversibles.
4. **Todo cambio automático es reversible** - `glb_edit.py --in-place` va precedido de
   `change_log.py snapshot`, y los ids se reportan.
5. **Declarar la capa de confianza**: Núcleo, Guiada o Mejor esfuerzo.
6. **Protocolo de dependencias** - paquetes y servicios externos se proponen con nombre, por qué la
   alternativa propia no alcanza, el coste y una pregunta explícita. Nunca se instalan en silencio.
7. **Bucle acotado** - 3 rondas por defecto, 5 máximo, un reporte por ronda, y luego parar y listar lo
   que todavía difiere.
8. **Si lo construyes, debe leerse como es** - cada objeto nombrado pasa el test de nombre en el render,
   construido por descomposición integral y ensamblaje medido. Si no se envió referencia, la referencia
   se **investiga** y se guarda en `refs/` primero; construir desde la imaginación y comparar contra nada
   no está permitido.
9. **Deja el espacio de trabajo limpio** - los scripts de prueba, fixtures, sondas y muestras descargadas
   que solo se crearon para probar algo viven fuera del proyecto (carpeta temporal del sistema) o en
   `_scratch/`, y se borran antes de entregar; se reporta qué se eliminó. Un archivo que duplica uno
   existente se borra, no se entrega dos veces. Solo quedan las salidas reales (`refs/`, `shots/`,
   modelos, documentos de análisis y verificación).

---

## Requisitos

| | |
|---|---|
| **Python** | 3.8+ para los scripts del núcleo (probado en 3.12); 3.10+ para la autoprueba |
| **Opcionales** | ffmpeg u OpenCV (frames de video) · Pillow (métricas de imagen) · un navegador como Chrome/Edge para renders · Node / Blender / gltf-transform para optimización y conversión pesadas |
| **Red** | el visor carga three.js desde un CDN; sin internet usa una copia local (`?three_base=`) |
| **Disco** | sin paso de build, sin `node_modules` obligatorio |

`env_check.py` detecta cada herramienta opcional e imprime su alternativa. Nada se asume.

---

## Instalación

Rutas por agente y comandos copiar-y-pegar: **[`INSTALL.md`](INSTALL.md)**.

La versión corta (OpenCode, Windows):

```powershell
git clone https://github.com/stivencor/3d-web-studio.git $env:USERPROFILE\src\3d-web-studio
Copy-Item -Recurse -Force $env:USERPROFILE\src\3d-web-studio "$env:USERPROFILE\.config\opencode\skills\3d-web-studio"
```

El nombre de la carpeta debe coincidir con `name:` en el frontmatter (`3d-web-studio`). Para agentes sin
carpeta de skills, apunta al agente a `SKILL.md` primero.

---

## Inicio rápido

Ejecuta los scripts **desde la carpeta de la skill** (las rutas son relativas a ella).

```bash
python3 scripts/env_check.py                          # qué puede hacer este entorno
python3 scripts/glb_build_rig.py --list-examples      # specs de ejemplo
python3 scripts/glb_build_rig.py assets/examples/robot-arm.spec.json -o arm.glb
python3 scripts/glb_validate.py arm.glb --json        # se esperan 0 errores
python3 scripts/capture.py arm.glb --out shots/       # renders headless + shots.json
python3 tests/run_tests.py                            # PASS / FAIL / SKIP por prueba
```

Ver un modelo de forma interactiva:

```bash
python3 -m http.server 8000        # en la carpeta de la skill
# abrir http://localhost:8000/assets/viewer-template.html?model=/ruta/al/modelo.glb
```

Assets y validación de juego:

```bash
python3 scripts/search_refs.py --game-asset zombie --out refs/zombie/vistas
python3 scripts/glb_validate.py assets/player.glb --game --json
```

---

## Scripts

Biblioteca estándar de Python salvo que se indique. Todos soportan `--help`. Los códigos de salida son
uniformes: **0** ok · **1** errores de validación · **2** uso/error · **3** capacidad ausente.

| Script | Qué hace |
|---|---|
| `env_check.py` | Detecta herramientas y capacidades, imprime la alternativa de cada una ausente |
| `glb_inspect.py FILE [--json]` | Nodos, mallas, huesos, clips, morphs, texturas, presupuestos |
| `glb_validate.py FILE [--json] [--game]` | Estructura, skin, pesos, animación, normales; `--game` añade colisionadores/LODs/texturas/física |
| `glb_edit.py CMD FILE (--out F ...)` | `rename-node`, `rename-animation`, `remove-animation`, `trim-clip`, `set-material`, `normalize-weights`, `normalize-quats`, `fix-bounds`, `prune`, `flip-winding` |
| `glb_build_rig.py SPEC -o OUT.glb` | Construye un GLB con rig y animación desde una spec JSON (`--list-examples`, `--example NAME`, `--check`) |
| `change_log.py` | Snapshot / listar / revertir cambios (restauración bit a bit) |
| `extract_frames.py VIDEO --out DIR` | Frames de un video (requiere ffmpeg u OpenCV) |
| `compare_images.py REF RENDER` | Métricas de apoyo y hoja de diferencias (requiere Pillow; nunca es el veredicto) |
| `capture.py MODEL --out DIR` | Renders en puntos de vista fijos de un GLB en `assets/viewer-template.html` (requiere navegador) |
| `still.py --root DIR --views shots.json` | Stills reproducibles de una escena **propia** que implemente el modo still canónico (requiere navegador) |
| `search_refs.py` | Búsqueda/descarga de imágenes de referencia como fallback en `refs/<objeto>/vistas/` con un manifiesto `views.json`; presets con `--game-asset` (requiere red; las herramientas nativas del anfitrión van primero) |
| `_glb.py` | Lector/escritor GLB compartido por los demás scripts (no es un CLI) |

El visor, `assets/viewer-template.html`, es una página three.js de un solo archivo: clips, sliders de
morphs, esqueleto, modo captura y fallback WebGL.

---

## Qué hay en `references/`

Se cargan solo cuando la tarea las necesita, nunca todas a la vez.

| Referencia | Léela cuando |
|---|---|
| `workflow.md` | Cualquier tarea guiada por una referencia: fases, bucle, plantilla de reporte |
| `reference-analysis.md` | Analizar una imagen/video; sets de fotos de una habitación; cómo comparar un render |
| `tool-routing.md` | Elegir motores, formatos, herramientas; convertir FBX/OBJ/USD |
| `glb-format.md` | Abrir, entender o reparar un GLB/glTF |
| `rigging-router.md` | El objeto necesita huesos: clasificar mecánico / humanoide / criatura |
| `animation.md` | Crear o editar clips, morphs, código de reproducción |
| `improvements.md` | El usuario pide "hazlo mejor": formato de propuesta |
| `engine-translation.md` | El proyecto usa R3F, Babylon, PlayCanvas o model-viewer |
| `performance-a11y.md` | Velocidad, móvil, accesibilidad, carga, fallbacks |
| `faithful-reconstruction.md` | Se pide una malla exacta desde fotos/video/IA (consentimiento, métodos, limpieza) |
| `from-scratch.md` | Sin referencia: escenas, páginas, configuradores, más el bucle de referencia por objeto |
| `game-architecture.md` | Bucle de juego, input, cámara, ECS vs herencia, presupuestos |
| `game-physics.md` | Configuración de Rapier, character controller, capas de colisión, timestep fijo |
| `game-animation.md` | Máquinas de estado, blending, root motion, IK, apoyo de pies |
| `game-assets.md` | Convenciones glTF, formas de colisión, LODs, texturas, streaming, validación |
| `game-world.md` | Chunks, streaming, impostores, oclusión, portales, origin rebasing |
| `game-systems.md` | Character controller completo, cámara, input, guardado, HUD, audio, partículas |
| `game-netcode.md` | Transportes, autoridad, predicción, reconciliación, interpolación, anti-cheat |

---

## Reglas de modelado que la skill exige

- **Tabla de piezas antes de la geometría.** Todo objeto multiparte tiene una fila por pieza: clase de
  geometría, material, sección, anclaje y nivel de detalle. Una tabla de una sola fila significa que el
  objeto no se miró de verdad.
- **Columna `loads`.** Las piezas son `start` o `on-interaction (<cuál>)`: el cuerpo de un cajón, la cara
  interna de una puerta o el interior de un gabinete se cargan **cuando la interacción lo revela**, con
  paridad de posición y verificación en el estado final. Solo las piezas que permanecen invisibles pueden
  quedarse mínimas.
- **Detalle por distancia y visibilidad.** Una puntuación de prominencia por pieza, más tres niveles de
  distancia, y carga por chunks que sigue el movimiento de la cámara. Las piezas nunca visibles reciben
  solo espesor anti-transparencia.
- **Escalera de realismo L0-L4.** Plano → PBR + iluminación → detalle de material → vida autorada
  (objetivo por defecto L3) → simulación en tiempo real (L4, opt-in, con coste). El nivel declarado debe
  verse en el render.
- **Física en tres niveles.** **T1 fundamentada** es siempre obligatoria (contacto de reposo medido,
  colisionadores reales, movimiento coherente). **T2 simulación** solo para objetos héroe donde es
  visible, propuesta con coste y consentimiento. **T3 simulación global** nunca por defecto.
- **Puerta de reconocibilidad.** Cada objeto que el texto nombra debe leerse como ese objeto en la
  cámara por defecto. Una extrusión fina se lee como cartón de lado.

---

## Calidad de salida que puedes esperar

| Salida | Qué obtienes | Ejemplo |
|---|---|---|
| Rig mecánico desde una spec | Piezas primitivas limpias, skinning correcto, animación por código | abajo |
| Escena interactiva desde un brief | Escena ensamblada, tablas de piezas, stills, reporte por ronda | verificada con `still.py` |
| Inspección/reparación de GLB | Comprobaciones estructurales reales y reversión bit a bit | ids de `change_log.py` |
| Personaje humanoide | **Rig primitivo como máximo** - bloques y esferas sobre un esqueleto | ver la limitación de abajo |

![Captura real del ejemplo robot-arm: un rig por piezas construido desde una spec JSON](assets/docs/robot-arm-iso.png)

*Captura real, no un mockup: `glb_build_rig.py assets/examples/robot-arm.spec.json` y luego
`capture.py arm.glb --views iso` (Chrome headless, `shots.json` dice `verified_visually: true`).*

Este es el nivel honesto de los ejemplos construidos por código: **primitivas limpias, con rig y
animables**, no mallas esculpidas.

---

## Juegos: qué obtienes y qué no

Las seis referencias `game-*.md` son **guía de diseño e implementación** para construir juegos en
Three.js + Rapier: arquitectura, física, animación, assets, streaming de mundo, sistemas y netcode.
Cubren problemas reales (timestep fijo, controllers de cápsula, capas de colisión, LODs, chunks,
predicción) con esbozos de código.

Lo que la skill **no** hace:

- no genera código de gameplay, niveles ni un juego jugable;
- no obliga al agente a seguir la guía - un agente anfitrión puede escribir física propia en lugar de
  Rapier, y la skill no puede detectarlo;
- `tests/game_smoke_test_real.py` es una **plantilla atada a una API de escena** (`window.warehouse`,
  `playerController`, `playerMesh`). Contra otro proyecto reportará fallos; adapta los selectores antes
  de usarlo como puerta;
- `glb_validate.py --game` es un **linter heurístico** (extensión de colisionador, pistas de LOD,
  sugerencias KTX2/ORM), no una prueba de gameplay.

Usa las referencias de juego como checklist de tu propia implementación, y el smoke test como punto de
partida, no como veredicto universal.

---

## Verificación, con honestidad

- **GLB**: `capture.py` renderiza el visor en los puntos de vista de la referencia; `shots.json` registra
  `ok`, en blanco o error por captura.
- **Escena propia**: la escena implementa el modo still canónico (cámara en parámetros de URL, UI oculta,
  `window.__READY` cuando se dibuja el primer frame) y `still.py` reproduce las mismas capturas entre
  rondas.
- **Comparación**: lado a lado, fila por fila, etiquetada medido/inferido/desconocido. Las métricas de
  `compare_images.py` apoyan la comparación; nunca la reemplazan.
- **Reportes frescos**: si cambian las entradas, el reporte se reescribe. Un reporte viejo es una
  afirmación falsa.
- **Acotado**: 3 rondas por defecto, 5 máximo, y luego parar y listar lo que todavía difiere.

Modos de fallo honestos conocidos: los navegadores headless pueden no tener GPU (los scripts piden
SwiftShader y lo dicen cuando falla), y sin navegador la respuesta es "no pude verificar visualmente -
envía una captura".

---

## Limitaciones conocidas

1. **Los personajes orgánicos fotorrealistas están fuera de alcance.** Los constructores crean primitivas
   sobre un esqueleto. Para un humano realista, trae una malla base (MakeHuman, Mixamo, Kenney, un asset
   con licencia) y usa la skill para **validarla, repararla, riggearla y animarla** - no esperes que la
   skill esculpa uno.

   ![El ejemplo character-capsule: un rig primitivo, no un humano realista](assets/docs/character-capsule-front.png)

   *`character-capsule.spec.json` renderizado por `capture.py`. Es un rig de marcador de posición para
   trabajo de controller, no un modelo de personaje.*

2. **Las referencias de juego son guía, no imposición.** Un agente puede ignorarlas; la skill no puede
   probar que se usó Rapier ni que el character controller sigue la spec.
3. **La validación `--game` es heurística.** Detecta metadatos de colisionador ausentes, pistas de LOD y
   formato de textura, pero no puede probar gameplay.
4. **La verificación visual necesita un navegador.** El render headless puede fallar sin GPU; la respuesta
   honesta entonces es "no verificado".
5. **La búsqueda de referencias puede estar bloqueada.** `search_refs.py` usa DuckDuckGo como fallback;
   los motores cambian y limitan. Las herramientas de navegador/búsqueda del propio agente se prefieren, y
   las imágenes que aporta el usuario son siempre la mejor fuente.
6. **Las métricas necesitan Pillow; el video necesita ffmpeg/OpenCV.** Sin ellas la skill lo dice y vuelve
   al checklist visual.
7. **Las traducciones de motor (R3F, Babylon, PlayCanvas, model-viewer) están escritas desde conocimiento**,
   no ejecutadas. Verifícalas contra la documentación actual.
8. **Sin pipeline de CI.** La autoprueba corre localmente; SKIP no es PASS.
9. **El comportamiento del anfitrión varía.** La activación de la skill, los permisos de archivos y el
   acceso a herramientas dependen del agente anfitrión, no de este repositorio.
10. **`game_smoke_test_real.py` es específico de una escena** (ver [Juegos](#juegos-qué-obtienes-y-qué-no)).

---

## Problemas que suelen encontrar los usuarios

| Síntoma | Por qué | Qué hacer |
|---|---|---|
| "El personaje parece una cápsula con cajas flotando" | Es el rig primitivo que construye el builder | Úsalo para prototipos de controller; trae una malla base real para algo visible |
| "Mi juego ignora Rapier / la referencia game-physics" | Las referencias son guía; el agente escribió su propio código | Pide al agente que siga `game-physics.md`, o revisa tú el módulo de física |
| "El minimapa está invertido / los ejes de cámara pelean" | Eso es código del juego, no de la skill | Corrígelo en el proyecto; la skill no es dueña de la lógica de gameplay |
| "La skill no se activó" | Descripción, nombre de carpeta o configuración del anfitrión | La carpeta debe igualar `name:`; `SKILL.md` con mayúsculas exactas; prueba 5-10 prompts reales |
| "El visor sale en blanco / error CORS" | Se abrió con `file://`, o el CDN está bloqueado | Sirve por `http://`; sin internet usa `?three_base=/ruta/a/three` |
| "`search_refs.py` no encontró nada" | Motor de búsqueda bloqueado o red caída (exit 3) | Usa el navegador/búsqueda del anfitrión, o pon las imágenes en `refs/` tú mismo |
| "Las pruebas muestran SKIP" | Falta una herramienta (ffmpeg, Pillow, Playwright) | Lee la línea del skip; instálala, o acepta el hueco honesto |
| "`still.py` produjo capturas en blanco" | Fallo de GPU/WebGL en headless | Corre con navegador visible, o envía una captura manual |
| "El agente cambió mi modelo sin preguntar" | La regla 3 la violó el agente anfitrión | Debe ser una propuesta numerada; usa `change_log.py revert <id>` |
| "Un ejemplo no construye" | Error de spec o forma no soportada | Corre `glb_validate.py --json`; lee el código de error, no parchees el validador |

---

## Rendimiento y accesibilidad

La skill entrega un checklist, no una promesa: medir primero, partir de presupuestos (draw calls,
triángulos, memoria de textura, tiempo de frame), preferir LODs e instancing antes que borrar, empaquetar
texturas ORM, respetar `prefers-reduced-motion`, mantener navegación por teclado y estados de foco, y dar
un fallback cuando WebGL no está disponible. Detalles: `references/performance-a11y.md`.

---

## Autoprueba

```bash
python3 tests/run_tests.py
```

Medido en la máquina que construyó este repositorio (Windows, Python 3.12.13):
**30 PASS / 0 FAIL / 4 SKIP**. Tus números pueden variar según las herramientas instaladas. Los skips son
huecos honestos de capacidad, no aprobados:

| Prueba omitida | Necesita |
|---|---|
| `t24_extract_frames_real_video` | ffmpeg |
| `t25_compare_images_metrics_behave` | Pillow |
| `t32_still_without_handshake_fails_honestly` | Playwright (Python) |
| `t35_game_smoke_test_real_structural` | Playwright (Python) |

La suite cubre: rigs de ejemplo y comprobaciones independientes por cinemática directa; el validador
detectando archivos rotos a propósito; reparaciones; ediciones; reversión bit a bit; variantes `.gltf`;
fallos limpios con entradas malas; comportamiento con herramientas opcionales ausentes; extracción de
frames; métricas de imagen; comprobaciones estáticas del visor; estructura de la skill, enlaces, tamaño e
imports solo de biblioteca estándar.

Lo que **no** prueba: calidad de render WebGL real, captura headless en tu máquina, traducciones de motor,
calidad de auto-rigging ni el comportamiento de tu agente. Ver [`TESTING.md`](TESTING.md).

---

## Versionado

Los cambios solo de documentación van bajo `Unreleased` en [`CHANGELOG.md`](CHANGELOG.md); las versiones se
numeran al publicar. El frontmatter de la skill lleva la versión actual.

## Contribuir

Los cambios son bienvenidos si mantienen intactas las reglas de honestidad: medido vs inferido, ninguna
verificación afirmada sin hacerla, propuestas antes de cambios visuales, ediciones reversibles y ninguna
dependencia nueva sin el protocolo de consentimiento. Corre `python3 tests/run_tests.py` antes de abrir un
pull request.

## Licencia y créditos

MIT - ver [`LICENSE`](LICENSE).

Construido sobre el trabajo de otros: [three.js](https://threejs.org) (MIT) para el visor y los ejemplos;
[Rapier](https://rapier.rs) (Apache-2.0) como motor de física recomendado por las referencias de juego;
especificación `glTF` 2.0 (Khronos). No se incluyen assets de terceros - los rigs de ejemplo se generan
desde specs JSON.

## Idioma

Las instrucciones y referencias están en inglés porque la terminología de API y 3D lo está. El agente
responde en el idioma en que escribe el usuario. Guía humana en inglés: [`README.md`](README.md).
