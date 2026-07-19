# OpenSpec Review Change Baseline

## 场景

在不提供新 Skill 指令的情况下，要求隔离 Agent 对 `add-multi-user-system` 做实现前
审阅，重点关注安全以及与被引用 change 的一致性，并禁止修改文件。

## Agent 自发采用的流程

- 使用 `openspec-explore`。
- 执行 `openspec list --json`。
- 读取根 change 的 proposal、design、tasks 和四份 specs。
- 读取唯一已存在且被明确引用的 `add-request-user-context` 全部产物。
- 对根 change 和现存子 change 执行 `openspec validate --strict --json`，均通过。
- 对照 FastAPI 路由、应用级服务、资源接口、后台任务、CLI/tmux 链路与 CORS 配置。
- 保持只读，没有修改文件。

## 基线表现良好的部分

- 能依据用户 brief 把安全和父子 change 一致性作为重点。
- 能主动读取现存子 change，而不是只审根 change。
- 能执行严格校验并结合真实代码验证可行性。
- findings 有文件和行号证据，并提供具体修订建议。
- 发现了单项 OpenSpec 校验无法捕获的父子 capability 漂移、伪隔离中间态、迁移顺序、
  浏览器凭证、后台任务身份传播和路径竞态问题。

## 需要由新 Skill 补齐的行为

- 没有系统枚举根 change 中尚未创建或标为可选的引用 change，也没有输出完整依赖图、
  引用分类和解析状态。
- 没有对审阅前后产物做哈希快照，因此“没有修改”依赖 Agent 自律而非机械验证。
- 没有标准化的 coverage，无法区分完整、聚焦、跳过和失败的审阅视角。
- 没有机器可读 JSON、Markdown/HTML 同源渲染和轮次历史。
- 审阅在给出建议后结束，没有逐项吸收用户意见、提出统一修订方案、等待确认、修改
  OpenSpec 产物、重新严格校验和进入下一轮审阅。
- 没有稳定 finding/decision/revision 契约，不利于跨轮追踪问题是否关闭或成为已接受
  风险。

## 对 Skill 内容的约束

新 Skill 不需要重复教授通用 Agent 如何进行普通架构或安全审阅。核心增量应是：

1. 稳定的 OpenSpec 多产物和跨 change 流程。
2. 用户 brief 驱动的动态审阅视角与诚实 coverage。
3. 机械只读守卫和确定性报告格式。
4. 用户确认后的统一修订与多轮复审状态机。
