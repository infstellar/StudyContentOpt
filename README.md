# Study Content Opt

System A V1 skeleton for transcript-first structured lecture generation.

## Quick start

1. Create or sync the environment:

```bash
uv sync --extra dev
```

2. Copy the environment template if needed:

```bash
cp .env.example .env
```

3. Run the pipeline:

```bash
uv run study-content-opt run \
  --transcript taska_test_input/selected_subtitles_ragflow_2025-12-08T14-13-16.txt \
  --slides taska_test_input/ppt_51050_267750-1.pdf
```

Artifacts are written to `artifacts/` by default.

## LLM Route Chains

LLM operation route chains are maintained as structured config instead of a
long single-line `.env` value. Start from the example file:

```bash
cp config/llm_route_chains.example.yaml config/llm_route_chains.yaml
```

Then point `.env` at the local file:

```env
SCO_LLM_OPERATION_ROUTE_CHAINS_FILE=config/llm_route_chains.yaml
```

The route-chain file should contain only routing policy such as provider,
model, base URL, credential source, and response API flags. API keys remain in
`.env`. If `SCO_LLM_OPERATION_ROUTE_CHAINS` is set, it is treated as a complete
override of the file-based route chains rather than being merged with them.

## Phoenix Tracing

当前推荐的本地观察方式是 Phoenix 自动埋点，而不是 LangSmith Studio。

先确认本地 Phoenix 已启动：

```bash
cd /home/infstellar/dockers/phoenix
docker compose up -d
```

然后直接运行课程处理脚本：

```bash
./run_course_in_tmux.sh 71998 1
```

CLI 会在启动时自动注册 Phoenix tracing，并把 LangChain / OpenAI 相关调用发到本地
Phoenix。默认需要以下环境变量：

```env
SCO_PHOENIX_TRACING_ENABLED=true
SCO_PHOENIX_PROJECT_NAME=study-content-opt
PHOENIX_COLLECTOR_ENDPOINT=http://127.0.0.1:6006
```

Phoenix UI:

```text
http://127.0.0.1:6006
```

建议先在 Phoenix 中确认能看到一次完整课程运行，再逐步观察 `segmentation`、
`slide_processing`、`assembly` 以及各次 LLM 调用的输入、输出和耗时。

## Experiment scripts

Current experiment flow is split into:

- a main runner script that creates a standard result directory
- separate evaluation scripts that only read that result directory

Run one sample:

```bash
uv run python scripts/run_system_a_sample.py --size small
```

This writes a dedicated run directory under `artifacts/system_a_runs/`, including:

- `structured_lecture.json`
- `structured_lecture.md`
- `study_content_opt.log`
- `run_request.json`
- `run_result.json`

Evaluate one finished run:

```bash
uv run python scripts/evaluate_system_a_result.py \
  --run-dir artifacts/system_a_runs/<run_id>
```

This adds:

- `evaluation_report.json`

## Validation

Lint:

```bash
uv run ruff check .
```

Tests:

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 uv run pytest
```

The extra environment variable is needed on machines where global pytest plugins are injected by the host environment.

## Current status

This repository currently contains a runnable skeleton:

- transcript parsing
- period and chunk segmentation with real LLM execution
- PDF page extraction placeholders
- slide understanding placeholders
- alignment placeholders
- structured lecture draft assembly

The VLM path is still placeholder-only. The transcript segmentation path requires
`SCO_LLM_MODEL` and provider config to be set.
