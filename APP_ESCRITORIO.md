# Andamios — aplicación de escritorio (sin Blender)

Estado: **0.8.0 — instalable en Windows y Linux**, rama `feature/app-independiente`. Versión del núcleo `0.8.0.dev0`.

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

### Anclajes a fachada en el cálculo

El extremo de pared de cada anclaje se apoya automáticamente
(`calc.pipeline.auto_add_tie_wall_supports`): el punto de fachada no se desplaza y, como el
anclaje está articulado en sus extremos, trabaja a axil (no transmite momento a la pared). Vale
para la app y para el add-on.

## Instalar

| Sistema | Fichero | Cómo |
|---|---|---|
| Windows 10/11 x64 | `Andamios-<v>-Setup.exe` | Doble clic. Instala para tu usuario sin pedir administrador (el asistente permite "para todos"). Menú Inicio, icono opcional en el escritorio, asociación `.andamio`. Desinstalar: Configuración → Aplicaciones. |
| Ubuntu / Debian | `andamios_<v>_amd64.deb` | `sudo apt install ./andamios_<v>_amd64.deb` → `/opt/andamios`, comando `andamios`, entrada en el menú y asociación `.andamio`. |
| Otros Linux | `Andamios-<v>-linux-x86_64.tar.gz` | Descomprimir y ejecutar `Andamios/Andamios`. |

Los ejemplos (`edificio_L.step`, `nave.obj`, `trayectoria_L.csv`) van dentro de la instalación
(`_internal/samples`; en Windows hay un acceso "Ejemplos de Andamios" en el menú Inicio).

## Compilar los instaladores

La versión sale de `andamios_core.__version__`. El icono se regenera con `python tools/make_icon.py`.

**Windows** (necesita `.venv` con `requirements-app.txt` y [Inno Setup 6](https://jrsoftware.org/isinfo.php)):

```powershell
.venv\Scripts\python -m pip install pyinstaller
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
```

Hace PyInstaller (`dist\Andamios`, ~750 MB), pasa el autotest del ejecutable
(`Andamios.exe --selftest <carpeta>`: importa el ejemplo, genera, calcula, guarda captura y log)
y compila `packaging\windows\andamios.iss` → `dist\Andamios-<v>-Setup.exe`.

**Linux** (Ubuntu/Debian con `python3-venv` y `binutils`):

```bash
bash packaging/linux/build_linux.sh            # → dist/linux/*.deb, *.tar.gz (y AppImage si hay appimagetool)
```

El ejecutable hereda la glibc del sistema donde se compila: para repartirlo, compílalo en la
distribución más antigua que quieras soportar.

**GitHub Actions** (`.github/workflows/app-build.yml`, "App de escritorio"): se lanza a mano o con
una etiqueta `app-v*`, compila en Windows Server 2022 y Ubuntu 22.04, pasa los tests y el autotest
y deja el instalador, el `.deb` y el `.tar.gz` como *artifacts*. No publica ninguna release (el
flujo `release.yml` del add-on, con etiquetas `v*`, no cambia).

## Pendiente / fase 2

- Firma de código del instalador de Windows (sin firma, SmartScreen avisa la primera vez).
- Importación IFC (ifcopenshell) y nubes de puntos.
- Exportación BOM a Excel, plano a PDF/DXF, modelo STEP/IFC.
- Informe HTML con vistas 3D (`calc/report.py` usa capturas de Blender; en la app se harán con VTK).
- Deformada, autocorrección y validador previo dentro de la app (existen en `calc/`).
- Escaleras con posición manual (`ladder_positions`) en la interfaz.
- `calc/cad_plan.extract_floor_heights` lee `props.floor_h`/`scaffold_h`, que no existen en el
  add-on (las cotas de plantas del plano salen sólo con base y +2 m). La app usa
  `floor_count`/`floor_height` correctamente.
