# 水利厅智能监测算法 Demo 集合

本项目面向水利厅业务演示场景，基于开源预训练模型与真实公开影像/视频样本，复现各类智慧水利视觉与监测算法 Demo，并提供可直接远程访问的 GitHub Pages 静态交互演示站。

[八算法总门户](docs/index.html) · [GitHub Pages 部署地址](https://xufengnian-bei.github.io/water-conservancy-ai-demos/)

| 编号 | 业务领域 | 交互工作台 | 独立项目 |
| --- | --- | --- | --- |
| ALG-01 | 水环境监测 | [河道浑浊度分级监测](docs/01_river_turbidity_monitoring/index.html) | [源码与说明](01_river_turbidity_monitoring/) |
| ALG-02 | 防汛与气象 | [周边降雨量级识别](docs/02_rainfall_intensity_recognition/index.html) | [源码与说明](02_rainfall_intensity_recognition/) |
| ALG-03 | 防汛与气象 | [易淹区水情态势监测](docs/03_flood_prone_area_monitoring/index.html) | [源码与说明](03_flood_prone_area_monitoring/) |
| ALG-04 | 工程运维与空地巡检 | [画面遮挡与异常诊断](docs/04_camera_occlusion_diagnostics/index.html) | [源码与说明](04_camera_occlusion_diagnostics/) |
| ALG-05 | 防汛与气象 | [水尺水位 AI 识别与校核](docs/05_water_gauge_level_verification/index.html) | [源码与说明](05_water_gauge_level_verification/) |
| ALG-06 | 防汛与气象 | [水库泄洪与溢洪识别](docs/06_reservoir_spillway_detection/index.html) | [源码与说明](06_reservoir_spillway_detection/) |
| ALG-07 | 水环境监测 | [水面漂浮物识别](docs/07_water_surface_floating_debris/index.html) | [源码与说明](07_water_surface_floating_debris/) |
| ALG-08 | 工程运维与空地巡检 | [无人机空地协同识别](docs/08_uav_air_ground_inspection/index.html) | [源码与说明](08_uav_air_ground_inspection/) |

各编号目录独立维护环境、源码、实拍授权、验证脚本与测试。静态站点位于 `docs/`，首页由 `site/portal.html` 嵌入 `site/logo.svg` 生成，共用样式源文件为 `site/site.css`。在仓库根目录运行 `python -m http.server 8000 --directory docs` 后可访问 [本地门户](http://localhost:8000/)。

ALG-08 的 MassMIND 热像仅限非商业使用，详见[样本清单及许可](08_uav_air_ground_inspection/samples/real/SOURCES.md)。影像识别结果仅供人工复核。

## 协作准则

1. **规划与规格定义**：明确算法选型、分级标准、工程结构与验收指标（见各目录 `SPEC.md`）。
2. **Codex 执行开发**：严格遵循 `AGENTS.md`、`.agents/skills/water-conservancy-ui/SKILL.md` 及各目录 `SPEC.md` 完成开发与测试。
3. **代码审查与独立验收**：逐项核查真实模型推理、真实样本实测效果、前端工程化视觉规范与全量自动化测试，确认无误后推送发布。
