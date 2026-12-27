"""CUDA 实测全部图片和每个视频帧。秒级时钟联动与抓拍只使用清单选定的监测点。"""

import json
import sys
from collections import Counter
from pathlib import Path
from statistics import mean

import cv2
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import clip_spillway, spillway_detector
from src.pipeline import Pipeline, export_alerts, read_rgb
from src.station_archive import STATIONS

REAL = ROOT / "samples/real"


def decode(path):
    if path.suffix == ".jpg":
        yield 0, 0, read_rgb(path)
        return
    cap = cv2.VideoCapture(str(path))
    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if fps <= 0 or count <= 0:
            raise ValueError(f"无有效视频 {path}")
        for index in range(count):
            ok, bgr = cap.read()
            if not ok:
                raise ValueError(f"{path} 解码中断于 {index}")
            yield index, index / fps, cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    finally:
        cap.release()


def passes(r, expected):
    return (
        r["grade"] == expected
        and 0 < r["ms"] <= 1000
        and bool(r["boxes"]) == bool(expected)
        and all(min(w, h) >= 48 for x, y, w, h in r["boxes"])
    )


def write(name, data):
    (REAL / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def main():
    sources = json.loads((REAL / "sources.json").read_text())
    pipe = Pipeline()
    if not all(next(m.parameters()).is_cuda for m in (pipe.detector.model, pipe.clip.model)):
        raise RuntimeError("验收必须使用 CUDA")
    pipe.infer(read_rgb(REAL / "kurobe.jpg"))
    frames = []
    audit = []
    indices = Counter()
    for sample in sources:
        code = sample["station"]
        expected = sample["expected"]
        for index, second, rgb in decode(REAL / sample["file"]):
            if second in sample["seconds"]:
                n = indices[code]
                indices[code] += 1
                clock = f"{8 + n // 2:02d}:{30 * (n % 2):02d}:00"
                r, _ = pipe.monitor(
                    rgb, code, STATIONS[code].levels[n], clock, REAL, f"{code}-{n + 1:02d}"
                )
                r.update(
                    file=sample["file"],
                    second=second,
                    expected=expected,
                    passed=passes(r, expected),
                )
                frames.append(r)
                print(r["id"], r["state"], r["ms"], r["boxes"], r["passed"], flush=True)
            else:
                r, _ = pipe.infer(rgb)
            audit.append(
                {
                    "file": sample["file"],
                    "index": index,
                    "expected": expected,
                    "passed": passes(r, expected),
                    "grade": r["grade"],
                    "ms": r["ms"],
                    "boxes": r["boxes"],
                }
            )
    costs = [r["ms"] for r in audit]
    report = {
        "device": torch.cuda.get_device_name(),
        "cuda": torch.version.cuda,
        "torch": str(torch.__version__),
        "models": [spillway_detector.MODEL, clip_spillway.MODEL],
        "warmup": 1,
        "timing": "CUDA 同步，含预处理、双模型、后处理和叠图，不含加载、解码与写盘",
        "mean_ms": round(mean(costs), 3),
        "max_ms": max(costs),
        "p95_ms": sorted(costs)[int(0.95 * len(costs))],
        "total": len(costs),
        "passed": sum(r["passed"] for r in audit),
        "counts": Counter(r["grade"] for r in audit),
        "frames": frames,
        "profiles": {k: v.profile() for k, v in STATIONS.items()},
    }
    write("frame_audit.json", audit)
    write("validation_report.json", report)
    export_alerts(frames, REAL)
    print(report["device"], report["mean_ms"], report["p95_ms"], report["max_ms"], report["counts"])
    if (
        report["passed"] != report["total"]
        or {r["grade"] for r in frames} != {0, 1, 2}
        or len(frames) != sum(len(s["seconds"]) for s in sources)
    ):
        raise SystemExit("有验收项未通过")


if __name__ == "__main__":
    main()
