## ADDED Requirements

### Requirement: 系统必须生成稳定课程梗概层

System A SHALL 为每份新学习材料生成稳定的课程梗概层。课程梗概 MUST 覆盖整门课的学习目标、整体路线图、核心概念预览、重点难点和必要前置知识。课程梗概 MUST 独立于常规教学策略编排存在，而不得依赖 LLM-A 是否选择某个 all-periods 策略。

#### Scenario: 新材料包含课程梗概
- **WHEN** System A 生成新的学习材料
- **THEN** 产物中包含课程梗概层
- **THEN** 课程梗概描述学习目标、路线图、核心概念、重点难点和前置知识

#### Scenario: 梗概不依赖策略编排
- **WHEN** LLM-A 生成 `StrategyPlan`
- **THEN** 课程梗概生成不依赖 `global_strategy_names` 中是否出现 `overview`
- **THEN** 即使没有任何全局策略被编排，系统仍生成课程梗概层

### Requirement: OverviewStrategy 必须从常规策略注册中抽离

系统 MUST NOT 把 `OverviewStrategy` 作为常规教学策略交给 LLM-A 选择或与正文策略共同参与策略计划。课程梗概生成可以复用 OverviewStrategy 的提示词、模型调用或实现类，但其执行入口 MUST 是固定的课程梗概层生成节点。

#### Scenario: 默认策略注册不包含 overview
- **WHEN** 构建默认教学策略注册表
- **THEN** `overview` 不作为普通策略出现在 LLM-A 可选择的策略目录中

#### Scenario: 固定节点生成课程梗概
- **WHEN** assembly 子图执行课程梗概生成
- **THEN** 系统通过固定节点生成课程梗概
- **THEN** 该节点执行结果不写入 `StrategyPlan.global_strategy_names`

### Requirement: 课程梗概必须可被 viewer 和 system_b 读取

课程梗概层 SHALL 在学习材料产物中以稳定字段保存。viewer/BFF MUST 能把该梗概返回给前端展示或调试；`system_b` MUST 能在构造问题分析上下文时读取该梗概。

#### Scenario: viewer 返回课程梗概
- **WHEN** 客户端读取材料详情
- **THEN** viewer 响应中包含课程梗概内容或其明确投影视图

#### Scenario: system_b 使用课程梗概作为分析背景
- **WHEN** system_b 为用户提问构造 LLM 分析上下文
- **THEN** 上下文包含当前材料的课程梗概
- **THEN** system_b 不需要从普通 section 列表中猜测哪个 section 是课程梗概

### Requirement: 历史材料缺失课程梗概时必须安全兼容

viewer 和 system_b SHALL 兼容历史学习材料缺少课程梗概层的情况。历史材料缺失梗概时，viewer MUST 保持可用；system_b MUST 使用材料标题、period 信息和 section 内容构造有限上下文。但新生成材料 MUST 产出课程梗概层，梗概生成失败 MUST 导致 System A 显式失败，系统不得设计或执行梗概回退生成。

#### Scenario: 历史材料无课程梗概
- **WHEN** viewer 或 system_b 读取缺少课程梗概层的历史材料
- **THEN** 系统保持可用，不因缺少梗概字段报错

#### Scenario: 新材料不得静默缺少课程梗概
- **WHEN** System A 为新材料生成课程梗概失败
- **THEN** 系统显式失败
- **THEN** 系统不得静默产出缺少课程梗概的新材料

#### Scenario: 新材料不得使用梗概回退
- **WHEN** 课程梗概 LLM 调用失败或解析失败
- **THEN** 系统不得生成保守回退梗概
- **THEN** 系统不得把降级梗概标记为正常课程梗概
