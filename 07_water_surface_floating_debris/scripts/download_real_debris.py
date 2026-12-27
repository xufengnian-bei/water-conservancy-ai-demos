"""从 Commons 原件构建固定尺寸验证集，校验源文件，保留署名与许可。"""

import hashlib
import json
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image, ImageOps
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
REAL = SAMPLES / "real"


def download():
    REAL.mkdir(exist_ok=True)
    session = requests.Session()
    session.headers["User-Agent"] = (
        "RiverDebrisStudy/1.0 (educational; https://commons.wikimedia.org/)"
    )
    session.mount(
        "https://",
        HTTPAdapter(
            max_retries=Retry(total=4, backoff_factor=1, status_forcelist=[429, 502, 503, 504])
        ),
    )
    lines = [
        "# ALG-07 · Wikimedia Commons 实拍来源",
        "",
        (
            "原图经 EXIF 方向校正、等比缩小和 JPEG 重编码。工作台另叠加水域、目标框或密度图。各变体沿用对应原作许可。"
            "拍摄地按文件页记录，台账中的浙江责任段及流域仅作演示映射。"
        ),
        "",
        "| 文件 | 拍摄地与来源 | 作者 | 许可 | 输入分辨率 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in json.loads((SAMPLES / "catalog.json").read_text("utf-8")):
        response = session.get(row["url"], timeout=60)
        response.raise_for_status()
        if hashlib.sha256(response.content).hexdigest() != row["sha256"]:
            raise ValueError(f"原件已变化，请复核来源和标注 {row['source']}")
        image = ImageOps.exif_transpose(Image.open(BytesIO(response.content))).convert("RGB")
        image.thumbnail((row["width"], row["width"]), Image.Resampling.LANCZOS)
        filename = row["id"] + ".jpg"
        image.save(REAL / filename, quality=95, subsampling=0)
        lines.append(
            f"| [{filename}]({row['url']}) | [{row['location']}]({row['source']}) | "
            f"{row['author']} | [{row['license']}]({row['license_url']}) | "
            f"{image.width} × {image.height} px |"
        )
        print(filename, image.size, flush=True)
    (REAL / "SOURCES.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    download()
