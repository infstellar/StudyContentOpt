## 实现说明

### 下载脚本行为

- `courses/download_course_materials.sh` 只调用后端 manifest API，不再调用旧整包 zip 下载路径。
- 新资料写入 `courses/<course_id>/<sub_id>/`；旧 `courses/<course_id>/<1..n>/` 目录不会被泛删。
- 单个课次会先下载到临时目录，所有文件成功后再替换对应 `sub_id` 目录，避免失败时破坏已有稳定目录。
- 单个课次的文件下载失败、404 或缺课件时视为不完整课次；脚本会跳过该课次并输出 summary。
- 本地 `.course_materials_manifest.json` 只记录成功下载课次的稳定身份、当前排序顺序和下载文件信息；跳过课次不写入本地 manifest，也不写入 `courses/course_registry.json`。
- `-o/--output` zip 输出参数已停用，因为脚本不再保存整包 zip。

### 课程运行身份解析

- `lesson_id` 首选语义是稳定 `sub_id`。
- 如果本地 `.course_materials_manifest.json` 能将旧排序序号映射到 `sub_id`，CLI、Studio helper 和 tmux 入口都会通过统一 resolver 使用稳定目录与 `courses_<course_id>_<sub_id>` material key。
- 旧排序序号只基于当前成功下载集合，不承诺跨下载稳定；跳过课次后续补齐时，后续课次的 `order` 可能重排。
- 如果本地 manifest 不存在或无法映射，旧数字目录和旧 `courses_<course_id>_<序号>` registry 项仍可作为 legacy 输入读取。

### Registry 边界

- 下载脚本不新增、不隐藏、不删除 `courses/course_registry.json` 条目。
- 新 `courses_<course_id>_<sub_id>` material key 仍由现有 registry 流程或人工维护。
- 旧 registry 项和旧 artifacts 保持只读兼容；不会自动迁移到新 key。

### LLM Route

本变更不新增、不重命名任何 LLM `operation_name`，也不改变 provider 调用入口；因此无需更新 `config/llm_route_chains.yaml` 或 `config/llm_route_chains.example.yaml`。
