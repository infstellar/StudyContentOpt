## Why

当前 System A 已经先生成 `PeriodSectionPlan`，再让多种教学策略围绕 section 填充正文；但系统仍缺少“老师到底强调了什么、哪些内容只是顺手一提”的结构化判断。真实产物中已经出现弱证据 section 被 worked example、反问、多角度分析等策略共同放大成长篇正文，而老师反复强调的内容又可能没有获得足够篇幅的问题。

本变更在 section plan 之后新增 LLM 主导的 section emphasis budget review，把老师侧重点、证据强度和展开预算变成策略执行前的显式契约，避免低信息或弱证据内容被多策略扩写，同时让高价值主线内容获得更合适的策略和篇幅。

## What Changes

- 在 `build_period_section_plan` 之后新增 `review_period_section_emphasis` 节点，为每个 planned section 生成结构化审校结果。
- 新增 `SectionEmphasisReview` / `PeriodSectionEmphasisPlan` 数据模型，记录：
  - `emphasis_level`: `high`、`normal`、`low`、`administrative`
  - `evidence_strength`: `strong`、`medium`、`weak`
  - `expansion_budget`: `full`、`normal`、`concise`、`one_paragraph`、`skip`
  - `allowed_strategy_names` / `disallowed_strategy_names`
  - `rationale`
- 审校以 LLM review 为主：输入当前 period、chunk 摘要、planned sections、section 来源、课堂低信息信号和必要的全局课程/老师侧重点摘要，让模型判断每个 section 的主线价值和展开预算。
- 确定性规则只作为少量兜底：例如没有合法来源、明确行政/闲聊/等待、section plan validation 已标记低信息等情况可保守降级，但不得替代 LLM 的主判断。
- 策略执行上下文透传 section emphasis review，使各 single-period 策略只能为允许的 section 产出 contribution，并按 expansion budget 控制篇幅。
- 在 contribution 进入 composer 前增加代码层过滤：策略不被允许、预算为 `skip` 或 `one_paragraph` 时的越界 contribution 必须被丢弃、降级或记录 warning，避免 composer 被迫保留低价值内容。
- 保持最终 viewer 主阅读流兼容；新审校结果作为诊断和后续调试字段落盘，不要求前端第一版展示。
- 新增 LLM operation_name `period_section_emphasis_review`，并在路由配置中登记；默认使用高质量文本模型。
- 增加以 `courses/64598` 暴露问题为代表的回归测试，覆盖“弱证据课堂练习/等待不得被多策略扩写”和“高价值推导/例题 section 可保留多策略展开”。

## Capabilities

### New Capabilities

- `section-emphasis-budget-review`: 定义 section plan 之后的 LLM 主导审校层，约束每个 section 的强调等级、证据强度、展开预算、允许策略和越界 contribution 处理。

### Modified Capabilities

- `llm-route-chain-configuration`: 新增 `period_section_emphasis_review` operation 路由配置。

## Impact

- 影响 System A assembly 阶段：
  - `src/study_content_opt/system_a/graphs/assembly/models.py`
  - `src/study_content_opt/system_a/graphs/assembly/schemas.py`
  - `src/study_content_opt/system_a/graphs/assembly/prompts.py`
  - `src/study_content_opt/system_a/graphs/assembly/nodes.py`
  - `src/study_content_opt/system_a/graphs/assembly/builder.py`
  - `src/study_content_opt/system_a/graphs/assembly/context_builders.py`
  - `src/study_content_opt/system_a/graphs/assembly/strategies/*`
- 影响 LLM 路由配置：
  - `config/llm_route_chains.yaml`
  - `config/llm_route_chains.example.yaml`
- 影响最终产物：
  - `learning_material.json` 新增 section emphasis review 诊断字段。
  - 现有 `sections[]`、`period_section_plans[]`、`section_contributions[]` 保持兼容。
- 影响测试：
  - assembly 节点、prompt、策略过滤、学习材料落盘和配置路由相关单元测试。
- 不新增前端展示要求，不改变现有 viewer API 的主阅读流语义。
