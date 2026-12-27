"""一次推理构建视频、逐窗图、分项验证与 HTML 内嵌报告，同时刷新共享门户。"""

import json
import shutil
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.validate_real_videos import validate
from src.config import COLORS, DEMO, DISCLAIMER, EDGES, LEVELS, REAL, ROOT
from src.pipeline import export
from src.visualizer import render

DOCS = ROOT.parent / "docs"
PAGE = DOCS / ROOT.name
SHARED = ROOT.parent / "site"
STATIC = ROOT / "scripts" / "static"


def build():
    (PAGE / "frames").mkdir(exist_ok=True, parents=True)

    def save(i, frame, mask):
        for j, img in enumerate(render(frame, mask), 1):
            if not cv2.imwrite(
                str(PAGE / f"frames/{i}-{j}.webp"), img, [cv2.IMWRITE_WEBP_QUALITY, 72]
            ):
                raise OSError("分析图保存失败")

    results = validate(on_frame=save)
    report = results["report"]
    _, csv = export(report, PAGE)
    shutil.copyfile(DEMO, PAGE / DEMO.name)
    strongest = max(results["clips"], key=lambda c: c["rain_score"])
    for c in results["clips"]:
        path = REAL / c["file"]
        shutil.copyfile(path, PAGE / path.name)
        cap = cv2.VideoCapture(str(path))
        cap.set(cv2.CAP_PROP_POS_MSEC, 2000)
        ok, frame = cap.read()
        cap.release()
        if not ok:
            raise ValueError(path)
        cv2.imwrite(str(PAGE / (path.name + ".jpg")), cv2.resize(frame, (320, 180)))
        if c is strongest:
            cv2.imwrite(str(PAGE / "cover.jpg"), frame)
    data = dict(**results, levels=LEVELS, colors=COLORS, edges=EDGES, csv=csv.read_text())
    logo = (SHARED / "logo.svg").read_text()
    html = (STATIC / "index.html").read_text().replace("{{logo}}", logo)
    html = html.replace("{{device}}", report["runtime"]["hardware"].removeprefix("NVIDIA GeForce "))
    html = html.replace("{{disclaimer}}", DISCLAIMER)
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<", r"\u003c")
    (PAGE / "index.html").write_text(html.replace("{{data}}", payload))
    for name in ("rain.js", "rain.css"):
        shutil.copyfile(STATIC / name, PAGE / name)
    (DOCS / "index.html").write_text((SHARED / "portal.html").read_text().replace("{{logo}}", logo))
    shutil.copyfile(SHARED / "site.css", DOCS / "site.css")
    (DOCS / "favicon.svg").write_text(logo)
    (DOCS / ".nojekyll").touch()
    size = sum(f.stat().st_size for f in DOCS.rglob("*") if f.is_file())
    print(f"静态站 {size:,} 字节")
    if size > 45_000_000:
        raise ValueError("静态站超过 45 MB")


if __name__ == "__main__":
    build()
