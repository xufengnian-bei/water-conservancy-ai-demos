"""BGR 8 位信号诊断，单帧与时域证据分开记录。"""

import cv2
import numpy as np

FREEZE_SECONDS = 2.0


def scaled(frame, width=800):
    h, w = frame.shape[:2]
    if w <= width:
        return frame
    return cv2.resize(frame, (width, max(1, round(h * width / w))), interpolation=cv2.INTER_AREA)


def measure(frame):
    bgr = scaled(frame)
    y = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    p01, p95, p99 = np.percentile(y, [1, 95, 99])
    _, a, b, _ = cv2.mean(cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB))
    rgb = bgr[:, :, ::-1].reshape(-1, 3).astype(np.float32)
    centered = rgb - rgb.mean(axis=0)
    gram = centered.T @ centered
    std = np.sqrt(gram.diagonal())
    corr = gram / np.maximum(np.outer(std, std), 1e-6)
    sat = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)[:, :, 1]
    return {
        "brightness": float(y.mean()),
        "p95": float(p95),
        "dynamic_range": float(p99 - p01),
        "valid_pct": float((y > 16).mean() * 100),
        "lab_a": a - 128,
        "lab_b": b - 128,
        "color_shift": float(np.hypot(a - 128, b - 128)),
        "rgb_corr": [float(corr[i, j]) for i, j in ((0, 1), (0, 2), (1, 2))],
        "saturation_pct": float(((sat > 235) & (y > 20)).mean() * 100),
        "sharpness": float(cv2.Laplacian(y, cv2.CV_32F).var()),
    }


def ssim(a, b):
    """11×11 局部高斯窗，8 位灰度。"""

    def avg(x):
        return cv2.GaussianBlur(x, (11, 11), 1.5)

    x, y = a.astype(np.float32), b.astype(np.float32)
    mx, my = avg(x), avg(y)
    cov = avg(x * y) - mx * my
    var = avg(x * x) - mx * mx + avg(y * y) - my * my
    c1, c2 = 2.55**2, 7.65**2
    return float(
        np.clip(
            np.mean(
                ((2 * mx * my + c1) * (2 * cov + c2)) / ((mx * mx + my * my + c1) * (var + c2))
            ),
            -1,
            1,
        )
    )


def temporal(frames, fps):
    if not np.isfinite(fps) or fps <= 0:
        raise ValueError("帧率须大于零")
    previous = prev_gray = None
    trace = []
    total_mae = total_ssim = 0.0
    count = longest = run = start = 0
    for frame in frames:
        small = scaled(frame, 320)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        count += 1
        if previous is not None:
            if small.shape != previous.shape:
                raise ValueError("视频帧尺寸不一致")
            delta = cv2.absdiff(previous, small)
            mae = float(delta.mean())
            similarity = ssim(prev_gray, gray)
            total_mae += mae
            total_ssim += similarity
            # 从相邻帧对恢复帧数，连续 N 帧占 N/fps 秒。
            if mae <= 0.02 and similarity >= 0.9999 and delta.std() <= 0.15:
                run = (run or 1) + 1
                if run > longest:
                    longest, start = run, count - run
            else:
                run = 0
        # 保留前 120 个采样点供工作台回放，长视频仍逐帧检测。
        if count <= 120:
            trace.append(round(run / fps, 6))
        previous, prev_gray = small, gray
    if not count:
        raise ValueError("未读取到视频帧")
    frozen = longest >= 3 and longest / fps >= FREEZE_SECONDS
    return {
        "frames": count,
        "fps": fps,
        "static_run_s": trace,
        "mae": total_mae / (count - 1) if count > 1 else None,
        "ssim": total_ssim / (count - 1) if count > 1 else None,
        "freeze_s": longest / fps if frozen else 0,
        "freeze_start_s": start / fps if frozen else None,
    }


def regions(frame):
    """局部亮度残差、边缘密度与失焦区生成候选掩膜。"""
    small = scaled(frame)
    y = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    f = y.astype(np.float32)
    mean = cv2.blur(f, (21, 21))
    contrast = np.sqrt(np.maximum(0, cv2.blur(f * f, (21, 21)) - mean * mean))
    edge = cv2.Canny(y, 45, 100)
    density = cv2.blur(edge.astype(np.float32) / 255, (15, 15))
    hp = f - cv2.GaussianBlur(f, (0, 0), 2)
    bright = (hp > 12) & (density > 0.018)
    strands = cv2.morphologyEx(bright.astype("uint8"), cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    h, s, v = cv2.split(cv2.cvtColor(small, cv2.COLOR_BGR2HSV))
    foliage = (h >= 20) & (h <= 90) & (s > 55) & (v > 32) & ((density > 0.04) | (contrast < 12))
    flat = (contrast < 4) & (density < 0.01)
    # 限定在画面内部、四周仍有纹理的成片暗斑，过滤天空和全局失焦。
    count, labels, stats, _ = cv2.connectedComponentsWithStats((flat & (mean < 75)).astype("uint8"))
    stain = np.zeros_like(y)
    for i in range(1, count):
        x, top, w, height, area = stats[i]
        if (
            0 < x < y.shape[1] - w
            and 0 < top < y.shape[0] - height
            and 0.035 < area / y.size < 0.55
            and area > 0.45 * w * height
        ):
            stain[labels == i] = 1

    def mask(arr, radius):
        dilated = cv2.dilate(arr.astype("uint8"), np.ones((radius, radius), np.uint8))
        return cv2.resize(dilated, frame.shape[1::-1], interpolation=cv2.INTER_NEAREST).astype(bool)

    return {
        "蜘蛛网遮挡": mask(strands, 5),
        "杂草遮挡": mask(foliage, 5),
        "异物污渍": mask(stain, 9),
        "失焦模糊": mask(flat, 3),
    }
