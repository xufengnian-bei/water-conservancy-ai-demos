"""真实模型检测。所有框为输入图左上角起算的 [x, y, width, height]，单位 px。"""

from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import (
    AutoModelForZeroShotObjectDetection,
    AutoProcessor,
    CLIPModel,
    CLIPProcessor,
    SegformerForSemanticSegmentation,
    SegformerImageProcessor,
)

DINO = "IDEA-Research/grounding-dino-tiny"
CLIP = "openai/clip-vit-base-patch32"
SEG = "nvidia/segformer-b0-finetuned-ade-512-512"
REVISIONS = {
    DINO: "a2bb814dd30d776dcf7e30523b00659f4f141c71",
    CLIP: "3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268",
    SEG: "489d5cd81a0b59fab9b7ea758d3548ebe99677da",
}
MIN_HEIGHT = 20
VISIBLE = {
    "excavator": "挖掘机",
    "construction vehicle": "工程机械",
    "truck": "工程车",
    "crane": "吊车",
    "ship": "船只",
}
THERMAL = {"a boat": "热源船只", "a ship": "热源船只"}
OPTICAL = [
    "an aerial photo of a boat or ship",
    "a tugboat or dredging vessel",
    "an excavator digging dirt",
    "a bulldozer moving earth",
    "a construction truck",
    "a construction crane",
    "a dam, boom or barrier on the water",
]
PROMPTS = [
    "a thermal image of a boat on water",
    "an infrared image of a ship or dredger",
    "an infrared image of waves and open water",
    "a thermal image of buildings on the shore",
    "a thermal image of a bridge",
    "a thermal image of a buoy",
]


def thermal_regions(rgb):
    """白热或亮度随热度升高的伪彩。局部背景差与全图分位联合抑制水面。"""
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    background = cv2.blur(gray, (51, 51))
    contrast = cv2.subtract(gray, background)
    mask = (contrast >= max(10, np.percentile(contrast, 95))) & (gray >= np.median(gray))
    closed = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 7), np.uint8))
    _, labels, stats, _ = cv2.connectedComponentsWithStats(closed)
    keep = stats[:, cv2.CC_STAT_AREA] >= 9
    keep[0] = False
    return gray, keep[labels] & mask


def meets_height(height):
    return height >= MIN_HEIGHT


def duplicate(a, b):
    x, y, w, h = a
    u, v, s, t = b
    intersection = max(0, min(x + w, u + s) - max(x, u)) * max(0, min(y + h, v + t) - max(y, v))
    return intersection > 0.68 * min(w * h, s * t) or intersection > 0.45 * (
        w * h + s * t - intersection
    )


class UAVDetector:
    def __init__(self, device="cuda"):
        self.device = torch.device(device)
        # 允许使用按固定版本离线下载的独立权重目录。
        local = Path.home() / ".cache/uav/dino"
        path = local if (local / "model.safetensors").is_file() else DINO
        self.processor = AutoProcessor.from_pretrained(
            path, revision=REVISIONS[DINO], local_files_only=True
        )
        self.dino = (
            AutoModelForZeroShotObjectDetection.from_pretrained(
                path, revision=REVISIONS[DINO], local_files_only=True
            )
            .eval()
            .to(device)
        )
        self.clip = (
            CLIPModel.from_pretrained(CLIP, revision=REVISIONS[CLIP], local_files_only=True)
            .eval()
            .to(device)
        )
        self.cp = CLIPProcessor.from_pretrained(
            CLIP, revision=REVISIONS[CLIP], use_fast=False, local_files_only=True
        )
        self.seg = (
            SegformerForSemanticSegmentation.from_pretrained(
                SEG, revision=REVISIONS[SEG], local_files_only=True
            )
            .eval()
            .to(device)
        )
        config, _ = SegformerImageProcessor.get_image_processor_dict(
            SEG, revision=REVISIONS[SEG], local_files_only=True
        )
        config.pop("feature_extractor_type", None)
        config["do_reduce_labels"] = config.pop("reduce_labels", False)
        self.sp = SegformerImageProcessor.from_dict(config)
        self.water_ids = [self.seg.config.label2id[k] for k in ("water", "river", "lake", "sea")]

    def water(self, image):
        inputs = self.sp(images=image, return_tensors="pt").to(self.device)
        output = self.seg(**inputs)
        labels = self.sp.post_process_semantic_segmentation(
            output, target_sizes=[image.size[::-1]]
        )[0]
        return np.isin(labels.cpu().numpy(), self.water_ids)

    def candidates(self, image, classes, threshold):
        prompt = ". ".join(classes) + "."
        inputs = self.processor(images=image, text=prompt, return_tensors="pt").to(self.device)
        output = self.dino(**inputs)
        # 使用每个短语内最强 token 得分，避免把多个低分词拼成一个类别。
        tokens = self.processor.tokenizer(prompt, return_offsets_mapping=True)["offset_mapping"]
        scores = []
        for phrase in classes:
            start = prompt.index(phrase)
            ids = [i for i, (a, b) in enumerate(tokens) if start <= a < b <= start + len(phrase)]
            scores.append(output.logits[0, :, ids].sigmoid().amax(-1))
        values, indices = torch.stack(scores, dim=1).max(1)
        valid = values >= threshold
        for (cx, cy, w, h), score, index in zip(
            output.pred_boxes[0, valid].tolist(), values[valid].tolist(), indices[valid].tolist()
        ):
            x1, y1 = (
                max(0, round((cx - w / 2) * image.width)),
                max(0, round((cy - h / 2) * image.height)),
            )
            x2, y2 = (
                min(image.width, round((cx + w / 2) * image.width)),
                min(image.height, round((cy + h / 2) * image.height)),
            )
            if x2 > x1 and y2 > y1:
                yield {
                    "bbox": [x1, y1, x2 - x1, y2 - y1],
                    "label": list(classes.values())[index],
                    "confidence": round(float(score), 4),
                }

    def classify(self, image, boxes, prompts):
        if len(boxes) > 16:
            return np.concatenate(
                [self.classify(image, boxes[i : i + 16], prompts) for i in range(0, len(boxes), 16)]
            )
        crops = []
        for x, y, w, h in boxes:
            # 完整保留船身长宽比，避免 CLIP 中心裁切丢失船头。
            crop = image.crop((x, y, x + w, y + h))
            crop.thumbnail((1024, 1024))
            w, h = crop.size
            side = max(w, h)
            square = Image.new("RGB", (side, side), (128, 128, 128))
            square.paste(crop, ((side - w) // 2, (side - h) // 2))
            crops.append(square)
        inputs = self.cp(images=crops, text=prompts, return_tensors="pt", padding=True).to(
            self.device
        )
        return self.clip(**inputs).logits_per_image.softmax(-1).cpu().numpy()

    @torch.inference_mode()
    def detect(self, image, mode):
        if mode not in ("thermal", "visible"):
            raise ValueError("模态须为 thermal 或 visible")
        image = image.convert("RGB")
        thermal = mode == "thermal"
        evidence = np.zeros(image.size[::-1], bool)
        if thermal:
            gray, hot = thermal_regions(np.asarray(image))
            proposals = list(self.candidates(image, THERMAL, 0.18)) if hot.any() else []
        else:
            evidence = self.water(image)
            proposals = list(self.candidates(image, VISIBLE, 0.31))
            proposals += list(self.candidates(image, {"boat": "船只"}, 0.40))
            proposals += list(
                self.candidates(
                    image,
                    {
                        "excavator": "挖掘机",
                        "bulldozer": "推土机",
                        "dump truck": "工程车",
                        "crane": "吊车",
                        "boat": "船只",
                    },
                    0.38,
                )
            )
            if proposals:
                probs = self.classify(image, [item["bbox"] for item in proposals], OPTICAL)
                accepted = []
                for item, scores in zip(proposals, probs):
                    # 俯视下挖臂易被错作船体，保留明确的挖掘机框。
                    if item["label"] == "船只" and scores[:2].sum() < 0.70:
                        continue
                    if item["label"] not in ("船只", "挖掘机") and scores[:2].sum() > 0.6:
                        continue
                    if item["label"] == "工程机械" and scores[2] > 0.6:
                        item["label"] = "挖掘机"
                    if item["confidence"] >= 0.35 or item["label"] == "挖掘机":
                        accepted.append(item)
                proposals = accepted
        results = []
        for obj in sorted(proposals, key=lambda o: -o["confidence"]):
            x, y, w, h = obj["bbox"]
            if thermal and not meets_height(h):
                continue
            if any(duplicate(obj["bbox"], other["bbox"]) for other in results):
                continue
            # 同类近分候选优先完整机械轮廓，避免只框住驾驶室或动臂。
            if obj["label"] == "挖掘机":
                fuller = [
                    p
                    for p in proposals
                    if p["label"] == obj["label"]
                    and p["confidence"] >= obj["confidence"] - 0.11
                    and duplicate(p["bbox"], obj["bbox"])
                ]
                obj = max(fuller, key=lambda p: p["bbox"][2] * p["bbox"][3])
                x, y, w, h = obj["bbox"]
            region = np.s_[y : y + h, x : x + w]
            if thermal:
                peaks = hot[region]
                if peaks.sum() < max(9, 0.001 * w * h):
                    continue
                obj["heat_peak"] = int(gray[region][peaks].max())
            else:
                pad = max(24, int(0.35 * max(w, h)))
                nearby = evidence[max(0, y - pad) : y + h + pad, max(0, x - pad) : x + w + pad]
                obj["near_water"] = bool(nearby.mean() >= 0.02)
            obj.update(height_px=h, width_px=w, meets_height=meets_height(h))
            results.append(obj)
        if thermal and results:
            scores = self.classify(image, [o["bbox"] for o in results], PROMPTS)[:, :2].sum(1)
            for obj, score in zip(results, scores):
                obj["clip_boat"] = round(float(score), 4)
            results = [
                obj
                for obj in results
                if obj["clip_boat"] >= (0.5 if obj["confidence"] >= 0.32 else 0.9)
            ]
            for obj in results:
                x, y, w, h = obj["bbox"]
                evidence[y : y + h, x : x + w] = hot[y : y + h, x : x + w]
        return results, evidence
