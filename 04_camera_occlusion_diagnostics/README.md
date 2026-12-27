# ALG-04 画面遮挡与异常诊断

输入实拍图或固定帧率视频，输出主故障、诊断依据、质量指标、候选掩膜、定位叠图和运维工单。静态工作台可直接打开 [index.html](../docs/04_camera_occlusion_diagnostics/index.html)，需保留上一级的 `site.css` 和 `favicon.svg`。

## 复现

从本目录执行，使用 Python 3.12 和独立的 uv 环境。

```sh
uv sync --locked
# 已随项目提供样本。需要重新获取时运行下一行。
uv run python scripts/download_real_samples.py
uv run python scripts/validate_samples.py --device cuda
uv run python scripts/build_static_demo.py
uv run pytest -q tests/test_diagnostics.py
uv run python app.py
```

模型为 [OpenAI CLIP ViT-B/32](https://huggingface.co/openai/clip-vit-base-patch32/tree/3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268)。优先读取 Hugging Face 本机缓存，缺失时下载指定版本。验收默认要求 CUDA，普通电脑可用 `--device auto` 或 `--device cpu`。Gradio 自动选择设备，启动后按终端地址打开，上传文件优先于内置工况。

下载脚本核对三张 Commons 原图的 SHA-256。也可指定 `--cache 原图目录` 从已下载原图重建。每次验证会重写 [报告](samples/real/validation_report.json)、叠图、[JSON](samples/real/orders.json) 和 [CSV](samples/real/orders.csv)，生成新工单编号与时间。随后运行构建脚本更新静态目录内的 data.js 和 media，保留手写页面与样式。体积上限按 8,000,000 字节检查。

## 本次验收

RTX 5090，PyTorch 2.9.1+cu128，CUDA 12.8。六个样本各代表一种工况，联合诊断命中 6/6，生成 5 张工单。原图署名、许可和衍生方法见 [SOURCES.md](samples/real/SOURCES.md)。点位为演示别名，照片中的蛛网与枝叶为近景示例，没有遮挡面积人工标注。

| 输入 | 来源 | 联合诊断 | 量化依据 |
|---|---|---|---|
| river.jpg | 河道实拍 | 正常 | 有效像素 94.44% |
| web.jpg | 露珠蛛网实拍 | 蜘蛛网遮挡 | 候选面积 31.32% |
| grass.jpg | 枝叶近景实拍 | 杂草遮挡 | 候选面积 96.34% |
| black.png | 河道图全通道归零 | 黑屏故障 | P95 亮度 0 灰阶 |
| cast.png | 河道图绿色增益降至 4% | 色彩异常 | Lab 色偏 53.02，极端饱和像素 78.58% |
| freeze.mp4 | 河道图重复编码 60 帧 | 假在线冻结 | 10 帧/s，冻结 6.00 s，MAE 0，SSIM 1 |

## 诊断与处置边界

- `src/clip_occlusion.py` 在五类英文提示词上分别平均单位文本向量，归一化后计算图文相似度和 softmax 相对得分。模型输入只取图像，验证标签仅用于事后计分。冻结视频的单帧语义为正常河道。
- `src/quality_diagnostics.py` 用 8 位灰度、P99−P1 动态范围、RGB 相关系数、Lab 均值偏移和拉普拉斯方差衡量画面质量。局部高频亮纹、边缘密度、绿色范围及低对比暗区产生候选区。占比按掩膜像素估算，不能视作真实镜面覆盖率。
- 视频首帧参与空间与语义诊断，所有解码帧参与时间分析，报告保留前 120 帧的趋势。连续至少 3 帧且时长达到 2 s，帧间 MAE ≤ 0.02 灰阶、SSIM ≥ 0.9999、绝对差标准差 ≤ 0.15 灰阶时判为冻结。最长连续段按帧数除以帧率计时。无噪声的静态场景也可能触发，需核查视频源。
- `src/pipeline.py` 按黑屏、冻结、严重偏色、模糊、语义遮挡、污渍依次判定主故障。`src/work_order.py` 定义演示级别和处置时限。工单按待派单 → 已派单 → 处理中 → 复核通过流转，最后一步归档。导出保留状态历史。没有连接外部派单系统。
- 静态页内置结果来自验证报告，支持单张工单和整批工单导出。流转只在当前页面有效，刷新前请导出。在线传图仅用浏览器 Canvas 做轻量初筛，使用 Gradio 可对新文件执行完整推理。
- 这组六例用于验证功能，结果不能外推为现场准确率。不同机位、天气、压缩和夜视模式需要独立标注样本与阈值校准。
