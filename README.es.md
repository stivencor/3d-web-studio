# 3d-web-studio (guía en español para ti)

Esta guía es para personas. **El agente no la carga**: él lee `SKILL.md` y las `references/` (en inglés, porque la
terminología 3D y las APIs están en inglés). El agente siempre responde en tu idioma.

## Qué hace
A partir de una **imagen, video, diseño o modelo 3D existente**, la skill ayuda al agente a:
1. **Analizar** la referencia y separar lo *medido* de lo *inferido* (una sola imagen no muestra la parte trasera ni la profundidad real).
2. **Reconstruir** en web: por defecto una recreación interpretativa en código (Three.js). Como ruta opcional, mallas fieles con herramientas externas (fotogrametría, splats, image-to-3D) si el entorno las tiene.
3. **Leer y modificar GLB/glTF**: mallas, materiales, huesos, pesos, animaciones, morph targets (inspeccionar, validar, renombrar, recortar clips, cambiar materiales, reparar, optimizar peso).
4. **Crear rigs y animaciones**: objetos mecánicos y criaturas simples por código; humanoides y criaturas orgánicas con rutas guiadas / mejor esfuerzo.
5. **Verificar** con un bucle acotado (3 a 5 rondas): render, comparación con la referencia, validación del archivo.
6. **Proponer mejoras** sin aplicarlas sin tu aprobación.

## Decisiones que tomamos juntos (y están en la skill)
- Reconstrucción: interpretativa por defecto, fiel como opción (si hay herramientas).
- Casos: editar/inspeccionar modelos existentes y crear rigs/animaciones; mezcla de mecánicos, humanoides y criaturas.
- Salida: Three.js como base; traducción a R3F, Babylon, PlayCanvas, model-viewer mediante tabla de equivalencias.
- Scripts: Python con librería estándar (núcleo); Node, Blender, ffmpeg, Pillow, navegador son opcionales y se detectan.
- Idioma: instrucciones en inglés, `description` bilingüe, respuestas en tu idioma.
- Análisis visual: checklist + métricas de apoyo (nunca veredicto). Siempre marca qué es medido y qué inferido.
- Mejoras: **solo propone**, en lista numerada; tú eliges ("aplica 1, 3 y 5"). Modo "aprueba todo" solo si tú lo activas.
- Defectos que el propio agente introduce al construir: los corrige solo y los registra en un log **reversible**. Lo que ya existía en tu modelo, o cualquier cambio visual, solo se propone.

## Estructura
```
3d-web-studio/
├── SKILL.md              enrutador corto, modos y reglas
├── README.es.md          esta guía
├── TESTING.md            qué probar tú en tu entorno
├── references/           (se cargan solo cuando hacen falta)
├── scripts/              Python estándar: env_check, glb_inspect, glb_validate, glb_edit,
│                         glb_build_rig, change_log, extract_frames, compare_images, capture, _glb (librería común)
├── assets/viewer-template.html   visor Three.js de un solo archivo
├── assets/examples/      3 especificaciones de ejemplo (robot-arm, windmill, tentacle)
└── tests/run_tests.py    batería de pruebas autónoma
```
Añadidos respecto al diseño aprobado (necesarios para que funcione): `scripts/_glb.py` (lectura/escritura GLB común),
`scripts/capture.py` (capturas headless que el bucle de verificación necesita) y `tests/run_tests.py`.

## Instalación
Copia la carpeta `3d-web-studio/` donde tu agente carga skills (por ejemplo `~/.claude/skills/` en Claude Code, o súbela
como skill en claude.ai). Para otros agentes: haz que lean `SKILL.md` primero; los scripts se ejecutan con `python3`.

## Frases para activarla
"Recrea esta imagen en 3D con Three.js", "analiza este video y reconstruye el objeto", "inspecciona este .glb y dime los huesos",
"agrégale una animación de idle a este modelo", "optimiza este GLB", "proponme mejoras para esta escena 3D".

## Comandos útiles (desde la carpeta de la skill)
```
python3 scripts/env_check.py                      # qué herramientas hay
python3 scripts/glb_inspect.py modelo.glb         # estructura, huesos, clips, presupuestos
python3 scripts/glb_validate.py modelo.glb        # errores y advertencias
python3 scripts/glb_build_rig.py --list-examples  # ejemplos de rig por código
python3 tests/run_tests.py                        # autoprueba de la skill
```

## Límites honestos
- Una imagen = un punto de vista: la parte trasera y la profundidad son inferencias.
- Auto-rigging de humanoides/criaturas y retargeting no son automáticos ni garantizados; la skill valida y avisa.
- Gaussian Splats/NeRF no son mallas (no tienen huesos).
- Video -> captura de movimiento (mocap) queda fuera: se recrea el movimiento a mano/por código.
- El visor carga Three.js desde un CDN fijado; sin internet usa una copia local (`?three_base=`).
- Ver `TESTING.md` para lo que no pude verificar en mi entorno.
