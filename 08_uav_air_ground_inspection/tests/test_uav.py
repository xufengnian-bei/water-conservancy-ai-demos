"""真实权重、真实输入及核查单契约回归。"""

import csv
import json

import pytest
import torch
from PIL import Image

from scripts.validate_uav import SITE, match
from src.mission_report import export, mission
from src.pipeline import CATALOG, REAL, SAMPLES, Pipeline, sample
from src.uav_detector import meets_height, thermal_regions


@pytest.fixture(scope="module")
def pipeline():
    return Pipeline("cuda")


@pytest.fixture(scope="module")
def results(pipeline):
    return [pipeline.run(sample(row), row["mode"], i) for i, row in enumerate(CATALOG, 1)]


def test_cuda(pipeline):
    assert torch.cuda.is_available()
    d = pipeline.detector
    assert all(next(model.parameters()).is_cuda for model in (d.dino, d.clip, d.seg))


@pytest.mark.parametrize("index", range(6))
def test_public_photo(results, index):
    row = CATALOG[index]
    refs = json.loads((SAMPLES / "references.json").read_text())[row["id"]]
    report, marked, layer = results[index]
    assert marked.size == layer.size == sample(row).size
    assert report["elapsed_ms"] > 0
    assert report["gps_type"] == "模拟航点"
    checks = match(refs, report["targets"])
    assert any(c["hit"] for c in checks)
    assert all(c["hit"] for c in checks if c["label"] != "船只")
    for item in report["targets"]:
        x, y, w, h = item["bbox"]
        assert 0 <= x < x + w <= report["width"] and 0 <= y < y + h <= report["height"]
        assert 0 < item["confidence"] <= 1 and item["advice"]
        assert item["height_px"] == h and item["meets_height"] == (h >= 20)
        if row["mode"] == "thermal":
            assert h >= 20 and item["clip_boat"] >= 0.5
            assert 0 < item["heat_peak"] <= 255
        else:
            assert isinstance(item["near_water"], bool)


def test_height_boundary(pipeline):
    assert not meets_height(19) and meets_height(20)
    image = sample(CATALOG[0]).resize((189, 151), Image.Resampling.LANCZOS)
    targets = pipeline.run(image, "thermal")[0]["targets"]
    assert any(t["height_px"] == 20 and t["meets_height"] for t in targets)
    small = image.resize((175, 140), Image.Resampling.LANCZOS)
    assert all(t["height_px"] >= 20 for t in pipeline.run(small, "thermal")[0]["targets"])


def test_empty_thermal_sky(pipeline):
    sky = sample(CATALOG[0]).crop((120, 20, 560, 140))
    assert not pipeline.run(sky, "thermal")[0]["targets"]


def test_boat_not_truck(results):
    targets = results[-1][0]["targets"]
    assert all(o["label"] != "工程车" for o in targets)
    assert any(not o["meets_height"] for o in targets)


def test_thermal_mask(results):
    import numpy as np

    gray, peaks = thermal_regions(np.asarray(sample(CATALOG[0])))
    x, y, w, h = results[0][0]["targets"][0]["bbox"]
    box = np.s_[y : y + h, x : x + w]
    assert gray[box][peaks[box]].max() == results[0][0]["targets"][0]["heat_peak"]


def test_bad_mode(pipeline):
    with pytest.raises(ValueError):
        pipeline.run(sample(CATALOG[0]), "radar")


@pytest.mark.parametrize("index", [0, 2, 5])
def test_export(results, index, tmp_path):
    data = results[index][0]
    path, table = export(data, tmp_path)
    assert json.loads(path.read_text()) == data
    with table.open(encoding="utf-8-sig") as f:
        records = list(csv.DictReader(f))
    assert len(records) == len(data["targets"])
    for record, target in zip(records, data["targets"]):
        assert record["waypoint"] == data["waypoint"]
        assert json.loads(record["bbox"]) == target["bbox"]
        assert record["advice"] == target["advice"]


def test_empty_report(tmp_path):
    data = mission("thermal", 0, [])
    path, table = export(data, tmp_path)
    assert not json.loads(path.read_text())["targets"]
    assert "未检出" in table.read_text(encoding="utf-8-sig")


def test_report_and_assets():
    data = json.loads((REAL / "validation_report.json").read_text())
    assert data == json.loads((SITE / "data.js").read_text().split("=", 1)[1].strip().rstrip(";"))
    assert data["targets"] == sum(len(r["mission"]["targets"]) for r in data["frames"])
    assert data["hits"] >= 11 and data["references"] == 12
    for row in CATALOG:
        assert row["source"] in (REAL / "SOURCES.md").read_text()
        for suffix in [".webp", "-layer.webp"]:
            with Image.open(SITE / (row["id"] + suffix)) as asset:
                assert asset.size == sample(row).size
    assert sum(p.stat().st_size for p in SITE.rglob("*") if p.is_file()) <= 8_000_000
