"""中文单帧分析工作台。"""

from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from tempfile import mkdtemp

import gradio as gr

from scripts.cases import CASES, K, frame
from src.gauge_reader import Calibration, GaugeReader
from src.pipeline import run
from src.triple_verifier import export, verify
from src.visualization import overlay

CSS = """
.gradio-container{max-width:1240px!important;margin:auto!important;--color-accent:#155eef;--color-accent-soft:#eef4ff;--primary-500:#155eef;--primary-600:#155eef;font:14px 'Microsoft YaHei','Noto Sans SC',sans-serif;font-variant-numeric:tabular-nums;background:#f3f5f8;color:#142030}
#bar{background:#0f1e2e;color:white;padding:14px 18px;font-size:17px;font-weight:600}
.gradio-container .block{border-radius:5px!important;border-color:#d7dfe8!important;box-shadow:none!important}
.gradio-container button{border-radius:4px!important}
#submit{background:#155eef;color:white;background-image:none}
#out{background:white;padding:14px;border-left:2px solid #155eef}
#out strong{font:600 32px monospace}
#out b{padding:3px 8px;border:1px solid currentColor;border-radius:4px}
"""
MODES = {
    "黑白 / 红白 / 蓝白 E 字尺": "staff",
    "黄黑交替尺": "alternating",
    "蓝白条尺 · 反光水线": "meniscus",
    "无尺墙面": "virtual",
}


@lru_cache(maxsize=1)
def engine():
    return GaugeReader()


# cuDNN initializes execution plans per thread. Keep all GPU work on one warmed worker.
worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="gauge-cuda")


def infer(image, cal):
    return run(engine(), image, cal)


def select_case(key):
    cal = CASES[key][3]
    return (
        frame(key),
        cal.left,
        cal.right,
        cal.ref_y,
        cal.ref_m,
        round(cal.px_per_cm, 8),
        cal.mode,
        None,
        None,
    )


def analyze(image, left, right, y, level, scale, mode, camera, rtu):
    if image is None:
        raise gr.Error("请先上传画面")
    try:
        cal = Calibration(int(left), int(right), y, level, scale, mode)
        result, enhanced, water = worker.submit(infer, image, cal).result()
        ai = result["level_m"]
        pitch = result["e_unit_px"]
        metric = "不适用" if mode == "virtual" else (f"{pitch:.1f} px" if pitch else "未确认")
        if mode != "virtual" and not result["e_ok"]:
            metric += " · 请复核分辨率"
        verdict = "未输入完整球机与 RTU 水位，仅输出 AI 结果"
        files = []
        if camera is not None and rtu is not None:
            row = verify("单帧", camera, ai, rtu)
            color = "#15803D" if row["max_diff_cm"] <= 2 else "#B91C1C"
            verdict = f"""<b style="color:{color}">{row["status"]}</b>　最大互差 {row["max_diff_cm"]:.2f} cm　{row["reason"]}"""
            folder = Path(mkdtemp(prefix="gauge-"))
            for ext in ("json", "csv"):
                path = folder / f"verification.{ext}"
                export([dict(**row, **result)], path)
                files.append(str(path))
        return (
            overlay(enhanced, result, cal, water),
            f"""<strong>{ai:.3f}</strong> m　{verdict}<br>
  水线 {result["waterline_y"]} px　5 cm 等效高度 {metric}　单帧 {result["elapsed_ms"]:.2f} ms　{"低照度增强" if result["enhanced"] else "常规照度"}""",
            files,
        )
    except (TypeError, ValueError) as exc:
        raise gr.Error(f"请检查输入与标定参数。{exc}") from exc


def build_app():
    with gr.Blocks(title="ALG-05 水尺水位 AI 识别与校核", analytics_enabled=False) as demo:
        gr.HTML('<div id="bar">水利智能监测算法能力库　/　ALG-05　水尺水位 AI 识别与校核</div>')
        with gr.Row():
            with gr.Column(scale=7):
                source = gr.Image(
                    value=frame("day"),
                    type="numpy",
                    format="png",
                    label="原始画面 · 上传后请按实际像素重新标定",
                    height=320,
                )
                result = gr.Image(label="增强与水线 · 蓝色水体掩膜", interactive=False, height=320)
            with gr.Column(scale=5):
                selector = gr.Radio(
                    [(v[0], k) for k, v in CASES.items()],
                    value="day",
                    label="载入实拍样本与标定 · 夜间为降照演练",
                )
                mode = gr.Dropdown(list(MODES.items()), value=K.mode, label="尺面类型")
                with gr.Row():
                    left = gr.Number(value=K.left, label="左边界 x (px)", precision=0)
                    right = gr.Number(value=K.right, label="右边界 x (px)", precision=0)
                with gr.Row():
                    y = gr.Number(K.ref_y, label="基准 y (px)")
                    level = gr.Number(K.ref_m, label="基准高程 (m)")
                    scale = gr.Number(round(K.px_per_cm, 8), label="比例 (px/cm)")
                with gr.Row():
                    camera = gr.Number(value=None, label="前端球机 (m)")
                    rtu = gr.Number(value=None, label="RTU (m)")
                button = gr.Button("识别水位并校核", elem_id="submit")
                output = gr.HTML(elem_id="out")
                files = gr.File(
                    label="校核报告", interactive=False, file_count="multiple", height=115
                )
        gr.Markdown(
            "SegFormer-B0 · 本机 CUDA 推理。水尺竖直、相机固定、三源高程基准一致时使用。结果供辅助复核。  \n实拍裁切源自 Wikimedia Commons · Karbohut (CC BY-SA 4.0)、Joeb07 和 S.J. de Waard (CC BY 3.0)，详见 samples/real/SOURCES.md。"
        )
        inputs = [source, left, right, y, level, scale, mode, camera, rtu]
        selector.input(select_case, selector, inputs)
        button.click(analyze, inputs, [result, output, files])
    return demo


if __name__ == "__main__":
    # Prepare CUDA kernels before accepting requests.
    worker.submit(infer, frame("day"), K).result()
    build_app().launch(css=CSS, footer_links=[])
