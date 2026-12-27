"""流式解码与逐窗推理。每段视频独立维护基线和事件状态。"""

import csv
import json
import math
import time
from pathlib import Path

import cv2
import torch

from .clip_flood import ClipFlood
from .config import DISCLAIMER, REVISIONS, device_for
from .event_tracker import EventTracker
from .flood_segmenter import FloodSegmenter


class FloodPipeline:
    def __init__(self, device="auto"):
        self.device = device_for(device)
        self.segmenter = FloodSegmenter(self.device)
        self.clip = ClipFlood(self.device)

    def analyze(self, path, interval_s=0.25, on_frame=None):
        if not math.isfinite(interval_s) or interval_s <= 0:
            raise ValueError("采样间隔应大于 0 秒")
        tracker = EventTracker()
        previous = None
        start = time.perf_counter()
        cap = cv2.VideoCapture(str(path))
        try:
            fps = cap.get(cv2.CAP_PROP_FPS)
            if not cap.isOpened() or not 0 < fps < 10000:
                raise ValueError("视频无法解码或帧率无效")
            step = max(1, round(interval_s * fps))
            count = 0
            while cap.grab():
                frame_id = count
                count += 1
                if frame_id % step:
                    continue
                ok, frame = cap.retrieve()
                if not ok:
                    raise ValueError("视频帧损坏")
                if max(frame.shape[:2]) > 1280:
                    scale = 1280 / max(frame.shape[:2])
                    frame = cv2.resize(
                        frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA
                    )
                if previous is not None and previous.shape != frame.shape[:2]:
                    raise ValueError("请提供固定分辨率视频")
                semantic = self.clip.score(frame)
                region = self.segmenter.segment(frame, previous, semantic)
                tracker.update(
                    frame_id / fps, region.inundation_ratio, semantic, region.water_ratio
                )
                previous = region.flood_mask
                if on_frame:
                    on_frame(len(tracker.records) - 1, frame, region)
        finally:
            cap.release()
        if not tracker.records:
            raise ValueError("视频无有效画面")
        duration = round(count / fps, 4)
        tracker.finish(duration)
        elapsed = time.perf_counter() - start
        hardware = torch.cuda.get_device_name(self.device) if self.device.type == "cuda" else "CPU"
        return {
            "duration_s": duration,
            "interval_s": round(step / fps, 6),
            "fps": fps,
            "records": tracker.records,
            "events": tracker.events,
            "duty_log": tracker.duty_log,
            "runtime": {
                "hardware": hardware,
                "device": str(self.device),
                "models": REVISIONS,
                "torch": str(torch.__version__),
                "cuda": torch.version.cuda,
                "elapsed_s": round(elapsed, 3),
                "windows_per_s": round(len(tracker.records) / elapsed, 2),
            },
            "disclaimer": DISCLAIMER,
        }


def export(report, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    js, table = folder / "report.json", folder / "report.csv"
    js.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8"
    )
    rows = [dict(type=k, **r) for k in ("events", "duty_log", "records") for r in report[k]]
    with table.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        writer.writeheader()
        writer.writerows(rows)
    return js, table
