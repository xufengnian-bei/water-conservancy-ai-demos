"""CUDA 实机回归。连通域边界独立使用像素矩阵测量，不替代模型推理。"""

import csv
import json
from collections import Counter
from pathlib import Path
from statistics import mean

import cv2
import numpy as np
import pytest
import torch

from src.clip_spillway import STATES
from src.pipeline import export_alerts, read_rgb
from src.spillway_detector import components
from src.station_archive import STATIONS

ROOT = Path(__file__).resolve().parents[1]
REAL = ROOT / "samples/real"
SOURCES = json.loads((REAL / "sources.json").read_text())
REPORT = json.loads((REAL / "validation_report.json").read_text())
CASES = [(s, t) for s in SOURCES for t in s["seconds"]]


@pytest.fixture(scope="module")
def pipe():
    assert torch.cuda.is_available()
    from app import engine as get_engine

    engine = get_engine()
    for model in (engine.detector.model, engine.clip.model):
        assert next(model.parameters()).is_cuda
        assert not model.training
    engine.infer(read_rgb(REAL / "kurobe.jpg"))
    return engine


@pytest.mark.parametrize("sample,t", CASES, ids=[f"{s['file']}-{t}s" for s, t in CASES])
def test_gpu_frame(pipe, sample, t, tmp_path):
    rgb = read_rgb(REAL / sample["file"], t)
    code = sample["station"]
    # 对所有场景一律设为汛限，验证水位和时间不决定模型分级。
    result, visual = pipe.monitor(rgb, code, STATIONS[code].limit_m, "00:00:00", tmp_path, "sample")
    grade = sample["expected"]
    assert result["grade"] == grade and result["state"] == STATES[grade]
    assert result["delta_m"] == 0
    assert sum(result["clip"]) == pytest.approx(1, abs=1e-5)
    assert 0 < result["ms"] <= 1000
    assert bool(result["boxes"]) == bool(grade)
    assert visual.shape == rgb.shape
    if not grade:
        assert result["capture"] is None and np.array_equal(rgb, visual)
        assert not list(tmp_path.iterdir())
        return
    assert not np.array_equal(rgb, visual)
    assert read_rgb(tmp_path / result["capture"]).shape == rgb.shape
    mask = np.zeros(rgb.shape[:2], bool)
    for x, y, w, h in result["boxes"]:
        assert 48 <= w <= rgb.shape[1] - x and 48 <= h <= rgb.shape[0] - y
        mask[y : y + h, x : x + w] = True
    assert result["box_ratio"] == pytest.approx(mask.mean())
    assert 0 < result["foam_ratio"] <= result["box_ratio"]


def test_railing_reflections(pipe):
    cap = cv2.VideoCapture(str(REAL / "schombach.mp4"))
    try:
        for i in range(7):
            ok, bgr = cap.read()
            assert ok
            if i >= 4:
                r, _ = pipe.infer(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
                assert not r["boxes"] and r["grade"] == 0
    finally:
        cap.release()


def test_components_at_limit():
    mask = np.zeros((120, 180), bool)
    mask[:48, :48] = True
    mask[:47, 60:140] = True
    mask[55:, 80:127] = True
    boxes, valid = components(mask)
    assert boxes == [[0, 0, 48, 48]] and valid.sum() == 48**2


@pytest.mark.parametrize("station", STATIONS)
def test_storage_curve(station):
    a = STATIONS[station]
    assert a.limit_m < a.design_m
    assert a.reading(a.limit_m)["delta_m"] == 0
    assert a.reading(a.curve[-1][0])["storage"] == a.profile()["total"]
    for (x, y), (u, v) in zip(a.curve, a.curve[1:]):
        assert x < u and y < v
        assert a.reading((x + u) / 2)["storage"] == pytest.approx((y + v) / 2)
    for bad in (float("nan"), a.curve[-1][0] + 1, a.curve[0][0] - 1):
        with pytest.raises(ValueError):
            a.reading(bad)


def test_real_sources():
    credits = (REAL / "SOURCES.md").read_text()
    for s in SOURCES:
        for key in ["file", "author", "license_url", "url", "original"]:
            assert s[key] in credits
        assert s["url"].startswith("https://commons.wikimedia.org/wiki/File:")
        assert len(s["sha256"]) == 64 and (REAL / s["file"]).stat().st_size > 0
    for ext in (".mp4", ".jpg"):
        assert {s["expected"] for s in SOURCES if s["file"].endswith(ext)} == {0, 1, 2}


def test_full_audit():
    audit = json.loads((REAL / "frame_audit.json").read_text())
    assert len(audit) == REPORT["total"] == REPORT["passed"] == 364
    assert "RTX 5090" in REPORT["device"]
    assert REPORT["mean_ms"] == round(mean(r["ms"] for r in audit), 3)
    assert REPORT["max_ms"] == max(r["ms"] for r in audit) <= 1000
    assert Counter(r["grade"] for r in audit) == {0: 122, 1: 121, 2: 121}
    for s in SOURCES:
        rows = [r for r in audit if r["file"] == s["file"]]
        assert [r["index"] for r in rows] == list(range(120 if s["file"].endswith(".mp4") else 1))
        for r in rows:
            assert r["grade"] == s["expected"] and r["passed"]
            assert bool(r["boxes"]) == bool(r["grade"])
            assert all(w >= 48 and h >= 48 for x, y, w, h in r["boxes"])


def test_ledger(tmp_path):
    frames = REPORT["frames"]
    alerts = [r for r in frames if r["grade"]]
    assert len(alerts) == 8
    j, c = export_alerts(frames, tmp_path)
    assert json.loads(j.read_text()) == alerts == json.loads((REAL / j.name).read_text())
    assert c.read_bytes() == (REAL / c.name).read_bytes()
    with c.open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for row, a in zip(rows, alerts, strict=True):
        assert row["state"] == a["state"]
        assert json.loads(row["boxes"]) == a["boxes"]
        assert (REAL / row["capture"]).is_file()
        assert STATIONS[a["station"]].reading(a["level_m"])["delta_m"] == a["delta_m"]


def test_static_delivery():
    out = ROOT.parent / "docs" / ROOT.name
    assert sum(p.stat().st_size for p in out.rglob("*") if p.is_file()) <= 8_000_000
    assert "../site.css" in (out / "index.html").read_text()
    for p in (ROOT / "web").iterdir():
        assert (out / p.name).read_bytes() == p.read_bytes()
    data = json.loads(
        (out / "data.js").read_text().strip().removeprefix("const report=").removesuffix(";")
    )
    for frame, source in zip(data["frames"], REPORT["frames"], strict=True):
        img = read_rgb(out / frame.pop("raw"))
        assert img.shape[:2] == (source["height"], source["width"])
        assert frame == source
        if frame["grade"]:
            assert (out / frame["capture"]).read_bytes() == (REAL / frame["capture"]).read_bytes()


def test_gradio_capture_downloads():
    import zipfile

    import gradio as gr

    import app

    result = list(app.analyze(str(REAL / "release.jpg"), "KRB", 1441))[-1]
    paths = result[4]
    assert result[5]["grade"] == 1
    assert all(isinstance(p, str) for p in paths)
    files = gr.File(file_count="multiple").postprocess(paths)
    assert files is not None
    with zipfile.ZipFile(paths[-1]) as z:
        assert set(z.namelist()) == {"alerts.csv", "alerts.json", result[5]["capture"]}
