## ADDED Requirements

### Requirement: System B automatic concept image enrichment MUST remain separate from manual drawing explanation
系统 MUST 区分 System B 自动解释图增强与手动 `drawing_explanation` 策略。自动解释图增强 MAY 复用底层图片生成 provider，但 MUST NOT 改变手动策略的触发方式、响应 payload、缓存键或 viewer 展示契约。PPT 插入不属于该手动绘图策略，也不属于 System B 自动解释图增强。

#### Scenario: Manual drawing explanation behavior remains unchanged
- **WHEN** 用户在 viewer 中手动触发 `drawing_explanation`
- **THEN** system_b MUST 继续返回 typed drawing explanation payload
- **AND** 该结果 MUST 继续作为 viewer on-demand 交互结果展示

#### Scenario: Automatic concept image enters article via overlay patch
- **WHEN** System B 的 `draw_concept_image` 工具生成自动解释图
- **THEN** 该图片 MUST 作为 Markdown 图片 overlay line patch 进入有效正文 projection
- **AND** 系统 MUST NOT 将其包装为手动策略响应 payload

#### Scenario: Caches are separated by business entry point
- **WHEN** 同一 section 既存在 System B 自动解释图增强，又被用户手动触发 `drawing_explanation`
- **THEN** 两类请求 MUST 使用各自业务入口的缓存键
- **AND** 手动策略不得误复用 enrichment planner 的 action 记录作为 API 响应

#### Scenario: Artifact paths are separated
- **WHEN** 自动解释图增强和手动 `drawing_explanation` 都生成图片
- **THEN** 自动解释图 MUST 写入 material-level enrichment assets 目录
- **AND** 手动 `drawing_explanation` MUST 继续写入手动策略自己的 artifact/cache 路径
