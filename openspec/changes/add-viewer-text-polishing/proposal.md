## Why

当前学习材料的原始正文由生成链路产出并保持可追溯，但部分模型输出仍可能存在表达生硬、阅读体验不佳的问题。用户需要一种与 System A / LangGraph 解耦的 viewer 侧能力，只对实际看到的文字按需润色，同时保留原始产物作为稳定事实来源。

## What Changes

- 新增 viewer 侧文本润色能力：前端在用户请求时向 web 后端发送润色请求，web 后端调用可配置文本模型返回润色结果。
- 润色范围限定为用户可见文字：主阅读区的 section，以及用户点开后查看的 fragment/source 文本。
- 润色结果作为展示层 overlay 存在，不写回 `learning_material.json`，不修改原始 section、fragment、metadata、citation spans 或结构化 payload。
- 前端提供原文 / 润色版切换入口，润色失败时继续展示原文。
- 全局润色阅读模式默认关闭，仅在用户本次页面会话中主动开启后生效。
- 前端在全局润色模式下限制并发并按可见性懒加载，避免滚动时集中触发大量模型请求。
- 过短文本、空文本和不值得润色的提示语不展示润色入口，也不发起润色请求。
- 后端复用现有模型路由与缓存思路，按原文 hash、目标类型、目标 id、模型和 prompt 版本缓存润色结果。
- 后端将润色缓存放在独立子目录，便于与结构化 LLM 调用缓存分开清理和调试。
- 默认不把润色能力接入 System A 生成图，避免增加 LangGraph 复杂度和整课预处理成本。

## Capabilities

### New Capabilities

- `viewer-text-polishing`: 定义 viewer 侧按需文本润色的请求、缓存、展示切换与原始数据不可变契约。

### Modified Capabilities

- 无

## Impact

- 受影响代码：
  - `src/study_content_opt/config.py`
  - `src/study_content_opt/providers/*`
  - `src/study_content_opt/webapp/main.py`
  - `src/study_content_opt/webapp/models.py`
  - `src/study_content_opt/webapp/service.py`
  - `frontend/render-basic/src/api.ts`
  - `frontend/render-basic/src/types.ts`
  - `frontend/render-basic/src/App.vue`
  - 相关后端与前端测试
- 受影响 API：
  - 新增 viewer 文本润色接口，用于 section / fragment 的按需润色。
- 受影响数据：
  - 不修改已有学习材料产物结构。
  - 新增服务端润色缓存记录，缓存 key 绑定原文 hash 和润色配置版本。
- 受影响系统：
  - viewer 前端展示
  - webapp 后端服务
  - provider 路由与 LLM 缓存复用
