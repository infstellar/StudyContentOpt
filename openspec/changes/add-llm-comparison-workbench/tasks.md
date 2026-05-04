## 1. CLI 与模块骨架

- [ ] 1.1 新增开发调试模块结构，用于承载 artifact 读取、trace 查询、复现输入构造和结果落盘逻辑。
- [ ] 1.2 在 `study-content-opt` CLI 中新增 `compare-llm` 命令组。
- [ ] 1.3 为 `compare-llm list` 和 `compare-llm run` 定义参数解析、错误码和帮助文案。

## 2. Artifact 目标发现

- [ ] 2.1 实现 `learning_material.json` 读取与 `LearningMaterial` 校验。
- [ ] 2.2 实现 `within_period_composition` 可复现 period 目标枚举，输出 fragment 数、section 数和基础身份字段。
- [ ] 2.3 为 artifact 不存在、JSON 无效、目标不存在等失败场景补充测试。

## 3. Trace 匹配与复现输入

- [ ] 3.1 实现按 operation 目录扫描 `.cache/llm_debug/<operation_name>/` 的 trace 索引逻辑。
- [ ] 3.2 实现 `within_period_composition` 按 `period_id` 匹配 trace，并处理多条匹配时默认选择最新 trace。
- [ ] 3.3 支持通过显式 trace 路径或 trace 标识覆盖默认 trace 选择。
- [ ] 3.4 实现 `exact_trace`、`trace_prompt`、`artifact_reconstructed` 三类复现来源解析和记录。
- [ ] 3.5 实现缺 trace 时基于 artifact fragments 重建 `within_period_composition` prompt 的降级路径。

## 4. 多模型执行

- [ ] 4.1 设计并实现 CLI 候选模型参数解析，例如 `provider:model` 形式。
- [ ] 4.2 实现仅在本次进程内生效的临时 operation 路由覆盖，不写入 `.env`。
- [ ] 4.3 复用现有 `LLMComposedSectionResponse` schema 和结构化调用封装执行候选模型。
- [ ] 4.4 确保单个候选失败时保存失败记录，且不丢弃其他候选结果。
- [ ] 4.5 默认避免污染主流程结构化 LLM cache，或将 compare 调试 trace 写入独立输出目录。

## 5. Compare run 落盘与报告

- [ ] 5.1 实现 `artifacts/llm_compare_runs/<run_id>/` 目录创建和运行元数据写入。
- [ ] 5.2 写入 `compare_request.json`、`reproduction_input.json`、`trace_match.json`、`baseline_output.json` 和候选结果文件。
- [ ] 5.3 生成 `report.md`，包含目标身份、复现来源、baseline 摘要、候选模型输出摘要和失败摘要。
- [ ] 5.4 确保对比运行不修改输入 artifact、历史 trace、viewer 数据或 System A 主图状态。

## 6. 验证

- [ ] 6.1 为核心服务补充单元测试，覆盖 artifact 选段、trace 精确复现、trace prompt 降级和 artifact 重建降级。
- [ ] 6.2 为 CLI list/run 补充测试，覆盖成功输出、错误码和输出目录结构。
- [ ] 6.3 运行 `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 uv run pytest`。
- [ ] 6.4 运行 `uv run ruff check .`。
