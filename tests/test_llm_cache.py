"""LLM 调用缓存行为测试模块。

作用：
    验证统一 LLM 缓存层在文本结构化调用和多模态策略调用中都能稳定命中。

调用场景：
    作为 providers 层缓存改造后的最小回归测试，在 `pytest` 中执行。
"""

from __future__ import annotations

import base64
import hashlib
import json
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from langchain_core.exceptions import OutputParserException
from langchain_core.messages import HumanMessage
from loguru import logger
from openai import APITimeoutError, InternalServerError, RateLimitError
from PIL import Image

from study_content_opt.config import AppSettings
from study_content_opt.domain.models import (
    Chunk,
    ChunkType,
    Period,
    SlideUnit,
    SlideVisualContentType,
    SubtitleUnit,
)
from study_content_opt.providers.llm import (
    OPENAI_COMPATIBLE_USER_AGENT,
    build_openai_client,
    build_text_model,
    extract_text_response_content,
    resolve_model_name,
    resolve_model_route,
    resolve_model_routes,
)
from study_content_opt.providers.llm_cache import (
    _is_recoverable_upstream_error,
    _should_try_openai_streaming_structured_fallback,
    invoke_structured_output_with_cache,
)
from study_content_opt.system_a.graphs.assembly.composition import (
    compose_within_period_fragments_with_llm,
)
from study_content_opt.system_a.graphs.assembly.context_builders import build_single_period_context
from study_content_opt.system_a.graphs.assembly.models import StrategyFragment
from study_content_opt.system_a.graphs.assembly.schemas import (
    LLMComposedSectionResponse,
    LLMStrategyFragmentResponse,
)
from study_content_opt.system_a.graphs.assembly.strategies.base import BaseLLMTeachingStrategy
from study_content_opt.system_a.graphs.assembly.strategies.registry import (
    build_default_strategy_registry,
)


class _FakeTextModel:
    """最小文本模型桩对象。

    作用：
        模拟 `with_structured_output().invoke()` 调用链，并记录真实调用次数。

    调用场景：
        文本缓存命中测试通过 monkeypatch 注入该对象。
    """

    def __init__(self) -> None:
        """初始化文本模型调用计数。"""

        self.invoke_calls = 0

    def with_structured_output(self, schema):
        """保持与 LangChain 接口一致并返回自身。"""

        return self

    def invoke(self, prompt: str) -> LLMComposedSectionResponse:
        """返回固定的结构化润色结果。"""

        self.invoke_calls += 1
        return LLMComposedSectionResponse(
            sections=[
                {
                    "content": f"缓存命中文本结果：{prompt[:12]}[cite:F0001]",
                    "fused": True,
                    "source_strategy": "statement",
                    "source_tag": "cached",
                    "content_type": "正文",
                }
            ]
        )


class _TextModelWithContent:
    """可配置返回内容的文本模型桩对象。

    作用：
        让缓存命中测试能区分响应来自哪个模型或路由。

    调用场景：
        request bucket 与兼容命中测试需要断言第二次调用是否真实触发模型。
    """

    def __init__(self, content: str) -> None:
        """初始化固定返回内容和调用计数。"""

        self.content = content
        self.invoke_calls = 0

    def with_structured_output(self, schema):
        """保持与 LangChain 接口一致并返回自身。"""

        return self

    def invoke(self, prompt: str) -> LLMComposedSectionResponse:
        """返回携带固定正文的结构化响应。"""

        self.invoke_calls += 1
        return LLMComposedSectionResponse(
            sections=[
                {
                    "content": self.content,
                    "content_type": "正文",
                }
            ]
        )


def test_extract_text_response_content_flattens_text_blocks() -> None:
    """自由文本响应包含 OpenAI content blocks 时，应只拼接文本正文。"""

    class _Message:
        """模拟 LangChain AIMessage 的 content 字段。"""

        content = [
            {"type": "text", "text": "第一段"},
            {"type": "text", "text": "第二段"},
        ]

    assert extract_text_response_content(_Message()) == "第一段\n第二段"


def test_extract_text_response_content_flattens_single_text_block() -> None:
    """自由文本响应是单个 content block 时，也应只提取正文。"""

    class _Message:
        """模拟上游直接把 content 返回为单个 text block 的情况。"""

        content = {
            "type": "text",
            "text": "这才是应该交给聊天壳的正文。",
            "extras": {"signature": "ignored"},
        }

    assert extract_text_response_content(_Message()) == "这才是应该交给聊天壳的正文。"


def test_extract_text_response_content_flattens_serialized_text_block() -> None:
    """已被错误字符串化的 text block 读取历史时也应恢复正文。"""

    serialized = "{'type': 'text', 'text': '**历史回答正文**', 'extras': {'signature': 'ignored'}}"

    assert extract_text_response_content(serialized) == "**历史回答正文**"


class _FakeVisionModel:
    """最小视觉模型桩对象。

    作用：
        模拟带结构化输出的多模态模型，并记录真实调用次数。

    调用场景：
        多模态策略缓存命中测试通过 monkeypatch 注入该对象。
    """

    def __init__(self) -> None:
        """初始化视觉模型调用计数。"""

        self.invoke_calls = 0

    def with_structured_output(self, schema):
        """保持与 LangChain 接口一致并返回自身。"""

        return self

    def invoke(self, messages) -> LLMStrategyFragmentResponse:
        """返回固定的策略片段结果。"""

        self.invoke_calls += 1
        return LLMStrategyFragmentResponse(
            fragments=[
                {
                    "content_type": "讲解",
                    "content": "缓存命中的多模态策略结果。",
                }
            ]
        )


class _VisionCacheStrategy(BaseLLMTeachingStrategy):
    """用于验证多模态缓存命中的最小策略实现。"""

    name = "vision_cache_strategy"
    input_scope = "single_period"
    output_placement = "within_period"
    source_tag = "test"
    description = "test"
    applicability_hint = "test"
    integration_hint = "test"
    requires_slide_images = True

    def build_task_instruction(self) -> str:
        """返回最小任务说明。"""

        return "生成缓存测试内容。"


def _build_period() -> Period:
    """构造最小 period 样本。"""

    return Period(
        period_id="period_001",
        start_ts=0.0,
        end_ts=20.0,
        title="第一段",
        teaching_goal="介绍核心概念",
        boundary_reason="test",
        confidence=0.9,
        subtitle_ids=["sub_0001", "sub_0002"],
    )


def _build_chunk() -> Chunk:
    """构造与 period 对应的最小 chunk 样本。"""

    return Chunk(
        chunk_id="chunk_0001",
        period_id="period_001",
        start_ts=0.0,
        end_ts=20.0,
        chunk_type=ChunkType.OVERVIEW,
        micro_topic="概念引入",
        speaker_intent="introduce",
        summary="介绍核心概念。",
        subtitle_ids=["sub_0001", "sub_0002"],
    )


def _build_subtitles() -> list[SubtitleUnit]:
    """构造与样本 period 对应的字幕对象。"""

    return [
        SubtitleUnit(
            subtitle_id="sub_0001",
            start_ts=0.0,
            end_ts=10.0,
            text="First part introduction.",
            raw_index=0,
        ),
        SubtitleUnit(
            subtitle_id="sub_0002",
            start_ts=10.0,
            end_ts=20.0,
            text="First part detail.",
            raw_index=1,
        ),
    ]


def _build_openai_internal_server_error() -> InternalServerError:
    """构造最小的 OpenAI 5xx 异常对象。

    作用：
        为 provider 层“上游可恢复错误”分类测试提供稳定异常样本。

    调用场景：
        带图请求 fallback 行为测试需要模拟兼容网关 502/5xx 故障。
    """

    request = httpx.Request("POST", "https://primary-gateway.example/v1/responses")
    response = httpx.Response(502, request=request)
    return InternalServerError(
        "bad gateway",
        response=response,
        body={
            "type": "bad_response_status_code",
            "code": "bad_response_status_code",
            "message": "openai_error",
            "param": "",
        },
    )


def _build_openai_timeout_error() -> APITimeoutError:
    """构造最小的 OpenAI 超时异常对象。"""

    request = httpx.Request("POST", "https://primary-gateway.example/v1/responses")
    return APITimeoutError(request=request)


def _build_openai_rate_limit_error() -> RateLimitError:
    """构造最小的 OpenAI 429 异常对象。"""

    request = httpx.Request("POST", "https://fallback-gateway.example/v1/responses")
    response = httpx.Response(429, request=request)
    return RateLimitError(
        "rate limit",
        response=response,
        body={
            "type": "bad_response_status_code",
            "code": "bad_response_status_code",
            "message": "您的套餐已不足，请重置",
            "param": "",
        },
    )


def _make_test_image_data_url(index: int) -> str:
    """构造可被 provider 拼图逻辑解码的测试图片 data URL。

    作用：
        避免在 llm_cache 集成测试中使用不可解码的占位 base64。

    关键输入输出：
        输入为图片序号；输出为 PNG data URL。

    调用场景：
        多图拼图压缩和失败后重试测试构造 `HumanMessage` 时调用。
    """

    image = Image.new("RGBA", (24, 16), (index % 255, 80, 120, 255))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _build_vision_invoke_input(image_count: int) -> list[HumanMessage]:
    """构造包含指定数量内联图片的视觉调用输入。"""

    return [
        HumanMessage(
            content=[
                {"type": "text", "text": "请根据这些图片生成策略 fragment。"},
                *[
                    {
                        "type": "image_url",
                        "image_url": {"url": _make_test_image_data_url(index)},
                    }
                    for index in range(image_count)
                ],
            ]
        )
    ]


def _count_image_parts_in_message_input(invoke_input: object) -> int:
    """统计测试收到的多模态输入中图片 part 数量。"""

    messages = invoke_input if isinstance(invoke_input, list) else [invoke_input]
    count = 0
    for message in messages:
        content = getattr(message, "content", None)
        if not isinstance(content, list):
            continue
        count += sum(
            1
            for part in content
            if isinstance(part, dict) and part.get("type") == "image_url"
        )
    return count


def _build_openai_proxy_read_timeout_error() -> InternalServerError:
    """构造最小的 OpenAI 524 代理读超时异常对象。"""

    request = httpx.Request("POST", "https://primary-gateway.example/v1/responses")
    response = httpx.Response(524, request=request)
    return InternalServerError(
        "proxy read timeout",
        response=response,
        body={
            "type": "bad_response_status_code",
            "code": "bad_response_status_code",
            "message": (
                "The origin web server did not return a complete response within the "
                "120-second Proxy Read Timeout window. The connection was established, "
                "but the origin took too long to respond."
            ),
            "param": "",
        },
    )


def _list_debug_trace_files(settings: AppSettings, operation_name: str) -> list[Path]:
    """返回指定操作名对应的调试 trace 文件列表。"""

    operation_dir = (
        settings.cache_dir / settings.llm_debug_recording_subdir / operation_name
    )
    return sorted(operation_dir.rglob("*.json"))


def _read_debug_trace(path: Path) -> dict[str, object]:
    """读取单个调试 trace JSON 文件。"""

    return json.loads(path.read_text(encoding="utf-8"))


def _capture_warning_logs() -> tuple[list[dict[str, object]], int]:
    """收集 loguru warning 日志，便于断言结构化 extra 字段。"""

    records: list[dict[str, object]] = []
    sink_id = logger.add(
        lambda message: records.append(message.record),
        level="WARNING",
    )
    return records, sink_id


def _capture_info_logs() -> tuple[list[dict[str, object]], int]:
    """收集 loguru info 日志，便于断言请求侧观测字段。"""

    records: list[dict[str, object]] = []
    sink_id = logger.add(
        lambda message: records.append(message.record),
        level="INFO",
    )
    return records, sink_id


def test_debug_recording_defaults_to_enabled_with_llm_debug_subdir() -> None:
    """原始调试记录应默认开启，并写入 `.cache/llm_debug/`。"""

    settings = AppSettings(
        llm_model="test-model",
        _env_file=None,
    )

    assert settings.llm_debug_recording_enabled is True
    assert settings.llm_debug_recording_subdir == "llm_debug"


def test_structured_output_invocation_writes_single_debug_trace(tmp_path: Path) -> None:
    """单路由成功调用应写出一份包含原始请求和原始返回的 trace。"""

    fake_model = _FakeTextModel()
    settings = AppSettings(
        llm_model="test-model",
        cache_dir=tmp_path / ".cache",
        _env_file=None,
    )

    result = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMComposedSectionResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: fake_model,
        invoke_input="请输出结构化 section",
        operation_name="within_period_composition",
        model_role="text",
        cache_input_payload={
            "period_id": "period_001",
            "prompt": "请输出结构化 section",
            "writing_style": {
                "injected": True,
                "source": "providers.openai",
                "length": 9,
                "hash": "style-hash",
            },
        },
    )

    assert result.sections[0].content.startswith("缓存命中文本结果")

    trace_files = _list_debug_trace_files(settings, "within_period_composition")
    assert len(trace_files) == 1

    trace_payload = _read_debug_trace(trace_files[0])
    assert trace_payload["metadata"]["operation_name"] == "within_period_composition"
    assert trace_payload["metadata"]["model_role"] == "text"
    assert trace_payload["metadata"]["writing_style"] == {
        "injected": True,
        "source": "providers.openai",
        "length": 9,
        "hash": "style-hash",
    }
    assert trace_payload["final_outcome"]["status"] == "success"
    assert trace_payload["final_outcome"]["used_cache"] is False
    assert len(trace_payload["events"]) == 1
    assert trace_payload["events"][0]["stage"] == "structured_invoke"
    assert trace_payload["events"][0]["status"] == "success"
    assert trace_payload["events"][0]["request_payload"] == "请输出结构化 section"
    assert trace_payload["events"][0]["raw_response_payload"]["sections"][0]["content"].startswith(
        "缓存命中文本结果"
    )


def test_structured_output_request_log_includes_image_count_and_payload_size(
    tmp_path: Path,
) -> None:
    """真实请求开始日志应包含图片数量和估算请求体大小。"""

    fake_model = _FakeVisionModel()
    settings = AppSettings(
        llm_model="test-model",
        cache_dir=tmp_path / ".cache",
        llm_cache_enabled=False,
        llm_openai_structured_output_strategy="native",
        _env_file=None,
    )
    invoke_input = [
        HumanMessage(
            content=[
                {"type": "text", "text": "请分析这些图片。"},
                {
                    "type": "image_url",
                    "image_url": {"url": "data:image/png;base64,AAAA"},
                },
                {
                    "type": "image_url",
                    "image_url": {"url": "data:image/png;base64,BBBB"},
                },
            ]
        )
    ]
    info_records, sink_id = _capture_info_logs()
    try:
        invoke_structured_output_with_cache(
            settings=settings,
            schema=LLMStrategyFragmentResponse,
            model_factory=lambda settings, operation_name=None, route_override=None: fake_model,
            invoke_input=invoke_input,
            operation_name="strategy_execution_vision_test",
            model_role="vision",
            cache_input_payload={
                "prompt": "请分析这些图片。",
                "slide_images": [b"image-a", b"image-b"],
            },
        )
    finally:
        logger.remove(sink_id)

    request_records = [
        record
        for record in info_records
        if record["message"] == "Starting structured model provider request"
    ]
    assert len(request_records) == 1
    request_extra = request_records[0]["extra"]
    assert request_extra["image_count"] == 2
    assert request_extra["request_payload_size_bytes"] > 0
    assert request_extra["request_payload_size_mb"] > 0


def test_semantic_validation_failure_log_includes_debug_trace_path(tmp_path: Path) -> None:
    """业务语义校验失败时日志应指出原始请求 trace JSON 位置。"""

    class _EmptyCompositionModel:
        """模拟模型返回 schema 合法但业务不可用的空 composition。"""

        def with_structured_output(self, schema):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, prompt: str) -> LLMComposedSectionResponse:
            """返回空 sections，用于触发业务语义校验失败。"""

            return LLMComposedSectionResponse(sections=[])

    settings = AppSettings(
        llm_model="test-model",
        cache_dir=tmp_path / ".cache",
        _env_file=None,
    )
    warning_records, sink_id = _capture_warning_logs()
    try:
        with pytest.raises(ValueError, match="空 composition 响应"):
            invoke_structured_output_with_cache(
                settings=settings,
                schema=LLMComposedSectionResponse,
                model_factory=lambda settings, operation_name=None, route_override=None: (
                    _EmptyCompositionModel()
                ),
                invoke_input="请输出结构化 section",
                operation_name="within_period_composition",
                model_role="text",
                cache_input_payload={
                    "period_id": "period_001",
                    "prompt": "请输出结构化 section",
                },
                response_validator=lambda result: (
                    None
                    if any(item.content.strip() for item in result.sections)
                    else (_ for _ in ()).throw(ValueError("空 composition 响应"))
                ),
            )
    finally:
        logger.remove(sink_id)

    trace_files = _list_debug_trace_files(settings, "within_period_composition")
    assert len(trace_files) == 1
    trace_path = str(trace_files[0])
    semantic_failure_records = [
        record
        for record in warning_records
        if record["message"] == "Structured response failed semantic validation"
    ]
    assert semantic_failure_records
    assert semantic_failure_records[0]["extra"]["debug_trace_path"] == trace_path

    trace_payload = _read_debug_trace(trace_files[0])
    assert trace_payload["events"][0]["request_payload"] == "请输出结构化 section"
    assert trace_payload["events"][0]["raw_response_payload"]["sections"] == []


def test_cache_hit_does_not_generate_additional_debug_trace(tmp_path: Path) -> None:
    """缓存命中后不应伪造新的原始调用 trace。"""

    fake_model = _FakeTextModel()
    settings = AppSettings(
        llm_model="test-model",
        cache_dir=tmp_path / ".cache",
        _env_file=None,
    )

    invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMComposedSectionResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: fake_model,
        invoke_input="请输出结构化 section",
        operation_name="within_period_composition",
        model_role="text",
        cache_input_payload={
            "period_id": "period_001",
            "prompt": "请输出结构化 section",
        },
    )

    trace_files_after_first_call = _list_debug_trace_files(settings, "within_period_composition")
    assert len(trace_files_after_first_call) == 1

    invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMComposedSectionResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: pytest.fail(
            "缓存命中时不应再次构建模型"
        ),
        invoke_input="请输出结构化 section",
        operation_name="within_period_composition",
        model_role="text",
        cache_input_payload={
            "period_id": "period_001",
            "prompt": "请输出结构化 section",
        },
    )

    trace_files_after_second_call = _list_debug_trace_files(settings, "within_period_composition")
    assert trace_files_after_second_call == trace_files_after_first_call


def test_fallback_route_attempts_are_recorded_in_single_debug_trace(tmp_path: Path) -> None:
    """主路由失败、fallback 成功时应写入同一份 trace。"""

    class _PrimaryFailingVisionModel:
        """模拟主路由上游故障。"""

        def __init__(self) -> None:
            """记录调用次数。"""

            self.invoke_calls = 0

        def with_structured_output(self, schema):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, prompt):
            """抛出网关 5xx 错误。"""

            self.invoke_calls += 1
            raise _build_openai_internal_server_error()

    class _FallbackVisionModel:
        """模拟 fallback 成功返回结果。"""

        def __init__(self) -> None:
            """记录调用次数。"""

            self.invoke_calls = 0

        def with_structured_output(self, schema):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, prompt) -> LLMStrategyFragmentResponse:
            """返回固定成功结果。"""

            self.invoke_calls += 1
            return LLMStrategyFragmentResponse(
                fragments=[
                    {
                        "content_type": "讲解",
                        "content": "fallback 路由成功返回的视觉结果。",
                    }
                ]
            )

    primary_model = _PrimaryFailingVisionModel()
    fallback_model = _FallbackVisionModel()
    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        cache_dir=tmp_path / ".cache",
        llm_operation_route_chains={
            "strategy_execution_vision_faq": [
                {"provider": "openai", "model": "gpt-5.4"},
                {
                    "provider": "openai",
                    "model": "gpt-5.4",
                    "credential_source": "fallback",
                },
            ]
        },
        _env_file=None,
    )

    def _factory(settings, operation_name=None, route_override=None):
        """按凭证身份返回主/备模型桩。"""

        if route_override is not None and route_override.credential_source == "fallback":
            return fallback_model
        return primary_model

    warning_records, sink_id = _capture_warning_logs()
    try:
        result = invoke_structured_output_with_cache(
            settings=settings,
            schema=LLMStrategyFragmentResponse,
            model_factory=_factory,
            invoke_input=[
                HumanMessage(
                    content=[
                        {"type": "text", "text": "请根据图片生成 FAQ。"},
                        {
                            "type": "image_url",
                            "image_url": {"url": "data:image/png;base64,ZmFrZS1pbWFnZQ=="},
                        },
                    ]
                )
            ],
            operation_name="strategy_execution_vision_faq",
            model_role="vision",
            cache_input_payload={
                "prompt": "请根据图片生成 FAQ。",
                "slide_images": [b"same-image"],
            },
        )
    finally:
        logger.remove(sink_id)

    assert result.fragments[0].content == "fallback 路由成功返回的视觉结果。"

    trace_files = _list_debug_trace_files(settings, "strategy_execution_vision_faq")
    assert len(trace_files) == 1

    trace_payload = _read_debug_trace(trace_files[0])
    assert trace_payload["final_outcome"]["status"] == "success"
    assert trace_payload["final_outcome"]["used_fallback"] is True
    assert [item["status"] for item in trace_payload["events"]] == ["error", "success"]
    assert [item["route_index"] for item in trace_payload["events"]] == [1, 2]
    route_failure_records = [
        record for record in warning_records if record["message"] == "Structured model route failed"
    ]
    assert route_failure_records
    assert route_failure_records[0]["extra"]["debug_trace_path"] == str(trace_files[0])


def test_route_failure_log_includes_error_message_and_writes_trace_snapshot(
    tmp_path: Path,
) -> None:
    """路由失败日志应直接包含错误原因，并让 trace 路径立即可读。"""

    class _PrimaryFailingVisionModel:
        """模拟主路由上游故障，并在日志阶段检查 trace 文件。"""

        def with_structured_output(self, schema):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, prompt):
            """抛出网关 5xx 错误。"""

            raise _build_openai_internal_server_error()

    class _FallbackFailingVisionModel:
        """模拟 fallback 触发配额类 429 错误。"""

        def with_structured_output(self, schema):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, prompt):
            """抛出包含中文原因的限流错误。"""

            raise _build_openai_rate_limit_error()

    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        cache_dir=tmp_path / ".cache",
        llm_operation_route_chains={
            "strategy_execution_vision_faq": [
                {"provider": "openai", "model": "gpt-5.4"},
                {
                    "provider": "openai",
                    "model": "gpt-5.4",
                    "credential_source": "fallback",
                },
            ]
        },
        _env_file=None,
    )

    def _factory(settings, operation_name=None, route_override=None):
        """按凭证身份返回主/备失败模型桩。"""

        if route_override is not None and route_override.credential_source == "fallback":
            return _FallbackFailingVisionModel()
        return _PrimaryFailingVisionModel()

    warning_records: list[dict[str, object]] = []
    trace_exists_at_log: list[bool] = []

    def _capture_route_failure(message):
        """在 warning 写出当场检查 trace 路径是否已经可读。"""

        record = message.record
        warning_records.append(record)
        if record["message"] != "Structured model route failed":
            return
        trace_path_value = record["extra"].get("debug_trace_path")
        trace_exists_at_log.append(bool(trace_path_value and Path(trace_path_value).exists()))

    sink_id = logger.add(_capture_route_failure, level="WARNING")
    try:
        with pytest.raises(RateLimitError):
            invoke_structured_output_with_cache(
                settings=settings,
                schema=LLMStrategyFragmentResponse,
                model_factory=_factory,
                invoke_input=[
                    HumanMessage(
                        content=[
                            {"type": "text", "text": "请根据图片生成 FAQ。"},
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": "data:image/png;base64,ZmFrZS1pbWFnZQ=="
                                },
                            },
                        ]
                    )
                ],
                operation_name="strategy_execution_vision_faq",
                model_role="vision",
                cache_input_payload={
                    "prompt": "请根据图片生成 FAQ。",
                    "slide_images": [b"same-image"],
                },
            )
    finally:
        logger.remove(sink_id)

    route_failure_records = [
        record for record in warning_records if record["message"] == "Structured model route failed"
    ]
    assert len(route_failure_records) == 2
    assert trace_exists_at_log == [True, True]
    for record in route_failure_records:
        trace_path = Path(record["extra"]["debug_trace_path"])
        assert trace_path.exists()
        assert record["extra"]["error_message"]
    assert "您的套餐已不足，请重置" in route_failure_records[-1]["extra"]["error_message"]


def test_route_failure_log_keeps_long_error_message_readable(tmp_path: Path) -> None:
    """长上游错误原因不应在日志中被压缩成 `str(len=...)`。"""

    class _FailingVisionModel:
        """模拟上游返回 524 代理读超时。"""

        def with_structured_output(self, schema):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, prompt):
            """抛出长文本错误原因。"""

            raise _build_openai_proxy_read_timeout_error()

    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        cache_dir=tmp_path / ".cache",
        _env_file=None,
    )
    warning_records, sink_id = _capture_warning_logs()
    try:
        with pytest.raises(InternalServerError):
            invoke_structured_output_with_cache(
                settings=settings,
                schema=LLMStrategyFragmentResponse,
                model_factory=lambda settings, operation_name=None, route_override=None: (
                    _FailingVisionModel()
                ),
                invoke_input=[
                    HumanMessage(
                        content=[
                            {"type": "text", "text": "请根据图片生成 FAQ。"},
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": "data:image/png;base64,ZmFrZS1pbWFnZQ=="
                                },
                            },
                        ]
                    )
                ],
                operation_name="strategy_execution_vision_faq",
                model_role="vision",
                cache_input_payload={
                    "prompt": "请根据图片生成 FAQ。",
                    "slide_images": [b"same-image"],
                },
            )
    finally:
        logger.remove(sink_id)

    route_failure_record = next(
        record for record in warning_records if record["message"] == "Structured model route failed"
    )
    assert route_failure_record["extra"]["error_message"] == "Proxy Read Timeout"
    assert "120-second Proxy Read Timeout" in route_failure_record["extra"]["error_detail"]


def test_incomplete_chunked_read_is_recoverable_upstream_error() -> None:
    """chunked 响应体中途断开时，应视为可切换路由或恢复的上游传输故障。"""

    error = httpx.RemoteProtocolError(
        "peer closed connection without sending complete message body "
        "(incomplete chunked read)"
    )

    assert _is_recoverable_upstream_error(error) is True


def test_new_api_gateway_image_convert_failure_is_recoverable_upstream_error() -> None:
    """Gemini 网关图片转换失败时，应视为可切换 fallback 的上游兼容故障。"""

    error = RuntimeError(
        "500 None. {'error': {'message': \"get file data from "
        "'base64:data:image/jpeg;base64,_9j_...' failed: failed to decode base64 "
        "data: illegal base64 data at input byte 0\", 'type': 'new_api_error', "
        "'param': '', 'code': 'convert_request_failed'}}"
    )

    assert _is_recoverable_upstream_error(error) is True


def test_new_api_gateway_no_available_channel_is_recoverable_upstream_error() -> None:
    """Gemini 网关无可用模型通道时，应允许切换到配置的 fallback 路由。"""

    error = RuntimeError(
        "503 None. {'error': {'message': 'No available channel for model "
        "gemini-3.1-pro. Please try switching to another model or contact support "
        "for assistance', 'type': 'new_api_error', 'param': '', "
        "'code': 'model_not_found'}}"
    )

    assert _is_recoverable_upstream_error(error) is True


def test_large_image_payload_uses_collage_before_first_provider_call(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """payload 超过阈值时，首次真实调用应直接使用拼图压缩请求。"""

    class _RecordingVisionModel:
        """记录真实 provider 收到的输入。"""

        def __init__(self) -> None:
            """初始化调用记录。"""

            self.invoke_inputs: list[object] = []

        def with_structured_output(self, schema):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, messages) -> LLMStrategyFragmentResponse:
            """记录输入并返回固定结构化结果。"""

            self.invoke_inputs.append(messages)
            return LLMStrategyFragmentResponse(
                fragments=[{"content_type": "讲解", "content": "拼图压缩成功。"}]
            )

    monkeypatch.setattr(
        "study_content_opt.providers.llm_cache.IMAGE_COLLAGE_DIRECT_PAYLOAD_THRESHOLD_BYTES",
        1,
    )
    model = _RecordingVisionModel()
    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        cache_dir=tmp_path / ".cache",
        llm_cache_enabled=False,
        _env_file=None,
    )

    result = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMStrategyFragmentResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: model,
        invoke_input=_build_vision_invoke_input(11),
        operation_name="strategy_execution_vision_statement",
        model_role="vision",
        cache_input_payload={"prompt": "请根据这些图片生成策略 fragment。"},
    )

    assert result.fragments[0].content == "拼图压缩成功。"
    assert len(model.invoke_inputs) == 1
    assert _count_image_parts_in_message_input(model.invoke_inputs[0]) == 3
    first_message = model.invoke_inputs[0][0]
    assert "image_001" in first_message.content[0]["text"]

    trace_files = _list_debug_trace_files(settings, "strategy_execution_vision_statement")
    assert len(trace_files) == 1
    trace_payload = _read_debug_trace(trace_files[0])
    assert trace_payload["metadata"]["image_transform"]["trigger_reason"] == "payload_threshold"
    assert trace_payload["events"][0]["image_transform"]["collage_image_count"] == 3


def test_google_genai_collage_request_uses_media_blocks_without_data_url_prefix(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """Gemini 原生路由发送拼图时不应把 data URL 原样交给上游网关。"""

    class _RecordingVisionModel:
        """记录 google_genai 路由真实收到的多模态输入。"""

        def __init__(self) -> None:
            """初始化调用记录。"""

            self.invoke_inputs: list[object] = []

        def with_structured_output(self, schema, **kwargs):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, messages) -> LLMStrategyFragmentResponse:
            """记录输入并返回固定结构化结果。"""

            self.invoke_inputs.append(messages)
            return LLMStrategyFragmentResponse(
                fragments=[{"content_type": "讲解", "content": "Gemini 拼图输入成功。"}]
            )

    monkeypatch.setattr(
        "study_content_opt.providers.llm_cache.IMAGE_COLLAGE_DIRECT_PAYLOAD_THRESHOLD_BYTES",
        1,
    )
    model = _RecordingVisionModel()
    settings = AppSettings(
        llm_provider="openai",
        llm_model="default-text-model",
        cache_dir=tmp_path / ".cache",
        llm_cache_enabled=False,
        llm_operation_route_chains={
            "strategy_execution_vision_statement": [
                {
                    "provider": "google_genai",
                    "model": "gemini-3.1-pro",
                    "base_url": "https://gemini-proxy.example/v1beta",
                }
            ]
        },
        _env_file=None,
    )

    result = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMStrategyFragmentResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: model,
        invoke_input=_build_vision_invoke_input(11),
        operation_name="strategy_execution_vision_statement",
        model_role="vision",
        cache_input_payload={"prompt": "请根据这些图片生成策略 fragment。"},
    )

    assert result.fragments[0].content == "Gemini 拼图输入成功。"
    assert len(model.invoke_inputs) == 1
    first_message = model.invoke_inputs[0][0]
    content = first_message.content
    assert isinstance(content, list)
    media_parts = [part for part in content if part.get("type") == "media"]
    image_url_parts = [part for part in content if part.get("type") == "image_url"]
    assert len(media_parts) == 3
    assert image_url_parts == []
    assert all(part["mime_type"] == "image/jpeg" for part in media_parts)
    assert all(not part["data"].startswith("data:") for part in media_parts)


def test_collage_transformed_request_uses_distinct_cache_bucket(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """拼图压缩请求和原始请求必须进入不同缓存 bucket。"""

    class _RecordingVisionModel:
        """返回固定结果并统计真实调用次数。"""

        def __init__(self, content: str) -> None:
            """保存返回正文。"""

            self.content = content
            self.invoke_calls = 0

        def with_structured_output(self, schema):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, messages) -> LLMStrategyFragmentResponse:
            """返回固定结构化结果。"""

            self.invoke_calls += 1
            return LLMStrategyFragmentResponse(
                fragments=[{"content_type": "讲解", "content": self.content}]
            )

    monkeypatch.setattr(
        "study_content_opt.providers.llm_cache.IMAGE_COLLAGE_DIRECT_PAYLOAD_THRESHOLD_BYTES",
        1,
    )
    transformed_model = _RecordingVisionModel("拼图缓存结果。")
    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        cache_dir=tmp_path / ".cache",
        _env_file=None,
    )
    invoke_input = _build_vision_invoke_input(11)
    cache_payload = {"prompt": "请根据这些图片生成策略 fragment。"}

    first = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMStrategyFragmentResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: (
            transformed_model
        ),
        invoke_input=invoke_input,
        operation_name="strategy_execution_vision_statement",
        model_role="vision",
        cache_input_payload=cache_payload,
    )

    monkeypatch.setattr(
        "study_content_opt.providers.llm_cache.IMAGE_COLLAGE_DIRECT_PAYLOAD_THRESHOLD_BYTES",
        10**9,
    )
    original_model = _RecordingVisionModel("原图缓存结果。")
    second = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMStrategyFragmentResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: original_model,
        invoke_input=invoke_input,
        operation_name="strategy_execution_vision_statement",
        model_role="vision",
        cache_input_payload=cache_payload,
    )

    assert first.fragments[0].content == "拼图缓存结果。"
    assert second.fragments[0].content == "原图缓存结果。"
    assert transformed_model.invoke_calls == 1
    assert original_model.invoke_calls == 1
    cache_files = sorted(
        (
            settings.cache_dir
            / settings.llm_cache_subdir
            / "strategy_execution_vision_statement"
        ).rglob("*.json")
    )
    assert len(cache_files) == 2


def test_multi_image_route_failure_retries_same_route_with_collage(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """超过 10 张图片的上游失败，应在同一路由用拼图请求重试一次。"""

    class _FailThenSucceedVisionModel:
        """第一次调用失败，第二次调用成功，并记录两次输入。"""

        def __init__(self) -> None:
            """初始化调用记录。"""

            self.invoke_inputs: list[object] = []

        def with_structured_output(self, schema):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, messages) -> LLMStrategyFragmentResponse:
            """第一次抛出 5xx，第二次返回成功结果。"""

            self.invoke_inputs.append(messages)
            if len(self.invoke_inputs) == 1:
                raise _build_openai_internal_server_error()
            return LLMStrategyFragmentResponse(
                fragments=[{"content_type": "讲解", "content": "拼图 retry 成功。"}]
            )

    monkeypatch.setattr(
        "study_content_opt.providers.llm_cache.IMAGE_COLLAGE_DIRECT_PAYLOAD_THRESHOLD_BYTES",
        10**9,
    )
    model = _FailThenSucceedVisionModel()
    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        cache_dir=tmp_path / ".cache",
        llm_cache_enabled=False,
        _env_file=None,
    )

    result = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMStrategyFragmentResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: model,
        invoke_input=_build_vision_invoke_input(11),
        operation_name="strategy_execution_vision_statement",
        model_role="vision",
        cache_input_payload={"prompt": "请根据这些图片生成策略 fragment。"},
    )

    assert result.fragments[0].content == "拼图 retry 成功。"
    assert len(model.invoke_inputs) == 2
    assert _count_image_parts_in_message_input(model.invoke_inputs[0]) == 11
    assert _count_image_parts_in_message_input(model.invoke_inputs[1]) == 3

    trace_files = _list_debug_trace_files(settings, "strategy_execution_vision_statement")
    trace_payload = _read_debug_trace(trace_files[0])
    assert [event["stage"] for event in trace_payload["events"]] == [
        "structured_invoke",
        "image_collage_retry",
    ]
    assert trace_payload["events"][1]["image_transform"]["trigger_reason"] == (
        "retry_after_route_failure"
    )


def test_small_image_route_failure_does_not_retry_with_collage(tmp_path: Path) -> None:
    """图片数量不超过 10 张时，上游失败不应触发拼图 retry。"""

    class _FailingVisionModel:
        """始终抛出上游 5xx。"""

        def __init__(self) -> None:
            """初始化调用计数。"""

            self.invoke_calls = 0

        def with_structured_output(self, schema):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, messages):
            """抛出 5xx 错误。"""

            self.invoke_calls += 1
            raise _build_openai_internal_server_error()

    model = _FailingVisionModel()
    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        cache_dir=tmp_path / ".cache",
        llm_cache_enabled=False,
        _env_file=None,
    )

    with pytest.raises(InternalServerError):
        invoke_structured_output_with_cache(
            settings=settings,
            schema=LLMStrategyFragmentResponse,
            model_factory=lambda settings, operation_name=None, route_override=None: model,
            invoke_input=_build_vision_invoke_input(10),
            operation_name="strategy_execution_vision_statement",
            model_role="vision",
            cache_input_payload={"prompt": "请根据这些图片生成策略 fragment。"},
        )

    assert model.invoke_calls == 1


def test_openai_streaming_fallback_retries_524_proxy_timeout(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """OpenAI 原生 structured 遇到 524 时应继续尝试 streaming fallback。"""

    class _OpenAIStructuredModel:
        """模拟原生 structured 调用先返回代理超时错误。"""

        def with_structured_output(self, schema):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, prompt: str):
            """抛出需要触发 streaming fallback 的 524 错误。"""

            raise _build_openai_proxy_read_timeout_error()

    class _FakeEvent:
        """模拟 OpenAI Responses API 流事件。"""

        def __init__(self, event_type: str, *, delta: str | None = None, text: str | None = None):
            """保存事件字段。"""

            self.type = event_type
            self.delta = delta
            self.text = text

    class _FakeResponses:
        """模拟 OpenAI SDK 的 responses.create 接口。"""

        def create(self, **kwargs):
            """返回最小流式事件序列。"""

            return [
                _FakeEvent(
                    "response.output_text.delta",
                    delta=(
                        '{"fragments":[{"content":"524 fallback 恢复的结果。",'
                        '"content_type":"总结"}]}'
                    ),
                ),
            ]

    class _FakeOpenAIClient:
        """模拟最小 OpenAI client。"""

        def __init__(self) -> None:
            """挂载 responses 子对象。"""

            self.responses = _FakeResponses()

    monkeypatch.setattr(
        "study_content_opt.providers.llm_cache.build_openai_client",
        lambda settings, operation_name=None, route_override=None: _FakeOpenAIClient(),
    )

    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        cache_dir=tmp_path / ".cache-openai",
        openai_api_key="test-openai-key",
        _env_file=None,
    )

    result = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMStrategyFragmentResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: (
            _OpenAIStructuredModel()
        ),
        invoke_input="请输出结构化片段",
        operation_name="strategy_execution_text_overview",
        model_role="text",
        cache_input_payload={
            "prompt": "请输出结构化片段",
        },
    )

    assert result.fragments[0].content == "524 fallback 恢复的结果。"


def test_openai_streaming_structured_invoke_retries_incomplete_chunked_read(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """OpenAI 流式 structured 读 chunk 中途断开时，应按请求重试预算重新发起请求。"""

    class _FakeEvent:
        """模拟 OpenAI Responses API 流事件。"""

        def __init__(self, event_type: str, *, delta: str | None = None):
            """保存事件字段。"""

            self.type = event_type
            self.delta = delta

    class _BrokenStream:
        """模拟已经开始迭代后才发生 chunked 断流的响应。"""

        def __iter__(self):
            """在流式消费阶段抛出协议错误。"""

            yield _FakeEvent(
                "response.output_text.delta",
                delta='{"fragments":[',
            )
            raise httpx.RemoteProtocolError(
                "peer closed connection without sending complete message body "
                "(incomplete chunked read)"
            )

    class _FakeResponses:
        """模拟第一次流式读取失败、第二次成功的 OpenAI responses 接口。"""

        def __init__(self) -> None:
            """初始化请求次数。"""

            self.create_calls = 0

        def create(self, **kwargs):
            """按调用次数返回断流或成功流。"""

            self.create_calls += 1
            if self.create_calls == 1:
                return _BrokenStream()
            return [
                _FakeEvent(
                    "response.output_text.delta",
                    delta='{"fragments":[{"content":"重试后恢复。","content_type":"总结"}]}',
                ),
            ]

    class _FakeOpenAIClient:
        """模拟最小 OpenAI client。"""

        def __init__(self) -> None:
            """挂载可统计调用次数的 responses 对象。"""

            self.responses = _FakeResponses()

    fake_client = _FakeOpenAIClient()
    monkeypatch.setattr(
        "study_content_opt.providers.llm_cache.build_openai_client",
        lambda settings, operation_name=None, route_override=None: fake_client,
    )

    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        cache_dir=tmp_path / ".cache-openai",
        llm_openai_structured_output_strategy="streaming",
        llm_max_retries=1,
        openai_api_key="test-openai-key",
        _env_file=None,
    )

    result = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMStrategyFragmentResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: pytest.fail(
            "streaming 策略不应构造 LangChain 模型"
        ),
        invoke_input="请输出结构化片段",
        operation_name="strategy_execution_text_overview",
        model_role="text",
        cache_input_payload={"prompt": "请输出结构化片段"},
    )

    assert result.fragments[0].content == "重试后恢复。"
    assert fake_client.responses.create_calls == 2


def test_fallback_cache_hit_after_route_failure_writes_debug_trace(tmp_path: Path) -> None:
    """主路由失败后若 fallback 命中缓存，也应落盘前序失败 trace。"""

    class _PrimaryFailingVisionModel:
        """模拟主路由上游故障。"""

        def with_structured_output(self, schema):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, prompt):
            """抛出网关 5xx 错误。"""

            raise _build_openai_internal_server_error()

    class _FallbackShouldNotRunModel:
        """缓存命中时 fallback 不应真实调用。"""

        def with_structured_output(self, schema):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, prompt):
            """若被调用说明没有命中缓存。"""

            raise AssertionError("fallback 命中缓存时不应真实请求模型")

    class _CacheSeedVisionModel:
        """用于预置 fallback 缓存的成功模型桩。"""

        def with_structured_output(self, schema):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, prompt) -> LLMStrategyFragmentResponse:
            """返回固定结果用于写入缓存。"""

            return LLMStrategyFragmentResponse(
                fragments=[
                    {
                        "content_type": "讲解",
                        "content": "fallback 缓存中的视觉结果。",
                    }
                ]
            )

    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        cache_dir=tmp_path / ".cache",
        llm_operation_route_chains={
            "strategy_execution_vision_faq": [
                {"provider": "openai", "model": "gpt-5.4"},
                {
                    "provider": "openai",
                    "model": "gpt-5.4",
                    "credential_source": "fallback",
                },
            ]
        },
        _env_file=None,
    )

    invoke_input = [
        HumanMessage(
            content=[
                {"type": "text", "text": "请根据图片生成 FAQ。"},
                {
                    "type": "image_url",
                    "image_url": {"url": "data:image/png;base64,ZmFrZS1pbWFnZQ=="},
                },
            ]
        )
    ]
    cache_payload = {
        "prompt": "请根据图片生成 FAQ。",
        "slide_images": [b"same-image"],
    }
    seed_settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        cache_dir=tmp_path / ".cache",
        llm_operation_route_chains={
            "strategy_execution_vision_faq": [
                {
                    "provider": "openai",
                    "model": "gpt-5.4",
                    "credential_source": "fallback",
                }
            ]
        },
        llm_debug_recording_enabled=False,
        _env_file=None,
    )
    cached_result = invoke_structured_output_with_cache(
        settings=seed_settings,
        schema=LLMStrategyFragmentResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: (
            _CacheSeedVisionModel()
        ),
        invoke_input=invoke_input,
        operation_name="strategy_execution_vision_faq",
        model_role="vision",
        cache_input_payload=cache_payload,
    )
    assert cached_result.fragments[0].content

    def _factory(settings, operation_name=None, route_override=None):
        """按凭证身份返回主路由失败桩或 fallback 桩。"""

        if route_override is not None and route_override.credential_source == "fallback":
            return _FallbackShouldNotRunModel()
        return _PrimaryFailingVisionModel()

    result = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMStrategyFragmentResponse,
        model_factory=_factory,
        invoke_input=invoke_input,
        operation_name="strategy_execution_vision_faq",
        model_role="vision",
        cache_input_payload=cache_payload,
    )

    assert result.fragments[0].content == cached_result.fragments[0].content
    trace_files = _list_debug_trace_files(settings, "strategy_execution_vision_faq")
    assert len(trace_files) == 1
    trace_payload = _read_debug_trace(trace_files[0])
    assert trace_payload["final_outcome"]["status"] == "success"
    assert trace_payload["final_outcome"]["used_cache"] is True
    assert trace_payload["final_outcome"]["repair_strategy"] == "cache_after_route_failure"
    assert [item["status"] for item in trace_payload["events"]] == ["error"]


def test_streaming_fallback_and_google_raw_repair_write_debug_events(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """OpenAI 流式 fallback 与 Gemini 原始修复都应写入独立 trace 事件。"""

    class _OpenAIStructuredModel:
        """模拟先走原生 structured 再切到 streaming fallback。"""

        def with_structured_output(self, schema):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, prompt: str):
            """抛出会触发 streaming fallback 的解析异常。"""

            raise OutputParserException(
                "Structured Output response does not have a 'parsed' field nor a 'refusal' field."
            )

    class _FakeEvent:
        """模拟 OpenAI Responses API 流事件。"""

        def __init__(self, event_type: str, *, delta: str | None = None, text: str | None = None):
            """保存事件字段。"""

            self.type = event_type
            self.delta = delta
            self.text = text

    class _FakeResponses:
        """模拟 OpenAI SDK 的 responses.create 接口。"""

        def create(self, **kwargs):
            """返回最小流式事件序列。"""

            return [
                _FakeEvent(
                    "response.output_text.delta",
                    delta=(
                        '{"sections":[{"content":"streaming fallback 恢复的结果。'
                        '[cite:F0001]","content_type":"总结"}]}'
                    ),
                ),
            ]

    class _FakeOpenAIClient:
        """模拟最小 OpenAI client。"""

        def __init__(self) -> None:
            """挂载 responses 子对象。"""

            self.responses = _FakeResponses()

    monkeypatch.setattr(
        "study_content_opt.providers.llm_cache.build_openai_client",
        lambda settings, operation_name=None, route_override=None: _FakeOpenAIClient(),
    )

    openai_settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        cache_dir=tmp_path / ".cache-openai",
        openai_api_key="test-openai-key",
        _env_file=None,
    )

    openai_result = invoke_structured_output_with_cache(
        settings=openai_settings,
        schema=LLMComposedSectionResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: (
            _OpenAIStructuredModel()
        ),
        invoke_input="请输出结构化 section",
        operation_name="within_period_composition",
        model_role="text",
        cache_input_payload={
            "period_id": "period_001",
            "prompt": "请输出结构化 section",
        },
    )

    assert openai_result.sections[0].content == "streaming fallback 恢复的结果。[cite:F0001]"

    openai_trace_files = _list_debug_trace_files(openai_settings, "within_period_composition")
    assert len(openai_trace_files) == 1
    openai_trace_payload = _read_debug_trace(openai_trace_files[0])
    assert [item["stage"] for item in openai_trace_payload["events"]] == [
        "structured_invoke",
        "openai_streaming_fallback",
    ]
    assert openai_trace_payload["events"][1]["status"] == "recovered"
    assert "streaming fallback 恢复的结果" in (
        openai_trace_payload["events"][1]["raw_response_payload"]
    )

    class _FailingStructuredModel:
        """模拟 Gemini 结构化解析失败且异常未携带可恢复负载。"""

        def __init__(self) -> None:
            """记录 structured 调用次数。"""

            self.invoke_calls = 0

        def invoke(self, prompt: str):
            """抛出不含可恢复负载的解析异常。"""

            self.invoke_calls += 1
            raise OutputParserException("Invalid json output", llm_output=None)

    class _GoogleRawModel:
        """模拟 Gemini 原始模型实例。"""

        def __init__(self) -> None:
            """记录原始调用次数，并挂载结构化失败桩。"""

            self.raw_invoke_calls = 0
            self.structured_model = _FailingStructuredModel()

        def with_structured_output(self, schema):
            """返回结构化失败桩。"""

            return self.structured_model

        def invoke(self, prompt: str):
            """返回可被 provider 轻修复的 fenced JSON。"""

            self.raw_invoke_calls += 1
            return (
                "```json\n"
                '{\n  "content": "原始 invoke 修复出的 section。[cite:F0002]", '
                '"content_type": "讲解"\n}\n'
                "```"
            )

    raw_model = _GoogleRawModel()
    google_settings = AppSettings(
        llm_model="default-text-model",
        cache_dir=tmp_path / ".cache-google",
        llm_operation_overrides={
            "within_period_composition": {
                "provider": "google_genai",
                "model": "gemini-3.1-pro",
                "base_url": "https://gemini-proxy.example/v1beta",
            }
        },
        _env_file=None,
    )

    google_result = invoke_structured_output_with_cache(
        settings=google_settings,
        schema=LLMComposedSectionResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: raw_model,
        invoke_input="请输出结构化 section",
        operation_name="within_period_composition",
        model_role="text",
        cache_input_payload={
            "period_id": "period_001",
            "prompt": "请输出结构化 section",
        },
    )

    assert google_result.sections[0].content == "原始 invoke 修复出的 section。[cite:F0002]"

    google_trace_files = _list_debug_trace_files(google_settings, "within_period_composition")
    assert len(google_trace_files) == 1
    google_trace_payload = _read_debug_trace(google_trace_files[0])
    assert [item["stage"] for item in google_trace_payload["events"]] == [
        "structured_invoke",
        "google_raw_invoke_repair",
    ]
    assert google_trace_payload["events"][1]["status"] == "recovered"
    assert "原始 invoke 修复出的 section" in (
        google_trace_payload["events"][1]["raw_response_payload"]
    )


def test_text_llm_cache_hits_without_rebuilding_model(monkeypatch, tmp_path: Path) -> None:
    """相同文本输入的第二次调用应直接命中缓存。"""

    fake_model = _FakeTextModel()
    settings = AppSettings(
        llm_model="test-model",
        cache_dir=tmp_path / ".cache",
        _env_file=None,
    )
    period = _build_period()
    registry = build_default_strategy_registry(settings)
    fragments = [
        StrategyFragment(
            cite_id="F0001",
            strategy_name="statement",
            period_id=period.period_id,
            content_type="正文",
            source_tag="test",
            content="这是一个需要润色的片段。",
        )
    ]

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.composition.build_text_model",
        lambda settings: fake_model,
    )

    first_sections = compose_within_period_fragments_with_llm(
        period=period,
        fragments=fragments,
        registry=registry,
        settings=settings,
    )

    assert fake_model.invoke_calls == 1
    assert first_sections[0].content.startswith("缓存命中文本结果")
    assert first_sections[0].content_with_cite.endswith("[cite:F0001]")
    assert first_sections[0].source_fragment_ids == ["F0001"]
    assert first_sections[0].source_tags == ["test"]
    assert first_sections[0].source_strategies == ["statement"]
    assert len(first_sections[0].citation_spans) == 1

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.composition.build_text_model",
        lambda settings: pytest.fail("缓存命中时不应再次构建文本模型"),
    )

    second_sections = compose_within_period_fragments_with_llm(
        period=period,
        fragments=fragments,
        registry=registry,
        settings=settings,
    )

    assert second_sections[0].content == first_sections[0].content


def test_text_llm_cache_ignores_semantically_invalid_composition_cache(
    tmp_path: Path,
) -> None:
    """已有空 composition 缓存应被业务校验忽略并删除。"""

    class _EmptyThenValidTextModel:
        """先产出空响应，再产出有效 section 的文本模型桩。"""

        def __init__(self) -> None:
            """初始化调用计数。"""

            self.invoke_calls = 0

        def with_structured_output(self, schema):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, prompt: str) -> LLMComposedSectionResponse:
            """第一次返回空 sections，第二次返回可用 section。"""

            self.invoke_calls += 1
            if self.invoke_calls == 1:
                return LLMComposedSectionResponse(sections=[])
            return LLMComposedSectionResponse(
                sections=[
                    {
                        "content": "重新生成后的有效正文。[cite:F0001]",
                        "content_type": "正文",
                    }
                ]
            )

    model = _EmptyThenValidTextModel()
    settings = AppSettings(
        llm_model="test-model",
        cache_dir=tmp_path / ".cache",
        _env_file=None,
    )
    payload = {
        "period_id": "period_001",
        "prompt": "请输出结构化 section",
    }

    first_result = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMComposedSectionResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: model,
        invoke_input="请输出结构化 section",
        operation_name="within_period_composition",
        model_role="text",
        cache_input_payload=payload,
    )
    second_result = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMComposedSectionResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: model,
        invoke_input="请输出结构化 section",
        operation_name="within_period_composition",
        model_role="text",
        cache_input_payload=payload,
        response_validator=lambda result: (
            None
            if any(item.content.strip() for item in result.sections)
            else (_ for _ in ()).throw(ValueError("空 composition 响应"))
        ),
    )

    assert first_result.sections == []
    assert second_result.sections[0].content == "重新生成后的有效正文。[cite:F0001]"
    assert model.invoke_calls == 2


def test_resolve_model_route_prefers_explicit_operation_override() -> None:
    """显式 operation override 应优先决定 provider、model 和 base_url。"""

    settings = AppSettings(
        llm_model="default-text-model",
        vlm_model="default-vision-model",
        llm_operation_overrides={
            "within_period_composition": {
                "provider": "google_genai",
                "model": "gemini-3.1-pro",
                "base_url": "https://gemini-proxy.example/v1beta",
            }
        },
        _env_file=None,
    )
    route = resolve_model_route(
        settings,
        model_role="text",
        operation_name="within_period_composition",
    )

    assert route.provider == "google_genai"
    assert route.model == "gemini-3.1-pro"
    assert route.base_url == "https://gemini-proxy.example/v1beta"
    assert (
        resolve_model_name(
            settings,
            model_role="text",
            operation_name="within_period_composition",
        )
        == "gemini-3.1-pro"
    )


def test_resolve_model_routes_prefers_explicit_route_chain() -> None:
    """显式 route chain 应按声明顺序返回主路由和 fallback 路由。"""

    settings = AppSettings(
        llm_model="default-text-model",
        llm_operation_route_chains={
            "within_period_composition": [
                {
                    "provider": "google_genai",
                    "model": "gemini-3.1-pro",
                },
                {
                    "provider": "openai",
                    "model": "gpt-5.4",
                    "base_url": "https://openai-proxy.example/v1",
                },
            ]
        },
        google_base_url="https://gemini-proxy.example/v1beta",
        _env_file=None,
    )

    routes = resolve_model_routes(
        settings,
        model_role="text",
        operation_name="within_period_composition",
    )

    assert [item.provider for item in routes] == ["google_genai", "openai"]
    assert [item.model for item in routes] == ["gemini-3.1-pro", "gpt-5.4"]
    assert routes[0].base_url == "https://gemini-proxy.example/v1beta"
    assert routes[1].base_url == "https://openai-proxy.example/v1"
    assert (
        resolve_model_route(
            settings,
            model_role="text",
            operation_name="within_period_composition",
        )
        == routes[0]
    )


def test_legacy_gemini_model_override_infers_google_provider() -> None:
    """旧版仅覆写模型名的配置在 Gemini 模型上应自动切原生 provider。"""

    settings = AppSettings(
        llm_provider="openai",
        llm_model="default-text-model",
        vlm_model="default-vision-model",
        llm_operation_overrides={},
        google_base_url="",
        openai_base_url="https://shared-proxy.example/v1",
        llm_operation_model_overrides={
            "within_period_composition": "gemini-3.1-pro",
        },
        _env_file=None,
    )
    route = resolve_model_route(
        settings,
        model_role="text",
        operation_name="within_period_composition",
    )

    assert route.provider == "google_genai"
    assert route.model == "gemini-3.1-pro"
    assert route.base_url == "https://shared-proxy.example/v1"
    assert (
        resolve_model_name(
            settings,
            model_role="vision",
            operation_name="other_operation",
        )
        == "default-vision-model"
    )


def test_build_text_model_uses_google_genai_for_explicit_provider_override() -> None:
    """显式指定 google_genai provider 时应构造 Gemini 原生客户端。"""

    from langchain_google_genai import ChatGoogleGenerativeAI

    settings = AppSettings(
        llm_provider="openai",
        llm_model="default-text-model",
        google_api_key="test-google-api-key",
        llm_operation_overrides={
            "within_period_composition": {
                "provider": "google_genai",
                "model": "gemini-3.1-pro",
                "base_url": "https://gemini-proxy.example/v1beta",
            }
        },
        _env_file=None,
    )

    model = build_text_model(
        settings,
        operation_name="within_period_composition",
    )

    assert isinstance(model, ChatGoogleGenerativeAI)
    assert model.model == "gemini-3.1-pro"
    assert model.base_url == "https://gemini-proxy.example/v1beta"


def test_build_text_model_prefers_responses_api_by_default(monkeypatch) -> None:
    """OpenAI provider 默认应显式优先走 Responses API。"""

    captured_kwargs: dict[str, object] = {}

    class _CapturedChatOpenAI:
        """记录 OpenAI 客户端初始化参数的测试桩。"""

        def __init__(self, **kwargs) -> None:
            """保存传入参数，便于断言模型工厂行为。"""

            captured_kwargs.update(kwargs)

    monkeypatch.setattr(
        "study_content_opt.providers.llm.ChatOpenAI",
        _CapturedChatOpenAI,
    )
    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        openai_api_key="test-openai-api-key",
        _env_file=None,
    )

    model = build_text_model(settings)

    assert isinstance(model, _CapturedChatOpenAI)
    assert captured_kwargs["use_responses_api"] is True
    assert captured_kwargs["output_version"] == "responses/v1"
    assert captured_kwargs["use_previous_response_id"] is False
    assert captured_kwargs["default_headers"]["User-Agent"] == OPENAI_COMPATIBLE_USER_AGENT


def test_build_text_model_allows_disabling_responses_api(monkeypatch) -> None:
    """当代理不兼容时应允许通过配置关闭 Responses API。"""

    captured_kwargs: dict[str, object] = {}

    class _CapturedChatOpenAI:
        """记录 OpenAI 客户端初始化参数的测试桩。"""

        def __init__(self, **kwargs) -> None:
            """保存传入参数，便于断言模型工厂行为。"""

            captured_kwargs.update(kwargs)

    monkeypatch.setattr(
        "study_content_opt.providers.llm.ChatOpenAI",
        _CapturedChatOpenAI,
    )
    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        openai_api_key="test-openai-api-key",
        llm_openai_use_responses_api=False,
        llm_openai_output_version=None,
        _env_file=None,
    )

    model = build_text_model(settings)

    assert isinstance(model, _CapturedChatOpenAI)
    assert captured_kwargs["use_responses_api"] is False
    assert "output_version" not in captured_kwargs
    assert captured_kwargs["use_previous_response_id"] is False


def test_resolve_model_routes_assigns_fallback_credentials_and_base_url(monkeypatch) -> None:
    """fallback 路由应解析出独立凭证身份，并使用 fallback URL / key 构造客户端。"""

    captured_chat_kwargs: dict[str, object] = {}
    captured_client_kwargs: dict[str, object] = {}

    class _CapturedChatOpenAI:
        """记录 ChatOpenAI 初始化参数。"""

        def __init__(self, **kwargs) -> None:
            """保存参数供断言使用。"""

            captured_chat_kwargs.update(kwargs)

    class _CapturedOpenAI:
        """记录 OpenAI SDK 初始化参数。"""

        def __init__(self, **kwargs) -> None:
            """保存参数供断言使用。"""

            captured_client_kwargs.update(kwargs)

    monkeypatch.setattr("study_content_opt.providers.llm.ChatOpenAI", _CapturedChatOpenAI)
    monkeypatch.setattr("study_content_opt.providers.llm.OpenAI", _CapturedOpenAI)

    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        openai_api_key="primary-key",
        openai_base_url="https://primary-gateway.example/v1",
        openai_fallback_api_key="fallback-key",
        openai_fallback_base_url="https://fallback-gateway.example/v1",
        llm_operation_route_chains={
            "strategy_execution_vision_faq": [
                {
                    "provider": "openai",
                    "model": "gpt-5.4",
                },
                {
                    "provider": "openai",
                    "model": "gpt-5.4",
                    "credential_source": "fallback",
                },
            ]
        },
        _env_file=None,
    )

    routes = resolve_model_routes(
        settings,
        model_role="vision",
        operation_name="strategy_execution_vision_faq",
    )

    assert routes[0].credential_source == "primary"
    assert routes[0].base_url == "https://primary-gateway.example/v1"
    assert routes[1].credential_source == "fallback"
    assert routes[1].base_url == "https://fallback-gateway.example/v1"

    model = build_text_model(
        settings,
        operation_name="strategy_execution_vision_faq",
        route_override=routes[1],
    )
    client = build_openai_client(
        settings,
        operation_name="strategy_execution_vision_faq",
        route_override=routes[1],
    )

    assert isinstance(model, _CapturedChatOpenAI)
    assert isinstance(client, _CapturedOpenAI)
    assert captured_chat_kwargs["api_key"] == "fallback-key"
    assert captured_chat_kwargs["base_url"] == "https://fallback-gateway.example/v1"
    assert captured_chat_kwargs["default_headers"]["User-Agent"] == OPENAI_COMPATIBLE_USER_AGENT
    assert captured_client_kwargs["api_key"] == "fallback-key"
    assert captured_client_kwargs["base_url"] == "https://fallback-gateway.example/v1"
    assert captured_client_kwargs["default_headers"]["User-Agent"] == OPENAI_COMPATIBLE_USER_AGENT


def test_resolve_model_route_supports_viewer_text_polishing_dedicated_credentials(
    monkeypatch,
) -> None:
    """viewer 文本润色应可绑定独立凭证池，而不是复用 fallback。"""

    captured_chat_kwargs: dict[str, object] = {}

    class _CapturedChatOpenAI:
        """记录 ChatOpenAI 初始化参数。"""

        def __init__(self, **kwargs) -> None:
            """保存参数供断言使用。"""

            captured_chat_kwargs.update(kwargs)

    monkeypatch.setattr("study_content_opt.providers.llm.ChatOpenAI", _CapturedChatOpenAI)

    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        openai_api_key="primary-key",
        openai_base_url="https://primary-gateway.example/v1",
        openai_fallback_api_key="fallback-key",
        openai_fallback_base_url="https://fallback-gateway.example/v1",
        viewer_text_polishing_api_key="viewer-polish-key",
        viewer_text_polishing_base_url="https://deepseek.example/v1",
        llm_operation_overrides={
            "viewer_text_polishing": {
                "provider": "openai",
                "model": "deepseek-v4-pro",
                "credential_source": "viewer_text_polishing",
                "use_responses_api": False,
            }
        },
        _env_file=None,
    )

    route = resolve_model_route(
        settings,
        model_role="text",
        operation_name="viewer_text_polishing",
    )

    assert route.credential_source == "viewer_text_polishing"
    assert route.base_url == "https://deepseek.example/v1"
    assert route.use_responses_api is False

    model = build_text_model(
        settings,
        operation_name="viewer_text_polishing",
        route_override=route,
    )

    assert isinstance(model, _CapturedChatOpenAI)
    assert captured_chat_kwargs["api_key"] == "viewer-polish-key"
    assert captured_chat_kwargs["base_url"] == "https://deepseek.example/v1"
    assert captured_chat_kwargs["use_responses_api"] is False
    assert "output_version" not in captured_chat_kwargs


def test_resolve_model_route_disables_responses_api_for_deepseek_route_by_default(
    monkeypatch,
) -> None:
    """DeepSeek OpenAI-compatible 路由默认不应继承 Responses API。"""

    captured_chat_kwargs: dict[str, object] = {}

    class _CapturedChatOpenAI:
        """记录 ChatOpenAI 初始化参数。"""

        def __init__(self, **kwargs) -> None:
            """保存参数供断言使用。"""

            captured_chat_kwargs.update(kwargs)

    monkeypatch.setattr("study_content_opt.providers.llm.ChatOpenAI", _CapturedChatOpenAI)

    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        openai_api_key="primary-key",
        openai_base_url="https://primary-gateway.example/v1",
        llm_operation_route_chains={
            "strategy_execution_text_overview": [
                {
                    "provider": "openai",
                    "model": "deepseek-v4-pro",
                }
            ]
        },
        _env_file=None,
    )

    route = resolve_model_route(
        settings,
        model_role="text",
        operation_name="strategy_execution_text_overview",
    )

    assert route.model == "deepseek-v4-pro"
    assert route.use_responses_api is False

    model = build_text_model(
        settings,
        operation_name="strategy_execution_text_overview",
        route_override=route,
    )

    assert isinstance(model, _CapturedChatOpenAI)
    assert captured_chat_kwargs["use_responses_api"] is False
    assert "output_version" not in captured_chat_kwargs


def test_resolve_model_route_maps_gpt54_high_alias_to_base_model_with_reasoning(
    monkeypatch,
) -> None:
    """`gpt-5.4-high` 应回退为基础模型名，并注入对应 reasoning 配置。"""

    captured_chat_kwargs: dict[str, object] = {}

    class _CapturedChatOpenAI:
        """记录 ChatOpenAI 初始化参数。"""

        def __init__(self, **kwargs) -> None:
            """保存参数供断言使用。"""

            captured_chat_kwargs.update(kwargs)

    monkeypatch.setattr("study_content_opt.providers.llm.ChatOpenAI", _CapturedChatOpenAI)

    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4-high",
        openai_api_key="primary-key",
        openai_base_url="https://primary-gateway.example/v1",
        _env_file=None,
    )

    route = resolve_model_route(
        settings,
        model_role="text",
    )

    assert route.model == "gpt-5.4"
    assert route.reasoning == {"effort": "high"}

    model = build_text_model(
        settings,
        route_override=route,
    )

    assert isinstance(model, _CapturedChatOpenAI)
    assert captured_chat_kwargs["model"] == "gpt-5.4"
    assert captured_chat_kwargs["reasoning"] == {"effort": "high"}


def test_openai_streaming_fallback_carries_reasoning_payload_for_alias(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """OpenAI streaming fallback 也应携带 alias 展开的 reasoning 请求参数。"""

    invoke_stream = invoke_structured_output_with_cache.__globals__[
        "_invoke_openai_structured_output_via_stream"
    ]
    captured_create_kwargs: dict[str, object] = {}

    class _FakeEvent:
        """模拟 OpenAI Responses API 流事件。"""

        def __init__(self, event_type: str, *, delta: str | None = None) -> None:
            """保存事件字段。"""

            self.type = event_type
            self.delta = delta

    class _FakeResponses:
        """模拟 OpenAI SDK 的 responses.create 接口。"""

        def create(self, **kwargs):
            """记录请求参数并返回最小流式事件序列。"""

            captured_create_kwargs.update(kwargs)
            return [
                _FakeEvent(
                    "response.output_text.delta",
                    delta=(
                        '{"fragments":[{"content":"alias fallback 结果。",'
                        '"content_type":"总结"}]}'
                    ),
                ),
            ]

    class _FakeOpenAIClient:
        """模拟最小 OpenAI client。"""

        def __init__(self) -> None:
            """挂载 responses 子对象。"""

            self.responses = _FakeResponses()

    monkeypatch.setattr(
        "study_content_opt.providers.llm_cache.build_openai_client",
        lambda settings, operation_name=None, route_override=None: _FakeOpenAIClient(),
    )

    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4-high",
        cache_dir=tmp_path / ".cache-openai",
        openai_api_key="test-openai-key",
        _env_file=None,
    )
    route = resolve_model_route(
        settings,
        model_role="text",
    )

    result, raw_text = invoke_stream(
        settings=settings,
        schema=LLMStrategyFragmentResponse,
        invoke_input="请输出结构化片段",
        operation_name="strategy_execution_text_overview",
        route=route,
    )

    assert result.fragments[0].content == "alias fallback 结果。"
    assert raw_text == '{"fragments":[{"content":"alias fallback 结果。","content_type":"总结"}]}'
    assert captured_create_kwargs["model"] == "gpt-5.4"
    assert captured_create_kwargs["reasoning"] == {"effort": "high"}
    assert "tool_choice" not in captured_create_kwargs
    assert "truncation" not in captured_create_kwargs


def test_deepseek_structured_output_uses_function_calling_method(tmp_path: Path) -> None:
    """DeepSeek 结构化调用应显式走 function calling，而不是默认 json_schema。"""

    captured_kwargs: dict[str, object] = {}

    class _StructuredInvoker:
        """模拟 LangChain 结构化包装后的可调用对象。"""

        def invoke(self, prompt: str) -> LLMStrategyFragmentResponse:
            """返回最小合法结构化结果。"""

            return LLMStrategyFragmentResponse(
                fragments=[
                    {
                        "content": "DeepSeek function calling 返回的结果。",
                        "content_type": "总结",
                    }
                ]
            )

    class _DeepSeekModel:
        """记录 `with_structured_output()` 入参，验证兼容策略是否生效。"""

        def with_structured_output(self, schema, **kwargs):
            """保存 structured output 参数，并返回可调用桩。"""

            captured_kwargs.update(kwargs)
            return _StructuredInvoker()

    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        cache_dir=tmp_path / ".cache",
        llm_operation_route_chains={
            "strategy_execution_text_overview": [
                {
                    "provider": "openai",
                    "model": "deepseek-v4-pro",
                    "use_responses_api": False,
                }
            ]
        },
        _env_file=None,
    )

    result = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMStrategyFragmentResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: _DeepSeekModel(),
        invoke_input="请输出结构化片段",
        operation_name="strategy_execution_text_overview",
        model_role="text",
        cache_input_payload={"prompt": "请输出结构化片段"},
    )

    assert result.fragments[0].content == "DeepSeek function calling 返回的结果。"
    assert captured_kwargs["method"] == "function_calling"


def test_request_bucket_identity_ignores_model_and_provider(tmp_path: Path) -> None:
    """request bucket identity 不应包含 provider 和 model 路由信息。"""

    build_identity = invoke_structured_output_with_cache.__globals__["_build_cache_identity"]
    build_key = invoke_structured_output_with_cache.__globals__["_build_cache_key"]
    normalize = invoke_structured_output_with_cache.__globals__["_normalize_cache_value"]
    cache_payload = {
        "period_id": "period_001",
        "prompt": "请输出结构化 section",
    }
    openai_settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        cache_dir=tmp_path / ".cache",
        openai_base_url="https://openai-proxy.example/v1",
        _env_file=None,
    )
    google_settings = AppSettings(
        llm_provider="google_genai",
        llm_model="gemini-3.1-pro",
        cache_dir=tmp_path / ".cache",
        google_base_url="https://gemini-proxy.example/v1beta",
        _env_file=None,
    )
    normalized_request = normalize(cache_payload, openai_settings)

    openai_key = build_key(
        build_identity(
            settings=openai_settings,
            schema=LLMComposedSectionResponse,
            operation_name="within_period_composition",
            model_role="text",
            normalized_request=normalized_request,
        )
    )
    google_key = build_key(
        build_identity(
            settings=google_settings,
            schema=LLMComposedSectionResponse,
            operation_name="within_period_composition",
            model_role="text",
            normalized_request=normalized_request,
        )
    )
    different_schema_key = build_key(
        build_identity(
            settings=openai_settings,
            schema=LLMStrategyFragmentResponse,
            operation_name="within_period_composition",
            model_role="text",
            normalized_request=normalized_request,
        )
    )

    assert openai_key == google_key
    assert openai_key != different_schema_key


def test_request_bucket_keeps_distinct_model_candidates_by_default(tmp_path: Path) -> None:
    """未配置兼容策略时，同一 bucket 内不同模型候选不应互相复用。"""

    first_model = _TextModelWithContent("gpt-5.4 生成的正文。[cite:F0001]")
    second_model = _TextModelWithContent("gpt-5.5 生成的正文。[cite:F0001]")
    cache_payload = {
        "period_id": "period_001",
        "prompt": "请输出结构化 section",
    }
    first_settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        cache_dir=tmp_path / ".cache",
        openai_base_url="https://openai-proxy.example/v1",
        _env_file=None,
    )
    second_settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.5",
        cache_dir=tmp_path / ".cache",
        openai_base_url="https://openai-proxy.example/v1",
        _env_file=None,
    )

    first_result = invoke_structured_output_with_cache(
        settings=first_settings,
        schema=LLMComposedSectionResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: first_model,
        invoke_input="请输出结构化 section",
        operation_name="within_period_composition",
        model_role="text",
        cache_input_payload=cache_payload,
    )
    second_result = invoke_structured_output_with_cache(
        settings=second_settings,
        schema=LLMComposedSectionResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: second_model,
        invoke_input="请输出结构化 section",
        operation_name="within_period_composition",
        model_role="text",
        cache_input_payload=cache_payload,
    )

    assert first_result.sections[0].content == "gpt-5.4 生成的正文。[cite:F0001]"
    assert second_result.sections[0].content == "gpt-5.5 生成的正文。[cite:F0001]"
    assert first_model.invoke_calls == 1
    assert second_model.invoke_calls == 1

    bucket_files = sorted(
        (
            tmp_path
            / ".cache"
            / first_settings.llm_cache_subdir
            / "within_period_composition"
        ).rglob("*.json")
    )
    assert len(bucket_files) == 1
    bucket_payload = json.loads(bucket_files[0].read_text(encoding="utf-8"))
    assert [entry["model"] for entry in bucket_payload["entries"]] == [
        "gpt-5.4",
        "gpt-5.5",
    ]


def test_request_bucket_keeps_distinct_reasoning_candidates_by_default(tmp_path: Path) -> None:
    """同一基础模型的不同 reasoning 档位默认不应互相复用。"""

    first_model = _TextModelWithContent("gpt-5.4 默认档正文。[cite:F0001]")
    second_model = _TextModelWithContent("gpt-5.4 high 档正文。[cite:F0001]")
    cache_payload = {
        "period_id": "period_001",
        "prompt": "请输出结构化 section",
    }
    first_settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        cache_dir=tmp_path / ".cache",
        openai_base_url="https://openai-proxy.example/v1",
        _env_file=None,
    )
    second_settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4-high",
        cache_dir=tmp_path / ".cache",
        openai_base_url="https://openai-proxy.example/v1",
        _env_file=None,
    )

    first_result = invoke_structured_output_with_cache(
        settings=first_settings,
        schema=LLMComposedSectionResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: first_model,
        invoke_input="请输出结构化 section",
        operation_name="within_period_composition",
        model_role="text",
        cache_input_payload=cache_payload,
    )
    second_result = invoke_structured_output_with_cache(
        settings=second_settings,
        schema=LLMComposedSectionResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: second_model,
        invoke_input="请输出结构化 section",
        operation_name="within_period_composition",
        model_role="text",
        cache_input_payload=cache_payload,
    )

    assert first_result.sections[0].content == "gpt-5.4 默认档正文。[cite:F0001]"
    assert second_result.sections[0].content == "gpt-5.4 high 档正文。[cite:F0001]"
    assert first_model.invoke_calls == 1
    assert second_model.invoke_calls == 1

    bucket_files = sorted(
        (
            tmp_path
            / ".cache"
            / first_settings.llm_cache_subdir
            / "within_period_composition"
        ).rglob("*.json")
    )
    assert len(bucket_files) == 1
    bucket_payload = json.loads(bucket_files[0].read_text(encoding="utf-8"))
    assert [entry["model"] for entry in bucket_payload["entries"]] == [
        "gpt-5.4",
        "gpt-5.4",
    ]
    assert [entry.get("reasoning") for entry in bucket_payload["entries"]] == [
        None,
        {"effort": "high"},
    ]


def test_env_equivalent_model_reuses_allowed_operation_candidate(tmp_path: Path) -> None:
    """env 显式允许时，相同 operation 可跨等价模型复用候选。"""

    first_model = _TextModelWithContent("gpt-5.4 可复用正文。[cite:F0001]")
    second_model = _TextModelWithContent("gpt-5.5 不应被调用。[cite:F0001]")
    cache_payload = {
        "period_id": "period_001",
        "prompt": "请输出结构化 section",
    }
    first_settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        cache_dir=tmp_path / ".cache",
        openai_base_url="https://openai-proxy.example/v1",
        llm_cache_model_equivalence_groups={
            "openai_gpt5_mainline": ["gpt-5.4", "gpt-5.5"]
        },
        llm_cache_compatible_match_operations={
            "within_period_composition": ["openai_gpt5_mainline"]
        },
        _env_file=None,
    )
    second_settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.5",
        cache_dir=tmp_path / ".cache",
        openai_base_url="https://openai-proxy.example/v1",
        llm_cache_model_equivalence_groups={
            "openai_gpt5_mainline": ["gpt-5.4", "gpt-5.5"]
        },
        llm_cache_compatible_match_operations={
            "within_period_composition": ["openai_gpt5_mainline"]
        },
        _env_file=None,
    )

    first_result = invoke_structured_output_with_cache(
        settings=first_settings,
        schema=LLMComposedSectionResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: first_model,
        invoke_input="请输出结构化 section",
        operation_name="within_period_composition",
        model_role="text",
        cache_input_payload=cache_payload,
    )
    second_result = invoke_structured_output_with_cache(
        settings=second_settings,
        schema=LLMComposedSectionResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: second_model,
        invoke_input="请输出结构化 section",
        operation_name="within_period_composition",
        model_role="text",
        cache_input_payload=cache_payload,
    )

    assert first_result.sections[0].content == "gpt-5.4 可复用正文。[cite:F0001]"
    assert second_result.sections[0].content == first_result.sections[0].content
    assert first_model.invoke_calls == 1
    assert second_model.invoke_calls == 0


def test_equivalent_model_requires_operation_allow_list(tmp_path: Path) -> None:
    """模型属于等价组但 operation 未允许时，仍应执行真实调用。"""

    first_model = _TextModelWithContent("gpt-5.4 候选正文。[cite:F0001]")
    second_model = _TextModelWithContent("gpt-5.5 新生成正文。[cite:F0001]")
    cache_payload = {
        "period_id": "period_001",
        "prompt": "请输出结构化 section",
    }
    common_settings = {
        "llm_provider": "openai",
        "cache_dir": tmp_path / ".cache",
        "openai_base_url": "https://openai-proxy.example/v1",
        "llm_cache_model_equivalence_groups": {
            "openai_gpt5_mainline": ["gpt-5.4", "gpt-5.5"]
        },
        "llm_cache_compatible_match_operations": {
            "other_operation": ["openai_gpt5_mainline"]
        },
        "_env_file": None,
    }
    first_settings = AppSettings(llm_model="gpt-5.4", **common_settings)
    second_settings = AppSettings(llm_model="gpt-5.5", **common_settings)

    invoke_structured_output_with_cache(
        settings=first_settings,
        schema=LLMComposedSectionResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: first_model,
        invoke_input="请输出结构化 section",
        operation_name="within_period_composition",
        model_role="text",
        cache_input_payload=cache_payload,
    )
    result = invoke_structured_output_with_cache(
        settings=second_settings,
        schema=LLMComposedSectionResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: second_model,
        invoke_input="请输出结构化 section",
        operation_name="within_period_composition",
        model_role="text",
        cache_input_payload=cache_payload,
    )

    assert result.sections[0].content == "gpt-5.5 新生成正文。[cite:F0001]"
    assert first_model.invoke_calls == 1
    assert second_model.invoke_calls == 1


def test_cache_entry_persists_source_facts_not_compatibility_policy(tmp_path: Path) -> None:
    """缓存条目应只保存来源事实，不保存运行时兼容策略。"""

    model = _TextModelWithContent("缓存条目元数据正文。[cite:F0001]")
    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        cache_dir=tmp_path / ".cache",
        openai_base_url="https://openai-proxy.example/v1",
        llm_cache_model_equivalence_groups={
            "openai_gpt5_mainline": ["gpt-5.4", "gpt-5.5"]
        },
        llm_cache_compatible_match_operations={
            "within_period_composition": ["openai_gpt5_mainline"]
        },
        _env_file=None,
    )

    invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMComposedSectionResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: model,
        invoke_input="请输出结构化 section",
        operation_name="within_period_composition",
        model_role="text",
        cache_input_payload={
            "period_id": "period_001",
            "prompt": "请输出结构化 section",
        },
    )

    bucket_files = sorted(
        (
            tmp_path
            / ".cache"
            / settings.llm_cache_subdir
            / "within_period_composition"
        ).rglob("*.json")
    )
    assert len(bucket_files) == 1
    bucket_payload = json.loads(bucket_files[0].read_text(encoding="utf-8"))
    entry = bucket_payload["entries"][0]

    assert entry["provider"] == "openai"
    assert entry["model"] == "gpt-5.4"
    assert entry["model_role"] == "text"
    assert entry["credential_source"] == "primary"
    assert entry["base_url"] == "https://openai-proxy.example/v1"
    assert entry["response"]["sections"][0]["content"] == "缓存条目元数据正文。[cite:F0001]"
    assert "llm_cache_model_equivalence_groups" not in json.dumps(
        bucket_payload,
        ensure_ascii=False,
    )
    assert "llm_cache_compatible_match_operations" not in json.dumps(
        bucket_payload,
        ensure_ascii=False,
    )


def test_legacy_full_identity_cache_is_ignored_after_bucket_change(tmp_path: Path) -> None:
    """旧完整身份 key 缓存存在时，新 bucket 逻辑也应自然 miss。"""

    model = _TextModelWithContent("新 bucket 生成正文。[cite:F0001]")
    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        cache_dir=tmp_path / ".cache",
        openai_base_url="https://openai-proxy.example/v1",
        _env_file=None,
    )
    cache_payload = {
        "period_id": "period_001",
        "prompt": "请输出结构化 section",
    }
    normalized_request = invoke_structured_output_with_cache.__globals__[
        "_normalize_cache_value"
    ](cache_payload, settings)
    schema_hash = invoke_structured_output_with_cache.__globals__["_build_schema_hash"](
        LLMComposedSectionResponse
    )
    legacy_identity = {
        "cache_version": settings.llm_cache_version,
        "operation_name": "within_period_composition",
        "provider": "openai",
        "credential_source": "primary",
        "model_role": "text",
        "model": "gpt-5.4",
        "schema_name": "LLMComposedSectionResponse",
        "schema_hash": schema_hash,
        "request": normalized_request,
        "base_url": "https://openai-proxy.example/v1",
        "temperature": 0,
    }
    legacy_key = hashlib.sha1(
        json.dumps(
            legacy_identity,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    legacy_path = (
        settings.cache_dir
        / settings.llm_cache_subdir
        / "within_period_composition"
        / legacy_key[:2]
        / f"{legacy_key}.json"
    )
    legacy_path.parent.mkdir(parents=True, exist_ok=True)
    legacy_path.write_text(
        json.dumps(
            {
                "cache_key": legacy_key,
                "cache_version": settings.llm_cache_version,
                "operation_name": "within_period_composition",
                "model_role": "text",
                "provider": "openai",
                "model": "gpt-5.4",
                "schema_name": "LLMComposedSectionResponse",
                "schema_hash": schema_hash,
                "request": normalized_request,
                "response": {
                    "sections": [
                        {
                            "content": "旧缓存正文。[cite:F0001]",
                            "content_type": "正文",
                        }
                    ]
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    result = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMComposedSectionResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: model,
        invoke_input="请输出结构化 section",
        operation_name="within_period_composition",
        model_role="text",
        cache_input_payload=cache_payload,
    )

    assert result.sections[0].content == "新 bucket 生成正文。[cite:F0001]"
    assert model.invoke_calls == 1
    assert "旧缓存正文" in legacy_path.read_text(encoding="utf-8")


def test_operation_model_override_changes_cache_key(monkeypatch, tmp_path: Path) -> None:
    """不同操作模型覆盖应生成不同候选，避免默认复用其他模型结果。"""

    first_model = _FakeTextModel()
    second_model = _FakeTextModel()
    period = _build_period()
    fragments = [
        StrategyFragment(
            cite_id="F0001",
            strategy_name="statement",
            period_id=period.period_id,
            content_type="正文",
            source_tag="test",
            content="这是一个需要润色的片段。",
        )
    ]

    first_settings = AppSettings(
        llm_model="default-model",
        cache_dir=tmp_path / ".cache",
        llm_operation_overrides={},
        llm_operation_model_overrides={
            "within_period_composition": "composition-model-v1",
        },
        _env_file=None,
    )
    registry = build_default_strategy_registry(first_settings)

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.composition.build_text_model",
        lambda settings, operation_name=None: first_model,
    )
    compose_within_period_fragments_with_llm(
        period=period,
        fragments=fragments,
        registry=registry,
        settings=first_settings,
    )
    assert first_model.invoke_calls == 1

    second_settings = AppSettings(
        llm_model="default-model",
        cache_dir=tmp_path / ".cache",
        llm_operation_overrides={},
        llm_operation_model_overrides={
            "within_period_composition": "composition-model-v2",
        },
        _env_file=None,
    )
    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.composition.build_text_model",
        lambda settings, operation_name=None: second_model,
    )
    compose_within_period_fragments_with_llm(
        period=period,
        fragments=fragments,
        registry=build_default_strategy_registry(second_settings),
        settings=second_settings,
    )
    assert second_model.invoke_calls == 1


def test_route_credential_source_is_candidate_metadata(monkeypatch, tmp_path: Path) -> None:
    """credential_source 应作为候选元数据保存，而不再拆分 request bucket。"""

    primary_model = _FakeVisionModel()
    fallback_model = _FakeVisionModel()
    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        cache_dir=tmp_path / ".cache",
        openai_api_key="primary-key",
        openai_base_url="https://primary-gateway.example/v1",
        openai_fallback_api_key="fallback-key",
        openai_fallback_base_url="https://fallback-gateway.example/v1",
        llm_operation_route_chains={
            "strategy_execution_vision_faq": [
                {
                    "provider": "openai",
                    "model": "gpt-5.4",
                },
                {
                    "provider": "openai",
                    "model": "gpt-5.4",
                    "credential_source": "fallback",
                },
            ]
        },
        _env_file=None,
    )
    routes = resolve_model_routes(
        settings,
        model_role="vision",
        operation_name="strategy_execution_vision_faq",
    )

    def _factory(settings, operation_name=None, route_override=None):
        """按凭证身份返回不同模型桩。"""

        if route_override is not None and route_override.credential_source == "fallback":
            return fallback_model
        return primary_model

    invoke_input = [
        HumanMessage(
            content=[
                {"type": "text", "text": "请根据图片生成 FAQ。"},
                {
                    "type": "image_url",
                    "image_url": {"url": "data:image/png;base64,ZmFrZS1pbWFnZQ=="},
                },
            ]
        )
    ]
    cache_payload = {
        "strategy_name": "faq",
        "period_id": "period_001",
        "prompt": "请根据图片生成 FAQ。",
        "slide_images": [b"same-image"],
    }

    primary_result = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMStrategyFragmentResponse,
        model_factory=_factory,
        invoke_input=invoke_input,
        operation_name="strategy_execution_vision_faq",
        model_role="vision",
        cache_input_payload=cache_payload,
    )
    fallback_result = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMStrategyFragmentResponse,
        model_factory=_factory,
        invoke_input=invoke_input,
        operation_name="strategy_execution_vision_faq",
        model_role="vision",
        cache_input_payload=cache_payload,
    )

    assert primary_result.fragments[0].content == "缓存命中的多模态策略结果。"
    assert fallback_result.fragments[0].content == "缓存命中的多模态策略结果。"
    assert primary_model.invoke_calls == 1
    assert fallback_model.invoke_calls == 0

    primary_routes = routes[0]
    fallback_route = routes[1]
    primary_cache_key = invoke_structured_output_with_cache.__globals__["_build_cache_key"](
        invoke_structured_output_with_cache.__globals__["_build_cache_identity"](
            settings=settings,
            schema=LLMStrategyFragmentResponse,
            operation_name="strategy_execution_vision_faq",
            model_role="vision",
            normalized_request=invoke_structured_output_with_cache.__globals__["_normalize_cache_value"](
                cache_payload,
                settings,
            ),
            route=primary_routes,
        )
    )
    fallback_cache_key = invoke_structured_output_with_cache.__globals__["_build_cache_key"](
        invoke_structured_output_with_cache.__globals__["_build_cache_identity"](
            settings=settings,
            schema=LLMStrategyFragmentResponse,
            operation_name="strategy_execution_vision_faq",
            model_role="vision",
            normalized_request=invoke_structured_output_with_cache.__globals__["_normalize_cache_value"](
                cache_payload,
                settings,
            ),
            route=fallback_route,
        )
    )

    assert primary_cache_key == fallback_cache_key

    bucket_path = (
        settings.cache_dir
        / settings.llm_cache_subdir
        / "strategy_execution_vision_faq"
        / primary_cache_key[:2]
        / f"{primary_cache_key}.json"
    )
    bucket_payload = json.loads(bucket_path.read_text(encoding="utf-8"))
    assert bucket_payload["entries"][0]["credential_source"] == "primary"
    assert bucket_payload["entries"][0]["base_url"] == "https://primary-gateway.example/v1"


def test_structured_output_invocation_uses_fallback_route_after_primary_failure(
    tmp_path: Path,
) -> None:
    """主路由结构化输出失败后，应自动切到后备路由继续尝试。"""

    from langchain_core.exceptions import OutputParserException

    class _FailingStructuredModel:
        """模拟主路由返回不合规结构化输出的模型桩。"""

        def __init__(self) -> None:
            """记录主路由真实调用次数。"""

            self.invoke_calls = 0

        def with_structured_output(self, schema):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, prompt: str):
            """模拟 provider 返回非 Markdown 自由文本，触发 fallback route。"""

            self.invoke_calls += 1
            raise OutputParserException(
                "Invalid json output",
                llm_output="这是一段没有包装成 JSON 的自由文本",
            )

    class _SuccessfulStructuredModel:
        """模拟后备路由稳定返回合法结构化结果的模型桩。"""

        def __init__(self) -> None:
            """记录后备路由真实调用次数。"""

            self.invoke_calls = 0

        def with_structured_output(self, schema):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, prompt: str) -> LLMComposedSectionResponse:
            """返回固定的结构化 section 结果。"""

            self.invoke_calls += 1
            return LLMComposedSectionResponse(
                sections=[
                    {
                        "content": "后备模型生成的融合结果。[cite:F0001]",
                        "content_type": "总结",
                    }
                ]
            )

    primary_model = _FailingStructuredModel()
    fallback_model = _SuccessfulStructuredModel()
    settings = AppSettings(
        llm_provider="openai",
        llm_model="default-text-model",
        cache_dir=tmp_path / ".cache",
        llm_operation_route_chains={
            "within_period_composition": [
                {
                    "provider": "google_genai",
                    "model": "gemini-3.1-pro",
                    "base_url": "https://gemini-proxy.example/v1beta",
                },
                {
                    "provider": "openai",
                    "model": "gpt-5.4",
                    "base_url": "https://openai-proxy.example/v1",
                },
            ]
        },
        _env_file=None,
    )

    def _factory(settings, operation_name=None, route_override=None):
        """按 route_override 返回不同 provider 的模型桩。"""

        if route_override is not None and route_override.provider == "google_genai":
            return primary_model
        return fallback_model

    first_result = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMComposedSectionResponse,
        model_factory=_factory,
        invoke_input="请润色这些片段",
        operation_name="within_period_composition",
        model_role="text",
        cache_input_payload={
            "period_id": "period_001",
            "prompt": "请润色这些片段",
        },
    )

    assert first_result.sections[0].content == "后备模型生成的融合结果。[cite:F0001]"
    assert primary_model.invoke_calls == 2
    assert fallback_model.invoke_calls == 1

    second_result = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMComposedSectionResponse,
        model_factory=_factory,
        invoke_input="请润色这些片段",
        operation_name="within_period_composition",
        model_role="text",
        cache_input_payload={
            "period_id": "period_001",
            "prompt": "请润色这些片段",
        },
    )

    assert second_result.sections[0].content == first_result.sections[0].content
    assert primary_model.invoke_calls == 4
    assert fallback_model.invoke_calls == 1


def test_image_request_uses_fallback_route_after_upstream_error(tmp_path: Path) -> None:
    """带图请求遇到上游故障时应切到 fallback 路由并返回结果。"""

    class _PrimaryFailingVisionModel:
        """模拟主路由上游故障。"""

        def __init__(self) -> None:
            """记录调用次数。"""

            self.invoke_calls = 0

        def with_structured_output(self, schema):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, prompt):
            """抛出网关 5xx 错误。"""

            self.invoke_calls += 1
            raise _build_openai_internal_server_error()

    class _SuccessfulVisionModel:
        """模拟 fallback 路由成功返回结构化结果。"""

        def __init__(self) -> None:
            """记录调用次数。"""

            self.invoke_calls = 0

        def with_structured_output(self, schema):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, prompt) -> LLMStrategyFragmentResponse:
            """返回成功的结构化结果。"""

            self.invoke_calls += 1
            return LLMStrategyFragmentResponse(
                fragments=[
                    {
                        "content_type": "讲解",
                        "content": "fallback 路由成功返回的视觉结果。",
                    }
                ]
            )

    primary_model = _PrimaryFailingVisionModel()
    fallback_model = _SuccessfulVisionModel()
    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        cache_dir=tmp_path / ".cache",
        llm_operation_route_chains={
            "strategy_execution_vision_faq": [
                {"provider": "openai", "model": "gpt-5.4"},
                {
                    "provider": "openai",
                    "model": "gpt-5.4",
                    "credential_source": "fallback",
                },
            ]
        },
        _env_file=None,
    )

    def _factory(settings, operation_name=None, route_override=None):
        """按凭证身份返回主/备模型桩。"""

        if route_override is not None and route_override.credential_source == "fallback":
            return fallback_model
        return primary_model

    result = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMStrategyFragmentResponse,
        model_factory=_factory,
        invoke_input=[
            HumanMessage(
                content=[
                    {"type": "text", "text": "请根据图片生成 FAQ。"},
                    {
                        "type": "image_url",
                        "image_url": {"url": "data:image/png;base64,ZmFrZS1pbWFnZQ=="},
                    },
                ]
            )
        ],
        operation_name="strategy_execution_vision_faq",
        model_role="vision",
        cache_input_payload={
            "prompt": "请根据图片生成 FAQ。",
            "slide_images": [b"same-image"],
        },
    )

    assert result.fragments[0].content == "fallback 路由成功返回的视觉结果。"
    assert primary_model.invoke_calls == 1
    assert fallback_model.invoke_calls == 1


def test_image_request_semantic_validation_failure_does_not_use_fallback(tmp_path: Path) -> None:
    """带图请求若只是业务校验失败，不应切换到 fallback。"""

    class _SuccessfulButInvalidVisionModel:
        """模拟主路由返回结构正确但业务不合格的结果。"""

        def __init__(self) -> None:
            """记录调用次数。"""

            self.invoke_calls = 0

        def with_structured_output(self, schema):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, prompt) -> LLMStrategyFragmentResponse:
            """返回一个会被业务校验拒绝的结构化结果。"""

            self.invoke_calls += 1
            return LLMStrategyFragmentResponse(
                fragments=[
                    {
                        "content_type": "讲解",
                        "content": "看起来结构合法，但业务上应拒绝。",
                    }
                ]
            )

    primary_model = _SuccessfulButInvalidVisionModel()

    def _factory(settings, operation_name=None, route_override=None):
        """所有路由都返回同一个模型桩，便于断言未切 fallback。"""

        return primary_model

    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        cache_dir=tmp_path / ".cache",
        llm_operation_route_chains={
            "strategy_execution_vision_faq": [
                {"provider": "openai", "model": "gpt-5.4"},
                {
                    "provider": "openai",
                    "model": "gpt-5.4",
                    "credential_source": "fallback",
                },
            ]
        },
        _env_file=None,
    )

    with pytest.raises(ValueError, match="业务校验失败"):
        invoke_structured_output_with_cache(
            settings=settings,
            schema=LLMStrategyFragmentResponse,
            model_factory=_factory,
            invoke_input=[
                HumanMessage(
                    content=[
                        {"type": "text", "text": "请根据图片生成 FAQ。"},
                        {
                            "type": "image_url",
                            "image_url": {"url": "data:image/png;base64,ZmFrZS1pbWFnZQ=="},
                        },
                    ]
                )
            ],
            operation_name="strategy_execution_vision_faq",
            model_role="vision",
            cache_input_payload={
                "prompt": "请根据图片生成 FAQ。",
                "slide_images": [b"same-image"],
            },
            response_validator=lambda result: (_ for _ in ()).throw(ValueError("业务校验失败")),
        )

    assert primary_model.invoke_calls == 1


def test_openai_local_repair_recovers_fenced_json_with_latex_escapes(tmp_path: Path) -> None:
    """OpenAI 兼容 structured 输出若带有未转义 LaTeX 反斜杠，应先本地修复。"""

    class _LatexEscapedStructuredModel:
        """模拟 provider 返回 fenced JSON，但正文里含有 JSON 非法 LaTeX 转义。"""

        def __init__(self) -> None:
            """记录 structured 调用次数。"""

            self.invoke_calls = 0

        def with_structured_output(self, schema, **kwargs):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, prompt: str):
            """抛出携带原始 fenced JSON 的解析异常。"""

            self.invoke_calls += 1
            raise OutputParserException(
                "Invalid json output",
                llm_output=(
                    "```json\n"
                    '{\n'
                    '  "fragments": [\n'
                    '    {\n'
                    '      "content_type": "转换推导",\n'
                    '      "content": "这里解释 \\\\(Ax \\ge b\\\\) 和 \\bar{A} 的含义。",\n'
                    '      "source_subtitle_ids": ["sub_0019"],\n'
                    '      "source_slide_ids": ["slide_0016"]\n'
                    '    }\n'
                    '  ]\n'
                    '}\n'
                    "```"
                ),
            )

    model = _LatexEscapedStructuredModel()
    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        cache_dir=tmp_path / ".cache",
        llm_openai_streaming_structured_fallback=False,
        _env_file=None,
    )

    result = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMStrategyFragmentResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: model,
        invoke_input="请输出策略 fragment",
        operation_name="strategy_execution_text_statement",
        model_role="text",
        cache_input_payload={"prompt": "请输出策略 fragment"},
    )

    assert model.invoke_calls == 1
    assert result.fragments[0].content == r"这里解释 \(Ax \ge b\) 和 \bar{A} 的含义。"


def test_openai_streaming_fallback_handles_string_response_parser_error(
    tmp_path: Path,
) -> None:
    """OpenAI Responses parser 把字符串当响应对象解析失败时，应启用流式回退。"""

    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.5",
        cache_dir=tmp_path / ".cache",
        llm_openai_use_responses_api=True,
        llm_openai_streaming_structured_fallback=True,
        llm_openai_structured_output_strategy="fallback",
        _env_file=None,
    )
    route = resolve_model_route(
        settings,
        model_role="text",
        operation_name="section_contribution_composition",
    )

    should_fallback = _should_try_openai_streaming_structured_fallback(
        settings=settings,
        route=route,
        invoke_input="请输出结构化 section。",
        error=AttributeError("'str' object has no attribute 'output'"),
        structured_output_strategy="fallback",
    )

    assert should_fallback is True


def test_openai_streaming_fallback_recovers_trailing_json_validation_error(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """OpenAI 结构化输出返回 JSON 尾随字符时，应启用流式回退恢复。"""

    class _TrailingJsonStructuredModel:
        """模拟 LangChain structured wrapper 在本地解析阶段抛出 JSON 尾随字符错误。"""

        def with_structured_output(self, schema, **kwargs):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, prompt: str):
            """抛出真实 Pydantic JSON 解析错误。"""

            return LLMComposedSectionResponse.model_validate_json(
                '{"sections":[{"content":"原始 JSON。","source_tag":"statement"}]} trailing'
            )

    class _FakeEvent:
        """模拟 OpenAI Responses API 流事件。"""

        def __init__(self, event_type: str, *, delta: str | None = None) -> None:
            """保存事件字段。"""

            self.type = event_type
            self.delta = delta

    class _FakeResponses:
        """模拟 OpenAI SDK 的 responses.create 接口。"""

        def __init__(self) -> None:
            """记录流式 fallback 调用次数。"""

            self.create_calls = 0

        def create(self, **kwargs):
            """返回可通过 schema 校验的流式 JSON。"""

            self.create_calls += 1
            return [
                _FakeEvent(
                    "response.output_text.delta",
                    delta=(
                        '{"sections":[{"content":"fallback 恢复的 section。",'
                        '"source_tag":"statement","content_type":"主线说明"}]}'
                    ),
                ),
            ]

    class _FakeOpenAIClient:
        """模拟最小 OpenAI client。"""

        def __init__(self) -> None:
            """挂载可统计调用次数的 responses 对象。"""

            self.responses = _FakeResponses()

    fake_client = _FakeOpenAIClient()
    monkeypatch.setattr(
        "study_content_opt.providers.llm_cache.build_openai_client",
        lambda settings, operation_name=None, route_override=None: fake_client,
    )

    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.5",
        cache_dir=tmp_path / ".cache",
        llm_openai_use_responses_api=True,
        llm_openai_streaming_structured_fallback=True,
        llm_openai_structured_output_strategy="fallback",
        _env_file=None,
    )

    result = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMComposedSectionResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: (
            _TrailingJsonStructuredModel()
        ),
        invoke_input="请输出当前 section 的结构化结果。",
        operation_name="section_contribution_composition",
        model_role="text",
        cache_input_payload={"prompt": "请输出当前 section 的结构化结果。"},
    )

    assert result.sections[0].content == "fallback 恢复的 section。"
    assert fake_client.responses.create_calls == 1


def test_image_request_timeout_uses_fallback_route(tmp_path: Path) -> None:
    """带图请求遇到超时也应视为可恢复上游错误并切到 fallback。"""

    class _TimeoutVisionModel:
        """模拟主路由超时。"""

        def __init__(self) -> None:
            """记录调用次数。"""

            self.invoke_calls = 0

        def with_structured_output(self, schema):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, prompt):
            """抛出超时错误。"""

            self.invoke_calls += 1
            raise _build_openai_timeout_error()

    class _FallbackVisionModel:
        """模拟 fallback 成功。"""

        def __init__(self) -> None:
            """记录调用次数。"""

            self.invoke_calls = 0

        def with_structured_output(self, schema):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, prompt) -> LLMStrategyFragmentResponse:
            """返回固定成功结果。"""

            self.invoke_calls += 1
            return LLMStrategyFragmentResponse(
                fragments=[
                    {
                        "content_type": "讲解",
                        "content": "timeout 后走 fallback 成功。",
                    }
                ]
            )

    primary_model = _TimeoutVisionModel()
    fallback_model = _FallbackVisionModel()
    settings = AppSettings(
        llm_provider="openai",
        llm_model="gpt-5.4",
        cache_dir=tmp_path / ".cache",
        llm_operation_route_chains={
            "strategy_execution_vision_multi_perspective": [
                {"provider": "openai", "model": "gpt-5.4"},
                {
                    "provider": "openai",
                    "model": "gpt-5.4",
                    "credential_source": "fallback",
                },
            ]
        },
        _env_file=None,
    )

    def _factory(settings, operation_name=None, route_override=None):
        """按凭证身份返回主/备模型桩。"""

        if route_override is not None and route_override.credential_source == "fallback":
            return fallback_model
        return primary_model

    result = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMStrategyFragmentResponse,
        model_factory=_factory,
        invoke_input=[
            HumanMessage(
                content=[
                    {"type": "text", "text": "请根据图片生成多视角讲解。"},
                    {
                        "type": "image_url",
                        "image_url": {"url": "data:image/png;base64,ZmFrZS1pbWFnZQ=="},
                    },
                ]
            )
        ],
        operation_name="strategy_execution_vision_multi_perspective",
        model_role="vision",
        cache_input_payload={
            "prompt": "请根据图片生成多视角讲解。",
            "slide_images": [b"same-image"],
        },
    )

    assert result.fragments[0].content == "timeout 后走 fallback 成功。"
    assert primary_model.invoke_calls == 1
    assert fallback_model.invoke_calls == 1


def test_google_genai_local_repair_recovers_from_ai_message_llm_output(
    tmp_path: Path,
) -> None:
    """Gemini 若在异常里带回 `AIMessage.content`，provider 层应能直接本地修复。"""

    from langchain_core.exceptions import OutputParserException
    from langchain_core.messages import AIMessage

    class _FailingStructuredModel:
        """模拟 Gemini 结构化解析失败，但异常里仍带有原始 AIMessage。"""

        def __init__(self) -> None:
            """记录 structured 调用次数。"""

            self.invoke_calls = 0

        def invoke(self, prompt: str):
            """抛出带 `thinking + text` 多段内容的解析异常。"""

            self.invoke_calls += 1
            raise OutputParserException(
                "Invalid json output",
                llm_output=AIMessage(
                    content=[
                        {
                            "type": "thinking",
                            "thinking": "先整理结构，再输出 JSON。",
                        },
                        {
                            "type": "text",
                            "text": (
                            "```json\n"
                            "[\n"
                            '  {"content": "修复后的 section。[cite:F0001]", '
                            '"content_type": "总结"}\n'
                            "]\n"
                            "```"
                        ),
                        },
                    ]
                ),
            )

    class _GoogleRawModel:
        """模拟 Gemini 原始模型实例。"""

        def __init__(self) -> None:
            """记录原始调用次数，并挂载结构化失败桩。"""

            self.raw_invoke_calls = 0
            self.structured_model = _FailingStructuredModel()

        def with_structured_output(self, schema):
            """返回结构化失败桩，模拟 LangChain 包装后的调用。"""

            return self.structured_model

        def invoke(self, prompt: str):
            """如果修复直接命中异常负载，则这里不应被调用。"""

            self.raw_invoke_calls += 1
            raise AssertionError("异常里的 llm_output 已足够修复时，不应再触发原始 invoke。")

    raw_model = _GoogleRawModel()
    settings = AppSettings(
        llm_model="default-text-model",
        cache_dir=tmp_path / ".cache",
        llm_operation_overrides={
            "within_period_composition": {
                "provider": "google_genai",
                "model": "gemini-3.1-pro",
                "base_url": "https://gemini-proxy.example/v1beta",
            }
        },
        _env_file=None,
    )

    result = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMComposedSectionResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: raw_model,
        invoke_input="请输出结构化 section",
        operation_name="within_period_composition",
        model_role="text",
        cache_input_payload={
            "period_id": "period_001",
            "prompt": "请输出结构化 section",
        },
    )

    assert result.sections[0].content == "修复后的 section。[cite:F0001]"
    assert result.sections[0].content_type == "总结"
    assert raw_model.structured_model.invoke_calls == 1
    assert raw_model.raw_invoke_calls == 0


def test_google_genai_local_repair_recovers_from_raw_invoke_when_llm_output_missing(
    tmp_path: Path,
) -> None:
    """Gemini 若异常里没有可用 `llm_output`，provider 层应能回退到原始 invoke 轻修复。"""

    from langchain_core.exceptions import OutputParserException

    class _FailingStructuredModel:
        """模拟 Gemini 结构化解析失败且异常未携带有效原始输出。"""

        def __init__(self) -> None:
            """记录 structured 调用次数。"""

            self.invoke_calls = 0

        def invoke(self, prompt: str):
            """抛出不含可恢复负载的解析异常。"""

            self.invoke_calls += 1
            raise OutputParserException("Invalid json output", llm_output=None)

    class _GoogleRawModel:
        """模拟 Gemini 原始模型实例。"""

        def __init__(self) -> None:
            """记录原始调用次数，并挂载结构化失败桩。"""

            self.raw_invoke_calls = 0
            self.structured_model = _FailingStructuredModel()

        def with_structured_output(self, schema):
            """返回结构化失败桩。"""

            return self.structured_model

        def invoke(self, prompt: str):
            """返回顶层单对象 fenced JSON，验证 provider 层会自动补齐 `sections` 包装。"""

            self.raw_invoke_calls += 1
            return (
                "```json\n"
                '{\n  "content": "原始 invoke 修复出的 section。[cite:F0002]", '
                '"content_type": "讲解"\n}\n'
                "```"
            )

    raw_model = _GoogleRawModel()
    settings = AppSettings(
        llm_model="default-text-model",
        cache_dir=tmp_path / ".cache",
        llm_operation_overrides={
            "within_period_composition": {
                "provider": "google_genai",
                "model": "gemini-3.1-pro",
                "base_url": "https://gemini-proxy.example/v1beta",
            }
        },
        _env_file=None,
    )

    result = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMComposedSectionResponse,
        model_factory=lambda settings, operation_name=None, route_override=None: raw_model,
        invoke_input="请输出结构化 section",
        operation_name="within_period_composition",
        model_role="text",
        cache_input_payload={
            "period_id": "period_001",
            "prompt": "请输出结构化 section",
        },
    )

    assert result.sections[0].content == "原始 invoke 修复出的 section。[cite:F0002]"
    assert result.sections[0].content_type == "讲解"
    assert raw_model.structured_model.invoke_calls == 1
    assert raw_model.raw_invoke_calls == 1


def test_google_genai_markdown_single_section_fallback_after_second_failure(
    tmp_path: Path,
) -> None:
    """Gemini 第二次 structured 失败若返回 Markdown，应降级成单 section 并写入缓存。"""

    from langchain_core.exceptions import OutputParserException

    class _RetryingMarkdownModel:
        """模拟 Gemini 连续两次 structured 调用都失败，但第二次返回可用 Markdown。"""

        def __init__(self) -> None:
            """记录 structured 调用次数。"""

            self.invoke_calls = 0

        def with_structured_output(self, schema):
            """保持与 LangChain 接口一致并返回自身。"""

            return self

        def invoke(self, prompt: str):
            """第一次与第二次都返回 Markdown，验证最终会采用第二次正文降级。"""

            self.invoke_calls += 1
            if self.invoke_calls == 1:
                raise OutputParserException(
                    "Invalid json output",
                    llm_output=(
                        "### 第一次失败\n\n"
                        "这是第一次 structured 失败时返回的 Markdown。[cite:F0001]"
                    ),
                )
            raise OutputParserException(
                "Invalid json output",
                llm_output=(
                    "### 第二次失败但正文可用\n\n"
                    "这是第二次 structured 失败时返回的完整 Markdown。[cite:F0001]"
                ),
            )

    retrying_model = _RetryingMarkdownModel()
    factory_calls = 0

    def _factory(settings, operation_name=None, route_override=None):
        """始终返回同一个 Gemini 模型桩，并记录 provider 层构造次数。"""

        nonlocal factory_calls
        factory_calls += 1
        return retrying_model

    settings = AppSettings(
        llm_model="default-text-model",
        cache_dir=tmp_path / ".cache",
        llm_operation_overrides={
            "within_period_composition": {
                "provider": "google_genai",
                "model": "gemini-3.1-pro",
                "base_url": "https://gemini-proxy.example/v1beta",
            }
        },
        _env_file=None,
    )

    first_result = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMComposedSectionResponse,
        model_factory=_factory,
        invoke_input="请输出结构化 section",
        operation_name="within_period_composition",
        model_role="text",
        cache_input_payload={
            "period_id": "period_001",
            "prompt": "请输出结构化 section",
        },
    )

    assert len(first_result.sections) == 1
    assert (
        first_result.sections[0].content
        == (
            "### 第二次失败但正文可用\n\n"
            "这是第二次 structured 失败时返回的完整 Markdown。[cite:F0001]"
        )
    )
    assert first_result.sections[0].content_type is None
    assert retrying_model.invoke_calls == 2
    assert factory_calls == 2

    second_result = invoke_structured_output_with_cache(
        settings=settings,
        schema=LLMComposedSectionResponse,
        model_factory=_factory,
        invoke_input="请输出结构化 section",
        operation_name="within_period_composition",
        model_role="text",
        cache_input_payload={
            "period_id": "period_001",
            "prompt": "请输出结构化 section",
        },
    )

    assert second_result.sections[0].content == first_result.sections[0].content
    assert retrying_model.invoke_calls == 2
    assert factory_calls == 2


def test_vision_llm_cache_hits_without_rebuilding_model(monkeypatch, tmp_path: Path) -> None:
    """相同多模态输入的第二次策略执行应直接命中缓存。"""

    fake_model = _FakeVisionModel()
    settings = AppSettings(
        llm_model="test-model",
        cache_dir=tmp_path / ".cache",
        _env_file=None,
    )
    period = _build_period().model_copy(
        update={
            "slide_units": [
                SlideUnit(
                    slide_id="slide_001",
                    page_index=1,
                    extracted_text="Graphic slide",
                    visual_content_type=SlideVisualContentType.GRAPHIC_RICH,
                    image_path=tmp_path / "slide_001.png",
                )
            ]
        }
    )
    context = build_single_period_context(
        period=period,
        chunks=[_build_chunk()],
        subtitle_lookup={item.subtitle_id: item for item in _build_subtitles()},
        include_raw_transcript=False,
        include_slide_images=True,
    )
    strategy = _VisionCacheStrategy(settings)

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.strategies.base.build_vision_model",
        lambda settings, operation_name=None: fake_model,
    )
    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.strategies.base.load_slide_image",
        lambda unit: b"same-image-bytes",
    )

    first_fragments = strategy.run(context)

    assert fake_model.invoke_calls == 1
    assert first_fragments[0].content == "缓存命中的多模态策略结果。"

    monkeypatch.setattr(
        "study_content_opt.system_a.graphs.assembly.strategies.base.build_vision_model",
        lambda settings, operation_name=None: pytest.fail("缓存命中时不应再次构建视觉模型"),
    )

    second_fragments = strategy.run(context)

    assert second_fragments[0].content == first_fragments[0].content
