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

包含：periods、chunks、slide_units、alignments、source_coverage。

segmentation 和 slide_processing 子图不改动，它们的输出直接构成 ContentCore。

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

#### 编排与组合

- LLM-A（编排器）：读取 ContentCore 和策略描述，决定每个 period 用哪些策略。智能裁剪，不考虑用户画像（未来通过提示词引入）。输出格式为 `dict[period_id, list[strategy_name]]`，暂不支持附加指令。
- 策略并行执行：各策略产出带结构标记（所属 period + 内容类型）的 StrategyFragment。
- LLM-B（润色器）：按 period 归组后做结构性整合——排序、过渡句、去重。不改写实质内容。输出为融合后的文本，但仍保留类型标记（来源策略、所属 tag）。来自多个策略融合的段落不需要标注来源。

### 3.4 第三层：可变呈现形式

回答"怎么呈现"。纯格式转换，不做内容决策。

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

## 5. 涉及文件

| 文件 | 操作 |
|------|------|
| `domain/models.py` | 新增 ContentCore, StrategyFragment |
| `domain/protocols.py` | 新建 — TeachingStrategy, PresentationRenderer 协议 |
| `config.py` | 新增策略配置字段 |
| `system_a/state.py` | GraphState 新增 content_core 等字段 |
| `system_a/graphs/assembly/strategies.py` | 新建 — 陈述策略、梗概策略 |
| `system_a/graphs/assembly/renderers.py` | 新建 — JsonRenderer, MarkdownRenderer |
| `system_a/graphs/assembly/nodes.py` | 重写 — 5 节点替代 3 节点 |
| `system_a/graphs/assembly/builder.py` | 更新 — 新节点序列 |
| `tests/test_assembly_nodes.py` | 新建 — 三层架构单元测试 |

## 6. 验证标准

1. `ruff check .` 通过
2. `pytest -v` — 现有测试 + 新增测试全部通过
3. CLI 端到端：`python -m study_content_opt.cli run --transcript <file>` 产出包含陈述 + 梗概的学习材料
4. 输出的 Markdown 中可见：前置学习目标（梗概策略）+ 各 period 下的陈述内容（陈述策略）
