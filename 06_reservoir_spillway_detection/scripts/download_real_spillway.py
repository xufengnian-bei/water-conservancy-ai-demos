"""按 Commons 原件校验和复现样本。时间点和人工场景标注仅用于验证。"""

import argparse
import hashlib
import json
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

REAL = Path(__file__).resolve().parents[1] / "samples/real"


def fetch(row, cache):
    raw = cache / row["sha256"]
    if not raw.exists():
        with requests.Session() as client:
            client.headers["User-Agent"] = (
                "WaterMonitoringDemo/1.0 (https://github.com/xufengnian-bei/water-conservancy-ai-demos)"
            )
            client.mount(
                "https://",
                HTTPAdapter(
                    max_retries=Retry(
                        total=4, backoff_factor=2, status_forcelist=[429, 502, 503, 504]
                    )
                ),
            )
            response = client.get(row["original"], timeout=180)
            response.raise_for_status()
            if hashlib.sha256(response.content).hexdigest() != row["sha256"]:
                raise ValueError(f"{row['file']} 原件变更，请核实版本和许可")
            raw.write_bytes(response.content)
            time.sleep(3)
    with raw.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != row["sha256"]:
            raise ValueError(f"{raw} 缓存校验失败")
    video = row["file"].endswith(".mp4")
    width = {"schombach.mp4": 640, "oroville.jpg": 496}.get(row["file"], 1280)
    height = width * 9 // 16
    vf = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},setsar=1"
    encode = (
        [
            "-t",
            "5",
            "-r",
            "24",
            "-c:v",
            "libx264",
            "-threads",
            "4",
            "-crf",
            "23",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
        ]
        if video
        else ["-frames:v", "1", "-q:v", "2"]
    )
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-ss",
            str(row["start"]),
            "-i",
            str(raw),
            "-an",
            "-vf",
            vf,
            *encode,
            str(REAL / row["file"]),
        ],
        check=True,
    )


def main(cache):
    cache.mkdir(exist_ok=True, parents=True)
    lines = [
        "# Wikimedia Commons 实拍素材与许可",
        "",
        "照片等比缩放、居中裁切为 16:9。视频从表中起点截取 5 秒，静音转码至 H.264 / 24 fps。节选、缩略图、抓拍及标注衍生图沿用对应原许可。公有领域依据见文件页。",
        "按 [sources.json](sources.json) 中原件 SHA-256 校验。按清单顺序和片内秒数构成静水 → 放水 → 强溢洪的跨站时序监测集。场景标签按画面人工标注，不代表现场预警，档案与调度时钟为演示参数。",
        "",
        "| 文件 | 画面 | 起点 | 作者 | 许可 | 原件 |",
        "|---|---|---|---|---|---|",
    ]
    for row in json.loads((REAL / "sources.json").read_text()):
        fetch(row, cache)
        lines.append(
            "| [{file}]({file}) | [{title}](<{url}>) | {start} s | {author} | [{license}]({license_url}) | [下载](<{original}>) |".format(
                **row
            )
        )
    (REAL / "SOURCES.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path)
    with TemporaryDirectory() as tmp:
        main(parser.parse_args().cache or Path(tmp))
