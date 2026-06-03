## Why

当前课程资料下载脚本把可导出课次按时间重排后写入 `courses/<course_id>/<1..n>/`。如果中间某个视频第一次未解析、后续才解析，后面的课次会被重新编号，导致课程目录、`material_key`、artifact 路径和历史画像/问答引用发生身份漂移。

这次变更要把课次身份从“当前可导出集合中的排序号”迁移到稳定的后端 `sub_id`，同时保留旧数字序号入口作为临时 convenience，避免已有材料和产物被立即破坏。

## What Changes

- 课程资料下载脚本使用后端 manifest 逐文件下载路径，将新资料写入 `courses/<course_id>/<sub_id>/`，不再把排序序号写入目录名。
- 保留按字幕标题提取实际上课时间的排序能力，但排序只用于 manifest/index 和批处理顺序，不再决定目录身份。
- 新增或维护 `courses/<course_id>/.course_materials_manifest.json`，只记录成功下载课次的 `order`、`sub_id`、标题、视频名和文件校验信息；跳过课次视为不存在。
- `study-content-opt run --course-id --lesson-id` 的 `lesson_id` 默认解释为稳定 `sub_id`；旧序号输入可通过当前本地 manifest 的 `order -> sub_id` convenience 映射解析，但不承诺跨下载稳定。
- 新生成的 `material_key` 和默认 artifact 路径使用 `courses_<course_id>_<sub_id>`，旧 `courses_<course_id>_<序号>` registry 项和 artifacts 保持只读兼容。
- 下载脚本延续既有职责边界，不自动写入 `courses/course_registry.json`；新 registry 条目仍由现有流程或人工维护。
- 下载脚本不自动删除旧 `1..n` 数字目录；如需清理，应通过显式迁移或人工确认完成。
- **BREAKING** 新下载和新运行的课程资料身份改为 `sub_id`，不再以时间排序序号作为新 material identity。

## Capabilities

### New Capabilities

- `course-lesson-identity`: 定义课程课次使用稳定 `sub_id` 作为资料目录、CLI 解析、material key 和 artifact 默认路径的身份契约，并定义旧序号的临时 convenience 解析语义。

### Modified Capabilities

无

## Impact

- 影响 `courses/download_course_materials.sh` 的 manifest 下载、目录命名、清理策略和本地 manifest/index 落盘。
- 影响 `src/study_content_opt/course_inputs.py` 和 CLI 的 `lesson_id` 解析语义、错误提示和默认 `material_key` 构造。
- 影响 `courses/course_registry.json` 的新增条目命名方式；旧条目需要继续可读。
- 影响 `run_course_in_tmux.sh`、Studio 课程启动脚本和相关测试中对课次 ID 的传参习惯。
- 影响已有 `tests/test_download_course_materials_script.py`、`tests/test_cli.py` 和 dev launcher 测试中对 `1..n` 目录的断言。
- 不改变 System A 学习材料 JSON schema、viewer DTO 或现有 artifact 内容结构。
