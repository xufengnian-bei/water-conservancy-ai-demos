# 02　周边降雨量级识别

[静态工作台](../docs/02_rainfall_intensity_recognition/index.html) · [28 秒演示片](samples/rainfall_duty_demo.mp4) · [原片和许可](samples/real/SOURCES.md) · [逐窗验证报告](samples/real/validation_report.json)

面向固定机位视频的值守辅助演示。四级雨势与预警提示沿用 [SPEC](SPEC.md) 的演示阈值，不能据此发布气象预警。参考雨强没有用现场雨量计标定，水文统计应采用仪器读数。

## 本地复现

在本目录运行。环境需要 Python 3.12、uv，下载和拼接脚本还需要系统 FFmpeg（含 libx264）。仓库已附带五段节选、拼接片和静态页，可跳过前两条素材命令。

```bash
uv sync --locked
uv run --locked python scripts/download_real_videos.py
uv run --locked python scripts/prepare_demo_video.py
CUDA_VISIBLE_DEVICES=1 uv run --locked python scripts/validate_real_videos.py --device cuda
CUDA_VISIBLE_DEVICES=1 uv run --locked python scripts/build_static_demo.py
CUDA_VISIBLE_DEVICES=1 uv run --locked pytest -q
CUDA_VISIBLE_DEVICES=1 uv run --locked python app.py
```

本机验证使用第二张 RTX 5090。单卡环境删去 `CUDA_VISIBLE_DEVICES=1`，无 GPU 时验证命令使用 `--device cpu`，其余入口自动选择。PyTorch 2.9.1 使用 CUDA 12.8 运行时。模型为 `openai/clip-vit-base-patch32`，固定版本 `3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268`。优先读取 Hugging Face 本地快照，缺失时联网下载。缓存齐全可设 `HF_HUB_OFFLINE=1`。下载脚本支持 `--cache 目录`，按 Commons SHA-1 复用核验过的原文件。

构建脚本会重新推理、更新报告并生成站点，根门户模板及公共样式位于 [site](../site/)。可直接双击 [门户](../docs/index.html)。静态页中的叠图和热图以每 0.5 秒一个采样窗的频率更新。浏览器上传只计算单帧局部亮纹和雾化代理，完整多帧分析请用 Gradio。

## 算法与计时口径

1. 解码后在每个时间窗的中心取连续三帧。以前后两帧的均值为背景，去除全局曝光漂移，按邻帧差异削弱移动边缘。在接近垂直的三个方向比较 9 像素线响应与横向响应。密度为通过阈值的像素百分数，强度和时序能量以 8 位灰度级计。暗通道及局部标准差给出无量纲雾化代理。
2. 对密度和能量作对数压缩，按亮度及雾化加权。CLIP 计算三组五档提示词的概率期望。为降低晴天水面反光干扰，设语义分为 S，物理分为 P，融合分为 `0.7 × P × min(1, (S / 65)²) + 0.3 × S`。三窗内按中位数上下各 20 分限幅，再以 1∶2∶1 平滑。算法不读取文件名、来源、预置时间表或场景标签。
3. 18、38、58、78 分分别进入小雨、中雨、大雨、暴雨。按规格分段线性映射，暴雨一档采用 16.01–40 mm/h 的演示范围。连续两窗确认起停并回溯至首窗，单个无雨窗保留事件且不增加雨量，视频截断时不虚构停雨。累计雨量按每窗雨强乘实际窗长除以 3600 积分。时间取自视频帧号与帧率，按固定帧率处理。拼接片的站位与时钟仅作演示。
4. 导出的 JSON 包含运行设备、采样记录、事件及日志。CSV 用 `type` 区分三类记录，时间单位为秒，窗末累计量单位为毫米。

## 验证边界

五段画面经挑选，用于观察分级和调试参数。按独立片段的平均综合分分级。它们不构成独立气象真值测试集，无法由此计算雨强准确率。强反光、快速运镜、车流、动水、雾和屋檐落水都可能改变分数。不同片段拼接会产生转场误差，当前演示中大雨判定较 12 秒剪辑点提前 0.5 秒。样本和派生素材的许可见 [署名清单](samples/real/SOURCES.md)。
