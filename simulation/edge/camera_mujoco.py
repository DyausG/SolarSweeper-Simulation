"""MuJoCo 3D offscreen overhead camera renderer with procedural PV & soiling textures."""
from __future__ import annotations

import base64
import math
import re
from pathlib import Path
from typing import Any

import numpy as np

from simulation.edge.camera_synth import encode_png_rgb, load_rgb_image_resized
from simulation.sim.config import SIM_ROOT, BaselineConfig
from simulation.sim.environment import SolarPanelEnvironment
from simulation.sim.physics_3d import GantryPhysics3D

try:
    import mujoco
except ImportError:  # pragma: no cover - optional runtime dependency
    mujoco = None  # type: ignore[assignment]


class MujocoOverheadCamera:
    """Renders 3D MuJoCo offscreen RGB frames from overhead_camera with live soiling textures."""

    WIDTH: int = 640
    HEIGHT: int = 368
    TEX_W: int = 600
    TEX_H: int = 315

    def __init__(self, cfg: BaselineConfig, seed: int = 42) -> None:
        if mujoco is None:
            raise RuntimeError("mujoco package is not installed")
        self.cfg = cfg
        self.rng = np.random.default_rng(seed)

        mjcf_path = SIM_ROOT / "cad_assets" / "solarsweeper_mjcf.xml"
        meshes_dir = (SIM_ROOT / "cad_assets" / "meshes").resolve()
        xml_text = mjcf_path.read_text(encoding="utf-8")
        xml_text = xml_text.replace('meshdir="meshes"', f'meshdir="{meshes_dir}"')

        asset_injection = (
            f'    <texture name="pv_tex" type="2d" builtin="flat" rgb1="0.06 0.16 0.32" width="{self.TEX_W}" height="{self.TEX_H}"/>\n'
            '    <material name="pv_tex_mat" texture="pv_tex" specular="0.35" shininess="0.6" reflectance="0.08"/>\n'
            "  </asset>"
        )
        xml_text = xml_text.replace("  </asset>", asset_injection, 1)

        panel_plane = (
            '    <geom name="solar_panel_geom" type="mesh" mesh="solar_panel" material="pv_mat"/>\n'
            '    <geom name="panel_surface" type="plane" pos="0.750 0.0 0.004" '
            'size="0.600 0.315 0.001" material="pv_tex_mat" contype="0" conaffinity="0"/>'
        )
        xml_text = re.sub(
            r'    <geom name="solar_panel_geom"[^>]*/>',
            panel_plane,
            xml_text,
            count=1,
        )
        # Overhead directional light + fill for crisp 3D shadows
        xml_text = xml_text.replace(
            '<light pos="0.75 0.0 2.2" dir="0 0 -1" diffuse="0.9 0.9 0.9"/>',
            '<light pos="0.45 -0.35 2.1" dir="0.15 0.15 -1" diffuse="0.85 0.85 0.82" castshadow="true"/>\n'
            '    <light pos="1.05 0.35 1.9" dir="-0.1 -0.1 -1" diffuse="0.35 0.38 0.42" castshadow="false"/>',
            1,
        )

        self._model = mujoco.MjModel.from_xml_string(xml_text)
        self._data = mujoco.MjData(self._model)
        self._renderer: Any = None
        self._tex_id: int = int(mujoco.mj_name2id(self._model, mujoco.mjtObj.mjOBJ_TEXTURE, "pv_tex"))
        self._tex_adr: int = int(self._model.tex_adr[self._tex_id])
        self._tex_size: int = self.TEX_W * self.TEX_H * 3

        self._q_x = int(self._model.jnt_qposadr[mujoco.mj_name2id(self._model, mujoco.mjtObj.mjOBJ_JOINT, "x_slider")])
        self._q_lift = int(self._model.jnt_qposadr[mujoco.mj_name2id(self._model, mujoco.mjtObj.mjOBJ_JOINT, "head_lift")])
        self._q_roller = int(self._model.jnt_qposadr[mujoco.mj_name2id(self._model, mujoco.mjtObj.mjOBJ_JOINT, "roller_spin")])
        self._q_shaft = int(self._model.jnt_qposadr[mujoco.mj_name2id(self._model, mujoco.mjtObj.mjOBJ_JOINT, "shaft_rot")])

        self._default_base_tex = self._build_realistic_pv_texture()
        self._base_tex = self._default_base_tex
        self._custom_clean_tex: np.ndarray | None = None
        self._custom_panel_image_path: str | None = None
        self._grain = self.rng.normal(0.0, 4.5, size=(self.TEX_H, self.TEX_W, 1)).astype(np.float32)

    def set_custom_panel_image(self, image_path: str | None) -> None:
        """Override the base PV panel texture with a cropped landscape RGB image, or None to restore default."""
        norm = str(image_path) if image_path else None
        if norm == self._custom_panel_image_path:
            return
        self._custom_panel_image_path = norm
        if not norm:
            self._base_tex = self._default_base_tex
            self._custom_clean_tex = None
            return
        # Flip vertically to match MuJoCo panel_surface UV convention (row 0 = -Y after render()[::-1])
        self._base_tex = load_rgb_image_resized(norm, self.TEX_W, self.TEX_H)[::-1].copy()
        clean_p = Path(norm).with_name(Path(norm).stem + "_clean" + Path(norm).suffix)
        if clean_p.exists() or clean_p.with_suffix(".npy").exists():
            self._custom_clean_tex = load_rgb_image_resized(str(clean_p), self.TEX_W, self.TEX_H)[::-1].copy()
        else:
            self._custom_clean_tex = None

    def _build_realistic_pv_texture(self) -> np.ndarray:
        """Build a 600x315 realistic monocrystalline PV panel texture (2 mm/texel)."""
        tex = np.zeros((self.TEX_H, self.TEX_W, 3), dtype=np.float32)
        # 10x6 monocrystalline cell array: each cell 60 x 52.5 texels
        xs = np.arange(self.TEX_W, dtype=np.float32)[None, :]
        ys = np.arange(self.TEX_H, dtype=np.float32)[:, None]

        cell_col = np.clip((xs // 60.0).astype(np.int32), 0, 9)
        cell_row = np.clip((ys // 52.5).astype(np.int32), 0, 5)
        # Subtle per-wafer silicon tint variation
        wafer_rng = np.random.default_rng(7)
        cell_tint = wafer_rng.uniform(-4.0, 4.0, size=(6, 10, 3)).astype(np.float32)
        base_blue = np.array([15.0, 39.0, 82.0], dtype=np.float32)
        tex[:, :] = base_blue + cell_tint[cell_row, cell_col]

        # Fine horizontal finger grid lines (every 3.5 texels)
        finger_mask = ((ys % 3.5) < 0.65)
        tex[finger_mask[:, 0], :] = tex[finger_mask[:, 0], :] * 0.85 + np.array([150.0, 165.0, 185.0]) * 0.15

        # Metallic silver busbars (2 vertical/horizontal ribbons per cell)
        cx_local = xs % 60.0
        cy_local = ys % 52.5
        busbar = (np.abs(cy_local - 14.0) < 0.8) | (np.abs(cy_local - 38.5) < 0.8)
        tex[np.broadcast_to(busbar, (self.TEX_H, self.TEX_W))] = [178.0, 190.0, 206.0]

        # White backsheet / inter-cell gaps & chamfered diamond corners
        gap = (cx_local < 1.5) | (cx_local > 58.5) | (cy_local < 1.5) | (cy_local > 51.0)
        dx_edge = np.minimum(cx_local, 60.0 - cx_local)
        dy_edge = np.minimum(cy_local, 52.5 - cy_local)
        chamfer = (dx_edge + dy_edge) < 5.5
        backsheet = gap | chamfer
        tex[np.broadcast_to(backsheet, (self.TEX_H, self.TEX_W))] = [212.0, 218.0, 226.0]

        # Outer anodized aluminum frame rim (6 texels = 12 mm)
        rim = (xs < 5) | (xs >= self.TEX_W - 5) | (ys < 5) | (ys >= self.TEX_H - 5)
        tex[np.broadcast_to(rim, (self.TEX_H, self.TEX_W))] = [155.0, 164.0, 176.0]
        return tex

    def _update_panel_texture(self, env: SolarPanelEnvironment) -> None:
        tex = self._base_tex.copy()
        # Map env (NX x NY) to texture (TEX_H x TEX_W): row 0 = -Y, col 0 = +X
        ix = np.clip((np.arange(self.TEX_W, dtype=np.float32) * (env.NX / float(self.TEX_W))).astype(np.int32), 0, env.NX - 1)
        iy = np.clip((np.arange(self.TEX_H, dtype=np.float32) * (env.NY / float(self.TEX_H))).astype(np.int32), 0, env.NY - 1)
        # Note: panel plane UV in MuJoCo flips V vertically -> invert iy for top-down alignment
        iy_flip = (env.NY - 1) - iy

        dust = env.dust_grid[np.ix_(ix, iy_flip)].T
        stub = env.stubborn_grid[np.ix_(ix, iy_flip)].T
        water = env.water_grid[np.ix_(ix, iy_flip)].T

        if self._custom_panel_image_path is not None:
            visited = getattr(env, "visited_mask", None)
            if visited is not None and np.any(visited):
                clean_target = self._custom_clean_tex if self._custom_clean_tex is not None else self._default_base_tex
                vis_alpha = visited[np.ix_(ix, iy_flip)].T.astype(np.float32)[..., None]
                tex = tex * (1.0 - vis_alpha) + clean_target * vis_alpha
            w_alpha = np.clip(water * 0.45, 0.0, 0.50)[..., None]
            tex = tex * (1.0 - w_alpha) + np.array([58.0, 185.0, 245.0], dtype=np.float32) * w_alpha
        else:
            w_alpha = np.clip(water * 0.45, 0.0, 0.50)[..., None]
            tex = tex * (1.0 - w_alpha) + np.array([58.0, 185.0, 245.0], dtype=np.float32) * w_alpha

            d_alpha = np.clip(dust * 0.88, 0.0, 0.90)[..., None]
            dust_color = np.clip(np.array([188.0, 168.0, 132.0], dtype=np.float32) + self._grain * 2.0, 0.0, 255.0)
            tex = tex * (1.0 - d_alpha) + dust_color * d_alpha

            s_alpha = np.clip(stub * 0.96, 0.0, 0.96)[..., None]
            stub_color = np.clip(np.array([124.0, 82.0, 42.0], dtype=np.float32) + self._grain * 3.0, 0.0, 255.0)
            tex = tex * (1.0 - s_alpha) + stub_color * s_alpha

        tex_u8 = np.clip(tex, 0.0, 255.0).astype(np.uint8)
        self._model.tex_data[self._tex_adr : self._tex_adr + self._tex_size] = tex_u8.reshape(-1)
        if self._renderer is not None and hasattr(self._renderer, "_mjr_context"):
            mujoco.mjr_uploadTexture(self._model, self._renderer._mjr_context, self._tex_id)

    def capture(self, env: SolarPanelEnvironment, phys: GantryPhysics3D) -> np.ndarray:
        """Render 3D MuJoCo RGB uint8 frame (368, 640, 3) from overhead_camera."""
        if self._renderer is None:
            self._renderer = mujoco.Renderer(self._model, height=self.HEIGHT, width=self.WIDTH)

        self._update_panel_texture(env)
        self._data.qpos[self._q_x] = phys.x_mm * 0.001
        self._data.qpos[self._q_lift] = math.radians(phys.head_pivot_deg)
        self._data.qpos[self._q_roller] = phys.roller_angle_rad
        self._data.qpos[self._q_shaft] = phys.shaft_angle_rad
        mujoco.mj_forward(self._model, self._data)

        self._renderer.update_scene(self._data, camera="overhead_camera")
        # Flip vertically so row 0 = -Y_world (Zone A) matching SyntheticOverheadCamera and SpatialCoordinateMapper
        frame = self._renderer.render()[::-1].astype(np.float32)

        if abs(env.ambient_brightness - 1.0) > 1e-3:
            frame *= env.ambient_brightness
        if env.lens_occlusion:
            yy, xx = np.ogrid[: self.HEIGHT, : self.WIDTH]
            cx, cy = env.lens_blob_center_px
            r2 = (xx - cx) ** 2 + (yy - cy) ** 2
            blob = np.exp(-0.5 * r2 / max(env.lens_blob_radius_px * 0.55, 1.0) ** 2)[..., None]
            frame = frame * (1.0 - 0.85 * blob) + np.array([28.0, 26.0, 24.0], dtype=np.float32) * (0.85 * blob)

        noise = self.rng.normal(0.0, 1.8, size=frame.shape).astype(np.float32)
        return np.clip(frame + noise, 0.0, 255.0).astype(np.uint8)

    def frame_to_base64_png(self, rgb: np.ndarray) -> str:
        png_bytes = encode_png_rgb(rgb)
        return "data:image/png;base64," + base64.b64encode(png_bytes).decode("ascii")

    def close(self) -> None:
        if self._renderer is not None:
            self._renderer.close()
            self._renderer = None


def _mujoco_worker_main(conn: Any) -> None:
    """Child process main loop owning MuJoCo OpenGL context on its main thread."""
    from types import SimpleNamespace
    from simulation.sim.config import load_baseline_config

    cfg = load_baseline_config()
    cam = MujocoOverheadCamera(cfg)
    try:
        while True:
            msg = conn.recv()
            if msg is None:
                break
            env_dict, phys_dict = msg
            custom_img = env_dict.pop("custom_panel_image", None)
            cam.set_custom_panel_image(custom_img)
            env_snap = SimpleNamespace(**env_dict)
            phys_snap = SimpleNamespace(**phys_dict)
            rgb = cam.capture(env_snap, phys_snap)  # type: ignore[arg-type]
            b64 = cam.frame_to_base64_png(rgb)
            conn.send((rgb.tobytes(), b64))
    except EOFError:
        pass
    finally:
        cam.close()


class AsyncMujocoCameraProxy:
    """Process-isolated MuJoCo camera proxy eliminating GIL & EGL thread contention."""

    WIDTH: int = MujocoOverheadCamera.WIDTH
    HEIGHT: int = MujocoOverheadCamera.HEIGHT

    def __init__(self, cfg: BaselineConfig) -> None:
        if mujoco is None:
            raise RuntimeError("mujoco package is not installed")
        import multiprocessing as mp

        self.cfg = cfg
        self._last_b64: str = ""
        self._custom_panel_image_path: str | None = None
        ctx = mp.get_context("spawn")
        self._parent_conn, child_conn = ctx.Pipe()
        self._proc = ctx.Process(
            target=_mujoco_worker_main,
            args=(child_conn,),
            daemon=True,
            name="MujocoRenderWorker",
        )
        self._proc.start()
        child_conn.close()

    def set_custom_panel_image(self, image_path: str | None) -> None:
        self._custom_panel_image_path = str(image_path) if image_path else None

    def capture_with_b64(self, env: SolarPanelEnvironment, phys: GantryPhysics3D) -> tuple[np.ndarray, str]:
        env_dict = {
            "NX": env.NX,
            "NY": env.NY,
            "dust_grid": env.dust_grid,
            "stubborn_grid": env.stubborn_grid,
            "water_grid": env.water_grid,
            "visited_mask": getattr(env, "visited_mask", None),
            "custom_panel_image": self._custom_panel_image_path,
            "ambient_brightness": env.ambient_brightness,
            "lens_occlusion": env.lens_occlusion,
            "lens_blob_center_px": env.lens_blob_center_px,
            "lens_blob_radius_px": env.lens_blob_radius_px,
        }
        phys_dict = {
            "x_mm": phys.x_mm,
            "head_pivot_deg": phys.head_pivot_deg,
            "roller_angle_rad": phys.roller_angle_rad,
            "shaft_angle_rad": phys.shaft_angle_rad,
        }
        self._parent_conn.send((env_dict, phys_dict))
        rgb_bytes, b64 = self._parent_conn.recv()
        self._last_b64 = b64
        rgb = np.frombuffer(rgb_bytes, dtype=np.uint8).reshape((self.HEIGHT, self.WIDTH, 3)).copy()
        return rgb, b64

    def capture(self, env: SolarPanelEnvironment, phys: GantryPhysics3D) -> np.ndarray:
        rgb, _ = self.capture_with_b64(env, phys)
        return rgb

    def frame_to_base64_png(self, rgb: np.ndarray) -> str:
        return self._last_b64 if self._last_b64 else ("data:image/png;base64," + base64.b64encode(encode_png_rgb(rgb)).decode("ascii"))

    def close(self) -> None:
        try:
            self._parent_conn.send(None)
        except Exception:
            pass
        self._proc.join(timeout=2.0)
        if self._proc.is_alive():
            self._proc.terminate()
        self._parent_conn.close()
