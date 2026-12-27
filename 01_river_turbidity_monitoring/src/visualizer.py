"""RGB 水面叠加、连续伪彩色热力图与时序曲线。"""

from functools import lru_cache

import cv2
import numpy as np
from matplotlib import font_manager
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator

from .config import GRADES, grade_for


def mask_overlay(rgb: np.ndarray, mask: np.ndarray) -> np.ndarray:
    result = rgb.copy()
    result[mask] = rgb[mask] * 0.60 + np.array([0, 218, 210]) * 0.40
    contours, _ = cv2.findContours(
        mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    cv2.drawContours(result, contours, -1, (127, 255, 240), max(1, rgb.shape[1] // 600))
    result[~mask] = rgb[~mask]
    return result


def heat_overlay(rgb: np.ndarray, mask: np.ndarray, heat: np.ndarray) -> np.ndarray:
    result = rgb.copy()
    if not mask.any():
        return result
    # 归一化卷积，防止岸边的零值拉低泥沙响应。
    sigma = max(1, min(mask.shape) / 115)
    norm = cv2.GaussianBlur(mask.astype(np.float32), (0, 0), sigma)
    local = cv2.GaussianBlur(heat, (0, 0), sigma)[mask] / np.maximum(norm[mask], 1e-6)
    palette = np.array([tuple(bytes.fromhex(g.color[1:])) for g in GRADES])
    colors = np.stack(
        [np.interp(local, [10, 30, 50, 70, 90], channel) for channel in palette.T], axis=1
    )
    result[mask] = rgb[mask] * 0.32 + colors * 0.68
    return result


@lru_cache
def _chinese_font():
    for family in (
        "Noto Sans CJK SC",
        "Microsoft YaHei",
        "PingFang SC",
        "SimHei",
        "Noto Sans CJK JP",
    ):
        try:
            path = font_manager.findfont(family, fallback_to_default=False)
            return font_manager.FontProperties(fname=path)
        except ValueError:
            continue
    return None


def trend_chart(records: list[dict], *, compact: bool = False) -> np.ndarray:
    """时间单位为秒，批量任务按图像输入顺序。缺测点保留断线。"""
    video = "time_s" in records[0]
    x = [item["time_s"] if video else item["index"] for item in records]
    y = [item["turbidity_score"] for item in records]
    colors = [grade_for(v).color if v is not None else "none" for v in y]
    font = _chinese_font()
    # 静态站的图表只占半栏，缩短坐标轴以保持刻度文字在小屏幕上可读。
    size, dpi = ((5.4, 2.25), 200) if compact else ((10.6, 3.1), 115)
    fig = Figure(figsize=size, dpi=dpi, layout="constrained")
    canvas = FigureCanvasAgg(fig)
    axes = fig.subplots()
    for i, grade in enumerate(GRADES):
        axes.axhspan(i * 20, (i + 1) * 20, color=grade.color, alpha=0.085, lw=0)
        axes.text(
            1.012,
            (i + 0.5) / 5,
            grade.label,
            color=grade.color,
            weight="bold",
            transform=axes.transAxes,
            va="center",
        )
    axes.plot(x, y, color="#1A536F", lw=2)
    axes.scatter(x, y, c=colors, s=58, edgecolors="white", zorder=3)
    if len(x) <= 16:
        axes.set_xticks(x)
    else:
        axes.xaxis.set_major_locator(MaxNLocator(nbins=10, integer=not video))
    axes.set(ylim=(-3, 103), yticks=range(0, 101, 20))
    axes.grid(axis="y", color="#C1D4DE", lw=0.6, ls="--")
    axes.spines[:].set_visible(False)
    axes.tick_params(length=0, colors="#47627A", pad=6)
    label = ("时间（秒）" if video else "图像序号") if font else ("Time (s)" if video else "Image")
    axes.set_xlabel(label, fontproperties=font, color="#47627A")
    axes.set_ylabel("浑浊度指数" if font else "Score", fontproperties=font, color="#47627A")
    canvas.draw()
    return np.asarray(canvas.buffer_rgba())[:, :, :3].copy()
