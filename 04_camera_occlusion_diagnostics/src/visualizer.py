"""橙色填充为局部候选区，红框为整帧异常。"""

import cv2
import numpy as np


def overlay(frame, mask, fault):
    out = frame.copy()
    if mask.any():
        tint = np.full_like(frame, (12, 95, 230))
        out[mask] = cv2.addWeighted(frame, 0.53, tint, 0.47, 0)[mask]
        edge = cv2.morphologyEx(mask.astype("uint8"), cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
        out[edge > 0] = (62, 197, 255)
    elif fault != "正常":
        h, w = frame.shape[:2]
        cv2.rectangle(out, (3, 3), (w - 4, h - 4), (28, 28, 185), max(2, w // 140))
    return out
