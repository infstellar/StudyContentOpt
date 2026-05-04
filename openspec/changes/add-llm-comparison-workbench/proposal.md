## Why

当前项目已经记录了大量 LLM 调用 trace，也会落盘 `learning_material.json` 等 artifact，但开发者想比较 GPT、Gemini 等模型在同一段“润色融合”或策略生成任务上的表现时，仍需要手工查找片段、拼 prompt、改 `.env` 并重新运行。我们需要一个不进入主流程的 CLI 调试工具，让开发者从 artifact 中选中业务对象，再尽量追溯到当时的 trace，用同一输入复现实验并对比多个模型输出。

## What Changes

- 新增 CLI 优先的 LLM 对比调试工具，用于列出 artifact 中可复现的 period、section、fragment 或策略输出目标。
- 工具通过 artifact 解决“选中哪一段”的问题，并继续查询 `.cache/llm_debug/<operation_name>/` 中匹配的历史 trace。
- 复现时优先使用 trace 中的原始 `invoke_input`；找不到 trace 时，允许从 artifact 按当前代码重建输入，并明确标记复现来源等级。
- 支持对同一复现输入临时使用多个 provider/model 路由执行同一 operation，生成候选结果。
- 对比运行结果独立写入 `artifacts/llm_compare_runs/`，不修改 `learning_material.json`、LLM cache 或 System A 主图状态。
- 首版聚焦 `within_period_composition`；后续可扩展到策略执行 operation。
- 输出机器可读 JSON 和 Markdown 报告，包含 baseline、候选模型输出、trace 匹配信息、复现来源等级、耗时与错误信息。

## Capabilities

### New Capabilities

- `llm-comparison-workbench`: 定义开发调试用 LLM 对比 CLI 的 artifact 选段、trace 定位、复现执行、结果落盘与主流程隔离契约。

### Modified Capabilities

- 无

## Impact

- 受影响代码：
  - `src/study_content_opt/cli.py`
  - 新增或扩展开发调试模块，例如 `src/study_content_opt/devtools/*`
  - `src/study_content_opt/providers/*` 中可复用的模型路由与结构化调用能力
  - `src/study_content_opt/system_a/graphs/assembly/*` 中现有 prompt/schema/model 复用点
  - 相关后端单元测试与 CLI 测试
- 受影响命令：
  - 新增 `study-content-opt compare-llm list`
  - 新增 `study-content-opt compare-llm run`
- 受影响数据：
  - 读取已有 `learning_material.json` 和 `.cache/llm_debug/**` trace。
  - 新增 `artifacts/llm_compare_runs/<run_id>/` 对比结果目录。
  - 不修改现有学习材料产物、LLM cache bucket 或主流程输出。
- 受影响系统：
  - 仅影响开发调试工具链。
  - 不影响 viewer、webapp API、System A 主图或用户侧生成流程。
