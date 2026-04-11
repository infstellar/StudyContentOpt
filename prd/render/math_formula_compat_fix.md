# PRD: 学习材料公式渲染兼容修复

## 1. 背景

当前 `artifacts/courses_64598_1` 中的 `极坐标与柱坐标运动学` section 存在公式渲染失败问题。
排查后发现问题并非单一前端缺陷，而是“生成格式”和“渲染约束”之间存在系统性不兼容：

- 一部分展示公式被输出成了 fenced code block，例如 ````markdown ... ``` ````。
- viewer 的 Markdown 渲染链只会保护 `\(...\)`、`\[...\]`、`$$...$$`、`$...$` 这类数学定界符。
- MathJax 被配置为跳过 `pre` 与 `code` 标签，因此 code fence 内公式不会被 typeset。
- 个别 section / fragment 还混入了控制字符 `\x07`，导致正文中出现异常字符。

这意味着如果只修当前单个产物，问题仍会在后续产物生成中重复出现；如果只修前端展示，原始数据仍然是脏的。

## 2. 问题定义

### 2.1 当前问题

- 纯公式 fenced block 被当作代码块渲染，无法被 MathJax 识别。
- 历史产物中的控制字符会污染正文与 cite 来源内容。
- 裸 TeX 若不加数学定界符，又容易被 Markdown 下划线、转义规则破坏。

### 2.2 根因

- LLM 生成链路没有明确、稳定地约束公式输出格式。
- assembly 阶段没有对 Markdown 产物做确定性清洗。
- viewer 对历史产物缺少窄范围兼容。

## 3. 目标

- 让新生成产物中的展示公式稳定以 MathJax 可渲染格式输出。
- 让历史产物中的“纯公式 code fence”在 viewer 中也能被正确显示。
- 清除会污染阅读体验的控制字符。
- 保持对真实代码块的保守态度，避免误把示例代码转换为公式。

## 4. 非目标

- 不尝试把任意 Markdown 代码块都交给 MathJax 渲染。
- 不修改 MathJax 的 `skipHtmlTags` 策略去全量扫描 `pre/code`。
- 不引入完整的 Markdown AST 重写器或新的富文本存储格式。
- 不处理所有可能的 TeX 非法写法，只修复当前高频、可确定的两类问题。

## 5. 用户价值

- 学生阅读极坐标、柱坐标、刚体运动等高公式密度内容时，能直接看到正确公式，而不是代码块。
- 维护者不再需要为单个课程手工修公式格式。
- 历史产物无需重跑整条生成链，也能在 viewer 中得到正确显示。

## 6. 方案概述

采用“两层修复 + 一层兜底”的方案：

1. 生成端规范化
   - 在 assembly 阶段新增共享 Markdown 规范化工具。
   - 清除非法控制字符。
   - 将“纯公式 fenced block”自动改写为 `\[...\]` 展示公式。
   - 在策略片段分配 cite id 时先清洗 fragment，保证后续 LLM-B、JSON 落盘和 cite 来源详情都基于同一份规范化内容。
   - 在组合 section 时再次清洗 `content_with_cite`，确保 LLM-B 若重新引入 fenced formula，也会在入库前被修正。

2. 历史产物兼容
   - webapp 在构造 viewer DTO 时，对 section 正文和 fragment 来源详情执行同样的规范化。
   - 这样旧 `learning_material.json` 无需重跑，也能在 API 层输出干净内容。

3. 前端窄兜底
   - 在 `MarkdownContent.vue` 中保留一层与后端一致的保守修复逻辑。
   - 仅对“几乎可以确定是纯公式”的 fenced block 做改写，继续保留普通代码块。

## 7. 详细需求

### 7.1 Markdown 规范化规则

- 删除 `\x00-\x08`、`\x0b`、`\x0c`、`\x0e-\x1f` 范围内的控制字符。
- 仅当 fenced block 满足以下条件时，才将其视为展示公式：
  - 语言标签为 `markdown`、`tex`、`latex` 或空。
  - 至少包含一个 TeX 命令，例如 `\dot`、`\mathbf`、`\theta`。
  - 不包含 cite 标记、自然语言中文字符或新的代码围栏。
  - 每一行都符合保守的公式字符集。
- 命中的 fenced block 要改写为：

```text
\[
...
\]
```

### 7.2 Prompt 约束

- 在策略执行 prompt 中明确要求：
  - 涉及公式时必须使用 MathJax 定界符。
  - 禁止把公式写进 fenced code block。
- 在 LLM-B 结构润色 prompt 中重复该要求，降低模型回退到 code fence 的概率。

### 7.3 历史兼容范围

- 兼容范围包括：
  - `section.content`
  - `section.content_with_cite`
  - `fragment.content`
  - cite 来源弹窗依赖的 `preview_text` / `full_text`

## 8. 实现位置

- 后端共享清洗模块：
  - `src/study_content_opt/system_a/graphs/assembly/markdown_normalization.py`
- 生成端接入点：
  - `src/study_content_opt/system_a/graphs/assembly/nodes.py`
  - `src/study_content_opt/system_a/graphs/assembly/composition.py`
  - `src/study_content_opt/system_a/graphs/assembly/prompts.py`
- 历史产物兼容：
  - `src/study_content_opt/webapp/service.py`
- 前端兜底：
  - `frontend/render-basic/src/components/MarkdownContent.vue`

## 9. 验收标准

- 新生成的纯公式 fenced block 在入库前会被转换成 `\[...\]`。
- viewer 读取历史产物时，不再把上述公式显示成代码块。
- 控制字符不会出现在正文和 cite 来源详情中。
- 普通代码块，例如 `python` 示例，不应被误转换。
- 前端构建通过。
- 相关后端测试通过。

## 10. 验证方式

- 单元测试验证：
  - 纯公式 fenced block 会被转换。
  - 普通代码块不会被误伤。
  - LLM-B 输出中的 fenced formula 在 section 入库前被修正。
  - webapp API 能兼容历史产物中的脏数据。
- 工程验证：
  - `frontend/render-basic` 执行 `npm run build` 成功。
  - Python 测试在禁用外部 pytest 插件自动加载的条件下通过目标用例。

## 11. 风险与缓解

- 风险：公式块识别过宽，误伤真实代码示例。
  - 缓解：采用保守启发式，只接受高度像 TeX 的 fenced block。
- 风险：历史产物 API 侧清洗后，与旧 `citation_spans` 的字符位置可能不完全一致。
  - 缓解：当前 viewer 主渲染依赖 `content_with_cite`，不依赖 `citation_spans` 做主流程渲染；新产物会在生成期完成清洗，从源头避免该偏差。
- 风险：LLM 仍可能继续产出不规范公式格式。
  - 缓解：Prompt 约束和确定性清洗同时存在，形成双保险。
