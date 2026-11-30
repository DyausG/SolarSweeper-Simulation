"""Export watertight 3D CAD meshes (STL/OBJ) and physics scenes (URDF, MJCF, Webots)
from the authoritative HW-V1-A / EC01 baseline geometry and parameters.
"""
from __future__ import annotations

import json
import math
import struct
from pathlib import Path
from typing import Iterable

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
BASELINE_DIR = REPO_ROOT / "design-baseline" / "hardware-v1"
OUT_DIR = Path(__file__).resolve().parent
MESH_DIR = OUT_DIR / "meshes"
WEBOTS_DIR = OUT_DIR / "webots"
MM_TO_M = 0.001


def _make_box_mesh(lo_mm: Iterable[float], hi_mm: Iterable[float], scale: float = MM_TO_M) -> tuple[np.ndarray, np.ndarray]:
    """Create a watertight axis-aligned box mesh with outward counter-clockwise triangles."""
    x0, y0, z0 = (float(v) * scale for v in lo_mm)
    x1, y1, z1 = (float(v) * scale for v in hi_mm)
    verts = np.array(
        [
            [x0, y0, z0],  # 0
            [x1, y0, z0],  # 1
            [x1, y1, z0],  # 2
            [x0, y1, z0],  # 3
            [x0, y0, z1],  # 4
            [x1, y0, z1],  # 5
            [x1, y1, z1],  # 6
            [x0, y1, z1],  # 7
        ],
        dtype=np.float64,
    )
    faces = np.array(
        [
            [0, 3, 2], [0, 2, 1],  # -Z bottom
            [4, 5, 6], [4, 6, 7],  # +Z top
            [0, 1, 5], [0, 5, 4],  # -Y front
            [2, 3, 7], [2, 7, 6],  # +Y back
            [0, 4, 7], [0, 7, 3],  # -X left
            [1, 2, 6], [1, 6, 5],  # +X right
        ],
        dtype=np.int32,
    )
    return verts, faces


def _make_cylinder_y_mesh(
    cx_mm: float,
    cz_mm: float,
    r_mm: float,
    y0_mm: float,
    y1_mm: float,
    segments: int = 28,
    scale: float = MM_TO_M,
) -> tuple[np.ndarray, np.ndarray]:
    """Create a closed watertight cylinder along the Y axis."""
    cx, cz, r = cx_mm * scale, cz_mm * scale, r_mm * scale
    ya, yb = sorted((y0_mm * scale, y1_mm * scale))
    angles = np.linspace(0.0, 2.0 * math.pi, segments, endpoint=False)
    cos_a = np.cos(angles)
    sin_a = np.sin(angles)

    # Ring 0 at ya (0..segments-1), Ring 1 at yb (segments..2*segments-1), center0, center1
    ring0 = np.column_stack([cx + r * cos_a, np.full(segments, ya), cz + r * sin_a])
    ring1 = np.column_stack([cx + r * cos_a, np.full(segments, yb), cz + r * sin_a])
    c0 = np.array([[cx, ya, cz]], dtype=np.float64)
    c1 = np.array([[cx, yb, cz]], dtype=np.float64)
    verts = np.vstack([ring0, ring1, c0, c1])
    idx_c0 = 2 * segments
    idx_c1 = 2 * segments + 1

    faces = []
    for i in range(segments):
        nxt = (i + 1) % segments
        # Side quad -> 2 outward triangles (around Y, +X cross +Z = -Y, so ring0[i]->ring0[nxt]->ring1[nxt] points outward)
        # Check normal: at theta=0 (x=cx+r, z=cz), tangent d/dtheta = (0, 0, +1), along +Y = (0, 1, 0).
        # d/dtheta x (+Y) = (0,0,1) x (0,1,0) = (-1,0,0) inward; (+Y) x d/dtheta = (+1,0,0) outward.
        faces.append([i, segments + i, segments + nxt])
        faces.append([i, segments + nxt, nxt])
        # Bottom cap at ya (-Y normal): looking from -Y, clockwise becomes CCW -> c0, i, nxt
        faces.append([idx_c0, i, nxt])
        # Top cap at yb (+Y normal): c1, segments+nxt, segments+i
        faces.append([idx_c1, segments + nxt, segments + i])
    return verts, np.array(faces, dtype=np.int32)


def _make_cylinder_z_mesh(
    cx_mm: float,
    cy_mm: float,
    r_mm: float,
    z0_mm: float,
    z1_mm: float,
    segments: int = 20,
    scale: float = MM_TO_M,
) -> tuple[np.ndarray, np.ndarray]:
    """Create a closed watertight cylinder along the Z axis."""
    cx, cy, r = cx_mm * scale, cy_mm * scale, r_mm * scale
    za, zb = sorted((z0_mm * scale, z1_mm * scale))
    angles = np.linspace(0.0, 2.0 * math.pi, segments, endpoint=False)
    cos_a = np.cos(angles)
    sin_a = np.sin(angles)

    ring0 = np.column_stack([cx + r * cos_a, cy + r * sin_a, np.full(segments, za)])
    ring1 = np.column_stack([cx + r * cos_a, cy + r * sin_a, np.full(segments, zb)])
    c0 = np.array([[cx, cy, za]], dtype=np.float64)
    c1 = np.array([[cx, cy, zb]], dtype=np.float64)
    verts = np.vstack([ring0, ring1, c0, c1])
    idx_c0 = 2 * segments
    idx_c1 = 2 * segments + 1

    faces = []
    for i in range(segments):
        nxt = (i + 1) % segments
        faces.append([i, nxt, segments + nxt])
        faces.append([i, segments + nxt, segments + i])
        faces.append([idx_c0, nxt, i])
        faces.append([idx_c1, segments + i, segments + nxt])
    return verts, np.array(faces, dtype=np.int32)


def _combine_meshes(parts: list[tuple[np.ndarray, np.ndarray]]) -> tuple[np.ndarray, np.ndarray]:
    """Merge a list of (vertices, faces) into one combined mesh."""
    all_v = []
    all_f = []
    offset = 0
    for v, f in parts:
        all_v.append(v)
        all_f.append(f + offset)
        offset += len(v)
    return np.vstack(all_v), np.vstack(all_f)


def verify_watertight(verts: np.ndarray, faces: np.ndarray) -> dict[str, object]:
    """Verify closed manifold topology: every directed half-edge has an opposite twin."""
    edge_counts: dict[tuple[int, int], int] = {}
    for a, b, c in faces:
        for u, v in ((int(a), int(b)), (int(b), int(c)), (int(c), int(a))):
            edge_counts[(u, v)] = edge_counts.get((u, v), 0) + 1
    unmatched = sum(1 for (u, v), cnt in edge_counts.items() if edge_counts.get((v, u), 0) != cnt)
    # Signed volume check to confirm outward winding
    v0 = verts[faces[:, 0]]
    v1 = verts[faces[:, 1]]
    v2 = verts[faces[:, 2]]
    signed_vol = float(np.sum(np.einsum("ij,ij->i", v0, np.cross(v1, v2))) / 6.0)
    return {
        "vertices": int(len(verts)),
        "faces": int(len(faces)),
        "watertight": unmatched == 0 and signed_vol > 0.0,
        "unmatched_half_edges": unmatched,
        "volume_m3": round(signed_vol, 9),
    }


def _write_binary_stl(path: Path, verts: np.ndarray, faces: np.ndarray, label: str) -> None:
    """Write standard IEEE-754 little-endian binary STL."""
    header = f"SolarSweeper HW-V1-A EC01 {label}".encode("ascii", errors="ignore")[:80].ljust(80, b" ")
    v0 = verts[faces[:, 0]]
    v1 = verts[faces[:, 1]]
    v2 = verts[faces[:, 2]]
    normals = np.cross(v1 - v0, v2 - v0)
    norms = np.linalg.norm(normals, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    normals = normals / norms

    with path.open("wb") as f:
        f.write(header)
        f.write(struct.pack("<I", len(faces)))
        for idx in range(len(faces)):
            n = normals[idx]
            a, b, c = v0[idx], v1[idx], v2[idx]
            f.write(
                struct.pack(
                    "<12fH",
                    float(n[0]), float(n[1]), float(n[2]),
                    float(a[0]), float(a[1]), float(a[2]),
                    float(b[0]), float(b[1]), float(b[2]),
                    float(c[0]), float(c[1]), float(c[2]),
                    0,
                )
            )


def _write_obj(path: Path, verts: np.ndarray, faces: np.ndarray, label: str) -> None:
    """Write Wavefront OBJ file."""
    lines = [f"# SolarSweeper HW-V1-A EC01 {label}", f"o {label}"]
    for vx, vy, vz in verts:
        lines.append(f"v {vx:.6f} {vy:.6f} {vz:.6f}")
    for a, b, c in faces:
        lines.append(f"f {int(a) + 1} {int(b) + 1} {int(c) + 1}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def export_all() -> dict[str, object]:
    """Generate all CAD meshes, URDF, MJCF, Webots world, and Three.js manifest."""
    envelopes = json.loads((BASELINE_DIR / "cad" / "assembly-envelopes.json").read_text(encoding="utf-8"))
    params_raw = json.loads((BASELINE_DIR / "parameters.json").read_text(encoding="utf-8"))["parameters"]
    p = {k: v["value"] for k, v in params_raw.items()}

    MESH_DIR.mkdir(parents=True, exist_ok=True)
    (WEBOTS_DIR / "worlds").mkdir(parents=True, exist_ok=True)
    (WEBOTS_DIR / "controllers" / "solarsweeper_supervisor").mkdir(parents=True, exist_ok=True)

    fixed_parts: list[tuple[np.ndarray, np.ndarray]] = []
    moving_parts: list[tuple[np.ndarray, np.ndarray]] = []
    head_parts: list[tuple[np.ndarray, np.ndarray]] = []
    roller_parts: list[tuple[np.ndarray, np.ndarray]] = []

    pivot_x = float(p["head_pivot_arm_mm"])   # 60.0 mm
    pivot_z = float(p["roller_axis_z_mm"])    # 24.0 mm

    for item in envelopes["parts"]:
        grp = item["group"]
        pid = item["id"]
        if item["kind"] == "box":
            mesh = _make_box_mesh(item["lo"], item["hi"])
        else:
            mesh = _make_cylinder_y_mesh(item["x"], item["z"], item["r"], item["y0"], item["y1"])

        if grp == "fixed":
            fixed_parts.append(mesh)
        elif grp == "moving":
            moving_parts.append(mesh)
        elif grp == "head":
            if pid == "roller":
                # Center roller at (0, 0, 0) in its own rotation frame
                roller_parts.append(
                    _make_cylinder_y_mesh(0.0, 0.0, item["r"], item["y0"], item["y1"], segments=36)
                )
            else:
                # Re-express head brackets & motor relative to pivot axis (pivot_x, 0, pivot_z)
                if item["kind"] == "box":
                    lo = [item["lo"][0] - pivot_x, item["lo"][1], item["lo"][2] - pivot_z]
                    hi = [item["hi"][0] - pivot_x, item["hi"][1], item["hi"][2] - pivot_z]
                    head_parts.append(_make_box_mesh(lo, hi))
                else:
                    head_parts.append(
                        _make_cylinder_y_mesh(
                            item["x"] - pivot_x,
                            item["z"] - pivot_z,
                            item["r"],
                            item["y0"],
                            item["y1"],
                        )
                    )

    # Augment fixed_frame with overhead camera housing, return pulleys, twin belts, reservoir, and padded barriers
    fixed_parts.append(_make_box_mesh([725, -45, 1100], [775, 45, 1200]))  # 100 mm drop camera housing
    fixed_parts.append(_make_cylinder_z_mesh(750, 0, 14, 1085, 1100))     # Camera lens barrel at Z=1100
    fixed_parts.append(_make_box_mesh([1515, 25, -165], [1715, 125, -40])) # 2L vented HDPE reservoir in tray
    # Belt spans (outboard Y=+/-420, Z=69.55..88.65 for pulley radius 9.549 mm)
    pulley_z = 60.0 + 30.0 / math.pi
    pulley_r = 30.0 / math.pi
    for side in (-1, 1):
        y_belt = side * float(p["belt_spacing_mm"]) / 2.0
        fixed_parts.append(_make_cylinder_y_mesh(1470.0, pulley_z, pulley_r, y_belt - 6.0, y_belt + 6.0))
        fixed_parts.append(_make_box_mesh([30.0, y_belt - 4.5, pulley_z + pulley_r - 1.5], [1470.0, y_belt + 4.5, pulley_z + pulley_r]))
        fixed_parts.append(_make_box_mesh([30.0, y_belt - 4.5, pulley_z - pulley_r], [1470.0, y_belt + 4.5, pulley_z - pulley_r + 1.5]))
    # Padded mechanical end barriers at X=100 and X=1400
    for bx in (100.0, 1400.0):
        for side in (-1, 1):
            y_rail = side * float(p["guide_spacing_mm"]) / 2.0
            fixed_parts.append(_make_box_mesh([bx - 10, y_rail - 15, 120], [bx + 10, y_rail + 15, 150]))

    # Add head tiebar (20x20x670 mm) and pivot arms to cleaning_head relative to pivot
    head_parts.append(_make_box_mesh([-50, -335, 36], [-30, 335, 56]))
    for side in (-1, 1):
        y_stub = side * 335.0
        head_parts.append(_make_cylinder_y_mesh(0.0, 0.0, 4.0, y_stub - 20.0, y_stub + 20.0))

    # Sync shaft (centered at (0, 0, 0) in its own rotation frame; mounted at world X=30, Z=pulley_z)
    sync_parts = [
        _make_cylinder_y_mesh(0.0, 0.0, 4.0, -480.0, 460.0, segments=24),
        _make_cylinder_y_mesh(0.0, 0.0, pulley_r, -426.0, -414.0, segments=28),
        _make_cylinder_y_mesh(0.0, 0.0, pulley_r, 414.0, 426.0, segments=28),
        _make_box_mesh([-21, -550, -21], [21, -480, 21]),  # Stepper NEMA 17 envelope at Y=-515
    ]

    # Solar panel module (glass X in [150, 1350], Y in [-315, +315], top Z = 0.0)
    panel_parts = [
        _make_box_mesh([150, -315, -6], [1350, 315, 0]),       # PV laminate glass surface
        _make_box_mesh([130, -335, -35], [1370, -315, 0]),     # Frame rail -Y
        _make_box_mesh([130, 315, -35], [1370, 335, 0]),       # Frame rail +Y
        _make_box_mesh([130, -315, -35], [150, 315, -1]),      # End rail -X
        _make_box_mesh([1350, -315, -35], [1370, 315, -1]),    # End rail +X
    ]

    # 3-zone applicator bar attached to moving_bridge at local X=+35 mm
    app_x = float(p["applicator_x_offset_mm"])
    app_parts = [_make_box_mesh([app_x - 6, -315, 16], [app_x + 6, 315, 28])]
    for n in range(18):
        ey_mm = -315.0 + 17.5 + 35.0 * n
        app_parts.append(_make_cylinder_z_mesh(app_x, ey_mm, 2.5, 10.0, 16.0, segments=12))

    assemblies = {
        "fixed_frame": _combine_meshes(fixed_parts),
        "solar_panel": _combine_meshes(panel_parts),
        "moving_bridge": _combine_meshes(moving_parts),
        "cleaning_head": _combine_meshes(head_parts),
        "roller_brush": _combine_meshes(roller_parts),
        "sync_shaft": _combine_meshes(sync_parts),
        "applicator_bar": _combine_meshes(app_parts),
    }

    mesh_stats: dict[str, dict[str, object]] = {}
    for name, (verts, faces) in assemblies.items():
        stl_path = MESH_DIR / f"{name}.stl"
        obj_path = MESH_DIR / f"{name}.obj"
        _write_binary_stl(stl_path, verts, faces, name)
        _write_obj(obj_path, verts, faces, name)
        stats = verify_watertight(verts, faces)
        stats["stl_bytes"] = stl_path.stat().st_size
        stats["obj_bytes"] = obj_path.stat().st_size
        mesh_stats[name] = stats

    manifest = {
        "architecture": "HW-V1-A",
        "engineering_change": "EC01",
        "units": "meters",
        "home_world_x_m": float(p["home_absolute_x_mm"]) * MM_TO_M,
        "travel_m": float(p["travel_mm"]) * MM_TO_M,
        "cleaning_width_m": float(p["cleaning_width_mm"]) * MM_TO_M,
        "head_pivot_local_m": [pivot_x * MM_TO_M, 0.0, pivot_z * MM_TO_M],
        "roller_offset_from_pivot_m": [-pivot_x * MM_TO_M, 0.0, 0.0],
        "sync_shaft_world_m": [0.030, 0.0, pulley_z * MM_TO_M],
        "camera_world_m": [0.750, 0.0, float(p["camera_height_mm"]) * MM_TO_M],
        "camera_fov_deg": [float(p["camera_HFOV_deg"]), float(p["camera_VFOV_deg"])],
        "parts": {
            "fixed_frame": {"mesh": "meshes/fixed_frame.obj", "color": "#64748b", "parent": "world"},
            "solar_panel": {"mesh": "meshes/solar_panel.obj", "color": "#0f294a", "parent": "world"},
            "sync_shaft": {"mesh": "meshes/sync_shaft.obj", "color": "#cbd5e1", "parent": "world"},
            "moving_bridge": {"mesh": "meshes/moving_bridge.obj", "color": "#94a3b8", "parent": "world"},
            "applicator_bar": {"mesh": "meshes/applicator_bar.obj", "color": "#38bdf8", "parent": "moving_bridge"},
            "cleaning_head": {"mesh": "meshes/cleaning_head.obj", "color": "#475569", "parent": "moving_bridge"},
            "roller_brush": {"mesh": "meshes/roller_brush.obj", "color": "#f59e0b", "parent": "cleaning_head"},
        },
        "mesh_verification": mesh_stats,
    }
    (OUT_DIR / "cad_scene_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    # Export URDF
    urdf_xml = f"""<?xml version="1.0"?>
<robot name="solarsweeper_hw_v1_a">
  <link name="fixed_frame_link">
    <visual>
      <geometry><mesh filename="meshes/fixed_frame.stl"/></geometry>
      <material name="alu_frame"><color rgba="0.55 0.60 0.67 1.0"/></material>
    </visual>
    <collision>
      <geometry><mesh filename="meshes/fixed_frame.stl"/></geometry>
    </collision>
    <inertial>
      <origin xyz="0.85 0.0 0.05" rpy="0 0 0"/>
      <mass value="18.0"/>
      <inertia ixx="2.5" ixy="0" ixz="0" iyy="4.2" iyz="0" izz="5.0"/>
    </inertial>
  </link>

  <link name="solar_panel_link">
    <visual>
      <geometry><mesh filename="meshes/solar_panel.stl"/></geometry>
      <material name="pv_glass"><color rgba="0.06 0.16 0.29 1.0"/></material>
    </visual>
    <collision>
      <geometry><mesh filename="meshes/solar_panel.stl"/></geometry>
    </collision>
  </link>
  <joint name="panel_mount_joint" type="fixed">
    <parent link="fixed_frame_link"/>
    <child link="solar_panel_link"/>
    <origin xyz="0 0 0" rpy="0 0 0"/>
  </joint>

  <link name="sync_shaft_link">
    <visual>
      <geometry><mesh filename="meshes/sync_shaft.stl"/></geometry>
      <material name="steel_304"><color rgba="0.80 0.84 0.88 1.0"/></material>
    </visual>
    <inertial>
      <origin xyz="0 0 0" rpy="0 0 0"/>
      <mass value="0.45"/>
      <inertia ixx="0.03" ixy="0" ixz="0" iyy="0.0002" iyz="0" izz="0.03"/>
    </inertial>
  </link>
  <joint name="sync_shaft_joint" type="continuous">
    <parent link="fixed_frame_link"/>
    <child link="sync_shaft_link"/>
    <origin xyz="0.030 0.0 {pulley_z * MM_TO_M:.6f}" rpy="0 0 0"/>
    <axis xyz="0 1 0"/>
  </joint>

  <link name="moving_bridge_link">
    <visual>
      <geometry><mesh filename="meshes/moving_bridge.stl"/></geometry>
      <material name="carriage_alu"><color rgba="0.65 0.70 0.76 1.0"/></material>
    </visual>
    <collision>
      <geometry><mesh filename="meshes/moving_bridge.stl"/></geometry>
    </collision>
    <inertial>
      <origin xyz="0 0 0.11" rpy="0 0 0"/>
      <mass value="1.7"/>
      <inertia ixx="0.12" ixy="0" ixz="0" iyy="0.02" iyz="0" izz="0.12"/>
    </inertial>
  </link>
  <joint name="gantry_x_joint" type="prismatic">
    <parent link="fixed_frame_link"/>
    <child link="moving_bridge_link"/>
    <origin xyz="0.150 0.0 0.0" rpy="0 0 0"/>
    <axis xyz="1 0 0"/>
    <limit lower="-0.015" upper="1.215" effort="25.0" velocity="0.050"/>
  </joint>

  <link name="applicator_bar_link">
    <visual>
      <geometry><mesh filename="meshes/applicator_bar.stl"/></geometry>
      <material name="applicator_cyan"><color rgba="0.22 0.74 0.97 1.0"/></material>
    </visual>
  </link>
  <joint name="applicator_mount_joint" type="fixed">
    <parent link="moving_bridge_link"/>
    <child link="applicator_bar_link"/>
    <origin xyz="0 0 0" rpy="0 0 0"/>
  </joint>

  <link name="cleaning_head_link">
    <visual>
      <geometry><mesh filename="meshes/cleaning_head.stl"/></geometry>
      <material name="head_slate"><color rgba="0.28 0.33 0.41 1.0"/></material>
    </visual>
    <inertial>
      <origin xyz="-0.04 0 0" rpy="0 0 0"/>
      <mass value="0.99"/>
      <inertia ixx="0.04" ixy="0" ixz="0" iyy="0.005" iyz="0" izz="0.04"/>
    </inertial>
  </link>
  <joint name="head_pivot_joint" type="revolute">
    <parent link="moving_bridge_link"/>
    <child link="cleaning_head_link"/>
    <origin xyz="{pivot_x * MM_TO_M:.6f} 0.0 {pivot_z * MM_TO_M:.6f}" rpy="0 0 0"/>
    <axis xyz="0 1 0"/>
    <limit lower="-0.20" upper="0.05" effort="5.0" velocity="1.0"/>
  </joint>

  <link name="roller_brush_link">
    <visual>
      <geometry><mesh filename="meshes/roller_brush.stl"/></geometry>
      <material name="microfiber_amber"><color rgba="0.96 0.62 0.04 1.0"/></material>
    </visual>
    <collision>
      <geometry><mesh filename="meshes/roller_brush.stl"/></geometry>
    </collision>
    <inertial>
      <origin xyz="0 0 0" rpy="0 0 0"/>
      <mass value="0.31"/>
      <inertia ixx="0.011" ixy="0" ixz="0" iyy="0.0002" iyz="0" izz="0.011"/>
    </inertial>
  </link>
  <joint name="roller_spin_joint" type="continuous">
    <parent link="cleaning_head_link"/>
    <child link="roller_brush_link"/>
    <origin xyz="{-pivot_x * MM_TO_M:.6f} 0.0 0.0" rpy="0 0 0"/>
    <axis xyz="0 1 0"/>
  </joint>
</robot>
"""
    (OUT_DIR / "solarsweeper.urdf").write_text(urdf_xml, encoding="utf-8")

    # Export MuJoCo MJCF XML
    mjcf_xml = f"""<mujoco model="solarsweeper_hw_v1_a">
  <compiler angle="radian" meshdir="meshes"/>
  <option gravity="0 0 -9.81" timestep="0.002"/>
  <asset>
    <mesh name="fixed_frame" file="fixed_frame.stl"/>
    <mesh name="solar_panel" file="solar_panel.stl"/>
    <mesh name="moving_bridge" file="moving_bridge.stl"/>
    <mesh name="cleaning_head" file="cleaning_head.stl"/>
    <mesh name="roller_brush" file="roller_brush.stl"/>
    <mesh name="sync_shaft" file="sync_shaft.stl"/>
    <mesh name="applicator_bar" file="applicator_bar.stl"/>
    <material name="alu_mat" rgba="0.6 0.65 0.72 1"/>
    <material name="pv_mat" rgba="0.06 0.16 0.30 1"/>
    <material name="roller_mat" rgba="0.95 0.62 0.05 1"/>
  </asset>
  <worldbody>
    <light pos="0.75 0.0 2.2" dir="0 0 -1" diffuse="0.9 0.9 0.9"/>
    <geom name="floor" type="plane" pos="0.8 -0.0 -0.32" size="3 3 0.1" rgba="0.14 0.16 0.20 1"/>
    <geom name="fixed_frame_geom" type="mesh" mesh="fixed_frame" material="alu_mat" contype="0" conaffinity="0"/>
    <geom name="solar_panel_geom" type="mesh" mesh="solar_panel" material="pv_mat"/>
    <camera name="overhead_camera" pos="0.750 0.0 1.100" quat="1 0 0 0" fovy="{float(p['camera_VFOV_deg']):.1f}"/>

    <body name="sync_shaft" pos="0.030 0.0 {pulley_z * MM_TO_M:.6f}">
      <joint name="shaft_rot" type="hinge" axis="0 1 0"/>
      <geom type="mesh" mesh="sync_shaft" material="alu_mat" contype="0" conaffinity="0"/>
    </body>

    <body name="moving_bridge" pos="0.150 0.0 0.0">
      <joint name="x_slider" type="slide" axis="1 0 0" range="-0.015 1.215" damping="8.0"/>
      <geom type="mesh" mesh="moving_bridge" material="alu_mat" contype="0" conaffinity="0"/>
      <geom type="mesh" mesh="applicator_bar" rgba="0.2 0.75 0.95 1" contype="0" conaffinity="0"/>

      <body name="cleaning_head" pos="{pivot_x * MM_TO_M:.6f} 0.0 {pivot_z * MM_TO_M:.6f}">
        <joint name="head_lift" type="hinge" axis="0 1 0" range="-0.20 0.05" stiffness="10.8" damping="0.8"/>
        <geom type="mesh" mesh="cleaning_head" material="alu_mat" contype="0" conaffinity="0"/>

        <body name="roller_brush" pos="{-pivot_x * MM_TO_M:.6f} 0.0 0.0">
          <joint name="roller_spin" type="hinge" axis="0 1 0" damping="0.05"/>
          <geom name="roller_contact" type="cylinder" size="0.025 0.315" euler="1.5707963 0 0" material="roller_mat" friction="0.6 0.005 0.0001"/>
        </body>
      </body>
    </body>
  </worldbody>
  <actuator>
    <position name="x_stepper" joint="x_slider" kp="1500" ctrlrange="-0.015 1.215"/>
    <velocity name="roller_motor" joint="roller_spin" kv="0.5"/>
    <position name="head_lift_act" joint="head_lift" kp="40"/>
  </actuator>
  <sensor>
    <jointpos name="shaft_encoder" joint="shaft_rot"/>
    <jointvel name="roller_tach" joint="roller_spin"/>
  </sensor>
</mujoco>
"""
    (OUT_DIR / "solarsweeper_mjcf.xml").write_text(mjcf_xml, encoding="utf-8")

    # Export Webots WBT world & Python Supervisor
    wbt_text = f"""#VRML_SIM R2023b utf8
EXTERNPROTO "https://raw.githubusercontent.com/cyberbotics/webots/R2023b/projects/objects/backgrounds/protos/TexturedBackground.proto"
EXTERNPROTO "https://raw.githubusercontent.com/cyberbotics/webots/R2023b/projects/objects/backgrounds/protos/TexturedBackgroundLight.proto"

WorldInfo {{
  basicTimeStep 16
  title "SolarSweeper HW-V1-A Digital Twin"
}}
Viewpoint {{
  orientation -0.25 0.45 0.85 1.9
  position 2.1 -1.2 1.2
}}
TexturedBackground {{}}
TexturedBackgroundLight {{}}

Solid {{
  name "fixed_frame"
  children [
    Shape {{
      appearance PBRAppearance {{ baseColor 0.58 0.62 0.68 roughness 0.4 metalness 0.8 }}
      geometry Mesh {{ url [ "../../meshes/fixed_frame.obj" ] }}
    }}
  ]
}}

Solid {{
  name "solar_panel"
  children [
    Shape {{
      appearance PBRAppearance {{ baseColor 0.07 0.16 0.30 roughness 0.2 }}
      geometry Mesh {{ url [ "../../meshes/solar_panel.obj" ] }}
    }}
    Transform {{
      translation 0.750 0.0 0.001
      children [
        Shape {{
          appearance PBRAppearance {{ baseColor 1 1 1 roughness 0.3 }}
          geometry Plane {{ size 1.200 0.630 }}
        }}
      ]
    }}
  ]
}}

Robot {{
  name "solarsweeper"
  supervisor TRUE
  controller "solarsweeper_supervisor"
  children [
    Camera {{
      name "overhead_camera"
      translation 0.750 0.0 1.100
      rotation 0 1 0 3.14159
      width 640
      height 368
      fieldOfView 1.15
    }}
    Display {{
      name "panel_soiling_display"
      width 240
      height 126
    }}
    SliderJoint {{
      jointParameters JointParameters {{ axis 1 0 0 }}
      device [ LinearMotor {{ name "gantry_x_motor" maxVelocity 0.05 maxForce 30.0 }} PositionSensor {{ name "gantry_x_sensor" }} ]
      endPoint Solid {{
        name "moving_bridge"
        translation 0.150 0.0 0.0
        children [
          Shape {{
            appearance PBRAppearance {{ baseColor 0.68 0.72 0.78 roughness 0.35 metalness 0.7 }}
            geometry Mesh {{ url [ "../../meshes/moving_bridge.obj" ] }}
          }}
          Shape {{
            appearance PBRAppearance {{ baseColor 0.22 0.74 0.97 roughness 0.4 }}
            geometry Mesh {{ url [ "../../meshes/applicator_bar.obj" ] }}
          }}
          HingeJoint {{
            jointParameters HingeJointParameters {{ anchor {pivot_x * MM_TO_M:.6f} 0.0 {pivot_z * MM_TO_M:.6f} axis 0 1 0 }}
            device [ RotationalMotor {{ name "head_lift_motor" }} ]
            endPoint Solid {{
              name "cleaning_head"
              translation {pivot_x * MM_TO_M:.6f} 0.0 {pivot_z * MM_TO_M:.6f}
              children [
                Shape {{
                  appearance PBRAppearance {{ baseColor 0.30 0.35 0.42 roughness 0.5 }}
                  geometry Mesh {{ url [ "../../meshes/cleaning_head.obj" ] }}
                }}
                HingeJoint {{
                  jointParameters HingeJointParameters {{ anchor {-pivot_x * MM_TO_M:.6f} 0.0 0.0 axis 0 1 0 }}
                  device [ RotationalMotor {{ name "roller_motor" maxVelocity 10.0 }} PositionSensor {{ name "roller_tach" }} ]
                  endPoint Solid {{
                    name "roller_brush"
                    translation {-pivot_x * MM_TO_M:.6f} 0.0 0.0
                    children [
                      Shape {{
                        appearance PBRAppearance {{ baseColor 0.96 0.62 0.04 roughness 0.8 }}
                        geometry Mesh {{ url [ "../../meshes/roller_brush.obj" ] }}
                      }}
                    ]
                  }}
                }}
              ]
            }}
          }}
        ]
      }}
    }}
  ]
}}
"""
    (WEBOTS_DIR / "worlds" / "solarsweeper.wbt").write_text(wbt_text, encoding="utf-8")

    sup_py = '''"""Webots Supervisor bridge synchronizing live SolarSweeper Digital Twin state."""
import json
import urllib.request

try:
    from controller import Supervisor
except ImportError:  # Allow syntax/import inspection outside Webots
    Supervisor = None


def main():
    if Supervisor is None:
        raise RuntimeError("Run inside Webots Python controller runtime.")
    robot = Supervisor()
    timestep = int(robot.getBasicTimeStep())
    x_motor = robot.getDevice("gantry_x_motor")
    roller_motor = robot.getDevice("roller_motor")
    head_motor = robot.getDevice("head_lift_motor")
    roller_motor.setPosition(float("inf"))

    while robot.step(timestep) != -1:
        try:
            with urllib.request.urlopen("http://127.0.0.1:8080/api/state", timeout=0.05) as resp:
                state = json.loads(resp.read().decode("utf-8"))
            phys = state.get("physics", {})
            x_motor.setPosition(phys.get("x_mm", 0.0) * 0.001)
            head_motor.setPosition(phys.get("head_pivot_deg", 0.0) * 3.14159265 / 180.0)
            roller_motor.setVelocity(phys.get("roller_rpm", 0.0) * 2.0 * 3.14159265 / 60.0)
        except Exception:
            pass


if __name__ == "__main__":
    main()
'''
    (WEBOTS_DIR / "controllers" / "solarsweeper_supervisor" / "solarsweeper_supervisor.py").write_text(
        sup_py, encoding="utf-8"
    )

    return {
        "meshes_exported": len(mesh_stats),
        "all_watertight": all(bool(s["watertight"]) for s in mesh_stats.values()),
        "mesh_stats": mesh_stats,
        "urdf": str((OUT_DIR / "solarsweeper.urdf").relative_to(REPO_ROOT)),
        "mjcf": str((OUT_DIR / "solarsweeper_mjcf.xml").relative_to(REPO_ROOT)),
        "webots_world": str((WEBOTS_DIR / "worlds" / "solarsweeper.wbt").relative_to(REPO_ROOT)),
    }


if __name__ == "__main__":
    summary = export_all()
    print(json.dumps(summary, indent=2))
