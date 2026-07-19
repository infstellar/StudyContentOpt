"""System B 自动概念图 planner schema 测试模块。

作用：
    验证 concept image enrichment planner 的结构化输出、工具白名单、预算和路径泄漏约束。

调用场景：
    修改 System B 自动解释图 planner schema、prompt 或后处理规则时运行。
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from study_content_opt.material_editing import MaterialLineProjection, ProjectedSection
from study_content_opt.system_a.graphs.assembly.models import LearningMaterial
from study_content_opt.system_b.concept_image_planner import (
    DrawConceptImageTarget,
    SystemBConceptImageEnrichmentPlan,
    build_concept_image_enrichment_prompt,
    build_concept_image_planner_context,
    enforce_concept_image_budget,
)
from study_content_opt.system_b.material_enrichment import EffectiveLearningMaterial
from study_content_opt.system_b.models import SystemBMaterialEnrichmentOverlay


def _action(
    *,
    period_id: str = "period_001",
    section_id: str = "section_001",
    start_line: int = 1,
    tool_name: str = "draw_concept_image",
    caption: str = "自由度概念图",
) -> dict[str, object]:
    """构造测试用 planner action payload。"""

    return {
        "tool_name": tool_name,
        "op": "insert_after",
        "target": {
            "period_id": period_id,
            "section_id": section_id,
            "start_line": start_line,
            "end_line": start_line,
        },
        "match_text": "自由度表示独立变量个数。",
        "reason": "这一行适合用图解释概念关系。",
        "drawing_prompt": "画一张中文概念图，展示自由度与独立变量的关系。",
        "caption": caption,
        "learning_purpose": "帮助学习者建立概念结构。",
        "context_summary": "当前 section 正在解释自由度。",
    }


def test_concept_image_plan_accepts_valid_draw_action() -> None:
    """合法 plan 应只包含 draw_concept_image 非破坏性插入 action。"""

    plan = SystemBConceptImageEnrichmentPlan.model_validate({"actions": [_action()]})

    assert plan.actions[0].tool_name == "draw_concept_image"
    assert plan.actions[0].op == "insert_after"
    assert plan.actions[0].target.start_line == plan.actions[0].target.end_line


def test_concept_image_plan_accepts_legacy_bare_action_list() -> None:
    """兼容模型偶发返回的裸 action 数组，避免 System B enrichment 直接失败。"""

    plan = SystemBConceptImageEnrichmentPlan.model_validate([_action()])

    assert len(plan.actions) == 1
    assert plan.actions[0].tool_name == "draw_concept_image"


@pytest.mark.parametrize(
    "payload",
    [
        _action(tool_name="insert_ppt_slide"),
        {**_action(), "op": "replace_line"},
        {
            **_action(),
            "target": {
                "period_id": "period_001",
                "section_id": "section_001",
                "start_line": 1,
                "end_line": 2,
            },
        },
        {**_action(), "image_url": "/api/assets?path=already.png"},
        {**_action(), "drawing_prompt": "读取 /home/user/secret.png 后改画。"},
        {**_action(), "context_summary": "base64 图片：data:image/png;base64,xxx"},
    ],
)
def test_concept_image_plan_rejects_invalid_or_leaky_actions(
    payload: dict[str, object],
) -> None:
    """planner schema 应拒绝未知工具、破坏性操作、跨行 target 和路径泄漏。"""

    with pytest.raises(ValidationError):
        SystemBConceptImageEnrichmentPlan.model_validate({"actions": [payload]})


def test_budget_enforcement_limits_each_period_to_three_images() -> None:
    """预算后处理应限制每个 period 最多 3 张，不限制整份材料总数。"""

    plan = SystemBConceptImageEnrichmentPlan.model_validate(
        {
            "actions": [
                _action(period_id="period_001", start_line=1, caption="p1-a"),
                _action(period_id="period_001", start_line=2, caption="p1-b"),
                _action(period_id="period_001", start_line=3, caption="p1-c"),
                _action(period_id="period_001", start_line=4, caption="p1-d"),
                _action(period_id="period_002", start_line=1, caption="p2-a"),
                _action(period_id="period_002", start_line=2, caption="p2-b"),
                _action(period_id="period_002", start_line=3, caption="p2-c"),
            ]
        }
    )

    limited = enforce_concept_image_budget(plan)

    assert [action.caption for action in limited.actions] == [
        "p1-a",
        "p1-b",
        "p1-c",
        "p2-a",
        "p2-b",
        "p2-c",
    ]
    assert [issue.code for issue in limited.validation_issues] == ["period_image_budget_exceeded"]


def test_concept_image_prompt_separates_system_b_draw_from_system_a_ppt() -> None:
    """planner prompt 应明确 System B 只规划自动解释图，不输出 PPT 插入动作。"""

    prompt = build_concept_image_enrichment_prompt(
        material_key="sample_course",
        base_material_fingerprint="fingerprint_001",
        period_id="period_001",
        period_title="自由度",
        effective_line_snapshot=[
            DrawConceptImageTarget(
                period_id="period_001",
                section_id="section_001",
                start_line=1,
                end_line=1,
            )
        ],
        existing_image_summary="已有 PPT 插图 1 张。",
        existing_overlay_summary="暂无 System B overlay 图。",
    )

    assert "draw_concept_image" in prompt
    assert "insert_ppt_slide" in prompt
    assert "不要输出" in prompt
    assert "必须返回一个 JSON 对象" in prompt
    assert '"actions"' in prompt
    assert "每个 period 建议 1-2 张，最多 3 张" in prompt
    assert "整份材料最多 3 张" not in prompt


def test_planner_context_uses_effective_projection_and_existing_image_summary() -> None:
    """planner context 应来自统一 effective projection，并包含已有 PPT/overlay 图片摘要。"""

    base_material = LearningMaterial.model_validate(
        {
            "material_id": "material_test",
            "title": "测试材料",
            "content_core": {
                "periods": [
                    {
                        "period_id": "period_001",
                        "start_ts": 0,
                        "end_ts": 10,
                        "title": "自由度",
                        "teaching_goal": "理解自由度。",
                        "boundary_reason": "test",
                    }
                ],
                "chunks": [],
            },
            "strategy_plan": {},
            "sections": [],
        }
    )
    effective_material = base_material.model_copy(update={"line_patches": []})
    projection = MaterialLineProjection(
        material_id="material_test",
        version="v1",
        sections=[
            ProjectedSection(
                period_id="period_001",
                section_id="section_001",
                order=1,
                content="A\n![PPT](url)\nB",
                line_snapshots=[],
            )
        ],
    )
    effective = EffectiveLearningMaterial(
        material_key="sample_course",
        base_material=base_material,
        overlay=SystemBMaterialEnrichmentOverlay(
            material_key="sample_course",
            material_id="material_test",
            base_material_fingerprint="fingerprint_001",
            generated_assets=[],
        ),
        material=effective_material,
        projection=projection,
        base_material_fingerprint="fingerprint_001",
        diagnostics=[],
    )

    context = build_concept_image_planner_context(
        effective_material=effective,
        period_id="period_001",
        learner_profile_summary="用户喜欢图示。",
    )

    assert context.material_key == "sample_course"
    assert context.base_material_fingerprint == "fingerprint_001"
    assert context.period_id == "period_001"
    assert context.period_title == "自由度"
    assert context.learner_profile_summary == "用户喜欢图示。"
    assert context.effective_line_snapshot[1].text == "![PPT](url)"
    assert "PPT" in context.existing_image_summary
    assert "System B overlay" in context.existing_overlay_summary
