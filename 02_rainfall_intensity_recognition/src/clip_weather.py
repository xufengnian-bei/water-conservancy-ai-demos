"""三套有序气象提示词，各自计算概率期望后取均值。"""

import cv2
import torch
import torch.nn.functional as F
from transformers import CLIPImageProcessor, CLIPModel, CLIPTokenizerFast

from .config import MODEL, REVISION

PROMPTS = (
    (
        "a sunny day with blue sky over a river",
        "a light drizzle",
        "steady moderate rain",
        "heavy rainfall",
        "a torrential downpour with very poor visibility",
    ),
    (
        "a dry outdoor scene on a cloudy day",
        "a few fine raindrops outdoors",
        "raindrops falling on wet ground",
        "dense streaks of heavy rain",
        "a violent rainstorm obscuring the background",
    ),
    (
        "a landscape under clear skies",
        "a misty landscape in gentle rain",
        "a landscape in the rain",
        "pouring rain and splashing puddles",
        "a landscape obscured by sheets of torrential rain",
    ),
)


class ClipWeather:
    def __init__(self, device="auto"):
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = torch.device(device)
        self.hardware = (
            torch.cuda.get_device_name(self.device) if self.device.type == "cuda" else "CPU"
        )
        kwargs = {"revision": REVISION, "local_files_only": True}
        # 完整缓存优先，离线机器不发出 HEAD 请求。
        try:
            self.model = CLIPModel.from_pretrained(MODEL, **kwargs)
            self.processor = CLIPImageProcessor.from_pretrained(MODEL, **kwargs)
            tokenizer = CLIPTokenizerFast.from_pretrained(MODEL, **kwargs)
        except (OSError, TypeError):
            kwargs.pop("local_files_only")
            self.model = CLIPModel.from_pretrained(MODEL, **kwargs)
            self.processor = CLIPImageProcessor.from_pretrained(MODEL, **kwargs)
            tokenizer = CLIPTokenizerFast.from_pretrained(MODEL, **kwargs)
        self.model.eval().to(self.device)
        texts = ["a photograph of " + s for group in PROMPTS for s in group]
        tokens = tokenizer(texts, padding=True, return_tensors="pt").to(self.device)
        with torch.inference_mode():
            self.text = F.normalize(self.model.get_text_features(**tokens), dim=-1)
            self.scale = self.model.logit_scale.exp()
            self.levels = torch.linspace(0, 100, 5, device=self.device)

    @torch.inference_mode()
    def score(self, bgr):
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        pixels = self.processor(
            images=rgb,
            size={"height": 224, "width": 224},
            do_center_crop=False,
            return_tensors="pt",
        ).pixel_values
        image = self.model.get_image_features(pixel_values=pixels.to(self.device))
        logits = self.scale * (F.normalize(image, dim=-1) @ self.text.T)
        probs = logits.reshape(len(PROMPTS), 5).softmax(dim=1)
        return float((probs @ self.levels).mean().clamp(0, 100))
