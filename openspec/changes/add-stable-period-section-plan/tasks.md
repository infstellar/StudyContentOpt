## 1. 数据模型与结构化契约

- [x] 1.1 新增 `PeriodSectionPlan`、`PlannedSection`、`SectionContribution`、`AdaptivePeriodBlock` 等后端领域模型，并补充中文 docstring。
- [x] 1.2 新增 section planner、section contribution 和 adaptive block 的结构化输出 schema，覆盖受控 `section_role`、`contribution_role` 和 `placement` 字段。
- [x] 1.3 扩展 `LearningMaterial` 产物结构，使新字段可选落盘，并保持历史 `learning_material.json` 兼容。
- [x] 1.4 为 viewer/BFF DTO 增加可选 section plan 与 adaptive block 字段，确保旧产物缺失字段时使用默认空值。

## 2. Section Planning 链路

- [x] 2.1 新增 period section planning prompt，要求按学习目标、推理步骤或解题阶段划分 base sections，并输出来源范围与划分依据。
- [x] 2.2 新增 `build_period_section_plan` assembly 节点，在普通策略执行前为每个 period 生成 section plan。
- [x] 2.3 将 section plan 接入 assembly graph 顺序，确保策略执行上下文可读取当前 period 的 planned sections。
- [x] 2.4 增加 section plan 校验：合法 period id、稳定 section id、顺序唯一、来源 id 属于当前 period、section 数量异常时记录 validation issue。

## 3. 策略填充改造

- [x] 3.1 扩展 single-period 策略上下文，加入当前 period 的 section plan。
- [x] 3.2 将核心正文策略迁移为 section-scoped contribution 输出，确保每条 contribution 绑定目标 `section_id` 和 provenance。
- [x] 3.3 将 `rhetorical_question` 策略迁移为按需填充，不要求为每个 section 都生成追问内容。
- [x] 3.4 将 `intuitive_explanation`、`multi_perspective` 等主线补充策略迁移或接入 section contribution 兼容适配器，未适配路径需记录 generation warning。
- [x] 3.5 将 `faq`、`quiz`、`drawing_explanation` 等交互型策略接入 adaptive/interactive block 通道，并声明 `interaction_type` 与 placement。
- [x] 3.6 为 strategy contribution 与 adaptive block 的 provenance 校验补充测试，覆盖未知 subtitle/slide id 被过滤并记录问题。

## 4. Section 内组合与 Adaptive Block

- [x] 4.1 将 period 级 within-period composition 拆为 section 级 composition，每次只组合一个 planned section 与其 contributions。
- [x] 4.2 确保 composer 不新增、删除、合并或重排 base sections；无法归属的 contribution 进入 validation issue 或 adaptive block 候选。
- [x] 4.3 在最终 `ComposedSection` 中保留对应 planned section 标识和 contribution/fragment 来源链路。
- [x] 4.4 新增 adaptive block 基础数据通道，支持 `inside_section`、`between_sections`、`period_supplement` 和 `derived_section` placement，以及交互型 block 的 `interaction_type`。
- [x] 4.5 确保 derived section 与 base section 可区分，且不得混入 base section plan 列表。

## 5. Viewer 与前端展示

- [x] 5.1 扩展 webapp service，将 section plan 元数据和 adaptive blocks 透传到 period DTO。
- [x] 5.2 更新前端类型定义，兼容新字段缺失的历史产物。
- [x] 5.3 在 reader 中展示 base section 的最终 sections，并按 placement 渲染 adaptive blocks；`derived_section` 可内联展示为 section-like block，但必须保留 derived 标记。
- [x] 5.4 确认 cite 弹窗、slide 侧栏、section 提问、文本润色和绘图解释按钮在新结构下仍可用。

## 6. 测试与验证

- [x] 6.1 增加 section planner 单元测试，覆盖 section role、来源范围、边界依据和非法来源过滤。
- [x] 6.2 增加策略填充测试，覆盖策略可跳过 section、contribution 绑定 section、未适配策略兼容 warning。
- [x] 6.3 增加 composition 测试，覆盖长 period 不被压成单个 section、composer 不重切 base section、final section 回指 planned section。
- [x] 6.4 增加 adaptive block DTO 和 viewer service 测试，覆盖三类非 derived placement、交互型 `interaction_type` 与 derived section 区分。
- [x] 6.5 使用当前最新一次有效运行生成的 artifacts 验证新产物；不得直接复用旧产物作为新结构验证依据。
- [x] 6.6 执行浏览器验证前运行 `./run_dev_stack_in_tmux.sh --no-attach` 重启前后端联调环境。
- [x] 6.7 浏览器验证包含 section plan 的新产物：period 阅读流、adaptive blocks、cite 弹窗、slide 侧栏和 section 操作均正常。
- [x] 6.8 浏览器验证历史产物：缺失 section plan/adaptive blocks 时页面仍可打开且阅读流正常。
- [x] 6.9 运行后端与前端相关自动化测试，并记录无法运行的测试及原因。
