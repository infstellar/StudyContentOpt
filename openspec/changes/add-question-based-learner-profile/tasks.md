## 1. 课程梗概层

- [ ] 1.1 在 assembly 模型中新增稳定课程梗概对象，并让 `LearningMaterial` 新产物包含该字段。
- [ ] 1.2 将 `OverviewStrategy` 从默认教学策略注册表和 LLM-A 可选策略目录中抽离。
- [ ] 1.3 新增固定课程梗概生成节点，复用或迁移现有 overview prompt 生成学习目标、路线图、核心概念、重点难点和前置知识。
- [ ] 1.4 确保课程梗概生成失败时 System A 显式失败，不生成保守回退梗概。
- [ ] 1.5 将课程梗概写入渲染产物，并在 viewer DTO 中稳定返回；历史产物缺失时保持兼容。
- [ ] 1.6 添加课程梗概层测试，覆盖新产物必须包含梗概、梗概失败显式失败、默认策略注册不包含 `overview`、viewer 可读取梗概。

## 2. System B 基础结构

- [ ] 2.1 新建 `src/study_content_opt/system_b/` 包，并添加文件级中文 docstring。
- [ ] 2.2 定义 `QuestionAnchor`、`QuestionContextSnapshot`、`QuestionRecord`、`QuestionAnswer`、`QuestionAnalysis`、`LearnerProfile`、提交请求和服务响应模型。
- [ ] 2.3 为模型添加校验逻辑，确保问题文本、`material_key`、`material_id` 和 `material_fingerprint` 必填，并支持 section、fragment/cite、slide、interactive block 等锚点。

## 3. 文件存储

- [ ] 3.1 实现 `system_b.storage`，支持创建 `artifacts/system_b/` 数据目录。
- [ ] 3.2 实现问题记录 JSONL 追加写入和按 ID、`material_key`、`material_fingerprint` 读取。
- [ ] 3.3 实现问题分析 JSONL 追加写入和按问题/材料读取。
- [ ] 3.4 实现当前画像 JSON 存取，并按 `material_key + material_fingerprint` 隔离单用户画像。

## 4. 问题分析与画像汇总

- [ ] 4.1 在 `system_b.prompts` 中定义问题解答 prompt，要求基于课程梗概和材料上下文回答用户当前问题。
- [ ] 4.2 在 `system_b.prompts` 中定义单次问题分析 prompt，要求输出涉及知识点、可能卡住原因、可能缺少知识和建议解释方向。
- [ ] 4.3 在 `system_b.prompts` 中定义画像汇总 prompt，要求基于已有问题分析生成自然语言画像并引用证据问题。
- [ ] 4.4 实现问题解答和分析共用的上下文构建器，优先复用 `ArtifactMaterialService.load_viewer_material()` 获取 viewer material，并从中提取课程标题、课程梗概、当前 period 信息、当前 period 所有 sections、提问 section 和 fragment/cite 来源内容。
- [ ] 4.5 实现材料指纹生成逻辑，基于 `learning_material.json` 的规范化内容哈希生成稳定 `material_fingerprint`，避免 viewer DTO 展示字段变化影响指纹。
- [ ] 4.6 实现 `QuestionContextSnapshot` 构造与落盘，保证同步解答和异步分析都使用提问时冻结的上下文。
- [ ] 4.7 实现 `system_b.service.answer_question()`，保证原始问题和上下文快照先落盘，再同步生成并返回 `QuestionAnswer`。
- [ ] 4.8 实现 webapp 进程内轻量后台画像任务入口，在提交问题响应之后基于冻结快照异步生成 `QuestionAnalysis` 并更新 `LearnerProfile`，第一版不引入 Celery/RQ 等外部队列。
- [ ] 4.9 实现 LLM 分析成功路径，生成 `QuestionAnalysis` 并更新 `LearnerProfile`。
- [ ] 4.10 实现 LLM 解答或分析失败路径，保留问题记录和上下文快照，并返回明确解答失败或待分析状态。

## 5. Webapp API

- [ ] 5.1 在 `webapp.models` 中新增提交问题、问题响应和画像响应 DTO。
- [ ] 5.2 在 `webapp.main` 中创建 `system_b` 服务实例，并配置默认存储目录。
- [ ] 5.3 新增提交问题接口，调用 `system_b` 服务同步返回本次问题解答，不在响应中返回画像。
- [ ] 5.4 新增读取当前画像接口，按 `material_key` 读取当前 viewer material 指纹，并返回该产物版本下的单用户画像摘要、更新时间和证据问题 ID。
- [ ] 5.5 更新 viewer capabilities 或相关响应，使前端能识别后端支持提问能力。
- [ ] 5.6 确认 `system_b` 不注册 HTTP 路由，前端只通过 `webapp` 新增接口提交问题和读取画像。

## 6. 前端提问入口

- [ ] 6.1 在每个 section 的阅读区域提供提问入口，并提交 section 的 `InteractionContext`。
- [ ] 6.2 在点开的 fragment/cite 详情中提供提问入口，并同时提交所属 `section_id` 与 `cite_id` 或 fragment 来源标识。
- [ ] 6.3 提交问题时附带用户输入的问题文本，并在可用时附带选中文本或上下文摘录。
- [ ] 6.4 提交成功后给出轻量状态反馈，避免把第一版做成完整聊天窗口。

## 7. 测试

- [ ] 7.1 添加模型测试，覆盖 section 默认锚点、fragment/cite 锚点、非 section 锚点、材料指纹和上下文摘录保存。
- [ ] 7.2 添加存储测试，覆盖问题、上下文快照、分析和画像的写入与回读。
- [ ] 7.3 添加服务测试，覆盖提交问题同步返回解答且不返回画像。
- [ ] 7.4 添加服务测试，覆盖后台分析成功时画像更新且证据问题 ID 可追溯。
- [ ] 7.5 添加服务测试，覆盖解答失败或分析失败时原始问题记录和上下文快照仍被保存。
- [ ] 7.6 添加问题解答/分析上下文测试，覆盖课程梗概、period 全量 sections、提问 section 和 citation source 被纳入冻结快照。
- [ ] 7.7 添加服务测试，覆盖学习材料重新生成或指纹变化后，历史问题分析仍使用原快照且画像按新旧指纹隔离。
- [ ] 7.8 添加材料指纹测试，覆盖 `learning_material.json` 规范化哈希稳定性，并确认 viewer DTO 展示字段变化不影响指纹。
- [ ] 7.9 添加 webapp API 测试，覆盖提交问题、读取画像接口、提交问题不返回画像、画像后台任务不阻塞响应，并确认 `system_b` 没有直接 HTTP 端点。
- [ ] 7.10 添加前端测试，覆盖 section 提问入口和 fragment/cite 详情提问入口的 payload。
- [ ] 7.11 运行相关 Python 与前端测试，确认既有 viewer/material API 不受影响。
