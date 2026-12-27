"""Reference pixels below are for scoring and constructing the drill only."""

from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from src.gauge_reader import Calibration

REAL = Path(__file__).resolve().parents[1] / "samples" / "real"
K = Calibration.two_points(647, 1010, 380, 6.4, 627, 6.3)
M = Calibration.two_points(901, 989, 278, 5.0, 658, 4.4, mode="alternating")
G = Calibration.two_points(918, 1115, 304, 1.2, 613, 1.0, mode="meniscus")
V = Calibration(
    600,
    1260,
    (1560 + 278 * 1238 / 1080 - 1875) * 1080 / 774,
    5.0,
    M.px_per_cm * 1238 / 774,
    "virtual",
)
CASES = {
    "day": ("日间", "kollau", (0, 2785, 3888, 4972), K, 790),
    "splash": ("抗水花", "mulde", (200, 1560, 2400, 2798), M, 695),
    "night": ("夜间低照度", "kollau", (0, 2785, 3888, 4972), K, 790),
    "virtual": ("虚拟水尺", "mulde", (1360, 1875, 2736, 2649), V, 650),
    "blue": ("蓝白条尺", "giessen", (0, 1230, 2128, 2427), G, 826),
}


def darken(image, seed=5):
    noise = np.random.default_rng(seed).normal(0, 1.6, image.shape[:2]).astype("float32")
    return np.clip(image * 0.18 + noise[:, :, None], 0, 255).astype("uint8")


def frame(key):
    _, name, box, _, _ = CASES[key]
    with Image.open(REAL / (name + ".jpg")) as image:
        rgb = np.asarray(
            ImageOps.exif_transpose(image).crop(box).resize((1920, 1080), Image.Resampling.LANCZOS)
        )
    return darken(rgb) if key == "night" else rgb


def series_frames():
    """Raise the foreground water layer against a fixed staff. No inference data is used."""
    original = frame("day")
    h, w = original.shape[:2]
    # Trace the photographed contact curve only for compositing.
    xs = np.array([0, 635, 650, 720, 830, 905, 1005, 1025, w])
    ys = np.array([880, 890, 887, 858, 790, 738, 658, 650, 650])
    boundary = np.interp(np.arange(w), xs, ys)
    y = np.arange(h)[:, None]
    for hour in range(24):
        rise_cm = (
            1.5 + 1.35 * np.cos((hour + 2) * np.pi / 6) + 10 * np.exp(-(((hour - 14) / 4) ** 2))
        )
        shift = round(rise_cm * K.px_per_cm)
        # Stretch only the lower water region to avoid wrapping pixels at the bottom.
        src_y = np.minimum(y + shift, h - 1 - (h - 1 - y) * 0.52)
        staff = np.minimum(np.arange(w) - 635, 1024 - np.arange(w))
        alpha = np.maximum(np.clip((src_y - boundary) / 6, 0, 1), np.clip(-staff / 15, 0, 1))
        alpha = alpha[:, :, None].astype("float32")
        water = original[np.rint(src_y[:, 0]).astype(int)]
        rgb = np.rint(original * (1 - alpha) + water * alpha).astype(np.uint8)
        if hour < 6 or hour >= 20:
            rgb = darken(rgb, 10 + hour)
        yield hour, rgb, K.elevation(CASES["day"][-1] - shift)
