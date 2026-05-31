## ADDED Requirements

### Requirement: Viewer MUST display quiz options in a stable randomized order

viewer 渲染 Quiz 单选题时，MUST 为每个小问生成展示用选项顺序，该顺序 MUST 基于稳定字段确定性随机化，且 MUST NOT 改写 API 返回的原始 `structured_payload`。

#### Scenario: Quiz 选项展示顺序经过稳定随机化
- **WHEN** 前端渲染包含多个选项的 Quiz 小问
- **THEN** 前端使用稳定随机化后的展示顺序渲染选项
- **AND** 该顺序由当前 block、question 和选项内容等稳定字段决定

#### Scenario: 同一题重渲染时选项顺序保持稳定
- **WHEN** 同一个 Quiz 小问因组件重新渲染、切换 period 后返回或刷新同一材料而再次展示
- **THEN** 选项展示顺序与上一次展示保持一致

#### Scenario: 展示随机化不改变原始载荷
- **WHEN** 前端生成 Quiz 选项展示顺序
- **THEN** `structured_payload.questions[].options` 的原始数组内容保持不变
- **AND** `option_id` 与 `correct_option_id` 保持 API 返回值

### Requirement: Quiz answer evaluation MUST remain based on original option ids

viewer 的 Quiz 判题逻辑 MUST 继续基于原始 `option_id` 与 `correct_option_id` 判断答案，展示顺序随机化 MUST NOT 影响提示、解析和答题反馈。

#### Scenario: 打乱展示顺序后仍能正确判题
- **WHEN** 用户选择任意展示位置上的选项
- **THEN** 前端使用该选项的原始 `option_id` 更新作答状态
- **AND** 前端将该 `option_id` 与原始 `correct_option_id` 比较后展示答对或未答对反馈

#### Scenario: 提示和解析不受选项顺序影响
- **WHEN** 用户展开提示或在作答后查看解析
- **THEN** 前端展示当前小问对应的 `hint` 和 `explanation`
- **AND** 展示内容不依赖选项在界面中的位置
