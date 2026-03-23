# 最简渲染层实现方案

## 1. 背景

当前仓库的主线能力已经比较明确：

- `segmentation` 负责把字幕切成 `period` / `chunk`
- `slide_processing` 负责提取 slide、做 VLM 理解并挂到 `Period.slide_units`
- `assembly` 负责产出最终 `learning_material.json` 和 `learning_material.md`

也就是说，内容生成链路已经有了，当前缺的是一个“读产物”的渲染层，而不是一个新的内容生产层。

本次目标是先做一个最简单、但后续可扩展的渲染层，技术栈固定为：

- 后端：FastAPI
- 前端：Vue 3

核心要求：

- 能稳定加载并展示 `artifacts/courses_64570_1/learning_material.json` 这类产物
- 能较好支持 Markdown 中的 LaTeX 公式
- 能为部分字段做专用渲染，而不是把所有 JSON 都粗暴打印出来

## 2. 现状分析

### 2.1 当前项目结构的关键点

从仓库结构看，当前项目是一个以 Python 为主的离线生成系统：

- `src/study_content_opt/domain/models.py`
  定义了稳定领域模型，如 `Period`、`Chunk`、`SlideUnit`
- `src/study_content_opt/system_a/graphs/assembly/models.py`
  定义了渲染层真正要消费的 `LearningMaterial`
- `src/study_content_opt/system_a/graphs/assembly/nodes.py`
  当前只做了最简 Markdown 落盘：按 `before_all / within_period / after_all` 拼接 `sections`
- `artifacts/.../learning_material.json`
  是最重要的结构化产物
- `artifacts/.../learning_material.md`
  是当前的平铺阅读版本，可作为渲染效果对照

### 2.2 `learning_material.json` 的实际契约

当前样例的顶层字段包括：

- `material_id`
- `title`
- `content_core`
- `strategy_plan`
- `fragments`
- `sections`
- `source_coverage`
- `generation_metadata`

其中最关键的是两层：

1. `sections`
   这是“阅读主视图”的核心数据。每个 section 已经带有：
   - `placement`
   - `period_id`
   - `order`
   - `content`（Markdown）
   - `source_tag`
   - `content_type`

2. `content_core`
   这是“结构化辅助视图”的核心数据。特别是：
   - `periods`
   - `chunks`
   - `period.slide_units`

### 2.3 我对当前数据形态的判断

这个 JSON 不是纯 schema 页面，也不是纯 Markdown 文档，而是“结构化外壳 + Markdown 正文”的混合模型。

因此渲染层不应该走两条极端路线：

- 不能只渲染 `learning_material.md`
  因为这样会丢掉 `slide_units`、`source_coverage`、`generation_metadata` 等结构化信息
- 也不应该试图把所有 `section.content` 再完全拆回 schema
  因为当前 `content` 已经是成熟的 Markdown 内容，强拆会带来大量无意义工作

我认为最合适的方向是：

**以 JSON 为主，以 `section.content` 的 Markdown 渲染为正文，以结构化字段渲染为辅助面板和专用卡片。**

进一步说，前端最好只是一个 **thin viewer**：

- 负责展示
- 负责少量 UI 状态
- 不负责内容语义重组
- 不负责业务身份拼装
- 不负责交互上下文推导

这些逻辑更适合在后端 DTO 层完成。

## 3. 方案判断

### 3.1 为什么要做 JSON-first viewer

最简渲染层的主职责不是“重新排版 Markdown”，而是“让产物变得可读、可检查、可扩展”。

所以 MVP 应该优先解决这几个问题：

- 能读 JSON
- 能分 period 展示 sections
- 能显示 slide 缩略图和关键信息
- 能显示公式
- 能给后续特殊渲染预留插槽

这比直接把 `.md` 文件塞进一个 Markdown 预览器更符合当前项目结构。

### 3.2 LaTeX 渲染怎么选

我倾向于采用：

- **MVP 默认：官方 `mathjax` + Vue 3 自封装适配层**
- **具体组件：MathJax 4 `tex-mml-chtml`**

原因如下：

1. 当前样例里的公式以工程制图中的简单表达为主，如：
   - `\(\varnothing 3.0\)`
   - `\(\pm 0.05\)`
   - `\[ ... \]`
   但用户已经明确希望尽可能多地支持公式，因此方案应直接向 MathJax 靠拢
2. MathJax 官方文档明确支持动态内容重新 typeset，这和 Vue 组件更新模型天然匹配
3. 官方 `tex-mml-chtml` 组合组件同时覆盖 TeX 和 MathML，兼容面更宽，适合作为课程阅读产品的默认基座
4. Vue 3 社区 wrapper 存在，但整体都比较小众，不适合做长期核心依赖

### 3.3 组件选型判断

我建议前端正文预览优先使用现成 Vue 3 组件：

- `md-editor-v3` 的 `MdPreview`

原因：

- 它是 Vue 3 原生生态，适合做只读预览
- 它能省掉一层手写 Markdown 预览器的工作
- 未来要加目录、代码高亮、滚动定位时，扩展成本较低

但 **MathJax 不建议依赖第三方 Vue wrapper 作为核心基础设施**。更合适的做法是：

- 直接使用官方 `mathjax` 包
- 在前端内部自建一个很薄的 `useMathJax()` composable
- 再封装 `MathJaxContent.vue` / `FormulaBlock.vue`

这样做的好处是：

- 不被小众 wrapper 的生命周期绑架
- 可以直接跟随 MathJax 官方升级
- 更容易控制动态渲染、错误处理和性能策略
- 后续如果要在提问区、评论区、草稿输入区复用公式能力，也不需要绕过第三方封装

### 3.4 Vue 3 侧具体选型结论

我查了当前能直接用于 Vue 的几个候选：

- 官方 `mathjax`
- `vue-mathjax-next`
- `mathjax-vue`
- `@latex2js/vue`
- `@dongivan/mathjax-vuewer`

结论是：

- 如果看整体流行度和可信度，最强的是官方 `mathjax`
- 如果只看 Vue 3 wrapper，`vue-mathjax-next` 相对最活跃，但体量仍然很小
- 其他 wrapper 的下载量和维护活跃度更弱，不适合作为核心基础依赖

因此这里的最终决策是：

- **选型：官方 `mathjax`**
- **Vue 3 接入方式：项目内自封装**
- **MathJax 组件：`tex-mml-chtml`**
- **动态内容更新：统一调用 `MathJax.typesetPromise()`**

## 4. 总体架构

### 4.1 目标形态

```text
learning_material.json
    ↓
FastAPI 读取本地产物 + 规范化路径 + 组装 viewer DTO + 暴露 API
    ↓
Vue 3 请求 API，按 period / section / slide 渲染
    ↓
正文看 Markdown，侧边看结构化字段，特殊字段走专用组件
```

### 4.1.1 前后端分工原则

这里建议明确采用偏 BFF 的思路：

- 后端负责把原始产物整理成“前端可直接渲染”的 viewer DTO
- 前端负责把 DTO 稳定展示出来

也就是说，前端不应该承担这些工作：

- 自己重新归组 `sections`
- 自己从 `source_tag` 推断复杂展示策略
- 自己拼接 `slide_instance_id`
- 自己推导提问/反馈的上下文对象
- 自己决定某个 section 是否默认折叠、是否进入调试区

这些都应该由后端显式给出。

### 4.2 后端职责

FastAPI 不负责“重新生成内容”，但要按“读 API + 写 API”双向能力来设计，只是在 MVP 阶段先把写路径留空。

当前后端职责分四类：

1. 产物索引
   扫描 `artifacts/**/learning_material.json`

2. 数据适配
   把本地 JSON 转成更适合前端消费的 DTO

3. 静态资源代理
   把 `image_path` 这类本地路径转成浏览器可访问 URL

4. 交互入口预留
   为后续“用户提问 / 收藏 / 反馈 / 批注 / 阅读状态”保留独立路由层

其中最关键的是 **DTO 适配职责**。后端不是简单透传 JSON，而是要输出一个 viewer-friendly contract。

### 4.3 前端职责

Vue 3 不直接理解文件系统路径，只消费 API 返回的数据，并负责：

- 页面路由
- 列表与详情展示
- Markdown + LaTeX 渲染
- slide / coverage / metadata 的专用渲染
- 用户交互请求的提交与状态回显

前端应尽量只保留两类状态：

1. 纯 UI 状态
   - 当前 period
   - 当前选中的 `slide_instance_id`
   - 面板展开/折叠
   - 滚动位置

2. 交互输入状态
   - 提问输入框内容
   - 反馈表单内容

前端不应保存或计算这些“业务派生状态”：

- 哪些 section 该分到哪里
- 某个 slide 用什么 renderer
- 某个 block 的交互定位 payload 长什么样
- 某个 period 是否应默认展开 slide 面板

## 5. 工程组织原则

目录和模块拆分不在这份文档里写太细，只保留几个原则：

- 后端保留独立的 webapp/BFF 层，不与内容生成主链路混写
- 前端保留独立工程，不污染当前 Python 项目依赖
- 读材料能力与写交互能力分层组织，不混成一个“大而全”的接口模块
- 未来即使前端需要由 FastAPI 托管，也不改变上述分层原则

## 6. 后端设计

### 6.1 最小 API

这里不锁死具体接口清单，只保留接口设计原则：

- 读接口负责材料列表、材料详情和静态资源访问
- 写接口负责提问、反馈、批注、阅读状态等交互能力
- 读写分离
- 资源访问与业务交互分离
- 后续新能力优先扩展写接口，而不是不断膨胀材料详情接口

### 6.2 为什么后端要做 DTO 适配

原始 JSON 里有很多本地路径字段，例如：

- `source_path`
- `image_path`

这些字段浏览器不能直接使用。

所以后端需要在读取 JSON 后补一层 viewer DTO，例如给每个 slide 增加：

- `slide_instance_id`
- `image_url`
- `pdf_url`（可选）
- `has_formula`
- `has_visual_entities`

对于 section 和 period，也建议后端直接补足 viewer 字段，例如：

- `renderer_type`
- `display_title`
- `default_collapsed`
- `interaction_context`
- `debug_payload_available`

同时建议在后端就把 sections 机械归组好，前端直接拿：

- `before_all_sections`
- `periods[].sections`
- `after_all_sections`

这样前端会更薄。

这里要特别强调一条身份设计原则：

- `slide_id` 是**物理 slide 标识**
- `slide_instance_id` 是**viewer 挂载实例标识**

两者不能混用。

推荐做法是后端 DTO 直接生成 `slide_instance_id`，前端只把它视为 opaque id 来消费，不负责自己拼装。

因此一个 slide DTO 至少应包含：

- `slide_instance_id`
- `period_id`
- `slide_id`
- `page_index`
- `image_url`

其中：

- `slide_instance_id` 用于前端 `:key`、选中态、展开态、缓存键、URL 定位、交互定位
- `slide_id` / `page_index` / `image_url` 用于表示“这是哪一张物理页”

推荐进一步把“怎么渲染”也后移到 DTO：

- 后端给出渲染提示
- 前端按提示选择合适 renderer
- 未命中时回退到默认 Markdown 渲染

这样可以避免前端不断堆叠内容语义判断。

另外，返回结构里建议显式保留一些版本与能力信息，例如：

- `api_version`
- `material_key`
- `capabilities`

其中 `capabilities` 可用于告诉前端：

- 当前是否支持提问
- 当前是否支持反馈
- 当前是否支持批注

这样前后端都更容易演进。

### 6.3 后端的边界原则

后端不要做这些事：

- 不重新改写 `section.content`
- 不解析 Markdown 结构做语义判断
- 不根据公式内容决定教学含义
- 不把“提问”逻辑和“材料读取”逻辑硬写在同一个 service 里

但后端应该做这些事：

- 归组和排序
- 生成 viewer 实例身份
- 给出 renderer hint
- 给出默认折叠/展开 hint
- 生成标准化交互上下文

后端只负责“让数据可访问、可消费、路径正确”。

## 7. 前端设计

这层只保留高层原则，不展开组件拆分细节。

### 7.1 页面原则

前端页面需要同时承载三类内容：

- 正文阅读
- 结构化辅助信息
- 未来交互入口

但前端仍然应保持“薄”：

- 负责展示
- 负责 UI 状态
- 负责用户输入
- 不负责内容重组
- 不负责身份拼装
- 不负责交互上下文推导

### 7.2 前端状态原则

前端本地状态应该尽量保持简单，只保存：

- 当前阅读位置
- 当前选中对象
- 面板展开/折叠
- 滚动和局部 UI 状态
- 用户输入内容

特别是 slide 相关状态，应该统一基于 `slide_instance_id`，而不是 `slide_id`。

## 8. 特殊渲染策略

### 8.1 第一层：通用渲染

所有 section 默认都可以走：

- 一个标题容器
- 一段 Markdown 正文

这保证即使未来新增 `source_tag`，页面也不会崩。

### 8.2 第二层：按 `source_tag` 特化

当前样例里已经稳定出现的 `source_tag` 是：

- `raw_material_restatement`

所以第一个专用 renderer 应该就是它。

建议表现形式：

- 渲染成“原始资料重述卡片”
- 对 blockquote 做更明显的引用样式
- 把 `字幕逐条解说` / `PPT 逐页解说` / `Omissions 说明` 用卡片分组

这类 section 很适合做成“可折叠的追溯面板”，因为它信息量大，但并不是每次阅读都要展开。

但是否默认折叠，不建议前端靠 `source_tag` 自己猜，建议由后端直接给：

- 默认展示提示

### 8.3 第三层：按字段特化

对 `content_core.periods[].slide_units` 建议直接做专用渲染，不要只打印 JSON。

这里也只保留原则：

- slide 需要作为专门信息卡片展示
- 既展示物理页信息，也展示阅读上下文信息
- 公式、图片、摘要、标签等结构化字段应有专门表现方式
- 不建议前端把它当普通 JSON 文本打印

### 8.4 第四层：调试信息特化

这些字段更适合放到“调试/检查”区域：

- `strategy_plan`
- `fragments`
- `source_coverage`
- `generation_metadata`
- `chunks`

我的建议是：

- 默认页面只展示 `source_coverage` 和 `generation_metadata`
- `strategy_plan` / `fragments` / `chunks` 放在“开发者视图”开关里

这样既不打扰普通阅读，也方便后续排查生成问题。

### 8.5 第五层：交互能力预留

前端后续会发送数据回后端，因此从第一版开始就要留好交互区块，但不必在 MVP 就做完整聊天能力。

建议只预留交互入口和交互上下文，不在本阶段写死具体产品形态。

原则上：

- 前端发起交互时应附带标准化上下文
- 上下文应由后端 DTO 给出
- 前端只负责回传与补充用户输入

## 9. Markdown 与公式渲染方案

### 9.1 MVP 方案

正文 `section.content` 使用：

- Vue 3 预览组件：`MdPreview`
- 公式引擎：官方 `mathjax`
- 组合组件：`tex-mml-chtml`

结构化公式字段也应走同一套 MathJax 能力。

这样做的好处是：

- section 正文和结构化公式字段都能统一走一层公式能力
- `\require`、自动扩展、MathML 等复杂场景更容易兼容
- 对动态内容可以统一通过 `MathJax.typesetPromise()` 重排
- 未来提问区、评论区、草稿预览区都能复用同一套能力

### 9.2 建议支持的公式分隔符

MVP 至少支持：

- `$...$`
- `$$...$$`
- `\(...\)`
- `\[...\]`
- TeX 环境与 MathML 输入

这是因为当前样例里已经出现了 `\(...\)` 和 `\[...\]`。

### 9.3 公式失败的降级策略

不要让单个公式渲染失败拖垮整页。

建议：

- 单公式渲染失败时，退回等宽文本展示原始字符串
- 在开发者视图中标记 `render_error`
- 不影响其他 section

### 9.4 MathJax 使用原则

MathJax 能力应集中封装，不要散落在业务组件里直接调用。

核心原则是：

- 统一加载
- 统一 typeset
- 统一错误处理
- 统一复用到正文与结构化公式区域

## 9.5 DTO 原则

为了贯彻“薄前端”原则，API 返回应更接近页面结构，而不是原始 `LearningMaterial` 的直接镜像。

只保留几个核心原则：

- 后端返回 viewer-friendly DTO
- 页面布局所需的归组结果由后端给出
- 渲染提示信息由后端给出
- 交互上下文由后端给出
- 前端只做遍历、选择与展示

## 10. MVP 范围

### 10.1 本阶段要做

- 能扫描并展示 `artifacts` 下的学习材料
- 能打开单个 `learning_material.json`
- 能按 period 阅读 sections
- 能显示 slide 缩略图和摘要
- 能渲染 Markdown 中的公式
- 能显示 coverage / metadata
- 能对 `raw_material_restatement` 做专用样式
- 能为未来提问接口保留前后端结构

### 10.2 本阶段不做

- 编辑能力
- 多人协作
- 数据库存储
- 复杂检索
- 细粒度批注
- 真正的问答工作流
- PDF 页内联高亮定位
- 所有 `content_type` 的专用 renderer

## 11. 实现顺序建议

### Phase 1：后端打通

- 打通材料读取
- 打通 viewer DTO 组装
- 打通资源访问
- 预留交互能力分层
- 跑通样例 `artifacts/courses_64570_1/learning_material.json`

### Phase 2：前端基础阅读页

- 搭 Vue 3 + Vite
- 做基础阅读页
- 做正文与辅助区展示
- 做 MathJax 加载与动态 typeset

### Phase 3：结构化辅助区

- 接入 slide panel
- 接入 coverage / metadata
- 做 `formula_notes` 专用渲染

### Phase 4：特殊渲染

- 增加典型特殊渲染
- 增加开发者视图
- 补充错误态与空态
- 预留交互入口

## 12. 风险与注意点

### 12.1 路径问题

`image_path` 和 `source_path` 当前是本地文件系统路径，前端不能直接用，必须由 FastAPI 接管。

### 12.2 原始 Markdown 里可能继续演化

当前 `section.content` 的 Markdown 结构并不是稳定 schema，因此不要在前端写死“第一个 `####` 就是什么语义”这类规则。真正稳定的判断应该优先用：

- `source_tag`
- `content_type`
- `period_id`

### 12.3 `source_tag` 目前还不够丰富

样例里大部分 section 的 `source_tag` 仍然是 `null`。所以 MVP 不能把特殊渲染完全建立在 `source_tag` 完备的前提上，必须保留“通用 Markdown 回退”。

### 12.4 公式渲染不要散落在业务层

如果把 MathJax 调用散落到很多组件里，后面维护会很痛。因此从一开始就应把公式渲染能力集中封装。

### 12.5 交互接口不要和材料接口耦合

后面一旦加入提问、反馈、批注、阅读状态，写路径会明显多起来。因此从第一版开始就应该分成：

- `materials` 只管读
- `interactions` 只管写和查询交互结果

不要把所有接口都塞进同一个 router。

### 12.6 不要把 `slide_id` 当 viewer 实例主键

`slide_id` 只适合描述“这是哪一张物理页”，不适合直接作为前端 viewer 的实例主键。

如果直接拿它做：

- Vue `:key`
- `selectedSlideId`
- 本地缓存键
- 交互定位键

那么在跨 period 切换、局部复用、状态恢复和交互回传时都会出现歧义或串态。

因此必须明确分层：

- `slide_id` = 物理页身份
- `slide_instance_id` = 阅读上下文中的挂载身份

## 13. 我的结论

我对这个渲染层的建议是：

- 不要先做“把 Markdown 渲染出来”这么薄的一层
- 也不要一开始就做成复杂的 schema-driven 教学前端
- 最合适的是先做一个 **JSON-first 的学习材料 viewer**

它的中心是：

- `sections` 负责正文阅读
- `content_core` 负责结构化辅助信息
- FastAPI 负责路径适配、资产暴露和交互 API 预留
- Vue 3 负责阅读体验、MathJax 渲染和特殊渲染插槽

如果按这个方向走，后续无论是扩展更多 `source_tag`、接入调试能力，还是把 viewer 逐步升级成真正的课程阅读产品，都会比较顺。

## 14. 参考选型说明

以下资料支持本方案中的公式渲染判断：

- `md-editor-v3` 官方仓库：适合 Vue 3 预览场景，可作为正文 Markdown 预览组件  
  https://github.com/imzbf/md-editor-v3
- MathJax 官方 npm 包：当前 npm 周下载量约 61k，最近发布时间为 2026-02-19，是最主流也最可信的基础依赖  
  https://www.npmjs.com/package/mathjax
- MathJax 官方文档 `Typesetting Mathematics`：明确给出了动态内容场景下 `MathJax.typeset()` 与 `MathJax.typesetPromise()` 的用法  
  https://docs.mathjax.org/en/stable/web/typeset.html
- MathJax 官方文档 `Combined Components`：说明了 `tex-chtml`、`tex-mml-chtml` 等组合组件的职责，其中 `tex-mml-chtml` 适合同时支持 TeX 与 MathML  
  https://docs.mathjax.org/en/stable/web/components/combined.html
- `vue-mathjax-next`：我查到的 Vue 3 wrapper 中相对更活跃、下载量也更高的一个，但量级仍明显小于官方 `mathjax`，更适合作为参考而不是核心依赖  
  https://www.npmjs.com/package/vue-mathjax-next
