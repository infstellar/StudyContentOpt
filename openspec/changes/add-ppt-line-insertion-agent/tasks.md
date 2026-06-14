## 1. 路由与数据模型

- [x] 1.1 在 `config/llm_route_chains.yaml` 和 `config/llm_route_chains.example.yaml` 中新增 `ppt_line_insertion` 路由配置，默认使用 `provider: openai`、`model: gpt-5.5`
- [x] 1.2 在 `AppSettings` 和 `.env.example` 中新增公开资源 URL 前缀配置，建议字段为 `public_asset_base_url`、环境变量为 `SCO_PUBLIC_ASSET_BASE_URL`
- [x] 1.3 定义 PPT 插入 LLM structured output schema，覆盖 operation、target、match、Markdown payload、slide URL 和可诊断 reason
- [x] 1.4 定义 System A 内部的 period PPT 插入上下文模型，包含最终 line snapshot、候选 slide 摘要、slide 类型、视觉类型和可访问图片 URL
- [x] 1.5 实现 slide 图片 URL 拼接函数，优先使用 `SCO_PUBLIC_ASSET_BASE_URL` 拼接绝对 URL，本地开发时降级为 viewer 相对 URL
- [x] 1.6 明确并测试 Markdown payload 只使用 URL 图片地址，不持久化本地绝对路径

## 2. PPT 插入 Agent

- [x] 2.1 新增 `ppt_line_insertion` prompt，要求模型只在当前 period 内选择插入位置，不重新判断 slide 所属 period
- [x] 2.2 在 prompt 中约束跳过标题页、过渡页、纯目录页、`other` 或弱相关 slide
- [x] 2.3 在 prompt 中允许同一页 PPT 多次插入，并说明不设置严格最大插入数量
- [x] 2.4 实现按 period 构造 LLM 输入的 orchestration 函数
- [x] 2.5 实现 LLM 输出到 `LinePatchRequest` 的转换逻辑，仅支持 `insert_before` 和 `insert_after`
- [x] 2.6 使用 `MaterialLinePatchService` 按 period batch 应用 patch，并在冲突时整批拒绝且记录 validation issue
- [x] 2.7 为缺失图片 URL、非法 target、match 不匹配和空输出添加可诊断日志与 validation issue

## 3. System A 流水线接入

- [x] 3.1 在 assembly graph 中新增 PPT line insertion 节点，位置为 `compose_fragments` 之后、`render_artifacts` 之前
- [x] 3.2 确保该节点基于最终 `composed_sections` 构造 latest line projection
- [x] 3.3 确保节点输出的 `learning_material.line_patches` 或等价 state 字段会进入最终 `LearningMaterial`
- [x] 3.4 保持无 slide 或无有效插入计划时的兼容行为，产物应继续正常生成且 `line_patches` 为空

## 4. Artifact 与 Viewer 渲染

- [x] 4.1 更新 `learning_material.md` 渲染逻辑，使其应用 line patches 后输出包含 Markdown 图片的正文
- [x] 4.2 更新 viewer BFF section DTO 构造逻辑，使 `ViewerSection.content` 返回应用 line patches 后的 Markdown content
- [x] 4.3 确认 viewer 前端 Markdown 渲染器允许图片显示，并为正文图片补齐最小响应式样式
- [x] 4.4 保持 cite hover、提问入口和文本润色入口在 patched Markdown content 上继续可用
- [x] 4.5 为图片 URL 缺失或资源不可访问的情况提供不崩溃的降级显示或诊断信息

## 5. 测试

- [x] 5.1 添加 LLM 输出 schema 和转换单元测试，覆盖合法插入、重复 slide 插入、非法 operation 和非法 URL
- [x] 5.2 添加 URL 拼接单元测试，覆盖配置 `SCO_PUBLIC_ASSET_BASE_URL` 时的绝对 URL 和未配置时的相对 URL
- [x] 5.3 添加 PPT 插入 agent 单元测试，覆盖跳过低价值 slide、缺失图片 URL 和 period-local 输入构造
- [x] 5.4 添加 System A graph 或节点级测试，确认 PPT 插入节点位于 render 前且最终 `LearningMaterial.line_patches` 持久化
- [x] 5.5 添加 Markdown artifact 渲染测试，确认 `learning_material.md` 中出现 URL 图片语法
- [x] 5.6 添加 viewer service 测试，确认 `ViewerSection.content` 包含 patched Markdown 图片且历史无 patch 材料兼容
- [x] 5.7 添加回归测试，确认 patch 冲突时 batch 不部分写入，并产生 validation issue

## 6. 集成与浏览器验证

- [ ] 6.1 使用当前最新一次有效运行生成的 artifacts 重新跑一门含 PPT 的课程，不直接复用旧产物验证效果
- [ ] 6.2 校验新产物的 `learning_material.json` 包含非空 `line_patches`，且 payload content 使用 Markdown URL 图片语法
- [ ] 6.3 校验配置 `SCO_PUBLIC_ASSET_BASE_URL` 后，新产物中的 Markdown 图片 URL 使用该域名前缀
- [ ] 6.4 校验新产物的 `learning_material.md` 在正文目标位置显示 Markdown 图片语法
- [ ] 6.5 每次浏览器验证前运行 `./run_dev_stack_in_tmux.sh --no-attach` 重启前后端联调环境
- [ ] 6.6 在 viewer 材料详情页验证 PPT 图片出现在正文 section 内部目标位置，而不是只出现在 section 前后或侧栏
- [ ] 6.7 在桌面和移动宽度下验证 PPT 图片不横向溢出，caption 与正文排版稳定
- [ ] 6.8 验证包含 PPT 图片的 section 仍可使用 cite hover、提问入口和文本润色入口

## 7. 文档与收尾

- [x] 7.1 更新相关开发说明或注释，说明 PPT 插入是 Markdown payload 的 line patch 接入
- [x] 7.2 运行 `openspec validate add-ppt-line-insertion-agent --strict`
- [ ] 7.3 运行相关 Python 单元测试、ruff 检查和必要的 viewer 浏览器验证
