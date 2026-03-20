"""slide_processing 阶段基础行为测试模块。

作用：
    验证 slide VLM 缓存命中和时间戳对齐这两个最关键的基础行为。

调用场景：
    作为本次 slide 集成改造后的最小回归测试，在 `pytest` 中执行。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from study_content_opt.config import AppSettings
from study_content_opt.domain.models import Period, SlideUnit
from study_content_opt.system_a.graphs.slide_processing.nodes import (
    align_slides_to_periods_or_chunks,
    understand_slides,
)
from study_content_opt.system_a.graphs.slide_processing.schemas import SlideUnderstandingResult


class _FakeVisionModel:
    """最小 VLM 桩对象。

    作用：
        模拟 `with_structured_output().invoke()` 这条调用链，便于测试缓存命中逻辑。

    调用场景：
        `test_understand_slides_uses_cache()` 通过 monkeypatch 注入该对象。
    """

    def __init__(self) -> None:
        """初始化调用计数。"""

        self.invoke_calls = 0

    def with_structured_output(self, schema):
        """保持与 LangChain 接口一致并返回自身。"""

        return self

    def invoke(self, messages) -> SlideUnderstandingResult:
        """返回固定的 slide 理解结果。"""

        self.invoke_calls += 1
        return SlideUnderstandingResult(
            vlm_summary="缓存测试摘要",
            visual_entities=["关键概念"],
            formula_notes=["E=mc^2"],
            slide_type="formula",
            confidence=0.9,
        )


def test_understand_slides_uses_cache(monkeypatch, tmp_path: Path) -> None:
    """重复理解同一页 slide 时应优先命中缓存。"""

    fake_model = _FakeVisionModel()
    slide = SlideUnit(
        slide_id="slide_0001",
        page_index=1,
        source_path=tmp_path / "sample.pdf",
        extracted_text="Sample extracted text",
    )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.slide_processing.nodes.render_slide_page",
        lambda path, page_index: b"fake-png-bytes",
    )
    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.slide_processing.nodes.build_vision_model",
        lambda settings: fake_model,
    )

    settings = AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    first_state = understand_slides({"slide_units": [slide]}, settings)

    assert fake_model.invoke_calls == 1
    understood_slide = first_state["slide_units"][0]
    assert understood_slide.image_path is not None
    assert understood_slide.image_path.exists()
    assert understood_slide.vlm_summary == "缓存测试摘要"

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.slide_processing.nodes.build_vision_model",
        lambda settings: pytest.fail("缓存命中时不应再次构建 VLM"),
    )
    second_state = understand_slides({"slide_units": [slide]}, settings)

    assert second_state["slide_units"][0].vlm_summary == "缓存测试摘要"
    assert second_state["slide_units"][0].image_path == understood_slide.image_path


def test_align_slides_to_periods_mounts_timestamped_slides_without_vlm(
    monkeypatch,
) -> None:
    """带时间戳的 slide 应直接挂载到重叠 period，且不触发 VLM。"""

    periods = [
        Period(
            period_id="period_001",
            start_ts=0.0,
            end_ts=20.0,
            title="第一段",
            teaching_goal="目标一",
            boundary_reason="test",
            subtitle_ids=["sub_0001"],
        ),
        Period(
            period_id="period_002",
            start_ts=20.0,
            end_ts=40.0,
            title="第二段",
            teaching_goal="目标二",
            boundary_reason="test",
            subtitle_ids=["sub_0002"],
        ),
    ]
    slide = SlideUnit(
        slide_id="slide_0001",
        page_index=1,
        start_ts_optional=15.0,
        end_ts_optional=25.0,
        vlm_summary="跨段 slide",
        image_path=Path("/tmp/slide_0001.png"),
    )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.slide_processing.nodes.build_vision_model",
        lambda settings: pytest.fail("带时间戳的 slide 不应触发 VLM 对齐"),
    )

    state = align_slides_to_periods_or_chunks(
        {"periods": periods, "slide_units": [slide]},
        AppSettings(llm_model="test-model"),
    )

    updated_periods = state["periods"]
    assert len(updated_periods[0].slide_units) == 1
    assert len(updated_periods[1].slide_units) == 1
    assert updated_periods[0].slide_units[0].slide_id == "slide_0001"
    assert updated_periods[1].slide_units[0].alignment_evidence == "timestamp_overlap"
