"""按视频时间顺序解码。每个采样区间取中心帧及其相邻的原始帧。"""

import csv
import json
import math
from collections import deque
from pathlib import Path

import cv2
import numpy as np

from .clip_weather import ClipWeather
from .config import DISCLAIMER, MODEL, REVISION, classify
from .event_tracker import EventTracker
from .rain_features import extract, physical_score


def windows(path, interval):
    cap = cv2.VideoCapture(str(path))
    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        if not cap.isOpened() or not 0 < fps < 1000:
            raise ValueError("无法打开视频或帧率异常")
        stride = max(3, round(fps * interval))
        frames = deque(maxlen=3)
        count = 0
        sample = None
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            count += 1
            frames.append(frame)
            if count % stride == (stride // 2 + 2) % stride and len(frames) == 3:
                sample = tuple(frames)
            if count % stride == 0:
                yield fps, count - stride, count, sample or tuple(frames)
                sample = None
        if count < 3:
            raise ValueError("至少需要三帧视频")
        if count % stride:
            yield fps, count - count % stride, count, sample or tuple(frames)
    finally:
        cap.release()


class RainfallPipeline:
    def __init__(self, device="auto"):
        self.clip = ClipWeather(device)

    def analyze(self, path, interval_s=0.5, on_frame=None):
        if not math.isfinite(interval_s) or interval_s <= 0:
            raise ValueError("采样间隔必须为正数")
        rows = []
        tracker = EventTracker()
        for fps, start, end, triplet in windows(path, interval_s):
            h, w = triplet[1].shape[:2]
            width = min(w, 768)
            images = [
                cv2.resize(x, (width, max(1, round(h * width / w))), interpolation=cv2.INTER_AREA)
                for x in triplet
            ]
            features, mask = extract(*images)
            physical = physical_score(features)
            semantic = self.clip.score(images[1])
            # 晴天的反光和流水也会产生大量亮纹，按气象证据降低物理项权重。
            gate = min(1.0, (semantic / 65) ** 2)
            raw = 0.7 * physical * gate + 0.3 * semantic
            row = dict(
                time_s=round(start / fps, 6),
                until_s=round(end / fps, 6),
                **{k: round(v, 6) for k, v in features.items()},
                physical_score=round(physical, 3),
                weather_gate=round(gate, 6),
                semantic_score=round(semantic, 3),
                raw_score=round(raw, 3),
            )
            if on_frame:
                on_frame(len(rows), images[1], mask)
            rows.append(row)
        # 以三窗中位数为中心，限制单窗偏差至一个等级宽度后做三角加权。
        raw = np.pad([r["raw_score"] for r in rows], 1, mode="edge")
        for i, row in enumerate(rows):
            local = raw[i : i + 3]
            center = np.median(local)
            robust = np.clip(local, center - 20, center + 20)
            score = round(float(np.average(robust, weights=(1, 2, 1))), 3)
            row.update(rain_score=score, **classify(score))
            tracker.update(row, row["until_s"])
        return dict(
            file=Path(path).name,
            duration_s=rows[-1]["until_s"],
            resolution=[w, h],
            fps=fps,
            interval_s=rows[0]["until_s"],
            runtime={
                "model": MODEL,
                "revision": REVISION,
                "hardware": self.clip.hardware,
                "device": str(self.clip.device),
            },
            disclaimer=DISCLAIMER,
            records=rows,
            **tracker.finish(),
        )


def export(report, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    js, csvfile = folder / "report.json", folder / "report.csv"
    js.write_text(
        json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2), encoding="utf8"
    )
    # 单表三类记录，保留每个数值列的单位和事件关联。
    groups = ("records", "events", "duty_log")
    fields = dict.fromkeys(k for group in groups for row in report[group] for k in row)
    with csvfile.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=["type", *fields, "disclaimer"])
        writer.writeheader()
        for group in groups:
            for row in report[group]:
                writer.writerow(dict(type=group, **row, disclaimer=report["disclaimer"]))
    return js, csvfile
