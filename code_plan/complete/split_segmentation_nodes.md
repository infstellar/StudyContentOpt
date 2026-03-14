# 重构方案：拆分 segmentation/nodes.py

## 目标

将 695 行的 God File 按职责拆成 5 个模块，同时顺带修复 #3（`_detect_chunk_type` bug）和 #9（删除 `dispatch_periods` 死代码）。

## 当前职责分析

`segmentation/nodes.py` 混合了以下 5 类职责：

| 职责 | 函数/类 | 行数(约) |
|------|---------|----------|
| 常量 | `BOUNDARY_HINT_RE`, `ALLOWED_CHUNK_TYPES`, `CORE_TEACHING_CHUNK_TYPES`, `NON_CORE_CLASSROOM_CHUNK_TYPES` | 35 |
| LLM schema | `LLMPeriodItem`, `LLMPeriodResponse`, `LLMChunkItem`, `LLMChunkResponse` | 35 |
| Prompt 渲染 | `_format_seconds`, `_render_subtitles_for_prompt`, `_render_candidate_hints` + 两段大 prompt 模板 | 80 |
| 启发式算法 | `_detect_chunk_type`, `_normalize_chunk_type`, `_build_period`, `_segment_periods_heuristic`, `_segment_chunks_heuristic` | 170 |
| LLM 分段 | `_resolve_periods_from_llm`, `_segment_periods_with_llm`, `_resolve_chunks_from_llm`, `_segment_single_period_chunks_with_llm`, `_segment_chunks_with_llm` | 200 |
| 图节点(薄层) | `load_transcript`, `normalize_subtitles`, `propose_boundary_candidates`, `segment_periods`, `validate_periods`, `dispatch_periods`, `segment_chunks_for_period`, `validate_chunks` | 170 |

## 拆分后目录结构

```
graphs/segmentation/
├── __init__.py              # 不变
├── builder.py               # 微调：移除 dispatch_periods 注册
├── constants.py             # 新建：常量 + chunk type 集合
├── schemas.py               # 新建：LLM 请求/响应 schema
├── prompts.py               # 新建：prompt 渲染 + 模板
├── heuristics.py            # 新建：启发式分段算法
├── llm_segmentation.py      # 新建：LLM 分段调用 + 结果解析
└── nodes.py                 # 瘦身：只保留图节点薄层
```

## 各模块详细内容

### 1. `constants.py`

从 nodes.py 搬出：
- `BOUNDARY_HINT_RE`
- `ALLOWED_CHUNK_TYPES`
- `CORE_TEACHING_CHUNK_TYPES`
- `NON_CORE_CLASSROOM_CHUNK_TYPES`

无外部依赖，纯数据。

### 2. `schemas.py`

从 nodes.py 搬出：
- `LLMPeriodItem`
- `LLMPeriodResponse`
- `LLMChunkItem`
- `LLMChunkResponse`

依赖：`pydantic`。

### 3. `prompts.py`

从 nodes.py 搬出：
- `_format_seconds` → `format_seconds`
- `_render_subtitles_for_prompt` → `render_subtitles_for_prompt`
- `_render_candidate_hints` → `render_candidate_hints`

新增两个函数，把原来内联在 `_segment_periods_with_llm` 和 `_segment_single_period_chunks_with_llm` 里的 f-string 提取出来：
- `build_period_segmentation_prompt(subtitle_units, candidates) -> str`
- `build_chunk_segmentation_prompt(period, period_subtitles, period_candidates) -> str`

依赖：`domain.models`（类型引用）、`constants`（chunk type 集合）。

### 4. `heuristics.py`

从 nodes.py 搬出：
- `_detect_chunk_type` → `detect_chunk_type`（同时修复 #3 bug）
- `_normalize_chunk_type` → `normalize_chunk_type`
- `_build_period` → `build_period`
- `_segment_periods_heuristic` → `segment_periods_heuristic`
- `_segment_chunks_heuristic` → `segment_chunks_heuristic`

依赖：`domain.models`、`config.AppSettings`、`constants`。

### 5. `llm_segmentation.py`

从 nodes.py 搬出：
- `_resolve_periods_from_llm` → `resolve_periods_from_llm`
- `_segment_periods_with_llm` → `segment_periods_with_llm`
- `_resolve_chunks_from_llm` → `resolve_chunks_from_llm`
- `_segment_single_period_chunks_with_llm` → `segment_single_period_chunks_with_llm`
- `_segment_chunks_with_llm` → `segment_chunks_with_llm`

依赖：`domain.models`、`config.AppSettings`、`providers.llm`、`schemas`、`prompts`、`heuristics`（`normalize_chunk_type`）。

### 6. `nodes.py`（瘦身后）

保留的图节点函数：
- `load_transcript`
- `normalize_subtitles`
- `propose_boundary_candidates`（`BOUNDARY_HINT_RE` 改从 `constants` 导入）
- `segment_periods`（调用 `heuristics` / `llm_segmentation`）
- `validate_periods`
- `segment_chunks_for_period`（调用 `heuristics` / `llm_segmentation`）
- `validate_chunks`

保留的内部 helper：
- `_append_issue`
- `_build_fallback_issue`

删除：
- `dispatch_periods`（死代码，#9）

预计瘦身到 ~150 行。

### 7. `builder.py`（微调）

- 移除 `dispatch_periods` 的导入和 `add_sequence` 注册。

## 依赖关系（无环）

```
constants ──► prompts
constants ──► heuristics
schemas ────► llm_segmentation
prompts ────► llm_segmentation
heuristics ─► llm_segmentation
heuristics ─► nodes
llm_segmentation ─► nodes
nodes ──────► builder
```

说明：
- 这里统一使用 `A ─► B` 表示“B 依赖 A / B import A”。
- `schemas.py` 本身无项目内依赖，但会被 `llm_segmentation.py` 使用。
- `prompts.py` 与 `heuristics.py` 都依赖 `constants.py`，两者彼此不依赖，避免形成不必要耦合。

## 修改影响范围

- `segmentation/` 内部重构，对外暴露的节点函数签名不变
- `builder.py` 只删一个节点注册
- 项目其他模块（`state.py`、`domain/`、`cli.py`、`scripts/`）零改动
- 现有 smoke test 理论上只需保持通过，但不足以覆盖拆分后的关键行为
- 需要新增 segmentation 单测，覆盖启发式分类和 LLM 结果解析的关键约束

## 测试补强

建议新增 `tests/test_segmentation_nodes.py`，至少覆盖以下场景：

1. `detect_chunk_type()` 的 #3 修复
   - 输入包含 `also`、`some`、`person` 等带有 `so` 子串但不表示推导的文本
   - 断言不会误判为 `derivation_step`
   - 输入真正包含 `therefore`、`suppose` 等推导信号时仍能判为 `derivation_step`

2. `normalize_chunk_type()` 的兜底逻辑
   - LLM 返回非法 `chunk_type` 时，会回退到 `detect_chunk_type()`
   - LLM 返回合法类型时，能原样保留

3. `resolve_periods_from_llm()` 的连续覆盖校验
   - 正常 contiguous case 能成功生成 `Period`
   - 起始 subtitle 不连续、范围倒置、未覆盖到最后一条字幕时会抛 `ValueError`

4. `resolve_chunks_from_llm()` 的连续覆盖校验
   - 正常 contiguous case 能成功生成 `Chunk`
   - start/end subtitle 非法、范围倒置、未覆盖完整 period 时会抛 `ValueError`

5. segmentation 子图集成 smoke
   - 继续复用现有 `tests/test_graph_smoke.py`
   - 确认删除 `dispatch_periods` 后子图仍能从 `validate_periods` 顺利流向 `segment_chunks_for_period`

说明：
- 上述单测优先验证“拆分后行为不变”与“#3 bug 确认修复”，而不是追求高覆盖率。
- 如果测试直接 import 细粒度函数，应从新模块路径导入，而不是继续从 `nodes.py` 导入内部实现。

## 执行顺序

1. 创建 `constants.py`、`schemas.py`（无依赖，可并行）
2. 创建 `prompts.py`（依赖 constants）
3. 创建 `heuristics.py`（依赖 constants，同时修复 #3）
4. 创建 `llm_segmentation.py`（依赖 schemas + prompts + heuristics）
5. 瘦身 `nodes.py`（改为从新模块导入）
6. 微调 `builder.py`（删 dispatch_periods）
7. 新增 segmentation 单测，并更新测试 import（如有）
8. 运行 `ruff check`
9. 运行 `pytest`

## 验收标准

- `segmentation/nodes.py` 只保留图节点薄层和少量状态辅助函数，不再承载 prompt / schema / 具体分段实现
- `dispatch_periods` 已从代码与 builder 注册中删除
- `detect_chunk_type()` 不再因为 `"so" in lowered` 误判大量文本
- 现有 smoke test 通过，新增 segmentation 单测通过
- `ruff check` 与 `pytest` 均通过
