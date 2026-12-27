"""SegFormer 语义水面定位、形态学清理与镜面反光过滤。"""

from dataclasses import dataclass

import cv2
import numpy as np
import torch
import torch.nn.functional as F
from transformers import SegformerForSemanticSegmentation, SegformerImageProcessor

from .config import WATER_IDS, Settings, model_path


@dataclass
class WaterRegion:
    mask: np.ndarray
    water_ratio: float
    glare_ratio: float
    fallback: bool
    note: str

    @property
    def sample_ratio(self) -> float:
        return float(self.mask.mean())


def fuse_views(logits: torch.Tensor, min_water: float) -> torch.Tensor:
    """灰度视图丢失水体时保留彩色预测，其余情况维持双视图融合。"""
    labels = logits.argmax(dim=1)
    water_ids = labels.new_tensor(WATER_IDS)
    coverage = torch.isin(labels, water_ids).float().mean(dim=(1, 2))
    # 透明浅滩去色后容易与砾石岸坡混淆。使用与兜底相同的有效水面阈值。
    use_rgb = (coverage[0] >= min_water) & (coverage[1] < min_water)
    return torch.where(use_rgb, logits[:1], logits.mean(0, keepdim=True))


def _trim_bank(rgb: np.ndarray, water: np.ndarray) -> np.ndarray:
    """只允许 GrabCut 在水岸交界的窄带内剔除岸坡和碎石。"""
    h, w = water.shape
    scale = min(1.0, 480 / max(h, w))
    size = round(w * scale), round(h * scale)
    if min(size) < 32:
        return water
    small = cv2.resize(water.astype(np.uint8), size, interpolation=cv2.INTER_NEAREST)
    radius = round(min(size) * 0.05)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (radius * 2 + 1,) * 2)
    core = cv2.erode(small, kernel)
    # 纯水面特写、极窄河道等场景可能没有足够的前景或背景种子。
    if core.sum() < 16 or np.count_nonzero(small == 0) < 16:
        return water
    view = cv2.resize(rgb, size, interpolation=cv2.INTER_AREA)
    labels = np.where(small, cv2.GC_PR_FGD, cv2.GC_BGD).astype(np.uint8)
    labels[core > 0] = cv2.GC_FGD
    cv2.setRNGSeed(0)  # 固定当前线程中 GrabCut 的聚类初始化
    cv2.grabCut(view, labels, None, None, None, 2, cv2.GC_INIT_WITH_MASK)
    retained = cv2.resize((labels % 2).astype(np.float32), (w, h)) >= 0.5
    return water & retained


def refine_water(rgb: np.ndarray, semantic: np.ndarray, min_water: float) -> WaterRegion:
    """分别保留语义水面占比和有效采样占比，中心兜底不能虚增水体占比。"""
    h, w = semantic.shape
    radius = max(1, round(min(h, w) / 320))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (radius * 2 + 1,) * 2)
    water = cv2.morphologyEx(semantic.astype(np.uint8), cv2.MORPH_OPEN, kernel)
    water = cv2.morphologyEx(water, cv2.MORPH_CLOSE, kernel).astype(bool)
    if water.mean() >= min_water:
        water = _trim_bank(rgb, water)
    coverage = float(water.mean())
    fallback = coverage < min_water
    note = ""
    if fallback:
        water.fill(False)
        water[h // 5 : h - h // 5, w // 5 : w - w // 5] = True
        note = (
            f"识别水体占比 {coverage:.1%}，低于 {min_water:.0%}，已启用中心采样兜底。"
            "仅适用于水面特写，请确认采样区为水体。"
        )
    _, saturation, value = cv2.split(cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV))
    glare = (value >= 235) & (saturation <= 45)
    valid = water & ~glare & (value >= 15)
    glare_ratio = int(np.count_nonzero(glare & water)) / max(1, int(water.sum()))
    if valid.sum() < max(16, water.sum() * 0.02):
        valid.fill(False)
        note += "有效像素不足，无法判定，请检查曝光和取景。"
    return WaterRegion(valid, coverage, glare_ratio, fallback, note)


class WaterSegmenter:
    def __init__(self, settings: Settings):
        path = model_path(
            settings.segmenter, ("config.json", "preprocessor_config.json", "model.safetensors")
        )
        processor, _ = SegformerImageProcessor.get_image_processor_dict(path)
        # 上游 ADE20K 权重附带旧版 FeatureExtractor 配置。
        processor.pop("feature_extractor_type", None)
        if "reduce_labels" in processor:
            processor["do_reduce_labels"] = processor.pop("reduce_labels")
        self.processor = SegformerImageProcessor.from_dict(processor)
        self.device = settings.torch_device()
        self.model = SegformerForSemanticSegmentation.from_pretrained(path).eval().to(self.device)
        self.min_water = settings.min_water

    @torch.inference_mode()
    def segment(self, rgb: np.ndarray) -> WaterRegion:
        # 在同一批次融合原色和灰度两种视图，减少黄褐色河面被错判为陆地的情况。
        neutral = cv2.cvtColor(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), cv2.COLOR_GRAY2RGB)
        pixels = self.processor(
            images=[rgb, neutral], return_tensors="pt", input_data_format="channels_last"
        ).pixel_values
        with torch.autocast(self.device.type, enabled=self.device.type == "cuda"):
            predictions = self.model(pixel_values=pixels.to(self.device)).logits
        logits = fuse_views(predictions, self.min_water)
        # 在设备上恢复到输入尺寸，避免把 150 通道 logits 传回主机。
        labels = F.interpolate(logits, size=rgb.shape[:2], mode="bilinear", align_corners=False)
        semantic = np.isin(labels.argmax(dim=1)[0].cpu().numpy(), WATER_IDS)
        return refine_water(rgb, semantic, self.min_water)
