"""slide_processing 阶段基础行为测试模块。

作用：
    验证 slide VLM 缓存命中和时间戳对齐这两个最关键的基础行为。

调用场景：
    作为本次 slide 集成改造后的最小回归测试，在 `pytest` 中执行。
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from study_content_opt.config import AppSettings
from study_content_opt.course_cache import (
    COURSE_CACHE_MANIFEST_FILENAME,
    build_course_cache_key,
)
from study_content_opt.domain.models import Period, SlideUnit, SlideVisualContentType
from study_content_opt.prompts.structured_output_examples import (
    STRUCTURED_OUTPUT_EXAMPLE_DISCLAIMER,
)
from study_content_opt.system_a.graphs.slide_processing.nodes import (
    UNDERSTANDING_CACHE_VERSION,
    align_slides_to_periods_or_chunks,
    understand_slides,
)
from study_content_opt.system_a.graphs.slide_processing.prompts import (
    build_slide_alignment_prompt,
    build_slide_understanding_prompt,
)
from study_content_opt.system_a.graphs.slide_processing.schemas import (
    SlideAlignmentItem,
    SlideAlignmentResult,
    SlideUnderstandingResult,
)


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
            visual_content_type=SlideVisualContentType.TEXT_ONLY,
            confidence=0.9,
        )


class _FakeAlignmentVisionModel:
    """最小对齐 VLM 桩对象。

    作用：
        模拟 slide 对齐阶段的结构化视觉调用，便于验证课程级对齐缓存路径。

    调用场景：
        `test_align_slides_to_periods_writes_vlm_cache_under_course_scope()` 通过 monkeypatch 注入。
    """

    def __init__(self) -> None:
        """初始化调用计数。"""

        self.invoke_calls = 0

    def with_structured_output(self, schema):
        """保持与 LangChain 接口一致并返回自身。"""

        return self

    def invoke(self, messages) -> SlideAlignmentResult:
        """返回固定的单条对齐结果。"""

        self.invoke_calls += 1
        return SlideAlignmentResult(
            alignments=[
                SlideAlignmentItem(
                    period_id="period_001",
                    score=0.88,
                    evidence="课程级缓存路径测试",
                )
            ]
        )


def test_build_course_cache_key_depends_only_on_input_filenames() -> None:
    """相同文件名即便位于不同目录，也应得到同一个课程缓存键。"""

    first_key = build_course_cache_key(
        transcript_path=Path("/tmp/course_a/lesson.txt"),
        slide_path=Path("/tmp/course_a/slides.pdf"),
    )
    second_key = build_course_cache_key(
        transcript_path=Path("/data/course_b/lesson.txt"),
        slide_path=Path("/data/course_b/slides.pdf"),
    )
    third_key = build_course_cache_key(
        transcript_path=Path("/data/course_b/lesson_v2.txt"),
        slide_path=Path("/data/course_b/slides.pdf"),
    )

    assert first_key == second_key
    assert third_key != first_key


def test_slide_understanding_prompt_includes_structured_output_example(tmp_path: Path) -> None:
    """slide understanding prompt 应展示单页理解结构化字段。"""

    prompt = build_slide_understanding_prompt(
        SlideUnit(
            slide_id="slide_001",
            page_index=1,
            source_path=tmp_path / "sample.pdf",
            extracted_text="Example text",
        )
    )

    assert '"vlm_summary"' in prompt
    assert '"visual_entities"' in prompt
    assert '"formula_notes"' in prompt
    assert '"slide_type"' in prompt
    assert '"visual_content_type"' in prompt
    assert '"confidence"' in prompt
    assert STRUCTURED_OUTPUT_EXAMPLE_DISCLAIMER in prompt


def test_slide_alignment_prompt_includes_structured_output_and_empty_examples(
    tmp_path: Path,
) -> None:
    """slide alignment prompt 应展示 alignments 示例和空结果形态。"""

    prompt = build_slide_alignment_prompt(
        SlideUnit(
            slide_id="slide_001",
            page_index=1,
            source_path=tmp_path / "sample.pdf",
            extracted_text="Example text",
        ),
        [
            Period(
                period_id="period_001",
                start_ts=0.0,
                end_ts=10.0,
                title="第一段",
                teaching_goal="理解概念",
                boundary_reason="test",
                confidence=0.9,
            )
        ],
    )

    assert '"alignments"' in prompt
    assert '"period_id"' in prompt
    assert '"score"' in prompt
    assert '"evidence"' in prompt
    assert '{"alignments": []}' in prompt
    assert STRUCTURED_OUTPUT_EXAMPLE_DISCLAIMER in prompt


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
        lambda settings, operation_name=None: fake_model,
    )

    settings = AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache")
    first_state = understand_slides({"slide_units": [slide]}, settings)

    assert fake_model.invoke_calls == 1
    understood_slide = first_state["slide_units"][0]
    assert understood_slide.image_path is not None
    assert understood_slide.image_path.exists()
    assert understood_slide.vlm_summary == "缓存测试摘要"
    assert understood_slide.visual_content_type == SlideVisualContentType.TEXT_ONLY

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.slide_processing.nodes.build_vision_model",
        lambda settings: pytest.fail("缓存命中时不应再次构建 VLM"),
    )
    second_state = understand_slides({"slide_units": [slide]}, settings)

    assert second_state["slide_units"][0].vlm_summary == "缓存测试摘要"
    assert second_state["slide_units"][0].visual_content_type == SlideVisualContentType.TEXT_ONLY
    assert second_state["slide_units"][0].image_path == understood_slide.image_path


def test_understand_slides_rebuilds_outdated_cache(monkeypatch, tmp_path: Path) -> None:
    """旧版本缓存缺少新字段时应重新调用 VLM。"""

    fake_model = _FakeVisionModel()
    slide = SlideUnit(
        slide_id="slide_0001",
        page_index=1,
        source_path=tmp_path / "sample.pdf",
        extracted_text="Sample extracted text",
    )
    cache_dir = tmp_path / ".cache"
    understanding_dir = cache_dir / "understanding"
    understanding_dir.mkdir(parents=True, exist_ok=True)
    cache_path = understanding_dir / "slide_0001.json"

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.slide_processing.nodes.render_slide_page",
        lambda path, page_index: b"fake-png-bytes",
    )
    cache_path.write_text(
        json.dumps(
            {
                "slide_id": slide.slide_id,
                "cache_version": UNDERSTANDING_CACHE_VERSION - 1,
                "content_hash": "mismatched-will-be-overwritten",
                "result": {
                    "vlm_summary": "旧缓存",
                    "visual_entities": [],
                    "formula_notes": [],
                    "slide_type": "content",
                    "confidence": 0.95,
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.slide_processing.nodes.build_vision_model",
        lambda settings, operation_name=None: fake_model,
    )

    state = understand_slides(
        {"slide_units": [slide]},
        AppSettings(llm_model="test-model", cache_dir=cache_dir),
    )

    assert fake_model.invoke_calls == 1
    assert state["slide_units"][0].visual_content_type == SlideVisualContentType.TEXT_ONLY
    updated_payload = json.loads(cache_path.read_text(encoding="utf-8"))
    assert updated_payload["cache_version"] == UNDERSTANDING_CACHE_VERSION


def test_understand_slides_writes_cache_under_course_scope(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """课程缓存键存在时，understanding 缓存应写入课程级子目录。"""

    fake_model = _FakeVisionModel()
    transcript_path = tmp_path / "lesson.txt"
    slide_path = tmp_path / "slides.pdf"
    slide = SlideUnit(
        slide_id="slide_0001",
        page_index=1,
        source_path=slide_path,
        extracted_text="Sample extracted text",
    )
    course_cache_key = build_course_cache_key(
        transcript_path=transcript_path,
        slide_path=slide_path,
    )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.slide_processing.nodes.render_slide_page",
        lambda path, page_index: b"fake-png-bytes",
    )
    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.slide_processing.nodes.build_vision_model",
        lambda settings, operation_name=None: fake_model,
    )

    state = understand_slides(
        {
            "transcript_path": str(transcript_path),
            "slide_path": str(slide_path),
            "course_cache_key": course_cache_key,
            "slide_units": [slide],
        },
        AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache"),
    )

    scoped_root = tmp_path / ".cache" / "courses" / course_cache_key
    understanding_dir = scoped_root / "understanding"
    manifest_path = scoped_root / COURSE_CACHE_MANIFEST_FILENAME
    understood_slide = state["slide_units"][0]

    assert fake_model.invoke_calls == 1
    assert understood_slide.image_path == understanding_dir / "slide_0001.png"
    assert (understanding_dir / "slide_0001.json").exists()
    manifest_payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest_payload["transcript_name"] == "lesson.txt"
    assert manifest_payload["slide_name"] == "slides.pdf"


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
        lambda settings, operation_name=None: pytest.fail("带时间戳的 slide 不应触发 VLM 对齐"),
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


def test_align_slides_to_periods_writes_vlm_cache_under_course_scope(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """课程缓存键存在时，alignment VLM 缓存应写入课程级子目录。"""

    fake_model = _FakeAlignmentVisionModel()
    transcript_path = tmp_path / "lesson.txt"
    slide_path = tmp_path / "slides.pdf"
    course_cache_key = build_course_cache_key(
        transcript_path=transcript_path,
        slide_path=slide_path,
    )
    image_path = tmp_path / "slide_0001.png"
    image_path.write_bytes(b"fake-png-bytes")
    periods = [
        Period(
            period_id="period_001",
            start_ts=0.0,
            end_ts=20.0,
            title="第一段",
            teaching_goal="目标一",
            boundary_reason="test",
            subtitle_ids=["sub_0001"],
        )
    ]
    slide = SlideUnit(
        slide_id="slide_0001",
        page_index=1,
        source_path=slide_path,
        image_path=image_path,
        extracted_text="Untimestamped slide text",
        vlm_summary="课程级缓存路径测试",
    )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.slide_processing.nodes.build_vision_model",
        lambda settings, operation_name=None: fake_model,
    )

    state = align_slides_to_periods_or_chunks(
        {
            "transcript_path": str(transcript_path),
            "slide_path": str(slide_path),
            "course_cache_key": course_cache_key,
            "periods": periods,
            "slide_units": [slide],
        },
        AppSettings(llm_model="test-model", cache_dir=tmp_path / ".cache"),
    )

    alignment_dir = tmp_path / ".cache" / "courses" / course_cache_key / "alignment"
    cache_path = alignment_dir / "slide_0001.json"

    assert fake_model.invoke_calls == 1
    assert cache_path.exists()
    cache_payload = json.loads(cache_path.read_text(encoding="utf-8"))
    assert cache_payload["result"]["alignments"][0]["period_id"] == "period_001"
    assert state["periods"][0].slide_units[0].alignment_evidence == "课程级缓存路径测试"


def test_align_slides_to_periods_keeps_input_order_when_vlm_runs_in_parallel(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """并行 VLM 对齐后，同一 period 内 slide 挂载顺序仍应与输入顺序一致。"""

    periods = [
        Period(
            period_id="period_001",
            start_ts=0.0,
            end_ts=20.0,
            title="第一段",
            teaching_goal="目标一",
            boundary_reason="test",
            subtitle_ids=["sub_0001"],
        )
    ]
    slides = [
        SlideUnit(
            slide_id="slide_0001",
            page_index=1,
            image_path=tmp_path / "slide_0001.png",
            extracted_text="第一页",
            vlm_summary="第一页摘要",
        ),
        SlideUnit(
            slide_id="slide_0002",
            page_index=2,
            image_path=tmp_path / "slide_0002.png",
            extracted_text="第二页",
            vlm_summary="第二页摘要",
        ),
    ]

    def _fake_align(*, slide, periods, settings, cache_dir, period_boundary_hash, model):
        if slide.slide_id == "slide_0001":
            time.sleep(0.05)
        return SlideAlignmentResult(
            alignments=[
                SlideAlignmentItem(
                    period_id="period_001",
                    score=0.9,
                    evidence=slide.slide_id,
                )
            ]
        )

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.slide_processing.nodes._align_slide_with_vlm",
        _fake_align,
    )

    state = align_slides_to_periods_or_chunks(
        {"periods": periods, "slide_units": slides},
        AppSettings(llm_model="test-model", llm_max_parallel_calls=2),
    )

    mounted_slide_ids = [item.slide_id for item in state["periods"][0].slide_units]
    mounted_evidences = [item.alignment_evidence for item in state["periods"][0].slide_units]

    assert mounted_slide_ids == ["slide_0001", "slide_0002"]
    assert mounted_evidences == ["slide_0001", "slide_0002"]
