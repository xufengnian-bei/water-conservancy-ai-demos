"""中文河湖巡查单帧工作台。"""

import json
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from tempfile import mkdtemp
from uuid import uuid4

import gradio as gr
import numpy as np
from PIL import Image

from src.patrol_stats import export_orders, work_order
from src.pipeline import Pipeline, visualize

SAMPLES = Path(__file__).parent / "samples"
CASES = json.loads((SAMPLES / "catalog.json").read_text("utf-8"))
worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="debris-cuda")
CSS = """
.gradio-container{max-width:1240px!important;margin:auto!important;--color-accent:#155eef;--primary-500:#155eef;--primary-600:#155eef;font:14px 'PingFang SC','Microsoft YaHei','Noto Sans SC',system-ui,sans-serif;font-variant-numeric:tabular-nums;background:#f3f5f8;color:#142030}
#bar{background:#0f1e2e;color:white;padding:14px 18px;font-size:17px;font-weight:600}
.gradio-container .block{border-radius:5px!important;border-color:#d7dfe8!important;box-shadow:none!important}
.gradio-container button{border-radius:4px!important}
#submit{background:#155eef;color:white;background-image:none}
#output{background:white;padding:14px;border-left:2px solid #155eef}
#output strong{font:600 32px monospace}
"""


@lru_cache(maxsize=1)
def engine():
    return Pipeline()


def infer(rgb):
    return engine().predict(rgb)


def analyze(image, district, basin, segment):
    if image is None:
        raise gr.Error("请上传河道照片或选择实拍样本")
    image = image.convert("RGB")
    image.thumbnail((1920, 1920))
    rgb = np.asarray(image)
    result, roi, covered = worker.submit(infer, rgb).result()
    detections = result["detections"]
    overlay, heat = visualize(rgb, roi, covered, detections)
    rows = [
        [i, d["label"], f"{d['bbox'][2]} × {d['bbox'][3]}", f"{d['confidence']:.1%}"]
        for i, d in enumerate(detections, 1)
    ]
    status = "关注 · 待复核" if rows else "正常" if result["roi_pixels"] else "未识别到水面"
    color = "#1D4ED8" if rows else "#15803D" if result["roi_pixels"] else "#B45309"
    coverage = f"{result['coverage_pct']:.3f} %" if result["roi_pixels"] else "—"
    message = f"""<b style="color:{color}">{status}</b>　水面覆盖率 <strong>{coverage}</strong><br>
    {len(rows)} 个目标　小目标 {result["small_count"]} 个　{result["elapsed_ms"]:.2f} ms　{image.width} × {image.height} px"""
    files = []
    if rows:
        key = uuid4().hex[:12]
        order = work_order(
            dict(
                result,
                id=key,
                segment=segment or "待填写",
                district=district or "待填写",
                basin=basin or "待填写",
                mapping="人工填写，待核实",
            )
        )
        folder = Path(mkdtemp(prefix="alg07-"))
        capture = folder / f"{key}.jpg"
        image.save(capture, quality=95)
        for ext in ("json", "csv"):
            path = folder / f"patrol.{ext}"
            path.write_text(export_orders([order], ext), encoding="utf-8")
            files.append(str(path))
        files.append(str(capture))
    return overlay, heat, message, rows, files or None


def build_app():
    with gr.Blocks(title="ALG-07 水面漂浮物识别", analytics_enabled=False) as demo:
        gr.HTML("水利智能监测算法能力库　/　ALG-07　水面漂浮物识别", elem_id="bar")
        with gr.Row():
            with gr.Column(scale=7):
                with gr.Tab("原始画面"):
                    source = gr.Image(
                        label="河道抓拍", type="pil", height=375, sources=["upload", "clipboard"]
                    )
                with gr.Tab("水面 ROI 与检测框"):
                    overlay = gr.Image(label="蓝色水域 · 黄色目标框", interactive=False, height=375)
                with gr.Tab("覆盖密度热力图"):
                    heat = gr.Image(label="局部覆盖密度", interactive=False, height=375)
                gr.Examples(
                    [[str(SAMPLES / "real" / (row["id"] + ".jpg"))] for row in CASES],
                    inputs=[source],
                    label="Wikimedia Commons 实拍样本",
                )
            with gr.Column(scale=5):
                district = gr.Textbox(label="行政区划")
                with gr.Row():
                    basin = gr.Textbox(label="流域")
                    segment = gr.Textbox(label="河长责任段")
                button = gr.Button("识别漂浮物并生成巡河工单", elem_id="submit")
                message = gr.HTML(elem_id="output")
                rows = gr.Dataframe(
                    headers=["编号", "类别", "宽 × 高 (px)", "置信度"], interactive=False
                )
                files = gr.File(label="工单与抓拍下载", file_count="multiple", interactive=False)
        gr.Markdown(
            "SegFormer-B0 + CLIP ViT-B/32 · 本机 CUDA 推理，长边限制 1920 px。"
            "小目标按宽高各 48–96 px 统计。未标注上传图不计算检出率。检测结果需人工复核。"
        )
        with gr.Accordion("实拍来源与许可", open=False):
            gr.Markdown((SAMPLES / "real/SOURCES.md").read_text("utf-8"))
        button.click(
            analyze, [source, district, basin, segment], [overlay, heat, message, rows, files]
        )
    return demo


if __name__ == "__main__":
    worker.submit(infer, np.asarray(Image.open(SAMPLES / "real/ferry.jpg"))).result()
    build_app().launch(css=CSS, footer_links=[])
