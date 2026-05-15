## 1. 配置加载

- [x] 1.1 在 `AppSettings` 中新增 `llm_operation_route_chains_file` 配置项，并补充中文 docstring 或注释说明其用途和调用场景。
- [x] 1.2 实现路由链文件读取逻辑，支持 `.yaml`、`.yml` 和 `.json`，并把文件内容校验为 `dict[str, list[LLMOperationOverride]]`。
- [x] 1.3 实现配置优先级：显式 `SCO_LLM_OPERATION_ROUTE_CHAINS` 整体覆盖文件配置；未设置环境变量时才加载文件配置。
- [x] 1.4 为文件不存在、扩展名不支持、解析失败和结构校验失败提供包含路径与失败原因的明确错误。
- [x] 1.5 确认 `pyyaml` 是运行时依赖；若当前仅由间接依赖提供，则在 `pyproject.toml` 中显式声明并更新锁文件。

## 2. 示例与迁移文档

- [x] 2.1 新增路由链示例文件，例如 `config/llm_route_chains.example.yaml`，把当前 `.env.example` 中的长 JSON 示例迁移为可注释的 YAML。
- [x] 2.2 更新 `.env.example`，用 `SCO_LLM_OPERATION_ROUTE_CHAINS_FILE` 示例替代超长 `SCO_LLM_OPERATION_ROUTE_CHAINS` 单行 JSON。
- [x] 2.3 补充迁移说明，说明 API key 和环境相关 URL 仍放 `.env`，路由策略放结构化文件，且环境变量会整体覆盖文件。

## 3. 测试与验证

- [x] 3.1 增加配置层单元测试，验证 YAML 文件可加载并保持每个 operation 的路由顺序。
- [x] 3.2 增加配置层单元测试，验证 JSON 文件可加载。
- [x] 3.3 增加配置层单元测试，验证 `SCO_LLM_OPERATION_ROUTE_CHAINS` 与文件同时存在时环境变量整体覆盖文件。
- [x] 3.4 增加配置层单元测试，验证环境变量为空对象 `{}` 时最终路由链为空。
- [x] 3.5 增加错误路径测试，覆盖文件不存在、格式无效、扩展名不支持和结构无效。
- [x] 3.6 运行与配置和 LLM 路由相关的测试集，至少包括新增测试与现有 `tests/test_llm_cache.py` 中依赖路由链解析的用例。
