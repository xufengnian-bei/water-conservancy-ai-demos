"""端到端验收使用本地缓存的真实 CLIP 和 Commons 样本。"""

import csv
import json
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
import pytest
import torch

from src.pipeline import REAL, ROOT, Diagnostics, read_media
from src.quality_diagnostics import measure, temporal
from src.work_order import STATES, advance, create_order, export_orders

CASES = [
    ("river.jpg", "正常"),
    ("web.jpg", "蜘蛛网遮挡"),
    ("grass.jpg", "杂草遮挡"),
    ("black.png", "黑屏故障"),
    ("cast.png", "色彩异常"),
    ("freeze.mp4", "假在线冻结"),
]


@pytest.fixture(scope="module")
def engine():
    return Diagnostics()


@pytest.fixture(scope="module")
def river():
    return cv2.imread(str(REAL / "river.jpg"))


@pytest.mark.parametrize("file,fault", CASES)
def test_real_pipeline(engine, file, fault, tmp_path):
    # 去除语义文件名，使用统一点位名。
    path = tmp_path / ("capture" + Path(file).suffix)
    path.write_bytes((REAL / file).read_bytes())
    result, original, mask, visual = engine.analyze(path, "巡查点")
    assert result["fault"] == fault
    assert len(result["clip_scores"]) == 5
    assert sum(result["clip_scores"].values()) == pytest.approx(1)
    assert result["metrics"]["clip_pct"] == pytest.approx(100 * max(result["clip_scores"].values()))
    assert engine.clip.model.device.type == ("cuda" if torch.cuda.is_available() else "cpu")
    assert original.shape == visual.shape
    assert mask.dtype == bool and mask.shape == original.shape[:2]
    if fault in ("蜘蛛网遮挡", "杂草遮挡"):
        assert result["clip_label"] == fault
        assert 0 < mask.mean() < 1
        assert result["metrics"]["occlusion_pct"] == pytest.approx(100 * mask.mean())
    else:
        assert not mask.any()
    if fault == "正常":
        assert result["order"] is None and np.array_equal(original, visual)
    else:
        assert result["order"]["fault"] == fault
        assert not np.array_equal(original, visual)
    if file.endswith("mp4"):
        m = result["metrics"]
        assert m["frames"] == 60 and m["fps"] == 10
        assert m["freeze_s"] == 6 and m["freeze_start_s"] == 0
        assert m["ssim"] == pytest.approx(1) and m["mae"] == 0
        assert result["clip_label"] == "正常"
    else:
        assert result["metrics"]["ssim"] is None and result["metrics"]["mae"] is None


def test_signal_measures(river):
    normal = measure(river)
    black = measure(cv2.imread(str(REAL / "black.png")))
    cast = measure(cv2.imread(str(REAL / "cast.png")))
    for key in ["brightness", "valid_pct", "dynamic_range", "p95"]:
        assert normal[key] > black[key] == 0
    assert cast["color_shift"] > normal["color_shift"]
    assert cast["saturation_pct"] > normal["saturation_pct"]
    assert all(-1.001 <= r <= 1.001 for r in cast["rgb_corr"])


def test_noisy_static_scene(river):
    rng = np.random.default_rng(11)
    view = cv2.resize(river, (160, 90)).astype(np.int16)
    noisy = (
        np.clip(view + rng.integers(-2, 3, size=view.shape), 0, 255).astype("uint8")
        for _ in range(40)
    )
    result = temporal(noisy, 10)
    assert result["mae"] > 0.1 and result["ssim"] < 1
    assert not result["freeze_s"]


def test_freeze_only_longest_contiguous_run(river):
    a = cv2.resize(river, (96, 54))
    b = cv2.flip(a, 1)
    result = temporal([a] * 14 + [b] * 25 + [a] * 19, 10)
    assert result["static_run_s"][38:40] == [2.5, 0]
    assert result["freeze_s"] == 2.5 and result["freeze_start_s"] == 1.4
    assert temporal([a] * 19 + [b] * 19, 10)["freeze_s"] == 0


@pytest.mark.parametrize("fps", [0, -1, float("nan")])
def test_invalid_fps(fps):
    with pytest.raises(ValueError):
        temporal([], fps)


def test_bad_input(tmp_path):
    with pytest.raises(ValueError):
        read_media(tmp_path / "missing.mp4")
    with pytest.raises(ValueError):
        temporal([], 10)


@pytest.mark.parametrize("fault", ["失焦模糊", "异物污渍", "色彩异常"])
def test_additional_defects(engine, river, tmp_path, fault):
    frame = river.copy()
    if fault == "失焦模糊":
        frame = cv2.GaussianBlur(frame, (55, 55), 11)
    elif fault == "异物污渍":
        frame[170:530, 480:800] = 31
    else:
        for i, color in enumerate(
            [
                (255, 255, 255),
                (0, 255, 255),
                (255, 255, 0),
                (0, 255, 0),
                (255, 0, 255),
                (0, 0, 255),
                (255, 0, 0),
                (0, 0, 0),
            ]
        ):
            frame[:, 160 * i : 160 * (i + 1)] = color
    assert cv2.imwrite(str(tmp_path / "frame.png"), frame)
    result, _, mask, _ = engine.analyze(tmp_path / "frame.png")
    assert result["fault"] == fault
    if fault == "异物污渍":
        assert mask[360, 640] and not mask[10, 10]


def test_order_lifecycle_and_exports(tmp_path):
    orders = [create_order("坝前,1", fault) for _, fault in CASES[1:]]
    assert len({o["id"] for o in orders}) == 5
    assert create_order("上游", "正常") is None
    order = orders[0]
    assert order["status"] == STATES[0]
    delta = datetime.fromisoformat(order["due_at"]) - datetime.fromisoformat(order["triggered_at"])
    assert delta.total_seconds() == 3600 * order["sla_h"] > 0
    for status in STATES[1:]:
        assert advance(order)["status"] == status
    assert [item["status"] for item in order["history"]] == STATES
    with pytest.raises(ValueError):
        advance(order)
    data, table = export_orders(orders, tmp_path)
    assert json.loads(data.read_text()) == orders
    with table.open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 5 and rows[0]["point"] == "坝前,1"
    assert json.loads(rows[0]["history"]) == order["history"]


def test_csv_formula_escape(tmp_path):
    order = create_order("=1+1", "色彩异常")
    _, table = export_orders([order], tmp_path)
    with table.open(encoding="utf-8-sig") as f:
        assert next(csv.DictReader(f))["point"] == "'=1+1"


def test_static_report_and_budget():
    site = ROOT.parent / "docs" / ROOT.name
    report = json.loads((REAL / "validation_report.json").read_text())
    assert report["correct"] == report["total"] == len(CASES)
    data = json.loads((site / "data.js").read_text().removeprefix("const report = ").rstrip(";\n"))
    assert data["revision"] == report["revision"]
    assert "../site.css" in (site / "index.html").read_text()
    assert sum(p.stat().st_size for p in site.rglob("*") if p.is_file()) <= 8_000_000
    for r, source in zip(data["results"], report["results"], strict=True):
        assert r["fault"] == source["fault"] and r["file"] == source["file"]
        for key in ("occlusion_pct", "freeze_s", "brightness"):
            assert r["metrics"][key] == pytest.approx(source["metrics"][key])
        if r["order"]:
            assert r["order"]["fault"] == r["fault"]
            assert r["order"]["status"] == STATES[0]
        for suffix in ["", "-thumb", "-overlay"]:
            assert (site / "media" / (r["key"] + suffix + ".webp")).is_file()
    assert (site / "media/freeze.mp4").read_bytes() == (REAL / "freeze.mp4").read_bytes()
