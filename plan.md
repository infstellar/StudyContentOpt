# 系统 A V1 实现计划

## 1. 目标与边界

本计划对应 `reportv3.md` 中“生成基础结构化讲义”的第一步实现，不涉及用户画像驱动的个性化优化，也不涉及系统 B 的在线反馈闭环。

V1 只解决一个问题：

> 给定课堂语音转文本材料与 PPT/PDF 课件，如何稳定地产出一份可验证、可追溯、可继续优化的基础结构化讲义。

当前实现边界如下：

1. 输入以 `字幕转写文本 + PPT/PDF` 为主。
2. 分段主依据是字幕，不依赖 PPT 时间戳。
3. PPT 时间戳如果存在，只作为辅助信号。
4. 视觉内容理解允许使用 VLM。
5. 暂不做用户画像、自适应重写、在线交互和多轮 Generator-Verifier 回路。

## 2. V1 的核心判断

V1 不是“直接把全部材料喂给模型写讲义”，而是一个受约束的层级内容构建流程：

1. 先把字幕切成 `period`。
2. 再把每个 `period` 切成适合讲义生成的 `chunk`。
3. 然后抽取 PPT 的视觉证据并对齐到 `period/chunk`。
4. 最后基于这些结构化中间产物生成基础讲义。

其中最关键的设计是：

1. `字幕优先`
2. `两级切分`
3. `LLM 主导，规则约束`
4. `Agent 之间只传结构化对象，不传自由文本`

## 3. 输入与输出定义

### 3.1 输入

V1 支持以下输入：

1. `Transcript File`
   包含带时间戳的字幕或转写文本。
2. `Slide File`
   PPT、PPT 导出的 PDF，或图片型 PDF。

### 3.2 输出

V1 的目标输出不是最终个性化教材，而是 `StructuredLecture`：

1. 课程标题与元数据
2. `period` 列表
3. `chunk` 列表
4. `chunk` 与 PPT 页的对齐结果
5. 章节化基础讲义草稿
6. 可回溯的来源引用

## 4. 分段策略

### 4.1 两级切分

第一层是 `period`，面向教学主题。

1. 时长目标为 `5~20 分钟`
2. 理想范围为 `8~15 分钟`
3. 表示一个相对完整的教学任务，例如：
   `LP 标准形式回顾`
   `从不等式到标准形式`
   `Duality 引入`
   `Game Theory 示例`

第二层是 `chunk`，面向讲义生成。

1. 时长目标为 `30 秒~3 分钟`
2. 表示一个局部教学意图
3. 允许多个 chunk 组成一个 section

### 4.2 为什么不直接依赖 PPT 时间戳

原因如下：

1. 并非所有 PPT 都有时间戳。
2. 即便有时间戳，也不一定和教师讲解严格同步。
3. 真正稳定的连续信号是字幕时间轴，而不是课件页时间轴。

因此，V1 先完成“字幕主导分段”，之后再做 PPT 对齐。

### 4.3 为什么不是纯自由切分

虽然大上下文 LLM 可以直接看完整字幕并切分，但如果完全无约束，容易出现以下问题：

1. 边界不稳定
2. 过度按语义美感切分，而非按讲义可用性切分
3. 闲聊、纠错、过渡段被混入核心知识块
4. 后续对齐和验证困难

因此需要采用：

1. `候选切点 + 全局 LLM period 切分`
2. `period 内局部 LLM chunk 切分`
3. `规则校验与回修`

## 5. 数据对象设计

V1 先定义以下核心 schema。

### 5.1 SubtitleUnit

最小字幕单元。

- `subtitle_id`
- `start_ts`
- `end_ts`
- `text`
- `raw_index`

### 5.2 Period

教学主题级时间段。

- `period_id`
- `start_ts`
- `end_ts`
- `title`
- `teaching_goal`
- `topic_tags`
- `boundary_reason`
- `confidence`
- `subtitle_ids`

### 5.3 Chunk

讲义生成级内容块。

- `chunk_id`
- `period_id`
- `start_ts`
- `end_ts`
- `chunk_type`
- `micro_topic`
- `speaker_intent`
- `summary`
- `subtitle_ids`
- `depends_on`

推荐的 `chunk_type`：

1. `overview`
2. `definition`
3. `derivation_step`
4. `example`
5. `correction`
6. `qa_or_clarification`
7. `transition`
8. `summary`

### 5.4 SlideUnit

单页课件的视觉抽取结果。

- `slide_id`
- `page_index`
- `start_ts_optional`
- `end_ts_optional`
- `ocr_text`
- `vlm_summary`
- `visual_entities`
- `formula_notes`
- `slide_type`
- `confidence`

### 5.5 Alignment

PPT 页与字幕内容的对齐结果。

- `alignment_id`
- `slide_id`
- `target_type`
- `target_id`
- `score`
- `evidence`

### 5.6 StructuredLecture

基础结构化讲义对象。

- `lecture_id`
- `title`
- `periods`
- `chunks`
- `aligned_slides`
- `sections`
- `source_coverage`
- `generation_metadata`

## 6. LangGraph 工作流设计

V1 使用 `LangGraph` 实现，但将图节点分成两类：

1. `确定性处理节点`
2. `LLM/VLM 推理节点`

### 6.1 总体节点

1. `load_transcript`
2. `normalize_subtitles`
3. `propose_boundary_candidates`
4. `segment_periods`
5. `validate_periods`
6. `dispatch_periods`
7. `segment_chunks_for_period`
8. `validate_chunks`
9. `extract_slide_assets`
10. `understand_slides`
11. `align_slides_to_periods_or_chunks`
12. `draft_structured_lecture`
13. `validate_lecture`
14. `persist_artifacts`

### 6.2 节点职责

#### load_transcript

职责：

1. 读取字幕文件
2. 保留原始时间戳
3. 构建原始输入状态

#### normalize_subtitles

职责：

1. 将字幕转成 `SubtitleUnit`
2. 合并明显异常空白行
3. 保留可追溯原文

#### propose_boundary_candidates

职责：

1. 基于规则生成候选切点
2. 为全局 period 切分提供约束

候选切点可来自：

1. 长停顿
2. 显式过渡语句
3. 教学动作转移
4. 数学对象明显变化
5. `first/second/third case` 之类的结构线索

#### segment_periods

职责：

1. 使用大上下文 LLM 读取完整字幕
2. 基于候选切点输出 `Period`
3. 确保覆盖完整时间线

约束：

1. 禁止重叠
2. 优先使用候选切点
3. 少量允许微调
4. 强制输出结构化 JSON

#### validate_periods

职责：

1. 检查时长约束
2. 检查覆盖率
3. 检查过短 period
4. 必要时触发一次修复

#### dispatch_periods

职责：

1. 将 period 派发为并行子任务
2. 为后续 `chunk` 切分做 fan-out

#### segment_chunks_for_period

职责：

1. 只读取单个 period 内的字幕
2. 生成 `Chunk`
3. 给出 `chunk_type`、`summary` 和依赖关系

#### validate_chunks

职责：

1. 检查 chunk 粒度是否过粗或过细
2. 检查是否存在混合多个教学意图的 chunk
3. 检查依赖关系是否合理

#### extract_slide_assets

职责：

1. 读取 PPT/PDF
2. 解析页级文本、图片和页码
3. 尽量抽取时间范围

#### understand_slides

职责：

1. 对图片型 PPT 或板书截图做 VLM 理解
2. 输出 `SlideUnit`
3. 抽取标题、公式、图示和页面类型

说明：

1. 如果 PPT 本身可直接抽取文本，先走文本抽取。
2. 如果是图片型 PDF 或板书类页面，再使用 VLM。

#### align_slides_to_periods_or_chunks

职责：

1. 将 `SlideUnit` 对齐到 `period` 或 `chunk`
2. 优先使用时间戳
3. 缺少时间戳时改用语义对齐

对齐策略：

1. 时间对齐
2. OCR/VLM 摘要与 chunk 摘要的语义匹配
3. 顺序一致性约束

#### draft_structured_lecture

职责：

1. 基于 `Chunk + SlideUnit + Alignment` 生成基础讲义 sections
2. 保留引用和来源边界

#### validate_lecture

职责：

1. 检查 section 是否覆盖主要知识点
2. 检查术语是否统一
3. 检查是否存在明显跳步

#### persist_artifacts

职责：

1. 输出 JSON 中间件
2. 输出 markdown 讲义
3. 输出日志与调试信息

## 7. 模型使用策略

V1 不要求固定模型品牌，但要求角色明确。

### 7.1 大上下文 LLM

用于：

1. 全局 `period` 切分
2. period 级主题总结

要求：

1. 支持长上下文
2. 支持稳定结构化输出

### 7.2 普通 LLM

用于：

1. period 内 `chunk` 切分
2. 基础讲义 section 生成
3. 局部修复

### 7.3 VLM

用于：

1. 图片型 PPT 理解
2. 板书、公式、图示、手写内容抽取
3. 页面主题和页面类型识别

说明：

1. VLM 是视觉内容理解模块，不是主分段模块。
2. 分段仍以字幕时间线为主。

## 8. 实现阶段

### 阶段 0：Schema 与样例固化

目标：

1. 固化 `SubtitleUnit / Period / Chunk / SlideUnit / Alignment / StructuredLecture`
2. 选定一份样例数据作为主测试集

产出：

1. schema 定义
2. 样例输入输出
3. 基本目录结构

### 阶段 1：字幕分段主链路

目标：

1. 完成字幕读取与标准化
2. 完成 `period` 切分
3. 完成 `chunk` 切分
4. 完成规则校验

验收：

1. 给定一份字幕文件，能稳定输出完整 `period/chunk` 结果
2. 不依赖 PPT 也能工作

### 阶段 2：PPT/PDF 解析与 VLM 理解

目标：

1. 完成页级素材抽取
2. 对图片型 PDF 进行 VLM 视觉理解
3. 生成 `SlideUnit`

验收：

1. 每页课件至少有一个结构化摘要
2. 图片型页面可抽取公式或主题信息

### 阶段 3：对齐模块

目标：

1. 支持基于时间的直接对齐
2. 支持无时间戳 PPT 的语义对齐
3. 支持顺序一致性约束

验收：

1. 对齐结果可解释
2. 每个主要 chunk 至少能找到一组候选课件页

### 阶段 4：基础结构化讲义生成

目标：

1. 基于 `chunk + slide` 生成 section
2. 输出 markdown 讲义
3. 输出来源引用

验收：

1. 讲义结构和原课程主线一致
2. 主要知识点无明显遗漏
3. 每个 section 可追溯到字幕或课件页

### 阶段 5：质量验证与调参

目标：

1. 统计 period/chunk 粒度
2. 统计课件对齐命中情况
3. 调整 prompt 与规则

验收：

1. 分段稳定性提升
2. 讲义可读性达到可人工复核水平

## 9. 评估与验收标准

V1 至少关注以下指标：

1. `Coverage`
   字幕是否被完整覆盖。
2. `Non-overlap`
   `period/chunk` 是否无重叠。
3. `Granularity`
   chunk 粒度是否适中。
4. `Topic Coherence`
   每个 period 是否有明确主题。
5. `Alignment Usability`
   课件页对齐是否足够支持讲义生成。
6. `Traceability`
   讲义段落是否可追溯到字幕和课件页。

## 10. 风险与处理策略

### 10.1 字幕质量波动

风险：

1. 字幕有中英混杂
2. 有口头禅、纠错和噪声

处理：

1. 保留原文，但切分时显式识别 `transition/correction`
2. 不在标准化阶段过度清洗，避免信息损失

### 10.2 VLM 成本较高

风险：

1. 全页逐张调用成本高

处理：

1. 优先文本抽取
2. 只对图片型、公式型、低 OCR 质量页调用 VLM

### 10.3 全局 period 切分不稳定

风险：

1. 不同调用结果边界漂移

处理：

1. 引入候选切点约束
2. 输出边界理由与置信度
3. 失败时走一次修复而不是完全重切

### 10.4 无时间戳 PPT 对齐困难

风险：

1. 课件和讲解不同步

处理：

1. 以字幕为主
2. 使用 VLM 摘要和 chunk 摘要做语义匹配
3. 加入顺序一致性约束，避免乱序对齐

## 11. 近期落地清单

建议按以下顺序推进：

1. 完成 schema 定义
2. 搭出 `LangGraph` 骨架
3. 跑通“只输入字幕”的 `period/chunk` 主链路
4. 接入 PDF/PPT 解析
5. 接入 VLM 页面理解
6. 接入对齐模块
7. 输出第一版 markdown 讲义

## 12. V1 完成定义

满足以下条件即可认为 V1 完成：

1. 输入一份课堂字幕和一份 PPT/PDF
2. 系统能稳定生成 `period/chunk`
3. 系统能抽取课件视觉信息并完成基本对齐
4. 系统能输出一份基础结构化讲义 markdown
5. 讲义每个 section 均可追溯到原始字幕或课件页

到这个阶段，系统 A 的“基础结构化讲义生成”主链路就具备了后续接入 Generator-Verifier 和用户画像优化的条件。
