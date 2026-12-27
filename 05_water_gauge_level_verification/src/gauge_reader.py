from dataclasses import dataclass
from math import isfinite

import cv2
import numpy as np
import torch
from transformers import SegformerForSemanticSegmentation, SegformerImageProcessor

from .preprocess import robust_rows

MODEL = "nvidia/segformer-b0-finetuned-ade-512-512"
REVISION = "489d5cd81a0b59fab9b7ea758d3548ebe99677da"


@dataclass(frozen=True)
class Calibration:
    left: int
    right: int
    ref_y: float
    ref_m: float
    px_per_cm: float
    mode: str = "staff"
    zero_m: float = 0

    def __post_init__(self):
        if (
            self.mode not in ("staff", "alternating", "virtual", "meniscus")
            or not all(map(isfinite, (self.ref_y, self.ref_m, self.px_per_cm, self.zero_m)))
            or self.px_per_cm <= 0
            or self.left < 0
            or self.right - self.left < 8
        ):
            raise ValueError("请检查走廊、标定基准及正比例尺")

    @classmethod
    def two_points(cls, left, right, y1, m1, y2, m2, **kwargs):
        if m1 == m2:
            raise ValueError("两点高程不能相同")
        return cls(left, right, y1, m1, (y2 - y1) / (100 * (m1 - m2)), **kwargs)

    def elevation(self, y):
        return self.ref_m + (self.ref_y - y) / (100 * self.px_per_cm)


class GaugeReader:
    def __init__(self, device="cuda"):
        self.device = torch.device(device)
        opts = {"revision": REVISION, "local_files_only": True}
        config, _ = SegformerImageProcessor.get_image_processor_dict(MODEL, **opts)
        config.pop("feature_extractor_type", None)
        config["do_reduce_labels"] = config.pop("reduce_labels", True)
        self.processor = SegformerImageProcessor.from_dict(config)
        self.model = (
            SegformerForSemanticSegmentation.from_pretrained(MODEL, **opts).eval().to(self.device)
        )
        self.ids = [
            self.model.config.label2id[k]
            for k in ["water", "river", "sea", "lake", "swimming pool", "waterfall"]
        ]

    @torch.inference_mode()
    def segment(self, rgb):
        gray = cv2.cvtColor(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), cv2.COLOR_GRAY2RGB)
        inputs = self.processor(images=[rgb, gray], return_tensors="pt").pixel_values
        logits = self.model(inputs.to(self.device)).logits
        prob = logits.softmax(1)[:, self.ids].sum(1).amax(0)
        return cv2.resize(prob.cpu().numpy(), rgb.shape[1::-1])


def pitch_px(strip, scale, period_cm=2):
    """Measure the stripe repeat across narrow columns, rejecting weak matches."""
    if not 2 <= scale * period_cm <= len(strip) / 2:
        return None
    traces = cv2.resize(strip.astype("float32"), (20, len(strip)), interpolation=cv2.INTER_AREA)
    traces -= cv2.blur(traces, (1, max(3, round(period_cm * scale))))
    lags = np.arange(
        max(2, round(0.90 * period_cm * scale)),
        min(len(strip) // 2, round(1.1 * period_cm * scale) + 1),
    )
    if not len(lags):
        return None
    scores = []
    for lag in lags:
        a, b = traces[:-lag], traces[lag:]
        corr = (a * b).mean(0) / np.sqrt((a * a).mean(0) * (b * b).mean(0) + 1)
        scores.append(np.sort(corr)[-4:].mean())
    if max(scores) < 0.55:
        return None
    return float(lags[np.argmax(scores)] * 5 / period_cm)


def locate(rgb, water, cal):
    h, w = water.shape
    a, b = cal.left, cal.right
    if b > w or not 0 <= cal.ref_y < h:
        raise ValueError("标定超出画面")
    strip = rgb[:, a:b]
    gray = cv2.cvtColor(strip, cv2.COLOR_RGB2GRAY)
    # The semantic boundary is coarse. Evaluate persistent support below each candidate.
    wet = robust_rows(water[:, a:b])
    if wet.max() < 0.01:
        # A wide staff can hide the water. Pool support from both adjoining banks.
        margin = b - a
        wet = np.maximum(wet, np.percentile(water[:, max(0, a - margin) : b + margin], 85, axis=1))
    if wet.max() < 0.01:
        raise ValueError("走廊未见可靠水体，请检查画面或标定位置")
    support = float(wet.max())
    wet = wet / support
    radius = max(6, min(h // 10, round(cal.px_per_cm * 4)))

    def contrast(x):
        smoothed = cv2.blur(x.astype("float32")[:, None], (1, radius))[:, 0]
        return np.roll(smoothed, -radius // 2) - np.roll(smoothed, radius // 2)

    prior = contrast(wet)
    if cal.mode == "virtual":
        # A wet wall loses chroma and texture at the water interface.
        sat = robust_rows(cv2.cvtColor(strip, cv2.COLOR_RGB2HSV)[:, :, 1])
        score = -contrast(sat) / 50 + prior
    elif cal.mode == "alternating":
        # Both light and dark cells retain strong chroma on yellow/black boards.
        sat = robust_rows(cv2.cvtColor(strip, cv2.COLOR_RGB2HSV)[:, :, 1])
        score = -contrast(sat) / 160 + 0.4 * prior
    elif cal.mode == "meniscus":
        # A narrow bright meniscus can persist below a stained or submerged scale.
        lum = robust_rows(gray, 3)
        score = (lum - cv2.blur(lum[:, None], (1, 17))[:, 0]) / 40 + prior
        score[wet < 0.15] = -np.inf
    else:
        hue, sat, val = cv2.split(cv2.cvtColor(strip, cv2.COLOR_RGB2HSV))
        ink = ((hue < 36) | (hue > 165) | ((hue > 90) & (hue < 135))) & (sat > 105) & (val > 95)
        paper = (sat < 64) & (val > max(130, np.percentile(val, 90) * 0.73))
        colors = ink | paper
        paint = cv2.morphologyEx(colors.astype("uint8"), cv2.MORPH_OPEN, np.ones((5, 3), np.uint8))
        # Median of per-column endpoints rejects isolated spray and black tick gaps.
        rows = np.arange(h)[:, None]
        endpoints = (paint * rows).max(0)
        valid = endpoints[(endpoints > 0) & (endpoints < h - 1)]
        if len(valid) < (b - a) * 0.25:
            raise ValueError("尺面纹理不足")
        center = np.median(valid)
        # The tick repeat defines the spatial tolerance of this boundary estimate.
        unit = pitch_px(gray[: int(center)], cal.px_per_cm)
        spread = 0.8 * unit if unit else radius
        score = np.exp(-0.5 * ((np.arange(h) - center) / spread) ** 2) + 0.28 * prior
    score[:radius] = score[-radius:] = -np.inf
    y = int(np.argmax(score))
    if not np.isfinite(score[y]) or score[y] < 0.15:
        raise ValueError("无法可靠定位水线")
    pitch = (
        None
        if cal.mode == "virtual"
        else pitch_px(gray[:y], cal.px_per_cm, 20 if cal.mode == "alternating" else 2)
    )
    return {
        "waterline_y": y,
        "level_m": round(cal.elevation(y), 5),
        "reading_cm": round((cal.elevation(y) - cal.zero_m) * 100, 3),
        "e_unit_px": pitch,
        "e_ok": pitch is not None and pitch > 25,
        "water_support": round(support, 4),
    }
