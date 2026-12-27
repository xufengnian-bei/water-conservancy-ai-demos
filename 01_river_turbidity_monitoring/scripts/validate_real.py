"""用实际模型验证 Commons 实拍。场景分组只用于事后统计。"""

import json
import os
import sys
from pathlib import Path
from statistics import mean

import torch

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.download_real import REAL, sources
from src.config import DISCLAIMER, MODEL_REVISIONS, WATER_IDS, Settings
from src.pipeline import Analysis, TurbidityPipeline, export_json


def create_pipeline() -> TurbidityPipeline:
    return TurbidityPipeline(Settings(device=os.environ.get("RIVER_DEVICE", "auto")))


def runtime(pipeline: TurbidityPipeline) -> dict:
    device = pipeline.segmenter.model.device
    if pipeline.scorer.model.device != device:
        raise RuntimeError("分割和语义模型未在同一设备上运行")
    return {
        "device": str(device),
        "hardware": torch.cuda.get_device_name(device) if device.type == "cuda" else str(device),
        "torch": str(torch.__version__),
        "water_ids": list(WATER_IDS),
        "min_water": pipeline.settings.min_water,
        "models": {
            name: MODEL_REVISIONS.get(name)
            for name in (pipeline.settings.segmenter, pipeline.settings.clip)
        },
    }


def validate(pipeline: TurbidityPipeline) -> tuple[dict, list[Analysis]]:
    photos = sources()
    if len(photos) != 6 or {p["file"] for p in photos} != {p.name for p in REAL.glob("*.jpg")}:
        raise ValueError("实拍目录与六张照片的来源清单不一致")
    results = []
    for index, photo in enumerate(photos, 1):
        result = pipeline.analyze_image(REAL / photo["file"])
        result.report.update(index=index, photo=photo)
        results.append(result)

    records = [result.report for result in results]
    valid = [row for row in records if row["grade"] is not None]
    groups = {}
    for group in ("clear", "transition", "turbid"):
        scores = [r["turbidity_score"] for r in valid if r["photo"]["group"] == group]
        groups[group] = round(mean(scores), 2) if scores else None
    report = {
        "mode": "real",
        "runtime": runtime(pipeline),
        "count": len(records),
        "valid_count": len(valid),
        "fallback_count": sum(r["fallback"] for r in records),
        "group_mean_scores": groups,
        "records": records,
        "limitations": (
            "按照片外观预分组，每组仅两张。河床、天空倒影、急流泡沫和曝光会影响"
            "水体分割与光学得分。无同期 NTU 或人工掩膜，不能据此推算分级准确率或分割精度。"
        ),
        "disclaimer": DISCLAIMER,
    }
    return report, results


def save_validation(report: dict) -> Path:
    print(json.dumps(report["runtime"], ensure_ascii=False))
    for r in report["records"]:
        print(
            f"{r['source']}  水体 {r['water_ratio']:.2%}  反光 {r['glare_ratio']:.2%}  "
            f"兜底 {r['fallback']}  光学 {r['optical_score']}  CLIP {r['semantic_score']}  "
            f"综合 {r['turbidity_score']}  {r['level']} {r['name']}  {r['ntu']}  "
            f"FUI {r['features'].get('fui')}  {r['alert']} {r['note']}"
        )
    print("各组均分", report["group_mean_scores"], report["limitations"])
    return export_json(report, REAL / "validation_report.json")


if __name__ == "__main__":
    validation, _ = validate(create_pipeline())
    print(save_validation(validation))
