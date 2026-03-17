# 系统 A MVP 文档

## 1. MVP 目标

验证"稳定内容内核 → 可插拔教学策略 → 可变呈现形式"三层架构的可行性。

输入：一份课程转录文本（+ 可选 slides）。
输出：一份由多个教学策略协作生成、经过结构性润色的学习材料。

## 2. 当前系统现状

### 2.1 已有流水线

```
segmentation → slide_processing → assembly → END
```

- segmentation：将转录文本切分为 period → chunk，LLM + 启发式回退。
- slide_processing：提取 slide 资产、VLM 理解、对齐到 period/chunk。
- assembly：将 chunk 按 period 分组生成 section，输出 JSON + Markdown。

### 2.2 当前问题

assembly 子图把"教学策略"和"呈现形式"硬编码成一条路径：

- `draft_structured_lecture` 按 period 分组，拼接前 3 个 chunk 摘要生成 section。
- `persist_artifacts` 直接输出固定格式的 JSON + Markdown。
- 没有策略选择、没有多策略组合、没有独立的呈现层。

## 3. 三层架构设计

### 3.1 总体流程

```
原始资料 → 资料规范化（segmentation + slide_processing）→ 稳定内容内核
  → LLM-A 编排（决定 period × 策略分配）
    → 多策略并行执行，产出带标记的内容片段
      → 按 period 归组 + LLM-B 结构性润色
        → 呈现层渲染 → 最终学习材料
```

### 3.2 第一层：稳定内容内核（ContentCore）

回答"教什么"。将 segmentation + slide alignment 的输出打包为零策略决策的稳定表示。

segmentation 和 slide_processing 子图不改动，它们的输出直接构成 ContentCore。

```python
@dataclass
class ContentCore:
    periods: list[Period]
    chunks: list[Chunk]
    slide_units: list[SlideUnit]    # 无 slides 时为空列表
    alignments: list[Alignment]     # 无 slides 时为空列表
```

`build_content_core` 节点从 GraphState 中取出这四个字段，构造 ContentCore 实例写回 state。不包含 `source_coverage`（统计信息按需在渲染层计算）。

### 3.3 第二层：可插拔教学策略

回答"怎么教"。策略是教学技巧/维度，不是完整的教学方法。多个策略各自贡献内容片段，组合成一份学习材料。

#### 策略协议

结构化部分（框架机械路由）：

| 字段 | 值 | 含义 |
|------|------|------|
| `input_scope` | `single_period` | 框架逐 period 调用 |
| | `all_periods` | 框架传入整个 ContentCore |
| `output_placement` | `within_period` | 产出归入对应 period |
| | `before_all` | 放在最前面 |
| | `after_all` | 放在最后面 |

自然语言部分（给 LLM 读的）：

| 字段 | 用途 |
|------|------|
| `description` | 策略做什么。LLM-A 据此判断适用性 |
| `applicability_hint` | 什么内容适合此策略 |
| `integration_hint` | 给 LLM-B 的融合提示 |

#### 策略代码级接口（已确定）

```python
class TeachingStrategy(Protocol):
    name: str
    input_scope: Literal["single_period", "all_periods"]
    output_placement: Literal["within_period", "before_all", "after_all"]
    description: str
    applicability_hint: str
    integration_hint: str

    def run(self, context: StrategyContext) -> list[StrategyFragment]: ...
```

- 返回值统一为 `list[StrategyFragment]`，允许返回空列表（策略判断不适用时）。
- `StrategyContext` 为 `SinglePeriodStrategyContext | AllPeriodsStrategyContext` 的联合类型，由 `input_scope` 决定。
- 策略执行失败处理：LLM 调用失败时按配置的重试次数重试，重试耗尽后直接终止整个生成进程。重试次数在 `config.py` 中定义。

`single_period` 策略输入：

```python
@dataclass
class ChunkBrief:
    chunk_id: str
    chunk_type: ChunkType
    summary: str                  # 来自 Chunk.summary（segmentation 阶段产出）

@dataclass
class ContentBriefs:
    period_summary: str           # MVP 暂用 Period.title；后续将添加独立的 period summary 字段
    chunk_summaries: list[ChunkBrief]  # 该 period 下所有 chunks 的摘要

@dataclass
class SinglePeriodStrategyContext:
    period: Period                # period 元信息（id, title, teaching_goal 等）
    content_briefs: ContentBriefs # period 级摘要 + chunks 摘要
    raw_transcript: str | None = None  # 可选，原始字幕拼接文本
```

`raw_transcript` 规则：

- 内容为该 period 时间范围内的 `SubtitleUnit.text` 按时间顺序拼接，不做摘要或改写。
- 默认不传（`None`）。
- 由执行层配置开关决定是否注入，策略不通过额外参数控制，直接读 `context.raw_transcript`。

`all_periods` 策略输入：

```python
@dataclass
class PeriodBrief:
    period: Period                # period 元信息（id, title, teaching_goal 等）
    content_briefs: ContentBriefs # 该 period 的摘要信息

@dataclass
class AllPeriodsStrategyContext:
    period_briefs: list[PeriodBrief]  # 所有 period 的元信息 + 摘要
```

- 与 `single_period` 共用同一套 `ContentBriefs` 抽象，范围从单个 period 扩展到全部。
- 策略可通过 `period_briefs` 访问每个 period 的标题、教学目标及 chunk 摘要。

#### 编排与组合

- LLM-A（编排器）：读取 ContentCore 和策略描述，决定每个 period 用哪些策略。智能裁剪，不考虑用户画像（未来通过提示词引入）。输出格式为 `dict[period_id, list[strategy_name]]`，暂不支持附加指令。
- 策略并行执行：各策略产出带结构标记的 StrategyFragment。
- LLM-B（润色器）：逐 period 调用，对该 period 内的 `within_period` fragments 做结构性整合——排序、过渡句、去重。不改写实质内容。输出为结构化的 ComposedSection 列表。
- `before_all` / `after_all` fragments 不经过 LLM-B 处理，由 `compose_fragments` 节点机械转换为 `ComposedSection`（字段直接映射，`fused=false`，`order` 按策略注册顺序赋值）。渲染层统一消费 `ComposedSection`，不需要兼容 `StrategyFragment`。

#### MVP 数据契约（策略层）

`StrategyFragment`（策略执行层输出）：

| 字段 | 类型 | 说明 |
|------|------|------|
| `strategy_name` | `str` | 产出该片段的策略名（枚举策略名） |
| `period_id` | `str \| None` | 所属 period；跨 period 前置/后置片段可为 `None` |
| `content_type` | `str` | 内容形态标签，由 LLM 生成（可变文本） |
| `source_tag` | `str \| None` | 固定来源标签（受控词表，供渲染依赖） |
| `content` | `str` | 片段正文（Markdown） |

`ComposedSection`（LLM-B 输出）：

| 字段 | 类型 | 说明 |
|------|------|------|
| `section_id` | `str` | 段落唯一 ID（追踪/调试） |
| `placement` | `before_all \| within_period \| after_all` | 段落插槽位置 |
| `period_id` | `str \| None` | `within_period` 时必填，否则为 `None` |
| `order` | `int` | 同一插槽内排序 |
| `content` | `str` | 润色后的最终文本 |
| `fused` | `bool` | 是否为多策略融合段落 |
| `source_strategy` | `str \| None` | 单一来源段落保留；融合段落为 `None` |
| `source_tag` | `str \| None` | 单一来源段落保留；融合段落为 `None` |
| `content_type` | `str \| None` | 单一来源段落保留；融合段落可为空 |

约束：

1. `placement == within_period` 时，`period_id` 必填。
2. `fused == true` 时，`source_strategy/source_tag/content_type` 可为空。
3. `fused == false` 时，至少保留 `source_strategy + content_type`。
4. LLM-B 仅做结构性整合，不引入新知识点。

### 3.4 第三层：可变呈现形式

回答"怎么呈现"。纯格式转换，不做内容决策。
MVP阶段只生产一个最简markdown文档。

## 4. MVP 范围裁剪

### 4.1 保留不动

- segmentation 子图（已实现，含 LLM + 启发式回退）
- slide_processing 子图（已实现）
- GraphState 共享状态机制
- CLI 入口和 result_protocol

### 4.2 重写：assembly 子图

当前 3 节点 → MVP 新节点序列：

```
build_content_core → orchestrate_strategies → execute_strategies → compose_fragments → render_artifacts
```

| 节点 | 职责 |
|------|------|
| `build_content_core` | 从 GraphState 打包 ContentCore |
| `orchestrate_strategies` | LLM-A 读取 ContentCore + 策略注册表，输出 period × 策略分配矩阵 |
| `execute_strategies` | 按分配矩阵调用各策略，收集 StrategyFragment |
| `compose_fragments` | 按 period 归组 + LLM-B 润色，产出最终内容 |
| `render_artifacts` | 遍历渲染器，输出 JSON / Markdown |

### 4.3 MVP 策略清单

MVP 只实现三个策略，验证框架可行性：

| 策略 | input_scope | output_placement | 说明 |
|------|-------------|------------------|------|
| 陈述策略 | `single_period` | `within_period` | 基于老师内容输出基础陈述 |
| 反问策略 | `single_period` | `within_period` | 根据老师内容产生反问，帮助学生明确概念 |
| 梗概策略 | `all_periods` | `before_all` | 输入所有 period 梗概，输出学习目标 |

后续可扩展：举例策略、强调策略。

### 4.4 MVP 不做

- Generator-Verifier 循环（策略外层，后续迭代）
- 用户画像接入
- 多渲染格式（MVP 只输出 Markdown + JSON）
- 策略间依赖或串联

## 5. MVP 待决策清单（含建议默认值）

### 5.1 插槽协议细节

已确定（MVP）：

- 同一插槽内不设置强制顺序规则，由 LLM-B 决定排列。
- `within_period` 不再细分子槽，LLM-B 通过 `source_tag/content_type` 组织内容，满足后续渲染需要。

### 5.2 标签体系（content_type/source_tag）

已确定（MVP）：

- `content_type`：由 LLM 决定，为可变文本。
- `source_strategy`：继承策略枚举类型（可追踪来源策略）。
- `source_tag`：固定来源标签（受控词表），供后续渲染模块依赖。渲染器依赖 `source_tag` 而非自由文本 `content_type` 来决定样式/布局。
- 两者共存：`source_tag` 表示来源语义；`content_type` 表示当前文本形态。

MVP 受控词表：

| 策略 | source_tag | 渲染语义 |
|------|-----------|---------|
| 陈述策略 | `exposition` | 正文样式 |
| 反问策略 | `rhetorical_question` | 问句样式（如缩进、图标） |
| 梗概策略 | `overview` | 前置卡片/目标列表样式 |

- MVP 阶段一个策略对应一个 tag。后续若单个策略产出多种形态的 fragment，可允许策略内部使用多个 tag。
- 词表不需要提前穷举，新增策略时同步注册新 tag。

### 5.3 策略注册机制

已确定（MVP）：

- 使用 Python dict 作为策略注册表，放在 assembly 模块中：
  ```python
  STRATEGY_REGISTRY: dict[str, TeachingStrategy] = {
      "exposition": ExpositionStrategy(),
      "rhetorical_question": RhetoricalQuestionStrategy(),
      "overview": OverviewStrategy(),
  }
  ```
- `orchestrate_strategies` 节点从注册表读取可用策略列表（名称 + 描述），传给 LLM-A。
- `execute_strategies` 节点根据 LLM-A 的分配结果，从注册表中取出策略实例调用 `run()`。
- 新增策略只需实现类 + 在 dict 中注册一行。
- MVP 不做 config 驱动、自动扫描或 entry_points 机制。

### 5.4 策略执行方式

已确定（MVP）：

- `execute_strategies` 节点使用 for 循环串行执行所有策略任务单元。
- 执行顺序：先执行 `all_periods` 策略，再逐 period 执行 `single_period` 策略。
- 不引入 `asyncio.gather`、线程池或 LangGraph fan-out 等并行机制。
- 任何策略调用失败，按已有重试机制处理（重试耗尽则终止整个进程）。

### 5.5 LLM-A 调度机制（已确定）

采用双通道调度：

1. `all_periods` 通道（全局一次）
   - 输入：所有 period/chunks 摘要 + `all_periods` 策略列表。
   - 输出：调用哪些 `all_periods` 策略。

2. `single_period` 通道（逐 period）
   - 输入：单个 period + 其 chunks 摘要 + `single_period` 策略列表（可选注入字幕原文）。
   - 输出：该 period 使用哪些 `single_period` 策略。

调度输出契约：

- `global_strategies: list[strategy_name]`
- `period_dispatch: dict[period_id, list[strategy_name]]`

说明：

- `single_period` 策略在执行层按 `(period_id, strategy_name)` 作为最小任务单元执行。
- 字幕原文为可选增强输入，MVP 默认优先使用摘要，必要时再补充原文。
- MVP 验收不要求每次运行都出现全部策略产物；允许 LLM-A 按内容做智能裁剪。只要最终材料呈现出清晰的结构化策略产出，即可视为通过；若完全没有形成任何结构化内容，则视为不通过。
- LLM-A 不设强制保底策略。若某个 period 未分配任何策略，执行层记录警告日志，该 period 在最终输出中为空，不阻断流程。
### 5.6 LLM-B 输入组装与执行方式

已确定（MVP）：

- LLM-B 逐 period 串行调用（按 period 顺序依次执行）。
- 每次调用的输入包含三部分：
  1. 主输入（详细）：当前 period 的所有 `within_period` fragments + 当前 period 元信息（title, teaching_goal）。
  2. 全局上下文（精简）：所有 period 的标题和教学目标列表，标注当前 period 在序列中的位置（如 "3/7"）。
  3. 不传相邻 period 的 LLM-B 输出（MVP 不做相邻上下文传递）。
- 串行执行的考量：降低实现复杂度，且为后续迭代引入相邻上下文衔接预留执行模型兼容性。

### 5.7 LLM-B 来源保留规则

已确定（MVP）：

- 融合段落定义：由 LLM-B 为连贯性自行生成、无法明确归属单一来源的段落。
- 融合段落：`fused=true`，来源字段为空（不记录主次来源）。
- 非融合段落：`fused=false`，保留来源字段。
- MVP 不引入“主来源策略 + 次来源列表”机制。

### 5.8 冲突与去重

已确定（MVP）：

- MVP 暂不制定显式冲突优先级和去重规则。
- 冲突与去重由 LLM-B 自行决策。

### 5.9 单次运行产出形式

已确定（MVP）：

- 单次运行产出两类材料：JSON + Markdown。
- 多候选材料与后续挑选机制不纳入 MVP。

### 5.10 raw_transcript 注入配置

已确定（MVP）：

- 在 `config.py` 的 `AppSettings` 中新增布尔字段：`strategy_inject_raw_transcript: bool = False`。
- `execute_strategies` 节点在构造 `SinglePeriodStrategyContext` 时检查此开关，决定是否将该 period 时间范围内的字幕原文拼接后填入 `raw_transcript`。
- MVP 默认 `False`（优先使用摘要）。

## 6. 涉及文件

| 文件 | 操作 |
|------|------|
| `system_a/graphs/assembly/models.py` | 新增 ContentCore, StrategyFragment, ComposedSection, LearningMaterial 等 |
| `domain/protocols.py` | 新建 — TeachingStrategy, PresentationRenderer 协议 |
| `config.py` | 新增策略配置字段 |
| `system_a/state.py` | GraphState 新增 content_core 等字段 |
| `system_a/graphs/assembly/strategies.py` | 新建 — 陈述策略、反问策略、梗概策略 |
| `system_a/graphs/assembly/renderers.py` | 新建 — JsonRenderer, MarkdownRenderer |
| `system_a/graphs/assembly/nodes.py` | 重写 — 5 节点替代 3 节点 |
| `system_a/graphs/assembly/builder.py` | 更新 — 新节点序列 |
| `tests/test_assembly_nodes.py` | 新建 — 三层架构单元测试 |

## 7. 验证标准

1. `ruff check .` 通过
2. `pytest -v` — 现有测试 + 新增测试全部通过
3. CLI 端到端：`python -m study_content_opt.cli run --transcript <file>` 能产出具有清晰结构的学习材料
4. 输出的 Markdown 中可见至少一种明确的结构化策略产物（例如前置梗概、各 period 下的陈述内容、反问内容等）；若完全没有形成任何结构化内容，则视为不通过
