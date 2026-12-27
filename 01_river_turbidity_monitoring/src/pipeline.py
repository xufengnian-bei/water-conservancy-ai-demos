"""单图、多时相及视频抽帧共用的浑浊度监测管线。"""

import json
import math
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from .clip_scorer import ClipScorer
from .config import DISCLAIMER, Settings, grade_for
from .optical_features import analyze_optics
from .water_segmenter import WaterRegion, WaterSegmenter

type ImageSource = str | Path | Image.Image | np.ndarray


@dataclass
class Analysis:
    rgb: np.ndarray
    region: WaterRegion
    heat: np.ndarray
    report: dict


@dataclass
class MonitoringSeries:
    peak: Analysis
    report: dict


def read_rgb(source: ImageSource, max_edge: int) -> np.ndarray:
    if isinstance(source, np.ndarray):
        if source.ndim != 3 or source.shape[-1] != 3 or source.dtype != np.uint8 or not source.size:
            raise ValueError("图像数组应为非空 H × W × 3 的 RGB uint8")
        image = Image.fromarray(source)
    elif isinstance(source, Image.Image):
        image = ImageOps.exif_transpose(source)
    else:
        with Image.open(source) as handle:
            image = ImageOps.exif_transpose(handle)
    image.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
    return np.asarray(image.convert("RGB"))


def video_frames(path: str | Path, interval_s: float) -> Iterator[tuple[int, float, np.ndarray]]:
    if not math.isfinite(interval_s) or interval_s <= 0:
        raise ValueError("抽帧间隔必须是正数")
    cap = cv2.VideoCapture(str(path))
    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        if not cap.isOpened() or not math.isfinite(fps) or fps <= 0:
            raise ValueError("无法打开视频或读取帧率")
        frame, tick, target = 0, 0, 0
        step = max(1.0, fps * interval_s)
        while cap.grab():
            if frame == target:
                success, bgr = cap.retrieve()
                if not success:
                    raise ValueError(f"无法解码第 {frame} 帧")
                yield frame, frame / fps, cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                tick += 1
                target = round(tick * step)
            frame += 1
    finally:
        cap.release()


def export_json(report: dict, path: str | Path) -> Path:
    target = Path(path)
    target.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
    )
    return target


class TurbidityPipeline:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or Settings()
        self.segmenter = WaterSegmenter(self.settings)
        self.scorer = ClipScorer(self.settings)

    def analyze_image(self, source: ImageSource) -> Analysis:
        rgb = read_rgb(source, self.settings.max_edge)
        region = self.segmenter.segment(rgb)
        report = {
            "source": Path(source).name if isinstance(source, (str, Path)) else "图像",
            "water_ratio": round(region.water_ratio, 5),
            "sample_ratio": round(region.sample_ratio, 5),
            "glare_ratio": round(region.glare_ratio, 5),
            "fallback": region.fallback,
            "note": region.note,
            "disclaimer": DISCLAIMER,
            "semantic_weight": self.settings.semantic_weight,
        }
        if not region.mask.any():
            report.update(
                turbidity_score=None,
                semantic_score=None,
                optical_score=None,
                features={},
                grade=None,
                level=None,
                name="无法判定",
                ntu=None,
                alert="无有效数据",
            )
            return Analysis(rgb, region, np.zeros(region.mask.shape, np.float32), report)

        metrics, heat = analyze_optics(rgb, region.mask)
        semantic = self.scorer.score(rgb, region.mask)
        optical = metrics.pop("optical_score")
        weight = self.settings.semantic_weight
        score = round(weight * semantic + (1 - weight) * optical, 2)
        grade = grade_for(score)
        report.update(
            turbidity_score=score,
            semantic_score=round(semantic, 4),
            optical_score=optical,
            features=metrics,
            grade=grade.number,
            level=grade.label,
            name=grade.name,
            ntu=grade.ntu + " NTU",
            alert=grade.alert,
        )
        return Analysis(rgb, region, heat, report)

    def _series(
        self,
        observations: Iterable[tuple[ImageSource, dict]],
        mode: str,
        on_result: Callable[[Analysis], None] | None = None,
    ) -> MonitoringSeries:
        records = []
        peak = None
        highest = -1
        # 仅保留峰值画面的像素数据，避免视频长度决定显存或图像缓存大小。
        for index, (source, meta) in enumerate(observations, start=1):
            result = self.analyze_image(source)
            result.report.update(index=index, **meta)
            if on_result is not None:
                on_result(result)
            records.append(result.report)
            score = result.report["turbidity_score"]
            if peak is None or (score is not None and score > highest):
                peak = result
                if score is not None:
                    highest = score
        if peak is None:
            raise ValueError("没有可分析的画面")
        summary = {
            "mode": mode,
            "count": len(records),
            "records": records,
            "valid_count": sum(item["grade"] is not None for item in records),
            "fallback_count": sum(item["fallback"] for item in records),
            "peak_index": peak.report["index"] if highest >= 0 else None,
            "max_score": peak.report["turbidity_score"],
            "highest_alert": peak.report["alert"],
            "disclaimer": DISCLAIMER,
        }
        return MonitoringSeries(peak, summary)

    def analyze_batch(self, sources: Iterable[ImageSource]) -> MonitoringSeries:
        return self._series(((source, {}) for source in sources), "batch")

    def analyze_video(
        self,
        path: str | Path,
        interval_s: float = 1.0,
        *,
        on_frame: Callable[[Analysis], None] | None = None,
    ) -> MonitoringSeries:
        """可通过 on_frame 在释放非峰值画面前逐帧导出分析图。"""
        frames = (
            (rgb, {"frame": frame, "time_s": round(timestamp, 4), "source": Path(path).name})
            for frame, timestamp, rgb in video_frames(path, interval_s)
        )
        result = self._series(frames, "video", on_frame)
        result.report["interval_s"] = interval_s
        return result
