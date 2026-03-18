基本想法：用VLM模型批量给每一页标注；用PPT的时间戳（如有）或着用一个VLM，为每一页图片分配到对应的period，同时生成一个图片内容的文字版；然后逐period级策略生成的时候也要读取图
片。

项目架构理解 & PPT图片融入方案
现有架构概览
项目是一个基于 LangGraph 的离线讲义生成系统，主流程分三个子图：
START → segmentation → slide_processing → assembly → END
阶段	做什么
segmentation	字幕解析 → 候选切点 → period切分(5-20min) → chunk切分
slide_processing	PDF页面提取 → slide理解(目前占位) → slide对齐到period
assembly	构建ContentCore → 策略编排(LLM) → 策略执行(LLM) → 片段组合 → 渲染产物
关键发现
SlideUnit 模型已经预留了VLM字段：vlm_summary, visual_entities, formula_notes, slide_type, ocr_text — 设计得很前瞻
render_slide_page() 已经存在 — 可以把PDF页渲染成PNG bytes
build_vision_model() 已经存在 — 配置项 vlm_model 也已预留
时间戳已经能提取 — extract_slides() 已经有正则解析 HH:MM:SS - HH:MM:SS
对齐逻辑已有骨架 — align_slides_to_periods_or_chunks() 已经用时间戳做基础对齐
但策略执行时完全没有注入slide信息 — SinglePeriodStrategyContext 和 prompt 里都没有 slide 相关内容
你的方案评估
你的方案思路是对的，我来细化并补充：

✅ 用VLM模型批量给每一页标注 — 正确，现有 understand_slides() 是占位符，需要改成真正的VLM调用

✅ 用PPT时间戳或VLM为每一页分配到对应period — PDF已经带了时间戳（如右上角 00:00:03 - 00:01:56），现有代码已经能提取。对齐逻辑也有了骨架，只需加强

✅ 生成图片内容的文字版 — 这就是 vlm_summary 字段的用途，VLM理解时同步生成

✅ 策略生成时读取图片 — 这是现在最缺失的一环，需要改造策略上下文

具体改动方案
Phase 1: 实现真正的 VLM slide 理解
改动文件: slide_processing/nodes.py 的 understand_slides()


对每一页 slide:
1. 调用 render_slide_page() 拿到 PNG bytes
2. 构造 multimodal prompt (image + text)
3. 用 VLM 结构化输出填充:
   - vlm_summary: 本页核心内容的详细文字描述
   - visual_entities: 图中出现的关键实体(公式、图表名、关键词)
   - formula_notes: 数学公式的LaTeX表示
   - slide_type: 分类(title/content/diagram/formula/example/...)
   - confidence: VLM的置信度
新增: VLM prompt模板 + 结构化输出schema

Phase 2: 加强 slide→period 对齐
改动文件: slide_processing/nodes.py 的 align_slides_to_periods_or_chunks()

现有逻辑已经用时间戳做了基础对齐，效果应该不错（因为PDF带时间戳）。可以增强：

对于没有时间戳的页面，用 VLM summary 和 period title 做语义匹配
允许一页对齐多个period（同一页停留跨period）
Phase 3: 将 slide 信息注入策略上下文 ⭐ (核心)
改动文件:

assembly/models.py — SinglePeriodStrategyContext 加入 slide 字段
assembly/context_builders.py — 构建上下文时注入对齐的 slides
assembly/prompts.py — prompt 模板加入 slide 信息块
assembly/strategies/base.py — TeachingStrategy 协议新增 requires_slide_images: bool
assembly/nodes.py — execute_strategies() 按策略声明决定是否传入原始图片
config.py — 新增全局开关 allow_strategy_slide_images

设计：复刻 raw_transcript 的开关模式

策略定义层：
  strategies/base.py:
    - TeachingStrategy 协议新增 requires_slide_images: bool
    - BaseLLMTeachingStrategy 默认 requires_slide_images = False
  各策略按需声明，如 statement/rhetorical_question 设为 True

全局配置层：
  config.py:
    - allow_strategy_slide_images: bool = True（环境变量 SCO_ALLOW_STRATEGY_SLIDE_IMAGES）

上下文模型层：
  models.py:
    class SlideBrief(BaseModel):
        slide_id: str
        page_index: int
        vlm_summary: str
        visual_entities: list[str]
        slide_type: str

    class SinglePeriodStrategyContext(BaseModel):
        period: Period
        content_briefs: ContentBriefs
        raw_transcript: str | None = None
        slide_briefs: list[SlideBrief] = []        # VLM文字摘要，始终注入
        slide_images: list[bytes] | None = None     # 原始PNG bytes，按策略声明注入

上下文构建层：
  context_builders.py:
    - build_single_period_context() 新增 include_slide_images 参数
    - 始终注入 slide_briefs（文字摘要）
    - 当 include_slide_images=True 时，调用 render_slide_page() 获取对应 period 的 slide PNG bytes 注入 slide_images

执行层：
  nodes.py execute_strategies():
    - 复刻 raw_transcript 的 cache 模式
    - cache key 从 bool 变为 (include_raw_transcript, include_slide_images) 元组
    - 按 settings.allow_strategy_slide_images and strategy.requires_slide_images 决定

Prompt 渲染层：
  prompts.py render_single_period_context():
    - 始终渲染 slide_briefs 文字块：
      课件参考：
      - Page 3: [formula] 本页展示了牛顿第二定律...
    - slide_images 不在文字 prompt 中渲染，而是在 BaseLLMTeachingStrategy.run() 中
      构造 multimodal messages（image_url content block）

策略执行层：
  strategies/base.py BaseLLMTeachingStrategy.run():
    - 当 context.slide_images 非空时，构造 multimodal messages:
      [{"type": "text", "text": rendered_prompt},
       {"type": "image_url", "image_url": {"url": "data:image/png;base64,..."}}]
    - 否则保持现有纯文本调用

改动文件清单
文件	改动
io/slides.py	小调整，确保时间戳提取稳健
slide_processing/nodes.py	重写 understand_slides()，真正调VLM
slide_processing/nodes.py	加强对齐逻辑
assembly/models.py	新增 SlideBrief，扩展 SinglePeriodStrategyContext（含 slide_images）
assembly/context_builders.py	构建时注入 slide_briefs + 按需注入 slide_images
assembly/prompts.py	prompt模板加入课件文字摘要块
assembly/strategies/base.py	TeachingStrategy 协议新增 requires_slide_images，BaseLLMTeachingStrategy.run() 支持 multimodal messages
assembly/nodes.py	execute_strategies() 按策略声明 + 全局开关决定是否传入图片，cache key 改为元组
config.py	新增 allow_strategy_slide_images 全局开关 + VLM 相关配置项

建议的开发顺序
先做 Phase 1 (VLM理解) — 最独立，可以单独测试
再做 Phase 3 (注入策略上下文 + 原始图片传入) — 价值最高，含原 Phase 4
Phase 2 (加强对齐) 现有的时间戳对齐已经能用，可后续增强

---

设计决策记录（已确认）

1. VLM调用策略：
   - 不使用并发，逐页串行调用VLM
   - 需要缓存机制：已完成VLM理解的slide在重跑时跳过，避免重复调用
   - 缓存粒度：per-slide，根据slide_id判断是否已有有效的VLM结果（如confidence > 阈值）

2. slide_images 内存管理：
   - PNG bytes 直接放入 SinglePeriodStrategyContext，不做懒加载或压缩

3. 模型兼容性：
   - 不需要区分 text model 和 vision model，用户提供的模型均支持视觉理解
   - 策略执行层直接用现有模型构造 multimodal messages 即可

4. SlideBrief 与 SlideUnit 的关系：
   - 不新增 SlideBrief，直接在 SinglePeriodStrategyContext 中使用 slide_units: list[SlideUnit]
   - 策略层 prompt 渲染时按需提取字段即可，无需额外的精简模型
   - 方案中 models.py 相关的 SlideBrief 定义取消

5. 无时间戳slide的对齐方案（Phase 2）：
   - 用一个VLM调用，输入为slide图片 + 所有period的梗概，让VLM判断该slide属于哪个period
   - 未来可优化：如果VLM仅凭period梗概信息不够，可进一步提供原始字幕辅助判断
   - 当前阶段这个方案足够

6. 错误处理策略：
   - VLM调用失败：直接报错，不做降级或placeholder
   - PDF无时间戳且语义匹配失败：直接报错
   - 缓存机制保证：第二次尝试时跳过已成功处理的slide，只重试失败的部分

7. 测试：
   - 后续再做