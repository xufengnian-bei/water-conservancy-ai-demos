import cv2
import numpy as np

COLORS = [(21, 128, 61), (194, 65, 12), (185, 28, 28)]


def overlay(rgb, mask, boxes, grade):
    out = rgb.copy()
    color = COLORS[grade]
    out[mask] = np.rint(0.75 * rgb[mask] + 0.25 * np.array(color))
    thickness = max(2, round(rgb.shape[1] / 420))
    for x, y, w, h in boxes:
        end = (x + w - 1, y + h - 1)
        cv2.rectangle(out, (x, y), end, (255, 255, 255), thickness + 2)
        cv2.rectangle(out, (x, y), end, color, thickness)
        label = f"{w} x {h} px"
        scale = thickness * 0.24
        (tw, th), base = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, scale, thickness - 1)
        tx = max(0, min(x, rgb.shape[1] - tw - 14))
        ty = y if y >= th + base + 10 else y + th + base + 10
        cv2.rectangle(out, (tx, ty - th - base - 10), (tx + tw + 14, ty), color, -1)
        cv2.putText(
            out,
            label,
            (tx + 7, ty - base - 5),
            cv2.FONT_HERSHEY_SIMPLEX,
            scale,
            (255, 255, 255),
            thickness - 1,
            cv2.LINE_AA,
        )
    return out
