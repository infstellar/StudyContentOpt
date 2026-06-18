## Why

当前学习材料已经有主线陈述、直观解释、逐步示例、FAQ 和 Quiz，但新概念首次出现时仍容易直接进入定义或公式，缺少“这个概念为什么需要被提出”的前置解释。新增概念动机策略可以在正式讲解前补足问题背景、旧视角局限和新概念的作用，让学生先感到“这里确实需要一个新工具”。

## What Changes

- 新增 `concept_motivation` 教学策略，用于为单个 period 中首次出现或突然转入的新概念、术语、定义、公式或方法生成概念动机说明。
- 概念动机作为普通正文融合型 fragment 输出，进入现有 LLM-B / section composer 主正文融合链路，而不是作为 FAQ、Quiz 或 viewer 交互块展示。
- 每个概念动机 fragment 必须绑定到已有 base section，并复用 `contribution_role="supplement"`；系统通过 `strategy_name="concept_motivation"`、integration hint 和 composer prompt 指导其放在相关概念正式定义、主体解释或例题之前。
- 策略 prompt 必须要求内容聚焦“概念本身为了解决什么问题而提出”，说明没有该概念时的表达、判断或建模困难，并解释新概念如何压缩、区分、统一或命名关键结构。
- 策略 prompt 必须允许引入材料之外的学科背景、典型问题、概念发展逻辑和必要补充知识；补充内容应服务当前 period 的主线概念和学习目标，而不是只局限于课程材料原文。
- 策略必须读取 statement baseline，避免重复基础定义、主线推导或已经充分说明的概念解释；当当前 period 不需要概念动机时允许返回空 fragments。
- 概念动机继续复用普通策略的 citation provenance 机制，输出 `source_subtitle_ids`、`source_slide_ids` 并保留可追溯来源。

## Capabilities

### New Capabilities

- `concept-motivation-strategy`: 定义概念动机策略的适用条件、正文融合行为、动机说明结构、section 绑定、`supplement` 角色复用、baseline 互补和 provenance 要求。

### Modified Capabilities

## Impact

- 后端 assembly：新增概念动机策略类、策略注册项、prompt 任务说明和相关测试。
- 后端 orchestration：LLM-A 策略目录将出现 `concept_motivation`，需要通过 description 与 applicability hint 引导其只在概念引入需要动机时分配。
- 后端 composition：沿用现有正文融合路径，不新增交互块或 viewer DTO；需要确保 composer 能根据 `strategy_name="concept_motivation"` 或策略 integration hint 将该类 supplement 自然放在概念正式解释之前。
- 后端 provenance：沿用普通策略 fragment 的字幕/PPT 来源字段和 cite 分配流程。
- 配置：需要检查新增 operation name `strategy_execution_text_concept_motivation` / `strategy_execution_vision_concept_motivation` 是否被当前 route chain 覆盖；必要时同步 `config/llm_route_chains.yaml` 与 `config/llm_route_chains.example.yaml`。
- 测试：覆盖策略注册、prompt 约束、`supplement` role 复用、baseline 互补、空结果边界、正文融合和普通 provenance 兼容行为。
