## Why

当前提问体验仍然更像“从某个 section 里临时开一个单线程”，而不是一个可长期使用的课程对话工作区。真实学习里，用户会围绕同一门课程不断开启多个独立疑点，每个线程都应该可回看、可切换、可继续追问，而不是被 section 绑定成一个唯一会话。

因此需要把提问能力升级为“课程级会话工作区”：同一课程/材料版本下可以并存多个 conversation，左侧栏集中展示历史会话，右侧继续当前线程；section、引用和选区仍然是发起会话时的上下文锚点，但不再决定会话唯一性。

## What Changes

- 新增课程级会话索引能力：同一 `material_key + material_fingerprint` 下可保存、读取和列出多个独立 conversation。
- 新增左侧历史会话栏：当前课程下的所有会话都能在浮窗左侧看到，并可切换到任一历史线程。
- 新增“新会话”入口：用户可以从 section、cite/fragment 或选区发起一个全新的独立会话，而不是自动复用既有线程。
- **BREAKING** 提问不再默认按 section 自动复用既有会话；若前端要继续某条线程，必须显式携带 `conversation_id`。
- 浮窗从一次性提问面板演进为持久在线工作区，背景点击不应直接关闭，只有显式关闭、Esc 或切换课程时才收起。
- 保持现有锚点语义：每次提问仍保存自己的 anchor、选中文本和冻结上下文，便于历史回读与证据追溯。
- 新增课程级会话列表与详情读取接口，供前端侧栏、历史回读和线程切换使用。

## Capabilities

### New Capabilities
- `course-question-conversations`: 定义课程/材料版本下多会话的创建、列出、详情读取、追加消息与持久化语义。
- `course-question-workspace`: 定义浮窗左侧历史会话栏、当前线程视图、新会话创建、线程切换与持久在线交互。

### Modified Capabilities
- 无

## Impact

- 后端 `src/study_content_opt/system_b/` 需要调整会话边界、存储索引、历史查询和追加语义。
- 后端 `src/study_content_opt/webapp/main.py` 需要新增课程级会话列表接口，并保留会话详情读取能力。
- 前端 `frontend/render-basic/src/App.vue`、`api.ts`、`types.ts` 和样式/测试需要从单会话浮窗演进为课程工作区。
- 本地 JSONL 会话存储需要支持按课程版本列出所有会话，并继续兼容既有历史数据。
- 测试需要覆盖多会话创建、切换、刷新恢复、课程版本隔离、背景点击不关闭与继续追问。
