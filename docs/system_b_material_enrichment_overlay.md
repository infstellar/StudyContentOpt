<!--
作用：
  记录 System B 材料级动态增强 overlay 的工程边界与读取模型。

调用场景：
  修改 System A PPT 插入、System B 自动概念图、viewer material service 或
  `run_course_in_tmux.sh` 外部编排时，先阅读本文确认职责归属。
-->

# System B Material Enrichment Overlay

System A 的 `learning_material.json` 是稳定材料基线。PPT 正文插入仍属于 System A 生成期 planner，并继续写入 stable material 自带的 `line_patches`。

System B 的自动概念图增强是生成后的独立 planner。它读取 stable material 与现有 System B overlay，基于统一 effective projection 决定是否调用 `draw_concept_image`，并只把新增 patch、tool run、generated asset 和 diagnostics 写入：

```text
artifacts/system_b/<course_id>/<sub_id>/material_enrichment.json
artifacts/system_b/<course_id>/<sub_id>/generated_images/
```

viewer、System B planner 和测试都应复用 `load_effective_learning_material()` 作为同一个世界模型入口：

```text
effective_patches = learning_material.line_patches + system_b_overlay.line_patches
projection = MaterialLinePatchService().rebuild_latest_projection(effective_material)
```

这样 Agent 和 viewer 看到的是同一份叠加后的最终阅读流。第一版发现 overlay 的 `base_material_fingerprint` 与当前 stable material 不一致时，viewer 忽略 stale overlay，System B enrichment 拒绝继续追加并记录 diagnostics。

`run_course_in_tmux.sh` 是第一版外部触发器：System A CLI 成功后默认调用 `study-content-opt enrich-material`。System A graph 和 `study-content-opt run` 不导入、不等待 System B enrichment service。
