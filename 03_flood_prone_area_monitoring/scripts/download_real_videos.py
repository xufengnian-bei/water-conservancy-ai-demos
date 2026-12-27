"""按 Commons 原始文件 SHA-1 校验素材，顺序下载并遵守限流等待时间。"""

import hashlib
import json
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

REAL = Path(__file__).resolve().parents[1] / "samples" / "real"
AGENT = "WaterMonitoringDemo/1.0 (educational flood video validation; https://github.com/xufengnian-bei/water-conservancy-ai-demos)"


def download(row, cache):
    raw = cache / row["sha1"]
    if not raw.exists():
        for attempt in range(3):
            try:
                with urlopen(
                    Request(row["original"], headers={"User-Agent": AGENT}), timeout=120
                ) as f:
                    raw.write_bytes(f.read())
                time.sleep(3)
                break
            except HTTPError as exc:
                if exc.code not in (429, 503) or attempt == 2:
                    raise
                time.sleep(int(exc.headers.get("Retry-After", "60")))
            except (URLError, TimeoutError):
                if attempt == 2:
                    raise
                time.sleep(2**attempt)
    if hashlib.sha1(raw.read_bytes()).hexdigest() != row["sha1"]:
        raise ValueError(f"{row['file']} 原始文件版本变更，请重新核实许可")
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(raw),
            "-an",
            "-t",
            "4",
            "-vf",
            "fps=24,scale=768:432:force_original_aspect_ratio=increase,crop=768:432,setsar=1",
            "-c:v",
            "libx264",
            "-threads",
            "4",
            "-crf",
            "27",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(REAL / row["file"]),
        ],
        check=True,
    )


def main(cache):
    rows = json.loads((REAL / "sources.json").read_text())
    lines = [
        "# Wikimedia Commons 视频与署名",
        "",
        "以下场景按画面外观选取，无同步水深数据。场景顺序与文件名不参与推理。",
        "原始文件按 [清单](sources.json) 的 SHA-1 核验，截取开头 4 秒，静音、等比缩放、居中裁切至 768 × 432，转码为 H.264 / 24 fps。",
        "独立节选保留原许可。拼接、淡化过渡、模拟站位时钟、缩略图与分析叠图按 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 发布。",
        "",
        "| 节选 | 场景 | 原作 | 作者 | 许可 | 原文件 |",
        "|---|---|---|---|---|---|",
    ]
    for row in rows:
        download(row, cache)
        lines.append(
            (
                "| [{file}]({file}) | {title} | [{work}](<{url}>) | {author} | "
                "[{license}]({license_url}) | [下载](<{original}>) |"
            ).format(**row)
        )
    (REAL / "SOURCES.md").write_text("\n".join(lines) + "\n", encoding="utf8")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path, help="按原始 SHA-1 命名的本地缓存")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        cache = args.cache or Path(tmp)
        cache.mkdir(exist_ok=True, parents=True)
        main(cache)
