"""以原图像素为单位提取连通域，批量进行 CLIP 零样本判读。"""

import cv2
import numpy as np
import torch
import torch.nn.functional as F
from transformers import CLIPModel, CLIPProcessor

MODEL = "openai/clip-vit-base-patch32"
LABELS = ("水葫芦", "水生植物", "塑料垃圾")
PROMPTS = (
    (
        "a clump of floating water hyacinths in a river",
        "invasive water hyacinth weeds floating on water",
        "a floating island of lush green water hyacinth plants",
    ),
    (
        "water lilies and flat lily pads on a river",
        "floating aquatic plants, duckweed and algae on water",
        "floating leaves, branches and twigs in the water",
    ),
    (
        "a discarded plastic bottle floating in a river",
        "white plastic bags and trash in the water",
        "floating plastic garbage polluting a river",
    ),
    (
        "sunlight and reflections on rippling water",
        "a calm river with waves and shadows",
        "a reflection of trees and sky in the water",
    ),
    ("boats on a river", "a grassy bank with tall reeds and trees", "buildings on a riverbank"),
)


def candidates(rgb, water, roi):
    """按显著像素数排序，上限 32 个。高亮近岸遮挡会就地扩展 roi。"""
    if not roi.any():
        return []
    smooth = cv2.GaussianBlur(rgb, (5, 5), 0)
    r, g, b = cv2.split(smooth.astype(np.int16))
    gray = cv2.cvtColor(smooth, cv2.COLOR_RGB2GRAY)
    mean = cv2.mean(smooth, mask=water.astype(np.uint8))[:3]
    diff = np.max(cv2.absdiff(smooth, (*mean, 0)), axis=2)
    local = cv2.absdiff(gray, cv2.blur(gray, (39, 39)))
    exg = 2 * g - r - b
    green = (exg > 27) & (g > b + 18) & (g > r - 9) & (g > 64) & ((gray > 75) | (local > 8))
    bright = (gray > max(145, sum(mean) / 3 + 35)) & (diff > 35) & (b - r < 13) & (abs(g - r) < 26)
    color = (np.maximum(r, b) - g > 48) & (diff > 60) & (local > 12)
    residual = (diff > 70) & (local > 36) & (gray > 120)
    # 高亮遮挡物与水面接触，且下缘有水域支撑时，纳入近岸 ROI。
    contours, _ = cv2.findContours(
        bright.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        if min(w, h) < 48 or h > rgb.shape[0] * 0.25 or w > rgb.shape[1] * 0.65:
            continue
        part = np.s_[y : y + h, x : x + w]
        below = water[y + h : y + h + 60, x : x + w]
        if below.size and below.mean() > 0.25 and roi[part].mean() > 0.1:
            roi[part] |= bright[part]
    found = []
    for is_green, mask in [(True, green), (False, bright | color | (residual & ~green))]:
        raw = (mask & roi).astype(np.uint8)
        regions = cv2.morphologyEx(raw, cv2.MORPH_CLOSE, np.ones((13, 13), np.uint8))
        regions[~roi] = 0
        count, labels, stats, _ = cv2.connectedComponentsWithStats(regions)
        for k in range(1, count):
            x, y, w, h, area = map(int, stats[k])
            if min(w, h) < 48 or area < 500 or area < 0.12 * w * h:
                continue
            loc = np.s_[y : y + h, x : x + w]
            patch = (labels[loc] == k) & (raw[loc] > 0)
            if patch.sum() < max(350, 0.16 * w * h) or local[loc][patch].mean() < 6:
                continue
            pad = int(max(w, h) * 0.18)
            crop = rgb[max(0, y - pad) : y + h + pad, max(0, x - pad) : x + w + pad]
            found.append(((x, y, w, h), patch, cv2.resize(crop, (224, 224)), is_green))
    return sorted(found, key=lambda c: -c[1].sum())[:32]


class DebrisDetector:
    @torch.inference_mode()
    def __init__(self, device="cuda", offline=True):
        self.net = CLIPModel.from_pretrained(MODEL, local_files_only=offline).eval().to(device)
        self.processor = CLIPProcessor.from_pretrained(
            MODEL, local_files_only=offline, use_fast=False
        )
        texts = self.processor(text=sum(PROMPTS, ()), padding=True, return_tensors="pt").to(device)
        embeddings = F.normalize(self.net.get_text_features(**texts), dim=-1)
        self.features = F.normalize(
            embeddings.reshape(len(PROMPTS), -1, embeddings.shape[-1]).mean(1), dim=-1
        )

    @torch.inference_mode()
    def scores(self, objects):
        crops = [o[2] for o in objects]
        pixels = self.processor(images=crops, return_tensors="pt").pixel_values.to(self.net.device)
        visual = F.normalize(self.net.get_image_features(pixel_values=pixels), dim=-1)
        return (self.net.logit_scale.exp() * visual @ self.features.T).softmax(-1).cpu().numpy()

    def predict(self, rgb, water, roi):
        objects = candidates(rgb, water, roi)
        covered = np.zeros_like(roi)
        detections = []
        if objects:
            for (box, mask, _, veg), scores in zip(objects, self.scores(objects)):
                k = int(scores.argmax())
                x, y, w, h = box
                # 光谱与语义须一致，排除倒影、船只和稀疏岸草。
                if k >= len(LABELS) or scores[k] < 0.60:
                    continue
                if veg != (LABELS[k] in ("水葫芦", "水生植物")):
                    continue
                if veg and mask.mean() < 0.20:
                    continue
                covered[y : y + h, x : x + w] |= mask
                detections.append(
                    {
                        "label": LABELS[k],
                        "confidence": round(float(scores[k]), 4),
                        "bbox": box,
                        "small": max(w, h) <= 96,
                        "pixels": int(mask.sum()),
                    }
                )
        return detections, covered
