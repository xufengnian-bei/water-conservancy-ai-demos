"""RGB 输入到帧结果，模型和文本嵌入常驻。"""

from time import perf_counter

import cv2
import numpy as np
import torch

from .debris_detector import DebrisDetector
from .water_roi import WaterROI


class Pipeline:
    def __init__(self, device="cuda", offline=True):
        cv2.setNumThreads(4)
        self.device = torch.device(device)
        self.roi = WaterROI(device, offline)
        self.detector = DebrisDetector(device, offline)

    def sync(self):
        if self.device.type == "cuda":
            torch.cuda.synchronize(self.device)

    def predict(self, rgb):
        if rgb.ndim != 3 or rgb.shape[2] != 3 or rgb.dtype != np.uint8:
            raise ValueError("需要 RGB uint8 图像")
        self.sync()
        t = perf_counter()
        water, roi = self.roi.predict(rgb)
        detections, covered = self.detector.predict(rgb, water, roi)
        area = int(roi.sum())
        result = {
            "width": rgb.shape[1],
            "height": rgb.shape[0],
            "detections": detections,
            "roi_pixels": area,
            "covered_pixels": int(covered.sum()),
            "coverage_pct": round(100 * int(covered.sum()) / area, 3) if area else None,
            "small_count": sum(d["small"] for d in detections),
        }
        self.sync()
        result["elapsed_ms"] = round((perf_counter() - t) * 1000, 2)
        return result, roi, covered


def visualize(rgb, roi, covered, detections):
    """生成水域叠图与局部候选像素密度图，框编号与明细表对应。"""
    overlay = rgb.copy()
    overlay[~roi] = (overlay[~roi] * 0.65).astype(np.uint8)
    overlay[roi] = (overlay[roi] * 0.85 + np.array([23, 100, 220]) * 0.15).astype(np.uint8)
    edges, _ = cv2.findContours(roi.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(overlay, edges, -1, (103, 177, 255), 2)
    scale = max(0.55, rgb.shape[1] / 1350)
    for i, d in enumerate(detections, 1):
        x, y, w, h = d["bbox"]
        color = (255, 204, 61)
        cv2.rectangle(overlay, (x, y), (x + w - 1, y + h - 1), color, 3)
        size = int(30 * scale)
        top = max(0, y - size)
        cv2.rectangle(overlay, (x, top), (x + size + 6, top + size), color, -1)
        cv2.putText(
            overlay,
            str(i),
            (x + 4, top + size - 5),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.75 * scale,
            (15, 30, 46),
            2,
            cv2.LINE_AA,
        )
    density = cv2.blur(covered.astype(np.float32), (65, 65))
    heat = cv2.applyColorMap((255 * density).astype(np.uint8), cv2.COLORMAP_TURBO)[:, :, ::-1]
    alpha = (np.minimum(density * 5, 0.8) * roi)[..., None]
    return overlay, (rgb * (1 - alpha) + heat * alpha).astype(np.uint8)
