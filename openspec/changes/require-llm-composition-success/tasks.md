## 1. 校验与失败模型

- [x] 1.1 定义 LLM-B composition acceptance validator，拒绝空 sections、仅空白正文和无法构造成可用 section 的响应。
- [x] 1.2 将 acceptance validator 接入 `invoke_structured_output_with_cache()` 的 `response_validator`，确保业务无效响应不会写入缓存。
- [x] 1.3 定义 composition failure 的领域异常或等价失败对象，携带 period_id、fragment_count、失败阶段和错误原因。
- [x] 1.4 更新缓存读取路径测试，验证已有业务无效 composition 缓存会被忽略或删除。

## 2. 移除 composable fragments 机械回退

- [x] 2.1 移除 `compose_within_period_fragments_with_llm()` 中针对 composable fragments 的空响应机械映射回退。
- [x] 2.2 移除 parser failure、空正文和 cite 校验失败时的 composable fragments 机械映射成功路径。
- [x] 2.3 保留 before_all、after_all 和 preserved fragments 的机械映射路径，并用测试固定允许边界。
- [x] 2.4 处理 preserved fragments 与 composable fragments 混合失败场景，确保不会只输出 preserved fragments 并标记成功。
- [x] 2.5 删除或废弃 `_is_composition_too_compressed()`、`_MIN_COMPOSITION_LENGTH_RATIO` 和相关 warning/issue 文案。

## 3. 失败传播与产物状态

- [x] 3.1 更新 `compose_fragments()` 对单个 period composition failure 的捕获和聚合逻辑。
- [x] 3.2 将 composition failure 写入 `validation_issues`，包含 period_id 和清晰失败原因。
- [x] 3.3 确保存在 composition failure 时最终学习材料进入不可接受状态，调用方不能把结果当作完整成功产物。
- [x] 3.4 更新日志字段，记录 operation_name、period_id、fragment_count、error_type 和是否命中坏缓存。

## 4. 回归测试

- [x] 4.1 增加 LLM-B 返回 `sections: []` 时拒绝接受且不机械映射的测试。
- [x] 4.2 增加 LLM-B 返回仅空白正文 sections 时拒绝接受且不机械映射的测试。
- [x] 4.3 增加 LLM-B structured output parser failure 时显式失败的测试。
- [x] 4.4 增加 cite 缺失、未知 cite id 或引用解析失败时显式失败的测试。
- [x] 4.5 增加 before_all、after_all、preserved fragments 仍可机械映射的边界测试。
- [x] 4.6 更新或删除旧的“LLM-B 失败后机械映射成功”测试预期。
- [x] 4.7 增加 LLM-B 输出短于输入但通过 acceptance validator 时仍被接受的测试。

## 5. 验证

- [x] 5.1 运行 `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 uv run pytest tests/test_assembly_nodes.py tests/test_llm_cache.py -q`。
- [x] 5.2 运行与 System A smoke 或真实课程样本相关的最小验证，确认 LLM-B 失败会显式失败而不是生成机械映射材料。
- [x] 5.3 检查 `validation_issues.json` 和日志输出，确认失败原因足以定位 provider、period 和缓存问题。
