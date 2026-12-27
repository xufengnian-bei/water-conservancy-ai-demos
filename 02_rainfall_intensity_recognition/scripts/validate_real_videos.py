"""独立验证每条节选与整段演示，推理模块仅接收视频像素和时间。"""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.config import DEMO, REAL, classify
from src.pipeline import RainfallPipeline


def validate(device="auto", on_frame=None):
    pipeline = RainfallPipeline(device)
    clips = []
    for source in json.loads((REAL / "sources.json").read_text()):
        path = REAL / source["file"]
        report = pipeline.analyze(path)
        keys = (
            "streak_density",
            "streak_intensity",
            "temporal_energy",
            "visibility_haze",
            "physical_score",
            "semantic_score",
            "rain_score",
        )
        stats = {k: round(mean(r[k] for r in report["records"]), 6) for k in keys}
        summary = {
            **source,
            **stats,
            **classify(stats["rain_score"]),
            "duration_s": report["duration_s"],
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        clips.append(summary)
        print(source["file"], summary["level"], stats, flush=True)
    demo = pipeline.analyze(DEMO, on_frame=on_frame)
    print(demo["runtime"], demo["events"], demo["duty_log"])
    validation = {
        "clips": clips,
        "report": demo,
        "sha256": hashlib.sha256(DEMO.read_bytes()).hexdigest(),
    }
    (REAL / "validation_report.json").write_text(
        json.dumps(validation, ensure_ascii=False, indent=2)
    )
    return validation


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", default="auto")
    validate(parser.parse_args().device)
