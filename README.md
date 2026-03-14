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
- period and chunk segmentation with `LLM-first, heuristic-fallback`
- PDF page extraction placeholders
- slide understanding placeholders
- alignment placeholders
- structured lecture draft assembly

The VLM path is still placeholder-only. The transcript segmentation path can already use a real LLM
when `SCO_LLM_MODEL` and provider config are set.
