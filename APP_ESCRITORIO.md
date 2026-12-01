# Andamios — aplicación de escritorio (sin Blender)

Estado: **prototipo (fase 1)**, rama `feature/app-independiente`. Versión del núcleo `0.8.0.dev0`.

## Arquitectura

```
andamios_core/     Núcleo en Python puro (sin bpy, sin Qt)
  generator.py     generate_scaffold(puntos, params, builder): el generador de siempre
  params.py        ScaffoldParams: mismos nombres y valores por defecto que el panel de Blender
  catalog.py       Catálogo Ringlock / Layher Allround (bandejas, vanos, postes)
  parts.py         Part (pieza neutra en coordenadas mundo) + Builder / PartsBuilder
  vec.py           Vector 3D (sustituye a mathutils)
calc/              Cálculo EN 1993-1-1 + EN 12811, BOM y planos (igual que antes)
  parts_adapter.py Las piezas del núcleo "se parecen" a objetos de Blender → mismos extractores
  standalone.py    Cálculo, BOM y plano CAD sin Blender
andamios_addon.py  Add-on de Blender: BlenderBuilder crea los objetos a partir del núcleo
andamios_app/      Aplicación de escritorio PySide6 + VTK (pyvista)
packaging/         PyInstaller (Windows / Linux)
tools/             Comprobaciones de regresión contra Blender y prueba de humo de la app
samples/           Modelos de ejemplo (edificio STEP, nave OBJ, trayectoria CSV)
```

El generador emite piezas a través de un *builder*. Blender las convierte en objetos (como
siempre), la app en mallas VTK, y cálculo/BOM/plano las leen directamente. Un único generador
para las dos interfaces.

### Garantías de que no ha cambiado nada

- `tools/blender_snapshot.py` + `tools/compare_snapshot.py`: las 2.643 piezas de 5 configuraciones
  (recto, L Layher 3 plantas, U cerrado, terreno irregular con escaleras manuales, mínimo)
  coinciden con el add-on v0.7.15 en Blender 5.1 (≤ 0,02 mm; diferencia de precisión doble/simple).
- `tools/calc_parity.py`: el modelo FEM, el BOM, las líneas del plano y los símbolos funcionales
  son idénticos desde Blender y desde el núcleo.
- `andamios_core/tests`: referencia dorada de esas 5 configuraciones.

## Uso (desarrollo)

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-app.txt     # Linux: .venv/bin/python
.venv/Scripts/python -m andamios_app                             # abre la app
.venv/Scripts/python -m andamios_app samples/edificio_L.step     # abre e importa un modelo
.venv/Scripts/python -m pytest calc/tests andamios_core/tests andamios_app/tests
```

Flujo en la app:
1. **Archivo → Importar geometría** (STEP, IGES, OBJ, STL, PLY, glTF). STEP/IGES llegan en mm
   y se pasan a metros; en mallas se pregunta la unidad ("auto" = mm si mide > 500).
2. **Trayectoria**: escribe los puntos, pulsa **Picar en el modelo** y haz clic sobre la
   geometría, o **Importar…** un DXF (polilínea de planta) o CSV (`x;y;z`). El andamio se monta a
   la **izquierda** del sentido de avance; el botón ⇄ invierte el sentido.
3. Ajusta parámetros (se regenera solo con "Auto").
4. Pestaña **Cálculo → Calcular**: colorea por utilización y lista los elementos críticos (clic =
   acercar la cámara).
5. **Archivo → Exportar**: BOM HTML, plano CAD A3 multihoja HTML/SVG, modelo glTF/OBJ/STL, captura.
6. **Guardar proyecto** (`.andamio`, JSON con puntos, parámetros, opciones de cálculo y modelos
   importados con ruta relativa).

GPU: en Windows, **Opciones → Usar la GPU de alto rendimiento** guarda la preferencia en la
configuración de gráficos de Windows (se deshace desde Configuración > Pantalla > Gráficos).
En Linux con NVIDIA PRIME se activa el render offload automáticamente para el proceso.

## Empaquetado

```bash
.venv/Scripts/python -m pip install pyinstaller
.venv/Scripts/pyinstaller packaging/andamios.spec --noconfirm     # → dist/Andamios/
```

Probado en Windows 10: la carpeta `dist/Andamios` ocupa ~750 MB (Qt + VTK + OpenCASCADE) y
`Andamios.exe --selftest <carpeta>` importa el edificio de ejemplo, genera, calcula y guarda una
captura (`selftest.png`) y un log (`selftest.log`).

Pendiente (fase 2): instalador Inno Setup (Windows), AppImage/.deb (Linux, sin probar aún) y
GitHub Action.

## Pendiente / fase 2

- **Anclajes en el cálculo**: con `Anclajes a fachada` activado el solver da "Unstable node(s)"
  porque el extremo del anclaje en la fachada queda libre en el modelo FEM. Pasa igual en el
  add-on (el modelo es idéntico). Falta decidir la condición de contorno (apoyo articulado en el
  punto de fachada, restringiendo al menos la dirección perpendicular).
- Importación IFC (ifcopenshell) y nubes de puntos.
- Exportación BOM a Excel, plano a PDF/DXF, modelo STEP/IFC.
- Informe HTML con vistas 3D (`calc/report.py` usa capturas de Blender; en la app se harán con VTK).
- Deformada, autocorrección y validador previo dentro de la app (existen en `calc/`).
- Escaleras con posición manual (`ladder_positions`) en la interfaz.
- `calc/cad_plan.extract_floor_heights` lee `props.floor_h`/`scaffold_h`, que no existen en el
  add-on (las cotas de plantas del plano salen sólo con base y +2 m). La app usa
  `floor_count`/`floor_height` correctamente.
