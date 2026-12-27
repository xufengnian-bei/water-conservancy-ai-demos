"""CLIP 多提示词集成。语义输出是相对分数，不是水文风险概率。"""

import torch
import torch.nn.functional as F
from transformers import CLIPModel, CLIPProcessor

MODEL = "openai/clip-vit-base-patch32"
STATES = ("正常值守", "橙色泄洪告警", "红色溢洪高风险告警")
PROMPTS = (
    (
        "a closed concrete dam holding back a calm lake",
        "a dry dam wall with no water flowing",
        "an aerial view of a peaceful reservoir with still water behind the dam",
        "a snowy dam with a calm lake in winter",
    ),
    (
        "a controlled water release from a dam through outlet gates",
        "narrow jets of white water spraying from the side of a dam",
        "a dam discharging water through separate sluice gates",
        "two distinct water jets coming out of the dam wall",
    ),
    (
        "a wide torrent of whitewater rushing down a dam spillway",
        "a massive flood overflowing the entire dam",
        "an emergency spillway during a flood with violent foaming rapids",
        "a dam spillway with a huge muddy flood rushing over it",
    ),
)


class ClipSpillway:
    @torch.inference_mode()
    def __init__(self, device, offline=True):
        self.model = CLIPModel.from_pretrained(MODEL, local_files_only=offline).eval().to(device)
        self.pre = CLIPProcessor.from_pretrained(MODEL, local_files_only=offline, use_fast=False)
        tokens = self.pre(text=sum(PROMPTS, ()), padding=True, return_tensors="pt").to(device)
        embeddings = F.normalize(self.model.get_text_features(**tokens), dim=-1)
        self.classes = F.normalize(
            embeddings.reshape(len(STATES), -1, embeddings.size(-1)).mean(1), dim=-1
        )

    @torch.inference_mode()
    def predict(self, rgb):
        pixels = self.pre(images=rgb, return_tensors="pt").pixel_values.to(self.model.device)
        visual = F.normalize(self.model.get_image_features(pixel_values=pixels), dim=-1)
        logits = self.model.logit_scale.exp() * visual @ self.classes.T
        return logits.softmax(dim=-1)[0].tolist()


def classify(scores, detection):
    """相对语义分配合连通域。强溢洪需同时有高语义支持或大面积白水。"""
    calm, jets, flood = scores
    foam, coverage = detection["foam_ratio"], detection["box_ratio"]
    # 拒绝栏杆反光等细线结构。按候选框内白沫密度判断，避免按整幅占比排除远景小目标。
    if not detection["boxes"] or foam < 0.22 * coverage or calm >= max(jets, flood):
        return 0
    # 近景水柱也可能占满画面，保留 CLIP 对受控放水的强判别。
    intensity = 0.65 * flood + 0.20 * min(1, foam / 0.25) + 0.15 * min(1, coverage / 0.6)
    return 2 if intensity >= 0.55 else 1
