~## Why

当前 viewer 文本润色能力已经可以按需处理 section 和用户点开的 fragment/source，但仍需要用户先显式开启全局模式或逐段点击。为了让阅读体验更像“默认给用户一版更自然的文字”，需要把润色启动改为用户看到内容时自动发生，同时保留原文作为事实来源和可切换展示版本。

## What Changes

- 将 viewer 文本润色从“用户主动开启后懒加载”调整为“能力可用时默认自动懒加载”。
- section 进入视口后自动发起润色请求，成功后默认展示润色版。
- 用户点开 citation source / fragment 详情后自动发起润色请求，成功后默认展示润色版。
- 顶部控制从“开启/关闭润色模式”调整为全局自动润色开关：默认开启自动润色；用户关闭后停止后续自动请求。
- 每个 section 和 citation source / fragment 提供局部显示切换按钮，用于在已有润色结果时切换“原文 / 润色版”。
- 将前端动作语义拆分为“确保目标已润色”和“切换目标展示版本”，避免自动触发重复进入视口时误切换回原文。
- 不恢复逐段“主动触发润色”作为主路径；局部按钮只表达显示选择，不承担启动润色请求的职责。
- 后端润色 API、模型配置、独立缓存和原始材料不可变契约保持不变。
- 用户提问、证据上下文和其他后续分析仍使用原文，不使用润色版。

## Capabilities

### New Capabilities

- `auto-viewer-text-polishing`: 定义 viewer 侧自动润色的启动条件、顶部自动开关、局部显示切换、失败回退和请求去重契约。

### Modified Capabilities

- 无

## Impact

- 受影响代码：
  - `frontend/render-basic/src/App.vue`
  - `frontend/render-basic/src/components/MarkdownContent.vue`
  - `frontend/render-basic/src/App.spec.ts`
- 受影响 API：
  - 不新增后端 API；继续使用现有 `POST /api/text-polish`。
- 受影响数据：
  - 不修改 `learning_material.json`。
  - 继续复用 viewer 文本润色缓存。
- 受影响系统：
  - viewer 前端展示状态
  - viewer 前端自动请求调度
~