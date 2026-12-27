"""叠图与热图返回 BGR，图表保存为 PNG。"""

import cv2
import numpy as np

from .config import COLORS, LEVELS


def render(frame, mask):
    overlay = cv2.convertScaleAbs(frame, alpha=0.54)
    overlay[cv2.dilate(mask.astype(np.uint8), np.ones((2, 2), np.uint8)) > 0] = (55, 213, 255)
    # 固定色阶，避免将微量噪声按单帧最大值拉满。
    density = cv2.GaussianBlur(mask.astype(np.float32), (41, 41), 9)
    heat = cv2.applyColorMap(
        np.clip(density * 255 / 0.08, 0, 255).astype("uint8"), cv2.COLORMAP_TURBO
    )
    return overlay, cv2.addWeighted(frame, 0.42, heat, 0.58, 0)


def plot(report, path):
    from matplotlib import rc_context
    from matplotlib.figure import Figure
    from matplotlib.font_manager import fontManager

    names = {font.name for font in fontManager.ttflist}
    font = next(
        (
            f
            for f in ("Noto Sans CJK SC", "Noto Sans CJK JP", "Microsoft YaHei", "SimHei")
            if f in names
        ),
        None,
    )
    with rc_context({"font.family": font or "DejaVu Sans"}):
        fig = Figure(figsize=(10, 2.3), layout="constrained")
        ax = fig.subplots()
        rows = report["records"]
        times = [r["time_s"] for r in rows] + [report["duration_s"]]
        grades = [r["grade"] for r in rows]
        ax.step(times, grades + [grades[-1]], where="post", color="#155EEF")
        ax.scatter(times[:-1], grades, color=[COLORS[g] for g in grades], s=12, zorder=3)
        ax.set(
            yticks=range(5),
            yticklabels=LEVELS if font else ["0", "I", "II", "III", "IV"],
            xlabel="视频时间 (s)" if font else "Time (s)",
            xlim=(0, times[-1]),
            ylim=(-0.3, 4.3),
        )
        ax.grid(axis="y", color="#D7DFE8")
        ax.spines[:].set_visible(False)
        fig.savefig(path, dpi=120)
