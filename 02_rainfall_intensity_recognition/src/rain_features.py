"""OpenCV BGR 三帧窗。像素响应按 8 bit 灰度计算，密度以百分数输出。"""

import cv2
import numpy as np


def _line(dx):
    kernel = np.zeros((9, 9), np.float32)
    cv2.line(kernel, (4 - dx, 0), (4 + dx, 8), 1)
    return kernel / kernel.sum()


LINES = tuple(_line(dx) for dx in (-1, 0, 1))


def extract(previous, current, following):
    if not previous.shape == current.shape == following.shape:
        raise ValueError("三帧分辨率不一致")
    before, gray, after = [
        cv2.cvtColor(f, cv2.COLOR_BGR2GRAY).astype(np.float32)
        for f in (previous, current, following)
    ]
    # 两邻帧的中位数即均值。抑制曝光漂移与持续运动边缘。
    diff = gray - (before + after) * 0.5
    diff -= diff.mean()
    residual = np.maximum(diff - 0.35 * np.abs(before - after), 0)
    along = np.maximum.reduce([cv2.filter2D(residual, -1, k) for k in LINES])
    across = cv2.blur(residual, (9, 1))
    mask = (residual > 6) & (along > 4) & (along > 1.35 * across)
    # 以局部暗通道、局部标准差构造无量纲雾化代理。
    dark = cv2.erode(current.min(axis=2), np.ones((15, 15), np.uint8))
    var = cv2.blur(gray * gray, (15, 15)) - cv2.blur(gray, (15, 15)) ** 2
    haze = np.mean(dark / 255 * np.exp(-np.sqrt(np.maximum(var, 0)) / 32))
    return {
        "streak_density": 100 * float(mask.mean()),
        "streak_intensity": float(residual[mask].mean()) if mask.any() else 0.0,
        "temporal_energy": float(np.abs(diff).clip(0, 40).mean()),
        "visibility_haze": float(haze),
    }, mask


def physical_score(features):
    density = features["streak_density"]
    energy = features["temporal_energy"]
    strength = features["streak_intensity"]
    haze = features["visibility_haze"]
    evidence = np.log1p(density * 10) + 0.28 * np.log1p(energy)
    return float(np.clip(evidence * (20 + min(6, strength / 5) + haze * 8), 0, 100))
