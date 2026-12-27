# ALG-03 易淹区水情态势监测

在[算法门户](../docs/index.html)打开[静态工作台](../docs/03_flood_prone_area_monitoring/index.html)即可离线回看。主片共 28 秒，采样间隔为 0.25 秒。切换到「积水分割掩膜」后点击「定位面积峰值」，或在「险情事件台账」中点击日志跳回对应窗口。真实片段、署名及协议见[来源清单](samples/real/SOURCES.md)。

## 本地运行

需要 Python 3.12 和 uv。下载和合成视频需要系统 FFmpeg，启用 libx264 编码。Linux x86_64 锁定 PyTorch 2.9.1 CUDA 12.8，支持 RTX 5090。默认自动检测 CUDA，缺少可用 GPU 时回退 CPU。多卡环境可用 `CUDA_VISIBLE_DEVICES=1` 指定第二张卡。

```sh
cd 03_flood_prone_area_monitoring
uv sync --frozen
uv run python app.py
uv run pytest -q
```

Gradio 使用本机模型分析内置或上传的视频。模型版本见 [config.py](src/config.py)。优先读取 Hugging Face 本机缓存，缺少权重时按固定提交下载。缓存齐备时可以设置 `HF_HUB_OFFLINE=1`。静态页只回放已经计算的结果。浏览器上传照片只做 Canvas 低纹理、颜色和亮度筛选，照片保留在本机，不出具告警。

## 重建样本与报告

```sh
uv run python scripts/download_real_videos.py
uv run python scripts/prepare_demo_video.py
uv run python scripts/validate_real_videos.py --device cuda
uv run python scripts/build_static_demo.py
```

- 原始文件按 [sources.json](samples/real/sources.json) 的 SHA-1 校验。可将 `--cache 目录` 传给下载脚本复用原文件。四个节选各 4 秒，768 × 432、24 fps、H.264。综合片按正常、浅水、漫水、淹没、漫水、浅水、正常顺序交叉淡化，时钟为模拟点位时间。
- 验证脚本生成[实测报告](samples/real/validation_report.json)，包含摘要、模型版本、硬件、处理耗时、视频 SHA-256、逐窗读数、事件及联动记录。仅用 CPU 可改为 `--device cpu`。
- 构建脚本重跑模型并同步更新实测报告、透明 WebP 图层、[JSON](../docs/03_flood_prone_area_monitoring/report.json)、[CSV](../docs/03_flood_prone_area_monitoring/report.csv) 和门户。构建时的处理耗时包含视频解码与图层写盘，模型加载时间另计。工作台按 15 MB、整站按 45 MB 核验。
- 前端源文件位于 `web/` 和根目录 `site/`。修改后重建即可。可直接打开 `docs/index.html`，也可在仓库根目录运行 `python -m http.server 8000 --bind 127.0.0.1`，访问 `http://127.0.0.1:8000/docs/`。

## 估算口径

1. SegFormer B0 在原色、灰度两种视图上分别求水体和地面类别概率和，逐像素取两视图最大值。屏蔽顶部 25%，将底部 45% 和顶部以下的地面、水体合并为关注区。高置信水体不足整图 2% 时，仅在下半部、有地面语义且 CLIP 支持的区域补入弱水体候选。用 3 × 3 开运算清理噪点。
2. 低洼区占比 A 为分割像素数除以关注区像素数再乘 100。全图占比分母改为整图像素数。新增掩膜为本窗与前窗水体的集合差，首窗无新增。扩张速率为 A 的相邻差除以间隔秒数，单位为百分点每秒，退水为负。
3. CLIP ViT-B/32 用三组四级提示分别计算概率期望，取均值得到语义分 S。面积得分为 min(4A, A + 6, 100)，以 55% 面积得分和 45% 语义分融合。单窗扩张速率达到 3 %/s 时加 2 分并单独记录快速扩张。截顶 100 分后取最近四窗均值。20、42、68 分分别进入蓝、黄、红级别。
4. 连续两窗有险确认发生，连续两窗正常确认解除，时间记为对应首窗。视频结束仍有险时解除时间留空。峰时取最大淹没占比首次出现的窗口，最高预警按综合指数等级记录。CSV 的 type 字段区分 events、duty_log 和 records。

## 适用边界

分项均值用于演示工况区分，四段样本也用于选择经验阈值，没有独立像素标注或同步水位计数据。分割占比是二维画面估算，视角、相机移动、反光、遮挡、长期水面及关注区变化都会影响结果。综合片跨地点切换，最大跳变发生在切镜处，不能用来推算实际涨水速度。建议和日志为值守演示，未接入外部调度系统。实际水深和处置以水位计与现场核查为准。
