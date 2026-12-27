"""在没有缓存的机器上获取与验证报告对应的权重。"""

import hashlib
import sys
from pathlib import Path

from huggingface_hub import snapshot_download, try_to_load_from_cache

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.uav_detector import CLIP, DINO, REVISIONS, SEG

WEIGHTS = {
    DINO: ("model.safetensors", "1a2412ef99bd74bcd3c2a246fa1e48581f8889a1300c9051974741314fc042f3"),
    CLIP: ("pytorch_model.bin", "a63082132ba4f97a80bea76823f544493bffa8082296d62d71581a4feff1576f"),
    SEG: ("model.safetensors", "6ae39addd01de6b1b8bde2cf677d43a5cd733424b8d186de3f95d1c51fee23f9"),
}


def prepare():
    for model, (filename, expected) in WEIGHTS.items():
        revision = REVISIONS[model]
        local = Path.home() / ".cache/uav/dino" / filename
        if model == DINO and local.is_file():
            weight = local
        else:
            cached = try_to_load_from_cache(model, filename, revision=revision)
            if (
                isinstance(cached, str)
                and (Path(cached).parent / "preprocessor_config.json").exists()
            ):
                weight = Path(cached)
            else:
                root = snapshot_download(
                    model, revision=revision, allow_patterns=[filename, "*.json", "*.txt"]
                )
                weight = Path(root) / filename
        with weight.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != expected:
                raise ValueError(f"权重校验失败 {weight}")
        print(model, revision, "校验通过")


if __name__ == "__main__":
    prepare()
