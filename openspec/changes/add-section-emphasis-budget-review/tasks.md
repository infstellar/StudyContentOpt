## 1. 数据模型与 Schema

- [ ] 1.1 在 assembly models 中新增 `SectionEmphasisReview`、`PeriodSectionEmphasisPlan` 及必要 warning/夹断字段，并为新增类补充中文 docstring
- [ ] 1.2 在 LLM schemas 中新增 `LLMSectionEmphasisReviewItem`、`LLMPeriodSectionEmphasisReviewResponse`，约束枚举字段和策略名列表
- [ ] 1.3 扩展 `LearningMaterial` 和 graph state，使 `period_section_emphasis_plans` 可选落盘且历史产物缺字段时兼容读取
- [ ] 1.4 增加 review lookup / normalization helper，按 `period_id`、`section_id` 建立稳定索引并忽略未知 section

## 2. Review Prompt 与节点

- [ ] 2.1 新增 `build_period_section_emphasis_review_prompt()`，输入 period 摘要、chunk 摘要、section plan、来源范围、validation issue 和全局老师侧重点
- [ ] 2.2 Prompt 明确区分“顺手提及”和“反复推进的重点”，并声明字幕数量和时长只能作为辅助信号
- [ ] 2.3 新增 `review_period_section_emphasis` 节点，使用 operation_name `period_section_emphasis_review` 逐 period 调用 LLM
- [ ] 2.4 在 graph builder 中将 review 节点插入 `build_period_section_plan` 之后、策略执行之前
- [ ] 2.5 对 LLM 响应执行归一化，确保每个 planned section 都有 review；缺失项使用保守默认值并记录 warning

## 3. 保守兜底与预算夹断

- [ ] 3.1 实现无合法字幕/slide 来源时的证据强度和展开预算降级
- [ ] 3.2 实现行政事务、闲聊、等待、转场等低信息 section 的保守预算夹断
- [ ] 3.3 实现 section plan validation issue 与高预算冲突时的 warning 和预算降级
- [ ] 3.4 确保兜底规则只能降低越界预算，不会把弱证据 section 提升为高预算

## 4. 策略执行约束

- [ ] 4.1 将 section emphasis review 透传到 single-period strategy context
- [ ] 4.2 更新核心文本策略 prompt，使策略只为允许 section 生成 contribution，并遵守 `full`、`normal`、`concise`、`one_paragraph`、`skip` 预算语义
- [ ] 4.3 更新视觉策略和 raw material restatement 兼容路径，至少不得为 `skip` 或禁止策略 section 产出有效 contribution
- [ ] 4.4 对未适配策略保留兼容路径，但必须记录未完全遵守 review 约束的 warning

## 5. Composer 前过滤与落盘

- [ ] 5.1 在 section contribution 进入 composer 前增加过滤器，处理不在允许策略、命中禁止策略或违反预算的 contribution
- [ ] 5.2 对 `one_paragraph` 和 `concise` section 限制多策略堆叠，优先保留 statement/必要澄清类 contribution
- [ ] 5.3 对 `skip` section 丢弃主正文 contribution，并保留诊断 warning
- [ ] 5.4 将过滤结果、夹断 warning 和 review 结果写入最终 `learning_material.json`
- [ ] 5.5 确认 viewer 主阅读流和历史产物读取不依赖新字段

## 6. LLM 路由配置

- [ ] 6.1 在 `config/llm_route_chains.yaml` 中新增 `period_section_emphasis_review` 路由
- [ ] 6.2 在 `config/llm_route_chains.example.yaml` 中同步新增 `period_section_emphasis_review` 示例路由
- [ ] 6.3 检查代码中新增 LLM 调用点只使用 `period_section_emphasis_review`，没有遗漏或拼写不一致的 operation_name

## 7. 测试与验证

- [ ] 7.1 增加 schema/model 单元测试，覆盖枚举归一化、未知策略忽略、缺失 review 的保守默认值
- [ ] 7.2 增加 prompt 单元测试，确认 prompt 包含顺手提及、反复强调、低信息内容和非机械时长判断规则
- [ ] 7.3 增加兜底规则测试，覆盖无来源、低信息 chunk、validation issue 与高预算冲突
- [ ] 7.4 增加 contribution 过滤测试，覆盖 disallowed strategy、skip、one_paragraph 和多策略堆叠
- [ ] 7.5 增加 `courses/64598` 风格回归测试，确认弱证据课堂片段不会被多个展开型策略扩写
- [ ] 7.6 增加高价值主线 section 回归测试，确认推导、例题或关键对比不会被误删必要 contribution
- [ ] 7.7 运行相关 assembly 测试和 OpenSpec 校验，记录验证命令与结果
