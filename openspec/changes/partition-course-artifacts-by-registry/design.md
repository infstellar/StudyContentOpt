## Context

现有课程注册表已经负责把 `material_key` 映射到 `course_category` 与 `profile_scope_id`，System B 也已经把画像、分析和会话边界切换到课程分类作用域。但物理文件布局仍有两处隐含耦合：

- System A 默认把课程运行产物写到 `artifacts/courses_<course_id>_<lesson_id>`，并在渲染时从 `output_dir` 中 `artifacts/` 后面的相对路径反推出 `material_key`。
- System B 使用 `artifacts/system_b` 下的一组集中式 JSON/JSONL 文件，读取时再按 `profile_scope_id` 过滤。

这种布局让 `material_key` 与目录路径绑定在一起。只要后续把产物移动到 `artifacts/<course_category>/<material_key>` 或其他课程目录结构，System A 的 `course_scope` 写入、viewer 的材料读取和 System B 的历史数据迁移都会受到影响。

## Goals / Non-Goals

**Goals:**

- 让课程注册表成为 `material_key` 到 artifact 物理目录和 System B 课程存储目录的唯一显式索引。
- 保持 `material_key` 作为稳定、唯一的业务身份，不随 artifact 目录调整而变化。
- System A 默认输出目录通过注册表解析得到，不再从 `output_dir` 反推 `material_key`。
- viewer/webapp 使用 `material_key` 查询材料，但通过注册表定位 `learning_material.json`。
- System B 按课程分类目录分片保存画像、问题、分析、会话和会话消息。
- 把未登记的临时、复现和探针产物隔离到 `artifacts/debug/`，并允许其中一部分通过注册表显式登记后进入 viewer/System B。
- 提供一次性迁移，把当前平铺 artifact 与集中式 System B 文件整理到注册表登记的新目录。

**Non-Goals:**

- 不重新设计 System B 的画像内容、分析 prompt 或课程会话业务语义。
- 不引入数据库、ORM 或通用迁移框架。
- 不支持客户端直接传入 artifact 路径或 System B 存储路径作为可信输入。
- 不实现多用户隔离；本变更仍沿用当前单用户本地原型边界。
- 不新增、重命名或重新路由任何 LLM operation_name。

## Decisions

### 1. 注册表显式登记 artifact_path 和 system_b_path

课程注册表从分类到材料 key 的简单清单升级为显式路径索引。推荐结构为：

```json
{
  "categories": {
    "71998": {
      "name": "信号与系统",
      "system_b_path": "71998",
      "materials": [
        {
          "material_key": "courses_71998_1",
          "artifact_path": "71998/courses_71998_1"
        }
      ]
    }
  }
}
```

`material_key` 只表示业务身份，`artifact_path` 是 `artifacts` 根目录下的相对路径，`system_b_path` 是 `artifacts/system_b` 根目录下的相对路径。三者必须由注册表显式给出并校验唯一性。

备选方案是继续用 `course_category + material_key` 推导 `artifact_path`。该方案少写注册表字段，但仍保留命名约定；未来若要改目录名、使用中文课程名或合并历史目录，需要继续改代码或迁移 key，因此不采用。

### 2. System A 在 state 中携带显式 material_key

课程身份解析应生成：

```text
course_id = 71998
lesson_id = 1
material_key = courses_71998_1
output_dir = artifacts/<artifact_path>
```

`resolve_course_identity_inputs()` 或等价入口根据 `course_id + lesson_id` 构造 `material_key`，再通过注册表解析 `artifact_path`。`render_artifacts()` 使用 state 中的 `material_key` 解析 `course_scope`，不再从 `output_dir` 的相对路径反推出 key。

对于测试或临时输出目录，如果 state 没有 `material_key` 且输出目录不在项目注册表管理范围内，可以保持 `course_scope=None` 的测试行为；但真实课程运行必须提供已登记 `material_key`。

### 3. debug 目录是未登记产物的隔离区

临时运行、复现样例、探针图片、一次性验证输出和其他不属于正式课程索引的产物应放在 `artifacts/debug/` 下。debug 目录的语义是“默认隔离”，不是“禁止使用”：

- 未登记 debug artifact 不进入默认材料列表，不参与正式课程画像，也不阻塞正式课程迁移。
- 如果某个 debug artifact 需要使用 viewer 或 System B，必须在注册表中显式登记 `material_key`、`artifact_path` 和所属课程分类。
- debug artifact 可以登记到独立 debug 课程分类，例如 `debug-signal-test`，其 `system_b_path` 可为 `debug/signal-test`；也可以显式登记到正式课程分类，表示它已被提升为该课程作用域内的受管材料。
- System B 永远通过注册表解析 `profile_scope_id` 与 `system_b_path`，不得因为目录位于 `artifacts/debug/` 就猜测或复用正式课程画像。

这样既保留调试时临时落盘的自由，又避免未登记产物默认污染正式课程索引和画像。

### 4. viewer 以 material_key 为 API 身份，以 artifact_path 为读取位置

材料列表接口扫描或遍历注册表登记的 materials，返回稳定 `material_key`。读取详情或原始材料时，服务通过注册表把 `material_key` 解析为 `artifacts/<artifact_path>/learning_material.json`。

这样前端 URL 和 System B 请求继续使用 `courses_71998_1`，不会因为目录变成 `artifacts/71998/courses_71998_1` 而变成 `71998/courses_71998_1`。未登记 debug artifact 不出现在默认列表；需要进入主流程的 debug artifact 通过注册表显式登记。

本变更涉及前端读取材料列表、打开材料详情、查看画像和继续提问等用户主流程。实现后需要浏览器验证：材料列表能显示新目录下的课程产物，打开详情后资源图片正常加载，提问工作区能读取当前课程的画像和历史会话。

### 5. System B 存储按课程路径分片

System B 默认数据根仍为 `artifacts/system_b`，但每个课程分类使用注册表登记的 `system_b_path` 子目录：

```text
artifacts/system_b/
  71998/
    profiles.json
    questions.jsonl
    analyses.jsonl
    conversations.jsonl
    conversation_messages.jsonl
```

存储层应提供一个根据 `profile_scope_id` 或 `material_key` 解析课程子存储的入口。画像、问题、分析、conversation 和 conversation message 都写入同一课程子目录。当前材料内的画像读取、课程会话列表和继续追问都必须先通过 `material_key` 定位课程子目录，避免跨课程扫描成为主路径。

单独按 `conversation_id` 读取 conversation detail 的现有接口可以作为兼容入口保留。第一版不引入全局 conversation index，而是扫描注册表登记的 `system_b_path`：

- 找到 0 个匹配时返回 not found。
- 找到 1 个匹配时返回该 conversation detail。
- 找到多个匹配时返回冲突错误，并提示 conversation id 在多个课程分片中重复。

`conversation_id` 仍应按全局唯一设计。后续如果出现高频全局历史搜索或课程数量明显增多，再引入 `artifacts/system_b/conversation_index.json` 之类的全局索引；当前阶段不提前维护索引，避免创建、追加、迁移和回滚都多一份一致性负担。

`conversation_messages.jsonl` 当前没有 `profile_scope_id`。迁移时应根据 `conversations.jsonl` 建立 `conversation_id -> system_b_path` 映射，再把消息写入对应课程目录。实现时也可以为新消息补充 `profile_scope_id`，但这不是本变更的外部契约要求。

### 6. 迁移脚本负责目录移动与数据拆分

迁移脚本读取注册表，执行以下动作：

- 校验所有 `material_key`、`artifact_path` 和 `system_b_path` 唯一且安全。
- 将已登记旧 artifact 目录移动或复制到 `artifacts/<artifact_path>`，并确保 `learning_material.json` 中的 `course_scope` 与注册表一致。
- 将集中式 `artifacts/system_b/profiles.json` 拆分到各课程目录。
- 将 `questions.jsonl`、`analyses.jsonl`、`conversations.jsonl` 按 `profile_scope_id` 或 `material_key` 分发到课程目录。
- 将 `conversation_messages.jsonl` 按 conversation 所属课程分发。
- 跳过未登记的 `artifacts/debug/` 产物；如果 debug artifact 已经显式登记，则按其注册表路径迁移和校验。
- 支持 dry-run，列出计划移动、写入和跳过项。

迁移默认应保留备份或使用 copy-then-rename 策略，避免部分失败后丢失本地调试数据。

### 7. LLM 路由不变

本变更只调整本地文件路径、注册表模型和存储分片，不新增或重命名任何会触发 LLM 调用的层、operation_name、策略执行层或 provider 调用入口。因此不需要同步修改 `config/llm_route_chains.yaml` 与 `config/llm_route_chains.example.yaml`。

## Risks / Trade-offs

- [注册表字段变多，维护成本上升] → 通过校验测试和迁移脚本生成初始路径，降低手写错误。
- [旧路径被移动后脚本或文档引用失效] → 更新默认路径和测试中的硬编码引用；对少量调试脚本保留清晰错误提示。
- [conversation detail 只按 ID 查询时需要定位课程目录] → webapp 主流程从当前材料上下文进入；兼容详情入口扫描注册表登记的课程分片，并对 0/1/多命中给出确定行为。
- [迁移中断导致新旧布局混用] → 迁移脚本支持 dry-run 和备份，实际迁移应先写新目录再替换入口。
- [隐藏未登记 artifact 影响临时调试] → 将临时产物放入 `artifacts/debug/`，默认隔离；需要进入 viewer/System B 时显式登记到 debug 或正式课程作用域。

## Migration Plan

1. 扩展课程注册表模型，支持 `materials[].material_key`、`materials[].artifact_path` 和分类级 `system_b_path`，并提供旧格式迁移辅助。
2. 更新 `courses/course_registry.json`，为现有课程和样例材料写入显式路径。
3. 调整 System A 课程身份解析和图 state，让真实课程运行携带 `material_key`，默认输出目录来自注册表。
4. 调整 artifact 渲染、viewer 读取和 webapp 默认服务创建路径。
5. 调整 System B 存储为课程子目录分片，并保持 API 入口仍以 `material_key` 为身份。
6. 整理未登记临时产物到 `artifacts/debug/`，并决定是否有 debug artifact 需要显式登记。
7. 实现并 dry-run 迁移本地 artifacts 与 `artifacts/system_b`。
8. 执行实际迁移并运行后端测试、迁移测试和浏览器验证。

回滚时恢复迁移前备份，并回退注册表格式与路径解析逻辑。由于新旧布局会改变文件位置，回滚不能混用新代码和旧目录，必须以备份为准整体恢复。

## Open Questions

当前没有阻塞实现的开放问题。第一版采用显式 `artifact_path` 与 `system_b_path`；是否为未登记 debug artifact 提供开发专用列表入口，可在后续调试需求明确后单独设计。
