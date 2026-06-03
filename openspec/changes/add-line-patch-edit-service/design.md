## Context

当前学习材料主要以 section 级 Markdown 组织，正文渲染已经稳定，但没有统一的 line 级编辑层。我们希望把 Codex 式的“带上下文的局部补丁”抽象成共享基础服务，用于未来的 PPT 正文插入和 System B 的局部文本修改。

这一设计需要兼顾三个约束：

- line 级粒度足够轻，能直接表达“插在某一行前后”。
- 校验必须足够强，避免仅凭行号导致错插或误改。
- 源内容必须保持不变，补丁应作为 `learning_material.json` 中的独立记录保存，方便回放和重算。
- 一次编辑轮次可以包含多个 patch，版本推进应以 patch batch 为单位，而不是按单条 patch 递增。
- 行号和 line snapshot 始终以最新投影为准，缓存只保留最新版本，下一轮 patch 必须基于当前 latest projection。

## Goals / Non-Goals

**Goals:**

- 提供统一的 period-section-line 编辑坐标。
- 允许 line 级插入、替换和删除操作。
- 通过统一的 `match` 字段做上下文校验，防止漂移。
- 保持服务可被 System A 和 System B 复用。
- 让补丁应用结果可回放、可重算、可诊断。

**Non-Goals:**

- 不引入完整的 Markdown AST 编辑器。
- 不做字符级或句子级编辑坐标。
- 不做可视化富编辑器或协同编辑。
- 不在本次变更中实现具体的 PPT 插入业务逻辑。
- 不新增任何 LLM 路由或模型调用入口。

## Decisions

### 1. 使用物理行作为编辑单位

服务以 section 源 Markdown 字符串的物理行作为最小编辑单位，行号从 1 开始，空行也保留。LLM 或调用方看到的锚点使用 `period_id + section_id + line_id`，例如 `P03 / P03-S02 / L003`。行快照不基于前端自动换行或视觉排版生成，避免同一内容在不同 viewport 下得到不同坐标。
line snapshot 的来源必须是当前 latest projection，而不是更早的历史版本。也就是说，每当一批 patch 成功后，系统必须先生成新的投影，再基于该投影重新编号 line_id；旧版本的 line_id 不得继续作为后续编辑的默认坐标。`line_id` 只在同一个 `base_version` 或 latest projection 内稳定，不能跨版本解释。

备选方案是使用 paragraph AST 或字符 offset。AST 语义更强，但会引入 Markdown 结构解析和重排问题；字符 offset 更脆，和 Codex 式补丁体验也不一致。因此第一版选择物理行。

### 2. 采用统一的 `target + match + payload` 补丁协议

每个 patch record 使用统一结构表达操作：

```json
{
  "op": "insert_after",
  "target": {
    "period_id": "P03",
    "section_id": "P03-S02",
    "start_line": 3,
    "end_line": 3
  },
  "match": {
    "text": "当极点位于左半平面时，系统响应会逐渐衰减。"
  },
  "payload": {
    "kind": "slide",
    "slide_id": "S012",
    "caption": "左半平面极点与稳定响应"
  }
}
```

`target` 负责表达作用范围；`match` 负责校验目标内容是否仍然匹配；`payload` 负责承载插入或替换内容。`insert_before` 与 `insert_after` 使用单行 target，`replace_line`、`replace_range` 和 `delete_range` 使用同一 target 结构表达范围。第一版只允许 patch 作用于单个 section 内，不支持跨 section range。对于 range 操作，`match.text` 必须是目标范围内所有物理行按 `\n` 拼接后的原始文本；对于单行操作，`match.text` 是目标行原文。

备选方案是只信任 line number。这个方案实现最简单，但在正文重排、补行或删行后很容易漂移，因此不采用。

### 3. patch record 进入 `learning_material.json` 的独立列表

patch record 不写入 `ComposedSection.content`，也不把 slide 或替换文本直接拼进正文字符串。最终学习材料新增顶层 `line_patches` 列表，例如：

```json
{
  "sections": [
    {
      "section_id": "P03-S02",
      "content": "原始正文 Markdown ..."
    }
  ],
  "line_patches": [
    {
      "patch_id": "lp_P03_S02_0001",
      "op": "insert_after",
      "target": {
        "period_id": "P03",
        "section_id": "P03-S02",
        "start_line": 3,
        "end_line": 3
      },
      "match": {
        "text": "当极点位于左半平面时，系统响应会逐渐衰减。"
      },
      "payload": {
        "kind": "slide",
        "slide_id": "S012",
        "caption": "左半平面极点与稳定响应"
      }
    }
  ]
}
```

这里使用列表而不是按行号组织的 dict，因为同一行可能存在多个 patch，patch 顺序也会影响最终渲染。消费方可以按需把列表索引成 `section_id -> line_number -> patches` 的运行时字典。

latest projection 是运行时缓存，不是源数据。重新加载 `learning_material.json` 或进程重启后，系统必须从原始 section 内容和按 batch 顺序保存的 `line_patches` 重建 latest projection。若重建过程中发现 patch 冲突，系统应拒绝把该投影标记为 latest，并返回可诊断错误。

备选方案是直接就地修改 section 文本。这个方案简单，但会丢失历史、难以回放，也不利于后续 System B 复用，因此不采用。

### 4. 统一服务供多系统复用

服务不绑定 PPT。它只定义通用 line patch 语义，PPT 插入、System B 的局部文本修改、后续其他文本操作都可以复用同一套补丁模型。
实现上应新增共享模块，例如 `src/study_content_opt/material_editing/`，承载 line patch 的模型、snapshot、projection 和服务逻辑。该模块不得 import `system_a` 或 `system_b`；System A 和 System B 只能通过 adapter 把各自数据转换为共享服务输入。

备选方案是为 PPT 单独做一个插入器，再为 System B 单独做编辑器。这个方案短期实现快，但会复制一套行定位和冲突校验逻辑，后期维护成本更高。

### 5. 使用批次级版本追踪当前投影

一次编辑轮次对应一个 patch batch，batch 以 `base_version` 为输入，以 `result_version` 为输出。batch 内可以包含多个 patch，执行器必须按顺序应用同一批次内的 patch，并在 batch 成功后整体递增版本。若 batch 内任一 patch 冲突，整个 batch 必须失败，`result_version` 不得产生。

batch 是版本推进的原子单位。服务必须在内存中的 working projection 上尝试应用整批 patch；只有全部 patch 通过校验并成功应用后，才能持久化 batch、更新 `line_patches` 并生成 `result_version`。若任一 patch 失败，服务不得写入该 batch 的任何部分。batch 内后一个 patch 的 `target` MUST 以上一个 patch 已应用后的 working projection 为准，也就是说，patch 序列是按顺序消费和重定位的，而不是一次性对原始 base_version 做静态求值。

备选方案是为每个 patch 单独生成 version。这个方案会把一次编辑拆得过碎，不利于表达“这一轮编辑的整体结果”，也会让下游更难理解当前投影状态，因此不采用。

## Risks / Trade-offs

- [Risk] 物理行对 Markdown 结构不敏感，可能把标题、列表或代码块当作普通行。→ Mitigation: 第一版明确只做 line 级补丁，不承诺结构语义；必要时由上层调用方避免在不适合的区域落 patch。
- [Risk] 行号仍可能因正文重算而漂移。→ Mitigation: 强制使用 `match.text` 或内容指纹做校验，拒绝过期补丁。
- [Risk] patch 记录和源内容分离后，调用方需要额外维护渲染逻辑。→ Mitigation: 让服务同时输出可直接渲染的 patched view，并在 viewer/consumer 层统一应用。
- [Risk] 一批 patch 中的后续 patch 可能受前序 patch 偏移影响。→ Mitigation: batch 内按稳定顺序执行，并在应用时由执行器维护行偏移或重新定位逻辑。
- [Risk] 旧版 line 坐标被复用会让 patch 基于错误文本执行。→ Mitigation: patch 请求必须携带 `base_version`，系统只接受基于当前 latest projection 的请求。
- [Risk] 进程重启后 latest projection 缓存丢失。→ Mitigation: 从源 section 内容和已持久化 patch batch 重建 latest projection，并用测试覆盖。
- [Risk] 过早支持过多 patch 操作会扩大实现面。→ Mitigation: 保持操作集合清晰，但第一版只让核心操作进入稳定 API。

## Migration Plan

1. 新增共享 line patch 模型与服务接口。
2. 将共享模块放在 `src/study_content_opt/material_editing/`，避免依赖 System A 或 System B。
3. 为 section 内容构建 line snapshot 与校验逻辑。
4. 在 `LearningMaterial` 中增加向后兼容的 `line_patches` 列表字段。
5. 实现 patch batch 与版本推进逻辑。
6. 实现 latest projection 缓存，只保留当前版本的 line 视图。
7. 实现从源内容和 patch log 重建 latest projection 的逻辑。
8. 实现 patch 应用和冲突拒绝。
9. 补充单元测试覆盖插入、替换、删除、批次版本、latest projection 重建和上下文失配。
10. 后续再让 System A 的 PPT 插入与 System B 的局部文本修改接入该服务。

回滚时，只需让上层消费者回到原有正文渲染路径，源内容无需迁移。

## Open Questions

当前没有阻塞实现的开放问题。第一版保留空行作为可编辑物理行，patch record 进入 `learning_material.json` 的顶层 `line_patches` 列表，并支持 `insert_before`、`insert_after`、`replace_line`、`replace_range` 和 `delete_range`。
