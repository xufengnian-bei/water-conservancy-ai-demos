---
name: water-conservancy-ui
description: >-
  Water Conservancy & Hydrological Engineering frontend design system for provincial
  government algorithm demos. Eliminates generic AI/SaaS dashboard clichés and enforces
  restrained, high-precision engineering telemetry aesthetics, multi-algorithm portal
  architecture, and China meteorological/hydrological alert semantics. Use whenever
  designing, building, or refactoring any HTML/CSS/JS portal page, algorithm showcase,
  or Gradio UI in this repository.
---

# 水利工程监测前端设计规范 (Water Conservancy Engineering UI Skill)

本 Skill 用于指导本项目中所有**面向水利厅展示的算法门户与交互式监测 Demo** 的前端设计，核心目标是消除“AI 生成模板感”，呈现**克制、精密、可信的省级水利工程监测业务台风格**。

## 1. 反“AI 模板感”红线（严格禁止）

编写或修改任何界面时，**禁止**出现以下典型的 AI 生成网页套路：
- ❌ **禁止青绿/蓝紫渐变大头图与发光霓虹色**：禁止使用 `#51e2cf` 亮青绿水滴图标、渐变发光按钮、毛玻璃悬浮大卡片（glassmorphism soup）。
- ❌ **禁止营销风 SaaS Hero 排版**：门户首页禁止把单个算法铺满整屏当营销落地页；必须采用结构化的**算法能力目录 / 业务台账网格**。
- ❌ **禁止过度圆角与厚重阴影**：主容器圆角不超过 `6px`（标签/按钮 `4px`），禁止 `box-shadow: 0 20px 50px ...` 类浮夸阴影，改用 `1px solid` 精密分割线建立层次。
- ❌ **禁止装饰性 Emoji 与无意义营销数字**：不使用 🟢🟡🟠🔴 等 Emoji 充当 UI 图标；所有数字必须带有物理量纲（`NTU`、`mm/h`、`%`、`s`）并启用等宽数字 `font-variant-numeric: tabular-nums`。
- ❌ **禁止假数据或伪交互**：静态页中预计算模型结果与浏览器轻量试算必须有清晰的来源标识（如 `RTX 5090 实测预计算` vs `浏览器端轻量估算`）。

## 2. 视觉语言与设计 Token

灵感来源：**瑞士网格排版 + 现代水文遥测终端 / 工程监测工作台**（冷静、准确、信息密度合理、长时间值守不刺眼）。

### 色彩体系（高对比浅色工程底 + 深石板顶栏）
- **顶栏 / 权威锚点**：`--ink-nav: #0F1E2E`（深水墨蓝，纯色无花哨渐变）
- **页面画布底色**：`--bg-canvas: #F3F5F8`（冷灰工程纸面）
- **工作台面板底色**：`--bg-panel: #FFFFFF`
- **细线边框**：`--border-hairline: #D7DFE8`（主分割线）、`--border-subtle: #E8EDF3`（表格行线）
- **文字层级**：
  - 主文字 `--text-primary: #142030`
  - 次文字 `--text-secondary: #4B5B6E`
  - 辅助说明 `--text-muted: #728196`
- **水利主强调色**：`--accent-primary: #155EEF`（沉稳工程蓝，悬停 `#0E4AD0`），浅蓝底 `#EEF4FF`
- **国家气象 / 防汛四级语义色（严格规范）**：
  - 正常 / 无告警：`#15803D`（浅底 `#ECFDF3`，边 `#ABEFC6`）
  - 蓝色预警 / 关注 / 小雨：`#1D4ED8`（浅底 `#EFF6FF`，边 `#BFDBFE`）
  - 黄色预警 / 中大雨：`#B45309`（浅底 `#FFFBEB`，边 `#FDE68A`）
  - 橙色预警 / 重度：`#C2410C`（浅底 `#FFF7ED`，边 `#FDBA74`）
  - 红色告警 / 暴雨：`#B91C1C`（浅底 `#FEF2F2`，边 `#FECACA`）

### 字体与排版
- **中文正文**：`"PingFang SC", "Microsoft YaHei", "Noto Sans SC", system-ui, sans-serif`
- **遥测数值 / 时间戳 / 编号**：`"JetBrains Mono", "SFMono-Regular", Consolas, monospace` + `font-variant-numeric: tabular-nums`
- **字号克制**：
  - 顶栏标题 `16px–18px`（字重 600）
  - 页面主标题 `22px–24px`（字重 600，紧凑行高 `1.3`）
  - 面板小节标题 `13px–14px`（字重 600，配左侧 `2px` 工程蓝竖条或等宽编号 `01` / `02`）
  - 核心实测读数 `32px–36px`（等宽粗体，紧跟小号单位）
  - 正文与表格 `13px–14px`

## 3. 门户首页架构规范（`docs/index.html`）

门户首页是**多算法统一入口**，必须支持从 2 个扩展到 10+ 个水利算法而无需重构布局：
1. **紧凑顶部导航栏（52px）**：左侧系统名称（`水利智能监测算法能力库`）+ 简洁几何标尺/网格 SVG 徽标；右侧显示已上线算法计数与源码仓库链接。
2. **业务领域筛选条**：支持按领域筛选（如 `全部`、`水环境监测`、`防汛与气象`、`河湖岸线`），纯前端即时过滤。
3. **标准算法目录网格（2 列或 3 列等高卡片）**：
   - 每张算法卡片包含：
     - 顶部实景缩略图（16:9，叠加左上角等宽编号如 `ALG-01` 与右上角状态徽章 `已验收上线` / `规划中`）
     - 业务域标签 + 算法名称 + 两行以内精炼业务说明
     - 底部 2–3 项核心实测指标条（等宽数字，如 `6 张实拍 · 5 级分级` / `4 级雨势 · 自动台账`）
     - 清晰的主操作入口（`进入交互工作台 →`）
4. **底部工程声明**：单行细线分隔，注明影像算法估算边界与仪器实测校准原则。

## 4. 算法交互工作台规范（各子目录 `index.html`）

每个算法独立子页面必须保持与门户一致的顶栏，并提供**返回门户首页**面包屑链接：
1. **顶栏面包屑**：`算法能力库 / ALG-XX 算法名称` + 右侧硬件/模型版本微标（如 `SegFormer + CLIP · RTX 5090`）。
2. **主工作区（左右 7:5 或 8:4 非对称精密布局）**：
   - **左侧（视觉监测主视口）**：
     - 顶部紧凑工具条：视图切换（如 `原始画面` / `水体掩膜` / `热力图` 或 `原始视频` / `雨丝提取叠图` / `雨丝密度图`）+ 画面分辨率/时间戳等宽显示。
     - 干净的 16:9 监测画面容器（深色 `#0B1220` 衬底，突出影像主体）。
     - 下方紧凑样本/工况切换条（缩略图或时间轴节点）。
   - **右侧（遥测读数与值守决策面板）**：
     - 首屏核心读数区：当前工况等级、预警徽章、主量化读数（带标准标尺刻度条）。
     - 结构化指标网格（2 列或 3 列细线表格，无多余装饰）。
     - **值守辅助区**（如降雨起止事件台账、一键导出 JSON/CSV 值守报告）。
3. **下方扩展区**：时序趋势图、逐帧/逐次监测台账表（支持点击行联动主视口）、可折叠算法原理与开源数据源协议表。

## 5. 交付自检清单
- [ ] 无霓虹青绿渐变、无厚重阴影、无 Emoji 图标。
- [ ] 门户首页清晰呈现多算法目录架构，后续新增算法只需追加数据项/卡片。
- [ ] 所有数值启用 `tabular-nums` 且带物理单位。
- [ ] 桌面端（1440px / 1280px）与移动端（390px）均无溢出、文字不遮挡。
- [ ] 相对路径可在 GitHub Pages 仓库子路径下正常加载。
