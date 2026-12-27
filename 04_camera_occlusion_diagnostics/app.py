"""中文本地巡检工作台，模型与规则均在服务器端实时执行。"""

import json
from functools import lru_cache
from html import escape
from tempfile import mkdtemp

import cv2
import gradio as gr

from src.pipeline import REAL, Diagnostics
from src.work_order import COLORS, STATES, advance, export_orders

SAMPLES = {
    "河道实拍": "river.jpg",
    "蛛网实拍": "web.jpg",
    "枝叶实拍": "grass.jpg",
    "信号注入 · 全黑": "black.png",
    "信号注入 · 通道衰减": "cast.png",
    "信号注入 · 连续重复帧": "freeze.mp4",
}
ACTIONS = ["模拟派单", "接单处理", "现场复核通过", "已复核归档"]
VIEWS = ["原始画面", "异常定位叠图"]


@lru_cache(maxsize=1)
def engine():
    return Diagnostics()


def order_ui(order):
    if not order:
        return None, "未触发告警，无需派单。", gr.update(visible=False), None
    step = STATES.index(order["status"])
    links = [str(p) for p in export_orders([order], mkdtemp(prefix="camera-duty-"))]
    stages = " → ".join(f"<b>{s}</b>" if s == order["status"] else s for s in STATES)
    body = f"""<div class="ticket"><b>运维工单</b>　<code>{order["id"]}</code>
      <p>{escape(order["point"])} · {order["level"]} · SLA {order["sla_h"]} h</p>
      <p>触发 <code>{order["triggered_at"][:19]}</code> · 截止 <code>{order["due_at"][:19]}</code></p>
      <p>{order["advice"]}</p><p>{stages}</p></div>"""
    return order, body, gr.update(value=ACTIONS[step], visible=True, interactive=step < 3), links


def progress(order):
    if not order or order["status"] == STATES[-1]:
        raise gr.Error("当前无待处理工单")
    return order_ui(advance(order))


def view_image(images, mode):
    return images[VIEWS.index(mode)] if images else None


def analyze(sample, upload, point, mode):
    path = upload or REAL / SAMPLES[sample]
    try:
        result, frame, _, marked = engine().analyze(path, point.strip() or "临时点位")
    except (ValueError, cv2.error) as exc:
        raise gr.Error("无法分析，请检查图片或视频格式与帧率。") from exc
    m = result["metrics"]
    level = result["order"]["level"] if result["order"] else "正常"
    movement = (
        f"MAE {m['mae']:.3f} 灰阶 · SSIM {m['ssim']:.4f} · 冻结 {m['freeze_s']:.2f} s"
        if m["mae"] is not None
        else "单帧无时域指标"
    )
    summary = f"""<div class="diagnosis" style="border-color:{COLORS[level]}">
      <b style="color:{COLORS[level]}">{result["fault"]} · {level}</b>　{engine().clip.hardware}
      <p>遮挡占比　<strong>{m["occlusion_pct"]:.2f}</strong> %</p>
      <div class="ruler"><div style="width:{m["occlusion_pct"]}%;background:{COLORS[level]}"></div></div>
      <div class="ticks"><code>0%</code><code>25%</code><code>50%</code><code>75%</code><code>100%</code></div>
      <p>{result["reason"]}</p>
      <p>亮度 {m["brightness"]:.1f} 灰阶 · 色偏 {m["color_shift"]:.1f} Lab · 清晰度 {m["sharpness"]:.1f} 灰阶²</p>
      <p>{movement}</p><p>CLIP 语义 · {result["clip_label"]}　{m["clip_pct"]:.2f} %</p></div>"""
    images = [cv2.cvtColor(f, cv2.COLOR_BGR2RGB) for f in (frame, marked)]
    return images, view_image(images, mode), summary, *order_ui(result["order"])


CSS = """
body {background:#F3F5F8!important}
.gradio-container {font-family:"PingFang SC","Microsoft YaHei","Noto Sans SC",system-ui,sans-serif!important;
 font-variant-numeric:tabular-nums; --body-background-fill:#F3F5F8; --block-radius:5px;
 --block-border-color:#D7DFE8; --block-background-fill:white; --body-text-color:#142030;
 --button-primary-background-fill:#155EEF; --button-primary-background-fill-hover:#0E4AD0;
 --button-primary-border-color:#155EEF; --button-large-radius:4px; --block-shadow:none;
 --color-accent:#155EEF; --color-accent-soft:#EEF4FF}
#mast {background:#0F1E2E;color:white;min-height:52px;display:flex;align-items:center;
 padding:0 16px;font-size:17px;font-weight:600}
.diagnosis,.ticket {padding:12px 16px;border:1px solid #D7DFE8;background:white;
 color:#142030;font-size:14px;line-height:1.7;border-radius:5px}
.diagnosis {border-left-width:3px}
.diagnosis strong {font:700 32px monospace}
.ruler {background:#E8EDF3}
.ruler,.ruler div {height:6px}
.ticks {display:flex;justify-content:space-between;color:#4B5B6E;font-size:12px}
.gradio-container input[type=radio]:checked {background-color:#155EEF!important;border-color:#155EEF!important}
.ticket b {color:#155EEF}
.gradio-container .prose {font-size:14px;color:#142030}
@media(max-width:600px){#mast {font-size:14px;padding:6px}}
"""


def build_app():
    credits = json.loads((REAL / "sources.json").read_text())
    attribution = "\n".join(
        f"- [{s['work']}]({s['page']}) · {s['author']} · [{s['license']}]({s['license_url']})"
        for s in credits
    )
    with gr.Blocks(title="画面遮挡与异常诊断", analytics_enabled=False) as demo:
        gr.HTML('<div id="mast">水利智能监测算法能力库　/　ALG-04 画面遮挡与异常诊断</div>')
        images, order = gr.State(), gr.State()
        with gr.Row():
            with gr.Column(scale=7, min_width=280):
                sample = gr.Dropdown(
                    list(SAMPLES), value="蛛网实拍", label="内置工况 · Wikimedia Commons"
                )
                upload = gr.File(
                    label="上传图片或视频优先，清空后使用内置工况", file_types=["image", "video"]
                )
                mode = gr.Radio(VIEWS, value=VIEWS[0], label="诊断视图")
                image = gr.Image(
                    label="本次诊断画面 · 视频显示首帧", interactive=False, format="png", height=380
                )
            with gr.Column(scale=5, min_width=280):
                point = gr.Textbox(value="临时点位", label="巡检点位")
                run = gr.Button("运行诊断", variant="primary")
                summary = gr.HTML("CLIP ViT-B/32 与图像信号联合诊断 · 本机实时推理")
                ticket = gr.HTML()
                step = gr.Button("模拟派单", visible=False, variant="primary")
                files = gr.File(
                    label="当前工单 · JSON / CSV", file_count="multiple", interactive=False
                )
        gr.Markdown("橙色为候选区域，红框为整帧异常。遮挡占比用于辅助巡检，处置以现场复核为准。")
        with gr.Accordion("实拍来源与衍生许可", open=False):
            gr.Markdown(
                attribution
                + "\n\n实拍原图经裁切、缩放、压缩及叠图标注。河道图另用于生成黑屏、偏色与冻结测试样本，衍生素材沿用原作许可。"
            )
        controls = [order, ticket, step, files]
        run.click(analyze, [sample, upload, point, mode], [images, image, summary, *controls])
        mode.input(view_image, [images, mode], image)
        step.click(progress, order, controls)
    return demo


if __name__ == "__main__":
    build_app().launch(css=CSS, footer_links=[])
