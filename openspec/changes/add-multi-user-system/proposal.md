## Why

当前项目仍以单用户全局目录保存课程、材料、问答、会话、画像和生成产物。多用户改造横跨身份解析、路径安全、业务存储和旧数据迁移，必须拆成多个边界清楚的子 change，避免单个 change 同时修改所有数据链路。

本 change 只管理多用户改造的子 change 清单、实施顺序和整体完成条件。每项具体系统行为由对应子 change 的 spec 独立定义。

## What Changes

- 建立多用户系统的必需子 change 清单和推荐实施顺序。
- 规定总 change 不直接实现业务功能，也不重复定义用户身份、路径解析、材料读取或数据隔离的详细规范。
- 规定所有必需子 change 全部实施、验证并归档后，总 change 才能标记完成并归档。
- 规定前端当前用户状态接口和生产认证属于当前阶段的可选增强，不阻塞总 change 完成。
- 规定第一子 change `add-request-user-context` 只负责开发环境的请求用户身份解析；真正的数据隔离由后续子 change 完成。
- 规定问答后台任务的用户身份传播由负责 System B 数据隔离的子 change 完成。

## Capabilities

### New Capabilities

- `multi-user-system-rollout`: 定义多用户总 change 的必需子 change、可选子 change、完成门槛和归档顺序。

### Modified Capabilities

无。

## Impact

- 本 change 不直接修改业务代码、运行配置、数据目录或前端页面。
- 后续实现工作全部在对应子 change 中完成，并由对应子 change 的 spec 和 tasks 验收。
- 总 change 只在所有必需子 change 已实施、验证并归档后完成，且必须最后归档。
