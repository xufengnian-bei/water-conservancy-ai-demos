"""统一核查单格式。航点均为演示坐标，不能用于导航或出勤。"""

import csv
import json
from pathlib import Path

FIELDS = (
    "id",
    "label",
    "bbox",
    "width_px",
    "height_px",
    "meets_height",
    "confidence",
    "clip_boat",
    "heat_peak",
    "near_water",
    "advice",
)


def mission(mode, index, targets):
    waypoint = f"WP-{index:02d}"
    items = []
    for number, target in enumerate(targets, 1):
        if not target["meets_height"]:
            advice = "目标过小，降低航高或变焦复拍。"
        elif "船" in target["label"]:
            advice = "联络水上巡查组，复拍船名、作业设备，核对采砂许可与作业范围。"
        elif target.get("near_water"):
            advice = "通知岸巡组复拍施工边界，核对涉水施工许可和岸线管理范围。"
        else:
            advice = "周边水域证据不足，扩大视野复拍并核实与岸线的关系。"
        items.append(dict(id=f"{waypoint}-{number:02d}", **target, advice=advice))
    return {
        "waypoint": waypoint,
        "mode": mode,
        "gps_type": "模拟航点",
        "longitude": round(120.12 + 0.003 * index, 6),
        "latitude": round(30.19 + 0.002 * index, 6),
        "status": "待人工复核" if items else "未检出",
        "targets": items,
    }


def export(report, directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (report["waypoint"] + ".json")
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    base = {k: v for k, v in report.items() if k != "targets"}
    with path.with_suffix(".csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=[*base, *FIELDS])
        writer.writeheader()
        for target in report["targets"] or [{}]:
            writer.writerow({**base, **target})
    return path, path.with_suffix(".csv")
