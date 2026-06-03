## 1. 下载脚本与本地 manifest

- [x] 1.1 将 `courses/download_course_materials.sh` 从 `GET /api/v1/courses/<course_id>/materials/download` 改为调用 `GET /api/v1/courses/<course_id>/materials/manifest`。
- [x] 1.2 解析并校验 manifest JSON，要求每个可导出课次包含稳定 `sub_id` 和 `files[]` 下载清单。
- [x] 1.3 按 `files[].download_url` 逐文件下载字幕与 courseware，支持相对 URL 按 `API_BASE` 解析、绝对 URL 直接请求。
- [x] 1.4 将新下载资料写入 `courses/<course_id>/<sub_id>/`，并把 `subtitle_ragflow.md` 统一落盘为 `subtitle_ragflow.txt`。
- [x] 1.5 实现单文件重试与校验：字幕优先使用 manifest 的 `sha256`，课件使用响应头 `X-Checksum-SHA256` 和 `Content-Disposition`。
- [x] 1.6 生成或更新 `courses/<course_id>/.course_materials_manifest.json`，记录成功下载课次的 `order`、`sub_id`、标题、视频名、下载 URL、文件名、大小和校验信息。
- [x] 1.7 移除旧整包 zip 下载 fallback；manifest 不可用或请求失败时明确报错并停止。
- [x] 1.8 移除或禁用旧 `-o/--output` zip 输出参数，避免用户误以为脚本仍会保存整包 zip。
- [x] 1.9 移除“删除所有数字目录”的清理策略，改为只更新当前目标 sub_id 目录，并保留旧序号目录。
- [x] 1.10 跳过不完整课次，不创建不完整目录、不写入本地 manifest，并输出跳过 summary。

## 2. 课程身份解析与兼容

- [x] 2.1 扩展 `course_inputs.py`，新增读取 `.course_materials_manifest.json` 并解析 `order -> sub_id` 的 helper。
- [x] 2.2 修改 `resolve_course_identity_inputs()`，优先按 `lesson_id` 作为 sub_id 解析稳定目录和 `courses_<course_id>_<sub_id>` material key。
- [x] 2.3 为旧序号输入增加 convenience 路径：当稳定 sub_id 未命中时，通过当前 manifest 映射到 sub_id 后继续解析，不承诺跨下载稳定。
- [x] 2.4 保留 legacy fallback：manifest 不存在或无法映射时，仍允许解析旧 `courses/<course_id>/<序号>/` 和旧 `courses_<course_id>_<序号>` registry 项。
- [x] 2.5 更新 CLI 错误提示和 docstring，说明 `lesson_id` 首选语义已变为 sub_id，旧排序序号仅作为当前 manifest convenience 输入。

## 3. Registry、脚本入口与迁移边界

- [x] 3.1 明确并实现新运行默认 `material_key` 为 `courses_<course_id>_<sub_id>`，默认 artifact 路径来自对应 registry 项。
- [x] 3.2 检查 `run_course_in_tmux.sh` 和 Studio 课程启动 helper，确保传入 sub_id 时能正常启动课程运行。
- [x] 3.3 保持旧 registry 项可读，不自动删除或改写 `courses_<course_id>_<序号>`。
- [x] 3.4 在实现说明中记录旧序号目录和旧 artifacts 的兼容状态，避免误以为已自动迁移。
- [x] 3.5 在实现说明中记录下载脚本不维护 `courses/course_registry.json`，新 material key 仍由现有 registry 流程或人工维护。

## 4. 测试覆盖

- [x] 4.1 更新 `tests/test_download_course_materials_script.py`，断言标准资料包整理到 sub_id 目录而不是 `1..n`。
- [x] 4.2 增加“中间课次后补解析”回归测试，确认已有 sub_id 目录不会因新课次加入而改名，但成功下载集合 order 可重排。
- [x] 4.3 增加 manifest 逐文件下载测试，覆盖 manifest 端点调用、相对/绝对下载 URL、字幕 hash 校验、courseware 文件名解析和单文件重试。
- [x] 4.4 增加 manifest 不可用的失败测试，确认不会调用旧整包下载 fallback，且旧 `-o/--output` zip 参数不会静默生效。
- [x] 4.5 更新 `tests/test_cli.py`，覆盖 sub_id 作为 lesson_id、旧序号通过当前 manifest 映射、legacy 旧目录 fallback 三种路径。
- [x] 4.7 增加不完整课次跳过测试，确认跳过课次不写入本地 manifest。
- [x] 4.6 更新 dev launcher 或 tmux 启动相关测试，确认课程身份传参语义与新 sub_id 目录一致。

## 5. 验证与收尾

- [x] 5.1 运行下载脚本相关测试：`python -m pytest tests/test_download_course_materials_script.py`。
- [x] 5.2 运行课程输入和启动相关测试：`python -m pytest tests/test_cli.py tests/test_dev_launcher.py`。
- [x] 5.3 运行 course registry 和 webapp 材料列表相关测试，确认已登记的新旧 material key 均可按现有规则读取。
- [x] 5.4 手工用本地 61225 manifest 验证一次真实课程下载到 sub_id 目录，并确认 `.course_materials_manifest.json` 内容按上课时间排序。
- [x] 5.5 记录无需更新 LLM route 配置的原因：本变更不新增、不重命名任何 LLM operation_name，也不改变 provider 调用入口。
