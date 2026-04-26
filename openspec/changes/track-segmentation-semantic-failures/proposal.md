## Why

`segment_periods` / `chunk_segmentation` 的语义校验失败已经出现得比较频繁，但当前我们只能在即时日志里看到单次 warning，很难回答“这类问题最近几天到底有多常见、集中在哪个操作、模型、课程或错误类型上”。在继续调 prompt、换模型或改解析逻辑之前，系统需要先把每一次失败事件稳定沉淀下来，包括重试过程中出现但最终被恢复的失败。

## What Changes

- 为 segmentation 阶段增加“语义失败事件记录”能力；只要出现一次可重试的业务级非法结果，就落一条独立事件，不区分最终是否恢复成功。
- 记录内容覆盖 `period_segmentation` 和 `chunk_segmentation`，并包含失败发生时的关键上下文，例如操作名、尝试序号、最终结果状态、错误分类、课程/转录上下文、字幕规模、模型路由信息和时间戳。
- 事件记录与现有 `.cache/llm_debug` 原始 trace 分离，使用轻量 JSON 事件格式，优先服务“按天累计、后续分析”而不是复刻完整原始请求/响应。
- 首版实现范围仍然只覆盖 segmentation，但事件 schema、目录组织和记录 helper 需要预留将来接入其它调用失败记录的扩展位，避免后续推广时重做数据格式。
- 提供离线汇总入口，允许按日期范围统计失败次数、恢复率、主要错误类型、最常见课程或 period，支撑几天后再决定是优化 prompt、补启发式兜底还是调整模型。
- 为记录与汇总补充测试，确保“重试中的失败也会被记录”“最终成功/最终失败都能正确归档”“汇总输出能反映真实事件量”。

## Capabilities

### New Capabilities
- `segmentation-semantic-failure-observability`: 为 segmentation 语义校验失败提供轻量事件记录与离线汇总能力，支持按天收集和后续分析。

### Modified Capabilities

## Impact

- 受影响代码：
  - `src/study_content_opt/config.py`
  - `src/study_content_opt/system_a/graphs/segmentation/nodes.py`
  - `src/study_content_opt/system_a/graphs/segmentation/llm_segmentation.py`
  - `src/study_content_opt/providers/llm_cache.py`（若需要复用路由/trace 元数据出口）
  - `tests/test_segmentation_nodes.py`
  - 新增汇总脚本与对应测试
- 受影响数据：
  - `.cache` 下新增 segmentation 语义失败事件目录
- 受影响系统：
  - System A segmentation 子图
