# 水利厅智能监测算法 Demo 集合

本项目面向水利厅业务演示场景，基于开源预训练模型复现各类智慧水利视觉与监测算法 Demo。

[静态演示门户](docs/index.html) · [河道浑浊度交互页](docs/01_river_turbidity_monitoring/index.html) · [实拍验证与构建说明](01_river_turbidity_monitoring/README.md)

下载后可直接用浏览器打开 `docs/index.html`。部署 GitHub Pages 时以仓库根目录下的 `docs/` 为站点目录，保留其中的 `.nojekyll`。所有运行资源均随站点提供。

## 目录规范

每个算法 Demo 独立存放于一个编号目录中，包含独立的依赖配置、模型推理代码、可视化演示界面、测试样本与自动化验收测试：

```text
.
├── README.md
├── docs/                            # GitHub Pages 门户与各算法静态演示
└── 01_river_turbidity_monitoring/   # 河道浑浊度分级监测 Demo
```

## 协作准则

1. **规划与规格定义**：明确算法选型、分级标准、工程结构与验收指标（见各目录 `SPEC.md`）。
2. **Codex 执行开发**：按照 `SPEC.md` 完成环境搭建、模型集成、可视化界面与测试开发。
3. **代码审查与验收**：逐项核查模型真实性、推理准确率、异常边界、交互体验与启动稳定性。
