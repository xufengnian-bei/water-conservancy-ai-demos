import csv
import hashlib
import json

import cv2
import numpy as np
import pytest

from src.config import DEMO, REAL, REVISION, ROOT, classify
from src.event_tracker import EventTracker
from src.pipeline import RainfallPipeline, export, windows
from src.rain_features import extract
from src.visualizer import plot, render


@pytest.mark.parametrize(
    "score,grade,rate",
    [
        (0, 0, 0),
        (17.99, 0, 0),
        (18, 1, 0.5),
        (38, 2, 2.5),
        (58, 3, 8),
        (78, 4, 16.01),
        (100, 4, 40),
    ],
)
def test_threshold(score, grade, rate):
    result = classify(score)
    assert (result["grade"], result["mm_per_hour"]) == (grade, rate)


@pytest.mark.parametrize("score", [-1, 101, float("nan"), float("inf")])
def test_invalid_score(score):
    with pytest.raises(ValueError):
        classify(score)


def track(scores):
    tracker = EventTracker()
    rows = []
    for i, score in enumerate(scores):
        rows.append(dict(time_s=i / 2, **classify(score)))
        tracker.update(rows[-1], (i + 1) / 2)
    return rows, tracker.finish()


def test_hysteresis():
    rows, result = track([0, 90, 0, 23, 55, 0, 88, 40, 0, 0, 0, 21, 24, 0, 0])
    first, second = result["events"]
    assert (first["start_time_s"], first["end_time_s"], first["duration_s"]) == (1.5, 4, 2.5)
    assert first["peak_time_s"] == 3 and first["peak_grade"] == 4
    assert first["alert_level"] == "红色告警"
    assert second["event_id"] == 2 and second["duration_s"] == 1
    assert rows[1]["event_id"] is None and rows[5]["event_id"] == 1
    assert first["estimated_total_mm"] == pytest.approx(
        sum(r["mm_per_hour"] for r in rows[3:8]) / 7200, abs=1e-7
    )
    assert result["estimated_total_mm"] == rows[-1]["cumulative_mm"]
    logs = result["duty_log"]
    assert logs == sorted(logs, key=lambda l: l["time_s"])


def test_open_event():
    _, result = track([0, 34, 45, 0])
    (event,) = result["events"]
    assert event["end_time_s"] is None and event["duration_s"] == 1.5
    assert not any("停雨" in item["message"] for item in result["duty_log"])


def test_spike():
    assert track([0, 90, 0, 0, 26])[1]["events"] == []


def test_invalid_video(tmp_path):
    with pytest.raises(ValueError):
        list(windows(tmp_path / "missing.mp4", 0.5))


def test_static_background():
    _, _, _, images = next(windows(DEMO, 0.5))
    static = images[1]
    features, mask = extract(static, static, static)
    assert not mask.any() and features["temporal_energy"] == 0
    assert features["streak_density"] == features["streak_intensity"] == 0


@pytest.fixture(scope="module")
def run():
    pipeline = RainfallPipeline()
    return pipeline, pipeline.analyze(DEMO)


def test_clip_and_real_sources(run):
    pipeline, _ = run
    scores = []
    for item in json.loads((REAL / "sources.json").read_text()):
        assert item["url"].startswith("https://commons.wikimedia.org/wiki/File:")
        assert item["license"] and item["author"] and len(item["sha1"]) == 40
        report = pipeline.analyze(REAL / item["file"])
        scores.append(np.mean([row["rain_score"] for row in report["records"]]))
        assert report["runtime"]["revision"] == REVISION
    assert [classify(s)["grade"] for s in scores] == list(range(5))
    assert scores[-1] - scores[0] > 60


def test_dynamic_demo(run):
    _, report = run
    assert 24 <= report["duration_s"] <= 30
    rows = report["records"]
    assert {r["grade"] for r in rows} == set(range(5))
    assert rows[0]["grade"] == rows[-1]["grade"] == 0
    (event,) = report["events"]
    assert event["peak_grade"] == 4
    assert event["start_time_s"] == pytest.approx(4, abs=1)
    assert event["end_time_s"] == pytest.approx(24, abs=1)
    assert event["duration_s"] == event["end_time_s"] - event["start_time_s"]
    assert event["estimated_total_mm"] == pytest.approx(
        sum(r["mm_per_hour"] * (r["until_s"] - r["time_s"]) for r in rows if r["event_id"]) / 3600,
        abs=1e-7,
    )


def test_render_and_export(run, tmp_path):
    _, report = run
    _, _, _, images = next(windows(DEMO, 0.5))
    _, mask = extract(*images)
    for img in render(images[1], mask):
        assert img.shape == images[1].shape and img.dtype == np.uint8
    plot(report, tmp_path / "trend.png")
    assert cv2.imread(str(tmp_path / "trend.png")) is not None
    js, table = export(report, tmp_path)
    assert json.loads(js.read_text()) == report
    with table.open(encoding="utf-8-sig") as f:
        assert {r["type"] for r in csv.DictReader(f)} == {"records", "events", "duty_log"}


def test_static_site():
    docs = ROOT.parent / "docs"
    page = docs / ROOT.name
    result = json.loads((REAL / "validation_report.json").read_text())
    payload = json.loads(
        (page / "index.html")
        .read_text()
        .split('<script id="dataset" type="application/json">')[1]
        .split("</script>")[0]
    )
    assert payload["report"] == result["report"] == json.loads((page / "report.json").read_text())
    assert payload["csv"] == (page / "report.csv").read_text()
    assert hashlib.sha256((page / DEMO.name).read_bytes()).hexdigest() == result["sha256"]
    for i in range(len(payload["report"]["records"])):
        for view in (1, 2):
            assert cv2.imread(str(page / f"frames/{i}-{view}.webp")) is not None
    assert sum(p.stat().st_size for p in docs.rglob("*") if p.is_file()) <= 45_000_000


def test_gradio_upload_and_reports():
    from gradio_client import Client, handle_file

    from app import CSS, build_app

    demo = build_app()
    try:
        demo.launch(
            server_name="127.0.0.1",
            prevent_thread_lock=True,
            quiet=True,
            css=CSS,
            allowed_paths=[str(DEMO)],
            footer_links=[],
        )
        client = Client(demo.local_url, verbose=False)
        result = client.predict(handle_file(str(DEMO)), api_name="/analyze")
        assert "暴雨" in result[4]
        reports = result[-2]
        with open(reports[0], encoding="utf8") as f:
            assert json.load(f)["events"][0]["peak_grade"] == 4
        with open(reports[1], encoding="utf-8-sig") as f:
            assert "停雨归档" in f.read()
        first = client.predict(0, api_name="/show")
        assert "无雨" in first[-1]
    finally:
        demo.close()
