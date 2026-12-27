"""输入仅使用解码像素和帧率，点位名只用于工单。"""

from itertools import chain
from pathlib import Path

import cv2
import numpy as np

from .clip_occlusion import ClipOcclusion
from .quality_diagnostics import measure, regions, temporal
from .visualizer import overlay
from .work_order import create_order

ROOT = Path(__file__).resolve().parents[1]
REAL = ROOT / "samples/real"


def decide(m, scores, masks):
    top = max(scores, key=scores.get)
    if m["brightness"] < 12 and m["p95"] < 25 and m["valid_pct"] < 10 and m["dynamic_range"] < 45:
        return "黑屏故障", "暗场且有效像素不足"
    if m["freeze_s"]:
        return "假在线冻结", "连续帧近乎相同，缺少自然噪声抖动"
    if (
        m["saturation_pct"] > 55
        or (m["color_shift"] > 35 and (top == "色彩异常" or min(m["rgb_corr"]) < 0.1))
        or (top == "色彩异常" and m["saturation_pct"] > 20)
    ):
        return "色彩异常", "极端饱和或通道颜色分布异常"
    if m["sharpness"] < 15:
        return "失焦模糊", "高频细节不足，建议人工复核焦距"
    if top in ("蜘蛛网遮挡", "杂草遮挡") and scores[top] >= 0.6 and masks[top].mean() >= 0.01:
        return top, "局部纹理与遮挡语义一致"
    if masks["异物污渍"].any():
        return "异物污渍", "画面内部存在成片低对比暗斑，需复核"
    return "正常", "未触发图像或信号异常阈值"


def read_media(path):
    frame = (
        cv2.imread(str(path))
        if Path(path).suffix.lower() not in (".mp4", ".avi", ".mkv", ".mov", ".webm")
        else None
    )
    if frame is not None:
        return frame, {
            "frames": 1,
            "fps": None,
            "mae": None,
            "ssim": None,
            "freeze_s": 0,
            "freeze_start_s": None,
        }
    cap = cv2.VideoCapture(str(path))
    try:
        ok, first = cap.read()
        if not ok:
            raise ValueError("无法解码图片或视频")

        def remaining():
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                yield frame

        return first, temporal(chain([first], remaining()), cap.get(cv2.CAP_PROP_FPS))
    finally:
        cap.release()


class Diagnostics:
    def __init__(self, device="auto"):
        self.clip = ClipOcclusion(device)

    def analyze(self, path, point="临时点位"):
        frame, motion = read_media(path)
        m = measure(frame) | motion
        scores = self.clip.score(frame)
        top = max(scores, key=scores.get)
        masks = regions(frame)
        fault, reason = decide(m, scores, masks)
        mask = masks.get(fault, np.zeros(frame.shape[:2], dtype=bool))
        m["occlusion_pct"] = float(mask.mean() * 100) if fault != "失焦模糊" else 0.0
        m["clip_pct"] = scores[top] * 100
        result = {
            "point": point,
            "width": frame.shape[1],
            "height": frame.shape[0],
            "fault": fault,
            "reason": reason,
            "metrics": m,
            "clip_label": top,
            "clip_scores": scores,
            "order": create_order(point, fault),
        }
        return result, frame, mask, overlay(frame, mask, fault)
