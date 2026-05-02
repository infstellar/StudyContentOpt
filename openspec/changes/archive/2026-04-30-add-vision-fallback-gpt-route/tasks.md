## 1. 配置与路由建模

- [x] 1.1 在 `src/study_content_opt/config.py` 中增加 fallback OpenAI-compatible `base_url` 与 `api_key` 配置项，并明确其环境变量命名与默认行为
- [x] 1.2 在 `src/study_content_opt/providers/llm.py` 中扩展 `LLMOperationOverride` / `ResolvedModelRoute` 的路由身份信息，支持区分主路由与 fallback 路由所使用的独立 URL / key
- [x] 1.3 调整 OpenAI / ChatOpenAI 客户端构造逻辑，使 fallback 路由在需要时同时使用独立 `base_url` 与 `api_key`，而主路由继续保持现有默认配置

## 2. 带图请求 fallback 触发逻辑

- [x] 2.1 在 `src/study_content_opt/providers/llm_cache.py` 中增加“请求是否带图片”的统一判定辅助函数
- [x] 2.2 在 `src/study_content_opt/providers/llm_cache.py` 中增加“是否属于上游故障类异常”的统一分类逻辑，限定只有可恢复错误才允许继续下一条路由
- [x] 2.3 调整 `invoke_structured_output_with_cache()` 的路由循环，使带图片请求在主路由失败后仅重试一次 fallback 路由，而 schema 校验失败、业务 validator 失败等本地错误直接终止

## 3. 日志、缓存与可观测性

- [x] 3.1 为主路由失败并准备切换 fallback 的场景增加显著 warning 日志，包含操作名、图片数量、主/备路由、错误类型和耗时
- [x] 3.2 为 fallback 成功场景增加明确的成功日志，标记 `used_fallback` 或等价语义，并记录结果来自 fallback 路由
- [x] 3.3 调整缓存身份计算逻辑，使主路由与 fallback 路由在同一请求下不会共享或覆盖缓存

## 4. 配置接入与验证

- [x] 4.1 为带图片的视觉请求配置主路由 + fallback 路由链，并确保不带图片请求保持现有行为
- [x] 4.2 使用已复现失败的 `strategy_execution_vision_faq` payload 验证主路由失败后能够自动切到 fallback 并成功返回
- [x] 4.3 使用已复现失败的 `strategy_execution_vision_multi_perspective` payload 验证主路由失败后能够自动切到 fallback 并成功返回
- [x] 4.4 补充或更新自动化测试，覆盖“带图请求 fallback 成功”“非上游错误不触发 fallback”“主/备缓存隔离”三个关键场景
