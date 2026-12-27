"""Independent checks. Integration tests deliberately require local weights and CUDA."""

import csv
import json
from hashlib import sha256
from pathlib import Path

import numpy as np
import pytest
import torch

from scripts.cases import CASES, REAL, frame, series_frames
from scripts.download_real_gauges import PHOTOS
from src.gauge_reader import MODEL, Calibration, GaugeReader, pitch_px
from src.pipeline import run
from src.preprocess import enhance, robust_rows
from src.triple_verifier import export, verify, verify_series
from src.visualization import overlay

SITE = Path(__file__).resolve().parents[2] / "docs" / "05_water_gauge_level_verification"
REPORT = json.loads((REAL / "validation_report.json").read_text())


@pytest.fixture(scope="module")
def reader():
    assert torch.cuda.is_available()
    reader = GaugeReader()
    assert next(reader.model.parameters()).is_cuda
    reader.segment(frame("day"))
    return reader


@pytest.mark.parametrize("name,_,author,lic,digest", PHOTOS)
def test_attribution(name, _, author, lic, digest):
    assert sha256((REAL / (name + ".jpg")).read_bytes()).hexdigest() == digest
    sources = (REAL / "SOURCES.md").read_text()
    assert author in sources and lic in sources and _.split("/")[-1] in sources


@pytest.mark.parametrize("key", CASES)
def test_cuda_calibration(reader, key):
    _, _, _, cal, reference = CASES[key]
    rgb = frame(key)
    assert rgb.shape == (1080, 1920, 3)
    r, enhanced, water = run(reader, rgb, cal)
    assert water.shape == (1080, 1920) and 0 <= water.min() < water.max() <= 1.00001
    assert r["enhanced"] == (key == "night")
    assert 0 < r["elapsed_ms"] <= 1000
    assert abs(r["waterline_y"] - reference) / cal.px_per_cm <= 2
    assert abs(r["level_m"] - cal.elevation(reference)) <= 0.02
    assert r["reading_cm"] == pytest.approx(100 * r["level_m"], abs=0.001)
    assert r["waterline_y"] == REPORT["cases"][key]["waterline_y"]
    if key == "virtual":
        assert r["e_unit_px"] is None
    else:
        assert r["e_ok"] and r["e_unit_px"] > 25
        assert r["e_unit_px"] == pytest.approx(5 * cal.px_per_cm, rel=0.05)
    painted = overlay(enhanced, r, cal, water)
    assert painted.shape == rgb.shape and not np.array_equal(enhanced, painted)


def test_image_preprocessing():
    img = frame("night")
    boosted, luma = enhance(img)
    assert boosted.mean() > img.mean() * 2 and luma < 48
    assert pitch_px(frame("day")[:620, 870:1000, 0], 24.7) > 25
    assert pitch_px(frame("day")[:620, 870:1000, 0], 1) is None
    assert np.array_equal(robust_rows(np.array([[7, 7, 200], [7, 7, 7], [7, 7, 7]])), [7] * 3)


def test_two_point():
    c = Calibration.two_points(10, 40, 100, 6.50, 350, 6.25, zero_m=5)
    assert c.px_per_cm == 10
    assert c.elevation(200) == pytest.approx(6.4)
    assert c.elevation(410) == pytest.approx(6.19)


@pytest.mark.parametrize("y,m", [(100, 5.8), (110, 6.0), (110, 6.1), (float("nan"), 5.8)])
def test_bad_points(y, m):
    with pytest.raises(ValueError):
        Calibration.two_points(10, 40, 100, 6, y, m)


@pytest.mark.parametrize(
    "levels,label,reason",
    [
        ((6.00, 6.01, 6.02), "检验一致", "容差"),
        ((6.00, 6.01, 6.02001), "检验不一致", "人工"),
        ((6.00, 6.01, 6.05), "检验不一致", "RTU"),
        ((6.05, 6.00, 6.01), "检验不一致", "水花"),
        ((6.01, 6.05, 6.00), "检验不一致", "中心 AI"),
        ((5.98, 6.00, 6.02), "检验不一致", "人工"),
    ],
)
def test_threshold(levels, label, reason):
    row = verify("01:00", *levels)
    assert row["status"] == label and reason in row["reason"]
    assert row["max_diff_cm"] == pytest.approx((max(levels) - min(levels)) * 100)


def test_invalid_measurement():
    with pytest.raises(ValueError):
        verify("00:00", 1, 2, float("nan"))


def test_all_hours(reader, tmp_path):
    stored = json.loads((REAL / "series.json").read_text())
    assert stored == REPORT["series"] and len(stored) == 24
    records = []
    for hour, image, ref in series_frames():
        row = stored[hour]
        r, _, _ = run(reader, image, CASES["day"][3])
        assert r["level_m"] == row["ai_m"]
        assert abs(ref - row["ai_m"]) <= 0.02
        assert 0 < r["elapsed_ms"] <= 1000 and r["e_unit_px"] > 25
        assert row["time"] == f"{hour:02}:00"
        records.append({k: row[k] for k in ("time", "camera_m", "ai_m", "rtu_m")})
    verified = verify_series(records)
    assert all(r.items() <= s.items() for r, s in zip(verified, stored, strict=True))
    assert [r["time"] for r in verified if r["status"] == "检验不一致"] == [
        "14:00",
        "15:00",
        "16:00",
    ]
    export(verified, tmp_path / "test.json")
    export(verified, tmp_path / "test.csv")
    assert json.loads((tmp_path / "test.json").read_text()) == verified
    with (tmp_path / "test.csv").open(encoding="utf-8-sig") as f:
        assert [r["status"] for r in csv.DictReader(f)] == [r["status"] for r in verified]


def test_static():
    assert REPORT["model"] == MODEL and "5090" in REPORT["device"]
    assert REPORT["stats"]["max_ms"] <= 1000 and REPORT["stats"]["max_abs_error_cm"] <= 2
    assert json.loads((SITE / "data.js").read_text().split("=", 1)[1].strip().rstrip(";")) == REPORT
    assert sum(p.stat().st_size for p in SITE.rglob("*") if p.is_file()) <= 8_000_000
    assert "../site.css" in (SITE / "index.html").read_text()
    for name, row in list(REPORT["cases"].items()) + [
        (f"h{i}", r) for i, r in enumerate(REPORT["series"])
    ]:
        assert (SITE / f"{name}.webp").is_file()
        if row["enhanced"]:
            assert (SITE / f"{name}-enhanced.webp").is_file()


def test_gradio(reader):
    import app

    assert app.build_app().blocks
    image, *inputs = app.select_case("night")
    assert inputs[-2:] == [None, None]
    _, html, files = app.analyze(image, *inputs[:-2], 6.23, 6.32)
    assert "检验不一致" in html and len(files) == 2
