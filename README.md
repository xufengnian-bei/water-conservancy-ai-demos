# 水利厅智能监测算法 Demo 集合

本项目面向水利厅业务演示场景，基于开源预训练模型与真实公开影像/视频样本，复现各类智慧水利视觉与监测算法 Demo，并提供可直接远程访问的 GitHub Pages 静态交互演示站。

- **在线演示门户（GitHub Pages）**：https://xufengnian-bei.github.io/water-conservancy-ai-demos/
  - [ALG-01 河道浑浊度分级监测](https://xufengnian-bei.github.io/water-conservancy-ai-demos/01_river_turbidity_monitoring/)
  - [ALG-02 周边降雨量级识别](https://xufengnian-bei.github.io/water-conservancy-ai-demos/02_rainfall_intensity_recognition/)
  - [ALG-03 易淹区水情态势监测](docs/03_flood_prone_area_monitoring/index.html)

## 目录结构

每个算法 Demo 独立存放在编号目录中，各自维护依赖环境、推理源码、真实样本验证脚本与自动化测试：

```text
.
├── AGENTS.md                           # 协作与前端设计规范约束
├── .agents/skills/water-conservancy-ui/ # 水利工程监测前端设计 Skill
├── docs/                               # GitHub Pages 多算法演示门户与静态工作台
├── 01_river_turbidity_monitoring/      # ALG-01 河道浑浊度分级监测
├── 02_rainfall_intensity_recognition/  # ALG-02 周边降雨量级识别
└── 03_flood_prone_area_monitoring/     # ALG-03 易淹区水情态势监测
```

## 协作准则

1. **规划与规格定义**：明确算法选型、分级标准、工程结构与验收指标（见各目录 `SPEC.md`）。
2. **Codex 执行开发**：严格遵循 `AGENTS.md`、`.agents/skills/water-conservancy-ui/SKILL.md` 及各目录 `SPEC.md` 完成开发与测试。
3. **代码审查与独立验收**：逐项核查真实模型推理、真实样本实测效果、前端工程化视觉规范与全量自动化测试，确认无误后推送发布。
