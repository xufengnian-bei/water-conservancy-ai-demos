"""重建三张 Commons 实拍图与三种可重复的信号故障。"""

import argparse
import hashlib
import json
import subprocess
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen

import imageio_ffmpeg
from PIL import Image, ImageOps

REAL = Path(__file__).resolve().parents[1] / "samples/real"
PHOTOS = [
    (
        "river",
        "河道",
        "f/f9/Azusa_River_02.jpg",
        "Σ64",
        "by/3.0",
        "814c0d3fa8eb26002b6a1aac627d62e8ddd5c7f69d0f357042d91ac13a230bad",
    ),
    (
        "web",
        "露珠蜘蛛网",
        "e/e3/SpiderWebWithDew.jpg",
        "Abhijitsmiles",
        "by/3.0",
        "f7fd66fdd14761c1ff4b2cf81e211908666f90fae4785e64af423708c17b0a15",
    ),
    (
        "grass",
        "枝叶近景",
        "9/90/Grass_Close_Up.jpg",
        "Dr. Chinchu C.",
        "by-sa/4.0",
        "d63221758584b7be0fda50cc323ee3ec56aef6afc79befe10dadc37b047ddad4",
    ),
]


def download(url, cache):
    if cache:
        return (cache / url.split("/")[-1]).read_bytes()
    req = Request(
        url,
        headers={
            "User-Agent": "HydroCameraInspection/1.0 (educational demo; https://openai.com/contact/)"
        },
    )
    with urlopen(req, timeout=90) as response:
        return response.read()


def faults():
    base = Image.open(REAL / "river.jpg")
    base.point(lambda i: 0).save(REAL / "black.png")
    red, green, blue = base.split()
    Image.merge("RGB", (red, green.point(lambda i: i * 0.04), blue)).save(REAL / "cast.png")
    # 逐帧同量化编码，保证解码后没有预测帧引入的抖动。
    subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-loglevel",
            "error",
            "-y",
            "-loop",
            "1",
            "-framerate",
            "10",
            "-i",
            str(REAL / "river.jpg"),
            "-frames:v",
            "60",
            "-vf",
            "scale=640:360",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-g",
            "1",
            "-qp",
            "24",
            "-movflags",
            "+faststart",
            str(REAL / "freeze.mp4"),
        ],
        check=True,
    )


def main(cache=None):
    REAL.mkdir(parents=True, exist_ok=True)
    sources = []
    lines = [
        "# Wikimedia Commons 实拍与衍生测试样本",
        "",
        "原图按 EXIF 方向旋转、居中裁切至 16:9 并缩放至 1280 × 720 px。蜘蛛网和枝叶为近景实拍，代表示例遮挡物。点位为演示别名。缩略图、叠图与故障衍生素材分别沿用原作许可。",
        "",
        "|样本|场景|作品|作者|许可|原图|",
        "|---|---|---|---|---|---|",
    ]
    for key, scene, path, author, cc, sha in PHOTOS:
        original = "https://upload.wikimedia.org/wikipedia/commons/" + path
        raw = download(original, cache)
        if hashlib.sha256(raw).hexdigest() != sha:
            raise ValueError(f"{path} 原图有变，请核实版本与许可")
        image = ImageOps.exif_transpose(Image.open(BytesIO(raw))).convert("RGB")
        ImageOps.fit(image, (1280, 720), Image.Resampling.LANCZOS).save(
            REAL / f"{key}.jpg", quality=95
        )
        title = path.split("/")[-1]
        page = "https://commons.wikimedia.org/wiki/File:" + title
        license_name = "CC " + cc.replace("/", " ").upper()
        license_url = "https://creativecommons.org/licenses/" + cc + "/"
        sources.append(
            {
                "key": key,
                "scene": scene,
                "work": title.replace("_", " "),
                "author": author,
                "page": page,
                "original": original,
                "sha256": sha,
                "license": license_name,
                "license_url": license_url,
            }
        )
        lines.append(
            f"|[{key}.jpg]({key}.jpg)|{scene}|[{title}]({page})|{author}|[{license_name}]({license_url})|[下载]({original})|"
        )
    faults()
    lines.extend(
        [
            "",
            "## 河道底图信号故障注入 · Σ64 · CC BY 3.0",
            "",
            "- black.png 将全部通道增益归零。",
            "- cast.png 将 G 通道增益降至 4%。",
            "- freeze.mp4 将同一帧以 640 × 360 px、10 帧/s 编码 60 帧，时长 6 s。",
            "",
            "上述三项用于检验信号故障，没有现场摄像机故障记录。原图 SHA-256 见 [sources.json](sources.json)。",
        ]
    )
    (REAL / "SOURCES.md").write_text("\n".join(lines) + "\n")
    (REAL / "sources.json").write_text(json.dumps(sources, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path, help="已下载的 Commons 原图目录，仍校验 SHA-256")
    main(parser.parse_args().cache)
