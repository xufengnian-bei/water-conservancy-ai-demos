"""用真实解码输入做端到端验证。期望类别只参与事后计分。"""

import argparse
import json
import sys
from pathlib import Path
from time import perf_counter

import cv2
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.clip_occlusion import MODEL, REVISION
from src.pipeline import REAL, Diagnostics
from src.work_order import export_orders, now

CASES = [
    ("river.jpg", "上游河道", "正常"),
    ("web.jpg", "水库坝前", "蜘蛛网遮挡"),
    ("grass.jpg", "堤岸巡查", "杂草遮挡"),
    ("black.png", "泵站前池", "黑屏故障"),
    ("cast.png", "引水渠首", "色彩异常"),
    ("freeze.mp4", "泄洪闸下游", "假在线冻结"),
]


def main(device):
    engine = Diagnostics(device)
    rows = []
    output = REAL / "overlays"
    output.mkdir(exist_ok=True)
    for i, (file, point, expected) in enumerate(CASES, 1):
        start = perf_counter()
        result, _, _, image = engine.analyze(REAL / file, point)
        elapsed = perf_counter() - start
        passed = result["fault"] == expected
        result.update(
            file=file,
            station=f"CAM-{i:02d}",
            expected=expected,
            correct=passed,
            origin="实拍" if i <= 3 else "信号故障注入",
            elapsed_ms=round(elapsed * 1000, 2),
        )
        rows.append(result)
        if not cv2.imwrite(str(output / (Path(file).stem + ".jpg")), image):
            raise OSError("叠图写入失败")
        print(file, result["fault"], passed, result["metrics"]["freeze_s"], "s")
    count = sum(r["correct"] for r in rows)
    report = {
        "model": MODEL,
        "revision": REVISION,
        "device": str(engine.clip.device),
        "hardware": engine.clip.hardware,
        "torch": torch.__version__,
        "cuda": torch.version.cuda,
        "validated_at": now().isoformat(),
        "total": len(rows),
        "correct": count,
        "accuracy": count / len(rows),
        "results": rows,
    }
    (REAL / "validation_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    )
    export_orders([r["order"] for r in rows if r["order"]], REAL)
    print(report["hardware"], f"{count}/{len(rows)}", f"{report['accuracy']:.1%}")
    if (
        count != len(rows)
        or any(bool(r["order"]) != (r["expected"] != "正常") for r in rows)
        or abs(rows[-1]["metrics"]["freeze_s"] - 6) > 0.01
    ):
        raise SystemExit("验收未通过")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", choices=["cpu", "cuda", "auto"], default="cuda")
    main(parser.parse_args().device)
