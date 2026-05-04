## Context

当前系统已经具备两类可用于复现的材料：一类是 `learning_material.json`，其中保存了 `content_core`、`fragments`、`sections`、`strategy_plan` 等业务对象；另一类是 provider 层写入的 `.cache/llm_debug/<operation_name>/*.json`，其中记录了真实模型调用的 `invoke_input`、`cache_input_payload`、路由、原始响应与最终结果。

开发者现在想比较不同模型在同一段“润色融合”或策略生成输入上的能力差异。这个需求不属于 viewer，也不应进入 System A 主图。它更像一个研发侧实验台：先从 artifact 的业务语义中选择目标，再尽量找到当时真实 trace，用同一输入投给多个模型并保存对比结果。

## Goals / Non-Goals

**Goals:**
- 提供 CLI 优先的 LLM 对比调试工具。
- 让开发者从 artifact 中按业务对象选择复现目标，而不是手动查 trace 文件。
- 对选中的 artifact 目标继续查询匹配 trace，优先用 trace 中的原始输入做精确复现。
- 支持缺少 trace 时从 artifact 重建 `within_period_composition` 输入，并明确标注降级来源。
- 支持一次运行多个 provider/model 候选，独立记录每个候选的结构化输出、错误和耗时。
- 对比结果落盘到独立目录，便于复盘和分享。
- 首版覆盖 `within_period_composition`，为后续策略执行复现保留扩展点。

**Non-Goals:**
- 不接入 viewer UI 或 webapp API。
- 不修改 `learning_material.json`、历史 trace、LLM cache bucket 或主流程状态。
- 不重新运行 System A 全图，也不重新生成整门课程。
- 不在首版实现自动质量评分或 LLM-as-judge。
- 不要求历史 trace 迁移；工具只兼容已有字段并为未来新增索引字段预留空间。
- 不在首版覆盖视觉输入或带图策略复现。

## Decisions

### 决策一：采用 CLI 优先，而不是先做 Web UI

首版以 `study-content-opt compare-llm` CLI 提供能力。CLI 能直接面向开发者，复用本地 `.env`、artifact 路径和 cache 目录，避免引入页面状态、后端权限或长任务交互问题。

备选方案：
- 在 viewer 中增加对比面板。优点是可视化强；缺点是会把调试能力混入用户侧产品，还需要处理凭证、权限和长耗时请求。
- 做独立 Web 调试台。优点是体验完整；缺点是首版成本高，且核心复现能力尚未稳定。

### 决策二：Artifact 作为选段入口，trace 作为精确复现来源

工具的主要入口是 artifact。开发者用 `learning_material.json` 中的 `period_id`、`section_id`、`cite_id` 或 `strategy_name` 选择目标，工具再根据 operation 与目标元数据查询 `.cache/llm_debug/<operation_name>/`。匹配到 trace 时，复现输入必须优先来自 trace；只有没有 trace 或用户显式要求重建时，才从 artifact 重新构造 prompt。

备选方案：
- 只接受 trace 路径。优点是实现简单、复现精确；缺点是开发者很难从业务段落反查 trace。
- 只从 artifact 重建 prompt。优点是不用依赖 cache；缺点是无法保证等同于当时真实调用，尤其 prompt 代码变化后会产生偏差。

### 决策三：复现来源必须显式分级

每次运行必须记录 `reproduction_source`，首版支持三类：
- `exact_trace`：使用 trace 的 `metadata.invoke_input`。
- `trace_prompt`：使用 trace 的 `metadata.cache_input_payload.prompt`。
- `artifact_reconstructed`：使用 artifact 中的业务对象按当前代码重建 prompt。

报告必须展示来源等级，让开发者知道本次对比是精确复现，还是当前代码下的近似重建。

备选方案：
- 不暴露来源等级。优点是界面更简单；缺点是容易误把重建输入当作历史精确输入，影响模型判断。

### 决策四：首版先覆盖 `within_period_composition`

`within_period_composition` 是当前“润色融合”比较的核心场景，并且 artifact 中已有 `fragments` 与 `sections`，trace 中也已有 `period_id` 和完整 prompt。首版围绕这个 operation 建立端到端能力。

备选方案：
- 一开始支持所有 strategy execution operation。优点是覆盖面大；缺点是不同策略 schema、输入上下文和 baseline 对齐规则差异较多，容易拖慢首版。
- 只做通用 trace 重放。优点是抽象统一；缺点是无法从 artifact 友好选段，也无法给出业务 baseline。

### 决策五：模型候选通过临时路由覆盖执行，不修改全局配置文件

CLI 参数接收候选模型，例如 `openai:gpt-4.1`、`google_genai:gemini-3.1-pro`，运行时构造临时 `AppSettings` 或临时 operation route override。工具不得写入 `.env`，也不得影响其他 operation 的模型选择。

备选方案：
- 要求开发者手工修改 `.env` 后多次运行。优点是实现少；缺点是容易出错，无法保证一次对比中输入和配置一致。
- 新增永久配置项管理实验模型池。优点是可复用；缺点是首版需要更多配置设计，CLI 临时参数已经足够。

### 决策六：结果写入独立 compare run 目录

每次 `run` 创建 `artifacts/llm_compare_runs/<run_id>/`，保存请求、复现输入、匹配 trace 摘要、baseline、候选结果和报告。目录结构应便于后续人工 diff 或脚本读取。

推荐结构：

```text
artifacts/llm_compare_runs/<run_id>/
  compare_request.json
  reproduction_input.json
  trace_match.json
  baseline_output.json
  candidates/
    <candidate_id>/
      result.json
      error.json
      trace.json
  report.md
```

备选方案：
- 只打印到 stdout。优点是轻量；缺点是长文本和多模型输出难以复盘。
- 写回原 artifact。优点是集中；缺点是污染 canonical artifact，不符合调试隔离原则。

### 决策七：trace 匹配先基于现有字段，未来逐步补索引元数据

首版查找 trace 时，使用 operation 目录、`metadata.cache_input_payload.period_id`、`metadata.cache_input_payload.prompt`、`metadata.invoke_input`、事件中的 provider/model 等现有字段。未来如果要更好支持策略级复现，可以在新 trace 的 `cache_input_payload` 中稳定补充 `material_id`、`artifact_path`、`strategy_name`、`target_kind` 等索引字段。

备选方案：
- 首版先迁移所有历史 trace。优点是索引统一；缺点是没有必要，且历史 trace 可能来自不同代码版本。

## Risks / Trade-offs

- [trace 匹配到多条候选] → 默认选择最新 trace，并支持 `--trace-path` 或 `--trace-id` 显式指定。
- [找不到 trace 时复现不够精确] → 降级为 `artifact_reconstructed` 并在报告中显著标记。
- [prompt 代码变化导致重建输入与历史不一致] → 只有 `exact_trace` / `trace_prompt` 才被标记为 trace 级复现。
- [候选模型响应写入现有 LLM cache 影响后续运行] → 工具运行时默认禁用结构化 LLM cache 写入，或使用独立 compare trace 目录保存调试记录。
- [不同模型 structured output 兼容性不同] → 复用现有 schema 与结构化调用恢复逻辑，并把失败作为候选结果保存。
- [输出体积较大] → 报告保留摘要和文件路径，完整 prompt/响应写入 JSON 文件。

## Migration Plan

1. 新增开发调试模块和 CLI 子命令。
2. 实现 artifact 读取与可复现目标列举。
3. 实现 trace 搜索、匹配与复现输入解析。
4. 实现 `within_period_composition` 的 artifact 重建降级路径。
5. 接入多候选模型运行和独立结果落盘。
6. 补充 CLI 与核心服务测试。

回滚时删除 CLI 入口和新增 devtools 模块即可；已有主流程 artifact、cache 和 viewer 不需要迁移。

## Open Questions

- 后续策略级复现是否优先支持 FAQ、quiz，还是按所有 `strategy_execution_text_*` 统一抽象，可在首版 `within_period_composition` 稳定后再决定。
- compare run 是否需要长期保留清理策略，首版可先交给开发者手动管理。
