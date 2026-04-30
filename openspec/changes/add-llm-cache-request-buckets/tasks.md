## 1. 缓存身份与数据结构

- [x] 1.1 提取 request bucket identity 构造逻辑，使用 `cache_version`、`operation_name`、`schema_hash` 与归一化 `request` 生成 bucket key。
- [x] 1.2 定义候选条目 metadata 结构，持久化 provider、model、model_role、credential_source、base_url、schema_name、schema_hash 与 response。
- [x] 1.3 调整缓存路径或 payload 格式，让同一个 bucket 能保存多条候选且不会互相覆盖。

## 2. 候选读取与命中策略

- [x] 2.1 实现 request bucket 读取逻辑，能读取空 bucket、单候选 bucket 与多候选 bucket。
- [x] 2.2 实现默认精确匹配策略，只有 provider、model、model_role、credential_source、base_url 均匹配时才命中。
- [x] 2.3 在 `AppSettings` 中新增 env 可配置字段，用于解析模型等价组与 operation 兼容命中允许范围。
- [x] 2.4 增加显式兼容策略扩展点，基于当前运行时配置判断模型等价组和 operation 允许范围，且不自动推断相似模型。
- [x] 2.5 确保命中候选后仍执行 schema 校验与可选业务级 `response_validator` 校验。
- [x] 2.6 对结构非法或语义非法候选执行忽略、删除或标记失效，避免污染后续命中。

## 3. 写入与旧缓存失效

- [x] 3.1 调整成功调用后的缓存写入逻辑，将结果作为候选写入 request bucket。
- [x] 3.2 处理同一 bucket 的重复候选写入，避免相同路由产生无限重复条目。
- [x] 3.3 确保新 bucket 未命中时不读取旧完整身份 key 缓存，旧缓存自然失效。
- [x] 3.4 确保真实调用成功后只写入新 request bucket 候选，不迁移或修改旧缓存文件。

## 4. 可观测性与测试

- [x] 4.1 更新日志字段，记录 bucket key、候选来源模型、当前调用模型与 cache match strategy。
- [x] 4.2 补充单测覆盖相同 request 不同模型进入同一 bucket。
- [x] 4.3 补充单测覆盖默认不跨模型命中，以及 env 显式等价组允许指定 operation 跨模型命中。
- [x] 4.4 补充单测覆盖模型属于等价组但 operation 未允许时不兼容命中。
- [x] 4.5 补充单测覆盖缓存条目只保存事实元数据，不保存模型等价组或 operation 允许范围。
- [x] 4.6 补充单测覆盖多候选写入不覆盖、坏候选忽略、旧缓存存在时仍自然 miss 并生成新 bucket 候选。
- [x] 4.7 运行 LLM 缓存相关测试，确认现有 fallback route、debug trace、业务校验行为不回退。
