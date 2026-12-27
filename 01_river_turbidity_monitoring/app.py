"""水利厅河道浑浊度分级监测演示，启动命令 uv run python app.py。"""

import os
import tempfile
from functools import lru_cache, partial
from html import escape

import gradio as gr
import torch

from src.config import DISCLAIMER, GRADES, ROOT, SAMPLES, Settings
from src.pipeline import Analysis, MonitoringSeries, TurbidityPipeline, export_json
from src.visualizer import heat_overlay, mask_overlay, trend_chart

IMAGES = [str(SAMPLES / f"river_{g.number}.jpg") for g in GRADES]
VIDEO = str(SAMPLES / "river_demo.mp4")
TITLE = "河道浑浊度分级监测"
THEME = gr.themes.Base(
    primary_hue="teal",
    neutral_hue="slate",
    font=["Microsoft YaHei", "Noto Sans CJK SC", "sans-serif"],
)
CSS = (ROOT / "style.css").read_text(encoding="utf-8")
DOWNLOADS = tempfile.TemporaryDirectory(prefix="river-reports-")


@lru_cache(maxsize=1)
def get_pipeline():
    return TurbidityPipeline(Settings(device=os.getenv("RIVER_DEVICE", "auto")))


def header(device):
    hardware = (
        torch.cuda.get_device_name(device).replace("NVIDIA GeForce ", "")
        if device.type == "cuda"
        else "CPU"
    )
    return f"""
    <div class="masthead">
      <svg width="44" height="44" viewBox="0 0 44 44" fill="none" aria-hidden="true">
        <path d="M22 2C17 9 10 16 10 22a12 12 0 0 0 24 0C34 16 27 9 22 2Z" fill="#50e4d1"/>
        <path d="M3 25Q9 19 22 25T41 25M3 33Q9 27 22 33T41 33" stroke="white" stroke-width="3" stroke-linecap="round"/>
      </svg>
      <h1>{TITLE}</h1><span class="edition">水利监测演示系统</span>
      <span class="hardware"><i></i>本地推理　{hardware}</span>
    </div>"""


def download(report: dict):
    with tempfile.NamedTemporaryFile(
        dir=DOWNLOADS.name, prefix="river_", suffix=".json", delete=False
    ) as file:
        path = file.name
    return str(export_json(report, path))


def summary_html(r: dict, series: dict | None = None):
    note = escape(r["note"])
    if r["grade"] is None:
        return f'<div class="notice">无法判定　{note}</div>'
    grade = GRADES[r["grade"] - 1]
    score = r["turbidity_score"]
    reference = escape(r["ntu"].replace(" NTU", ""))
    bands = "".join(f'<span style="background:{g.color}"></span>' for g in GRADES)
    ticks = "".join(f"<span>{n}</span>" for n in range(0, 101, 20))
    bars = ""
    for name, value, color in (
        ("水色光学", r["optical_score"], "#0E978E"),
        ("CLIP 语义", r["semantic_score"], "#4380CE"),
    ):
        bars += f"""<div class="sub-score"><span>{name}</span>
        <div><span style="width:{value}%;background:{color}"></span></div><strong>{value:.1f}</strong></div>"""
    if series:
        position = f"{r['time_s']:g} 秒" if "time_s" in r else f"第 {r['index']} 张"
        context = (
            f"有效 {series['valid_count']} / {series['count']}　·　峰值在 {position}"
            f"　·　中心兜底 {series['fallback_count']} 次"
        )
    else:
        context = ""
    tag = "最高预警 · " if series else ""
    return f"""
    <div class="analysis" style="--level:{grade.color}">
      <div class="score-row">
        <div><span class="value">{score:.2f}</span><span class="unit"> / 100</span></div>
        <span class="badge">{tag}{grade.alert}</span>
      </div>
      <div class="grade-name">{grade.label} 级 · {grade.name}</div>
      <div class="spectrum">{bands}<b style="left:{score}%"></b></div>
      <div class="ticks">{ticks}</div>
      <div class="numbers">
        <div>参考浊度 <small>NTU</small><strong>{reference}</strong></div>
        <div>水体占比<strong>{r["water_ratio"]:.1%}</strong></div>
        <div>水色指数 <small>FUI</small><strong>{r["features"]["fui"]}</strong></div>
      </div>
      {bars}
      {f'<div class="meta">{context}</div>' if context else ""}
      {f'<div class="notice">{note}</div>' if note else ""}
    </div>"""


def details_html(r):
    if not r["features"]:
        return "<p>本次没有足够的有效像素。</p>"
    values = [
        ("L* 明度", "L*"),
        ("a* 红绿轴", "a*"),
        ("b* 黄蓝轴", "b*"),
        ("红蓝比 R/B", "red_blue"),
        ("红绿比 R/G", "red_green"),
        ("归一化泥沙指数", "ndsi"),
    ]
    fields = "".join(
        f"<div>{name}<strong>{r['features'][key]:.3f}</strong></div>" for name, key in values
    )
    return f"""<div class="optical">{fields}</div><div class="meta">
       有效采样占全图 {r["sample_ratio"]:.2%}　·　候选区内强反光占比 {r["glare_ratio"]:.2%}　·　
       综合指数由水色光学 {1 - r["semantic_weight"]:.0%} 和 CLIP 语义 {r["semantic_weight"]:.0%} 加权得到。
    </div>"""


def image_views(result: Analysis):
    rgb, mask = result.rgb, result.region.mask
    return rgb, mask_overlay(rgb, mask), heat_overlay(rgb, mask, result.heat)


def analyze_single(path):
    if not path:
        raise gr.Error("请选择图像")
    try:
        result = get_pipeline().analyze_image(path)
    except (OSError, ValueError) as error:
        raise gr.Error("无法读取图像，请上传有效的 JPG、PNG 或 WebP 图像。") from error
    r = result.report
    source = "内置模拟样本" if str(path) in IMAGES else "上传图像"
    caption = f'<div class="caption">{source}　·　{escape(r["source"])}　·　{result.rgb.shape[1]} × {result.rgb.shape[0]}</div>'
    return *image_views(result), caption, summary_html(r), download(r), details_html(r)


def series_views(series: MonitoringSeries):
    report, peak = series.report, series.peak
    rows = []
    for row in report["records"]:
        when = f"{row['time_s']:g} 秒" if "time_s" in row else row["source"]
        cells = (
            row["index"],
            when,
            row["turbidity_score"],
            row["level"],
            row["ntu"],
            row["alert"],
            row["note"] or "水体分割",
        )
        rows.append(
            "<tr>"
            + "".join(
                f"<td>{escape(str(cell)) if cell is not None else '—'}</td>" for cell in cells
            )
            + "</tr>"
        )
    table = f"""<div class="records"><table><thead><tr><th>序号</th><th>时相</th><th>指数</th>
    <th>等级</th><th>参考浊度</th><th>预警状态</th><th>采样说明</th></tr></thead>
    <tbody>{"".join(rows)}</tbody></table></div>"""
    return (
        gr.update(visible=True),
        summary_html(peak.report, report),
        download(report),
        trend_chart(report["records"]),
        table,
        *image_views(peak),
    )


def analyze_video(path, interval_s):
    if not path:
        raise gr.Error("请上传视频或载入示例视频")
    try:
        return series_views(get_pipeline().analyze_video(path, interval_s))
    except ValueError as error:
        raise gr.Error(str(error)) from error


def analyze_batch(paths):
    if not paths:
        raise gr.Error("请先上传一组按时间排列的图片")
    try:
        return series_views(get_pipeline().analyze_batch(paths))
    except (ValueError, OSError) as error:
        raise gr.Error("请检查各时相文件是否为可读取的图像。") from error


def view_tabs(initial=(None, None, None)):
    views = []
    with gr.Tabs(elem_classes="preview-tabs"):
        for label, image in zip(["原始画面", "水体掩膜", "浑浊度热力图"], initial):
            with gr.Tab(label):
                views.append(
                    gr.Image(
                        value=image,
                        format="png",
                        label=label,
                        show_label=False,
                        interactive=False,
                        buttons=["fullscreen", "download"],
                        elem_classes="preview",
                    )
                )
    return views


def result_box(summary=None, file=None, *, series=False):
    with gr.Column(scale=4, min_width=320, elem_classes=["panel", "result"]):
        with gr.Row(elem_classes="result-title"):
            gr.HTML(f"<h2>{'峰值监测结果' if series else '综合浑浊度指数'}</h2>")
            button = gr.DownloadButton(
                "导出 JSON", value=file, size="sm", min_width=106, scale=0, elem_classes="download"
            )
        body = gr.HTML(summary)
    return body, button


def image_tab():
    *views, caption, summary, file, detail = analyze_single(IMAGES[2])
    with gr.Row(equal_height=True, elem_classes="workspace"):
        with gr.Column(scale=6, min_width=385, elem_classes=["panel", "viewer"]):
            previews = view_tabs(views)
            upload = gr.UploadButton(
                "上传图像分析",
                file_types=["image"],
                variant="primary",
                elem_classes="upload",
                size="md",
            )
            name = gr.HTML(caption)
        body, button = result_box(summary, file)
    with gr.Column(elem_classes=["panel", "sample-panel"]):
        gr.HTML(
            '<div class="section-heading"><h2>五级模拟样本</h2><span>选择图像即可分析</span></div>'
        )
        with gr.Row(elem_classes="samples"):
            examples = [
                gr.Button(
                    f"{g.label} 级  {g.name.split('/')[0]}",
                    icon=path,
                    min_width=100,
                    elem_classes=["sample", f"sample-{g.number}"],
                )
                for g, path in zip(GRADES, IMAGES)
            ]
    with gr.Accordion("水色光学特征与采样详情", open=False):
        details = gr.HTML(detail)
    outputs = [*previews, name, body, button, details]
    upload.upload(analyze_single, upload, outputs, api_name="image", concurrency_id="inference")
    for i, (example, path) in enumerate(zip(examples, IMAGES), start=1):
        example.click(
            partial(analyze_single, path),
            outputs=outputs,
            api_name=f"sample_{i}",
            concurrency_id="inference",
            show_progress="minimal",
        )


def series_tab(video: bool):
    with gr.Row(elem_classes="workspace"):
        with gr.Column(scale=6, min_width=380, elem_classes=["panel", "source"]):
            if video:
                gr.HTML(
                    '<h2>监测视频</h2><div class="meta">内置 10 秒泥沙变化过程，也可替换为本地视频。</div>'
                )
                source = gr.Video(
                    value=VIDEO,
                    sources=["upload"],
                    label="视频",
                    height=275,
                    show_label=False,
                    interactive=True,
                    buttons=[],
                )
                interval = gr.Slider(0.25, 10, value=1, step=0.25, label="抽帧间隔（秒）")
                inputs = [source, interval]
            else:
                gr.HTML(
                    '<h2>多时相影像</h2><div class="meta">按列表顺序分析，可拖动调整拍摄先后顺序。</div>'
                )
                source = gr.File(
                    value=IMAGES,
                    file_count="multiple",
                    file_types=["image"],
                    label="图像列表",
                    allow_reordering=True,
                    height=270,
                    interactive=True,
                    show_label=False,
                )
                inputs = [source]
            with gr.Row():
                restore = gr.Button("载入示例视频" if video else "载入五级样本", min_width=110)
                start = gr.Button(
                    "开始抽帧监测" if video else "分析时序变化", variant="primary", min_width=140
                )
        with gr.Column(scale=4, min_width=320, elem_classes="summary-wrap"):
            with gr.Column(visible=False) as summary_group:
                body, button = result_box(series=True)
            guidance = gr.HTML(
                '<div class="panel guide"><h2>分级与预警</h2>'
                + "".join(
                    f'<div><i style="background:{g.color}"></i><b>{g.label} 级</b>'
                    f"<span>{g.name}</span><b>{g.alert}</b></div>"
                    for g in GRADES
                )
                + "<p>分析完成后，查看峰值画面、时序变化及逐次记录。</p></div>"
            )
    with gr.Column(visible=False, elem_classes=["panel", "sequence"]) as results:
        gr.HTML("<h2>浑浊度变化趋势</h2>")
        trend = gr.Image(
            label="浑浊度趋势",
            interactive=False,
            show_label=False,
            format="png",
            buttons=["fullscreen", "download"],
        )
        with gr.Accordion("逐次监测记录", open=True):
            table = gr.HTML()
        with gr.Accordion("峰值画面与水体分析", open=False):
            views = view_tabs()
    outputs = [results, body, button, trend, table, *views, summary_group, guidance]

    def run(*values):
        data = analyze_video(*values) if video else analyze_batch(*values)
        return *data, gr.update(visible=True), gr.update(visible=False)

    def reset():
        return gr.update(visible=False), gr.update(visible=False), gr.update(visible=True)

    restore.click(lambda: VIDEO if video else IMAGES, outputs=source, api_name=False)
    for field in inputs:
        field.change(reset, outputs=[results, summary_group, guidance], queue=False, api_name=False)
    start.click(
        run,
        inputs=inputs,
        outputs=outputs,
        api_name="video" if video else "batch",
        concurrency_id="inference",
        show_progress_on=start,
    )


def build_demo():
    with gr.Blocks(title=TITLE, analytics_enabled=False, delete_cache=(3600, 86400)) as demo:
        gr.HTML(header(get_pipeline().segmenter.device))
        with gr.Tabs(elem_id="modes"):
            with gr.Tab("单图分析"):
                image_tab()
            with gr.Tab("视频抽帧"):
                series_tab(video=True)
            with gr.Tab("多时相趋势"):
                series_tab(video=False)
        gr.HTML(f'<div class="footnote">{DISCLAIMER}</div>')
    return demo


def launch(**kwargs):
    demo = build_demo()
    demo.queue(default_concurrency_limit=1)
    demo.launch(
        theme=THEME, css=CSS, footer_links=[], allowed_paths=[str(SAMPLES)], share=False, **kwargs
    )
    return demo


if __name__ == "__main__":
    launch()
