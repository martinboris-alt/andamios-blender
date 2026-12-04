"""Visor 3D (VTK vía pyvista/pyvistaqt).

Capas:
- geometría importada (gris claro, semitransparente opcional);
- trayectoria (polilínea + esferas numeradas);
- andamio (un actor por categoría, con su color);
- coloreado por utilización tras el cálculo (azul → verde → amarillo → rojo).
"""

from __future__ import annotations

from typing import Callable, Dict, List, Optional

import numpy as np

from andamios_core import CATEGORY_COLORS

from .mesh_build import parts_by_collection_polydata, to_polydata

IMPORT_COLOR = (0.78, 0.78, 0.76)
PATH_COLOR = (0.85, 0.10, 0.55)


class ScaffoldViewer:
    """Envuelve un `pyvistaqt.QtInteractor` con las capas de la app."""

    def __init__(self, parent=None):
        from pyvistaqt import QtInteractor
        self.plotter = QtInteractor(parent)
        self.widget = self.plotter.interactor
        p = self.plotter
        p.set_background("#f4f6f8", top="#dde4ec")
        p.enable_anti_aliasing("ssaa")
        p.add_axes(interactive=False, line_width=2, color="black")
        self._import_actors: Dict[str, list] = {}
        self._scaffold_actors: Dict[str, object] = {}
        self._scaffold_meshes: Dict[str, object] = {}
        self._path_actors: List[object] = []
        self._cut_actors: List[object] = []
        self._scaffold_pick = False
        self._marker_actors: List[object] = []
        self._parts: list = []
        self._util_on = False
        self._picking = False
        self._pick_cb: Optional[Callable] = None
        self.import_opacity = 1.0
        self._first_view = True

    # ------------------------------------------------------------------ util
    def render(self):
        self.plotter.render()

    def reset_camera(self):
        self.plotter.reset_camera()
        self.render()

    def view(self, name: str):
        p = self.plotter
        {"iso": p.view_isometric, "top": p.view_xy, "front": p.view_xz,
         "side": p.view_yz}[name]()
        p.reset_camera()
        self.render()

    def screenshot(self, path: str):
        self.plotter.screenshot(path)

    # ------------------------------------------------------------ importados
    def add_import(self, key: str, model) -> None:
        self.remove_import(key)
        actors = []
        for body in model.bodies:
            pd = to_polydata(body.verts, body.tris)
            color = body.color or IMPORT_COLOR
            a = self.plotter.add_mesh(pd, color=color, opacity=self.import_opacity,
                                      smooth_shading=False, pickable=True,
                                      name=f"imp::{key}::{body.name}", reset_camera=False)
            actors.append(a)
        self._import_actors[key] = actors
        if self._first_view:
            self.plotter.view_isometric()
            self.plotter.reset_camera()
            self._first_view = False
        self.render()

    def remove_import(self, key: str) -> None:
        for a in self._import_actors.pop(key, []):
            self.plotter.remove_actor(a, render=False)

    def set_import_visible(self, key: str, visible: bool) -> None:
        for a in self._import_actors.get(key, []):
            a.SetVisibility(bool(visible))
        self.render()

    def set_import_opacity(self, opacity: float) -> None:
        self.import_opacity = opacity
        for actors in self._import_actors.values():
            for a in actors:
                a.GetProperty().SetOpacity(opacity)
        self.render()

    # ------------------------------------------------------------ trayectoria
    def set_path(self, points, closed: bool = False, active: int = -1) -> None:
        import pyvista as pv
        for a in self._path_actors:
            self.plotter.remove_actor(a, render=False)
        self._path_actors = []
        if points:
            pts = np.asarray(points, float)
            if len(pts) >= 2:
                line_pts = np.vstack([pts, pts[:1]]) if closed and len(pts) >= 3 else pts
                line = pv.lines_from_points(line_pts)
                self._path_actors.append(self.plotter.add_mesh(
                    line, color=PATH_COLOR, line_width=4, pickable=False,
                    render_lines_as_tubes=True, reset_camera=False))
                # flecha de sentido en el primer tramo
                d = pts[1] - pts[0]
                L = float(np.linalg.norm(d))
                if L > 1e-6:
                    arrow = pv.Arrow(start=pts[0] + d * 0.35, direction=d / L, scale=min(1.0, L * 0.3))
                    self._path_actors.append(self.plotter.add_mesh(
                        arrow, color=PATH_COLOR, pickable=False, reset_camera=False))
            cloud = pv.PolyData(pts)
            self._path_actors.append(self.plotter.add_mesh(
                cloud, color=PATH_COLOR, point_size=14, render_points_as_spheres=True,
                pickable=False, reset_camera=False))
            labels = [f"P{i}" for i in range(len(pts))]
            self._path_actors.append(self.plotter.add_point_labels(
                pts + np.array([0, 0, 0.35]), labels, font_size=12, text_color="#7a0c4a",
                shape_opacity=0.0, show_points=False, always_visible=True, pickable=False,
                reset_camera=False))
            if 0 <= active < len(pts):
                self._path_actors.append(self.plotter.add_mesh(
                    pv.PolyData(pts[active:active + 1]), color="#ffcc00", point_size=20,
                    render_points_as_spheres=True, pickable=False, reset_camera=False))
        self.render()

    # ---------------------------------------------------------------- andamio
    def set_scaffold(self, parts) -> None:
        if self._util_on:
            try:
                self.plotter.remove_scalar_bar()
            except Exception:  # noqa: BLE001
                pass
        for a in self._scaffold_actors.values():
            self.plotter.remove_actor(a, render=False)
        self._scaffold_actors = {}
        self._parts = list(parts)
        self._scaffold_meshes = parts_by_collection_polydata(self._parts)
        for coll, pd in self._scaffold_meshes.items():
            col = CATEGORY_COLORS.get(coll, (0.7, 0.7, 0.7, 1.0))[:3]
            self._scaffold_actors[coll] = self.plotter.add_mesh(
                pd, color=col, smooth_shading=False, pickable=self._scaffold_pick,
                name=f"scaf::{coll}", reset_camera=False)
        self._util_on = False
        if self._first_view and self._parts:
            self.plotter.view_isometric()
            self.plotter.reset_camera()
            self._first_view = False
        self.render()

    def set_category_visible(self, coll: str, visible: bool) -> None:
        a = self._scaffold_actors.get(coll)
        if a is not None:
            a.SetVisibility(bool(visible))
            self.render()

    def color_by_utilization(self, util_by_member: Dict[str, float]) -> None:
        """Colorea las barras estructurales por utilización (0…≥1,2) y apaga
        el resto en gris."""
        if not self._parts:
            return
        # El cálculo parte barras en tramos (sufijos _a/_b, anidados): cada
        # pieza toma la utilización máxima de sus tramos.
        index = {p.name: i for i, p in enumerate(self._parts)}
        u_part = np.full(len(self._parts), np.nan)
        for mid, u in util_by_member.items():
            name = mid[2:] if mid.startswith("M_") else mid
            while name not in index and (name.endswith("_a") or name.endswith("_b")):
                name = name[:-2]
            i = index.get(name)
            if i is not None and not (u_part[i] >= u):
                u_part[i] = u
        if self._util_on:
            try:
                self.plotter.remove_scalar_bar()
            except Exception:  # noqa: BLE001
                pass
        bar_mapper = None
        for coll, pd in self._scaffold_meshes.items():
            old = self._scaffold_actors.pop(coll, None)
            if old is not None:
                self.plotter.remove_actor(old, render=False)
            vals = u_part[pd.cell_data["part"]]
            if np.all(np.isnan(vals)):
                # Piezas no estructurales (plataformas, rodapiés…): gris tenue
                a = self.plotter.add_mesh(
                    pd, color=(0.75, 0.75, 0.75), opacity=0.35, pickable=self._scaffold_pick,
                    reset_camera=False, name=f"scaf::{coll}", scalars=None)
                a.mapper.ScalarVisibilityOff()
                self._scaffold_actors[coll] = a
                continue
            pd.cell_data["Utilización"] = np.nan_to_num(vals, nan=0.0)
            a = self.plotter.add_mesh(
                pd, scalars="Utilización", cmap=["#2b6cb0", "#38a169", "#ecc94b", "#e53e3e"],
                clim=(0.0, 1.2), pickable=self._scaffold_pick, reset_camera=False, name=f"scaf::{coll}",
                show_scalar_bar=False)
            self._scaffold_actors[coll] = a
            bar_mapper = a.mapper
        if bar_mapper is not None:
            self.plotter.add_scalar_bar("Utilización", mapper=bar_mapper, n_labels=7, fmt="%.1f",
                                        vertical=True, position_x=0.88, position_y=0.15,
                                        height=0.6, width=0.05)
        self._util_on = True
        self.render()

    def clear_utilization(self) -> None:
        if self._util_on:
            self.set_scaffold(self._parts)

    def focus_point(self, xyz, distance: float = 6.0) -> None:
        cam = self.plotter.camera
        fp = np.asarray(cam.focal_point)
        pos = np.asarray(cam.position)
        d = pos - fp
        d = d / (np.linalg.norm(d) or 1.0) * distance
        cam.focal_point = tuple(xyz)
        cam.position = tuple(np.asarray(xyz) + d)
        self.render()

    # --------------------------------------------------------------- recortes
    def set_cutouts(self, cells) -> None:
        """Cajas rojas translúcidas en las celdas (vano × planta) recortadas.
        `cells`: [([(x, y) × 4], z0, z1), …] (stats["cutout_cells"] del núcleo)."""
        import pyvista as pv
        for a in self._cut_actors:
            self.plotter.remove_actor(a, render=False)
        self._cut_actors = []
        if cells:
            pts, faces = [], []
            for quad, z0, z1 in cells:
                b = len(pts)
                pts += [(x, y, z0) for x, y in quad] + [(x, y, z1) for x, y in quad]
                faces += [4, b, b + 1, b + 2, b + 3, 4, b + 4, b + 5, b + 6, b + 7]
                for k in range(4):
                    k2 = (k + 1) % 4
                    faces += [4, b + k, b + k2, b + 4 + k2, b + 4 + k]
            mesh = pv.PolyData(np.asarray(pts, float), np.asarray(faces))
            self._cut_actors.append(self.plotter.add_mesh(
                mesh, color="#e53e3e", opacity=0.18, pickable=False, reset_camera=False,
                show_edges=False))
            self._cut_actors.append(self.plotter.add_mesh(
                mesh.extract_feature_edges(boundary_edges=False, feature_edges=True,
                                           manifold_edges=False, non_manifold_edges=False,
                                           feature_angle=30),
                color="#c53030", line_width=1.5, pickable=False, reset_camera=False))
        self.render()

    def set_marker(self, xyz=None) -> None:
        """Punto amarillo provisional (primer clic de un recorte)."""
        import pyvista as pv
        for a in self._marker_actors:
            self.plotter.remove_actor(a, render=False)
        self._marker_actors = []
        if xyz is not None:
            self._marker_actors.append(self.plotter.add_mesh(
                pv.PolyData(np.asarray([xyz], float)), color="#ffcc00", point_size=18,
                render_points_as_spheres=True, pickable=False, reset_camera=False))
        self.render()

    def set_scaffold_pickable(self, on: bool) -> None:
        self._scaffold_pick = bool(on)
        for a in self._scaffold_actors.values():
            a.SetPickable(bool(on))

    # ---------------------------------------------------------------- picking
    def set_picking(self, enabled: bool, callback: Optional[Callable] = None) -> None:
        """Con `enabled`, cada clic izquierdo sobre la geometría importada (o
        el suelo, Z = 0) llama a `callback((x, y, z))`."""
        p = self.plotter
        self._picking = enabled
        self._pick_cb = callback
        if enabled:
            p.enable_surface_point_picking(
                callback=self._on_pick, show_message=False, show_point=False,
                left_clicking=True, pickable_window=True)
        else:
            p.disable_picking()

    def _on_pick(self, point, *args):
        if point is None or self._pick_cb is None:
            return
        self._pick_cb(tuple(float(c) for c in point))
