import io
import json
import math
import struct
import zipfile
from typing import Any, Dict, List, Tuple
from xml.sax.saxutils import escape

import numpy as np

from app.schemas.cad_design import COMPONENT_TYPES

# Approximate reference densities (g/cm^3) and default PBR properties
MATERIAL_LIBRARY: Dict[str, Dict[str, Any]] = {
    "abs_plastic": {"label": "ABS Enclosure Plastic", "density_g_cm3": 1.04, "color": "#1e293b", "metalness": 0.1, "roughness": 0.55},
    "pc_abs": {"label": "PC/ABS Flame-Retardant", "density_g_cm3": 1.15, "color": "#334155", "metalness": 0.12, "roughness": 0.45},
    "pla": {"label": "PLA Prototype Filament", "density_g_cm3": 1.24, "color": "#0ea5e9", "metalness": 0.05, "roughness": 0.6},
    "pa12_cf": {"label": "PA12 Carbon-Fiber Nylon", "density_g_cm3": 1.18, "color": "#18181b", "metalness": 0.2, "roughness": 0.5},
    "aluminum_6061": {"label": "Aluminum 6061-T6", "density_g_cm3": 2.70, "color": "#94a3b8", "metalness": 0.85, "roughness": 0.28},
    "stainless_304": {"label": "Stainless Steel 304", "density_g_cm3": 8.00, "color": "#cbd5e1", "metalness": 0.92, "roughness": 0.22},
    "titanium_6al4v": {"label": "Titanium Ti-6Al-4V", "density_g_cm3": 4.43, "color": "#64748b", "metalness": 0.82, "roughness": 0.32},
    "brass_c360": {"label": "Brass C360", "density_g_cm3": 8.50, "color": "#d4af37", "metalness": 0.88, "roughness": 0.24},
    "copper": {"label": "Copper C110", "density_g_cm3": 8.96, "color": "#d97706", "metalness": 0.9, "roughness": 0.25},
    "fr4_pcb": {"label": "FR-4 PCB Substrate", "density_g_cm3": 1.85, "color": "#065f46", "metalness": 0.25, "roughness": 0.45},
    "silicone": {"label": "Silicone Elastomer", "density_g_cm3": 1.15, "color": "#475569", "metalness": 0.0, "roughness": 0.8},
    "lipo_cell": {"label": "LiPo Pouch Cell (Avg)", "density_g_cm3": 2.10, "color": "#4f46e5", "metalness": 0.35, "roughness": 0.4},
}


def _hex_to_rgba(hex_color: str) -> List[float]:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return [0.55, 0.62, 0.72, 1.0]
    try:
        return [int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0, 1.0]
    except ValueError:
        return [0.55, 0.62, 0.72, 1.0]


def _make_box_mesh(sx: float, sy: float, sz: float, cx: float = 0.0, cy: float = 0.0, cz: float = 0.0) -> Tuple[np.ndarray, np.ndarray]:
    hx, hy, hz = max(sx, 0.1) / 2.0, max(sy, 0.1) / 2.0, max(sz, 0.1) / 2.0
    verts = np.array(
        [
            [cx - hx, cy - hy, cz - hz],
            [cx + hx, cy - hy, cz - hz],
            [cx + hx, cy + hy, cz - hz],
            [cx - hx, cy + hy, cz - hz],
            [cx - hx, cy - hy, cz + hz],
            [cx + hx, cy - hy, cz + hz],
            [cx + hx, cy + hy, cz + hz],
            [cx - hx, cy + hy, cz + hz],
        ],
        dtype=np.float32,
    )
    faces = np.array(
        [
            [0, 2, 1], [0, 3, 2],  # -Z
            [4, 5, 6], [4, 6, 7],  # +Z
            [0, 1, 5], [0, 5, 4],  # -Y
            [2, 3, 7], [2, 7, 6],  # +Y
            [0, 4, 7], [0, 7, 3],  # -X
            [1, 2, 6], [1, 6, 5],  # +X
        ],
        dtype=np.int32,
    )
    return verts, faces


def _merge_meshes(parts: List[Tuple[np.ndarray, np.ndarray]]) -> Tuple[np.ndarray, np.ndarray]:
    all_v: List[np.ndarray] = []
    all_f: List[np.ndarray] = []
    offset = 0
    for v, f in parts:
        all_v.append(v)
        all_f.append(f + offset)
        offset += len(v)
    return np.vstack(all_v), np.vstack(all_f)


def _make_cylinder_mesh(
    radius: float,
    height: float,
    segments: int = 24,
    cx: float = 0.0,
    cy: float = 0.0,
    cz: float = 0.0,
) -> Tuple[np.ndarray, np.ndarray]:
    r = max(radius, 0.1)
    hy = max(height, 0.1) / 2.0
    angles = np.linspace(0, 2 * math.pi, segments, endpoint=False)
    cos_a = np.cos(angles)
    sin_a = np.sin(angles)

    verts: List[List[float]] = []
    # Bottom ring: 0..segments-1, Top ring: segments..2*segments-1
    for i in range(segments):
        verts.append([cx + r * cos_a[i], cy - hy, cz + r * sin_a[i]])
    for i in range(segments):
        verts.append([cx + r * cos_a[i], cy + hy, cz + r * sin_a[i]])
    bot_center = len(verts)
    verts.append([cx, cy - hy, cz])
    top_center = len(verts)
    verts.append([cx, cy + hy, cz])

    faces: List[List[int]] = []
    for i in range(segments):
        nxt = (i + 1) % segments
        # Side quad (outward normals)
        faces.append([i, segments + nxt, segments + i])
        faces.append([i, nxt, segments + nxt])
        # Bottom cap (-Y)
        faces.append([bot_center, i, nxt])
        # Top cap (+Y)
        faces.append([top_center, segments + nxt, segments + i])
    return np.array(verts, dtype=np.float32), np.array(faces, dtype=np.int32)


def _make_ring_mesh(
    r_outer: float,
    r_inner: float,
    height: float,
    segments: int = 24,
    cx: float = 0.0,
    cy: float = 0.0,
    cz: float = 0.0,
) -> Tuple[np.ndarray, np.ndarray]:
    ro = max(r_outer, 0.5)
    ri = max(min(r_inner, ro - 0.15), 0.1)
    hy = max(height, 0.1) / 2.0
    angles = np.linspace(0, 2 * math.pi, segments, endpoint=False)
    verts: List[List[float]] = []
    # 4 rings of `segments` vertices: outer_bot, outer_top, inner_bot, inner_top
    for r, y in [(ro, -hy), (ro, hy), (ri, -hy), (ri, hy)]:
        for a in angles:
            verts.append([cx + r * math.cos(a), cy + y, cz + r * math.sin(a)])

    ob, ot, ib, it = 0, segments, 2 * segments, 3 * segments
    faces: List[List[int]] = []
    for i in range(segments):
        n = (i + 1) % segments
        # Outer wall
        faces.append([ob + i, ot + n, ot + i])
        faces.append([ob + i, ob + n, ot + n])
        # Inner wall (facing inward)
        faces.append([ib + i, it + i, it + n])
        faces.append([ib + i, it + n, ib + n])
        # Top annulus
        faces.append([ot + i, ot + n, it + n])
        faces.append([ot + i, it + n, it + i])
        # Bottom annulus
        faces.append([ob + i, ib + n, ob + n])
        faces.append([ob + i, ib + i, ib + n])
    return np.array(verts, dtype=np.float32), np.array(faces, dtype=np.int32)


def _make_gear_mesh(diameter: float, thickness: float, teeth: int, bore_diameter: float) -> Tuple[np.ndarray, np.ndarray]:
    z = max(6, min(int(teeth), 72))
    r_pitch = max(diameter, 4.0) / 2.0
    tooth_h = min(r_pitch * 0.22, 3.0)
    r_root = max(r_pitch - tooth_h * 0.5, 1.0)
    r_tip = r_pitch + tooth_h * 0.5
    ri = max(min(bore_diameter / 2.0, r_root - 0.5), 0.4)
    hy = max(thickness, 0.5) / 2.0

    pts_per_tooth = 4
    total_pts = z * pts_per_tooth
    outer_pts: List[Tuple[float, float]] = []
    inner_pts: List[Tuple[float, float]] = []
    for i in range(total_pts):
        ang = (2.0 * math.pi * i) / total_pts
        phase = i % pts_per_tooth
        rad = r_tip if phase in (1, 2) else r_root
        outer_pts.append((rad * math.cos(ang), rad * math.sin(ang)))
        inner_pts.append((ri * math.cos(ang), ri * math.sin(ang)))

    verts: List[List[float]] = []
    for x, zc in outer_pts:
        verts.append([x, -hy, zc])
    for x, zc in outer_pts:
        verts.append([x, hy, zc])
    for x, zc in inner_pts:
        verts.append([x, -hy, zc])
    for x, zc in inner_pts:
        verts.append([x, hy, zc])

    ob, ot, ib, it = 0, total_pts, 2 * total_pts, 3 * total_pts
    faces: List[List[int]] = []
    for i in range(total_pts):
        n = (i + 1) % total_pts
        faces.append([ob + i, ot + n, ot + i])
        faces.append([ob + i, ob + n, ot + n])
        faces.append([ib + i, it + i, it + n])
        faces.append([ib + i, it + n, ib + n])
        faces.append([ot + i, ot + n, it + n])
        faces.append([ot + i, it + n, it + i])
        faces.append([ob + i, ib + n, ob + n])
        faces.append([ob + i, ib + i, ib + n])
    return np.array(verts, dtype=np.float32), np.array(faces, dtype=np.int32)


def _make_sphere_mesh(radius: float, segs: int = 18, rings: int = 12) -> Tuple[np.ndarray, np.ndarray]:
    r = max(radius, 0.2)
    verts: List[List[float]] = []
    for j in range(rings + 1):
        phi = math.pi * j / rings
        for i in range(segs):
            theta = 2.0 * math.pi * i / segs
            verts.append(
                [
                    r * math.sin(phi) * math.cos(theta),
                    r * math.cos(phi),
                    r * math.sin(phi) * math.sin(theta),
                ]
            )
    faces: List[List[int]] = []
    for j in range(rings):
        for i in range(segs):
            n = (i + 1) % segs
            a = j * segs + i
            b = j * segs + n
            c = (j + 1) * segs + i
            d = (j + 1) * segs + n
            if j != 0:
                faces.append([a, d, b])
            if j != rings - 1:
                faces.append([a, c, d])
    return np.array(verts, dtype=np.float32), np.array(faces, dtype=np.int32)


def build_part_local_mesh(part: Dict[str, Any]) -> Tuple[np.ndarray, np.ndarray]:
    """Generate a closed, outward-oriented triangle mesh in mm for any parametric component."""
    ctype = str(part.get("component_type") or "box").lower()
    p = part.get("params") or {}
    length = float(p.get("length", 60.0))
    width = float(p.get("width", 40.0))
    height = float(p.get("height", 20.0))
    thickness = float(p.get("thickness", 3.0))
    diameter = float(p.get("diameter", 20.0))
    wall = max(0.6, min(float(p.get("wall_thickness", 2.2)), min(length, width, height) * 0.35))
    bore = float(p.get("bore_diameter", diameter * 0.45))

    if ctype == "enclosure":
        parts = [
            _make_box_mesh(length, wall, width, 0.0, -height / 2 + wall / 2, 0.0),  # floor
            _make_box_mesh(length, height - wall, wall, 0.0, wall / 2, -width / 2 + wall / 2),
            _make_box_mesh(length, height - wall, wall, 0.0, wall / 2, width / 2 - wall / 2),
            _make_box_mesh(wall, height - wall, max(width - 2 * wall, 1.0), -length / 2 + wall / 2, wall / 2, 0.0),
            _make_box_mesh(wall, height - wall, max(width - 2 * wall, 1.0), length / 2 - wall / 2, wall / 2, 0.0),
        ]
        # Corner mounting standoffs if mounting_points > 0
        if p.get("mounting_points", 4):
            dx = max(length / 2 - wall - 3.5, 2.0)
            dz = max(width / 2 - wall - 3.5, 2.0)
            boss_h = max(height * 0.45, 3.0)
            for sx in (-dx, dx):
                for sz in (-dz, dz):
                    parts.append(_make_ring_mesh(2.6, 1.1, boss_h, 14, sx, -height / 2 + wall + boss_h / 2, sz))
        return _merge_meshes(parts)

    if ctype in ("screw", "bolt"):
        head_r = max(diameter / 2.0, 2.0)
        head_h = max(thickness, head_r * 0.7)
        shank_r = max(head_r * 0.55, 1.0)
        shank_h = max(length, 6.0)
        segs = 6 if ctype == "bolt" else 18
        return _merge_meshes(
            [
                _make_cylinder_mesh(head_r, head_h, segs, 0.0, shank_h / 2 + head_h / 2, 0.0),
                _make_cylinder_mesh(shank_r, shank_h, 18, 0.0, 0.0, 0.0),
            ]
        )

    if ctype == "nut":
        return _make_ring_mesh(max(diameter / 2.0, 2.5), max(bore / 2.0, 1.0), max(thickness, 2.0), 6)

    if ctype == "bearing":
        ro = max(diameter / 2.0, 6.0)
        ri = max(min(bore / 2.0, ro * 0.5), 1.5)
        h = max(thickness, 4.0)
        return _merge_meshes(
            [
                _make_ring_mesh(ro, ro * 0.78, h, 24),
                _make_ring_mesh(ri * 1.45, ri, h, 24),
            ]
        )

    if ctype == "gear":
        return _make_gear_mesh(diameter, thickness, int(p.get("teeth", 18)), bore)

    if ctype == "shaft":
        r = max(diameter / 2.0, 1.5)
        return _merge_meshes(
            [
                _make_cylinder_mesh(r, max(length, 10.0), 24, 0.0, 0.0, 0.0),
                _make_cylinder_mesh(r * 1.35, max(thickness, 3.0), 24, 0.0, -length * 0.25, 0.0),
            ]
        )

    if ctype == "bracket":
        return _merge_meshes(
            [
                _make_box_mesh(length, thickness, width, 0.0, -height / 2 + thickness / 2, 0.0),
                _make_box_mesh(thickness, height, width, -length / 2 + thickness / 2, 0.0, 0.0),
            ]
        )

    if ctype == "hinge":
        leaf_w = max(length * 0.45, 6.0)
        return _merge_meshes(
            [
                _make_box_mesh(leaf_w, thickness, width, -leaf_w / 2 - diameter * 0.4, 0.0, 0.0),
                _make_box_mesh(leaf_w, thickness, width, leaf_w / 2 + diameter * 0.4, 0.0, 0.0),
                _make_cylinder_mesh(max(diameter * 0.35, 2.0), width, 16, 0.0, 0.0, 0.0),
            ]
        )

    if ctype in ("mounting_plate", "pcb_board"):
        return _make_box_mesh(length, thickness, width)

    if ctype == "button":
        r = max(diameter / 2.0, 3.0)
        return _merge_meshes(
            [
                _make_cylinder_mesh(r * 1.3, max(thickness * 0.5, 1.2), 20, 0.0, -height * 0.25, 0.0),
                _make_cylinder_mesh(r, max(height, 3.0), 20, 0.0, height * 0.15, 0.0),
            ]
        )

    if ctype == "connector":
        return _merge_meshes(
            [
                _make_box_mesh(length, height, width, 0.0, 0.0, 0.0),
                _make_box_mesh(length * 0.7, height * 0.3, width * 0.4, 0.0, 0.0, width * 0.35),
            ]
        )

    if ctype == "ventilation":
        slots = max(3, min(int(p.get("vent_slots", 5)), 12))
        slat_w = max(length / (slots * 2), 1.2)
        parts = [
            _make_box_mesh(length, thickness, 2.0, 0.0, 0.0, -width / 2 + 1.0),
            _make_box_mesh(length, thickness, 2.0, 0.0, 0.0, width / 2 - 1.0),
        ]
        for i in range(slots):
            x = -length / 2 + (i + 0.5) * (length / slots)
            parts.append(_make_box_mesh(slat_w, thickness, max(width - 4.0, 2.0), x, 0.0, 0.0))
        return _merge_meshes(parts)

    if ctype == "battery_compartment":
        return _merge_meshes(
            [
                _make_box_mesh(length, wall, width, 0.0, -height / 2 + wall / 2, 0.0),
                _make_box_mesh(length, height, wall, 0.0, 0.0, -width / 2 + wall / 2),
                _make_box_mesh(length, height, wall, 0.0, 0.0, width / 2 - wall / 2),
            ]
        )

    if ctype == "sensor_mount":
        ro = max(diameter / 2.0, 6.0)
        return _merge_meshes(
            [
                _make_ring_mesh(ro, max(bore / 2.0, ro * 0.55), max(height, 5.0), 24),
                _make_box_mesh(max(length, ro * 2.6), max(thickness, 2.0), max(width, ro * 1.4), 0.0, -height / 2, 0.0),
            ]
        )

    if ctype == "cylinder":
        return _make_cylinder_mesh(max(diameter / 2.0, 2.0), max(height, 4.0), 24)

    if ctype == "sphere":
        return _make_sphere_mesh(max(diameter / 2.0, 3.0))

    return _make_box_mesh(length, height, width)


def _euler_xyz_matrix(rx_deg: float, ry_deg: float, rz_deg: float) -> np.ndarray:
    rx, ry, rz = math.radians(rx_deg), math.radians(ry_deg), math.radians(rz_deg)
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    mx = np.array([[1, 0, 0, 0], [0, cx, -sx, 0], [0, sx, cx, 0], [0, 0, 0, 1]], dtype=np.float64)
    my = np.array([[cy, 0, sy, 0], [0, 1, 0, 0], [-sy, 0, cy, 0], [0, 0, 0, 1]], dtype=np.float64)
    mz = np.array([[cz, -sz, 0, 0], [sz, cz, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], dtype=np.float64)
    return mz @ my @ mx


def _local_transform_matrix(part: Dict[str, Any], explode_factor: float = 0.0) -> np.ndarray:
    tf = part.get("transform") or {}
    pos = tf.get("position") or [0.0, 0.0, 0.0]
    rot = tf.get("rotation") or [0.0, 0.0, 0.0]
    scl = tf.get("scale") or [1.0, 1.0, 1.0]

    px, py, pz = float(pos[0]), float(pos[1]), float(pos[2])
    rx, ry, rz = float(rot[0]), float(rot[1]), float(rot[2])

    # Apply joint kinematics (revolute or slider)
    joint = part.get("joint") or {}
    jtype = str(joint.get("type") or "fixed").lower()
    jval = float(joint.get("current_value", 0.0))
    jaxis = str(joint.get("axis") or "y").lower()
    if jtype == "revolute":
        if jaxis == "x":
            rx += jval
        elif jaxis == "z":
            rz += jval
        else:
            ry += jval
    elif jtype == "slider":
        if jaxis == "x":
            px += jval
        elif jaxis == "z":
            pz += jval
        else:
            py += jval

    if explode_factor > 0.0 and part.get("parent_id"):
        py += explode_factor * 24.0
        px += explode_factor * (px * 0.25)
        pz += explode_factor * (pz * 0.25)

    t_mat = np.eye(4, dtype=np.float64)
    t_mat[0, 3], t_mat[1, 3], t_mat[2, 3] = px, py, pz
    r_mat = _euler_xyz_matrix(rx, ry, rz)
    s_mat = np.diag([max(float(scl[0]), 0.01), max(float(scl[1]), 0.01), max(float(scl[2]), 0.01), 1.0])
    return t_mat @ r_mat @ s_mat


def resolve_world_matrices(parts: List[Dict[str, Any]], explode_factor: float = 0.0) -> Dict[str, np.ndarray]:
    by_id = {str(p["id"]): p for p in parts if p.get("id")}
    cache: Dict[str, np.ndarray] = {}

    def _get(pid: str, visiting: set[str]) -> np.ndarray:
        if pid in cache:
            return cache[pid]
        part = by_id[pid]
        local = _local_transform_matrix(part, explode_factor=explode_factor)
        parent_id = part.get("parent_id")
        if parent_id and str(parent_id) in by_id and str(parent_id) not in visiting:
            parent_mat = _get(str(parent_id), visiting | {pid})
            world = parent_mat @ local
        else:
            world = local
        cache[pid] = world
        return world

    for pid in by_id:
        _get(pid, set())
    return cache


def _mesh_volume_and_area(verts: np.ndarray, faces: np.ndarray) -> Tuple[float, float]:
    v0 = verts[faces[:, 0]].astype(np.float64)
    v1 = verts[faces[:, 1]].astype(np.float64)
    v2 = verts[faces[:, 2]].astype(np.float64)
    cross = np.cross(v1 - v0, v2 - v0)
    area = 0.5 * float(np.sum(np.linalg.norm(cross, axis=1)))
    signed_vol = float(np.sum(np.einsum("ij,ij->i", v0, np.cross(v1, v2)))) / 6.0
    return abs(signed_vol), area


def analyze_scene(scene_json: Dict[str, Any]) -> Dict[str, Any]:
    """Compute approximate physical & dimensional metrics plus pairwise clearance checks."""
    parts = [p for p in (scene_json.get("parts") or []) if isinstance(p, dict)]
    if not parts:
        return {
            "part_count": 0,
            "visible_part_count": 0,
            "bounding_box_mm": {"min": [0, 0, 0], "max": [0, 0, 0], "dimensions": [0, 0, 0]},
            "approximate_volume_mm3": 0.0,
            "approximate_surface_area_mm2": 0.0,
            "approximate_mass_g": 0.0,
            "center_of_mass_mm": [0.0, 0.0, 0.0],
            "clearance_checks": [],
            "is_approximate_estimate": True,
            "manufacturing_validated": False,
            "engineering_note": "No parts in scene. Add parts to compute approximate geometry & mass.",
        }

    world_mats = resolve_world_matrices(parts, explode_factor=0.0)
    total_vol = 0.0
    total_area = 0.0
    total_mass = 0.0
    weighted_com = np.zeros(3, dtype=np.float64)
    all_mins: List[np.ndarray] = []
    all_maxs: List[np.ndarray] = []
    part_aabbs: List[Tuple[str, str, Optional[str], float, np.ndarray, np.ndarray]] = []
    visible_count = 0

    for part in parts:
        pid = str(part.get("id") or "")
        if part.get("visible", True):
            visible_count += 1
        lv, lf = build_part_local_mesh(part)
        mat = world_mats.get(pid, np.eye(4))
        ones = np.ones((len(lv), 1), dtype=np.float64)
        wv = (mat @ np.hstack([lv.astype(np.float64), ones]).T).T[:, :3]

        vol, area = _mesh_volume_and_area(wv, lf)
        mat_id = str(part.get("material_id") or "abs_plastic")
        density = float(MATERIAL_LIBRARY.get(mat_id, MATERIAL_LIBRARY["abs_plastic"])["density_g_cm3"])
        mass_g = (vol / 1000.0) * density  # 1000 mm^3 = 1 cm^3
        centroid = wv.mean(axis=0)

        total_vol += vol
        total_area += area
        total_mass += mass_g
        weighted_com += centroid * max(mass_g, 1e-6)

        bmin = wv.min(axis=0)
        bmax = wv.max(axis=0)
        all_mins.append(bmin)
        all_maxs.append(bmax)
        tol = float(part.get("tolerance_mm", 0.2))
        part_aabbs.append((pid, str(part.get("name") or pid), part.get("parent_id"), tol, bmin, bmax))

    g_min = np.min(np.vstack(all_mins), axis=0)
    g_max = np.max(np.vstack(all_maxs), axis=0)
    dims = g_max - g_min
    com = (weighted_com / total_mass) if total_mass > 1e-6 else ((g_min + g_max) / 2.0)

    # Pairwise AABB clearance / interference checks between sibling/unrelated parts
    clearances: List[Dict[str, Any]] = []
    for i in range(len(part_aabbs)):
        id_a, name_a, par_a, tol_a, min_a, max_a = part_aabbs[i]
        for j in range(i + 1, len(part_aabbs)):
            id_b, name_b, par_b, tol_b, min_b, max_b = part_aabbs[j]
            if par_a == id_b or par_b == id_a:
                continue
            gap_vec = np.maximum(0.0, np.maximum(min_a - max_b, min_b - max_a))
            dist = float(np.linalg.norm(gap_vec))
            overlaps = bool(np.all(max_a > min_b) and np.all(max_b > min_a))
            if overlaps:
                penetration = float(np.min(np.minimum(max_a, max_b) - np.maximum(min_a, min_b)))
                clearances.append(
                    {
                        "part_a": name_a,
                        "part_b": name_b,
                        "status": "interference",
                        "clearance_mm": round(-penetration, 3),
                        "note": "Bounding boxes overlap; verify mechanical fit/fastener clearance.",
                    }
                )
            elif dist < max(tol_a, tol_b):
                clearances.append(
                    {
                        "part_a": name_a,
                        "part_b": name_b,
                        "status": "tight_clearance",
                        "clearance_mm": round(dist, 3),
                        "note": f"Gap below specified tolerance ({max(tol_a, tol_b):.2f} mm).",
                    }
                )

    return {
        "part_count": len(parts),
        "visible_part_count": visible_count,
        "bounding_box_mm": {
            "min": [round(float(x), 3) for x in g_min],
            "max": [round(float(x), 3) for x in g_max],
            "dimensions": [round(float(x), 3) for x in dims],
        },
        "approximate_volume_mm3": round(total_vol, 2),
        "approximate_surface_area_mm2": round(total_area, 2),
        "approximate_mass_g": round(total_mass, 2),
        "center_of_mass_mm": [round(float(x), 3) for x in com],
        "clearance_checks": clearances[:20],
        "is_approximate_estimate": True,
        "manufacturing_validated": False,
        "engineering_note": (
            "Approximate triangle-mesh calculations using nominal material densities. "
            "Requires CAD B-Rep validation and tolerance stack-up sign-off before tooling."
        ),
    }


def _transformed_part_meshes(
    scene_json: Dict[str, Any],
    explode_factor: float = 0.0,
) -> List[Tuple[Dict[str, Any], np.ndarray, np.ndarray]]:
    parts = [p for p in (scene_json.get("parts") or []) if isinstance(p, dict) and p.get("visible", True)]
    world_mats = resolve_world_matrices(parts, explode_factor=explode_factor)
    out: List[Tuple[Dict[str, Any], np.ndarray, np.ndarray]] = []
    for part in parts:
        pid = str(part.get("id") or "")
        lv, lf = build_part_local_mesh(part)
        mat = world_mats.get(pid, np.eye(4))
        ones = np.ones((len(lv), 1), dtype=np.float64)
        wv = (mat @ np.hstack([lv.astype(np.float64), ones]).T).T[:, :3].astype(np.float32)
        out.append((part, wv, lf))
    return out


def export_stl_binary(scene_json: Dict[str, Any], explode_factor: float = 0.0) -> bytes:
    meshes = _transformed_part_meshes(scene_json, explode_factor=explode_factor)
    total_tris = sum(len(f) for _, _, f in meshes)
    buf = io.BytesIO()
    header = b"BARBARIK AI STEP4 CAD Binary STL (units: mm)".ljust(80, b"\0")[:80]
    buf.write(header)
    buf.write(struct.pack("<I", total_tris))
    for _, v, f in meshes:
        for tri in f:
            p0, p1, p2 = v[tri[0]], v[tri[1]], v[tri[2]]
            n = np.cross(p1 - p0, p2 - p0)
            norm = float(np.linalg.norm(n))
            if norm > 1e-9:
                n = n / norm
            else:
                n = np.array([0.0, 1.0, 0.0], dtype=np.float32)
            buf.write(struct.pack("<12fH", *n, *p0, *p1, *p2, 0))
    return buf.getvalue()


def export_obj(scene_json: Dict[str, Any], explode_factor: float = 0.0) -> bytes:
    meshes = _transformed_part_meshes(scene_json, explode_factor=explode_factor)
    lines = ["# BARBARIK AI Wavefront OBJ Export (units: mm)"]
    v_offset = 1
    vn_offset = 1
    for part, v, f in meshes:
        gname = str(part.get("name") or part.get("id") or "part").replace(" ", "_")
        lines.append(f"g {gname}")
        for vx, vy, vz in v:
            lines.append(f"v {vx:.4f} {vy:.4f} {vz:.4f}")
        for tri in f:
            p0, p1, p2 = v[tri[0]], v[tri[1]], v[tri[2]]
            n = np.cross(p1 - p0, p2 - p0)
            nl = float(np.linalg.norm(n))
            n = (n / nl) if nl > 1e-9 else np.array([0.0, 1.0, 0.0], dtype=np.float32)
            lines.append(f"vn {n[0]:.4f} {n[1]:.4f} {n[2]:.4f}")
        for idx, tri in enumerate(f):
            a, b, c = int(tri[0]) + v_offset, int(tri[1]) + v_offset, int(tri[2]) + v_offset
            ni = idx + vn_offset
            lines.append(f"f {a}//{ni} {b}//{ni} {c}//{ni}")
        v_offset += len(v)
        vn_offset += len(f)
    return ("\n".join(lines) + "\n").encode("utf-8")


def export_glb(scene_json: Dict[str, Any], explode_factor: float = 0.0) -> bytes:
    """Export genuine glTF 2.0 binary (.glb) preserving PBR materials & assembly node names."""
    parts = [p for p in (scene_json.get("parts") or []) if isinstance(p, dict) and p.get("visible", True)]
    world_mats = resolve_world_matrices(parts, explode_factor=explode_factor)

    bin_chunks: List[bytes] = []
    buffer_views: List[Dict[str, Any]] = []
    accessors: List[Dict[str, Any]] = []
    materials: List[Dict[str, Any]] = []
    meshes: List[Dict[str, Any]] = []
    nodes: List[Dict[str, Any]] = []
    byte_offset = 0

    for idx, part in enumerate(parts):
        pid = str(part.get("id") or f"part_{idx}")
        lv, lf = build_part_local_mesh(part)
        # Apply world transform for direct clean viewing while preserving node metadata
        mat = world_mats.get(pid, np.eye(4))
        ones = np.ones((len(lv), 1), dtype=np.float64)
        wv = ((mat @ np.hstack([lv.astype(np.float64), ones]).T).T[:, :3] / 1000.0).astype(np.float32)  # glTF standard meters
        idx_u32 = lf.astype(np.uint32).ravel()
        v_bytes = wv.tobytes()
        i_bytes = idx_u32.tobytes()

        # Vertex buffer view
        v_bv = len(buffer_views)
        buffer_views.append({"buffer": 0, "byteOffset": byte_offset, "byteLength": len(v_bytes), "target": 34962})
        bin_chunks.append(v_bytes)
        byte_offset += len(v_bytes)

        # Index buffer view
        i_bv = len(buffer_views)
        buffer_views.append({"buffer": 0, "byteOffset": byte_offset, "byteLength": len(i_bytes), "target": 34963})
        bin_chunks.append(i_bytes)
        byte_offset += len(i_bytes)

        vmin = [float(x) for x in wv.min(axis=0)]
        vmax = [float(x) for x in wv.max(axis=0)]
        v_acc = len(accessors)
        accessors.append(
            {"bufferView": v_bv, "componentType": 5126, "count": len(wv), "type": "VEC3", "min": vmin, "max": vmax}
        )
        i_acc = len(accessors)
        accessors.append(
            {"bufferView": i_bv, "componentType": 5125, "count": len(idx_u32), "type": "SCALAR"}
        )

        mat_id = str(part.get("material_id") or "abs_plastic")
        mat_def = MATERIAL_LIBRARY.get(mat_id, MATERIAL_LIBRARY["abs_plastic"])
        color_hex = str(part.get("color") or mat_def["color"])
        materials.append(
            {
                "name": mat_id,
                "pbrMetallicRoughness": {
                    "baseColorFactor": _hex_to_rgba(color_hex),
                    "metallicFactor": float(part.get("metalness", mat_def["metalness"])),
                    "roughnessFactor": float(part.get("roughness", mat_def["roughness"])),
                },
            }
        )
        meshes.append(
            {
                "name": str(part.get("name") or pid),
                "primitives": [{"attributes": {"POSITION": v_acc}, "indices": i_acc, "material": idx}],
            }
        )
        nodes.append({"name": str(part.get("name") or pid), "mesh": idx})

    bin_blob = b"".join(bin_chunks)
    while len(bin_blob) % 4 != 0:
        bin_blob += b"\0"

    gltf = {
        "asset": {"version": "2.0", "generator": "BARBARIK AI Step4 CAD Studio"},
        "scene": 0,
        "scenes": [{"nodes": list(range(len(nodes)))}],
        "nodes": nodes,
        "meshes": meshes,
        "materials": materials,
        "accessors": accessors,
        "bufferViews": buffer_views,
        "buffers": [{"byteLength": len(bin_blob)}],
    }
    json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(json_bytes) % 4 != 0:
        json_bytes += b" "

    total_length = 12 + 8 + len(json_bytes) + 8 + len(bin_blob)
    out = io.BytesIO()
    out.write(struct.pack("<III", 0x46546C67, 2, total_length))  # glTF v2 magic
    out.write(struct.pack("<II", len(json_bytes), 0x4E4F534A))  # JSON chunk
    out.write(json_bytes)
    out.write(struct.pack("<II", len(bin_blob), 0x004E4942))  # BIN chunk
    out.write(bin_blob)
    return out.getvalue()


def export_3mf(scene_json: Dict[str, Any], explode_factor: float = 0.0) -> bytes:
    """Export genuine OPC-compliant .3mf archive with millimeter mesh objects."""
    meshes = _transformed_part_meshes(scene_json, explode_factor=explode_factor)
    obj_xml_parts: List[str] = []
    build_items: List[str] = []

    for idx, (part, v, f) in enumerate(meshes, start=1):
        pname = escape(str(part.get("name") or f"Part {idx}"))
        verts_xml = "\n".join(
            f'          <vertex x="{vx:.4f}" y="{vy:.4f}" z="{vz:.4f}" />' for vx, vy, vz in v
        )
        tris_xml = "\n".join(
            f'          <triangle v1="{int(t[0])}" v2="{int(t[1])}" v3="{int(t[2])}" />' for t in f
        )
        obj_xml_parts.append(
            f'    <object id="{idx}" name="{pname}" type="model">\n'
            f'      <mesh>\n'
            f'        <vertices>\n{verts_xml}\n        </vertices>\n'
            f'        <triangles>\n{tris_xml}\n        </triangles>\n'
            f'      </mesh>\n'
            f'    </object>'
        )
        build_items.append(f'    <item objectid="{idx}" />')

    model_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">\n'
        '  <resources>\n'
        + "\n".join(obj_xml_parts)
        + "\n  </resources>\n"
        '  <build>\n'
        + "\n".join(build_items)
        + "\n  </build>\n"
        '</model>\n'
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
        '  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml" />\n'
        '  <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml" />\n'
        '</Types>\n'
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
        '  <Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2015/02/3dmodel" />\n'
        '</Relationships>\n'
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("3D/3dmodel.model", model_xml)
    return buf.getvalue()


def export_openscad(scene_json: Dict[str, Any], name: str) -> str:
    """Generate genuine editable parametric OpenSCAD (.scad) source script."""
    parts = [p for p in (scene_json.get("parts") or []) if isinstance(p, dict)]
    lines = [
        f"// BARBARIK AI — Parametric OpenSCAD Export: {name}",
        "// Units: millimeters",
        "$fn = 48;",
        "",
    ]
    for idx, part in enumerate(parts, start=1):
        p = part.get("params") or {}
        tf = part.get("transform") or {}
        pos = tf.get("position") or [0, 0, 0]
        rot = tf.get("rotation") or [0, 0, 0]
        l = float(p.get("length", 60))
        w = float(p.get("width", 40))
        h = float(p.get("height", 20))
        wall = float(p.get("wall_thickness", 2.2))
        d = float(p.get("diameter", 20))
        ctype = str(part.get("component_type") or "box")
        safe = f"part_{idx}_" + "".join(ch if ch.isalnum() else "_" for ch in str(part.get("name") or ctype))
        lines.append(f"// Component {idx}: {part.get('name')} ({ctype})")
        lines.append(f"{safe}_pos = [{pos[0]}, {pos[2]}, {pos[1]}];")
        lines.append(f"{safe}_rot = [{rot[0]}, {rot[2]}, {rot[1]}];")
        lines.append(f"translate({safe}_pos) rotate({safe}_rot) {{")
        if ctype == "enclosure":
            lines.append(f"  difference() {{")
            lines.append(f"    cube([{l}, {w}, {h}], center=true);")
            lines.append(f"    translate([0, 0, {wall}]) cube([{max(l-2*wall,1)}, {max(w-2*wall,1)}, {h}], center=true);")
            lines.append("  }")
        elif ctype in ("cylinder", "shaft", "screw", "bolt"):
            lines.append(f"  cylinder(h={h if ctype=='cylinder' else l}, r={d/2}, center=true);")
        elif ctype in ("nut", "bearing", "gear"):
            bore = float(p.get("bore_diameter", d * 0.4))
            lines.append(f"  difference() {{ cylinder(h={float(p.get('thickness', 4))}, r={d/2}, center=true); cylinder(h={float(p.get('thickness', 4))+1}, r={bore/2}, center=true); }}")
        elif ctype == "sphere":
            lines.append(f"  sphere(r={d/2});")
        else:
            lines.append(f"  cube([{l}, {w}, {h}], center=true);")
        lines.append("}")
        lines.append("")
    return "\n".join(lines)


def export_freecad_macro(scene_json: Dict[str, Any], name: str) -> str:
    """Generate genuine FreeCAD Python macro (.FCMacro) building solid Part objects."""
    parts = [p for p in (scene_json.get("parts") or []) if isinstance(p, dict)]
    lines = [
        f"# BARBARIK AI — FreeCAD Parametric Macro: {name}",
        "import FreeCAD as App",
        "import Part",
        "",
        f"doc = App.newDocument({json.dumps(name[:40])})",
    ]
    for idx, part in enumerate(parts, start=1):
        p = part.get("params") or {}
        tf = part.get("transform") or {}
        pos = tf.get("position") or [0, 0, 0]
        l = max(float(p.get("length", 60)), 0.5)
        w = max(float(p.get("width", 40)), 0.5)
        h = max(float(p.get("height", 20)), 0.5)
        d = max(float(p.get("diameter", 20)), 0.5)
        ctype = str(part.get("component_type") or "box")
        var = f"obj_{idx}"
        lines.append(f"{var} = doc.addObject('Part::Feature', {json.dumps(str(part.get('name') or f'Part_{idx}'))})")
        if ctype in ("cylinder", "shaft", "screw", "bolt", "nut", "bearing", "gear"):
            lines.append(f"{var}.Shape = Part.makeCylinder({d/2}, {h})")
        elif ctype == "sphere":
            lines.append(f"{var}.Shape = Part.makeSphere({d/2})")
        else:
            lines.append(f"{var}.Shape = Part.makeBox({l}, {w}, {h})")
        lines.append(f"{var}.Placement.Base = App.Vector({pos[0]}, {pos[2]}, {pos[1]})")
    lines.append("doc.recompute()")
    return "\n".join(lines) + "\n"
