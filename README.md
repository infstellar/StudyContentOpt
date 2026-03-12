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
- heuristic period and chunk segmentation
- PDF page extraction placeholders
- slide understanding placeholders
- alignment placeholders
- structured lecture draft assembly

The LLM and VLM providers are wired at the configuration layer but are not used by the default heuristic nodes yet.
