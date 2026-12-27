"""Run CUDA inference, writing the full audit report and compact browser assets."""

import json
import sys
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.cases import CASES, REAL, K, frame, series_frames
from src.gauge_reader import MODEL, REVISION, GaugeReader
from src.pipeline import run
from src.triple_verifier import export, verify

SITE = ROOT.parent / "docs" / ROOT.name


def save_image(name, img, width=1120):
    scaled = cv2.resize(img, (width, width * 9 // 16), interpolation=cv2.INTER_AREA)
    if not cv2.imwrite(
        str(SITE / (name + ".webp")), scaled[:, :, ::-1], [cv2.IMWRITE_WEBP_QUALITY, 83]
    ):
        raise OSError(name)


def evaluate(reader, image, cal, ref, name):
    assert image.shape == (1080, 1920, 3)
    result, enhanced, _water = run(reader, image, cal)
    result.update(reference_m=round(ref, 6), error_cm=round(100 * (result["level_m"] - ref), 3))
    save_image(name, image)
    if result["enhanced"]:
        save_image(name + "-enhanced", enhanced)
    return result


def main():
    SITE.mkdir(exist_ok=True, parents=True)
    cv2.setNumThreads(4)
    start = perf_counter()
    reader = GaugeReader()
    warm = frame("day")
    first, _, _ = run(reader, warm, K)
    report = {
        "model": MODEL,
        "revision": REVISION,
        "torch": torch.__version__,
        "cuda": torch.version.cuda,
        "device": torch.cuda.get_device_name(),
        "resolution": [1920, 1080],
        "first_frame_ms": first["elapsed_ms"],
        "startup_including_load_ms": round((perf_counter() - start) * 1000, 3),
        "method": "CUDA 同步，预热一帧。含增强、分割、投影和读数，不含文件读写、解码和绘图。",
        "reference": "人工水线像素按同一标尺换算，非仪器实测。夜间为降照加噪。",
        "cases": {},
        "series": [],
    }
    for key, (label, source, box, cal, y) in CASES.items():
        result = evaluate(reader, frame(key), cal, cal.elevation(y), key)
        result.update(label=label, source=source, crop=box, cal=asdict(cal), ref_waterline_y=y)
        report["cases"][key] = result
        print(key, result["level_m"], result["error_cm"], result["e_unit_px"], result["elapsed_ms"])
    report["provenance"] = (
        "Kollau 实拍派生 24 帧逐帧 CUDA 推理。球机和 RTU 为基于参考高程的可复现演练输入，含 RTU 漂移。"
    )
    rng = np.random.default_rng(20261228)
    for hour, image, reference in series_frames():
        result = evaluate(reader, image, K, reference, f"h{hour}")
        # Independent sensor fixtures, never derived from the model prediction.
        camera = round(reference + rng.uniform(-0.005, 0.005), 3)
        drift = 0.052 * np.exp(-(((hour - 15) / 1.55) ** 2))
        rtu = round(reference + rng.uniform(-0.006, 0.006) + drift, 3)
        row = verify(f"{hour:02}:00", camera, result.pop("level_m"), rtu)
        report["series"].append(dict(**row, **result, source="演练输入 + CUDA 推理"))
    rows = list(report["cases"].values()) + report["series"]
    report["stats"] = {
        "max_abs_error_cm": max(abs(r["error_cm"]) for r in rows),
        "max_ms": max(r["elapsed_ms"] for r in rows),
        "mean_ms": round(np.mean([r["elapsed_ms"] for r in rows]), 3),
        "alarms": sum(r["status"] == "检验不一致" for r in report["series"]),
    }
    physical = [r["e_unit_px"] for r in rows if r["e_unit_px"] is not None]
    report["stats"].update(
        frame_count=len(rows),
        min_5cm_px=min(physical, default=None),
        max_5cm_px=max(physical, default=None),
        case_mae_cm=round(
            float(np.mean([abs(r["error_cm"]) for r in report["cases"].values()])), 3
        ),
    )
    print(report["device"], report["first_frame_ms"], report["stats"])
    (REAL / "validation_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    for ext in ["csv", "json"]:
        export(report["series"], REAL / f"series.{ext}")
    (SITE / "data.js").write_text(
        "const report = " + json.dumps(report, ensure_ascii=False) + ";\n", encoding="utf8"
    )
    for r in rows:
        if (
            abs(r["error_cm"]) > 2
            or r["elapsed_ms"] > 1000
            or (r is not report["cases"]["virtual"] and not r["e_ok"])
        ):
            raise ValueError(f"未通过验收 {r}")
    if not 0 < report["stats"]["alarms"] < 24:
        raise ValueError("缺少校核场景")


if __name__ == "__main__":
    main()
