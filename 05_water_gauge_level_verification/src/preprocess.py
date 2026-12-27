"""All image interfaces use RGB uint8, with y increasing downwards."""

import cv2
import numpy as np


def enhance(image):
    if image is None or image.dtype != np.uint8 or image.ndim != 3 or image.shape[2] != 3:
        raise ValueError("需要 RGB 8 位图像")
    luma = float(cv2.cvtColor(image, cv2.COLOR_RGB2GRAY).mean())
    if luma >= 48:
        return image, luma
    denoised = cv2.bilateralFilter(image, 5, 18, 3)
    gamma = np.clip(np.log(0.38) / np.log(max(luma, 1) / 255), 0.36, 0.85)
    lut = np.round(255 * (np.arange(256) / 255) ** gamma).astype(np.uint8)
    lab = cv2.cvtColor(cv2.LUT(denoised, lut), cv2.COLOR_RGB2LAB)
    clahe = cv2.createCLAHE(clipLimit=1.2 + (48 - luma) / 40, tileGridSize=(10, 8))
    lab[:, :, 0] = clahe.apply(lab[:, :, 0])
    return cv2.cvtColor(lab, cv2.COLOR_LAB2RGB), luma


def robust_rows(values, width=7):
    """Horizontal median projection followed by a vertical median filter."""
    series = np.median(values, axis=1)
    return np.median(
        np.lib.stride_tricks.sliding_window_view(np.pad(series, width // 2, mode="edge"), width),
        axis=1,
    )
