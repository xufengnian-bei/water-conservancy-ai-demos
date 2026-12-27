"""RGB 画面 → ADE20K 水域语义与白沫连通域（原图坐标，右下界开放）。"""

import cv2
import numpy as np
import torch
from transformers import SegformerForSemanticSegmentation, SegformerImageProcessor

MODEL = "nvidia/segformer-b0-finetuned-ade-512-512"
MIN_SIDE = 48
WATER = (21, 60, 113)


def components(binary):
    count, labels, stats, _ = cv2.connectedComponentsWithStats(binary.astype(np.uint8))
    keep = np.zeros(count, bool)
    boxes = []
    largest = max((a for x, y, w, h, a in stats[1:] if min(w, h) >= MIN_SIDE), default=0)
    for idx, (x, y, w, h, area) in enumerate(stats[1:].tolist(), start=1):
        if min(w, h) >= MIN_SIDE and area >= max(0.12 * w * h, 0.10 * largest):
            boxes.append([x, y, w, h])
            keep[idx] = True
    return sorted(boxes, key=lambda b: -b[2] * b[3]), keep[labels]


class SpillwayDetector:
    def __init__(self, device, offline=True):
        # 缓存使用旧版 FeatureExtractor 配置。标签偏移只作用于训练标注。
        cfg, _ = SegformerImageProcessor.get_image_processor_dict(MODEL, local_files_only=offline)
        cfg.pop("feature_extractor_type", None)
        if "reduce_labels" in cfg:
            cfg["do_reduce_labels"] = cfg.pop("reduce_labels")
        self.pre = SegformerImageProcessor.from_dict(cfg)
        self.model = (
            SegformerForSemanticSegmentation.from_pretrained(MODEL, local_files_only=offline)
            .eval()
            .to(device)
        )

    @torch.inference_mode()
    def detect(self, rgb):
        h, w = rgb.shape[:2]
        pixels = self.pre(images=rgb, return_tensors="pt").pixel_values.to(self.model.device)
        scores = self.model(pixel_values=pixels).logits.float().softmax(dim=1)[0]
        prob = scores[list(WATER)].sum(0).cpu().numpy()
        water = cv2.resize(prob, (w, h)) >= 0.18
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        sat = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)[:, :, 1]
        local = gray.astype(np.float32)
        mean = cv2.blur(local, (15, 15))
        variance = cv2.blur(local * local, (15, 15)) - mean * mean
        foam = (
            water
            & (gray >= 160)
            & (sat <= 75)
            & (rgb[:, :, 2].astype(np.int16) >= rgb[:, :, 0].astype(np.int16) - 12)
            & ((variance > 12) | (gray >= 205))
        )
        k = max(3, min(h, w) // 60) | 1
        closed = cv2.morphologyEx(foam.astype("uint8"), cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))
        clean = cv2.morphologyEx(closed, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        boxes, mask = components(clean)
        coverage = np.zeros_like(mask)
        for x, y, bw, bh in boxes:
            coverage[y : y + bh, x : x + bw] = True
        return mask, {
            "boxes": boxes,
            "box_ratio": float(coverage.mean()),
            "foam_ratio": float((foam & mask).mean()),
            "water_ratio": float(water.mean()),
        }
