"""Edge AI Vision Pipeline: perspective ROI calibration, Stage-1 contamination screening
(MobileNetV2 role), and Stage-2 spatial zone localization (YOLOv8n role).
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from scipy import ndimage

from simulation.edge.camera_synth import SyntheticOverheadCamera
from simulation.sim.config import BaselineConfig


@dataclass
class DetectionBox:
    x0_mm: float
    y0_mm: float
    x1_mm: float
    y1_mm: float
    label: str
    confidence: float
    zone_index: int  # 0=A, 1=B, 2=C


@dataclass
class VisionReport:
    timestamp_ms: int
    inference_latency_ms: float
    clean_prob: float
    soiled_prob: float
    estimated_dust_level: float
    glare_fraction: float
    lens_occlusion_suspected: bool
    abstain: bool
    recommended_action: str  # ABSTAIN_CLEAN, DRY_CLEAN, WET_AND_DRY_CLEAN
    wet_zone_mask: int
    wet_dose_stations_mm: list[tuple[float, int]] = field(default_factory=list)
    detections: list[DetectionBox] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp_ms": self.timestamp_ms,
            "inference_latency_ms": round(self.inference_latency_ms, 2),
            "clean_prob": round(self.clean_prob, 3),
            "soiled_prob": round(self.soiled_prob, 3),
            "estimated_dust_level": round(self.estimated_dust_level, 3),
            "glare_fraction": round(self.glare_fraction, 3),
            "lens_occlusion_suspected": self.lens_occlusion_suspected,
            "abstain": self.abstain,
            "recommended_action": self.recommended_action,
            "wet_zone_mask": self.wet_zone_mask,
            "wet_dose_stations_mm": [[round(x, 1), m] for x, m in self.wet_dose_stations_mm],
            "detections": [
                {
                    "x0_mm": round(d.x0_mm, 1),
                    "y0_mm": round(d.y0_mm, 1),
                    "x1_mm": round(d.x1_mm, 1),
                    "y1_mm": round(d.y1_mm, 1),
                    "label": d.label,
                    "confidence": round(d.confidence, 3),
                    "zone": "ABC"[d.zone_index],
                }
                for d in self.detections
            ],
        }


class SolarVisionPipeline:
    """Two-stage edge perception operating strictly on synthetic or replayed RGB images."""

    def __init__(self, cfg: BaselineConfig, camera: SyntheticOverheadCamera) -> None:
        self.cfg = cfg
        self.camera = camera
        self.roi_bounds = camera.panel_roi_bounds_px()
        self._prev_frame: np.ndarray | None = None

    def inspect(self, frame_rgb: np.ndarray, gantry_x_mm: float, uptime_ms: int) -> VisionReport:
        """Analyze overhead RGB image to classify dust, localize bio-matter, and select zones."""
        t0 = time.perf_counter()

        b = self.roi_bounds
        roi = frame_rgb[b["y0"] : b["y1"] + 1, b["x0"] : b["x1"] + 1].astype(np.float32)
        h, w, _ = roi.shape

        # Mask out the gantry bridge/roller/applicator footprint using known encoder position so robot doesn't see itself as dust
        valid_mask = np.ones((h, w), dtype=bool)
        if -40.0 <= gantry_x_mm <= self.cfg.travel_mm + 40.0:
            col_center = int(round((gantry_x_mm / self.cfg.travel_mm) * (w - 1)))
            half_cols = max(5, int(round((54.0 / self.cfg.travel_mm) * w)))
            c0 = max(0, col_center - half_cols)
            c1 = min(w, col_center + half_cols)
            valid_mask[:, c0:c1] = False

        r = roi[..., 0]
        g = roi[..., 1]
        bl = roi[..., 2]
        rb_ratio = r / np.maximum(bl, 12.0)

        # Detect glare saturation (very high luminance across all channels)
        luma = 0.299 * r + 0.587 * g + 0.114 * bl
        glare_mask = (luma > 220.0) & valid_mask
        glare_frac = float(glare_mask.sum()) / max(int(valid_mask.sum()), 1)

        # Detect stationary lens occlusion blob (large neutral dark low-gradient circular smudge)
        # Tree shadows preserve strong blue PV dominance (R <= 15, R/B < 0.5), whereas lens dirt is achromatic.
        dark_blob = (luma < 52.0) & (r > 15.0) & (rb_ratio > 0.60) & ((bl - r) < 22.0) & valid_mask
        labeled_dark, n_dark = ndimage.label(dark_blob)
        lens_occlusion = False
        if n_dark > 0:
            counts = np.bincount(labeled_dark.ravel())[1:]
            max_blob_px = int(counts.max()) if len(counts) else 0
            # Check if dark blob has low RGB variance (unlike PV grid lines or shadows)
            if max_blob_px > 450:
                blob_idx = int(np.argmax(counts)) + 1
                blob_pixels = roi[labeled_dark == blob_idx]
                if float(blob_pixels.std()) < 10.5 and float(blob_pixels[..., 2].mean()) < 58.0:
                    lens_occlusion = True
                    valid_mask &= labeled_dark != blob_idx

        # Exclude saturated glare pixels from chromaticity calculation
        eval_mask = valid_mask & (~glare_mask)
        if int(eval_mask.sum()) < 200:
            eval_mask = valid_mask

        # Stage-1: Suppress 1-2 px metallic cell grid lines & busbars with a 5x5 spatial median filter,
        # then compute brightness-normalized chromaticity so shadows preserve the true R-vs-B spectral signature.
        roi_med = ndimage.median_filter(roi, size=(5, 5, 1))
        rm, gm, bm = roi_med[..., 0], roi_med[..., 1], roi_med[..., 2]

        # Also mask glare-halo fringes (bright cool specular boost where B > R + 5 and total intensity high)
        glare_halo = glare_mask | (((rm + gm + bm) > 330.0) & (bm > rm + 5.0) & valid_mask)
        eval_stage1 = valid_mask & (~glare_halo)
        if int(eval_stage1.sum()) < 200:
            eval_stage1 = eval_mask

        norm_warmth = (rm - bm) / np.maximum(rm + gm + bm, 15.0)

        # Calibrated normalized chromaticity: clean PV cell ~ -0.486 (sunlit or shadowed),
        # light dust (0.10) ~ -0.338, moderate (0.25) ~ -0.193, heavy (0.80) ~ +0.045
        dust_score_map = np.clip((norm_warmth + 0.42) / 0.48, 0.0, 1.0)
        est_dust = float(np.mean(dust_score_map[eval_stage1]))

        # Ignore cell grid lines for Stage-2 localized stubborn spot segmentation
        cell_grid_lines = (r > 135.0) & (g > 145.0) & (bl > 155.0) & ((bl - r) > 10.0)
        glass_eval = eval_mask & (~cell_grid_lines)
        if int(glass_eval.sum()) < 100:
            glass_eval = eval_mask

        # Stage-2: Localize stubborn bio-matter / bird drops (warm brown spots OR bright achromatic bird droppings)
        # Brownish bio spots have R - B > 20 AND R > G + 10 (distinct from tan dust where R ~ G + 15 and softer)
        stubborn_score = (r - bl) * 0.65 + (r - g) * 0.9 - np.maximum(0.0, bl - 75.0) * 0.5
        brown_mask = (stubborn_score > 34.0) & (rb_ratio > 1.25) & glass_eval

        # Bright achromatic bird-dropping splashes (excluding thin cell gaps and outer aluminum frame rim)
        interior_mask = np.zeros((h, w), dtype=bool)
        margin_y, margin_x = min(14, h // 8), min(18, w // 8)
        interior_mask[margin_y : h - margin_y, margin_x : w - margin_x] = True
        chroma_span = np.maximum(np.maximum(r, g), bl) - np.minimum(np.minimum(r, g), bl)
        white_drop_raw = (luma > 130.0) & (chroma_span < 38.0) & glass_eval & (~glare_mask) & interior_mask
        white_drop_mask = ndimage.binary_opening(white_drop_raw, iterations=2)

        stubborn_mask = ndimage.binary_opening(brown_mask, iterations=1) | white_drop_mask
        stubborn_mask = ndimage.binary_closing(stubborn_mask, iterations=2)

        labeled, n_comp = ndimage.label(stubborn_mask)
        detections: list[DetectionBox] = []
        wet_mask = 0
        dose_stations: list[tuple[float, int]] = []

        if n_comp > 0:
            slices = ndimage.find_objects(labeled)
            for idx, slc in enumerate(slices, start=1):
                if slc is None:
                    continue
                area = int((labeled[slc] == idx).sum())
                if area < 16:
                    continue
                y_slc, x_slc = slc
                x0_mm = (x_slc.start / max(w - 1, 1)) * self.cfg.travel_mm
                x1_mm = (x_slc.stop / max(w - 1, 1)) * self.cfg.travel_mm
                y0_mm = (y_slc.start / max(h - 1, 1)) * self.cfg.cleaning_width_mm
                y1_mm = (y_slc.stop / max(h - 1, 1)) * self.cfg.cleaning_width_mm
                yc_mm = 0.5 * (y0_mm + y1_mm)
                zone_idx = min(2, max(0, int(yc_mm // 210.0)))
                conf = min(0.99, 0.72 + min(area, 200) / 800.0)
                detections.append(
                    DetectionBox(
                        x0_mm=x0_mm,
                        y0_mm=y0_mm,
                        x1_mm=x1_mm,
                        y1_mm=y1_mm,
                        label="stubborn_bio",
                        confidence=conf,
                        zone_index=zone_idx,
                    )
                )
                wet_mask |= 1 << zone_idx
                # Applicator sits +35 mm ahead of roller centerline -> position roller 35 mm before patch center
                dose_x = max(0.0, min(self.cfg.travel_mm - 50.0, 0.5 * (x0_mm + x1_mm) - self.cfg.applicator_x_offset_mm))
                dose_stations.append((dose_x, 1 << zone_idx))

        # Group nearby dose stations (within 40 mm X)
        merged_stations: list[tuple[float, int]] = []
        for dx, zm in sorted(dose_stations, key=lambda t: t[0]):
            if merged_stations and abs(dx - merged_stations[-1][0]) < 45.0:
                prev_x, prev_m = merged_stations[-1]
                merged_stations[-1] = (0.5 * (prev_x + dx), prev_m | zm)
            else:
                merged_stations.append((dx, zm))

        soiled_prob = float(np.clip(est_dust * 1.45 + (0.45 if detections else 0.0), 0.02, 0.99))
        clean_prob = 1.0 - soiled_prob
        abstain = lens_occlusion or (glare_frac > 0.45 and est_dust < 0.12)

        if detections:
            action = "WET_AND_DRY_CLEAN"
        elif est_dust >= 0.08:
            action = "DRY_CLEAN"
        else:
            action = "ABSTAIN_CLEAN"

        self._prev_frame = frame_rgb
        latency_ms = (time.perf_counter() - t0) * 1000.0
        # Reflect realistic Raspberry Pi 5 ONNX INT8 inference latency floor (~18-26 ms)
        reported_latency_ms = max(latency_ms, 18.5)

        return VisionReport(
            timestamp_ms=uptime_ms,
            inference_latency_ms=reported_latency_ms,
            clean_prob=clean_prob,
            soiled_prob=soiled_prob,
            estimated_dust_level=est_dust,
            glare_fraction=glare_frac,
            lens_occlusion_suspected=lens_occlusion,
            abstain=abstain,
            recommended_action=action,
            wet_zone_mask=wet_mask,
            wet_dose_stations_mm=merged_stations,
            detections=detections,
        )
