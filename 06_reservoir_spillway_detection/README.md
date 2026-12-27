# ALG-06 水库泄洪与溢洪识别

本目录独立使用 Python 3.12、uv、CUDA 与 PyTorch。模型只读取本机 Hugging Face 缓存。样本与许可见 [SOURCES.md](samples/real/SOURCES.md)。[静态工作台](../docs/06_reservoir_spillway_detection/index.html) 可直接用浏览器打开。

## 运行

在本目录内执行以下命令。完整复现需 NVIDIA GPU、本地模型缓存及 ffmpeg（仅重建样本时使用）。

```sh
uv sync --frozen --python 3.12
# 已包含处理后的实拍样本。如需重下，按原件 SHA-256 校验并重新裁切转码。
uv run python scripts/download_real_spillway.py
uv run python scripts/validate_spillway.py
uv run python scripts/build_static_demo.py
uv run pytest -q tests/test_spillway.py
uv run python app.py
```

Gradio 地址为 <http://127.0.0.1:17806/>。可选公开样本或上传照片、视频，指定档案和水位。视频按每秒一帧处理，最多 30 秒，水位沿用单次输入。识别起点叠加片内偏移作为时间戳。每次任务独立导出 JSON、CSV 及带抓拍的 ZIP。模型初次加载和预热需额外时间。

静态页使用 `web/` 中的 HTML、CSS 和 JS，共用上级 `site.css`。页面按水库切换档案及监测时刻，点击曲线节点或告警记录定位影像。台账跨站显示，按当前告警级别筛选导出。浏览器上传只在本地用 Canvas 进行白沫候选预览，不运行模型或进入台账。

## 识别方法

1. [SegFormer-B0 ADE20K](https://huggingface.co/nvidia/segformer-b0-finetuned-ade-512-512) 对 512 px 输入进行分割，合并 water、river、waterfall 三类语义分数。映射回输入画面后，结合亮度、饱和度、局部方差和形态学处理提取白沫区域。连通域按面积、填充度及宽高均至少 48 px 过滤。
2. [CLIP ViT-B/32](https://huggingface.co/openai/clip-vit-base-patch32) 将 12 条英文提示编码成三组语义中心。静水分数最高、无有效框或框内白沫密度不足 22% 时判正常。其余画面根据强溢洪相对分数、白沫占全画面比例和框并集占比分级，权重分别为 0.65、0.20、0.15。后两项按 25% 和 60% 饱和，组合分达到 0.55 时为红色，否则为橙色。规则仅依赖像素与模型，文件、站点、水位及人工期望值不参与推理。
3. `boxes` 是最终框的原图像素坐标，顺序为左上角 x、y、宽、高。`candidates` 保留判定前的候选框。`foam_ratio` 表示白沫像素占整幅画面的比例，属于纹理特征，不能测量动能、流速或流量。CLIP 相对得分不代表实际洪险概率。
4. 站名对应影像地点。闸孔、机位、阈值、水位、时钟及水位库容曲线均为演示参数。按水位线性插值计算库容（万 m³），超汛限值为当前水位减汛限水位（m）。超出曲线范围时拒绝外推。不同日期、视角的素材按演示时钟编排，不能作为连续现场记录。

## 验收与限制

- [验证报告](samples/real/validation_report.json) 汇总全量帧耗时，并记录 15 个监测点的原始模型分数、候选框和水情联动。[逐帧记录](samples/real/frame_audit.json) 包含每帧来源、从零开始的帧号、期望等级、实测等级、耗时和目标框。耗时是单帧 CUDA 同步墙钟时间，预热一次，包含预处理、两模型前向、后处理和可视化，不含模型加载、解码与写盘。
- 共 4 张照片和 3 段 5 秒实拍视频（24 fps）。[样本清单](samples/real/sources.json) 按正常、受控放水、强溢洪排序。完整视频每帧都验证，联动演示仅在所列监测时间点抓拍，生成 [JSON](samples/real/alerts.json) 和 [CSV](samples/real/alerts.csv)。每项告警含关联抓拍路径。
- 场景标签按画面人工标注。阈值曾依据这批素材中的栏杆反光等情况调整，邻近视频帧高度相关。验收体现样本回归结果，未独立评估跨站泛化、目标框 IoU 或现场调度准确率。静水视角未必可见闸门，强溢洪提示不能确认漫坝。逆光、积雪、浑水、喷雾与小目标仍可能导致误报或漏报。
