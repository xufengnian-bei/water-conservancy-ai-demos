"""CUDA 实测、人工重点目标匹配及静态资源生成。"""

import json
import sys
from pathlib import Path
from statistics import mean

import torch
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.pipeline import CATALOG, REAL, SAMPLES, Pipeline, sample
from src.uav_detector import REVISIONS

SITE = ROOT.parent / "docs" / ROOT.name


def iou(a, b):
    x, y, w, h = a
    u, v, s, t = b
    area = max(0, min(x + w, u + s) - max(x, u)) * max(0, min(y + h, v + t) - max(y, v))
    return area / (w * h + s * t - area)


def match(refs, targets):
    scores = []
    used = set()
    for label, *box in refs:
        candidates = [
            (iou(box, o["bbox"]), i)
            for i, o in enumerate(targets)
            if i not in used and o["label"] == label
        ]
        value, index = max(candidates, default=(0, None))
        if value >= 0.5:
            used.add(index)
        scores.append({"label": label, "bbox": box, "iou": round(value, 4), "hit": value >= 0.5})
    return scores


def main():
    SITE.mkdir(exist_ok=True)
    pipe = Pipeline("cuda")
    for mode in ("thermal", "visible"):
        pipe.run(sample(next(r for r in CATALOG if r["mode"] == mode)), mode)
    refs = json.loads((SAMPLES / "references.json").read_text())
    frames = []
    for i, row in enumerate(CATALOG, 1):
        image = sample(row)
        report, _, layer = pipe.run(image, row["mode"], i)
        image.save(SITE / (row["id"] + ".webp"), quality=90)
        layer.save(SITE / (row["id"] + "-layer.webp"), quality=93)
        check = match(refs[row["id"]], report["targets"])
        frames.append(dict(**row, mission=report, checks=check))
        print(
            row["id"],
            report["elapsed_ms"],
            [(o["label"], o["bbox"]) for o in report["targets"]],
            flush=True,
        )
    # 固定尺寸扫描，不计入六张实拍统计，同时保留未检出项。
    thermal = sample(CATALOG[0])
    sweep = []
    for width in [*range(172, 193), 200, 225, 256, 320]:
        reduced = thermal.resize(
            (width, round(width * thermal.height / thermal.width)), Image.Resampling.LANCZOS
        )
        result, _, _ = pipe.run(reduced, "thermal")
        sweep.append({"width": width, "height": reduced.height, "targets": result["targets"]})
    times = [f["mission"]["elapsed_ms"] for f in frames]
    checks = [c for f in frames for c in f["checks"]]
    data = {
        "device": torch.cuda.get_device_name(),
        "torch": str(torch.__version__),
        "cuda": torch.version.cuda,
        "models": REVISIONS,
        "timing": "两模态各预热一帧，CUDA 同步，含 RGB 预处理、推理及后处理，不含读写与绘制",
        "mean_ms": round(mean(times), 2),
        "max_ms": max(times),
        "targets": sum(len(f["mission"]["targets"]) for f in frames),
        "metric": "人工重点框，同类 IoU ≥ 0.5 一对一。非穷举标注，本组参与调参，不代表独立精度。",
        "thermal_resize_sweep": sweep,
        "hits": sum(c["hit"] for c in checks),
        "references": len(checks),
        "frames": frames,
    }
    (REAL / "validation_report.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    )
    (SITE / "data.js").write_text(
        "const validation = " + json.dumps(data, ensure_ascii=False) + ";\n"
    )
    print(data["hits"], "/", data["references"], data["mean_ms"], "ms")
    if sum(f.stat().st_size for f in SITE.rglob("*") if f.is_file()) > 8_000_000:
        raise ValueError("工作台超过 8 MB")


if __name__ == "__main__":
    main()
