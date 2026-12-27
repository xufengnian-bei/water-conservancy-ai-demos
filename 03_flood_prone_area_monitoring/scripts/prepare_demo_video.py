"""七段各 4 秒，在接缝两侧进行 4 帧交叉淡化，模拟站点时间独立于拍摄时间。"""

import json
import subprocess
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.config import DEMO, REAL

FPS = 24
SEGMENT = 4 * FPS
FADE = 4


def frames(file):
    cap = cv2.VideoCapture(str(REAL / file))
    try:
        for _ in range(SEGMENT):
            ok, frame = cap.read()
            if not ok:
                raise ValueError(f"{file} 不足 4 秒")
            yield frame
    finally:
        cap.release()


def compose():
    clips = json.loads((REAL / "sources.json").read_text())
    previous = []
    for i in (0, 1, 2, 3, 2, 1, 0):
        segment = list(frames(clips[i]["file"]))
        if previous:
            # 先将旧画面淡出至新片首帧，再将新画面淡入，保持总帧数不变。
            for j in range(FADE):
                alpha = (j + 1) / (FADE * 2 + 1)
                yield cv2.addWeighted(previous[j], 1 - alpha, segment[0], alpha, 0)
                segment[j] = cv2.addWeighted(
                    previous[-1],
                    (FADE - j) / (FADE * 2 + 1),
                    segment[j],
                    1 - (FADE - j) / (FADE * 2 + 1),
                    0,
                )
        yield from segment[:-FADE]
        previous = segment[-FADE:]
    yield from previous


def main():
    with subprocess.Popen(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
            "-s",
            "768x432",
            "-r",
            str(FPS),
            "-i",
            "-",
            "-an",
            "-c:v",
            "libx264",
            "-threads",
            "4",
            "-crf",
            "26",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(DEMO),
        ],
        stdin=subprocess.PIPE,
    ) as proc:
        for n, frame in enumerate(compose()):
            cv2.rectangle(frame, (10, 10), (245, 36), (22, 30, 40), -1)
            cv2.putText(
                frame,
                f"SIM  /  FLOOD-03   08:00:{n // FPS:02}",
                (17, 28),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.45,
                (255, 255, 255),
                1,
                cv2.LINE_AA,
            )
            proc.stdin.write(frame.tobytes())
    if proc.returncode:
        raise RuntimeError("FFmpeg 编码失败")


if __name__ == "__main__":
    main()
