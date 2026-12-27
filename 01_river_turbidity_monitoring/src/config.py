"""模型、分级规则和显示色。"""

from dataclasses import dataclass
from math import isfinite
from pathlib import Path

import torch
from huggingface_hub import snapshot_download, try_to_load_from_cache

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"
WATER_IDS = (21, 26, 60, 113, 128)  # ADE20K water / sea / river / waterfall / lake
# 固定已验证的公开权重版本，避免上游 main 更新改变复现结果。
MODEL_REVISIONS = {
    "nvidia/segformer-b0-finetuned-ade-512-512": "489d5cd81a0b59fab9b7ea758d3548ebe99677da",
    "openai/clip-vit-base-patch32": "3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268",
}
DISCLAIMER = "影像估算仅供演示，NTU 区间未经现场标定，实际处置请以仪器实测为准。"


@dataclass(frozen=True)
class Grade:
    number: int
    label: str
    name: str
    ntu: str
    alert: str
    color: str


GRADES = (
    Grade(1, "I", "清澈", "< 10", "正常", "#159569"),
    Grade(2, "II", "较清", "10–30", "正常", "#008FC2"),
    Grade(3, "III", "轻度浑浊", "30–80", "关注", "#E5B51C"),
    Grade(4, "IV", "中度浑浊", "80–200", "预警", "#EF802E"),
    Grade(5, "V", "重度浑浊/高含沙", "> 200", "告警", "#DC4247"),
)


def grade_for(score: float) -> Grade:
    """20 / 40 / 60 / 80 归入较高一级，100 归入 V。"""
    if not isfinite(score) or not 0 <= score <= 100:
        raise ValueError("指数必须在 0 到 100 之间")
    return GRADES[min(int(score // 20), 4)]


@dataclass(frozen=True)
class Settings:
    segmenter: str = "nvidia/segformer-b0-finetuned-ade-512-512"
    clip: str = "openai/clip-vit-base-patch32"
    device: str = "auto"
    min_water: float = 0.05
    semantic_weight: float = 0.25
    max_edge: int = 1280

    def __post_init__(self):
        if not 0 < self.min_water <= 1 or not 0 <= self.semantic_weight <= 1:
            raise ValueError("无效的水体占比阈值或语义权重")
        if self.max_edge < 32:
            raise ValueError("图像长边限制过小")

    def torch_device(self) -> torch.device:
        if self.device == "auto":
            return torch.device("cuda" if torch.cuda.is_available() else "cpu")
        return torch.device(self.device)


def model_path(repo: str, files: tuple[str, ...]) -> str:
    """优先使用微调目录或完整的本地快照，缺少权重时由 HF 自动下载。"""
    if Path(repo).is_dir():
        return repo
    revision = MODEL_REVISIONS.get(repo)
    cached = [try_to_load_from_cache(repo, filename, revision=revision) for filename in files]
    if all(isinstance(path, str) and Path(path).is_file() for path in cached):
        return str(Path(cached[0]).parent)
    return snapshot_download(repo, revision=revision, allow_patterns=list(files))
