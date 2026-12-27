"""分数边界按左闭右开解释，最高一级含 100。"""

from bisect import bisect_right
from math import isfinite
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"
REAL = SAMPLES / "real"
DEMO = SAMPLES / "rainfall_duty_demo.mp4"
MODEL = "openai/clip-vit-base-patch32"
REVISION = "3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268"
DISCLAIMER = "视觉估算仅供防汛视频值守辅助，实际水文统计请以雨量计实测为准。"
LEVELS = ("无雨", "小雨", "中雨", "大雨", "暴雨")
ALERTS = ("正常值守", "关注", "蓝色预警", "黄色预警", "红色告警")
COLORS = ("#15803D", "#1D4ED8", "#B45309", "#C2410C", "#B91C1C")
EDGES = (0, 18, 38, 58, 78, 100)


def classify(score: float) -> dict:
    if not isfinite(score) or not 0 <= score <= 100:
        raise ValueError("降雨指数必须在 0–100 之间")
    grade = bisect_right(EDGES[1:-1], score)
    # 暴雨无规定上限，演示线性延伸至 40 mm/h。
    low, high = ((0, 0), (0.5, 2.5), (2.5, 8), (8, 16), (16.01, 40))[grade]
    fraction = (score - EDGES[grade]) / (EDGES[grade + 1] - EDGES[grade])
    return {
        "grade": grade,
        "level": LEVELS[grade],
        "alert_level": ALERTS[grade],
        "mm_per_hour": round(low + fraction * (high - low), 3),
    }
