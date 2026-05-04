## Why

当前 viewer 的“正文字号”只会影响主阅读区 section 正文，`Period Summary`、cite/fragment 来源正文，以及字幕 / PPT 证据中的解释文本没有同步跟随调整。用户在放大或缩小字号后，会看到主正文与补充阅读内容的视觉密度明显不一致，影响连续阅读体验，因此需要把字号控制提升为统一的阅读层能力。

## What Changes

- 将 viewer 的正文字号控制从“只影响 section 正文”扩展为“统一影响核心阅读内容”。
- `Period Summary` 必须随正文字号同步调整。
- cite pinned modal 中的 fragment / source 来源正文必须随正文字号同步调整。
- cite 证据面板中字幕卡片的“解释”文本和 PPT 卡片中的解释性文本必须随正文字号同步调整。
- 按钮、badge、时间戳、页码、标签等操作型或元信息元素继续保持原有视觉密度，不纳入这次同步范围。
- 保持现有字号输入、localStorage 持久化和阅读状态流不变，不引入新的用户配置入口。

## Capabilities

### New Capabilities

- `viewer-reading-font-size`: 定义 viewer 阅读字号对正文、summary、fragment 来源正文与证据解释文本的统一联动契约，以及非阅读元信息元素的排除范围。

### Modified Capabilities

- 无

## Impact

- 受影响前端代码：
  - `frontend/render-basic/src/App.vue`
  - `frontend/render-basic/src/style.css`
  - `frontend/render-basic/src/components/MarkdownContent.vue`
- 受影响测试：
  - `frontend/render-basic/src/App.spec.ts`
  - `frontend/render-basic/src/components/MarkdownContent.spec.ts`
- 不新增后端 API，不修改 `learning_material.json` 结构。
- 不引入新的第三方依赖。
