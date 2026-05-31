## 1. 策略实现

- [x] 1.1 新增 `WorkedExampleStrategy` 模块，继承普通 LLM 教学策略基类，并补充中文文件级、类级和函数级 docstring。
- [x] 1.2 配置策略元数据：`name="worked_example"`、single-period 输入、within-period 输出、正文融合模式、稳定 `source_tag`、description、applicability hint 和 integration hint。
- [x] 1.3 编写 worked example 专属 task instruction，要求小例子、2 到 5 步逐步讲解、步骤与抽象概念映射、结尾回扣概念，并允许不适用时返回空 fragments。
- [x] 1.4 确保策略使用普通 `LLMStrategyFragmentResponse` 和 `StrategyFragment`，不新增 worked example 专用 structured payload。
- [x] 1.5 在默认策略注册表中注册 `WorkedExampleStrategy`，并保持 `statement` mandatory baseline 行为不变。

## 2. 正文融合与角色约束

- [x] 2.1 确认 worked example fragment 默认 `composition_mode` 为 `compose_into_article`，不会进入 period interactive block 路径。
- [x] 2.2 确认 worked example prompt 要求返回合法 `section_id`，并要求 `contribution_role` 使用 `example`。
- [x] 2.3 检查 section contribution 适配和 section composer 输入，确保 `example` 角色能保留并进入正文融合。
- [x] 2.4 确认 worked example 会读取 statement baseline，并在 prompt 中明确避免重复 baseline 的基础定义、主线推导和已有充分示例。

## 3. LLM 路由与配置

- [x] 3.1 检查新增 operation name：`strategy_execution_text_worked_example` 与 `strategy_execution_vision_worked_example` 是否能被当前默认 text/vision route chain 覆盖。
- [x] 3.2 检查并按需更新 `config/llm_route_chains.yaml`；如果不新增显式路由，在任务完成记录中说明默认路由已经覆盖的原因。
- [x] 3.3 检查并按需更新 `config/llm_route_chains.example.yaml`；如果不新增示例路由，在任务完成记录中说明保持示例配置简洁的原因。

## 4. 测试

- [x] 4.1 新增或更新策略注册测试，验证默认 registry 包含 `worked_example`，且策略目录暴露正确 description 和 applicability hint。
- [x] 4.2 新增 prompt 测试，验证 worked example prompt 包含 step-by-step、抽象映射、回扣概念、`section_id`、`contribution_role="example"`、baseline 互补和 provenance 约束。
- [x] 4.3 新增 fragment 构造测试，验证模型返回 `contribution_role="example"` 时 fragment 保留 example 角色、section id 和来源 id。
- [x] 4.4 新增或更新 composition 相关测试，验证 worked example 作为可融合正文片段进入 composition 输入，且不会被归入 interactive blocks。
- [x] 4.5 运行 assembly 相关后端测试，至少覆盖 `tests/test_assembly_nodes.py` 以及与策略 prompt/registry 相关的测试文件。

## 5. OpenSpec 校验

- [x] 5.1 运行 `openspec status --change add-worked-example-strategy`，确认 proposal、design、specs 和 tasks 均已完成。
- [x] 5.2 运行 `openspec validate add-worked-example-strategy --strict` 或项目当前等价校验命令，确认 spec 格式和需求场景有效。
