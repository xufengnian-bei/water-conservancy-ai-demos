"""实拍节选与综合视频使用同一条推理管线，文件信息仅用于溯源。"""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.config import DEMO, REAL, grade_for
from src.pipeline import FloodPipeline


def validate(device="auto", on_frame=None):
    pipe = FloodPipeline(device)
    clips = []
    for src in json.loads((REAL / "sources.json").read_text()):
        path = REAL / src["file"]
        run = pipe.analyze(path)
        metrics = {
            key: round(mean(r[key] for r in run["records"]), 3)
            for key in ("water_ratio", "inundation_ratio", "semantic_score", "flood_score")
        }
        print(src["file"], metrics, flush=True)
        clips.append(
            dict(
                **src,
                **metrics,
                grade=grade_for(metrics["flood_score"]),
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                runtime=run["runtime"],
                windows=len(run["records"]),
            )
        )
    report = pipe.analyze(DEMO, on_frame=on_frame)
    report["context"] = "多地实拍拼接，切镜和相机运动会引起面积跳变，速率仅指影像占比变化。"
    result = {
        "clips": clips,
        "report": report,
        "sha256": hashlib.sha256(DEMO.read_bytes()).hexdigest(),
    }
    (REAL / "validation_report.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
    )
    print(report["runtime"], report["events"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", default="auto")
    validate(parser.parse_args().device)
