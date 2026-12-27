"""从同次验收产物生成可离线打开的静态工作台。"""

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT.parent / "docs" / ROOT.name


def build():
    report = json.loads((ROOT / "samples/real/validation_report.json").read_text("utf-8"))
    if not report["passed"]:
        raise ValueError("请先完成 CUDA 验收")
    for frame in report["frames"]:
        for mode in ("raw", "roi", "heat"):
            pic = DEST / f"{frame['id']}-{mode}.webp"
            if not pic.exists():
                raise FileNotFoundError(f"请重新运行 validate_debris.py 生成 {pic}")
    for path in (ROOT / "web").iterdir():
        if path.is_file():
            shutil.copyfile(path, DEST / path.name)
    (DEST / "data.js").write_text(
        "const report = " + json.dumps(report, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )
    size = sum(p.stat().st_size for p in DEST.rglob("*") if p.is_file())
    print(DEST, size, "bytes")
    if size > 8_000_000:
        raise SystemExit("工作台超过 8 MB")


if __name__ == "__main__":
    build()
