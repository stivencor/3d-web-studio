# 3d-web-studio

Una skill de agente para **3D en la web**: convierte una referencia visual (imagen, video, diseño o
modelo 3D existente) en un resultado web 3D funcional - o **construye una escena 3D interactiva
desde cero** -, lo verifica con honestidad y propone mejoras en lugar de imponerlas.

Funciona con cualquier agente que pueda leer imágenes y ejecutar Python. El núcleo solo necesita la
biblioteca estándar de Python; cada capacidad opcional (ffmpeg, Pillow, navegador headless, Node,
Blender) se detecta y se reporta, nunca se asume. Guía en inglés: [`README.md`](README.md).

## Qué hace

1. **Analizar** la referencia y separar lo *medido* de lo *inferido* (una imagen muestra un solo punto de vista).
2. **Reconstruir** en la web: recreación interpretativa en código por defecto (Three.js); rutas fieles
   (fotogrametría, splats, image-to-3D) solo cuando el usuario las pide y las herramientas existen de verdad.
3. **Leer y editar GLB/glTF**: mallas, materiales, huesos, pesos, animaciones, morph targets.
4. **Crear rigs y animaciones**: mecánicos/prop por código de forma confiable; humanoides y criaturas
   en rutas guiadas / de mejor esfuerzo con capas de confianza explícitas.
5. **Construir desde cero**: páginas 3D interactivas - secciones hero, narrativas con scroll,
   configuradores de producto, experiencias, visualizaciones de datos 3D.
6. **Bucle de referencia por objeto**: para cada objeto (silla, monitor, cama, cajón, PC, planta...),
   la skill busca en la web vistas múltiples del objeto, construye una tabla de piezas, lo construye
   pieza por pieza y compara el resultado contra las vistas recopiladas.
7. **Partes perezosas, completas al interactuar**: cajones, puertas, gabinetes, tapas, paneles se
   cargan **al abrirse** (cuerpo completo detrás del panel), no antes. Lo que permanece invisible
   se queda mínimo.
9. **Verificar** con un bucle acotado (render -> comparar -> validar -> reportar) y **proponer**
   mejoras como lista numerada; nada visual cambia sin aprobación.

## Las reglas que la definen

- **Medido vs inferido vs desconocido** en cada hallazgo sobre una referencia.
- **Nunca afirmar una verificación que no se hizo** - validar el archivo no es verificación visual.
- **Las mejoras se proponen, nunca se aplican sin aprobación**; tus propios defectos de la sesión se
  corrigen solos y se registran de forma reversible.
- **Partes perezosas, completas al interactuar**: las partes que una interacción revela (cuerpo del
  cajón, cara interna de la puerta, interior del gabinete) se cargan al interactuar; "no visible =
  no construido" aplica solo a partes que permanecen invisibles.
- **Física en tres niveles**: T1 fundamentada (siempre: contacto medido, colisionadores reales,
  movimiento coherente); T2 simulación en tiempo real para objetos héroe donde es visible (propuesta
  con coste, consentimiento); T3 simulación global nunca por defecto.
- **Protocolo de dependencias**: paquetes externos se proponen con nombre, por qué la alternativa
  propia no alcanza, coste, y **consentimiento explícito** - nunca se instalan en silencio.
- **Un resultado honesto más pequeño pesa más que uno grande y falsamente afirmado.**

## Requisitos

| | |
|---|---|
| Python | 3.8+ para los scripts del núcleo (probado en 3.12); 3.10+ para la autoprueba |
| Opcionales | ffmpeg u OpenCV (frames de video), Pillow (métricas de imagen), navegador headless (renders), Node / Blender / gltf-transform (optimización y conversión pesadas) |
| Red | el visor carga three.js desde un CDN; sin internet usa una copia local (`?three_base=`) |

`scripts/env_check.py` detecta las herramientas ausentes y reporta el fallback - nunca las asume.

## Inicio rápido

```bash
python3 scripts/env_check.py            # qué puede hacer este entorno (en Windows: `python` si hace falta)
python3 scripts/glb_build_rig.py --list-examples   # ejemplos de rig construidos por código
python3 scripts/search_refs.py --query "silla gamer" --out refs/silla/vistas  # búsqueda de referencia fallback
python3 tests/run_tests.py              # autoprueba: PASS / FAIL / SKIP por prueba
```

Abrí `assets/viewer-template.html?model=/ruta/al/modelo.glb` por http
(`python3 -m http.server` en la carpeta de la skill) para ver un modelo con clips, sliders de morphs
y esqueleto.

## Instalación

Ver [`INSTALL.md`](INSTALL.md) - comandos copiar-y-pegar para OpenCode, Claude Code, Codex, Gemini CLI,
Antigravity, Cursor y cualquier agente que lea `SKILL.md` primero, más la ruta universal
`npx skills add stivencor/3d-web-studio`.

## Estructura

```
3d-web-studio/
├── SKILL.md                   router corto: modos, reglas, tabla de enrutamiento
├── README.es.md               esta guía
├── TESTING.md                 qué se verificó y qué tenés que comprobar vos
├── INSTALL.md                 guía de instalación por agente
├── references/                se cargan solo cuando hacen falta (workflow, analysis, rigging, glTF, game-architecture, game-physics, game-animation, game-assets, game-world, game-systems, game-netcode, ...)
├── scripts/                   Python con biblioteca estándar: env_check, glb_inspect, glb_validate,
│                              glb_edit, glb_build_rig, change_log, extract_frames,
│                              compare_images, capture, still, search_refs, _glb (lector/escritor
│                              GLB compartido)
├── assets/viewer-template.html   visor three.js de un solo archivo (clips, morphs, modo captura, fallback)
├── assets/examples/           5 especificaciones de rig (robot-arm, windmill, tentacle, character-capsule, ragdoll, vehicle)
└── tests/run_tests.py         autoprueba autónoma
```

## Estado de la autoprueba

`python3 tests/run_tests.py` reporta PASS / FAIL / SKIP por prueba. SKIP significa que la prueba
necesitaba una herramienta que la máquina no tiene - **no** significa que pasó. Ver
[`TESTING.md`](TESTING.md) para la cobertura exacta y la lista de lo que hay que comprobar en tu
entorno (render WebGL real, captura headless, traducciones de motor, calidad del auto-rigging).

## Idioma

Las instrucciones y las referencias están en inglés (la terminología de API y 3D); el agente responde
en el idioma en que escribe el usuario. `README.md` es la guía humana en inglés; el agente no carga
ninguno de los dos README.

## Licencia

MIT - ver [`LICENSE`](LICENSE).