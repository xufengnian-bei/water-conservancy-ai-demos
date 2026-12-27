import csv
import json
import math
from pathlib import Path

LIMIT_CM = 2.0


def verify(time, camera_m, ai_m, rtu_m):
    if not all(math.isfinite(v) for v in (camera_m, ai_m, rtu_m)):
        raise ValueError("三源水位必须为有限数值")
    ca, ar, cr = [round(abs(d) * 100, 8) for d in (camera_m - ai_m, ai_m - rtu_m, camera_m - rtu_m)]
    diff = max(ca, ar, cr)
    reason = "三源互差均在容差内"
    if diff > LIMIT_CM:
        if min(ar, cr) > LIMIT_CM >= ca:
            reason = "疑似 RTU 漂移，核查传感器"
        elif min(ca, cr) > LIMIT_CM >= ar:
            reason = "球机读数突变，检查水花干扰"
        elif min(ca, ar) > LIMIT_CM >= cr:
            reason = "中心 AI 偏离，复核水线"
        else:
            reason = "来源未定，待人工复核"
    return {
        "time": time,
        "camera_m": camera_m,
        "ai_m": ai_m,
        "rtu_m": rtu_m,
        "camera_ai_cm": ca,
        "ai_rtu_cm": ar,
        "camera_rtu_cm": cr,
        "max_diff_cm": diff,
        "status": "检验一致" if diff <= LIMIT_CM else "检验不一致",
        "reason": reason,
    }


def verify_series(records):
    rows = []
    for record in records:
        rows.append(verify(**record))
    return rows


def export(rows, path):
    path = Path(path)
    if path.suffix == ".json":
        path.write_text(
            json.dumps(rows, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
    elif path.suffix == ".csv" and rows:
        with path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
    else:
        raise ValueError("需要非空 CSV 或 JSON 台账")
