"""固定模型版本、值守阈值及建议。"""

from bisect import bisect_right
from math import isfinite
from pathlib import Path

import torch
from huggingface_hub import snapshot_download

ROOT = Path(__file__).resolve().parents[1]
REAL = ROOT / "samples/real"
DEMO = REAL.parent / "flood_situation_demo.mp4"
SEG = "nvidia/segformer-b0-finetuned-ade-512-512"
CLIP = "openai/clip-vit-base-patch32"
REVISIONS = {
    SEG: "489d5cd81a0b59fab9b7ea758d3548ebe99677da",
    CLIP: "3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268",
}
WATER_IDS = (21, 26, 60, 128)
GROUND_IDS = (6, 11, 13, 52, 3)
THRESHOLDS = (20, 42, 68)
RAPID = 3.0
GRADES = [
    {
        "name": "正常",
        "alert_level": "正常值守",
        "advice": "低洼区通行正常，持续视频轮巡",
        "color": "#15803D",
    },
    {
        "name": "浅层积水",
        "alert_level": "蓝色预警",
        "advice": "局部出现积水，通知排涝班组核查雨水篦子",
        "color": "#1D4ED8",
    },
    {
        "name": "漫延积水",
        "alert_level": "黄色预警",
        "advice": "积水持续漫延，预置移动泵车并提示过往车辆绕行",
        "color": "#B45309",
    },
    {
        "name": "重度淹没",
        "alert_level": "红色告警",
        "advice": "低洼区严重淹没，立即联动交管封控路段并启动应急强排",
        "color": "#B91C1C",
    },
]
DISCLAIMER = (
    "视觉分割与面积占比估算仅用于防汛视频值守辅助预警，实际水深与处置请以水位计和现场实测为准。"
)


def grade_for(score):
    if not isfinite(score) or not 0 <= score <= 100:
        raise ValueError("分数超出 0–100 分")
    return bisect_right(THRESHOLDS, score)


def device_for(device):
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    return torch.device(device)


def weights(repo):
    files = ["*.json", "merges.txt", "pytorch_model.bin" if repo == CLIP else "model.safetensors"]
    opts = {"repo_id": repo, "revision": REVISIONS[repo], "allow_patterns": files}
    try:
        path = Path(snapshot_download(**opts, local_files_only=True))
        if all(
            (path / f).exists()
            for f in (
                "config.json",
                "preprocessor_config.json",
                files[-1],
                *(["merges.txt", "vocab.json"] if repo == CLIP else []),
            )
        ):
            return path
    except OSError:
        pass
    return Path(snapshot_download(**opts))
