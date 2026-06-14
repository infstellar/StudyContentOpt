## Why

当前学习材料已经能按 period 和 section 生成稳定正文，也已经具备共享的 line patch 编辑基础服务，但 PPT 仍主要停留在侧栏、引用或原始资料解释层。学习者阅读正文时无法在对应概念附近直接看到相关 PPT，导致图示、公式页和正文解释之间仍需要来回切换。

本变更把已按 period 分类的 PPT 插入到最终润色后的正文流中，让 System A 在渲染产物前生成 line 级插入补丁，并让 `learning_material.json`、`learning_material.md` 和 viewer 使用同一套 Markdown 图片语法看到一致结果。

## What Changes

- 新增一个 System A 的 PPT 正文插入阶段，在 `compose_fragments` 完成后、`render_artifacts` 落盘前执行。
- 按 period 分批构造最终正文 line snapshot 和该 period 下的 slide 上下文，调用 LLM 决定每页或多页 PPT 应插入到哪个 section 的哪一行前后。
- 复用 `MaterialLinePatchService`，把 LLM 输出转换为 `insert_before` / `insert_after` line patch，并写入 `LearningMaterial.line_patches`。
- PPT 插入内容统一使用 Markdown 图片语法作为唯一渲染格式，`learning_material.json` 的 patch payload 和 `learning_material.md` 的最终输出保持一致。
- 图片地址使用 URL 链接，不把本地文件系统路径直接写入正文或 patch payload。
- 图片 URL 的域名/前缀从 `.env` 配置读取，默认建议使用 `SCO_PUBLIC_ASSET_BASE_URL`。
- viewer 继续以 Markdown 渲染正文，不引入新的 `reading_blocks` 或富结构块；后端需要把 line patches 应用到 section content 后再返回给 viewer。
- LLM 允许同一页 PPT 在同一个 period 内多次插入，但应避免无信息页、标题页、过渡页或与正文无明显关系的 slide。
- 不设置严格的每个 period 最大插入数量；插入数量由 LLM 根据正文与 PPT 相关性决定，并通过提示词约束避免干扰阅读节奏。

## Capabilities

### New Capabilities

- `ppt-line-insertion-agent`: 在最终学习材料正文中基于 period-section-line 坐标插入 PPT Markdown 图片块，并同步影响 JSON、Markdown 产物和 viewer 正文流。

### Modified Capabilities

- 无。

## Impact

- 影响 System A assembly graph：需要在组合正文后新增 PPT 插入节点，并在 graph builder 中接入该节点。
- 影响 LLM 路由配置：新增 `ppt_line_insertion` operation，默认使用 `openai/gpt-5.5`，需要同步更新 `config/llm_route_chains.yaml` 和 `config/llm_route_chains.example.yaml`。
- 影响应用配置：新增公开资源 URL 前缀配置，建议字段为 `public_asset_base_url`，环境变量为 `SCO_PUBLIC_ASSET_BASE_URL`。
- 影响学习材料渲染：`learning_material.md` 需要基于 line patch 投影输出包含 PPT Markdown 图片的正文。
- 影响 viewer BFF：材料详情接口需要返回应用 line patches 后的 section content，使前端无需新增复杂 block 模型即可展示 PPT 图片。
- 影响资源访问：插入 Markdown 中的图片 URL 必须能被 viewer 或外部消费者访问，并在缺失图片 URL 时提供可诊断降级。
- 影响测试：需要覆盖 LLM 输出解析、patch 应用、Markdown 渲染、viewer content 投影和异常降级。
