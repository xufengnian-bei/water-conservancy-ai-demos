"""以多组有序英文提示词对有效水体 ROI 做 CLIP 零样本评分。"""

import numpy as np
import torch
import torch.nn.functional as F
from transformers import CLIPImageProcessor, CLIPModel, CLIPTokenizerFast

from .config import Settings, model_path

PROMPTS = (
    (
        "crystal clear transparent blue river water",
        "clear greenish river water",
        "slightly cloudy river water",
        "murky yellow-brown river water",
        "opaque muddy brown floodwater",
    ),
    (
        "a clean mountain stream with visible stones on the bottom",
        "a mostly clear green stream",
        "a hazy stream with some suspended silt",
        "a turbid river carrying sediment",
        "thick brown water full of mud and sand",
    ),
    (
        "pristine transparent turquoise water",
        "relatively clear natural water",
        "moderately cloudy gray-green water",
        "cloudy water with yellow sediment",
        "extremely muddy water after heavy rain",
    ),
)


def crop_water(rgb: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """去除岸景，未选中的像素用水面均色填充，避免黑色边缘干扰。"""
    rows = np.flatnonzero(mask.any(axis=1))
    cols = np.flatnonzero(mask.any(axis=0))
    if not len(rows):
        raise ValueError("无有效水体像素")
    box = np.s_[rows[0] : rows[-1] + 1, cols[0] : cols[-1] + 1]
    crop = rgb[box].copy()
    crop[~mask[box]] = crop[mask[box]].mean(axis=0)
    return crop


class ClipScorer:
    def __init__(self, settings: Settings):
        path = model_path(
            settings.clip,
            (
                "config.json",
                "preprocessor_config.json",
                "pytorch_model.bin",
                "tokenizer.json",
                "tokenizer_config.json",
                "special_tokens_map.json",
                "merges.txt",
                "vocab.json",
            ),
        )
        self.device = settings.torch_device()
        self.model = CLIPModel.from_pretrained(path).eval().to(self.device)
        processor, _ = CLIPImageProcessor.get_image_processor_dict(path)
        processor.pop("feature_extractor_type", None)
        self.processor = CLIPImageProcessor.from_dict(processor)
        tokenizer = CLIPTokenizerFast.from_pretrained(path)
        prompts = [f"a photograph of {p}" for group in PROMPTS for p in group]
        tokens = tokenizer(prompts, padding=True, return_tensors="pt").to(self.device)
        with torch.inference_mode():
            self.text = F.normalize(self.model.get_text_features(**tokens), dim=-1)
            self.scale = self.model.logit_scale.exp()
            self.levels = torch.linspace(0, 100, 5, device=self.device)

    @torch.inference_mode()
    def score(self, rgb: np.ndarray, mask: np.ndarray) -> float:
        roi = crop_water(rgb, mask)
        # 保留长条形水面的完整视野，避免中心裁切丢失两侧泥沙带。
        pixels = self.processor(
            images=roi,
            size={"width": 224, "height": 224},
            do_center_crop=False,
            input_data_format="channels_last",
            return_tensors="pt",
        ).pixel_values
        with torch.autocast(self.device.type, enabled=self.device.type == "cuda"):
            features = self.model.get_image_features(pixel_values=pixels.to(self.device))
        logits = self.scale * (F.normalize(features.float(), dim=-1) @ self.text.T)
        probs = logits.reshape(len(PROMPTS), -1).softmax(dim=-1)
        return float((probs @ self.levels).mean().clamp(0, 100))
