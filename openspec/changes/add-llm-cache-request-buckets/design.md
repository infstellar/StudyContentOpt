## Context

当前 LLM 缓存通过 `_build_cache_identity()` 构造完整身份，再对完整身份求 hash 得到唯一缓存文件路径。完整身份包含 `cache_version`、`operation_name`、`provider`、`credential_source`、`model_role`、`model`、`schema_name`、`schema_hash`、`request`、可选 `base_url` 和 `temperature`。

这种设计的优点是隔离严格：不同模型、不同 provider、不同凭证来源、不同网关不会误命中同一份缓存。缺点是缓存定位与复用策略耦合过紧：即使 `gpt-5.4` 与 `gpt-5.5` 在某些结构化任务上可接受共享，只要模型名不同就无法命中已有结果。

本改造将缓存分为两层：

```text
request bucket 定位层
  cache_version + operation_name + schema_hash + normalized_request
        │
        ▼
候选条目选择层
  provider / model / model_role / credential_source / base_url / response
        │
        ▼
命中策略层
  exact match -> 显式等价策略 match -> miss
```

## Goals / Non-Goals

**Goals:**

- 让相同业务请求进入同一个 request bucket，并允许 bucket 内存在多条候选响应。
- 将 provider、model、credential_source、base_url 等路由信息从“定位键”下沉为“候选条目元数据”。
- 保留严格默认行为：未配置宽松策略时，优先只复用与当前路由精确匹配的候选。
- 通过 env / `.env` 显式配置模型等价组与 operation 允许范围，例如允许同一 provider/base_url 下的 `gpt-5.4` 与 `gpt-5.5` 在指定 operation 中共享缓存。
- 保留 schema 校验和业务级 `response_validator` 校验，避免坏缓存或过期结构被复用。
- 在日志与调试信息中暴露命中条目的真实模型和命中策略，便于排查“当前模型使用了哪份缓存”。

**Non-Goals:**

- 不自动推断“相似模型”，例如不根据模型名前缀或版本号自行判断等价。
- 不跨 schema、operation 或 cache_version 共享缓存。
- 不默认跨 provider、credential_source 或 base_url 共享缓存。
- 不在缓存 JSON 中持久化“是否允许复用”的策略规则。
- 不在第一版引入独立配置文件或 YAML 配置系统。
- 不改变业务调用方对 `invoke_structured_output_with_cache()` 的主要使用方式。

## Decisions

### Decision 1: 使用 request bucket key 作为定位键

定位键只包含：

- `cache_version`
- `operation_name`
- `schema_hash`
- `request`

理由：

- `cache_version` 提供缓存格式或语义升级时的全局失效开关。
- `operation_name` 防止相同输入在不同业务任务之间混用。
- `schema_hash` 防止输出结构变化后误读旧结果。
- `request` 表示归一化后的有效模型输入，是缓存复用的核心条件。

替代方案是“key 只放 request”，但这样会让不同 operation 或 schema 的结果落入同一个 bucket，后续策略必须承担过多防错责任，且容易产生同名请求的候选污染。

### Decision 2: bucket 内存储多条候选，而不是单条覆盖

同一个 request bucket 下可以保存多个候选条目，每个候选条目记录实际调用路由元数据与响应。候选条目至少应保存：

- `entry_key`
- `created_at` 或等价时间信息
- `provider`
- `model`
- `model_role`
- `credential_source`
- `base_url`
- `schema_name`
- `schema_hash`
- `response`

理由：

- 避免同一个 request bucket 在不同模型或路由写入时互相覆盖。
- 支持先 exact match，再根据策略选择兼容候选。
- 为调试提供可追溯来源。

文件组织可沿用当前 operation/hash 前缀目录，不做大幅目录重构。具体可选形态包括：

```text
llm_calls/<operation>/<bucket_key[:2]>/<bucket_key>.json
```

其中 JSON 内保存 `entries` 数组；或：

```text
llm_calls/<operation>/<bucket_key[:2]>/<bucket_key>/<entry_key>.json
```

若优先减少目录结构变化，建议先采用单 bucket 文件内 `entries` 数组。

### Decision 3: 命中策略分层执行

读取 bucket 后，候选选择按稳定顺序执行：

1. 精确匹配当前路由：provider、model、model_role、credential_source、base_url 均匹配。
2. 显式策略允许的兼容匹配：例如模型属于同一个配置的等价组，同时 provider、model_role、credential_source、base_url 满足策略约束。
3. 未找到可接受候选时视为 cache miss，执行真实模型调用并追加新候选。

理由：

- 默认行为保持保守，不会因为新缓存结构自动放宽复用边界。
- 显式策略让“类似模型共享”可控、可审计。
- 分层顺序避免宽松候选抢占精确候选。

### Decision 4: 第一版复用规则放在 env / AppSettings

允许复用的规则由运行时配置提供，第一版新增 `AppSettings` 字段并通过 `SCO_` 环境变量或 `.env` 读取。建议配置形态为：

```env
SCO_LLM_CACHE_MODEL_EQUIVALENCE_GROUPS='{"openai_gpt5_mainline":["gpt-5.4","gpt-5.5"]}'
SCO_LLM_CACHE_COMPATIBLE_MATCH_OPERATIONS='{"within_period_composition":["openai_gpt5_mainline"]}'
```

含义：

- `llm_cache_model_equivalence_groups` 声明哪些模型属于同一个显式等价组。
- `llm_cache_compatible_match_operations` 声明哪些 operation 可以使用哪些等价组进行兼容命中。

缓存 JSON 只保存候选条目的事实元数据，例如 provider、model、credential_source、base_url、schema 与 response；它不保存“当前运行是否允许复用”的策略。这样同一份缓存可以在不同运行配置下得到不同命中决策，便于通过 env 快速开启、关闭或收窄兼容复用范围。

替代方案是把规则写入缓存文件或代码常量。前者会把历史运行策略固化进数据，导致回滚和收窄策略困难；后者需要发版才能调整，不适合模型切换实验。

### Decision 5: 旧缓存采用最小方案，不做兼容读取

旧缓存文件使用完整身份 key 作为文件名，无法直接被新 bucket key 定位。实现时可选择：

- 最小方案：新逻辑只读新 bucket 格式，旧缓存自然失效。
- 兼容方案：在 bucket miss 后，尝试用旧完整身份 key 查找精确旧缓存；命中后将其作为候选写入新 bucket。

本变更采用最小方案：上线新 bucket 格式后，不再尝试读取旧完整身份 key 缓存，也不做自动迁移。理由：

- 实现面更小，避免在新命中模型之外再维护一条旧格式读取分支。
- 行为更清楚：新缓存语义从上线后开始生效，旧缓存自然 miss 并由真实调用生成新候选。
- 避免旧缓存缺少完整候选 metadata 时被过度解释，尤其是 `credential_source`、`base_url` 等字段在旧 payload 中不一定完整落盘。

代价是首次切换到新格式后会损失一部分已有缓存命中率，需要接受一次缓存重新积累。

## Risks / Trade-offs

- [风险] bucket 文件内 `entries` 数组并发追加可能发生覆盖或丢写。→ 继续使用原子写入，并在写入前重新读取合并当前 bucket 内容；必要时后续引入文件锁。
- [风险] 宽松命中复用旧模型结果，可能掩盖新模型质量差异。→ 默认只精确匹配，模型等价必须显式配置，并在日志中标记 `cache_match_strategy`。
- [风险] env 中 JSON 配置较长且不易注释。→ 第一版保持与现有 `AppSettings` 配置方式一致；若规则复杂化，再重构为独立配置文件。
- [风险] 单 bucket 文件随着候选增多变大。→ 候选数量通常受模型/路由组合限制；若后续膨胀，可增加清理策略或切换为 bucket 目录下多 entry 文件。
- [风险] 新格式上线后旧缓存无法复用，首次运行会增加真实模型调用。→ 接受一次性缓存重新积累，用更简单明确的实现换取较低长期维护成本。
  