"""本地 Gradio 视频分析工作台。"""

from functools import lru_cache
from pathlib import Path
from tempfile import mkdtemp

import cv2
import gradio as gr

from src.config import DEMO, DISCLAIMER, LEVELS
from src.pipeline import RainfallPipeline, export
from src.visualizer import plot, render


@lru_cache(maxsize=1)
def engine():
    return RainfallPipeline()


def show(index, state):
    if not state:
        raise gr.Error("请先运行分析")
    i = int(index)
    folder, report = state
    row = report["records"][i]
    paths = [str(Path(folder) / f"{i}-{j}.jpg") for j in range(3)]
    return (
        *paths,
        (
            f"**{row['time_s']:.1f} s　{row['level']} · {row['alert_level']}**　"
            f"{row['mm_per_hour']:.2f} mm/h　累计 {row['cumulative_mm']:.4f} mm\n\n"
            f"雨丝覆盖 {row['streak_density']:.3f}%　CLIP {row['semantic_score']:.1f} 分　"
            f"综合 {row['rain_score']:.1f} 分"
        ),
    )


def analyze(path):
    if not path:
        raise gr.Error("请先选择视频")
    folder = Path(mkdtemp(prefix="rain-duty-"))

    def save(i, frame, mask):
        for j, image in enumerate((frame, *render(frame, mask))):
            cv2.imwrite(str(folder / f"{i}-{j}.jpg"), image)

    try:
        report = engine().analyze(path, on_frame=save)
    except ValueError as exc:
        raise gr.Error(str(exc)) from exc
    downloads = [str(p) for p in export(report, folder)]
    plot(report, folder / "chart.png")
    state = (str(folder), report)
    rows = report["records"]
    peak = max(range(len(rows)), key=lambda i: rows[i]["rain_score"])
    events = [
        [
            e["event_id"],
            e["start_time_s"],
            e["end_time_s"] if e["end_time_s"] is not None else "未结束",
            e["duration_s"],
            LEVELS[e["peak_grade"]],
            e["max_mm_h"],
            e["estimated_total_mm"],
            e["alert_level"],
        ]
        for e in report["events"]
    ]
    logs = [[log["time_s"], log["message"]] for log in report["duty_log"]]
    return (
        state,
        gr.Slider(
            minimum=0, maximum=max(1, len(rows) - 1), step=1, value=peak, interactive=len(rows) > 1
        ),
        *show(peak, state),
        str(folder / "chart.png"),
        events,
        logs,
        downloads,
        f"CLIP ViT-B/32 · {report['runtime']['hardware']} · 采样 {report['interval_s']:.2f} s/窗",
    )


CSS = """
body {background:#F3F5F8!important}
@media(max-width:600px) {#mast {font-size:14px!important;padding:0 8px!important}}

.gradio-container {font-family:"PingFang SC","Microsoft YaHei","Noto Sans SC",system-ui,sans-serif!important;
 font-variant-numeric:tabular-nums; --body-background-fill:#F3F5F8; --block-radius:5px;
 --block-border-color:#D7DFE8; --block-background-fill:white; --body-text-color:#142030;
 --button-primary-background-fill:#155EEF; --button-primary-background-fill-hover:#0E4AD0;
 --slider-color:#155EEF; --color-accent:#155EEF; --color-accent-soft:#EEF4FF;
 --button-primary-border-color:#155EEF; --button-large-radius:4px; --block-shadow:none;}
#mast {background:#0F1E2E;color:white;height:52px;display:flex;align-items:center;padding:0 16px;
 font-size:17px;font-weight:600}
.gradio-container .prose {font-size:14px;color:#142030}
"""


def build_app():
    with gr.Blocks(title="周边降雨量级识别", analytics_enabled=False) as app:
        gr.HTML('<div id="mast">水利智能监测算法能力库　/　ALG-02 周边降雨量级识别</div>')
        state = gr.State()
        with gr.Row():
            with gr.Column(scale=7):
                source = gr.Video(value=str(DEMO), label="监测视频 · 内置多地实拍拼接片，可替换")
                run = gr.Button("开始视频分析", variant="primary")
            with gr.Column(scale=5):
                runtime = gr.Markdown("多帧雨丝特征与 CLIP 气象评分 · 本地推理")
                reading = gr.Markdown("分析后默认显示综合分峰值。")
                slider = gr.Slider(
                    0, 1, step=1, label="采样窗序号", interactive=False, container=True
                )
                downloads = gr.File(label="值守报告", file_count="multiple")
                gr.Markdown(DISCLAIMER)
        with gr.Row():
            images = [
                gr.Image(label=title, interactive=False, height=235)
                for title in ("原始帧", "雨丝提取叠图", "雨丝密度热力图")
            ]
        gr.Markdown("**雨势等级变化**")
        chart = gr.Image(label="雨势等级变化", show_label=False, interactive=False)
        events = gr.Dataframe(
            headers=[
                "事件",
                "起雨 (s)",
                "停雨 (s)",
                "持续 (s)",
                "峰值",
                "峰值 (mm/h)",
                "累计 (mm)",
                "预警",
            ],
            label="降雨事件台账",
            interactive=False,
        )
        logs = gr.Dataframe(headers=["时间 (s)", "记录"], label="防汛值守日志", interactive=False)
        run.click(
            analyze,
            source,
            [state, slider, *images, reading, chart, events, logs, downloads, runtime],
        )
        slider.input(show, [slider, state], [*images, reading])
    return app


if __name__ == "__main__":
    build_app().launch(css=CSS, allowed_paths=[str(DEMO)], footer_links=[])
