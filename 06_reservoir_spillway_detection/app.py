"""本地中文值守台。一次提交对应一个独立的抓拍目录。"""

import json
import tempfile
import zipfile
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

import cv2
import gradio as gr
import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties

from src.pipeline import Pipeline, export_alerts, read_rgb
from src.station_archive import STATIONS
from src.visualization import COLORS

REAL = Path(__file__).parent / "samples/real"
SOURCES = json.loads((REAL / "sources.json").read_text())
CSS = """
body, .gradio-container {background:#F3F5F8!important;color:#142030;font:14px 'Microsoft YaHei','Noto Sans SC',system-ui,sans-serif;font-variant-numeric:tabular-nums}
.gradio-container {max-width:1240px!important;margin:auto}
#mast {background:#0f1e2e;color:white;padding:14px 16px;font-size:17px;font-weight:600}
#mast a {color:white} #mast small {color:#cedae9!important;font:13px Consolas,monospace}
.gradio-container .block, .gradio-container .form {border:1px solid #d7dfe8!important;border-radius:6px!important;box-shadow:none!important}
.gradio-container button {border-radius:4px!important;box-shadow:none!important}
#run {background:#155eef!important;color:#fff!important}
#profile {padding:10px 12px;background:white}
#verdict {background:white;padding:12px 16px;border:1px solid #D7DFE8;border-radius:4px}
"""


@lru_cache
def engine():
    return Pipeline()


def profile(code):
    a = STATIONS[code]
    return (
        f"**{a.name} · {a.camera}**　闸孔 {a.gates} 孔　总库容 {a.curve[-1][1]} 万 m³\n\n"
        f"汛限水位 {a.limit_m} m　设计洪水位 {a.design_m} m　输入范围 {a.curve[0][0]}–{a.curve[-1][0]} m"
    )


def curve(code, level):
    a = STATIONS[code]
    f = Figure(figsize=(5, 2.6), tight_layout=True)
    ax = f.subplots()
    ax.plot(*zip(*a.curve), color="#155EEF", marker=".")
    ax.axvline(a.limit_m, color="#C2410C", linestyle="--")
    ax.scatter([level], [a.reading(level)["storage"]], color="#142030", s=45, zorder=4)
    ax.grid(color="#E8EDF3")
    ax.set_xlabel(
        "水位 / m", fontproperties=FontProperties(family=["Noto Sans CJK SC", "sans-serif"])
    )
    ax.set_ylabel(
        "库容 / 万 m³", fontproperties=FontProperties(family=["Noto Sans CJK SC", "sans-serif"])
    )
    return f


def select_station(code):
    level = STATIONS[code].levels[0]
    return profile(code), level, curve(code, level)


def sample(i):
    s = SOURCES[i]
    return str(REAL / s["file"]), s["station"], *select_station(s["station"])


def analyze(path, code, level):
    if not path:
        raise gr.Error("请先选择样本或上传文件")
    try:
        STATIONS[code].reading(level)
    except (ValueError, TypeError) as exc:
        raise gr.Error(str(exc)) from exc
    folder = Path(tempfile.mkdtemp(prefix="spillway-"))
    pipe = engine()
    records = []
    gallery = []
    start = datetime.now()
    duration = 1
    if Path(path).suffix.lower() in {".mp4", ".webm", ".mov", ".avi"}:
        cap = cv2.VideoCapture(path)
        duration = min(
            30, max(1, round(cap.get(cv2.CAP_PROP_FRAME_COUNT) / (cap.get(cv2.CAP_PROP_FPS) or 1)))
        )
        cap.release()
    for i in range(duration):
        rgb = read_rgb(path, i)
        t = (start + timedelta(seconds=i)).isoformat(timespec="seconds")
        r, vis = pipe.monitor(rgb, code, level, t, folder, f"{code}-{i:03d}")
        records.append(r)
        if r["grade"]:
            gallery.append((str(folder / r["capture"]), f"{t} · {r['state']}"))
        color = COLORS[r["grade"]]
        boxes = "、".join(f"{w}×{h} px" for x, y, w, h in r["boxes"]) or "无有效目标"
        status = (
            f'<strong style="color:rgb{color};font-size:18px">{r["state"]}</strong>'
            f"　{r['ms']:.1f} ms　{boxes}<br>第 {i + 1} 帧 · 白沫占比 {r['foam_ratio']:.1%}"
            f"　库容 {r['storage']} 万 m³　距汛限 {r['delta_m']:+.2f} m"
        )
        yield vis, status, curve(code, level), gallery, None, r
    paths = export_alerts(records, folder)
    bundle = folder / "captures.zip"
    with zipfile.ZipFile(bundle, "w") as z:
        for p in [*paths, *sorted(folder.glob("captures/*.jpg"))]:
            z.write(p, p.relative_to(folder))
    yield vis, status, curve(code, level), gallery, [str(p) for p in (*paths, bundle)], r


def build():
    code = "KRB"
    with gr.Blocks(title="ALG-06 水库泄洪与溢洪识别") as demo:
        gr.HTML(
            '<div id="mast"><a href="/portal/index.html">算法能力库</a>　/　ALG-06 水库泄洪与溢洪识别　<small>SegFormer-B0 + CLIP · CUDA</small></div>'
        )
        with gr.Row():
            with gr.Column(scale=7):
                view = gr.Image(label="水柱框与掩膜 · GPU 识别结果", height=380, interactive=False)
                source = gr.File(
                    label="上传照片或视频 · 每秒取 1 帧，最多 30 秒",
                    file_types=[".jpg", ".jpeg", ".png", ".webp", ".mp4", ".webm", ".mov", ".avi"],
                    value=str(REAL / "jets.mp4"),
                )
                examples = gr.Dropdown(
                    [(x["title"], i) for i, x in enumerate(SOURCES)],
                    label="Wikimedia Commons 实拍样本",
                    value=3,
                )
            with gr.Column(scale=5):
                station = gr.Dropdown(
                    [(s.name, k) for k, s in STATIONS.items()],
                    value=code,
                    label="一站一档 · 演示参数",
                )
                info = gr.Markdown(profile(code),elem_id="profile")
                level = gr.Number(
                    value=STATIONS[code].levels[0], label="当前水位 / m（人工输入，视频全程沿用）"
                )
                run = gr.Button("开始识别", elem_id="run")
                status = gr.HTML("等待识别", elem_id="verdict")
                chart = gr.Plot(
                    value=curve(code, STATIONS[code].levels[0]), label="库容水位曲线 · 虚线为汛限"
                )
        gallery = gr.Gallery(label="本次告警抓拍 · 点击放大", columns=4, height=220)
        downloads = gr.File(label="导出台账与抓拍包", file_count="multiple", interactive=False)
        with gr.Accordion("逐帧结果与样本来源", open=False):
            data = gr.JSON(label="当前帧")
            gr.Markdown(
                "\n\n".join(
                    f"[{s['title']}]({s['url']}) · {s['author']} · [{s['license']}]({s['license_url']})"
                    for s in SOURCES
                )
            )
        gr.Markdown(
            "工程参数为演示值，时间为本次识别起点加视频偏移。视觉告警仅供复核。原片经裁切、静音与转码，沿用原许可。"
        )
        examples.input(sample, examples, [source, station, info, level, chart])
        station.input(select_station, station, [info, level, chart])
        run.click(
            analyze,
            [source, station, level],
            [view, status, chart, gallery, downloads, data],
            concurrency_limit=1,
        )
    return demo


def server():
    app = FastAPI()
    docs = Path(__file__).resolve().parent.parent / "docs"
    if docs.is_dir():
        app.mount("/portal", StaticFiles(directory=docs, html=True))
    return gr.mount_gradio_app(
        app,
        build(),
        path="/",
        css=CSS,
        theme=gr.themes.Base(primary_hue="blue"),
        allowed_paths=[str(REAL.resolve())],
    )


if __name__ == "__main__":
    uvicorn.run(server(), host="127.0.0.1", port=17806)
