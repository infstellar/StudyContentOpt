## 1. 后端模型与 schema

- [x] 1.1 在 assembly 策略协议或片段模型中新增融合参与模式，并让现有策略默认进入正文融合。
- [x] 1.2 为 quiz 新增结构化 payload 模型，表达练习卡、小问、选项、正确答案、提示和解析。
- [x] 1.3 扩展 `StrategyFragment.structured_payload` 联合类型，支持 `kind="quiz"`。
- [x] 1.4 新增 quiz 策略结构化输出 schema，约束 1 到 4 个单选小问。

## 2. Quiz 策略执行

- [x] 2.1 新增 `QuizStrategy`，定义策略元数据、适用性描述、融合参与模式和原始素材需求。
- [x] 2.2 新增 quiz prompt 构造逻辑，强调快速理解检查、单选题、独立反馈和不固定递进模板。
- [x] 2.3 实现 quiz 响应到 `StrategyFragment` 的转换，确保一个 period 最多生成一个练习卡 fragment。
- [x] 2.4 将 quiz 策略接入默认策略注册表，并保持现有策略注册顺序兼容。

## 3. Composition 与产物保留

- [x] 3.1 调整 period 内正文 composition 输入选择，只传入可进入正文融合的 fragment。
- [x] 3.2 确保 quiz fragment 跳过正文融合后仍保留在最终 `LearningMaterial.fragments` 中。
- [x] 3.3 确保 quiz fragment 仍参与 cite id 分配、字幕 provenance 校验和 PPT provenance 校验。
- [x] 3.4 增加回归测试，验证 quiz 答案、提示和解析不会进入 LLM-B composition 输入。

## 4. Viewer DTO 与服务适配

- [x] 4.1 为 viewer period 新增 interactive block DTO，并定义 quiz block 结构。
- [x] 4.2 扩展 viewer structured payload DTO，支持 quiz payload。
- [x] 4.3 在材料详情组装时从 quiz fragment 构造 period interactive block。
- [x] 4.4 确保 quiz block 保留 `cite_id`，并能复用 citation source/provenance 展示。
- [x] 4.5 增加 webapp API 测试，覆盖 quiz interactive block、空 interactive blocks 和非 quiz 兼容行为。

## 5. 前端交互卡

- [x] 5.1 扩展前端 viewer 类型定义，支持 period interactive blocks 和 quiz payload。
- [x] 5.2 新增 quiz 练习卡组件，支持单选作答、独立反馈、提示和解析展示。
- [x] 5.3 在 period 阅读流中渲染 quiz interactive block，且不破坏现有 section、slide 和 cite 交互。
- [x] 5.4 增加前端组件测试，覆盖作答反馈、答案隐藏和多小问独立状态。

## 6. 验证与文档收口

- [x] 6.1 增加 assembly 单元测试，覆盖 quiz payload 构造、题目数量边界和单选约束。
- [x] 6.2 增加端到端或 API 级样例测试，验证 quiz 从策略 fragment 到 viewer DTO 的完整链路。
- [x] 6.3 运行后端测试和前端测试，确认现有 FAQ、cite provenance 和正文 composition 行为未回退。
- [x] 6.4 根据第 4 点和第 6 点后续讨论结果，补充或调整 quiz `content` 呈现与 LLM-A 编排适用性文档。
