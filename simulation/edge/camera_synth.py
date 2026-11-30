"""Synthetic overhead Raspberry Pi Camera Module 3 renderer for the 1428.7 x 822.5 mm FOV."""
from __future__ import annotations

import base64
import math
import struct
import zlib
from typing import Any

import numpy as np

from simulation.sim.config import BaselineConfig
from simulation.sim.environment import SolarPanelEnvironment
from simulation.sim.physics_3d import GantryPhysics3D


def encode_png_rgb(rgb: np.ndarray) -> bytes:
    """Encode a HxWx3 uint8 RGB numpy array into PNG bytes using pure stdlib zlib."""
    h, w, c = rgb.shape
    assert c == 3
    raw = b"".join(b"\x00" + rgb[y].tobytes() for y in range(h))
    compressed = zlib.compress(raw, level=4)

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", compressed)
        + chunk(b"IEND", b"")
    )


class SyntheticOverheadCamera:
    """Projects the live 3D gantry + 2D panel soiling state into an overhead RGB frame."""

    WIDTH: int = 640
    HEIGHT: int = 368

    def __init__(self, cfg: BaselineConfig, seed: int = 42) -> None:
        self.cfg = cfg
        self.rng = np.random.default_rng(seed)
        self.fov_x_mm = 2.0 * cfg.camera_height_mm * math.tan(math.radians(cfg.camera_HFOV_deg / 2.0))
        self.fov_y_mm = 2.0 * cfg.camera_height_mm * math.tan(math.radians(cfg.camera_VFOV_deg / 2.0))

        # World millimeter bounds visible in camera image
        self.x_min_world = 750.0 - self.fov_x_mm / 2.0
        self.x_max_world = 750.0 + self.fov_x_mm / 2.0
        self.y_min_world = -self.fov_y_mm / 2.0
        self.y_max_world = self.fov_y_mm / 2.0

        # Precompute pixel world coordinates
        px_x = np.linspace(self.x_min_world, self.x_max_world, self.WIDTH, dtype=np.float32)
        px_y = np.linspace(self.y_min_world, self.y_max_world, self.HEIGHT, dtype=np.float32)
        self.wx_grid, self.wy_grid = np.meshgrid(px_x, px_y)

        # Panel glass mask (world X in [150, 1350], world Y in [-315, +315])
        self.panel_mask = (
            (self.wx_grid >= 150.0)
            & (self.wx_grid <= 1350.0)
            & (self.wy_grid >= -315.0)
            & (self.wy_grid <= 315.0)
        )
        # Precompute normalized base solar cell background image
        self._base_frame = self._build_static_background()

    def _build_static_background(self) -> np.ndarray:
        img = np.full((self.HEIGHT, self.WIDTH, 3), [34, 38, 46], dtype=np.float32)

        # Aluminium panel outer frame
        frame_mask = (
            (self.wx_grid >= 130.0)
            & (self.wx_grid <= 1370.0)
            & (self.wy_grid >= -335.0)
            & (self.wy_grid <= 335.0)
        )
        img[frame_mask] = [148, 156, 168]

        # V-slot rails at Y = +/- 390 mm
        rail_mask = (
            (np.abs(np.abs(self.wy_grid) - 390.0) <= 10.0)
            & (self.wx_grid >= 0.0)
            & (self.wx_grid <= 1500.0)
        )
        img[rail_mask] = [165, 174, 186]

        # Deep blue monocrystalline PV cells (10 x 6 grid)
        img[self.panel_mask] = [16, 44, 88]
        cell_x = ((self.wx_grid - 150.0) % 120.0) < 3.0
        cell_y = ((self.wy_grid + 315.0) % 105.0) < 3.0
        busbar_y = np.abs(((self.wy_grid + 315.0) % 52.5) - 26.25) < 1.0
        grid_lines = self.panel_mask & (cell_x | cell_y)
        img[grid_lines] = [175, 188, 204]
        img[self.panel_mask & busbar_y] = [95, 118, 148]
        return img

    def capture(self, env: SolarPanelEnvironment, phys: GantryPhysics3D) -> np.ndarray:
        """Render synthetic RGB uint8 frame (368, 640, 3) from current plant state."""
        frame = self._base_frame.copy()

        # Map panel pixels to 2D env grid indices
        ix = np.clip(((self.wx_grid - 150.0) / env.CELL_MM).astype(np.int32), 0, env.NX - 1)
        iy = np.clip(((self.wy_grid + 315.0) / env.CELL_MM).astype(np.int32), 0, env.NY - 1)

        dust_px = env.dust_grid[ix, iy]
        stub_px = env.stubborn_grid[ix, iy]
        wet_px = env.water_grid[ix, iy]

        # Overlay water sheen (cool cyan tint)
        w_alpha = np.clip(wet_px * 0.45, 0.0, 0.50)[..., None] * self.panel_mask[..., None]
        frame = frame * (1.0 - w_alpha) + np.array([56, 189, 248], dtype=np.float32) * w_alpha

        # Overlay loose atmospheric dust (warm tan/beige haze)
        d_alpha = np.clip(dust_px * 0.88, 0.0, 0.90)[..., None] * self.panel_mask[..., None]
        frame = frame * (1.0 - d_alpha) + np.array([194, 174, 138], dtype=np.float32) * d_alpha

        # Overlay stubborn bio-matter / bird drops (high-contrast brownish/ochre spots)
        s_alpha = np.clip(stub_px * 0.96, 0.0, 0.96)[..., None] * self.panel_mask[..., None]
        frame = frame * (1.0 - s_alpha) + np.array([128, 86, 44], dtype=np.float32) * s_alpha

        # Render moving gantry bridge (world X = 150 + phys.x_mm)
        bridge_wx = 150.0 + phys.x_mm
        bridge_mask = (np.abs(self.wx_grid - bridge_wx) <= 12.0) & (np.abs(self.wy_grid) <= 430.0)
        roller_mask = (np.abs(self.wx_grid - bridge_wx) <= 25.0) & (np.abs(self.wy_grid) <= 315.0)
        app_mask = (np.abs(self.wx_grid - (bridge_wx + self.cfg.applicator_x_offset_mm)) <= 5.0) & (np.abs(self.wy_grid) <= 315.0)
        frame[roller_mask] = [214, 140, 22]
        frame[app_mask] = [56, 189, 248]
        frame[bridge_mask] = [180, 190, 205]

        # Lighting effects for Perception Challenge scenarios (Group B)
        if env.shadow_mask_type == "tree_branches":
            # Sharp dark neutral shadow diagonally across Zone A (wy in [-315, -105])
            diag = (self.wy_grid < -80.0 + 0.15 * (self.wx_grid - 150.0)) & (
                np.sin(self.wx_grid * 0.025 + self.wy_grid * 0.03) > -0.2
            )
            frame[diag] *= 0.30

        if env.glare_enabled and env.glare_intensity > 0.0:
            ang = math.radians(env.glare_angle_deg)
            proj = (self.wx_grid - 750.0) * math.cos(ang) + self.wy_grid * math.sin(ang)
            glare = np.exp(-0.5 * (proj / 85.0) ** 2)[..., None] * (235.0 * env.glare_intensity)
            frame = np.clip(frame + glare, 0.0, 255.0)

        if abs(env.ambient_brightness - 1.0) > 1e-3:
            frame *= env.ambient_brightness

        if env.lens_occlusion:
            yy, xx = np.ogrid[: self.HEIGHT, : self.WIDTH]
            cx, cy = env.lens_blob_center_px
            r2 = (xx - cx) ** 2 + (yy - cy) ** 2
            blob = np.exp(-0.5 * r2 / max(env.lens_blob_radius_px * 0.55, 1.0) ** 2)[..., None]
            frame = frame * (1.0 - 0.85 * blob) + np.array([28, 26, 24], dtype=np.float32) * (0.85 * blob)

        # Realistic CMOS sensor Gaussian noise
        noise = self.rng.normal(0.0, 2.5, size=frame.shape).astype(np.float32)
        return np.clip(frame + noise, 0.0, 255.0).astype(np.uint8)

    def frame_to_base64_png(self, rgb: np.ndarray) -> str:
        """Encode RGB frame into base64 data URI string for web dashboard rendering."""
        png_bytes = encode_png_rgb(rgb)
        return "data:image/png;base64," + base64.b64encode(png_bytes).decode("ascii")

    def panel_roi_bounds_px(self) -> dict[str, int]:
        """Return calibrated pixel bounding box for the 1200 x 630 mm glass area."""
        xs = np.where(self.panel_mask.any(axis=0))[0]
        ys = np.where(self.panel_mask.any(axis=1))[0]
        return {"x0": int(xs[0]), "x1": int(xs[-1]), "y0": int(ys[0]), "y1": int(ys[-1])}
