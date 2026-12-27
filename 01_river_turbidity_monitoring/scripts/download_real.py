"""按 Commons 文件页记录的原始版本重建实拍样本和署名表。"""

import hashlib
import json
import time
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen

from PIL import Image, ImageOps

REAL = Path(__file__).resolve().parents[1] / "samples" / "real"
USER_AGENT = (
    "RiverTurbidityDemo/1.0 (educational river photo validation; https://openai.com/contact/)"
)


def sources() -> list[dict]:
    return json.loads((REAL / "sources.json").read_text(encoding="utf-8"))


def download(photo: dict) -> bytes:
    request = Request(photo["original"], headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=90) as response:
        return response.read()


def prepare(photo: dict, original: bytes) -> tuple[int, int]:
    # Commons 的 imageinfo.sha1 用于确认下载的是记录的照片版本。
    if hashlib.sha1(original).hexdigest() != photo["commons_sha1"]:
        raise ValueError(f"{photo['work']} 原图版本不一致，请核查来源和许可")
    with Image.open(BytesIO(original)) as image:
        rgb = ImageOps.exif_transpose(image).convert("RGB")
    rgb.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
    rgb.save(REAL / photo["file"], quality=95, subsampling=0, optimize=True)
    return rgb.size


def main(fetch=download):
    lines = [
        "# Wikimedia Commons 实拍照片",
        "",
        (
            "本组使用原图，按 EXIF 方向解码，等比缩小至长边不超过 1280 px，再编码为 JPEG。"
            "未裁剪、调色或合成水面。网页另有压缩预览、模型掩膜及光学热力叠图，"
            "各图及其派生图均沿用表列许可或公有领域标记。"
        ),
        "",
        "| 样本 | 场景 | 作品与文件页 | 摄影者 | 许可 | 原始文件 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for photo in sources():
        w, h = prepare(photo, fetch(photo))
        lines.append(
            f"| [{photo['file']}]({photo['file']}) {w}×{h} "
            f"| {photo['location']} · {photo['title']} | [{photo['work']}](<{photo['url']}>) "
            f"| {photo['author']} | [{photo['license']}]({photo['license_url']}) "
            f"| [下载](<{photo['original']}>) |"
        )
        print(photo["file"], w, h)
        time.sleep(1)
    lines += [
        "",
        (
            "在算法目录运行 `python scripts/download_real.py` 可重新下载。"
            "[来源清单](sources.json) 记录 Commons 原图 SHA-1、图片说明和场景分组。"
            "分组依据为可见的水色、河床和泥沙外观，无同期仪器测量。"
            "分组不参与推理。结果见 [验证报告](validation_report.json)。"
        ),
    ]
    (REAL / "SOURCES.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
