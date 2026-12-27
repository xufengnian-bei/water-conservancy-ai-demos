"""从通过验证的实测产物构建独立、可离线打开的静态工作台。"""

import json
import shutil
import sys
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.pipeline import FIELDS, read_rgb

REAL = ROOT / "samples/real"
OUT = ROOT.parent / "docs" / ROOT.name


def main():
    report = json.loads((REAL / "validation_report.json").read_text())
    assert report["frames"] and all(r["passed"] for r in report["frames"])
    report["sources"] = json.loads((REAL / "sources.json").read_text())
    report["fields"] = FIELDS
    OUT.mkdir(exist_ok=True)
    for file in (ROOT / "web").iterdir():
        shutil.copyfile(file, OUT / file.name)
    for r in report["frames"]:
        rgb = read_rgb(REAL / r["file"], r["second"])
        assert rgb.shape[:2] == (r["height"], r["width"])
        r["raw"] = f"{r['id']}.webp"
        if not cv2.imwrite(
            str(OUT / r["raw"]),
            cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR),
            [cv2.IMWRITE_WEBP_QUALITY, 86],
        ):
            raise OSError(r["raw"])
        if r["capture"]:
            path = OUT / r["capture"]
            path.parent.mkdir(exist_ok=True)
            shutil.copyfile(REAL / r["capture"], path)
    (OUT / "data.js").write_text("const report=" + json.dumps(report, ensure_ascii=False) + ";\n")
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
    print(f"{len(report['frames'])} 帧，{size} 字节")
    if size > 8_000_000:
        raise SystemExit("超出静态体积上限")


if __name__ == "__main__":
    main()
