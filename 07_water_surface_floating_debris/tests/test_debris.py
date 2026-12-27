"""实拍集 CUDA 回归，依赖离线权重，缺少 GPU 或缓存时直接失败。"""

import csv
import io
import json

import numpy as np
import pytest
import torch
from PIL import Image

from scripts.validate_debris import REAL, WEB, evaluate_small
from src.debris_detector import LABELS
from src.patrol_stats import export_orders, percentages, summarize, work_order
from src.pipeline import Pipeline, visualize

CATALOG = json.loads((REAL.parent / "catalog.json").read_text("utf-8"))
REPORT = json.loads((REAL / "validation_report.json").read_text("utf-8"))


def read_image(row):
    return np.asarray(Image.open(REAL / (row["id"] + ".jpg")).convert("RGB"))


@pytest.fixture(scope="module")
def batch():
    assert torch.cuda.is_available()
    engine = Pipeline()
    assert engine.roi.net.device.type == engine.detector.net.device.type == "cuda"
    engine.predict(read_image(CATALOG[0]))
    results = {}
    for meta in CATALOG:
        rgb = read_image(meta)
        pred, roi, mask = engine.predict(rgb)
        frame = {**meta, **pred}
        frame["small_hits"] = sum(m["target"] is not None for m in evaluate_small(frame))
        results[meta["id"]] = (frame, roi, mask)
    return results


@pytest.mark.parametrize("meta", CATALOG, ids=[r["id"] for r in CATALOG])
def test_real_inference(batch, meta):
    frame, roi, mask = batch[meta["id"]]
    assert 0 < frame["elapsed_ms"] <= 1000
    assert roi.any() and not np.any(mask & ~roi)
    assert frame["coverage_pct"] == round(100 * int(mask.sum()) / int(roi.sum()), 3)
    detected = frame["detections"]
    if meta["expected"] == "正常":
        assert not detected and not mask.any() and work_order(frame) is None
    else:
        assert {d["label"] for d in detected} == {meta["expected"]}
        assert mask.any()
    for d in detected:
        x, y, w, h = d["bbox"]
        assert 48 <= w <= frame["width"] - x and 48 <= h <= frame["height"] - y
        assert x >= 0 and y >= 0 and 0 < d["confidence"] <= 1
        assert d["small"] == (w <= 96 and h <= 96)
        assert mask[y : y + h, x : x + w].sum() >= d["pixels"] > 0
    assert sum(d["small"] for d in detected) == frame["small_count"]
    assert frame["small_hits"] == len(meta["small_boxes"])


def test_small_reference_matching(batch):
    refs = [f for f, _, _ in batch.values() if f["small_boxes"]]
    assert refs
    for f in refs:
        for box in f["small_boxes"]:
            assert all(48 <= size <= 96 for size in box[2:])
        matches = evaluate_small(f)
        assert all(m["iou"] >= 0.5 and m["target"] for m in matches)
        duplicate = {**f, "small_boxes": f["small_boxes"] * 2}
        assert sum(m["target"] is not None for m in evaluate_small(duplicate)) == len(matches)
        assert not any(m["target"] for m in evaluate_small({**f, "expected": "正常"}))


@pytest.mark.parametrize("dimension", ["basin", "district"])
def test_geography_and_completion(batch, dimension):
    frames = [f for f, _, _ in batch.values()]
    rows = summarize(frames, dimension)
    assert len(rows) > 1
    assert sum(row["share_pct"] for row in rows) == pytest.approx(100)
    assert sum(row["alerts"] for row in rows) == sum(bool(f["detections"]) for f in frames)
    assert sum(row["targets"] for row in rows) == sum(len(f["detections"]) for f in frames)
    for row in rows:
        assert set(row["classes"]) == set(LABELS)
        assert sum(row["classes"].values()) == row["targets"]
        assert sum(row["composition_pct"].values()) == pytest.approx(100 if row["targets"] else 0)
        assert row["completed"] == 0
        if not row["small_total"]:
            assert row["small_recall_pct"] is None
    assert all(
        r["completion_pct"] == 100 for r in summarize(frames, dimension, batch) if r["alerts"]
    )
    assert rows == REPORT[dimension]


def test_empty_groups(batch):
    clean = next(f for f, _, _ in batch.values() if not f["detections"])
    assert percentages({"a": 0, "b": 0}) == {"a": 0, "b": 0}
    row = summarize([clean], "basin")[0]
    assert row["completion_pct"] is None and row["share_pct"] == 0
    with pytest.raises(ValueError):
        summarize([clean], "segment")


def test_work_order_files(batch):
    orders = [work_order(f) for f, _, _ in batch.values() if f["detections"]]
    decoded = json.loads(export_orders(orders, "json"))
    csv_rows = list(csv.DictReader(io.StringIO(export_orders(orders, "csv").lstrip("\ufeff"))))
    assert len(csv_rows) == len(decoded) == len(REPORT["orders"]) > 0
    for row, obj in zip(csv_rows, decoded, strict=True):
        assert row["工单号"] == obj["工单号"] and row["责任段"] and row["流域"] and row["行政区划"]
        assert json.loads(row["目标明细"]) == obj["目标明细"]
        assert float(row["水面覆盖率(%)"]) == obj["水面覆盖率(%)"]
        assert (REAL / row["抓拍"]).is_file()
    with pytest.raises(ValueError):
        export_orders(orders, "xml")


def test_layers(batch):
    f, roi, covered = next(result for result in batch.values() if result[0]["detections"])
    rgb = read_image(f)
    for img in visualize(rgb, roi, covered, f["detections"]):
        assert img.shape == rgb.shape and not np.array_equal(rgb, img)


def test_sources_and_report():
    sources = (REAL / "SOURCES.md").read_text("utf-8")
    assert 5 <= len(CATALOG) <= 6 and len(CATALOG) == len(REPORT["frames"])
    assert {r["expected"] for r in CATALOG} == set(LABELS) | {"正常"}
    assert REPORT["passed"] and REPORT["max_ms"] <= 1000
    for f in REPORT["frames"]:
        assert f["source"].startswith("https://commons.wikimedia.org/")
        assert all(f[k] in sources for k in ("author", "license_url", "source", "url"))
        assert f["passed"]
        assert (f["width"], f["height"]) == Image.open(REAL / (f["id"] + ".jpg")).size


def test_static_site():
    assert sum(p.stat().st_size for p in WEB.rglob("*") if p.is_file()) <= 8_000_000
    assert "../site.css" in (WEB / "index.html").read_text("utf-8")
    js = (WEB / "data.js").read_text("utf-8").strip()
    assert json.loads(js.removeprefix("const report = ").removesuffix(";")) == REPORT
    for f in CATALOG:
        for mode in ("raw", "roi", "heat"):
            with Image.open(WEB / f"{f['id']}-{mode}.webp") as image:
                image.verify()


def test_gradio():
    from app import build_app

    assert "漂浮物" in build_app().title
