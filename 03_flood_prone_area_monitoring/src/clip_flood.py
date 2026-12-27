"""三组有序文本分别归一化，取等级期望均值。"""

import cv2
import torch
import torch.nn.functional as F
from transformers import CLIPImageProcessor, CLIPModel, CLIPTokenizerFast

from .config import CLIP, device_for, weights

PROMPTS = (
    (
        "a normal dry road or pedestrian underpass",
        "a shallow puddle on a street",
        "standing water spreading across a road",
        "a street completely submerged in a severe flood",
    ),
    (
        "a dry urban street",
        "small rain puddles near the curb",
        "vehicles driving through a flooded street",
        "a disaster with houses and vehicles submerged in deep floodwater",
    ),
    (
        "a dry passage with no water",
        "a wet sidewalk after rain",
        "water covering a low lying roadway",
        "a catastrophic urban flash flood",
    ),
)


class ClipFlood:
    def __init__(self, device="auto"):
        self.device = device_for(device)
        path = weights(CLIP)
        self.model = CLIPModel.from_pretrained(path).eval().to(self.device)
        self.processor = CLIPImageProcessor.from_pretrained(path)
        tokenizer = CLIPTokenizerFast.from_pretrained(path)
        texts = ["a photo of " + t for group in PROMPTS for t in group]
        tokens = tokenizer(texts, padding=True, return_tensors="pt").to(self.device)
        with torch.inference_mode():
            self.text = F.normalize(self.model.get_text_features(**tokens), dim=-1)
            self.scale = self.model.logit_scale.exp()
            self.levels = torch.linspace(0, 100, 4, device=self.device)

    @torch.inference_mode()
    def score(self, bgr):
        pixels = self.processor(
            images=cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB),
            size={"height": 224, "width": 224},
            do_center_crop=False,
            return_tensors="pt",
        ).pixel_values
        image = self.model.get_image_features(pixel_values=pixels.to(self.device))
        logits = self.scale * (F.normalize(image, dim=-1) @ self.text.T)
        return float((logits.reshape(-1, 4).softmax(1) @ self.levels).mean().clamp(0, 100))
