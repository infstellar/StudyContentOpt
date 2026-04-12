## 1. 配置与调试 trace 骨架

- [x] 1.1 在 `src/study_content_opt/config.py` 增加 LLM 原始调试记录开关与输出子目录配置，默认启用并明确默认目录为 `.cache/llm_debug/`
- [x] 1.2 在 `src/study_content_opt/providers/llm_cache.py` 中实现调试 trace 会话、文件路径生成和最终 JSON 落盘骨架
- [x] 1.3 在 provider 层补充原始 payload 调试序列化辅助函数，稳定处理 `BaseMessage`、`BaseModel`、异常对象、bytes 等非原生 JSON 类型

## 2. 主调用链路接入

- [x] 2.1 在 `invoke_structured_output_with_cache()` 的主结构化调用路径中接入 trace 记录，保存调用级元数据、原始 `invoke_input`、原始模型返回值和最终结果摘要
- [x] 2.2 处理 cache hit 与最终成功/失败收尾逻辑，确保只有真实 provider 调用会生成 trace，且每次高层调用只写出一份调试文件

## 3. 恢复与 fallback 链路接入

- [x] 3.1 为 OpenAI streaming structured fallback 接入独立 trace 事件，记录其输入、原始输出文本和恢复结果
- [x] 3.2 为 Gemini 本地修复、原始 `invoke()` 修复和第二次 structured 尝试接入独立 trace 事件，并把命中的恢复策略写入最终摘要
- [x] 3.3 为多路由 fallback 场景接入按顺序的失败/成功事件记录，确保主路由失败与 fallback 路由成功会出现在同一份 trace 中

## 4. 测试与验证

- [x] 4.1 在 `tests/test_llm_cache.py` 补充调试记录关闭、单路由成功、主路由失败后 fallback 成功等场景测试，验证 trace 文件数量与关键字段
- [x] 4.2 补充 OpenAI streaming fallback、Gemini 修复路径和非 JSON 原生对象序列化场景测试，验证调试 trace 的事件结构完整性
- [x] 4.3 运行相关测试，确认新增调试记录能力不会破坏现有缓存、fallback 与结构化恢复逻辑
