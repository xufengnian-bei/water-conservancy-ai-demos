"""一次前向推理同时产出分数、报告和叠图，再构建支持仓库子路径的静态站。"""

import json
import shutil
import sys
from dataclasses import asdict
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.validate_real import create_pipeline, save_validation, validate
from src.config import DISCLAIMER, GRADES, ROOT, SAMPLES
from src.optical_features import FU_BOUNDARIES
from src.pipeline import Analysis, export_json
from src.visualizer import heat_overlay, mask_overlay, trend_chart

TEMPLATES = ROOT / "scripts" / "static"
SHARED = ROOT.parent / "site"
DOCS = ROOT.parent / "docs"
PAGE = DOCS / ROOT.name
ASSETS = PAGE / "assets"


def save_jpeg(rgb, name: str, edge: int = 1280) -> str:
    image = Image.fromarray(rgb)
    image.thumbnail((edge, edge), Image.Resampling.LANCZOS)
    path = ASSETS / f"{name}.jpg"
    image.save(path, quality=85, optimize=True)
    return path.relative_to(PAGE).as_posix()


def render(result: Analysis, name: str, *, frame=False) -> dict:
    rgb, mask = result.rgb, result.region.mask
    if result.report["grade"] is None:
        raise ValueError(f"{name} 没有有效监测结果，请检查样本")
    images = {
        "original": save_jpeg(rgb, name),
        "mask": save_jpeg(mask_overlay(rgb, mask), name + "_mask"),
        "heat": save_jpeg(heat_overlay(rgb, mask, result.heat), name + "_heat"),
    }
    if not frame:
        images["thumb"] = save_jpeg(rgb, name + "_thumb", 400)
    return images


def compute() -> dict:
    pipeline = create_pipeline()
    validation, analyses = validate(pipeline)
    save_validation(validation)
    runtime = validation["runtime"]

    def sample(result: Analysis, name: str) -> dict:
        images = render(result, name)
        path = export_json({**result.report, "runtime": runtime}, ASSETS / f"{name}.json")
        return {**result.report, "images": images, "download": path.relative_to(PAGE).as_posix()}

    real = [sample(a, Path(a.report["source"]).stem) for a in analyses]
    gradient = []
    for grade in GRADES:
        name = f"river_{grade.number}"
        result = pipeline.analyze_image(SAMPLES / f"{name}.jpg")
        result.report.update(index=grade.number, target=grade.label, simulated=True)
        gradient.append(sample(result, name))

    video_path = SAMPLES / "river_demo.mp4"
    shutil.copyfile(video_path, ASSETS / video_path.name)
    frames = []

    def save_frame(result: Analysis):
        frames.append(render(result, f"frame_{result.report['frame']:03d}", frame=True))

    series = pipeline.analyze_video(video_path, interval_s=1, on_frame=save_frame)
    video = {**series.report, "simulated": True, "runtime": runtime}
    export_json(video, ASSETS / "video_report.json")
    chart = trend_chart(video["records"], compact=True)
    Image.fromarray(chart).save(ASSETS / "trend.png", optimize=True)
    video["records"] = [
        {**record, "images": images}
        for record, images in zip(video["records"], frames, strict=True)
    ]
    video.update(
        src="assets/river_demo.mp4", trend="assets/trend.png", download="assets/video_report.json"
    )
    return {
        "runtime": runtime,
        "real": real,
        "gradient": gradient,
        "video": video,
        "grades": [asdict(g) for g in GRADES],
        "fu_boundaries": FU_BOUNDARIES.tolist(),
        "disclaimer": DISCLAIMER,
    }


def write_pages(data: dict):
    (DOCS / ".nojekyll").touch()
    shutil.copyfile(SHARED / "site.css", DOCS / "site.css")
    for script in ("demo.js", "optics.js"):
        shutil.copyfile(TEMPLATES / script, PAGE / script)
    export_json(data, PAGE / "data.json")
    # 同一份数据内嵌供 file:// 双击预览，避免对本地文件发起跨域 fetch。
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<", r"\u003c")
    logo = (SHARED / "logo.svg").read_text(encoding="utf-8")
    (DOCS / "favicon.svg").write_text(logo, encoding="utf-8")
    for template, target in [("portal.html", DOCS), ("index.html", PAGE)]:
        html = ((SHARED if target == DOCS else TEMPLATES) / template).read_text(encoding="utf-8")
        html = html.replace("{{logo}}", logo).replace("{{project}}", ROOT.name)
        html = html.replace(
            "{{device}}", escape(data["runtime"]["hardware"].removeprefix("NVIDIA GeForce "))
        )
        html = html.replace("{{data}}", payload)
        (target / "index.html").write_text(html, encoding="utf-8")


def check_local(folder: Path, url: str):
    if url == "https://github.com/xufengnian-bei/water-conservancy-ai-demos":
        return
    parts = urlsplit(url)
    if parts.scheme == "https" and parts.hostname in (
        "commons.wikimedia.org",
        "creativecommons.org",
    ):
        return  # 仅供用户点击的署名、许可链接
    if parts.scheme or parts.netloc or parts.path.startswith("/"):
        raise ValueError(f"不支持的静态路径 {url}")
    path = (folder / parts.path).resolve()
    if parts.path and (not path.is_relative_to(DOCS) or not path.is_file()):
        raise FileNotFoundError(path)


class ResourceChecker(HTMLParser):
    def __init__(self, folder: Path):
        super().__init__()
        self.folder = folder

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key in ("src", "href", "poster") and value:
                check_local(self.folder, value)


def verify_site():
    data = json.loads((PAGE / "data.json").read_text(encoding="utf-8"))
    for directory in (DOCS, PAGE):
        ResourceChecker(directory).feed((directory / "index.html").read_text(encoding="utf-8"))
    video = data["video"]
    if (len(data["real"]), len(data["gradient"]), len(video["records"])) != (6, 5, 10):
        raise ValueError("实拍、梯度或抽帧数量不符合规格")
    for row in data["real"] + data["gradient"] + video["records"]:
        for path in row["images"].values():
            check_local(PAGE, path)
            with Image.open(PAGE / path) as image:
                image.verify()
        if "download" in row:
            check_local(PAGE, row["download"])
    for key in ("src", "trend", "download"):
        check_local(PAGE, video[key])
    files = [file for file in DOCS.rglob("*") if file.is_file()]
    size = sum(file.stat().st_size for file in files)
    print(f"已检查 {len(files)} 个文件，静态站共 {size:,} 字节（{size / 1e6:.2f} MB）")
    if sum(f.stat().st_size for f in files if f.is_relative_to(PAGE)) > 25_000_000:
        raise ValueError("浑浊度工作台超过 25 MB")
    if size > 45_000_000:
        raise ValueError("站点超过 45 MB，请检查静态资源")


if __name__ == "__main__":
    ASSETS.mkdir(parents=True, exist_ok=True)
    write_pages(compute())
    verify_site()
