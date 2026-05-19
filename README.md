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

## Langfuse tracing

The CLI pipeline can send LangGraph and LangChain LLM traces to Langfuse when
standard Langfuse environment variables are present:

```env
SCO_LANGFUSE_TRACING_ENABLED=true
LANGFUSE_SECRET_KEY=
LANGFUSE_PUBLIC_KEY=
LANGFUSE_BASE_URL=http://localhost:3028
```

`SCO_LANGFUSE_TRACING_ENABLED=false` forces tracing off. When the value is
unset, the CLI attempts tracing only if the standard `LANGFUSE_*` credentials
are available. Short-lived CLI runs flush the Langfuse queue before exit, so
completed runs should appear in the Langfuse trace table after the command
returns. The WebApp text-polishing path is intentionally not instrumented.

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
