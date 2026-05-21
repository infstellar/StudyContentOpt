## 1. 配置模型与示例文件

- [x] 1.1 在配置层新增 `SCO_LLM_WRITING_STYLE_PROMPTS_FILE` 对应字段，并支持从 YAML 文件读取文风配置。
- [x] 1.2 定义文风配置的数据结构，区分 key 不存在和 key 存在但值为空字符串。
- [x] 1.3 新增 `config/llm_writing_styles.example.yaml`，覆盖 default、providers、models 和少量典型 operations 的写法，不要求列出完整 operation 清单。
- [x] 1.4 更新 `.env.example`，说明新 YAML 文件入口和旧 `SCO_LLM_WRITING_STYLE_PROMPT` 的兼容回退关系。

## 2. 文风解析器

- [x] 2.1 新增文风 resolver，输入 settings、operation_name、model_role 和可选 route_override，输出文风文本、匹配来源和稳定 hash。
- [x] 2.2 实现匹配优先级：operation 具体模型、operation provider、operation default、模型、provider、default、旧字段回退。
- [x] 2.3 确保显式空字符串会关闭文风提示，并阻止继续回退到更通用配置或旧字段。
- [x] 2.4 为 YAML 文件缺失、解析失败、结构非法提供包含路径和原因的错误信息。

## 3. Prompt 调用链接入

- [x] 3.1 移除 prompt 模板层的 provider 判断，让模板只接收最终 `style_instruction` 字符串。
- [x] 3.2 系统 A 的 section planning、策略执行、FAQ、Quiz、原始资料解释、原始资料重述和 composition 调用点改为使用 resolver 结果。
- [x] 3.3 普通策略的 text 与 vision 路径分别按主文本路由或主视觉路由解析文风；第一版不为 route chain fallback 单独重生成 prompt。
- [x] 3.4 保持 viewer 文本润色继续使用独立的 `SCO_VIEWER_TEXT_POLISHING_STYLE_PROMPT`，不纳入本 resolver。

## 4. 缓存与调试记录

- [x] 4.1 将实际文风提示或其 hash、匹配来源加入相关 `cache_input_payload`，确保文风变化影响缓存签名。
- [x] 4.2 在 LLM debug trace 中记录文风是否注入、匹配来源、长度和 hash。
- [x] 4.3 在示例配置和测试说明中记录第一版 fallback 假设：fallback 应为同类模型或同类文风策略，跨 provider fallback 不保证重新解析文风。

## 5. 测试与验证

- [x] 5.1 增加配置层测试，覆盖 YAML 加载、非法文件、旧字段回退和显式空字符串禁用。
- [x] 5.2 增加 resolver 测试，覆盖所有匹配优先级、精确模型匹配、未配置 operation 时回退到 provider/model 级文风，以及不支持通配符的行为。
- [x] 5.3 增加 assembly prompt 测试，断言 OpenAI 路由注入文风、Gemini 显式空配置不注入文风。
- [x] 5.4 增加缓存或 debug 相关测试，断言文风 hash 或匹配来源进入缓存输入和调试记录。
- [x] 5.5 运行配置、provider、assembly prompt 和 LLM cache 相关测试。
