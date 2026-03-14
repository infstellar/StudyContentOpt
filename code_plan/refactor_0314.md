# 架构审查与重构跟踪

## 问题清单与状态

| # | 问题 | 优先级 | 状态 |
|---|------|--------|------|
| 1 | segmentation/nodes.py God File（~695 行） | P0 | ✅ 已完成 |
| 2 | chunk_type 是裸字符串，应该用枚举 | P2 | ✅ 已完成 |
| 3 | `_detect_chunk_type` 的 `"so" in lowered` 逻辑 bug | P0 | ✅ 已完成 |
| 4 | `understand_slides` 原地修改 Pydantic model | P1 | ✅ 已完成 |
| 5 | GraphState 扁平大 TypedDict | P3 | 待处理 |
| 6 | LLM fallback 模式重复 | P3 | ✅ 已完成 |
| 7 | result_protocol.py 返回 dict[str, Any] | P2 | 待处理 |
| 8 | 魔法数字散落各处 | P3 | 待处理 |
| 9 | dispatch_periods 死代码 | P1 | ✅ 已完成（随 #1 一起删除） |
| 10 | bind_node 用 lambda 不利于调试 | P3 | ✅ 已完成 |

## 已完成的修改

### #1 God File 拆分

nodes.py 从 695 行瘦身到 273 行，拆出 5 个新模块：

```
graphs/segmentation/
├── constants.py          — 常量 + chunk type 集合
├── schemas.py            — LLM 请求/响应 schema
├── prompts.py            — prompt 渲染 + 模板
├── heuristics.py         — 启发式分段算法
├── llm_segmentation.py   — LLM 分段调用 + 结果解析
└── nodes.py              — 图节点薄层
```

详细拆分方案见 [split_segmentation_nodes.md](split_segmentation_nodes.md)。

### #3 `_detect_chunk_type` bug 修复

原来用 `"so" in lowered` 做子串匹配，会误伤 "also"、"some"、"person" 等词。
改为 `\b` 词边界正则（`DERIVATION_HINT_RE`），所有关键词匹配统一升级为正则。

### #4 `understand_slides` mutation 修复

`slide_processing/nodes.py` 中 `understand_slides` 不再原地修改 slide 对象，
改为 `slide.model_copy(update={...})` 生成新实例。

### #2 chunk_type 枚举化

新增 `ChunkType(StrEnum)`，`Chunk.chunk_type` 从裸字符串改为枚举。

- 内部运行时统一使用 `ChunkType`
- `segmentation/constants.py` 的类型集合改为从枚举成员派生
- `heuristics.py` 和 `llm_segmentation.py` 统一返回 / 消费枚举值
- `model_dump(mode="json")` 导出的 artifact 仍保持 `"example"` 这类字符串值，兼容现有 JSON 产物格式

### #9 `dispatch_periods` 死代码删除

从 `nodes.py` 和 `builder.py` 中同步移除。

### #6 LLM fallback 模式去重

`segmentation/nodes.py` 中新增 `_run_with_llm_fallback()`，
统一封装以下重复逻辑：

- 判断是否启用 LLM
- 调用 LLM 分段函数
- 失败后记录 fallback issue
- 回退到启发式分段
- 写统一日志与结果字段

`segment_periods()` 和 `segment_chunks_for_period()` 现在只负责准备参数，
不再各自维护一套重复的 try/except 分支。

### #10 bind_node 调试体验优化

`graphs/utils.py` 中 `bind_node()` 不再返回 `lambda`，
改为返回具名闭包并用 `update_wrapper()` 保留原节点的：

- `__name__`
- `__qualname__`
- `__doc__`

这样 traceback 和调试输出里不再出现 `<lambda>`。

## 验证结果

- `ruff check .` — All checks passed
- `pytest -v` — 21 passed in 0.93s
  - 原有 smoke test 通过（确认删除 dispatch_periods 后子图正常）
  - `test_segmentation_nodes.py` 现在额外覆盖 chunk_type 枚举序列化兼容性
  - 新增 `test_graph_utils.py` 覆盖 `bind_node()` 的调用行为和调试元信息

## 待处理问题详细说明

### #2 chunk_type 是裸字符串，应该用枚举

`Chunk.chunk_type: str` 配合一个游离的 `ALLOWED_CHUNK_TYPES` set 来做校验，容易出错。改成 `StrEnum` 后，类型检查器和 IDE 都能帮你兜底：

```python
class ChunkType(StrEnum):
    OVERVIEW = "overview"
    DEFINITION = "definition"
    # ...
```

涉及改动：`domain/models.py`（`Chunk.chunk_type` 字段类型）、`segmentation/constants.py`（集合改为枚举成员派生）、`segmentation/heuristics.py`（返回值改为枚举）、以及所有比较 chunk_type 的消费方。

### #5 GraphState 是一个扁平的大 TypedDict

所有子图共享同一个 state schema，segmentation 能看到 assembly 的字段，反过来也一样。这让数据流向变得不透明。可以考虑给每个子图定义自己的 input/output schema，主图负责映射。

改动面较大：需要为 segmentation、slide_processing、assembly 各定义独立的 input/output TypedDict，主图 builder 负责字段映射和转换。好处是每个子图的数据契约变得显式，坏处是增加了样板代码。

### #6 LLM fallback 模式重复

`segment_periods` 和 `segment_chunks_for_period` 的 try/except/heuristic-fallback 结构几乎一模一样。可以抽成一个通用的高阶函数：

```python
def llm_with_fallback(
    llm_fn: Callable[..., T],
    heuristic_fn: Callable[..., T],
    stage_name: str,
    state: GraphState,
    settings: AppSettings,
    ...
) -> tuple[T, list[str]]:
```

这样新增 LLM 节点时不需要重复写 try/except + fallback issue 构造逻辑。

### #7 result_protocol.py 返回 dict[str, Any]

项目其他地方都用 Pydantic model，但 `build_run_result` / `build_error_result` 返回裸 dict。这两个函数的参数列表也高度重复（7 个参数几乎一样）。建议：

1. 定义 `RunContext(BaseModel)` 收敛共享参数（`sample_size`、`transcript_path`、`slide_path`、`output_dir`、`llm_model`、`force_heuristic`）
2. 定义 `RunResult(BaseModel)` 和 `ErrorResult(BaseModel)` 替代裸 dict 返回值
3. `write_json` 改为接受 `BaseModel` 并调用 `.model_dump(mode="json")`

### #8 魔法数字散落各处

以下硬编码数值缺少语义命名或配置化：

- `gap >= 20`（`nodes.py` propose_boundary_candidates 中的长停顿阈值秒数）
- `duration < 120`（`validate_periods` 中的最短 period 阈值秒数）
- `+ 60`（`validate_chunks` 中的 chunk 超时容差秒数）
- `[:80]`、`[:160]`（启发式 chunk 的 micro_topic / summary 截断长度）

建议要么提升到 `AppSettings` 作为可配置项，要么在使用处定义为命名常量（如 `MIN_PERIOD_SECONDS = 120`），让意图更清晰。

### #10 bind_node 用 lambda 不利于调试

`utils.py:31` 的 `return lambda state: node_fn(state, settings)` 在 traceback 里显示为 `<lambda>`，排查图执行错误时不友好。建议改用 `functools.partial` 或手动设置 `__name__`/`__qualname__`：

```python
def bind_node(node_fn, settings):
    def bound(state):
        return node_fn(state, settings)
    bound.__name__ = node_fn.__name__
    bound.__qualname__ = node_fn.__qualname__
    return bound
```
