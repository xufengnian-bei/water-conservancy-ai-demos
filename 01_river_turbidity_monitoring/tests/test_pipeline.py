"""真实权重端到端验收。首次执行需联网下载模型，不跳过或替换前向推理。"""

import json
from itertools import pairwise
from urllib.request import urlopen

import numpy as np
import pytest
import torch
from PIL import Image
from transformers import CLIPModel, SegformerForSemanticSegmentation

import app
from scripts.generate_samples import reference_mask
from src.clip_scorer import PROMPTS
from src.config import GRADES, SAMPLES, Settings, grade_for
from src.optical_features import analyze_optics
from src.pipeline import export_json, video_frames
from src.visualizer import heat_overlay, mask_overlay, trend_chart
from src.water_segmenter import refine_water


@pytest.fixture(scope="module")
def pipeline():
    return app.get_pipeline()


@pytest.fixture(scope="module")
def results(pipeline):
    return [pipeline.analyze_image(SAMPLES / f"river_{i}.jpg") for i in range(1, 6)]


def test_real_model_forwards_and_device(pipeline):
    seg, clip = pipeline.segmenter, pipeline.scorer
    assert isinstance(seg.model, SegformerForSemanticSegmentation)
    assert isinstance(clip.model, CLIPModel)
    assert not seg.model.training and not clip.model.training
    assert Settings().torch_device().type == ("cuda" if torch.cuda.is_available() else "cpu")
    assert clip.text.shape == (sum(map(len, PROMPTS)), clip.model.config.projection_dim)
    # 观察实际模型输出，不改变前向计算。直接传数组确保输入与路径无关。
    devices = []
    hooks = [
        model.register_forward_hook(lambda _m, _i, out: devices.append(out[0].device.type))
        for model in (seg.model, clip.model.vision_model)
    ]
    try:
        with Image.open(SAMPLES / "river_3.jpg") as im:
            result = pipeline.analyze_image(np.asarray(im))
        assert devices == [seg.device.type, clip.device.type]
        assert result.report["source"] == "图像"
        assert result.report["grade"] == 3
    finally:
        for hook in hooks:
            hook.remove()


def test_monotonicity_accuracy_and_fusion(results):
    reports = [r.report for r in results]
    scores = [item["turbidity_score"] for item in reports]
    grades = [item["grade"] for item in reports]
    print("五级得分", scores, "判定等级", grades)
    assert all(a < b for a, b in pairwise(scores))
    errors = [abs(g - expected) for expected, g in enumerate(grades, 1)]
    assert errors.count(0) >= 4 and max(errors) <= 1
    assert np.ptp([r["semantic_score"] for r in reports]) > 1
    for report in reports:
        s, o, w = report["semantic_score"], report["optical_score"], report["semantic_weight"]
        assert 0 <= s <= 100 and 0 <= o <= 100 and 0 < w < 1
        assert report["turbidity_score"] == pytest.approx(s * w + o * (1 - w), abs=0.006)
        expected = GRADES[report["grade"] - 1]
        assert report["alert"] == expected.alert
        assert report["ntu"] == expected.ntu + " NTU"
        f = report["features"]
        assert set(f) == {"L*", "a*", "b*", "red_blue", "red_green", "ndsi", "fui"}
        assert 1 <= f["fui"] <= 21 and -1 <= f["ndsi"] <= 1
        assert np.isfinite(list(f.values())).all()


@pytest.mark.parametrize(
    ("score", "grade"),
    [
        (0, 1),
        (19.99, 1),
        (20, 2),
        (40, 3),
        (60, 4),
        (80, 5),
        (100, 5),
    ],
)
def test_grade_boundaries(score, grade):
    assert grade_for(score).number == grade


def test_segmentation_iou_and_visualizations(results):
    ious = []
    for result in results:
        rgb, mask, heat = result.rgb, result.region.mask, result.heat
        h, w = mask.shape
        expected = reference_mask(w, h)
        iou = (mask & expected).sum() / (mask | expected).sum()
        ious.append(float(iou))
        assert iou > 0.9
        assert not result.report["fallback"]
        assert mask[: h // 5].mean() < 0.01 and mask[h // 2 :].mean() > 0.92
        assert 0.5 < result.report["sample_ratio"] <= result.report["water_ratio"] < 0.85
        assert heat.shape == mask.shape and np.isfinite(heat).all()
        assert np.all(heat[~mask] == 0) and np.ptp(heat[mask]) > 2
        assert heat.min() >= 0 and heat.max() <= 100
        for overlay in (mask_overlay(rgb, mask), heat_overlay(rgb, mask, heat)):
            assert overlay.shape == rgb.shape and overlay.dtype == np.uint8
            assert np.array_equal(overlay[~mask], rgb[~mask])
            assert np.mean(overlay[mask] != rgb[mask]) > 0.5
    print("水体 IoU", np.round(ious, 4), "均值", np.mean(ious))


def test_glare_filter_and_physical_features():
    rgb = np.full((100, 120, 3), [150, 120, 50], np.uint8)
    rgb[:20] = [250, 249, 247]
    region = refine_water(rgb, np.ones((100, 120), bool), 0.05)
    assert region.glare_ratio == pytest.approx(0.2)
    assert not region.mask[:20].any() and region.mask[20:].all()
    features, heat = analyze_optics(rgb, region.mask)
    assert features["red_blue"] == pytest.approx(3)
    assert features["red_green"] == pytest.approx(1.25)
    assert features["ndsi"] == pytest.approx(0.5)
    assert heat[:20].sum() == 0 and (heat[20:] > 0).all()


def test_fallback_and_extreme_images(pipeline):
    neutral = np.full((100, 100, 3), 128, np.uint8)
    r = pipeline.analyze_image(neutral)
    assert r.report["fallback"] and "中心采样" in r.report["note"]
    assert r.region.mask[50, 50] and not r.region.mask[0, 0]
    assert r.report["water_ratio"] < 0.05 and r.report["sample_ratio"] == 0.36
    for value in (0, 255):
        extreme = pipeline.analyze_image(np.full_like(neutral, value))
        assert extreme.report["grade"] is None and "无法判定" in extreme.report["note"]
        assert not extreme.heat.any()
        json.dumps(extreme.report, allow_nan=False)
    # 只取天空与树冠，没有河面。
    with Image.open(SAMPLES / "river_1.jpg") as image:
        land = pipeline.analyze_image(image.crop((0, 0, 1280, 135)))
    assert land.report["fallback"] and land.report["note"]


def test_video_series_and_timebase(pipeline, tmp_path):
    video = SAMPLES / "river_demo.mp4"
    v = pipeline.analyze_video(video, interval_s=1)
    records = v.report["records"]
    assert [row["time_s"] for row in records] == list(range(10))
    assert [row["frame"] for row in records] == list(range(0, 150, 15))
    assert v.report["valid_count"] == 10 and v.report["fallback_count"] == 0
    assert records[0]["grade"] == 1 and records[-1]["grade"] == 5
    assert v.report["highest_alert"] == "告警"
    assert v.report["max_score"] == max(row["turbidity_score"] for row in records)
    assert v.peak.report == records[v.report["peak_index"] - 1]
    assert [i for i, _, _ in video_frames(video, 2.5)] == [0, 38, 75, 112]
    chart = trend_chart(records)
    assert chart.shape[2] == 3 and chart.std() > 5
    path = export_json(v.report, tmp_path / "video.json")
    assert json.loads(path.read_text(encoding="utf-8")) == v.report
    print(
        "视频峰值", v.report["max_score"], v.report["highest_alert"], v.peak.report["time_s"], "秒"
    )


def test_batch_keeps_input_order_and_missing_data(pipeline):
    series = pipeline.analyze_batch(
        [SAMPLES / "river_5.jpg", np.zeros((60, 60, 3), np.uint8), SAMPLES / "river_1.jpg"]
    )
    assert series.report["valid_count"] == 2
    assert series.report["peak_index"] == 1 and series.report["highest_alert"] == "告警"
    assert [r["grade"] for r in series.report["records"]] == [5, None, 1]
    assert trend_chart(series.report["records"]).std() > 5
    invalid = pipeline.analyze_batch([np.zeros((60, 60, 3), np.uint8)])
    assert invalid.report["peak_index"] is None and invalid.report["max_score"] is None
    assert invalid.report["highest_alert"] == "无有效数据"
    assert trend_chart(invalid.report["records"]).shape[-1] == 3


def test_bad_inputs(pipeline, tmp_path):
    with pytest.raises(ValueError):
        pipeline.analyze_batch([])
    with pytest.raises(ValueError):
        pipeline.analyze_image(np.zeros((12, 12), np.uint8))
    with pytest.raises(ValueError):
        pipeline.analyze_video(SAMPLES / "river_demo.mp4", interval_s=0)
    with pytest.raises(ValueError):
        pipeline.analyze_video(tmp_path / "missing.mp4")


def test_gradio_launch_examples_and_download():
    from gradio_client import Client

    demo = app.launch(server_name="127.0.0.1", prevent_thread_lock=True, quiet=True)
    try:
        with urlopen(demo.local_url, timeout=10) as response:
            assert response.status == 200
        with urlopen(demo.local_url + "config", timeout=10) as response:
            config = json.load(response)
        assert config["title"] == app.TITLE
        labels = [c["props"].get("label") for c in config["components"]]
        assert {"单图分析", "视频抽帧", "多时相趋势"} <= set(labels)
        names = {d["api_name"] for d in config["dependencies"]}
        assert {"image", "video", "batch", *(f"sample_{i}" for i in range(1, 6))} <= names
        client = Client(demo.local_url, verbose=False)
        output = client.predict(api_name="/sample_5")
        with open(output[5], encoding="utf-8") as file:
            report = json.load(file)
        assert report["grade"] == 5 and report["alert"] == "告警"
        for path in output[:3]:
            with Image.open(path) as image:
                image.verify()
    finally:
        demo.close()
