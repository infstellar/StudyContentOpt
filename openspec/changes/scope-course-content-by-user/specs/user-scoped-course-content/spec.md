## ADDED Requirements

### Requirement: 课程业务必须通过用户级 HTTP API 发起

系统 MUST 通过 StudyContentOpt `/api` 提供当前用户的课程同步和课程元数据查询。业务客户端 MUST 只提交 `course_id`、规范 `lesson_id` 等逻辑业务标识，不得提交上游课程服务地址、下载 URL、服务端输入路径、输出路径、用户目录或 registry/manifest 路径。

#### Scenario: 同步当前用户的一门课程

- **WHEN** 客户端向 `POST /api/courses/{course_id}/sync` 提交合法课程 ID 和空请求对象
- **THEN** API MUST 使用请求解析出的用户作用域执行同步
- **AND** MUST NOT 要求客户端知道服务端课程目录或上游下载 URL

#### Scenario: 查询当前用户课程元数据

- **WHEN** 客户端调用课程列表、课次列表或课次详情 API
- **THEN** API MUST 只返回请求用户作用域内已登记的课程和课次
- **AND** MUST NOT 返回其他用户的数据

#### Scenario: 请求尝试控制服务端位置或上游地址

- **WHEN** 同步请求携带 `base_url`、`download_url`、`transcript_path`、`slide_path`、`courses_dir`、`registry_path` 或其他路径/地址字段
- **THEN** API MUST 返回 4xx 客户端错误
- **AND** MUST NOT请求上游、创建同步锁或读写任何用户课程数据

### Requirement: 课程数据必须由请求用户作用域解析

课程内容服务 MUST 从 HTTP handler 提供的 `UserScope.courses_dir()` 解析课程源文件、课程 manifest 和 `course_registry.json`。共享服务实例 MUST NOT 保存随请求变化的当前用户、用户 ID、`UserScope` 或用户课程目录。

#### Scenario: 两个用户使用相同课程身份

- **WHEN** 用户 `u_1` 和 `u_2` 分别同步相同的 `course_id` 和 `lesson_id`
- **THEN** 两次同步 MUST 写入各自 `UserScope.courses_dir()` 下的独立目录和 registry
- **AND** 任一用户的后续查询 MUST NOT读取或覆盖另一用户的数据

#### Scenario: 新用户尚未同步任何课程

- **WHEN** 请求用户的 `courses_dir()` 或 `course_registry.json` 尚不存在
- **THEN** 课程查询 API MUST 返回空集合而不是服务启动失败或 5xx
- **AND** 首次成功同步 MUST 在该用户作用域内创建合法 registry

#### Scenario: 用户级 Registry 明确为空

- **WHEN** 请求用户的 `course_registry.json` 是合法的 `{"categories": {}}`
- **THEN** 用户级 registry 加载入口 MUST返回空 registry，课程查询 API MUST返回空集合
- **AND** 项目级严格 registry loader 的既有校验语义 MUST保持不变

#### Scenario: 用户级 Registry 已损坏

- **WHEN** 请求用户的 `course_registry.json` 不是合法 JSON，或包含不合法的非空 category/material schema
- **THEN** 用户级 registry 加载入口 MUST返回明确的数据错误
- **AND** 课程查询或同步 MUST NOT把损坏 registry 当作空状态或静默覆盖

#### Scenario: 共享服务依次处理不同用户

- **WHEN** 同一应用级课程内容服务实例依次处理两个不同用户的请求
- **THEN** 每次调用 MUST 使用显式传入的 `UserScope`
- **AND** 第二次调用 MUST NOT复用第一次调用的 registry、manifest 或课程目录

### Requirement: `sub_id` 必须是规范课次身份

系统 MUST 把上游稳定 `sub_id` 作为 API、本地课程目录和 `material_key` 中的规范 `lesson_id`。同步生成的排序序号 MUST 只作为 `lesson_order` 展示字段，不得作为持久课次身份或由新课程 API解释为 `lesson_id`。

#### Scenario: 返回已同步课次

- **WHEN** 上游课程包含 `sub_id=557998` 且它在本次同步集合中排序为 2
- **THEN** 课次 API MUST 返回 `lesson_id=557998` 和 `lesson_order=2`
- **AND** 本地目录与 material key MUST 分别使用 `557998` 和 `courses_<course_id>_557998`

#### Scenario: 客户端使用展示序号查询课次

- **WHEN** 客户端把只代表展示顺序的 `2` 作为 `lesson_id`，但该课程不存在 `sub_id=2`
- **THEN** API MUST 返回 404
- **AND** MUST NOT按当前 manifest 的第二项隐式改写为另一 `sub_id`

#### Scenario: 上游课次身份无效

- **WHEN** 上游 manifest 包含空白、非数字或重复的 `sub_id`
- **THEN** 整份上游 manifest MUST 被判定无效
- **AND** 系统 MUST NOT修改该用户的任何课程文件、manifest 或 registry

### Requirement: 上游网络目标必须由服务端约束

上游课程资料 API base URL、连接和读取超时、重试次数及允许下载 origin MUST 由服务端配置。业务客户端 MUST NOT覆盖这些配置。系统 MUST 在下载响应体前校验 manifest URL、文件 URL 和重定向目标的 origin。

#### Scenario: 下载相同 origin 的课程资料

- **WHEN** 上游 manifest 返回相对下载 URL或允许 origin 内的绝对 URL
- **THEN** 同步服务 MUST 按服务端配置解析并下载该文件

#### Scenario: 上游返回未允许的绝对 URL

- **WHEN** manifest 文件条目或 HTTP 重定向指向未配置的 origin
- **THEN** 对应课次同步 MUST 失败
- **AND** 系统 MUST NOT读取该目标的响应体
- **AND** MUST保留该课次上一次成功版本

#### Scenario: 客户端只能选择 StudyContentOpt 服务地址

- **WHEN** HTTP CLI 使用自定义 API 地址连接某个 StudyContentOpt 服务
- **THEN** 该地址 MUST 只决定客户端连接目标
- **AND** CLI MUST NOT把它作为上游课程资料地址写入同步业务请求

### Requirement: 成功课次必须具有完整且已校验的源文件

同步服务 MUST 先在 staging 目录下载和校验单个课次的全部必要文件，再提交该课次。一个可提交课次 MUST 恰好包含一个字幕文本和一个 PDF 课件；系统 MUST 清理文件名、校验可用的上游 checksum，并记录本地实际 SHA-256。

#### Scenario: 课次源文件完整

- **WHEN** 一个课次包含恰好一个有效字幕和一个有效 PDF，且所有已提供 checksum 均匹配
- **THEN** 系统 MUST 将该课次标记为同步成功并提交 staging 内容

#### Scenario: 课次缺少或重复必要文件

- **WHEN** 一个课次缺少字幕、缺少 PDF，或包含多个候选字幕/PDF
- **THEN** 该课次同步 MUST 失败
- **AND** MUST NOT用不完整 staging 内容替换既有课次目录

#### Scenario: 文件校验和不匹配

- **WHEN** 下载文件的实际 SHA-256 与上游提供的 checksum 不一致
- **THEN** 该课次同步 MUST 失败
- **AND** staging 文件 MUST被清理

### Requirement: 课程同步必须具有状态幂等性

同一用户同一课程的重复同步 MUST使 registry、manifest 和课程源文件达到与执行一次相同的最终状态，不得重复登记 material 或产生额外有效课次目录。首版 MUST NOT要求客户端提供 `Idempotency-Key`；服务 MUST使用排除易变传输字段的稳定同步 fingerprint 和本地实际 SHA-256 判断内容是否变化。

#### Scenario: 稳定 Fingerprint 与本地文件均未变化

- **WHEN** 上游语义 fingerprint 与已提交 manifest 相同，且本地文件实际 SHA-256 与记录一致
- **THEN** API MUST返回成功的 `unchanged` 结果
- **AND** MUST NOT下载课程源文件、替换课程快照或重写 registry

#### Scenario: 上游缺少可靠的稳定文件摘要

- **WHEN** 上游没有足够稳定的 checksum 或文件标识来安全跳过下载
- **THEN** 服务 MAY把文件重新下载到 staging 并计算实际 SHA-256
- **AND** 下载内容和语义元数据与已提交版本相同时 MUST返回 `unchanged`、清理 staging 且不发布新快照

#### Scenario: 上游课程内容已经变化

- **WHEN** 稳定语义字段或实际文件 SHA-256 与已提交版本不同
- **THEN** 服务 MUST执行正常课程事务并返回 `completed` 或 `partial`
- **AND** registry 合并 MUST保持 material key 唯一并保留既有自定义字段

#### Scenario: 成功响应丢失后客户端重试

- **WHEN** 第一次同步已经提交成功但客户端未收到响应，随后重新提交相同课程同步请求
- **THEN** 重试 MUST安全返回 `unchanged`，或在上游状态已经变化时基于最新状态完成新同步
- **AND** MUST NOT因重复请求产生重复登记或重复有效目录

### Requirement: 课程同步必须保留一致的可用状态

课程同步 MUST 先完整校验上游 manifest，再构造包含新成功课次和可保留旧课次的完整课程 staging 快照。课程目录、课程 manifest 和用户 registry 的发布 MUST 使用阶段提交日志、课程目录 backup、旧 registry 完整 backup、原子文件替换和失败恢复或具有等价一致性保证的机制。提交日志 MUST只记录事务阶段、staging/backup 位置和旧对象是否存在，不得依赖 registry 提交前后摘要恢复文件内容。失败课次 MUST 保留上一次成功版本，查询 MUST NOT观察到目录、manifest 和 registry 只提交一部分的状态。

#### Scenario: 上游 manifest 获取或校验失败

- **WHEN** 上游 manifest 请求失败、不是合法 JSON 或不满足课程身份约束
- **THEN** API MUST 返回上游或同步错误
- **AND** MUST NOT创建、替换或删除该用户的课程目录、manifest 或 registry

#### Scenario: 部分课次同步失败

- **WHEN** 一门课程至少一个课次成功且至少一个课次下载或校验失败
- **THEN** API MUST 返回 `partial` 结果并分别列出成功和失败课次
- **AND** 成功课次 MUST提交新版本
- **AND** 失败课次 MUST保留上一次成功目录、manifest 条目和 registry 条目

#### Scenario: 所有新课次同步失败但存在旧版本

- **WHEN** 上游 manifest 合法，但所有上游课次均下载或校验失败，且本地存在可保留的旧版本
- **THEN** API MUST返回非 2xx 的 `failed` 同步结果
- **AND** 响应 MUST列出失败课次和仍被保留的旧课次
- **AND** 查询 API MUST仍能读取提交前的旧版本

#### Scenario: 提交过程发生文件系统错误

- **WHEN** 已校验 staging 内容在替换现有课次目录、manifest 或 registry 时发生错误
- **THEN** 系统 MUST回滚到提交前可用状态或返回等价的一致旧状态
- **AND** 查询 API MUST NOT观察到只更新一半的课次登记

#### Scenario: 进程在提交中断后恢复

- **WHEN** 上一次同步在课程目录发布与 registry 提交之间中断，并留下未完成提交日志
- **THEN** 下一次课程查询或同步 MUST在读取业务数据前使用完整 backup 回滚到提交前的旧课程目录和旧 registry
- **AND** 系统 MUST NOT把无法判定的混合状态作为正常课程返回

#### Scenario: 提交完成后清理中断

- **WHEN** 课程目录和 registry 均已持久化且提交日志已标记完成，但进程在清理 backup 或日志时中断
- **THEN** 下一次课程查询或同步 MUST保留已提交的新版本并完成残留文件清理
- **AND** MUST NOT把已完成提交误判为未完成事务并回滚

#### Scenario: 查询与课程发布并发

- **WHEN** 课程查询在同一课程提交窗口内到达
- **THEN** 查询 MUST等待一致快照可用或返回明确的暂时不可用错误
- **AND** MUST NOT读取 backup、staging 或只完成部分替换的目录

#### Scenario: 上游不再返回既有课次

- **WHEN** 新上游 manifest 不包含本地已有课次
- **THEN** 本 change 的同步操作 MUST保留该课次目录和 registry 条目
- **AND** MUST NOT执行隐式删除

### Requirement: 同步与查询必须使用分层跨进程锁

系统 MUST 对 `(UserScope, course_id)` 范围的完整同步请求提供跨进程操作互斥，并对 `UserScope` 共享 registry 和单课程数据分别提供跨进程读写互斥。多锁操作 MUST先获取用户 registry 锁，再获取课程数据锁。不同用户 MUST完全独立；同一用户不同课程 MAY并行下载，但 registry 的重新加载、合并和提交 MUST串行执行。

#### Scenario: 重复并发同步同一用户课程

- **WHEN** 同一用户同一课程已有同步正在执行，第二个同步请求到达
- **THEN** 第二个请求 MUST返回 409
- **AND** MUST NOT启动第二组上游下载或文件提交

#### Scenario: 两个用户并发同步相同课程

- **WHEN** 两个用户同时同步相同 `course_id`
- **THEN** 两次同步 MUST使用不同的互斥范围并可独立完成
- **AND** registry 与 manifest MUST分别写入各自用户作用域

#### Scenario: 同一用户并发同步不同课程

- **WHEN** 同一用户同时同步两个不同 `course_id`
- **THEN** 两个请求 MAY并行下载课程文件
- **AND** 两次 registry read-merge-write MUST在用户级 registry 独占锁内依次执行
- **AND** 最终 registry MUST同时包含两个课程的成功登记，不得发生丢失更新

#### Scenario: 查询与 registry 提交并发

- **WHEN** 课程列表或课次查询与同一用户的 registry 提交并发
- **THEN** 查询 MUST通过用户级 registry 共享锁读取完整旧版本或完整新版本
- **AND** MUST NOT读取损坏 JSON 或与课程快照不一致的中间版本

### Requirement: 用户级课程注册表必须安全合并

同步服务 MUST 为成功课次创建或合并用户级 registry 登记，并保持 `material_key`、`artifact_path` 和课程 category 的唯一性。既有自定义课程名称、`system_b_path` 和 `artifact_path` MUST NOT被同步静默覆盖。课程 manifest、课次目录和源文件名 MUST通过 `UserScope` 的 `COURSES` 安全解析边界，拒绝绝对路径、`..` 穿越和逃逸用户课程根的符号链接。Registry 中的 `artifact_path` 和 `system_b_path` MUST只在本 change 中执行既有 schema 的纯相对路径语法校验；它们不得被解析到 `courses_dir()`，其目标根 realpath 和符号链接校验 MUST留给负责 artifacts 和 System B 的后续子 change。

#### Scenario: 首次登记成功课次

- **WHEN** 用户首次成功同步课程和课次
- **THEN** registry MUST登记 `courses_<course_id>_<sub_id>`
- **AND** MUST使用约定的默认 category、artifact 相对路径和 System B 相对路径
- **AND** 本 change MUST NOT创建或写入实际 artifact/System B 目录

#### Scenario: 重同步已有自定义登记

- **WHEN** 成功课次已存在合法 registry 登记，且其中名称或下游相对路径经过人工定制
- **THEN** 同步 MUST保留既有值
- **AND** MUST NOT恢复为默认值

#### Scenario: Registry 登记发生冲突

- **WHEN** 待登记 material key 或 artifact path 已被不一致的现有条目占用
- **THEN** 同步 MUST返回明确冲突
- **AND** MUST NOT静默覆盖任一现有登记
- **AND** 初始 registry 中已有的冲突 MUST在下载课程源文件前被发现
- **AND** 不得修改现有课次目录或 manifest

#### Scenario: 同步期间出现新的 Registry 冲突

- **WHEN** 下载期间同一用户的 registry 被另一课程同步合法更新
- **THEN** 当前同步 MUST在用户级 registry 独占锁内重新加载并重新验证登记计划
- **AND** MUST基于最新 registry 合并或在冲突时以零课程发布副作用失败，已下载 staging MAY被清理

#### Scenario: 课程源数据路径尝试逃逸用户目录

- **WHEN** 课程 manifest、课次目录或源文件名包含绝对路径、`..` 路径穿越或指向用户课程根外部的符号链接
- **THEN** 系统 MUST拒绝该数据
- **AND** MUST NOT读取或写入用户作用域之外的文件

#### Scenario: Registry 包含下游相对路径

- **WHEN** registry 包含合法的 `artifact_path` 或 `system_b_path`
- **THEN** 本 change MUST只验证它是规范且不含绝对路径或 `..` 的相对路径
- **AND** MUST NOT把它拼接到 `courses_dir()` 或访问对应下游目录

### Requirement: 服务端必须按用户作用域解析规范课程源文件

课程内容服务 MUST提供内部源文件解析能力，使用显式 `UserScope`、`course_id` 和规范 `lesson_id` 从已提交课程快照中解析恰好一个字幕与一个 PDF。该能力 MUST只供由 StudyContentOpt `/api` 发起的服务端执行链路复用，不得成为客户端提交文件路径的入口。

#### Scenario: 解析当前用户课次源文件

- **WHEN** 服务端在有效 HTTP 请求链路中使用当前用户作用域和已登记课程/课次身份解析源文件
- **THEN** 课程内容服务 MUST返回该用户已提交快照中的字幕和 PDF
- **AND** 两个路径 MUST位于该用户 `courses_dir()` 内

#### Scenario: 同名课次只存在于另一用户

- **WHEN** 当前用户解析一个只在另一用户作用域存在的相同课程/课次身份
- **THEN** 课程内容服务 MUST返回未找到
- **AND** MUST NOT回退到项目级 `courses/`、default 用户或另一用户目录

#### Scenario: 已提交源文件不再满足约束

- **WHEN** 已登记课次的字幕或 PDF 缺失、重复，或通过符号链接逃逸用户课程根
- **THEN** 课程内容服务 MUST拒绝解析并返回明确的数据完整性错误
- **AND** MUST NOT向调用方返回可疑路径

### Requirement: 课程查询不得暴露内部存储布局

课程列表、课次列表和课次详情响应 MUST只包含逻辑身份、展示元数据、同步结果和源文件类型/校验摘要。响应 MUST NOT包含绝对路径、用户目录、原始 registry/manifest、`artifact_path`、`system_b_path`、上游下载 URL 或服务端配置。

#### Scenario: 查询课次详情

- **WHEN** 用户查询自己已同步课次的详情
- **THEN** API MUST返回规范课程/课次身份、标题、展示顺序、源文件类型和可公开校验摘要
- **AND** MUST NOT返回任何服务端路径或上游下载地址

#### Scenario: 查询另一用户独有课次

- **WHEN** 当前用户使用另一用户存在但自己不存在的课程和课次 ID 查询详情
- **THEN** API MUST返回 404
- **AND** 响应 MUST NOT泄漏该课次在另一用户作用域中是否存在或位于何处

### Requirement: 课程下载脚本必须是 HTTP 客户端

`courses/download_course_materials.sh` MUST只调用 StudyContentOpt 课程同步 API。脚本 MAY接收 StudyContentOpt API 地址和用户选择，但 MUST NOT直接请求上游 manifest/文件、解析或写入 registry/manifest、创建用户目录或下载课程源文件到本地路径。

#### Scenario: CLI 为指定用户同步课程

- **WHEN** 用户通过课程下载脚本提供 `course_id` 和开发环境用户 ID
- **THEN** 脚本 MUST向 StudyContentOpt `/api` 发送同步请求
- **AND** MUST把用户 ID 转换为允许的 HTTP 身份凭证
- **AND** MUST打印 API 返回的 completed、partial 或 unchanged 结果

#### Scenario: StudyContentOpt API 不可用

- **WHEN** 脚本无法连接 StudyContentOpt API 或收到非成功 HTTP 状态
- **THEN** 脚本 MUST以非零状态退出并输出可理解的错误
- **AND** MUST NOT回退为本地文件写入或直接上游下载

### Requirement: 本 change 必须保持后续领域边界

本 change MUST只接入用户级课程源文件、课程 manifest 和课程 registry。它 MUST NOT把 viewer artifacts、资源、缓存、System B、生成产物或真实用户图运行声明为已完成多用户隔离。

#### Scenario: 完成课程内容子 change

- **WHEN** 本 change 的课程 API、存储和 HTTP 客户端均已实现并通过验证
- **THEN** 维护者 MAY将 `scope-course-content-by-user` 视为完成
- **AND** MUST仍把 viewer、资源、缓存、System B 和生成链路标记为未接入范围

#### Scenario: 旧生成入口仍存在

- **WHEN** `study-content-opt run` 或 Studio helper 仍在生成执行内部读取项目级 registry 或课程目录
- **THEN** 本 change MUST将其记录为 `scope-generation-output-by-user` 的待处理旧入口
- **AND** 多用户总 change MUST NOT因此被视为完成

#### Scenario: Tmux 启动器不再维护课程数据

- **WHEN** 本 change 完成后执行 `run_course_in_tmux.sh`
- **THEN** 脚本 MUST NOT读取或写入 course registry/manifest，也不得自动登记 material
- **AND** 生成命令本身仍未收口 HTTP 的事实 MUST明确留给 `scope-generation-output-by-user`
