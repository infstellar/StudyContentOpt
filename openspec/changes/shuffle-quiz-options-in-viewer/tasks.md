## 1. 前端实现

- [x] 1.1 在 Quiz 组件或相邻工具模块中实现确定性 shuffle 函数，使用稳定 seed 生成展示用选项顺序，并补充中文 docstring/注释说明调用场景。
- [x] 1.2 修改 `QuizInteractiveBlock.vue`，让模板遍历展示用选项数组，同时保留原始 `option_id`、`correct_option_id` 和现有作答状态结构。
- [x] 1.3 确认本变更不新增或重命名任何 LLM 调用层、operation_name、策略执行层或 provider 调用入口，因此不修改 `config/llm_route_chains.yaml` 与 `config/llm_route_chains.example.yaml`。

## 2. 自动化测试

- [x] 2.1 扩展 `QuizInteractiveBlock.spec.ts`，覆盖选项展示顺序经过稳定随机化且原始 payload 不被改写。
- [x] 2.2 扩展 `QuizInteractiveBlock.spec.ts`，覆盖打乱展示顺序后选择正确/错误选项仍按原始 `option_id` 判题。
- [x] 2.3 运行 `npm --prefix frontend/render-basic test -- QuizInteractiveBlock` 或项目现有等价前端测试命令。

## 3. 浏览器验证

- [x] 3.1 运行 `./run_dev_stack_in_tmux.sh --no-attach` 重启前后端联调环境。
- [x] 3.2 使用当前最新一次有效运行生成的 artifacts 打开包含 Quiz interactive block 的材料，不直接复用过期产物。
- [x] 3.3 在浏览器中验证 Quiz 选项顺序、单选作答、答对/未答对反馈、提示展开和解析展示均正常。
- [x] 3.4 切换 period 后回到同一 Quiz，并刷新页面后再次打开同一材料，确认同一题选项顺序稳定。
