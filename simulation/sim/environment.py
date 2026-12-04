"""2D spatial solar panel environmental model: dust, stubborn bio-matter,
3-zone peristaltic fluid distribution, mass-transfer cleaning, and IEC 61724-1 PR.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from simulation.sim.config import BaselineConfig


@dataclass
class PatchSpec:
    """Specification of a localized contamination patch in panel coordinates (mm)."""

    x_mm: float
    y_mm: float
    radius_mm: float
    dust: float = 0.0
    stubborn: float = 0.0


class SolarPanelEnvironment:
    """Discrete spatial model of the 1200 x 630 mm solar PV glass surface.

    Grid resolution is 5 mm x 5 mm -> 240 cells along X (0..1200 mm)
    by 126 cells along Y (0..630 mm, corresponding to world Y -315..+315 mm).
    """

    CELL_MM: float = 5.0
    NX: int = 240  # 1200 / 5
    NY: int = 126  # 630 / 5

    def __init__(self, cfg: BaselineConfig, seed: int = 42) -> None:
        self.cfg = cfg
        self.seed = seed
        self.rng = np.random.default_rng(seed)

        # Coordinates at cell centers (mm)
        self.x_centers = (np.arange(self.NX, dtype=np.float32) + 0.5) * self.CELL_MM
        self.y_centers = (np.arange(self.NY, dtype=np.float32) + 0.5) * self.CELL_MM

        self.dust_grid = np.zeros((self.NX, self.NY), dtype=np.float32)
        self.stubborn_grid = np.zeros((self.NX, self.NY), dtype=np.float32)
        self.water_grid = np.zeros((self.NX, self.NY), dtype=np.float32)
        self.visited_mask = np.zeros((self.NX, self.NY), dtype=bool)

        self.initial_dust_mass: float = 0.0
        self.initial_stubborn_mass: float = 0.0
        self.water_delivered_mL_by_zone: list[float] = [0.0, 0.0, 0.0]
        self.zone_clog_factor: list[float] = [1.0, 1.0, 1.0]  # 1.0 = open, 0.0 = 100% clogged

        # Emitter Y coordinates in [0, 630] mm (6 per zone)
        self.emitters_y = list(cfg.emitters_y_mm)
        self.zone_emitter_indices = [
            list(range(0, 6)),   # Zone A: Y 17.5..192.5 mm (0..210 mm)
            list(range(6, 12)),  # Zone B: Y 227.5..402.5 mm (210..420 mm)
            list(range(12, 18)), # Zone C: Y 437.5..612.5 mm (420..630 mm)
        ]

        # Precompute Gaussian spatial weights (18 emitters x 126 Y cells) for fast fluid deposition
        sigma_y = 18.0
        y_col = self.y_centers[None, :]  # (1, NY)
        e_col = np.array(self.emitters_y, dtype=np.float32)[:, None]  # (18, 1)
        weights = np.exp(-0.5 * ((y_col - e_col) / sigma_y) ** 2)
        weights /= np.maximum(weights.sum(axis=1, keepdims=True), 1e-6)
        self._emitter_y_weights = weights

        # Optical / environmental disturbances for synthetic camera
        self.glare_enabled = False
        self.glare_angle_deg = 45.0
        self.glare_intensity = 0.0
        self.shadow_mask_type: str | None = None
        self.lens_occlusion = False
        self.lens_blob_center_px = (320, 184)
        self.lens_blob_radius_px = 40
        self.ambient_brightness = 1.0

    def reset(
        self,
        uniform_dust: float = 0.0,
        dust_noise: float = 0.04,
        patches: list[PatchSpec] | None = None,
        seed: int | None = None,
    ) -> None:
        """Initialize repeatable panel contamination state."""
        if seed is not None:
            self.seed = seed
        self.rng = np.random.default_rng(self.seed)

        if uniform_dust > 0.0:
            noise = self.rng.normal(0.0, dust_noise, size=(self.NX, self.NY)).astype(np.float32)
            self.dust_grid = np.clip(uniform_dust + noise, 0.0, 1.0)
        else:
            self.dust_grid.fill(0.0)

        self.stubborn_grid.fill(0.0)
        self.water_grid.fill(0.0)
        self.visited_mask.fill(False)
        self.water_delivered_mL_by_zone = [0.0, 0.0, 0.0]

        if patches:
            xx = self.x_centers[:, None]
            yy = self.y_centers[None, :]
            for patch in patches:
                dist2 = (xx - patch.x_mm) ** 2 + (yy - patch.y_mm) ** 2
                falloff = np.exp(-0.5 * dist2 / max(patch.radius_mm * 0.65, 1.0) ** 2).astype(np.float32)
                if patch.dust > 0.0:
                    self.dust_grid = np.clip(self.dust_grid + patch.dust * falloff, 0.0, 1.0)
                if patch.stubborn > 0.0:
                    self.stubborn_grid = np.clip(self.stubborn_grid + patch.stubborn * falloff, 0.0, 1.0)

        self.initial_dust_mass = float(self.dust_grid.sum())
        self.initial_stubborn_mass = float(self.stubborn_grid.sum())

    def deposit_water(self, roller_x_mm: float, wet_mask: int, pump_flows_mL_s: list[float], dt_s: float) -> None:
        """Deposit peristaltic fluid from active zones A/B/C at leading applicator offset (+35 mm)."""
        if wet_mask <= 0 or dt_s <= 0.0:
            return
        app_x = roller_x_mm + self.cfg.applicator_x_offset_mm
        if app_x < -20.0 or app_x > self.cfg.travel_mm + 20.0:
            return

        # Gaussian X spread along nozzle drip line
        sigma_x = 16.0
        wx = np.exp(-0.5 * ((self.x_centers - app_x) / sigma_x) ** 2).astype(np.float32)
        wx_sum = float(wx.sum())
        if wx_sum < 1e-6:
            return
        wx /= wx_sum

        for zone_idx in range(3):
            if not (wet_mask & (1 << zone_idx)):
                continue
            flow = pump_flows_mL_s[zone_idx] * self.zone_clog_factor[zone_idx]
            if flow <= 0.0:
                continue
            vol_mL = flow * dt_s
            self.water_delivered_mL_by_zone[zone_idx] += vol_mL
            # Distribute vol_mL across the 6 emitters of this zone
            e_indices = self.zone_emitter_indices[zone_idx]
            wy = self._emitter_y_weights[e_indices].mean(axis=0)
            wy /= max(float(wy.sum()), 1e-6)
            # Convert mL over 25 mm^2 cells into scaled surface wetness film index [0..1]
            # 0.05 mL spread over local patch produces wetness ~ 0.6
            film_increment = float(vol_mL) * 14.0
            self.water_grid = np.clip(
                self.water_grid + (wx[:, None] * wy[None, :]) * film_increment,
                0.0,
                1.0,
            )

    def step_cleaning(
        self,
        roller_x_mm: float,
        roller_rpm: float,
        contact_force_N: float,
        head_lifted: bool,
        wet_mask: int,
        pump_flows_mL_s: list[float],
        dt_s: float,
        gantry_v_mm_s: float = 0.0,
    ) -> None:
        """Advance fluid evaporation, water deposition, and empirical roller scrubbing."""
        # 1. Deposit any active zone spray
        self.deposit_water(roller_x_mm, wet_mask, pump_flows_mL_s, dt_s)

        # 2. Gentle ambient evaporation of surface moisture film
        if dt_s > 0.0:
            self.water_grid *= math.exp(-0.025 * dt_s)

        # 3. Roller contact scrubbing over contact band [x - 14 mm, x + 14 mm]
        if head_lifted or contact_force_N <= 0.2 or dt_s <= 0.0:
            return
        if abs(roller_rpm) <= 0.1 and abs(gantry_v_mm_s) <= 0.1:
            return
        if roller_x_mm < -15.0 or roller_x_mm > self.cfg.travel_mm + 15.0:
            return

        contact_half_width = 15.0
        band_mask = np.abs(self.x_centers - roller_x_mm) <= contact_half_width
        if not np.any(band_mask):
            return

        self.visited_mask[band_mask, :] = True

        # Normalized mechanical contact & rotation factor (empirical assumption requiring coupon validation)
        force_factor = min(max(contact_force_N / max(self.cfg.contact_target_N, 1.0), 0.2), 2.0)
        if abs(roller_rpm) > 0.1:
            spin_factor = 0.25 + 0.95 * (abs(roller_rpm) / 20.0)
        else:
            spin_factor = 0.20 * min(abs(gantry_v_mm_s) / max(self.cfg.speed_mm_s, 1.0), 1.0)
        contact_profile = np.exp(-0.5 * ((self.x_centers[band_mask] - roller_x_mm) / 8.0) ** 2)[:, None]

        # Loose dust: effectively removed by dry or wet roller pass (rate ~ 3.8 s^-1 at nominal pass)
        wet_local = self.water_grid[band_mask, :]
        dust_rate = (2.8 + 2.2 * wet_local) * force_factor * spin_factor * contact_profile
        self.dust_grid[band_mask, :] *= np.exp(-dust_rate * dt_s)

        # Stubborn bio-matter: dry brush alone removes negligible fraction (rate 0.08 s^-1);
        # soaked surface (wet_local > 0.03) dissolves & scrubs rapidly (rate ~ 3.4 s^-1)
        wet_boost = np.where(wet_local > 0.03, 3.6 * np.clip(wet_local * 5.0, 0.3, 1.5), 0.08)
        stubborn_rate = wet_boost * force_factor * spin_factor * contact_profile
        self.stubborn_grid[band_mask, :] *= np.exp(-stubborn_rate * dt_s)

        # Roller absorbs/spreads part of local surface water film during wiping
        self.water_grid[band_mask, :] *= np.exp(-0.65 * dt_s * contact_profile)

    def metrics(self) -> dict[str, Any]:
        """Compute current cleaning performance, residual soiling, and IEC 61724-1 PR."""
        total_initial = self.initial_dust_mass + self.initial_stubborn_mass
        cur_dust = float(self.dust_grid.sum())
        cur_stubborn = float(self.stubborn_grid.sum())
        total_current = cur_dust + cur_stubborn

        dust_removed_pct = (
            100.0 * (1.0 - cur_dust / self.initial_dust_mass)
            if self.initial_dust_mass > 1e-6
            else 100.0
        )
        stubborn_removed_pct = (
            100.0 * (1.0 - cur_stubborn / self.initial_stubborn_mass)
            if self.initial_stubborn_mass > 1e-6
            else 100.0
        )
        overall_removed_pct = (
            100.0 * (1.0 - total_current / total_initial)
            if total_initial > 1e-6
            else 100.0
        )
        coverage_pct = 100.0 * float(self.visited_mask.mean())
        mean_soiling = float(np.clip(self.dust_grid + self.stubborn_grid, 0.0, 1.0).mean())
        # Empirical PR degradation model (IEC 61724-1 style synthetic estimate)
        performance_ratio = round(max(0.0, min(1.0, 1.0 - 0.38 * mean_soiling)), 4)

        total_water_mL = sum(self.water_delivered_mL_by_zone)
        return {
            "coverage_pct": round(coverage_pct, 2),
            "dust_removed_pct": round(max(0.0, min(100.0, dust_removed_pct)), 2),
            "stubborn_removed_pct": round(max(0.0, min(100.0, stubborn_removed_pct)), 2),
            "overall_removed_pct": round(max(0.0, min(100.0, overall_removed_pct)), 2),
            "mean_residual_soiling": round(mean_soiling, 4),
            "cleanliness_pct": round((1.0 - mean_soiling) * 100.0, 2),
            "performance_ratio": performance_ratio,
            "water_delivered_mL": round(total_water_mL, 2),
            "water_by_zone_mL": [round(v, 2) for v in self.water_delivered_mL_by_zone],
        }

    def to_heatmap_payload(self) -> dict[str, Any]:
        """Downsample grids to 60x31 for fast live web texture rendering."""
        d_sub = self.dust_grid[::4, ::4]
        s_sub = self.stubborn_grid[::4, ::4]
        w_sub = self.water_grid[::4, ::4]
        v_sub = self.visited_mask[::4, ::4]
        return {
            "nx": int(d_sub.shape[0]),
            "ny": int(d_sub.shape[1]),
            "dust": np.round(d_sub, 3).tolist(),
            "stubborn": np.round(s_sub, 3).tolist(),
            "water": np.round(w_sub, 3).tolist(),
            "visited": v_sub.astype(int).tolist(),
        }
