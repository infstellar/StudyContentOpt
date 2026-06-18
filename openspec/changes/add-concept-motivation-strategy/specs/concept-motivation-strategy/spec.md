## ADDED Requirements

### Requirement: Concept motivation strategy MUST explain why suitable concepts are introduced

系统 MUST 提供 `concept_motivation` 教学策略，用于为单个 period 中适合补充动机的新概念、术语、定义、公式或方法生成概念动机说明。该策略 MUST 聚焦概念本身为了解决什么问题而提出，并说明旧视角的局限与新概念的作用；当当前 period 不需要概念动机时，系统 MUST 允许该策略返回空 fragment 列表。

#### Scenario: 策略生成概念动机说明
- **WHEN** `concept_motivation` 策略被分配到一个包含新概念、术语、定义、公式或方法引入的 period
- **THEN** 系统输出 `strategy_name` 为 `concept_motivation` 的 `StrategyFragment`
- **AND** 该 fragment 的正文说明该概念主要为了解决什么问题而提出
- **AND** 该 fragment 的正文说明没有该概念时已有说法、变量、直觉或方法的局限
- **AND** 该 fragment 的正文说明新概念如何压缩、区分、统一、命名或组织关键结构

#### Scenario: 策略跳过不适合补充动机的 period
- **WHEN** `concept_motivation` 策略被分配到一个纯过渡、信息过少、没有新概念引入或概念动机已经充分说明的 period
- **THEN** 系统允许该策略返回空 fragment 列表

### Requirement: Concept motivation MUST allow useful external background while staying tied to the current learning thread

概念动机策略 MUST 允许使用课程材料之外的学科背景、典型问题、概念发展逻辑和必要补充知识来辅助学生理解。额外内容 MUST 服务当前 period 的主线概念和学习目标，并 MUST 回扣当前材料中正在引入或即将使用的概念、公式、推导、例题、判断或方法。

#### Scenario: 策略使用材料外背景辅助理解
- **WHEN** 当前 period 引入的新概念需要额外背景才能解释其提出动机
- **THEN** `concept_motivation` fragment 可以包含材料之外的相关学科背景、典型问题或概念发展逻辑
- **AND** 该内容服务当前 period 的主线概念和学习目标

#### Scenario: 策略回扣当前材料主线
- **WHEN** `concept_motivation` fragment 使用了补充背景
- **THEN** fragment 结尾或正文必须说明该背景如何帮助理解当前 period 正在引入或即将使用的概念、公式、推导、例题、判断或方法

### Requirement: Concept motivation fragments MUST participate in article composition

concept motivation fragment MUST 作为普通正文融合型 fragment 参与 period 内 article composition。系统 MUST NOT 将 concept motivation 默认保留为 period interactive block，也 MUST NOT 要求 viewer 通过专用交互组件渲染 concept motivation。

#### Scenario: Concept motivation 进入正文融合输入
- **WHEN** 一个 period 同时包含 `statement` fragment 和 `concept_motivation` fragment
- **THEN** 系统把 `concept_motivation` fragment 作为可融合正文内容传给 period 内 article composition
- **AND** 最终学习材料可以在相关正文 section 中呈现该动机说明

#### Scenario: Concept motivation 不生成交互块
- **WHEN** `concept_motivation` 策略生成 fragment
- **THEN** 系统不得将该 fragment 映射为 quiz、FAQ 或 period interactive block

### Requirement: Concept motivation fragments MUST use supplement role and bind to sections

当上下文提供 base section plan 时，concept motivation fragment MUST 绑定到一个合法 section，并 MUST 复用 `supplement` 贡献角色。系统 MUST 使用该绑定、`strategy_name="concept_motivation"` 和策略 integration hint 帮助 composer 将动机说明融合到相关概念正式定义、主体解释、例题或推导之前。

#### Scenario: Concept motivation 绑定到相关 section
- **WHEN** `concept_motivation` 策略为包含 section plan 的 period 生成 fragment
- **THEN** 每个非空 fragment 包含合法的 `section_id`
- **AND** 该 `section_id` 指向当前 period 内与目标概念最相关的 section

#### Scenario: Concept motivation 使用 supplement role
- **WHEN** `concept_motivation` 策略生成非空 fragment
- **THEN** fragment 的 `contribution_role` 为 `supplement`
- **AND** section contribution 适配层保留该 supplement fragment 进入正文融合输入

#### Scenario: Concept motivation 优先放在正式解释之前
- **WHEN** section composer 同时收到同一 section 的 `strategy_name` 为 `concept_motivation` 的 supplement、`mainline` 和 `example` contribution
- **THEN** composer 应优先把该 concept motivation supplement 融合在概念正式定义、主体解释、例题或推导之前

### Requirement: Concept motivation MUST complement statement baseline

`concept_motivation` 策略 MUST 读取 statement baseline，并 MUST 只补充动机策略独有价值。concept motivation fragment MUST NOT 重写 statement baseline 已覆盖的正式定义、主线推导、主体解释或完整示例。

#### Scenario: Concept motivation 避免重复 baseline
- **WHEN** statement baseline 已经为当前概念提供正式定义、主线推导或主体解释
- **THEN** `concept_motivation` fragment 不重复这些内容
- **AND** fragment 只补充该概念为什么需要被引入、旧视角局限和新概念作用

#### Scenario: Baseline 已充分解释动机时返回空结果
- **WHEN** statement baseline 已经充分说明当前概念的提出动机、问题背景和作用
- **THEN** `concept_motivation` 策略允许返回空 fragment 列表

### Requirement: Concept motivation fragments MUST preserve provenance

concept motivation fragment MUST 保留其实际参考的字幕与 PPT provenance。系统 MUST 为 concept motivation fragment 分配稳定的 cite id，并 MUST 让后续 viewer 能展示该动机说明依据的来源信息。

#### Scenario: Concept motivation fragment 保留来源字段
- **WHEN** `concept_motivation` 策略生成 fragment
- **THEN** fragment 保留 `source_subtitle_ids` 与 `source_slide_ids`
- **AND** 来源字段对应策略实际参考的字幕或 PPT

#### Scenario: Concept motivation fragment 拥有 cite id
- **WHEN** concept motivation fragment 进入 assembly 后续链路
- **THEN** 系统为该 fragment 分配稳定的 `cite_id`
