# ALG-08 无人机空地协同识别

[双模态工作台](../docs/08_uav_air_ground_inspection/index.html) · [实拍来源与许可](samples/real/SOURCES.md) · [CUDA 验证报告](samples/real/validation_report.json) · [人工重点框](samples/references.json)

## 运行

在本目录使用 Python 3.12 和 uv。验收需要 NVIDIA CUDA GPU，使用空闲的第二张卡时可先执行 `export CUDA_VISIBLE_DEVICES=1`。如果共享 uv 缓存文件节点不足，可设置 `export UV_CACHE_DIR="$HOME/.cache/uv"`。

```sh
uv sync --locked
uv run --locked python scripts/prepare_models.py
# 已附处理后的实拍图。仅重建输入时需要下一步。
uv run --locked python scripts/download_real_uav.py
uv run --locked python scripts/validate_uav.py
uv run --locked pytest -q tests/test_uav.py
uv run --locked python app.py
```

[Gradio 本机入口](http://127.0.0.1:17808/)支持公开样本和上传图。上传图优先，清空后恢复样本。模型常驻单工作线程，首次点击包含加载和预热开销。无 GPU 时 Gradio 可回退到 CPU。推理只读缓存，准备脚本按报告固定版本下载缺失权重并核验 SHA-256。本机 Grounding DINO 另支持 `~/.cache/uav/dino/` 离线快照。

验证脚本重写验证报告与静态目录中的 WebP、data.js，保留手写页面文件。工作台可直接打开或随 docs 部署。页面内置结果为 GPU 预计算，上传试算仅在浏览器中运行亮度或色差连通域初筛。可在 Gradio 对新图重新执行全部模型。

## 样本回归

RTX 5090、PyTorch 2.9.1+cu128、CUDA 12.8。两模态各预热一帧，前后同步 CUDA，统计 RGB 输入至检测结束，不含解码、叠图和文件读写。六张实拍共输出 13 个目标，平均 361.29 ms/帧，最大 557.62 ms/帧。

| 实拍 | 输出 | 同类重点框匹配 | 耗时 |
| --- | --- | --- | --- |
| 波士顿港航行船只 | 热源船只，框高 65 px | 1/1 | 126.63 ms |
| 波士顿港近景船体 | 热源船只，框高 461 px | 1/1 | 127.39 ms |
| 加尔东河堰坝施工 | 挖掘机 2 台 | 2/2 | 471.31 ms |
| 加尔东河岸坡作业 | 挖掘机 2 台 | 2/2 | 470.84 ms |
| 朗斯通港采砂船 | 船只 1 艘 | 1/1 | 413.94 ms |
| 梅德韦河码头 | 吊车 1 台、船只 5 艘 | 4/5 | 557.62 ms |

同类框 IoU ≥ 0.5 一对一匹配，命中 11/12，码头密集船群中有一艘漏检。人工框只用于事后计分，非穷举标注。样本用于调参，两张堰坝图来自同次航拍，不能推算独立测试精度。推土机、工程车尚缺独立正例。可见光中 14 px 的小船保留为未达标线索。

另对首张热像做 25 种等比缩小试验，未计入六张实拍统计。输入 189 × 151 px 时检出 42 × 20 px 船体，达到高度下限。25 种尺寸中有 8 种产生目标，部分相邻尺寸漏检。详见报告的 `thermal_resize_sweep`。20 px 是输出框高的下限，临界尺寸下能否检出还取决于对比度、分辨率和姿态。

## 判定与核查单

- [Grounding DINO Tiny](https://huggingface.co/IDEA-Research/grounding-dino-tiny) 根据开放词表定位。置信度是检测短语内最高 token 响应。坐标为校正方向后的输入像素，框依次记录左上角 x、y、宽、高。两个尺度的高度判定均使用输入图坐标。
- 红外仅适用于白热灰度或亮度随热度升高的伪彩。以局部背景差、分位阈值、闭运算和连通域提取高亮区，与船体候选相交。过滤高度小于 20 px 的框。检测分数至少 0.18，低于 0.32 时要求 [CLIP ViT-B/32](https://huggingface.co/openai/clip-vit-base-patch32) 船只提示相对分数至少 0.90，其余至少 0.50。峰值为框内显著像素最大灰度，无法换算温度或确认主机位置。
- 可见光采用多组机械和船只词表，再用 CLIP 排除易混淆类别、去重。[SegFormer-B0](https://huggingface.co/nvidia/segformer-b0-finetuned-ade-512-512) 分割江河湖海，框外扩后水域占比达到 2% 时标记邻水。未检出邻水的机械仍交由人工核实。
- 核查单一航点一份，包含模态、模拟坐标、全部目标、分数、达标情况与复核建议。未连接派单系统。航点不对应实际拍摄地。MassMIND 热像为水面视角，限非商业使用。采砂船身份来自可见光原作说明，未取得无人机夜间非法采砂案件或岸线违建真值，禁止以模型分数认定违法。
