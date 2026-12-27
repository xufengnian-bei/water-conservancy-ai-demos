import csv
import json
import time
from pathlib import Path

import cv2
import numpy as np
import torch

from .clip_spillway import STATES, ClipSpillway, classify
from .spillway_detector import SpillwayDetector
from .station_archive import STATIONS
from .visualization import overlay


def read_rgb(path, second=0):
    if Path(path).suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
        bgr = cv2.imread(str(path))
    else:
        cap = cv2.VideoCapture(str(path))
        try:
            if second:
                cap.set(cv2.CAP_PROP_POS_MSEC, second * 1000)
            _, bgr = cap.read()
        finally:
            cap.release()
    if bgr is None:
        raise ValueError(f"无法读取 {path} @ {second}s")
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)


def save_rgb(path, rgb):
    path.parent.mkdir(exist_ok=True, parents=True)
    if not cv2.imwrite(str(path), cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)):
        raise OSError(path)


class Pipeline:
    def __init__(self, device="cuda", offline=True):
        self.device = torch.device(device)
        self.detector = SpillwayDetector(self.device, offline)
        self.clip = ClipSpillway(self.device, offline)

    def sync(self):
        if self.device.type == "cuda":
            torch.cuda.synchronize(self.device)

    def infer(self, rgb):
        if rgb.dtype != np.uint8 or rgb.ndim != 3 or rgb.shape[2] != 3:
            raise ValueError("需要 RGB uint8 图像")
        self.sync()
        start = time.perf_counter()
        mask, det = self.detector.detect(rgb)
        scores = self.clip.predict(rgb)
        grade = classify(scores, det)
        boxes = det["boxes"] if grade else []
        if not grade:
            mask.fill(False)
        visual = overlay(rgb, mask, boxes, grade)
        self.sync()
        ms = (time.perf_counter() - start) * 1000
        result = {
            "width": rgb.shape[1],
            "height": rgb.shape[0],
            "grade": grade,
            "state": STATES[grade],
            "clip": scores,
            "candidates": det,
            "boxes": boxes,
            "box_ratio": det["box_ratio"] if grade else 0,
            "foam_ratio": det["foam_ratio"] if grade else 0,
            "ms": round(ms, 3),
        }
        return result, visual

    def monitor(self, rgb, station, level, timestamp, folder, key):
        archive = STATIONS[station]
        reading = archive.reading(level)
        data, visual = self.infer(rgb)
        record = dict(
            id=key,
            station=station,
            name=archive.name,
            camera=archive.camera,
            timestamp=timestamp,
            telemetry="演示档案",
            **reading,
            **data,
            capture=None,
        )
        if data["grade"]:
            record["capture"] = f"captures/{key}.jpg"
            save_rgb(folder / record["capture"], visual)
        return record, visual


FIELDS = (
    "id",
    "timestamp",
    "station",
    "name",
    "camera",
    "state",
    "grade",
    "boxes",
    "box_ratio",
    "foam_ratio",
    "ms",
    "level_m",
    "delta_m",
    "storage",
    "telemetry",
    "capture",
)


def export_alerts(records, folder):
    alerts = [r for r in records if r["grade"]]
    folder.mkdir(exist_ok=True, parents=True)
    report, table = folder / "alerts.json", folder / "alerts.csv"
    report.write_text(json.dumps(alerts, indent=2, ensure_ascii=False) + "\n")
    with table.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        for r in alerts:
            writer.writerow({**r, "boxes": json.dumps(r["boxes"])})
    return report, table
