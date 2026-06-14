## 1. 服务语义与冲突规则

- [x] 1.1 梳理 `MaterialLinePatchService` 当前顺序应用路径，确认 `apply_patch_batch()` 与 `rebuild_latest_projection()` 共用的内部应用函数
- [x] 1.2 将 batch 应用拆分为 base snapshot 校验阶段和 section materialization 阶段
- [x] 1.3 实现所有 patch 基于同一 `base_version` line snapshot 校验 `target` 和 `match`
- [x] 1.4 实现 batch 内冲突检测，允许同一行多个 `insert_before` / `insert_after`，拒绝重叠 replace/delete
- [x] 1.5 实现插入到被 replace/delete 覆盖的 base range 时整批拒绝
- [x] 1.6 确保任一 patch 冲突时 batch 不写入任何 patch record，latest projection 不变

## 2. Projection 与持久化重建

- [x] 2.1 更新 `apply_patch_batch()`，使成功 batch 一次性生成 result projection
- [x] 2.2 更新 `rebuild_latest_projection()`，确保重启后回放 patch log 使用同一 base snapshot batch 语义
- [x] 2.3 保持 `LearningMaterial.line_patches` 结构兼容，不新增迁移字段
- [x] 2.4 保持 batch 级 `base_version -> result_version` 版本推进不变
- [x] 2.5 为冲突错误补充可诊断信息，至少包含 batch_id、patch_id、section_id 和失败原因

## 3. System A PPT 插入适配

- [x] 3.1 移除 `convert_ppt_insertions_to_patch_requests()` 中按 section/line 倒序排序的 workaround
- [x] 3.2 确认 PPT 插入 adapter 保留 LLM 输出顺序并交由共享服务处理 batch 内 offset
- [x] 3.3 更新 PPT 插入相关测试，覆盖同一 section 多条插入按 base snapshot 坐标成功应用
- [x] 3.4 确认 `add-ppt-line-insertion-agent` 的现有节点级测试仍通过

## 4. 测试覆盖

- [x] 4.1 更新 `tests/test_material_editing.py` 中旧的顺序应用断言，改为 base snapshot batch 语义
- [x] 4.2 添加同一 section 多个 insert patch 的测试，确认后续 target 不受前序插入影响
- [x] 4.3 添加同一 base line 多个 `insert_before` / `insert_after` 的稳定排序测试
- [x] 4.4 添加 `match.text` 不匹配时整批拒绝且不部分写入的测试
- [x] 4.5 添加 replace/delete 重叠冲突测试
- [x] 4.6 添加插入到被 delete 或 replace 覆盖 base range 时整批拒绝的测试
- [x] 4.7 添加 projection 重建一致性测试，确认在线应用和从 `line_patches` 重建结果一致

## 5. 路由、文档与验证

- [x] 5.1 确认本变更不新增或重命名任何 LLM operation_name，并记录无需更新 `config/llm_route_chains.yaml` 与 `config/llm_route_chains.example.yaml`
- [x] 5.2 更新相关中文 docstring 或注释，说明 batch 内 line 坐标基于同一个 base snapshot
- [x] 5.3 运行 `openspec validate atomic-line-patch-batch-apply --strict`
- [x] 5.4 运行 `pytest` 覆盖 material editing、PPT insertion 和 assembly 节点相关测试
- [x] 5.5 运行相关 Python 文件的 `ruff check --select I,F`
- [x] 5.6 使用当前最新一次有效运行生成的 artifacts 验证已有 line patches 可正常重建；不得直接复用明显过期或失败运行产物作为唯一验证依据
