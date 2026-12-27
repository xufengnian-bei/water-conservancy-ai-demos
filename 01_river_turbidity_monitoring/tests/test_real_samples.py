"""六张实拍原始输入均经过 SegFormer 和 CLIP，不能用已导出的结果代替。"""

import json

import numpy as np
import pytest
from PIL import Image

from scripts.download_real import REAL, sources
from scripts.validate_real import create_pipeline, validate
from src.config import grade_for
from src.pipeline import export_json

PHOTOS = sources()


@pytest.fixture(scope="module")
def validation():
    pipeline = create_pipeline()
    devices = []
    models = (pipeline.segmenter.model, pipeline.scorer.model.vision_model)
    hooks = [
        m.register_forward_hook(lambda _m, _i, out: devices.append(out[0].device)) for m in models
    ]
    try:
        report, results = validate(pipeline)
    finally:
        for hook in hooks:
            hook.remove()
    assert devices == [pipeline.segmenter.model.device, pipeline.scorer.model.device] * 6
    return report, results


def test_sources_and_photos():
    attribution = (REAL / "SOURCES.md").read_text(encoding="utf-8")
    assert len({p["commons_sha1"] for p in PHOTOS}) == len(PHOTOS) == 6
    for photo in PHOTOS:
        assert photo["url"].startswith("https://commons.wikimedia.org/wiki/File:")
        for key in ("url", "original", "author", "license", "file"):
            assert photo[key] and photo[key] in attribution
        with Image.open(REAL / photo["file"]) as image:
            assert image.format == "JPEG" and max(image.size) <= 1280
            image.verify()


@pytest.mark.parametrize("i", range(len(PHOTOS)), ids=[p["file"] for p in PHOTOS])
def test_complete_real_inference(validation, i):
    report, results = validation
    r = report["records"][i]
    assert r["source"] == PHOTOS[i]["file"]
    assert not r["fallback"] and 0 < r["sample_ratio"] <= r["water_ratio"] <= 1
    assert 0 <= r["glare_ratio"] <= 1 and results[i].region.mask.any()
    for key in ("semantic_score", "optical_score", "turbidity_score"):
        assert 0 <= r[key] <= 100
    grade = grade_for(r["turbidity_score"])
    assert (r["level"], r["ntu"], r["alert"]) == (grade.label, grade.ntu + " NTU", grade.alert)
    assert 1 <= r["features"]["fui"] <= 21
    assert np.isfinite(list(r["features"].values())).all()
    assert np.isfinite(results[i].heat).all()


def test_group_separation_and_json(validation, tmp_path):
    report, _ = validation
    scores = report["group_mean_scores"]
    # 比较预先划分的场景组，不假定不同河段有逐张单调或 NTU 真值。
    assert scores["clear"] < scores["transition"] < scores["turbid"]
    assert scores["turbid"] - scores["clear"] >= 20
    rows = report["records"]
    clear = [r["turbidity_score"] for r in rows if r["photo"]["group"] == "clear"]
    turbid = [r["turbidity_score"] for r in rows if r["photo"]["group"] == "turbid"]
    assert len(clear) == len(turbid) == 2 and max(clear) < min(turbid)
    assert report["valid_count"] == 6
    path = export_json(report, tmp_path / "validation.json")
    assert json.loads(path.read_text(encoding="utf-8")) == report


def test_grayscale_view_missing_water():
    import torch

    from src.water_segmenter import fuse_views

    # RGB 识别到 25% 水面，灰度视图全为陆地，不能因融合丢失可靠的彩色结果。
    logits = torch.zeros(2, 150, 4, 4)
    logits[0, 21, 0] = 1
    logits[1, 13] = 3
    assert torch.equal(fuse_views(logits, 0.05), logits[:1])
    logits[1, 60, 0] = 4
    assert torch.equal(fuse_views(logits, 0.05), logits.mean(0, keepdim=True))
