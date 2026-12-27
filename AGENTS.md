# 项目开发准则 (AGENTS.md)

1. 每个水利厅算法 Demo 独立存放在编号目录中（如 `01_river_turbidity_monitoring/`、`02_rainfall_intensity_recognition/`），独立管理依赖与自动化测试。
2. 严禁硬编码假结果或 mock 推理；所有算法均需基于真实开源预训练模型与真实公开样本验证。
3. 编写或修改任何前端页面（根目录 `docs/` 门户首页、各算法静态演示页及 Gradio 样式）时，**必须严格遵循** `.agents/skills/water-conservancy-ui/SKILL.md` 中的水利工程监测前端设计规范，消除 AI 模板感。
