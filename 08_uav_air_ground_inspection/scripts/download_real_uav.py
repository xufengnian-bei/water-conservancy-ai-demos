"""下载并校验原件。热像不缩放，保留源像素用于高度判定。"""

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
    REAL.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers["User-Agent"] = (
        "RiverInspection/1.0 (educational; https://github.com/xufengnian-bei/water-conservancy-ai-demos)"
    )
    session.mount(
        "https://",
        HTTPAdapter(
            max_retries=Retry(total=3, backoff_factor=1, status_forcelist=[429, 502, 503, 504])
        ),
    )
    lines = [
        "# ALG-08 公开实拍与许可",
        "",
        "MassMIND 水面视角 LWIR 灰度原图未缩放，非无人机红外采砂执法实录。[数据集论文](https://doi.org/10.1177/02783649231153020)。仅限非商业使用，改编须署名并相同方式共享。",
        "Commons 照片校正方向、等比缩至长边不超过 1600 px。静态页另有压缩、标框与局部着色，衍生图沿用各原许可。航点为模拟值，与拍摄地无关。原件 SHA-256 见 [catalog.json](../catalog.json)。",
        "",
        "| 输入 | 拍摄地及作品页 | 类型 | 作者 | 许可 | 原件 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for item in json.loads((SAMPLES / "catalog.json").read_text()):
        r = session.get(item["url"], timeout=90)
        r.raise_for_status()
        if hashlib.sha256(r.content).hexdigest() != item["sha256"]:
            raise ValueError(f"原件变更，请核对许可和标注 {item['source']}")
        image = ImageOps.exif_transpose(Image.open(BytesIO(r.content))).convert("RGB")
        image.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
        path = REAL / (item["id"] + (".png" if item["mode"] == "thermal" else ".jpg"))
        image.save(path, quality=96, subsampling=0)
        print(path.name, image.size, flush=True)
        lines.append(
            f"| [{path.name}]({path.name}) {image.width} × {image.height} px | "
            f"[{item['title']}]({item['source']}) | {item['view']} | {item['author']} | "
            f"[{item['license']}]({item['license_url']}) | [下载]({item['url']}) |"
        )
    (REAL / "SOURCES.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    download()
