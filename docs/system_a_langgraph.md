# System A LangGraph

Generated from `study_content_opt.system_a.builder.build_graph()`.

Regenerate with:

```bash
uv run python scripts/export_system_a_langgraph.py
```

## Overview

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	segmentation(segmentation)
	slide_processing(slide_processing)
	assembly(assembly)
	__end__([<p>__end__</p>]):::last
	__start__ --> segmentation;
	segmentation --> slide_processing;
	slide_processing --> assembly;
	assembly --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```

## Expanded Subgraphs

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	__end__([<p>__end__</p>]):::last
	__start__ --> segmentation\3aload_transcript;
	segmentation\3avalidate_chunks --> slide_processing\3aextract_slide_assets;
	slide_processing\3aalign_slides_to_periods_or_chunks --> assembly\3abuild_content_core;
	assembly\3arender_artifacts --> __end__;
	subgraph segmentation
	segmentation\3aload_transcript(load_transcript)
	segmentation\3anormalize_subtitles(normalize_subtitles)
	segmentation\3apropose_boundary_candidates(propose_boundary_candidates)
	segmentation\3asegment_periods(segment_periods)
	segmentation\3avalidate_periods(validate_periods)
	segmentation\3asegment_chunks_for_period(segment_chunks_for_period)
	segmentation\3avalidate_chunks(validate_chunks)
	segmentation\3aload_transcript --> segmentation\3anormalize_subtitles;
	segmentation\3anormalize_subtitles --> segmentation\3apropose_boundary_candidates;
	segmentation\3apropose_boundary_candidates --> segmentation\3asegment_periods;
	segmentation\3asegment_chunks_for_period --> segmentation\3avalidate_chunks;
	segmentation\3asegment_periods --> segmentation\3avalidate_periods;
	segmentation\3avalidate_periods --> segmentation\3asegment_chunks_for_period;
	end
	subgraph slide_processing
	slide_processing\3aextract_slide_assets(extract_slide_assets)
	slide_processing\3aunderstand_slides(understand_slides)
	slide_processing\3aalign_slides_to_periods_or_chunks(align_slides_to_periods_or_chunks)
	slide_processing\3aextract_slide_assets --> slide_processing\3aunderstand_slides;
	slide_processing\3aunderstand_slides --> slide_processing\3aalign_slides_to_periods_or_chunks;
	end
	subgraph assembly
	assembly\3abuild_content_core(build_content_core)
	assembly\3abuild_period_summary_layer(build_period_summary_layer)
	assembly\3abuild_course_overview_layer(build_course_overview_layer)
	assembly\3abuild_raw_material_explanation_layer(build_raw_material_explanation_layer)
	assembly\3aorchestrate_strategies(orchestrate_strategies)
	assembly\3aexecute_strategies(execute_strategies)
	assembly\3acompose_fragments(compose_fragments)
	assembly\3arender_artifacts(render_artifacts)
	assembly\3abuild_content_core --> assembly\3abuild_period_summary_layer;
	assembly\3abuild_course_overview_layer --> assembly\3abuild_raw_material_explanation_layer;
	assembly\3abuild_period_summary_layer --> assembly\3abuild_course_overview_layer;
	assembly\3abuild_raw_material_explanation_layer --> assembly\3aorchestrate_strategies;
	assembly\3acompose_fragments --> assembly\3arender_artifacts;
	assembly\3aexecute_strategies --> assembly\3acompose_fragments;
	assembly\3aorchestrate_strategies --> assembly\3aexecute_strategies;
	end
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```
