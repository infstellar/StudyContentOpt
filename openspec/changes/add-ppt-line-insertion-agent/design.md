## Context

当前 System A 已经完成“字幕/PPT 理解 → period/chunk 切分 → 策略执行 → section 组合 → artifact 渲染”的主流程。PPT 内容已经按 period 分类，并且 viewer 侧已有 Markdown 正文渲染、slide DTO、`/api/assets` 资源访问和 citation slide image lookup 等基础能力。

`add-line-patch-edit-service` 已经提供 period-section-line 粒度的共享编辑服务，但尚未被 System A 的 PPT 插入业务调用。这个变更应作为 line patch 服务的第一个业务接入：在最终正文稳定后，让 LLM 按 period 决定 PPT 应插入到正文哪一行附近，然后由 line patch 服务负责校验、版本推进和 patch 记录持久化。

本变更新增一个 LLM operation_name：`ppt_line_insertion`。它必须同步登记到 `config/llm_route_chains.yaml` 与 `config/llm_route_chains.example.yaml`，默认路由使用 `provider: openai`、`model: gpt-5.5`。该调用按 period 分批执行，输入包含当前 period 的最终 section line snapshot 和已分类 slide 摘要/图片 URL 信息，输出为可应用的 line patch 请求。

PPT Markdown 图片中的 URL 域名/前缀从 `.env` 配置读取。建议新增 `AppSettings.public_asset_base_url`，对应环境变量 `SCO_PUBLIC_ASSET_BASE_URL`。该配置用于把 slide 图片的项目内资源路径拼接为可持久化、可被 viewer 或外部消费者访问的 URL。

## Goals / Non-Goals

**Goals:**

- 在最终润色融合后的正文中插入 PPT，而不是在 section 生成前或策略执行阶段插入。
- 使用现有 `MaterialLinePatchService` 生成和应用 `insert_before` / `insert_after` patch。
- 将 PPT 插入内容统一表达为 Markdown 图片语法，使 JSON、Markdown artifact 和 viewer 保持同一输出格式。
- 图片地址使用 URL，不把本地文件路径直接写入正文。
- 图片 URL 的域名/前缀由 `.env` 配置控制。
- 让 viewer 正文流直接显示插入后的 PPT 图片卡片或 Markdown 图片，不新增复杂的阅读块 DTO。
- 允许同一页 PPT 在一个 period 内被多次插入。
- 不设置硬性的 period 最大插入数量，但通过提示词和后处理避免插入无信息页、标题页、过渡页和弱相关 slide。

**Non-Goals:**

- 不新增 Markdown AST 编辑器。
- 不新增 viewer `reading_blocks`、富结构正文块或前端专用 slide block DTO。
- 不在本变更中实现 System B 对 patch 的局部文本修改。
- 不要求每一页 PPT 都必须插入正文。
- 不支持字符级插入；第一版只支持 line 前后插入。
- 不直接修改原始 section content，仍以 `line_patches` 记录补丁。

## Decisions

### 1. 在 `compose_fragments` 后、`render_artifacts` 前插入

PPT 插入阶段应位于正文组合完成之后。此时 section 内容已经是最终润色融合结果，line snapshot 与学习者最终看到的正文最接近，LLM 可以基于稳定文本决定插入点。

备选方案是在策略执行或 section composition 中直接混入 PPT。这个方案可能让 PPT 影响正文生成逻辑，也会让插入位置受 composer 重写影响，因此不采用。

### 2. 按 period 分批调用 LLM

系统按 period 构造输入，只提供该 period 的 sections line snapshot 和已经属于该 period 的 slides。LLM 不再判断 PPT 属于哪个 period，只判断这些 slides 在当前 period 正文内的插入位置。

每个 period 的调用输出一个 patch request 列表。该列表按 LLM 给出的顺序应用，batch 内后续 patch 的 line 坐标必须基于前序 patch 已应用后的 latest projection。若 batch 冲突，当前 period 的 batch 应失败并记录 validation issue，不应部分写入。

备选方案是整课一次调用。整课调用能看全局，但 token 大、冲突诊断困难，也不符合 PPT 已按 period 分类的事实。

### 3. 使用 Markdown 图片语法作为唯一插入内容

patch payload 使用 `kind="markdown"` 和 `content` 承载完整 Markdown，例如：

```md
![PPT 第 18 页：共轭相乘整理复数分式](https://example.com/assets/slide_0018.png)

*这页 PPT 展示了分母乘以共轭后，如何把复数分式整理成实部和虚部。*
```

这段 Markdown 同时用于 `learning_material.json` 的 patch record、`learning_material.md` 的渲染结果和 viewer section content。服务层不需要理解 slide block，只负责插入 Markdown 行。

备选方案是结构化 `payload.kind="slide"`，由 viewer 渲染成专用卡片。它长期扩展性更强，但会增加 BFF DTO、前端渲染和 Markdown artifact 的双轨复杂度；第一版先保持输出格式唯一。

### 4. 图片使用 URL，避免持久化本地路径

LLM 输入中可以带 slide 的可访问图片 URL。patch payload 中只能写 URL 链接，不写 `/home/...` 这类本地路径。URL MUST 由集中函数基于 `SCO_PUBLIC_ASSET_BASE_URL` 和 slide 图片资源路径拼接生成。例如，当 `SCO_PUBLIC_ASSET_BASE_URL=https://viewer.example.com` 时，插入正文的图片地址可以形如 `https://viewer.example.com/api/assets?path=...`。

若 `SCO_PUBLIC_ASSET_BASE_URL` 为空，第一版应使用 viewer 可访问的相对资源路由 `/api/assets?path=...` 作为本地开发降级；但文档和测试必须覆盖配置了域名时的绝对 URL 拼接行为。

若 slide 没有可访问 URL，插入阶段应跳过该 slide 或生成不含图片的降级 Markdown，并记录 validation issue。默认倾向跳过，避免正文里出现不可点击或不可显示的图片。

备选方案是写入本地相对路径。它对本机 Markdown 文件更直接，但 viewer、部署和外部分享都会变脆，因此不采用。

### 4.1 `ppt_line_insertion` 默认使用 GPT-5.5

`ppt_line_insertion` 需要在较长正文、多个 slide 摘要和 line 坐标之间做稳定定位，默认使用 `openai/gpt-5.5`。路由配置应显式写入：

```yaml
ppt_line_insertion:
  - provider: openai
    model: gpt-5.5
```

备选方案是沿用 slide alignment 的模型。该任务不是视觉理解，而是基于最终正文的结构化编辑决策，更接近文本规划与代码式定位，因此第一版默认使用 GPT-5.5。

### 5. 不设硬性最大数量，但保留质量约束

LLM 可根据相关性插入多页 PPT，也允许同一页 PPT 多次出现。系统不设置每个 period 的最大插入数，因为有些 period 可能确实需要密集的公式页或图示辅助。

质量约束由提示词和后处理共同保证：

- 不插入标题页、过渡页、纯目录页和 `slide_type=other` 的无信息页。
- 优先插入包含公式、图形、曲线、框图或关键视觉对照的 slide。
- 插入点必须靠近正文中解释同一概念、公式或图示的 line。
- 不应紧贴 section 标题后插入，除非正文第一行已经直接介绍该 slide 对应概念。
- 若 PPT 与正文只有弱相关，应不插入。

备选方案是设定每个 period 最多 3 页。这个方案能控制篇幅，但可能错过高图示密度课程的真实需要，因此不作为第一版硬规则。

### 6. viewer 通过 patched Markdown 正文显示 PPT

viewer BFF 在构造 `ViewerSection.content` 和 `content_with_cite` 时，应基于 `learning_material.line_patches` 生成 patched projection。前端继续走现有 Markdown 渲染链路，让 Markdown 图片自然显示在正文流里。

如果当前前端 Markdown 渲染禁用了图片或图片样式不合适，本变更应补齐最小样式和浏览器验证，但不引入新的交互式 slide 卡片模型。

浏览器验证范围：

- 材料详情页能加载包含 `line_patches` 的材料。
- 正文 section 内部能在目标行附近显示 PPT 图片和 caption。
- Markdown 图片在桌面和移动宽度下不溢出正文容器。
- 图片 URL 缺失或 404 时页面不崩溃，至少保留 alt 文本或记录可诊断错误。
- 原有 cite hover、提问入口和文本润色入口不因 patched content 失效。

## Risks / Trade-offs

- [Risk] Markdown 图片作为唯一格式会弱化 slide 的结构化语义。→ Mitigation: 第一版优先闭环和一致输出；必要时可在 patch payload 中保留可选 `metadata.slide_id` 供调试和未来迁移使用，但渲染仍只依赖 Markdown。
- [Risk] LLM 插入过多 PPT 影响阅读节奏。→ Mitigation: 提示词强调只插入强相关、有视觉增益的 slide，并在测试中覆盖跳过无信息页。
- [Risk] URL 绑定 viewer 路由后，导出到外部环境可能失效。→ Mitigation: 设计 URL 构造函数集中处理，并从 `SCO_PUBLIC_ASSET_BASE_URL` 读取公开域名前缀。
- [Risk] batch 内多次插入导致 line 号漂移。→ Mitigation: 复用 line patch 服务的 latest projection 和 batch 顺序应用语义。
- [Risk] viewer 当前只渲染原始 section content。→ Mitigation: 在 BFF 层应用 line patches 后返回 content，避免前端重复实现 patch 应用逻辑。
- [Risk] slide 图片资源没有落盘或 URL 不可访问。→ Mitigation: 插入前解析 URL，缺失时跳过该 slide 并写入 validation issue。

## Migration Plan

1. 新增 `ppt_line_insertion` LLM 路由配置和示例配置，默认使用 `openai/gpt-5.5`。
2. 新增 `public_asset_base_url` 应用配置和 `.env.example` 示例项，对应 `SCO_PUBLIC_ASSET_BASE_URL`。
3. 新增 PPT 插入 prompt、schema 和 orchestration 逻辑。
4. 在 assembly graph 中加入 `insert_ppt_line_patches` 节点，位于 `compose_fragments` 与 `render_artifacts` 之间。
5. 渲染 artifact 时使用 line patch projection 输出 patched Markdown。
6. viewer BFF 构造 section DTO 时应用 line patches，返回 patched Markdown content。
7. 补充单元测试、集成测试和浏览器验证。

回滚时可关闭或移除 PPT 插入节点；源 section content 不会被就地修改，已有 `line_patches` 可被 viewer 忽略以恢复原始正文显示。

## Open Questions

当前没有阻塞 proposal 的开放问题。第一版按 Markdown 图片语法统一输出，允许重复插入同一页 PPT，不设置最大插入数量，并以 viewer 正文流可见作为验收目标。
