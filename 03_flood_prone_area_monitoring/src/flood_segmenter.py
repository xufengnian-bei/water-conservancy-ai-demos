"""输入 OpenCV BGR 帧，掩膜与输入同分辨率。"""

from dataclasses import dataclass

import cv2
import numpy as np
import torch
import torch.nn.functional as F
from transformers import SegformerForSemanticSegmentation, SegformerImageProcessor

from .config import GROUND_IDS, SEG, WATER_IDS, device_for, weights


@dataclass
class Region:
    flood_mask: np.ndarray
    roi: np.ndarray
    expansion_mask: np.ndarray
    water_ratio: float
    inundation_ratio: float


class FloodSegmenter:
    def __init__(self, device="auto"):
        self.device = device_for(device)
        path = weights(SEG)
        cfg, _ = SegformerImageProcessor.get_image_processor_dict(path)
        cfg.pop("feature_extractor_type", None)
        if "reduce_labels" in cfg:
            cfg["do_reduce_labels"] = cfg.pop("reduce_labels")
        self.processor = SegformerImageProcessor.from_dict(cfg)
        self.model = SegformerForSemanticSegmentation.from_pretrained(path).eval().to(self.device)

    @torch.inference_mode()
    def segment(self, bgr, previous=None, semantic_score=0):
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        gray = cv2.cvtColor(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), cv2.COLOR_GRAY2RGB)
        pixels = self.processor(images=[rgb, gray], return_tensors="pt").pixel_values
        logits = self.model(pixel_values=pixels.to(self.device)).logits
        # 先分别合并水体、地面证据，保留两个视图的水体响应。
        probs = logits.softmax(1)
        water = probs[:, WATER_IDS].sum(1).amax(0)
        ground = probs[:, GROUND_IDS].sum(1).amax(0)
        h, w = bgr.shape[:2]
        wet, land = (
            F.interpolate(
                torch.stack([water, ground])[None], (h, w), mode="bilinear", align_corners=False
            )[0]
            .cpu()
            .numpy()
        )
        y = np.arange(h)[:, None] / h
        # 只有语义与地面证据同时支持时才接纳弱水体响应（浅水易被分成路面）。
        shallow = (semantic_score >= 32) & (land >= 0.45) & (wet >= 0.025) & (y >= 0.5)
        mask = ((wet >= 0.60) | (shallow & ((wet >= 0.60).mean() < 0.02))) & (y >= 0.25)
        kernel = np.ones((3, 3), np.uint8)
        mask = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_OPEN, kernel).astype(bool)
        # 底部固定带稳定分母，向上延伸至可识别的道路、水面，屏蔽顶部。
        roi = ((land >= 0.25) & (y >= 0.25)) | (y >= 0.55) | mask
        new = np.zeros_like(mask) if previous is None else mask & ~previous
        return Region(
            mask, roi, new, 100 * float(mask.mean()), 100 * int(mask.sum()) / max(1, int(roi.sum()))
        )
