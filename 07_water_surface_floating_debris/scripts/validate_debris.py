"""实测预热后单帧延迟，生成验收报告和同次推理的工作台图层。"""

import json
import sys
from pathlib import Path
from statistics import mean

import numpy as np
import torch
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import debris_detector, water_roi
from src.patrol_stats import rate, summarize, work_order
from src.pipeline import Pipeline, visualize

REAL = ROOT / "samples/real"
WEB = ROOT.parent / "docs" / ROOT.name


def iou(a, b):
    x, y, w, h = a
    u, v, s, t = b
    intersection = max(0, min(x + w, u + s) - max(x, u)) * max(0, min(y + h, v + t) - max(y, v))
    return intersection / (w * h + s * t - intersection)


def evaluate_small(frame):
    unmatched = set(range(len(frame["detections"])))
    matches = []
    for ref in frame["small_boxes"]:
        choices = [
            (iou(ref, d["bbox"]), i)
            for i, d in enumerate(frame["detections"])
            if i in unmatched and d["label"] == frame["expected"]
        ]
        overlap, index = max(choices, default=(0, None))
        ok = overlap >= 0.5
        if ok:
            unmatched.remove(index)
        matches.append(
            {"reference": ref, "iou": round(overlap, 4), "target": index + 1 if ok else None}
        )
    return matches


def validate():
    if not torch.cuda.is_available():
        raise RuntimeError("验收需要 CUDA")
    WEB.mkdir(exist_ok=True, parents=True)
    catalog = json.loads((ROOT / "samples/catalog.json").read_text("utf-8"))
    model = Pipeline()
    frames = []
    for row in catalog:
        key = row["id"]
        image = Image.open(REAL / (key + ".jpg")).convert("RGB")
        rgb = np.asarray(image)
        if not frames:
            model.predict(rgb)
        pred, roi, covered = model.predict(rgb)
        frame = {**row, **pred}
        matches = evaluate_small(frame)
        frame["small_matches"] = matches
        frame["small_hits"] = sum(m["target"] is not None for m in matches)
        frame["small_recall_pct"] = rate(frame["small_hits"], len(matches))
        labels = {d["label"] for d in frame["detections"]}
        frame["passed"] = (
            frame["elapsed_ms"] <= 1000
            and frame["roi_pixels"] > 0
            and labels == ({row["expected"]} if row["expected"] != "正常" else set())
            and all(min(d["bbox"][2:]) >= 48 for d in frame["detections"])
        )
        frames.append(frame)
        print(
            key, pred["elapsed_ms"], "ms", pred["coverage_pct"], "%", pred["detections"], flush=True
        )
        views = visualize(rgb, roi, covered, pred["detections"])
        for mode, array in zip(("raw", "roi", "heat"), (rgb, *views)):
            pic = Image.fromarray(array)
            pic.thumbnail((1280, 960))
            pic.save(WEB / f"{key}-{mode}.webp", quality=85)
    groups = {k: summarize(frames, k) for k in ("basin", "district")}
    hits = sum(f["small_hits"] for f in frames)
    refs = sum(len(f["small_boxes"]) for f in frames)
    times = [f["elapsed_ms"] for f in frames]
    orders = [work_order(f) for f in frames if f["detections"]]
    report = dict(
        device=torch.cuda.get_device_name(),
        torch=torch.__version__,
        cuda=torch.version.cuda,
        models={
            water_roi.MODEL: model.roi.net.config._commit_hash,
            debris_detector.MODEL: model.detector.net.config._commit_hash,
        },
        timing="模型常驻，预热一帧，CUDA 同步，RGB 至结构化结果，不含文件读写、图层绘制",
        mean_ms=round(mean(times), 2),
        max_ms=max(times),
        min_ms=min(times),
        targets=sum(len(f["detections"]) for f in frames),
        class_counts={
            label: sum(d["label"] == label for f in frames for d in f["detections"])
            for label in debris_detector.LABELS
        },
        small_predictions=sum(f["small_count"] for f in frames),
        small_metric="人工标注水葫芦小目标，宽高各 48–96 px，同类 IoU ≥ 0.5 一对一匹配",
        small_hits=hits,
        small_total=refs,
        small_recall_pct=rate(hits, refs),
        frames=frames,
        orders=orders,
        **groups,
    )
    report["passed"] = (
        all(f["passed"] for f in frames)
        and refs > 0
        and hits == refs
        and all(round(sum(g["share_pct"] for g in rows), 2) == 100 for rows in groups.values())
    )
    (REAL / "validation_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        report["device"],
        "mean",
        report["mean_ms"],
        "max",
        max(times),
        "small",
        hits,
        refs,
        "passed",
        report["passed"],
    )
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    validate()
