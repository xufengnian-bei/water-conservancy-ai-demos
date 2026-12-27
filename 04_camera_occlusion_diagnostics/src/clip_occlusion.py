"""五类零样本语义。对每类的多个文本向量取均值再归一化。"""

import cv2
import torch
import torch.nn.functional as F
from huggingface_hub import snapshot_download
from transformers import CLIPImageProcessor, CLIPModel, CLIPTokenizerFast

MODEL = "openai/clip-vit-base-patch32"
REVISION = "3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268"
PROMPTS = {
    "正常": (
        "an unobstructed view of a river flowing between banks",
        "a clear surveillance view of a reservoir, dam or waterway",
        "a landscape photograph of a river with trees on the shore",
    ),
    "蜘蛛网遮挡": (
        "a spider web in front of a camera lens",
        "a close up of dew drops on a spider web",
        "a cobweb blocking the view",
    ),
    "杂草遮挡": (
        "a close up of dense green grass and weeds",
        "leaves and branches obscuring a camera lens",
        "a frame filled with green foliage",
    ),
    "黑屏故障": (
        "a completely black frame",
        "a blank dark screen",
        "no video signal on a black screen",
    ),
    "色彩异常": (
        "a distorted video with a severe color cast",
        "a corrupted image with color bars",
        "an unnaturally tinted photograph with missing color channels",
    ),
}


class ClipOcclusion:
    @torch.inference_mode()
    def __init__(self, device="auto"):
        self.device = torch.device(
            ("cuda" if torch.cuda.is_available() else "cpu") if device == "auto" else device
        )
        self.hardware = (
            torch.cuda.get_device_name(self.device) if self.device.type == "cuda" else "CPU"
        )
        args = {
            "repo_id": MODEL,
            "revision": REVISION,
            "allow_patterns": ["*.json", "merges.txt", "pytorch_model.bin"],
        }
        try:
            path = snapshot_download(**args, local_files_only=True)
            self._load(path)
        except OSError:
            self._load(snapshot_download(**args))

    def _load(self, path):
        self.model = CLIPModel.from_pretrained(path).eval().to(self.device)
        self.processor = CLIPImageProcessor.from_pretrained(path)
        tokenizer = CLIPTokenizerFast.from_pretrained(path)
        texts = [text for group in PROMPTS.values() for text in group]
        tokens = tokenizer(texts, padding=True, return_tensors="pt").to(self.device)
        vectors = F.normalize(self.model.get_text_features(**tokens), dim=-1)
        self.text = F.normalize(
            vectors.reshape(len(PROMPTS), -1, vectors.shape[-1]).mean(1), dim=-1
        )

    @torch.inference_mode()
    def score(self, frame):
        pixels = self.processor(
            images=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB), return_tensors="pt"
        ).pixel_values.to(self.device)
        image = F.normalize(self.model.get_image_features(pixel_values=pixels), dim=-1)
        logits = self.model.logit_scale.exp() * image @ self.text.T
        return dict(zip(PROMPTS, logits.softmax(-1)[0].tolist(), strict=True))
