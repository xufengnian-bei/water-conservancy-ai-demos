"""按目标数统计分布。一个告警断面对应一张待复核的清理工单。"""

import csv
import io
import json
from collections import Counter, defaultdict

from .debris_detector import LABELS


def percentages(counts):
    """最大余数法分配 10000 个基点，避免四舍五入后合计偏差。"""
    total = sum(counts.values())
    if not total:
        return dict.fromkeys(counts, 0)
    units = {k: n * 10000 // total for k, n in counts.items()}
    order = sorted(counts, key=lambda k: (counts[k] * 10000) % total, reverse=True)
    for key in order[: 10000 - sum(units.values())]:
        units[key] += 1
    return {k: n / 100 for k, n in units.items()}


def rate(hits, total):
    return round(hits * 100 / total, 2) if total else None


def summarize(frames, dimension, completed=()):
    if dimension not in ("district", "basin"):
        raise ValueError("仅支持行政区划或流域")
    groups = defaultdict(list)
    for f in frames:
        groups[f[dimension]].append(f)
    rows = []
    for name, group in groups.items():
        counts = Counter(d["label"] for f in group for d in f["detections"])
        classes = {label: counts[label] for label in LABELS}
        alerts = [f for f in group if f["detections"]]
        hits = sum(f["small_hits"] for f in group)
        refs = sum(len(f["small_boxes"]) for f in group)
        done = sum(f["id"] in completed for f in alerts)
        rows.append(
            {
                "name": name,
                "frames": len(group),
                "targets": sum(classes.values()),
                "classes": classes,
                "composition_pct": percentages(classes),
                "alerts": len(alerts),
                "frame_rate_pct": rate(len(alerts), len(group)),
                "completed": done,
                "completion_pct": rate(done, len(alerts)),
                "small_hits": hits,
                "small_total": refs,
                "small_recall_pct": rate(hits, refs),
            }
        )
    shares = percentages({row["name"]: row["targets"] for row in rows})
    for row in rows:
        row["share_pct"] = shares[row["name"]]
    return sorted(rows, key=lambda row: -row["targets"])


def work_order(frame):
    if not frame["detections"]:
        return None
    counts = Counter(d["label"] for d in frame["detections"])
    return {
        "工单号": "ALG07-" + frame["id"],
        "责任段": frame["segment"],
        "行政区划": frame["district"],
        "流域": frame["basin"],
        "位置类型": frame.get("mapping", "示范映射"),
        "抓拍": frame["id"] + ".jpg",
        "图像宽度(px)": frame["width"],
        "图像高度(px)": frame["height"],
        "类别": "、".join(counts),
        "目标数": len(frame["detections"]),
        "水面覆盖率(%)": frame["coverage_pct"],
        "处置建议": "现场复核，确认后安排清捞并回传照片",
        "状态": "待复核",
        "目标明细": frame["detections"],
    }


def export_orders(orders, fmt):
    if fmt == "json":
        return json.dumps(orders, ensure_ascii=False, indent=2)
    if fmt != "csv":
        raise ValueError("仅支持 JSON 或 CSV")
    buf = io.StringIO()
    if orders:
        writer = csv.DictWriter(buf, fieldnames=orders[0].keys())
        writer.writeheader()
        for order in orders:
            row = {
                key: json.dumps(v, ensure_ascii=False) if isinstance(v, list) else v
                for key, v in order.items()
            }
            for key, v in row.items():
                if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")):
                    row[key] = "'" + v
            writer.writerow(row)
    return "\ufeff" + buf.getvalue()
