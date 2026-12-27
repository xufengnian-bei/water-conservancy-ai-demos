"""蓝色表示水体，橙色表示较前窗新增的水体。"""

import cv2
import numpy as np


def render(frame, region):
    mask = frame.copy()
    mask[region.flood_mask] = (239, 94, 21)
    overlay = cv2.addWeighted(frame, 0.52, mask, 0.48, 0)
    mask[region.expansion_mask] = (21, 139, 255)
    return overlay, cv2.addWeighted(frame, 0.4, mask, 0.6, 0)


def layers(region):
    """为浏览器生成无损透明图层，保留原视频时间轴与分辨率。"""
    for mask, color in (
        (region.flood_mask, (239, 94, 21, 125)),
        (region.expansion_mask, (21, 139, 255, 217)),
    ):
        layer = np.zeros((*mask.shape, 4), np.uint8)
        layer[mask] = color
        yield layer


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
        for key, color, label, en in (
            ("inundation_ratio", "#155EEF", "低洼区淹没占比 (%)", "Area (%)"),
            ("flood_score", "#B45309", "险情指数 (分)", "Score"),
        ):
            values = [r[key] for r in rows]
            ax.plot(times, values + [values[-1]], color=color, label=label if font else en)
        ax.set(xlabel="视频时间 (s)" if font else "Time (s)", xlim=(0, times[-1]), ylim=(0, 105))
        ax.grid(axis="y", color="#D7DFE8")
        ax.spines[:].set_visible(False)
        ax.legend(loc="upper left", frameon=False)
        fig.savefig(path, dpi=120)
