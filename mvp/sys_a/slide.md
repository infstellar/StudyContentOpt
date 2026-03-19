# Slide 图片融入策略层方案

## 目标

用 VLM 模型逐页理解 PDF slide，将理解结果和原始图片注入 assembly 策略层，使策略生成时能参考课件内容。

## 现有基础设施

已就位：
- `SlideUnit`（domain/models.py）：预留了 vlm_summary, visual_entities, formula_notes, slide_type, ocr_text, confidence
- `render_slide_page()`（io/slides.py）：PDF 页 → PNG bytes
- `build_vision_model()`：VLM 模型构建，配置项 vlm_model 已预留
- `extract_slides()`（io/slides.py）：正则提取 HH:MM:SS - HH:MM:SS 时间戳
- `align_slides_to_periods_or_chunks()`（slide_processing/nodes.py）：时间戳基础对齐骨架

缺失：
- `understand_slides()` 是占位符，未真正调用 VLM
- `SinglePeriodStrategyContext` 无 slide 相关字段
- 策略层无 multimodal 支持
- 无时间戳 slide 缺少语义对齐

## Phase 1: VLM Slide 理解

改动文件: slide_processing/nodes.py — `understand_slides()`

逐页串行处理：
1. 通过 `build_vision_model(settings)` 构建 VLM client
2. 调用 `render_slide_page()` 拿到 PNG bytes，写入缓存目录 `{cache_dir}/understanding/{slide_id}.png`，将文件路径记录到 `SlideUnit.image_path`
3. 构造 multimodal prompt (image + text)
4. VLM 结构化输出填充 SlideUnit 字段：
   - vlm_summary: 本页核心内容的详细文字描述
   - visual_entities: 关键实体（公式、图表名、关键词）
   - formula_notes: 数学公式的 LaTeX 表示
   - slide_type: 分类（title/content/diagram/formula/example/...）
   - confidence: VLM 置信度

缓存机制：Phase 1 和 Phase 2 共用独立的磁盘缓存目录（与 `output_dir` 分离），按 slide_id 组织，分两个子目录，缓存文件格式为 JSON：
- 缓存根目录：`settings.cache_dir`（默认 `.cache/`，环境变量 `SCO_CACHE_DIR`）。VLM 调用是链路中最贵的操作，缓存生命周期应独立于产物输出目录，避免用户换 `output_dir` 导致缓存失效。
- `{cache_dir}/understanding/`：Phase 1 VLM 理解结果 JSON + PNG 图片。key 为 slide_id。缓存失效条件：slide 内容变化。
- `{cache_dir}/alignment/`：Phase 2 VLM 对齐结果 JSON。key 为 slide_id。缓存失效条件：slide 内容变化 或 period 时间边界变化（哈希输入为 `period_id + start_ts + end_ts` 的列表，title/teaching_goal 变化不触发失效）。

重跑时检查缓存文件，已有有效结果（confidence > 阈值且未失效）则跳过。VLM 失败直接报错，依赖缓存保证重试时不重复已成功的 slide。

现有 understand_slides() 的简易逻辑（text-based 快速路径）完全丢弃，不保留为 fallback。

新增: VLM prompt 模板 + 结构化输出 schema

## Phase 2: 加强 slide→period 对齐

改动文件: slide_processing/nodes.py — `align_slides_to_periods_or_chunks()`

对齐流程（两条路径，最终统一挂载到 `Period.slide_units`）：
- 有时间戳的页面：不调 VLM，直接按时间戳匹配 period，填充 `SlideUnit.alignment_score` 和 `alignment_evidence`，挂到对应 `Period.slide_units`
- 无时间戳的页面：每张 slide 单独一次 VLM 调用（通过 `build_vision_model(settings)` 构建 client），输入该 slide 图片 + 所有 period 梗概（Period.title + Period.teaching_goal），VLM 返回结构化输出判断归属

VLM 对齐结构化输出 schema（仅作为 VLM 调用的中间产物，不持久化到数据模型）：
```python
class SlideAlignmentItem(BaseModel):
    period_id: str        # 必须从给定的 period_id 列表中选择
    score: float          # VLM 对归属判断的置信度
    evidence: str         # 判断依据

class SlideAlignmentResult(BaseModel):
    alignments: list[SlideAlignmentItem]
```

拿到 `SlideAlignmentResult` 后，遍历 items，为每个 alignment 创建一个新的 `SlideUnit` 实例（复用原 slide 的内容字段，填入该 alignment 对应的 score/evidence），挂到对应 `Period.slide_units`。每个 Period 持有的 SlideUnit 实例独立，alignment 元数据互不干扰。prompt 中需明确约束"只能从以下 period_id 中选择"，返回后校验 period_id 合法性，非法则视为对齐失败。

- 允许一页对齐多个 period（同一页停留跨 period），此时同一页 slide 会产生多个 SlideUnit 实例，各自持有独立的 alignment_score/evidence
- 对齐结果走统一缓存机制（`{cache_dir}/alignment/` 子目录）
- VLM 调用失败时有限重试，重试仍失败则报错
- slide 无法归属任何 period（VLM 返回空 alignments）则 warn 并跳过该 slide（封面、致谢等无关页面属正常情况）
- score 阈值过滤：暂不实现，先记录 score，后续讨论

## Phase 3: 将 slide 信息注入策略上下文（核心）

设计原则：复刻 raw_transcript 的开关模式。

### 策略定义层
strategies/base.py:
- `TeachingStrategy` 协议新增 `requires_slide_images: bool`
- `BaseLLMTeachingStrategy` 默认 `requires_slide_images = False`
- 各策略按需声明，如 statement/rhetorical_question 设为 True

### 全局配置层
config.py:
- `allow_strategy_slide_images: bool = True`（环境变量 SCO_ALLOW_STRATEGY_SLIDE_IMAGES）
- `cache_dir: Path = Path(".cache")`（环境变量 SCO_CACHE_DIR），独立于 `output_dir`，供 VLM 缓存使用

### 数据模型层

#### 重构：删除 Alignment，对齐关系内嵌到 Period

这是破坏性变更：删除 `Alignment` 类后，已有的 LanGraph checkpoint 和序列化状态将无法反序列化。MVP 阶段不做兼容处理，旧运行结果全部作废，需重跑。

domain/models.py:
- `Period` 新增 `slide_units: list[SlideUnit] = []`，对齐完成后直接挂载
- `SlideUnit` 新增 `alignment_score: float = 0.0` 和 `alignment_evidence: str = ""`，记录对齐元数据
- `SlideUnit` 新增 `image_path: Path | None = None`，指向缓存目录中的 PNG 文件，避免将图片数据放入 GraphState 导致 checkpoint 序列化膨胀
- 删除 `Alignment` 类
- 删除 `SlideUnit.ocr_text` 字段（从未被填充，VLM 已覆盖其预期用途）
- 保留 `SlideUnit.extracted_text` 作为内部中间数据：供时间戳提取和 Phase 1 VLM prompt 辅助输入使用，不暴露给策略层 prompt
- 删除 `StructuredLecture` 和 `LectureSection`（V1 遗留死代码，已被 `LearningMaterial` 替代，无任何外部引用）

assembly/models.py — `ContentCore`:
- 删除 `alignments: list[Alignment]` 字段，slide 信息已通过 `Period.slide_units` 可达
- 删除 `slide_units: list[SlideUnit]` 字段，不再维护扁平索引。日志统计直接从 `state["slide_units"]` 读取，需要扁平视图时从 `periods` 聚合

state.py — `GraphState`:
- 删除 `alignments` 字段

slide_processing/nodes.py — `align_slides_to_periods_or_chunks()`:
- 不再产出 `Alignment` 列表，改为直接将 `SlideUnit` 挂到对应 `Period.slide_units` 上，并填充 `alignment_score` 和 `alignment_evidence`
- 返回更新后的 `periods` 而非 `alignments`

models.py — `SinglePeriodStrategyContext` 扩展：
```python
class SinglePeriodStrategyContext(BaseModel):
    period: Period
    content_briefs: ContentBriefs
    raw_transcript: str | None = None
    include_slide_images: bool = False  # 消费端据此决定是否从 image_path 读取图片
    # slide_units 直接从 period.slide_units 获取，无需单独字段
```

### 上下文构建层
context_builders.py — `build_single_period_context()`:
- slide_units 直接从 `period.slide_units` 获取，无需额外查找或注入
- 新增 `include_slide_images: bool` 参数，仅作为标记透传到 `SinglePeriodStrategyContext`，由消费端（prompt 渲染层、策略执行层）自行决定是否从 `image_path` 读取图片

### 执行层
nodes.py — `execute_strategies()`:
- cache key 从 `bool` 变为 `(include_raw_transcript, include_slide_images)` 元组
- 按 `settings.allow_strategy_slide_images and strategy.requires_slide_images` 决定

### Prompt 渲染层
prompts.py — `render_single_period_context()`:
- 始终渲染 slide_units 全部文字字段（为空则跳过），格式：
  ```
  课件参考：
  - Page 3 [formula]: 本页展示了牛顿第二定律 F=ma 的推导过程
    实体: 牛顿第二定律, 力, 加速度
    公式: F=ma, a=F/m
  ```
- 渲染字段：page_index, slide_type, vlm_summary, visual_entities, formula_notes
- 图片不在文字 prompt 中渲染，由策略执行层通过 multimodal message 单独传入（从 `image_path` 读取）

prompts.py — `build_strategy_execution_prompt()`:
- `available_inputs` 文案同步更新：当 context 含 slide 文字摘要时，描述中加入"课件参考"（如 `"period 摘要、chunk 摘要、课件参考和原始字幕"`），确保 LLM 知道可以参考课件内容

两个通道各司其职：
- 文字通道（prompt 渲染层）：所有策略都能看到课件文字摘要
- 视觉通道（策略执行层）：仅 requires_slide_images=True 的策略收到原始图片

### 策略执行层
strategies/base.py — `BaseLLMTeachingStrategy.run()`:

`build_strategy_execution_prompt()` 保持返回 `str`，只负责文字部分（含课件文字摘要）。图片拼接在 `run()` 中完成。

调用逻辑：
- 根据 `context.include_slide_images` 决定模型选择和是否拼接图片
- `include_slide_images=True` 时，使用 `build_vision_model(settings)` 构建模型（而非 `build_text_model`，因为用户可能配置了独立的 `vlm_model`），从 `context.period.slide_units` 收集有 `image_path` 的 slide，通过 `load_slide_image()` 读取 PNG bytes，构造 multimodal message：
  ```python
  from langchain_core.messages import HumanMessage

  def load_slide_image(unit: SlideUnit) -> bytes | None:
      """从缓存目录读取 slide PNG 文件。"""
      if unit.image_path and unit.image_path.exists():
          return unit.image_path.read_bytes()
      return None

  prompt_str = build_strategy_execution_prompt(...)
  if context.include_slide_images:
      model = build_vision_model(self.settings).with_structured_output(LLMStrategyFragmentResponse)
      content_blocks = [{"type": "text", "text": prompt_str}]
      for unit in context.period.slide_units:
          img_bytes = load_slide_image(unit)
          if img_bytes:
              b64 = base64.b64encode(img_bytes).decode()
              content_blocks.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}})
      message = HumanMessage(content=content_blocks)
      result = model.invoke([message])
  else:
      model = build_text_model(self.settings).with_structured_output(LLMStrategyFragmentResponse)
      result = model.invoke(prompt_str)
  ```
- `include_slide_images=False` 时使用 `build_text_model(settings)`，保持纯文本调用

注意：`with_structured_output()` 包装后的 model 需验证能否接收 multimodal `HumanMessage` 输入。OpenAI API 本身支持 multimodal input + structured output 组合，LangChain 的 `ChatOpenAI` 应透传此能力，但实现时需实际验证。如不兼容则改用手动 JSON 解析。

## 改动文件清单

| 文件 | 改动 |
|------|------|
| domain/models.py | `SlideUnit` 新增 `image_path`, `alignment_score`, `alignment_evidence`；`Period` 新增 `slide_units: list[SlideUnit]`；删除 `Alignment` 类；删除 `StructuredLecture` 和 `LectureSection`（V1 遗留死代码） |
| slide_processing/nodes.py | 重写 `understand_slides()`，真正调 VLM；`align_slides_to_periods_or_chunks()` 改为直接挂载 SlideUnit 到 Period，不再产出 Alignment |
| assembly/models.py | `ContentCore` 删除 `alignments` 和 `slide_units` 字段，slide 信息已通过 `Period.slide_units` 可达，不再维护扁平索引 |
| assembly/context_builders.py | 从 `period.slide_units` 获取 slide 数据，仅透传 `include_slide_images` 标记 |
| assembly/prompts.py | prompt 模板加入课件文字摘要块 |
| assembly/strategies/base.py | 协议新增 `requires_slide_images`，`run()` 支持 multimodal |
| assembly/nodes.py | `build_content_core()` 去掉 `alignments` 填充，日志同步更新；`execute_strategies()` cache key 改为元组，按策略声明+全局开关决定 |
| config.py | 新增 `allow_strategy_slide_images` 全局开关；新增 `cache_dir` 缓存根目录配置 |
| state.py | 删除 `alignments` 字段 |
| io/slides.py | 小调整，确保时间戳提取稳健 |

## 开发顺序

1. Phase 1（VLM 理解）— 最独立，可单独测试
2. 数据模型重构 — 删除 Alignment、新增 Period.slide_units、对齐函数适配为直接挂载 SlideUnit 到 Period（从 Phase 2 中提前，是 Phase 3 的前置依赖）
3. Phase 3（注入策略上下文）— 价值最高，依赖步骤 2 提供 period.slide_units 数据
4. Phase 1 + 3 端到端验证
5. Phase 2（VLM 语义对齐增强）— 仅剩无时间戳 slide 的 VLM 对齐逻辑，现有时间戳对齐已能用，可后续增强

## 设计决策记录

| # | 决策 | 结论 |
|---|------|------|
| 1 | VLM 调用策略 | 串行调用，不并发；Phase 1（理解）和 Phase 2（对齐）共用统一磁盘缓存目录，分 `understanding/` 和 `alignment/` 两个子目录，key 均为 slide_id。Phase 1 缓存仅依赖 slide 内容，Phase 2 缓存额外依赖 period 时间边界哈希（`period_id + start_ts + end_ts` 列表，title/teaching_goal 变化不触发失效） |
| 2 | slide_images 存储 | PNG 文件存缓存目录 `{cache_dir}/understanding/{slide_id}.png`，SlideUnit 持有 `image_path: Path \| None` 引用。不将图片数据放入 GraphState，避免 checkpoint 序列化膨胀。需要图片时通过 `load_slide_image()` 按路径读取 |
| 3 | 模型兼容性 | Phase 1/2（VLM 理解和对齐）使用 `build_vision_model()`；Phase 3 策略执行层根据 `include_slide_images` 动态选择：True 时用 `build_vision_model()`，False 时用 `build_text_model()` |
| 4 | slide 数据模型 | 删除 Alignment 间接层，对齐关系内嵌到 Period.slide_units。image_path 引用缓存目录中的 PNG 文件，对应关系天然绑定。避免 Period 更新后 Alignment 不同步的风险 |
| 5 | 无时间戳对齐 | 每张 slide 单独一次 VLM 调用，输入 slide 图片 + 所有 period 梗概判断归属；未来可加原始字幕辅助 |
| 6 | 错误处理 | VLM 失败直接报错；对齐返回空归属则 warn 并跳过该 slide（封面/致谢等无关页面属正常情况）；缓存保证重跑时跳过已成功的 slide。现有简易逻辑完全丢弃，不保留 fallback |
| 7 | prompt 渲染 | 渲染 SlideUnit 全部文字字段（page_index, slide_type, vlm_summary, visual_entities, formula_notes），为空则跳过 |
| 8 | 验证策略 | Phase 1 和 Phase 3 完成后再端到端验证，不单独验证 Phase 1 |
| 9 | 测试 | 后续再做 |
| 10 | image_path 生命周期 | Phase 1 渲染后 PNG 写入缓存目录，`SlideUnit.image_path` 指向该文件，后续流程不再碰 PDF。消费端（Phase 2 对齐、Phase 3 策略执行）通过 `load_slide_image(unit)` 按需读取。重跑时若 JSON 缓存命中，PNG 文件必然已存在，无需重新渲染 |
| 11 | multimodal invoke | `build_strategy_execution_prompt()` 保持返回 str（只负责文字），图片在 `run()` 中通过 `load_slide_image()` 读取后以 `HumanMessage(content=[text + images])` 拼接。`with_structured_output()` + multimodal input 的兼容性需实现时验证，不兼容则改用手动 JSON 解析 |
| 12 | AllPeriodsStrategyContext slide 支持 | MVP 阶段不考虑。全局策略暂不接收 slide 数据，仅 single_period 策略支持 slide 文字摘要和图片注入 |
| 13 | slide_id 复制语义 | 一页 slide 对齐到多个 period 时产生多个 SlideUnit 实例，`slide_id` 保持不变（标识源页面而非对齐关系）。多实例共享同一 `image_path`，区分靠挂载的 Period 不同 + 各自独立的 `alignment_score`/`alignment_evidence`。扁平索引已删除，不存在 key 冲突 |
| 14 | `load_slide_image()` 归属 | 放在 `io/slides.py`，Phase 2 对齐和 Phase 3 策略执行共用 |

## MVP 后优化项

| # | 优化项 | 说明 |
|---|--------|------|
| 1 | 缓存失效判定 | 当前 slide_id 基于文件路径+页码，PDF 内容变更但文件名不变时缓存不会失效。后续优化：先解压 PDF 为图片，基于图片内容 hash 标记缓存 key，实现精确失效 |
| 2 | VLM 失败重试 | 当前 VLM 失败直接报错，对瞬时网络故障（超时、429限流）不够健壮。后续优化：加入 retry with exponential backoff，或利用 LangChain 内置 retry 配置 |
