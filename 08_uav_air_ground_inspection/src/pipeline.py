"""统一实拍、Gradio 上传和验证集的入口。"""

import json
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
import torch
from PIL import Image, ImageOps

from .mission_report import mission
from .uav_detector import UAVDetector

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
REAL = SAMPLES / "real"
CATALOG = json.loads((SAMPLES / "catalog.json").read_text())


def sample(row):
    return Image.open(
        REAL / (row["id"] + (".png" if row["mode"] == "thermal" else ".jpg"))
    ).convert("RGB")


def overlay(image, mask, report, boxes=True):
    rgb = np.array(image)
    thermal = report["mode"] == "thermal"
    if thermal:
        rgb[mask] = [255, 134, 36]
    else:
        rgb[mask] = 0.82 * rgb[mask] + 0.18 * np.array([21, 94, 239])
    if boxes:
        for i, target in enumerate(report["targets"], 1):
            x, y, w, h = target["bbox"]
            color = (255, 196, 45) if thermal else (255, 255, 255)
            cv2.rectangle(rgb, (x, y), (x + w - 1, y + h - 1), (11, 18, 32), 5)
            cv2.rectangle(rgb, (x, y), (x + w - 1, y + h - 1), color, 2)
            origin = (x, max(19, y - 5))
            for thickness, ink in [(4, (11, 18, 32)), (1, color)]:
                cv2.putText(
                    rgb,
                    f"{i:02d} / {h}px",
                    origin,
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    ink,
                    thickness,
                    cv2.LINE_AA,
                )
    return Image.fromarray(rgb)


class Pipeline:
    def __init__(self, device="cuda"):
        self.detector = UAVDetector(device)

    def run(self, image, mode, index=0):
        image = ImageOps.exif_transpose(image).convert("RGB")
        device = self.detector.device
        if device.type == "cuda":
            torch.cuda.synchronize(device)
        start = perf_counter()
        targets, mask = self.detector.detect(image, mode)
        if device.type == "cuda":
            torch.cuda.synchronize(device)
        elapsed = round((perf_counter() - start) * 1000, 2)
        report = mission(mode, index, targets)
        report.update(width=image.width, height=image.height, elapsed_ms=elapsed)
        return report, overlay(image, mask, report), overlay(image, mask, report, False)
