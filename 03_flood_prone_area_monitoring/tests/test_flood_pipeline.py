"""真实视频与权重端到端测试，状态边界用确定的数值序列单独验证。"""

import csv
import json
from hashlib import sha256
from itertools import groupby

import cv2
import numpy as np
import pytest
import torch

from src.config import DEMO, REAL, REVISIONS, ROOT, grade_for
from src.event_tracker import EventTracker
from src.pipeline import FloodPipeline, export
from src.visualizer import plot, render


@pytest.mark.parametrize(
    "score,level", [(0, 0), (19.99, 0), (20, 1), (41.99, 1), (42, 2), (67.99, 2), (68, 3), (100, 3)]
)
def test_grade(score, level):
    assert grade_for(score) == level


@pytest.mark.parametrize("value", [-1, 101, np.inf, np.nan])
def test_invalid_score(value):
    with pytest.raises(ValueError):
        grade_for(value)


def test_debounce_and_open_event():
    tracker = EventTracker()
    tracker.update(0, 80, 90, 50)
    assert not tracker.events
    tracker.update(0.5, 85, 80, 54)
    event = tracker.events[0]
    assert event["onset_time_s"] == 0 and event["confirmed_time_s"] == 0.5
    for t in (1, 1.5, 2, 2.5):
        tracker.update(t, 0, 0, 0)
    assert tracker.records[-1]["grade"] == 0 and event["end_time_s"] is None
    tracker.update(3, 90, 95, 55)
    tracker.finish(3.5)
    assert event["peak_time_s"] == 3 and event["max_expansion_rate"] == 180
    assert event["duration_s"] == 3.5 and event["end_time_s"] is None
    assert len(tracker.events) == 1


def test_rapid_and_time_order():
    tracker = EventTracker()
    tracker.update(0, 0, 0, 0)
    tracker.update(0.5, 1.5, 10, 0.9)
    assert tracker.duty_log[0]["message"] == "淹没范围快速扩张"
    assert tracker.records[-1]["expansion_rate"] == 3
    with pytest.raises(ValueError):
        tracker.update(0.5, 5, 5, 5)
    with pytest.raises(ValueError):
        tracker.update(1, np.nan, 5, 5)


@pytest.fixture(scope="module")
def engine():
    return FloodPipeline()


@pytest.fixture(scope="module")
def run(engine):
    previous = None

    def check(i, frame, region):
        nonlocal previous
        mask = region.flood_mask
        assert mask.shape == (432, 768) and mask.dtype == bool
        assert not mask[:108].any() and not (mask & ~region.roi).any()
        assert region.inundation_ratio == pytest.approx(mask.sum() * 100 / region.roi.sum())
        assert region.water_ratio == pytest.approx(mask.mean() * 100)
        if previous is not None:
            assert np.array_equal(region.expansion_mask, mask & ~previous)
        else:
            assert not region.expansion_mask.any()
        previous = mask
        if region.expansion_mask.any():
            a, b = render(frame, region)
            assert a.shape == b.shape == frame.shape and np.any(a != b)

    return engine.analyze(DEMO, on_frame=check)


def test_runtime_and_timing(engine, run):
    assert 24 <= run["duration_s"] <= 28
    assert len(run["records"]) == run["duration_s"] / run["interval_s"]
    assert run["runtime"]["models"] == REVISIONS
    for module in (engine.segmenter, engine.clip):
        assert next(module.model.parameters()).device.type == (
            "cuda" if torch.cuda.is_available() else "cpu"
        )
    assert all(
        0 <= r["semantic_score"] <= 100 and grade_for(r["flood_score"]) == r["grade"]
        for r in run["records"]
    )


def test_evolution_and_log(run):
    assert [k for k, _ in groupby(run["records"], lambda r: r["grade"])] == [0, 1, 2, 3, 2, 1, 0]
    (event,) = run["events"]
    rows = [r for r in run["records"] if r["grade"]]
    start, end = rows[0]["time_s"], rows[-1]["time_s"] + run["interval_s"]
    peak = max(rows, key=lambda r: r["inundation_ratio"])
    assert event["onset_time_s"] == start and event["end_time_s"] == end
    assert event["duration_s"] == end - start
    assert event["peak_time_s"] == peak["time_s"]
    assert event["peak_inundation_ratio"] == peak["inundation_ratio"]
    assert event["max_expansion_rate"] == max(r["expansion_rate"] for r in rows)
    assert event["peak_grade"] == 3 and event["alert_level"] == "红色告警"
    assert {"险情确认", "退水解除", "淹没范围快速扩张", "告警等级调整"} <= {
        r["message"] for r in run["duty_log"]
    }


def test_real_clips(engine):
    scores = []
    for src in json.loads((REAL / "sources.json").read_text()):
        assert src["url"].startswith("https://commons.wikimedia.org/wiki/File:")
        assert src["author"] and src["license_url"] and len(src["sha1"]) == 40
        report = engine.analyze(REAL / src["file"])
        scores.append(
            [
                np.mean([r[k] for r in report["records"]])
                for k in ("inundation_ratio", "flood_score")
            ]
        )
    assert 4 <= len(scores) <= 5
    assert np.all(np.diff(scores, axis=0) > 0)
    assert scores[-1][0] - scores[0][0] > 50 and scores[-1][1] - scores[0][1] > 50
    assert [grade_for(s) for _, s in scores] == [0, 1, 2, 3]


def test_cpu_fallback():
    pipe = FloodPipeline("cpu")
    assert pipe.analyze(REAL / "street.mp4", interval_s=5)["records"][0]["grade"] == 3


def test_invalid_video(engine, tmp_path):
    with pytest.raises(ValueError):
        engine.analyze(tmp_path / "missing.mp4")
    with pytest.raises(ValueError):
        engine.analyze(DEMO, interval_s=0)


def test_reports(run, tmp_path):
    js, table = export(run, tmp_path)
    assert json.loads(js.read_text()) == run
    with table.open(encoding="utf-8-sig") as f:
        assert {r["type"] for r in csv.DictReader(f)} == {"records", "events", "duty_log"}
    plot(run, tmp_path / "trend.png")
    assert cv2.imread(str(tmp_path / "trend.png")) is not None


def test_site():
    docs = ROOT.parent / "docs"
    page = docs / ROOT.name
    result = json.loads((REAL / "validation_report.json").read_text())
    page_data = json.loads(
        (page / "index.html")
        .read_text()
        .split('<script id="dataset" type="application/json">')[1]
        .split("</script>")[0]
    )
    assert page_data["report"] == json.loads((page / "report.json").read_text())
    # 重跑验证脚本时，耗时会随机器负载变化。
    for key in ("events", "records", "duty_log"):
        assert result["report"][key] == page_data["report"][key]
    for name in ("report.json", "report.csv"):
        assert page_data["downloads"][name].encode() == (page / name).read_bytes()
    assert sha256((page / DEMO.name).read_bytes()).hexdigest() == result["sha256"]
    for c in result["clips"]:
        assert sha256((page / c["file"]).read_bytes()).hexdigest() == c["sha256"]
    previous = None
    for i, row in enumerate(result["report"]["records"]):
        mask, new = [
            cv2.imread(str(page / f"layers/{i}-{j}.webp"), cv2.IMREAD_UNCHANGED)[:, :, 3] > 0
            for j in range(2)
        ]
        assert mask.mean() * 100 == pytest.approx(row["water_ratio"], abs=0.0001)
        assert np.array_equal(new, mask & ~previous) if i else not new.any()
        previous = mask
    assert sum(p.stat().st_size for p in page.rglob("*") if p.is_file()) <= 15_000_000
    portal = (docs / "index.html").read_text()
    assert "ALG-04" in portal and portal.count("<article") == 3 and ROOT.name in portal


def test_gradio_upload():
    from gradio_client import Client, handle_file

    from app import CSS, build_app

    app = build_app()
    try:
        app.launch(
            server_name="127.0.0.1",
            prevent_thread_lock=True,
            quiet=True,
            css=CSS,
            allowed_paths=[str(DEMO)],
            footer_links=[],
        )
        client = Client(app.local_url, verbose=False)
        result = client.predict(handle_file(str(DEMO)), api_name="/analyze")
        assert "重度淹没" in result[4]
        assert "正常" in client.predict(0, api_name="/show")[-1]
        with open(result[-2][0]) as f:
            assert json.load(f)["events"][0]["peak_grade"] == 3
        with open(result[-2][1], encoding="utf-8-sig") as f:
            assert "退水解除" in f.read()
    finally:
        app.close()
