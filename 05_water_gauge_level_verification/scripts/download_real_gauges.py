"""Fetch source photographs verbatim. Never silently update a reference image."""

from hashlib import sha256
from pathlib import Path
from time import sleep
from urllib.error import URLError
from urllib.request import Request, urlopen

REAL = Path(__file__).resolve().parents[1] / "samples" / "real"
PHOTOS = [
    (
        "kollau",
        "7/78/Pegelstandsmesser_in_der_Kollau_in_Hamburg.jpg",
        "Karbohut",
        "by-sa/4.0",
        "64a0d640c314a21c69fe820a67ede4da83c975e4352b7ca6cfa3e5022099dd36",
    ),
    (
        "mulde",
        "3/35/Eilenburg_2011_Januarhochwasser_Pegelstand2.jpg",
        "Joeb07",
        "by/3.0",
        "3199121b17a53faad1c201c535bc55db98fb364919e04b5eb1e4155b25202382",
    ),
    (
        "giessen",
        "1/19/Rijkspeilschaal.JPG",
        "S.J. de Waard",
        "by/3.0",
        "45b4f3b94a67f9e4d4b8c8db880ca7fe0509d2c71a283b1a56c1b58709f45906",
    ),
]


def main():
    REAL.mkdir(exist_ok=True, parents=True)
    lines = [
        "# Wikimedia Commons 实拍原图",
        "",
        "保留原始 JPEG 和 EXIF，脚本内固定 SHA-256。派生图按各原作所列许可发布，修改包括转正、裁切、缩放、低照度退化、水面位移、转码、增强与标线。",
        "",
        "|文件|作品|作者|选用许可|",
        "|---|---|---|---|",
    ]
    for name, path, author, lic, digest in PHOTOS:
        url = "https://upload.wikimedia.org/wikipedia/commons/" + path
        dest = REAL / (name + ".jpg")
        if dest.exists():
            data = dest.read_bytes()
        else:
            for attempt in range(4):
                try:
                    with urlopen(
                        Request(
                            url,
                            headers={
                                "User-Agent": "WaterMonitoringDemo/1.0 (https://github.com/xufengnian-bei/water-conservancy-ai-demos)"
                            },
                        ),
                        timeout=60,
                    ) as f:
                        data = f.read()
                    sleep(2)
                    break
                except URLError as exc:
                    if attempt == 3:
                        raise
                    sleep(int(getattr(exc, "headers", {}).get("Retry-After", 2 ** (attempt + 1))))
        if sha256(data).hexdigest() != digest:
            raise ValueError(f"{dest} 与标注版本不符")
        if not dest.exists():
            dest.write_bytes(data)
        title = path.split("/")[-1]
        lines.append(
            f"|[{dest.name}]({dest.name}) · [下载]({url})|[{title}](https://commons.wikimedia.org/wiki/File:{title})|{author}|[CC {lic.upper().replace('/', ' ')}](https://creativecommons.org/licenses/{lic}/)|"
        )
    lines += [
        "",
        "图像标定与验收口径见 [说明](../../README.md)。Mulde 原作说明约 4.40 m，与浪面局部交点存在差别，不将其当作同步仪器真值。",
    ]
    (REAL / "SOURCES.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
