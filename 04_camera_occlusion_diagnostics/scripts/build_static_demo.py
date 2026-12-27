"""从验收报告及其叠图重建静态资源，保留同目录手写的 HTML/CSS/JS。"""

import json
import sys
from pathlib import Path
from shutil import copyfile

import cv2
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.work_order import COLORS, STATES

REAL = ROOT / "samples/real"
SITE = ROOT.parent / "docs" / ROOT.name


def main():
    report = json.loads((REAL / "validation_report.json").read_text())
    assets = SITE / "media"
    assets.mkdir(exist_ok=True, parents=True)
    for row in report["results"]:
        path = REAL / row["file"]
        key = path.stem
        row["key"] = key
        if path.suffix == ".mp4":
            copyfile(path, assets / path.name)
            video = cv2.VideoCapture(str(path))
            ok, frame = video.read()
            video.release()
            if not ok:
                raise ValueError("无视频首帧")
            original = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        else:
            original = Image.open(path)
        original.save(assets / f"{key}.webp", quality=86)
        original.thumbnail((250, 144))
        original.save(assets / f"{key}-thumb.webp", quality=78)
        Image.open(REAL / "overlays" / f"{key}.jpg").save(
            assets / f"{key}-overlay.webp", quality=85
        )
    report.update(
        sources=json.loads((REAL / "sources.json").read_text()), colors=COLORS, states=STATES
    )
    (SITE / "data.js").write_text(
        "const report = " + json.dumps(report, ensure_ascii=False, indent=2) + ";\n"
    )
    size = sum(f.stat().st_size for f in SITE.rglob("*") if f.is_file())
    print(f"{size:,} bytes")
    if size > 8_000_000:
        raise SystemExit("静态目录超过 8 MB")


if __name__ == "__main__":
    main()
