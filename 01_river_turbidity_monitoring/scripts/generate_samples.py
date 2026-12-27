"""从固定机位底图合成泥沙过程。无需网络或模型，推理端不使用岸线或合成参数。"""

from pathlib import Path

import cv2
import imageio_ffmpeg
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
OUTPUT = HERE.parent / "samples"
# 在原图上手工勾画的水陆交界，用于合成与分割验收。
SHORE = [
    (0, 366),
    (128, 345),
    (277, 319),
    (411, 297),
    (537, 275),
    (668, 254),
    (808, 246),
    (922, 245),
    (1002, 262),
    (1134, 277),
    (1298, 291),
    (1442, 303),
    (1671, 322),
    (1671, 940),
    (0, 940),
]
# 相对光学厚度，控制河床透射光与泥沙散射光的混合比例。
DEPTHS = (0.0, 0.42, 0.82, 1.45, 3.8)
FPS, DURATION = 15, 10


def reference_mask(width: int, height: int) -> np.ndarray:
    polygon = np.rint(np.array(SHORE) * [(width - 1) / 1671, (height - 1) / 940]).astype(np.int32)
    return cv2.fillPoly(np.zeros((height, width), np.uint8), [polygon], 1).astype(bool)


class Scene:
    def __init__(self, width, height):
        with Image.open(HERE / "assets/river.png") as im:
            self.base = np.asarray(im.resize((width, height), Image.Resampling.LANCZOS), np.float32)
        mask = reference_mask(width, height).astype(np.float32)
        self.water = cv2.GaussianBlur(mask, (0, 0), 1.15)[..., None]
        y, x = np.mgrid[0:height, 0:width].astype(np.float32)
        self.x, self.y = x / width, y / height
        luminance = cv2.cvtColor(self.base, cv2.COLOR_RGB2GRAY)
        # 将天空倒影、岸侧阴影与细波纹分离，悬沙增多时削弱水下纹理。
        smooth = cv2.GaussianBlur(luminance, (0, 0), width / 120)
        self.shading = (0.55 * (smooth - 114) + 0.78 * (luminance - smooth))[..., None]
        rng = np.random.default_rng(42)
        self.eddies = cv2.resize(
            rng.standard_normal((16, 10)).astype(np.float32),
            (width, height),
            interpolation=cv2.INTER_CUBIC,
        )

    def frame(self, depth: float, t: float = 0.0) -> np.ndarray:
        x, y = self.x, self.y
        # 流动的泥沙带及两组不同方向的风浪。岸坡、天空保持固定。
        stream = np.sin(11 * x + 2 * np.sin(7 * y - 1.5 * t)) + 0.45 * self.eddies
        thickness = depth * np.clip(1 + 0.16 * stream, 0.45, 1.6)
        opacity = -np.expm1(-thickness)[..., None]
        ochre = np.array([182, 143, 86], np.float32) - np.array([3, 23, 29], np.float32) * min(
            depth / 3.8, 1
        )
        silt = ochre + self.shading
        phase = 430 * np.log(0.5 + y) + 4 * np.sin(34 * x - t)
        waves = 3.5 * np.sin(phase - 7 * t) + 2.7 * np.sin(1.9 * phase + 61 * x + 10 * t)
        delta = opacity * (silt - self.base) + waves[..., None]
        return np.clip(self.base + self.water * delta, 0, 255).astype(np.uint8)


def main():
    OUTPUT.mkdir(exist_ok=True, parents=True)
    scene = Scene(1280, 720)
    for index, depth in enumerate(DEPTHS, start=1):
        Image.fromarray(scene.frame(depth)).save(
            OUTPUT / f"river_{index}.jpg", quality=95, subsampling=0
        )
    scene = Scene(960, 540)
    writer = imageio_ffmpeg.write_frames(
        str(OUTPUT / "river_demo.mp4"),
        (960, 540),
        fps=FPS,
        codec="libx264",
        quality=8,
        macro_block_size=2,
        output_params=["-movflags", "+faststart"],
    )
    writer.send(None)
    try:
        for i in range(FPS * DURATION):
            t = i / FPS
            depth = np.interp(t, [0.5, 2.5, 4.5, 6.5, 8.5], DEPTHS)
            writer.send(scene.frame(float(depth), t))
    finally:
        writer.close()
    print(f"已生成五级场景与 {DURATION} 秒视频，保存至 {OUTPUT}")


if __name__ == "__main__":
    main()
