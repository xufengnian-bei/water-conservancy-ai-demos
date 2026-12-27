"""ADE20K 水面语义分割，补齐水中遮挡并保留有限近岸带。"""

import cv2
import numpy as np
import torch
from transformers import SegformerForSemanticSegmentation, SegformerImageProcessor

MODEL = "nvidia/segformer-b0-finetuned-ade-512-512"


class WaterROI:
    def __init__(self, device="cuda", offline=True):
        self.net = (
            SegformerForSemanticSegmentation.from_pretrained(MODEL, local_files_only=offline)
            .eval()
            .to(device)
        )
        # 旧版 ADE20K 配置使用 FeatureExtractor 字段名，迁移后保留原尺寸与归一化参数。
        config, _ = SegformerImageProcessor.get_image_processor_dict(
            MODEL, local_files_only=offline
        )
        config.pop("feature_extractor_type", None)
        if "reduce_labels" in config:
            config["do_reduce_labels"] = config.pop("reduce_labels")
        self.processor = SegformerImageProcessor.from_dict(config)
        self.ids = [self.net.config.label2id[k] for k in ("water", "river", "lake", "sea")]

    @torch.inference_mode()
    def predict(self, rgb):
        inputs = self.processor(images=rgb, return_tensors="pt").to(self.net.device)
        logits = self.net(**inputs).logits
        labels = (
            torch.nn.functional.interpolate(
                logits, size=(512, 512), mode="bilinear", align_corners=False
            )
            .argmax(1)[0]
            .cpu()
            .numpy()
        )
        water = np.isin(labels, self.ids).astype(np.uint8)
        # 仅保留有连续水域支持的区域，填入被物体遮住的内部空洞。
        contours, _ = cv2.findContours(water, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        roi = np.zeros_like(water)
        for c in contours:
            if cv2.contourArea(c) >= 512:
                cv2.drawContours(roi, [c], -1, 1, -1)
        roi = cv2.morphologyEx(
            roi, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (43, 43))
        )
        roi = cv2.dilate(roi, np.ones((17, 17), np.uint8))
        size = rgb.shape[1], rgb.shape[0]
        return tuple(
            cv2.resize(m, size, interpolation=cv2.INTER_NEAREST).astype(bool) for m in (water, roi)
        )
