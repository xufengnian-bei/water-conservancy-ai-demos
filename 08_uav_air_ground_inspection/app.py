"""中文空地巡检工作台。内置样本和新图都在本机重新推理。"""

from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from tempfile import mkdtemp

import gradio as gr
import torch

from src.mission_report import export
from src.pipeline import CATALOG, REAL, Pipeline, sample

CSS = """
.gradio-container {max-width:1240px!important;margin:auto!important;background:#F3F5F8;color:#142030;
 font:14px/1.55 "PingFang SC","Microsoft YaHei","Noto Sans SC",system-ui,sans-serif;
 font-variant-numeric:tabular-nums}
#bar {background:#0F1E2E;color:white;min-height:52px;padding:0!important}
#bar .heading {color:white!important;font-size:17px;font-weight:600;line-height:1.35;padding:3px 6px}
#bar a {color:white}
#target-list table {border:0;width:100%;text-align:center;border-collapse:collapse}
#target-list td,#target-list th {border:0;border-bottom:1px solid #E8EDF3;
 font-size:13px;padding:8px 3px;color:#142030}
#target-list th {background:#F3F5F8;color:#4B5B6E}
#target-list td {font-family:"JetBrains Mono",Consolas,monospace}
#target-list .result-note {color:#4B5B6E;font-size:13px;padding:6px}
@media(max-width:600px) {
 #bar .heading {font-size:14px;padding:4px 3px}
 .gradio-container {padding:10px!important}
}
#run {background:#155EEF;color:white;border:0;border-radius:4px}
.gradio-container .block {border:1px solid #D7DFE8;border-radius:6px;box-shadow:none}
#readout {border-left:2px solid #155EEF;padding:10px;background:white}
#readout b {font:700 32px "JetBrains Mono",Consolas,monospace}
#readout p {margin:6px 0;color:#4B5B6E}
"""
worker = ThreadPoolExecutor(max_workers=1)
MODES = {"红外热成像": "thermal", "高空可见光": "visible"}


@lru_cache(maxsize=1)
def engine():
    return Pipeline("cuda" if torch.cuda.is_available() else "cpu")


def analyze(index, upload, mode):
    if upload is None:
        row = CATALOG[index]
        image = sample(row)
        mode = row["mode"]
        waypoint = index + 1
    else:
        image = upload
        mode = MODES[mode]
        waypoint = 0
    report, marked, _ = worker.submit(engine_run, image, mode, waypoint).result()
    files = export(report, mkdtemp(prefix="uav-"))
    targets = report["targets"]
    hardware = torch.cuda.get_device_name() if torch.cuda.is_available() else "CPU"
    summary = f"""<div><b>{len(targets)}</b> 个目标　{report["status"]}
    <p>{"红外热成像" if mode == "thermal" else "可见光"} · {hardware} · {report["elapsed_ms"]} ms</p>
    <p>{report["waypoint"]}　模拟航点 {report["longitude"]:.5f}°E　{report["latitude"]:.5f}°N</p>
    <p>{" ".join(dict.fromkeys(t["advice"] for t in targets))}</p></div>"""
    rows = "<table><thead><tr><th>目标</th><th>宽 × 高 (px)</th><th>≥ 20 px</th><th>置信度</th></tr></thead><tbody>"
    for i, target in enumerate(targets, 1):
        rows += f"""<tr><td>{i:02d} {target["label"]}</td>
        <td>{target["width_px"]} × {target["height_px"]}</td>
        <td>{"达标" if target["meets_height"] else "不足"}</td>
        <td>{target["confidence"]:.1%}</td></tr>"""
        if mode == "thermal":
            rows += f"""<tr><td class="result-note" colspan="4">CLIP 船只语义 {target["clip_boat"]:.1%}　热源峰值 {target["heat_peak"]} / 255</td></tr>"""
    rows += "</tbody></table>"
    return marked, summary, rows, [str(file) for file in files]


def engine_run(image, mode, index):
    return engine().run(image, mode, index)


def build_app():
    choices = [(f"{r['title']} · {r['view']}", i) for i, r in enumerate(CATALOG)]
    with gr.Blocks(title="ALG-08 无人机空地协同识别", analytics_enabled=False) as demo:
        gr.HTML(
            '<div class="heading"><a href="https://xufengnian-bei.github.io/water-conservancy-ai-demos/">算法能力库</a> / ALG-08 无人机空地协同识别</div>',
            elem_id="bar",
        )
        with gr.Row():
            with gr.Column(scale=7):
                display = gr.Image(label="检测框与热源 / 水域叠图", interactive=False, height=390)
                samples = gr.Dropdown(choices=choices, value=0, label="公开实拍 · 按原模态识别")
                with gr.Accordion("上传新图 · 优先于内置样本", open=False):
                    mode = gr.Radio(choices=list(MODES), value="红外热成像", label="上传影像模态")
                    upload = gr.Image(
                        type="pil", sources=["upload", "clipboard"], label="白热热像或可见光实拍"
                    )
            with gr.Column(scale=5):
                run = gr.Button("识别并生成空地协同核查单", elem_id="run")
                summary = gr.HTML(elem_id="readout")
                rows = gr.HTML(elem_id="target-list")
                files = gr.File(file_count="multiple", label="下载本航点核查单", interactive=False)
                gr.Markdown(
                    "橙色表示相对高亮热区，蓝色表示水域。框高不足 20 px 的红外目标已过滤。模拟坐标不可用于导航。采砂和施工许可须另行核验。"
                )
        with gr.Accordion("公开实拍来源与许可", open=False):
            gr.Markdown((REAL / "SOURCES.md").read_text())
        run.click(analyze, [samples, upload, mode], [display, summary, rows, files])
    return demo


if __name__ == "__main__":
    build_app().launch(css=CSS, server_name="127.0.0.1", server_port=17808, footer_links=[])
