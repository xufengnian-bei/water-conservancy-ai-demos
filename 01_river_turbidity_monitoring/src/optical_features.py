"""水色光学指标与经验性逐像素响应，不能替代浊度计。"""

import cv2
import numpy as np

# Wernand et al. (2013), Table 3, https://doi.org/10.5194/os-9-477-2013
# 相邻 FU 标准水色在 CIE xy 平面的色调角分界。
FU_BOUNDARIES = np.array(
    [
        227.68,
        219.27,
        205.19,
        189.20,
        165.71,
        133.96,
        109.85,
        95.14,
        83.38,
        74.62,
        69.60,
        67.93,
        65.98,
        63.35,
        60.37,
        56.64,
        52.09,
        46.75,
        41.82,
        36.98,
    ]
)


def forel_ule(mean_rgb: np.ndarray) -> int:
    """平均 sRGB 近似还原线性 RGB，经 CIE XYZ 计算水色色调角。"""
    srgb = mean_rgb / 255.0
    linear = np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)
    xyz = (
        np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
        @ linear
    )
    x, y, _ = xyz / max(xyz.sum(), 1e-9)
    angle = np.degrees(np.arctan2(y - 1 / 3, x - 1 / 3)) % 360
    return int(np.count_nonzero(angle <= FU_BOUNDARIES)) + 1


def _unit(values, low, high):
    return np.clip((values - low) / (high - low), 0, 1)


def analyze_optics(rgb: np.ndarray, mask: np.ndarray) -> tuple[dict, np.ndarray]:
    """只对有效水体像素计算，返回可序列化指标与原尺寸 0–100 浮点图。"""
    pixels = rgb[mask].astype(np.float32)
    if len(pixels) == 0:
        raise ValueError("无有效水体像素")
    lab = cv2.cvtColor((pixels / 255).reshape(-1, 1, 3), cv2.COLOR_RGB2LAB).reshape(-1, 3)
    red, green, blue = pixels.T
    ndsi = (red - blue) / (red + blue + 1e-6)
    # 对低蓝、低绿像素设置一个灰度级的分母下限，避免极端比值主导响应。
    rb = red / np.maximum(blue, 1)
    rg = red / np.maximum(green, 1)
    response = (
        42 * _unit(ndsi, -0.37, 0.46)
        + 36 * _unit(lab[:, 2], -10, 43)
        + 14 * _unit(rg, 0.48, 1.40)
        + 8 * _unit(rb, 0.48, 2.30)
    )
    heat = np.zeros(mask.shape, dtype=np.float32)
    heat[mask] = response
    lightness, a, b = lab.mean(axis=0, dtype=np.float64)
    metrics = {
        "L*": float(lightness),
        "a*": float(a),
        "b*": float(b),
        "red_blue": float(rb.mean()),
        "red_green": float(rg.mean()),
        "ndsi": float(ndsi.mean()),
        "fui": forel_ule(pixels.mean(axis=0, dtype=np.float64)),
        "optical_score": float(response.mean()),
    }
    return {k: round(v, 4) for k, v in metrics.items()}, heat
