"""从真实推理生成可离线播放的无损叠图、原视频、报告与统一门户。"""

import json
import shutil
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.validate_real_videos import validate
from src.config import DEMO, DISCLAIMER, GRADES, RAPID, REAL, ROOT, THRESHOLDS
from src.pipeline import export
from src.visualizer import layers

DOCS = ROOT.parent / "docs"
PAGE = DOCS / ROOT.name
SHARED = ROOT.parent / "site"


def build():
    (PAGE / "layers").mkdir(parents=True, exist_ok=True)

    def save(i, frame, region):
        for j, image in enumerate(layers(region)):
            if not cv2.imwrite(
                str(PAGE / f"layers/{i}-{j}.webp"), image, [cv2.IMWRITE_WEBP_QUALITY, 101]
            ):
                raise OSError("掩膜保存失败")

    data = validate(on_frame=save)
    report = data["report"]
    downloads = export(report, PAGE)
    data["downloads"] = {f.name: f.read_bytes().decode("utf8") for f in downloads}
    shutil.copyfile(DEMO, PAGE / DEMO.name)
    for c in data["clips"]:
        path = REAL / c["file"]
        shutil.copyfile(path, PAGE / c["file"])
        cap = cv2.VideoCapture(str(path))
        cap.set(cv2.CAP_PROP_POS_MSEC, 1500)
        ok, frame = cap.read()
        cap.release()
        if not ok:
            raise ValueError(path)
        cv2.imwrite(str(PAGE / (path.stem + ".jpg")), cv2.resize(frame, (320, 180)))
        if c == max(data["clips"], key=lambda x: x["inundation_ratio"]):
            cv2.imwrite(str(PAGE / "cover.jpg"), frame)
    logo = (SHARED / "logo.svg").read_text()
    html = (ROOT / "web/index.html").read_text().replace("{{logo}}", logo)
    hardware = report["runtime"]["hardware"].removeprefix("NVIDIA GeForce ")
    html = html.replace("{{device}}", hardware).replace("{{disclaimer}}", DISCLAIMER)
    data.update(grades=GRADES, edges=THRESHOLDS, rapid=RAPID)
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<", r"\u003c")
    (PAGE / "index.html").write_text(html.replace("{{data}}", payload))
    for name in ["flood.css", "flood.js"]:
        shutil.copyfile(ROOT / "web" / name, PAGE / name)
    (DOCS / "index.html").write_text((SHARED / "portal.html").read_text().replace("{{logo}}", logo))
    shutil.copyfile(SHARED / "site.css", DOCS / "site.css")
    (DOCS / "favicon.svg").write_text(logo)
    (DOCS / ".nojekyll").touch()
    for folder, limit in [(PAGE, 15_000_000), (DOCS, 45_000_000)]:
        size = sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())
        print(folder.name, f"{size:,} 字节")
        if size > limit:
            raise ValueError(f"{folder} 超出体积限制")


if __name__ == "__main__":
    build()
