# 并行 LLM 调用方案

## Context

当前项目所有 LLM/VLM 调用均为同步顺序执行（`for` 循环逐个 `.invoke()`）。当 slide 数量多或策略数量多时，总耗时 = N × 单次调用耗时。这些调用之间互相独立，天然适合并行化。

## 方案：ThreadPoolExecutor 并行（低侵入度）

使用 `concurrent.futures.ThreadPoolExecutor` 在现有同步节点函数内部并行化独立的 LLM 调用。

**为什么选这个方案：**
- 不需要 async 重构（项目全同步）
- 不需要改 LangGraph 图拓扑
- 只改循环结构，不改调用签名
- LangChain `ChatOpenAI.invoke()` 线程安全（底层 HTTP 请求）
- 缓存层已用原子写入（`temp_path.replace()`），不同 slide/策略写不同文件，无冲突

## 修改清单

### 1. 添加配置项
**文件**: `src/study_content_opt/config.py`
- 新增 `llm_max_parallel_calls: int = 4`（环境变量 `SCO_LLM_MAX_PARALLEL_CALLS`）

### 2. 创建通用并行执行工具函数
**新文件**: `src/study_content_opt/providers/parallel.py`
- `run_parallel(tasks, max_workers)` — 封装 ThreadPoolExecutor，接收 callable 列表，返回有序结果列表
- 当 `max_workers <= 1` 时退化为顺序执行（方便调试/禁用）
- 所有 4 个并行化点复用同一个函数，逻辑统一

### 3. 并行化 VLM slide 理解
**文件**: `src/study_content_opt/system_a/graphs/slide_processing/nodes.py` — `understand_slides()`
- 将 for 循环中每个 slide 的处理（渲染图片 → 检查缓存 → VLM 调用 → 写缓存）提取为独立函数
- 提前构建共享 model 实例（当前是 lazy init，需提前创建）
- 用 `run_parallel()` 并行执行所有 slide 的处理
- 汇总结果保持原始顺序

### 4. 并行化 VLM slide 对齐
**文件**: `src/study_content_opt/system_a/graphs/slide_processing/nodes.py` — `align_slides_to_periods_or_chunks()`
- 将需要 VLM 对齐的 slide（无时间戳的）收集起来
- 提前构建共享 alignment_model
- 用 `run_parallel()` 并行执行 VLM 对齐调用
- 合并结果到 `mounted_slides`

### 5. 并行化策略执行
**文件**: `src/study_content_opt/system_a/graphs/assembly/nodes.py` — `execute_strategies()`
- 全局策略通常很少（1-2个），保持顺序
- per-period 策略：先在主线程按 period 预构建上下文，再将所有 `(period, strategy)` 组合收集为任务列表，用 `run_parallel()` 并行执行
- 结果按 `(period_index, strategy_index)` 回收，保持与当前串行实现一致的合并顺序

**第一档实现说明（当前选择）**
- 默认假设策略实例是可重入的，直接复用 registry 中的策略实例并行执行 `run()`
- 优点是改动小，不需要改 registry 契约
- 已知缺陷：若某个策略把运行时临时状态写到 `self` 上，跨 period 并行时可能发生状态污染

**第二档实现说明（后续可选）**
- 将 registry 从“实例注册表”改为“工厂/类注册表”
- 每个并行任务都创建独立策略实例，再执行 `run()`
- 优点是并发边界更清晰，更适合允许策略对象携带实例级可变状态的场景
- 代价是 registry 与测试桩都需要一起调整

### 6. 并行化片段组合
**文件**: `src/study_content_opt/system_a/graphs/assembly/nodes.py` — `compose_fragments()`
- 将每个 period 的 `compose_within_period_fragments_with_llm()` 调用收集为任务列表
- 用 `run_parallel()` 并行执行
- 按原始 period 顺序合并结果

## 线程安全分析

| 组件 | 安全性 | 原因 |
|------|--------|------|
| `ChatOpenAI.invoke()` | ✅ | 无状态 HTTP 调用 |
| slide 缓存读写 | ✅ | 每个 slide 独立文件 + 原子写入 |
| `invoke_structured_output_with_cache` | ✅ | 每次调用独立 cache_key/path |
| `loguru` | ✅ | 线程安全 |
| `render_slide_page()` | ✅ | 每次调用独立 `fitz.open()` context manager，无共享状态 |

## 验证方式

1. 运行现有测试：`pytest tests/`
2. 设置 `SCO_LLM_MAX_PARALLEL_CALLS=1` 验证退化为顺序执行时行为不变
3. 设置 `SCO_LLM_MAX_PARALLEL_CALLS=4` 对比端到端耗时
