"""LLM 调用缓存模块。

作用：
    在 providers 层统一封装结构化 LLM/VLM 调用的文件缓存逻辑，
    为 segmentation、assembly 等图节点提供稳定可复现的缓存入口，
    并在 OpenAI-compatible 网关异常时负责流式 structured output 兼容回退。

调用场景：
    各业务模块在构造好 prompt 或多模态消息后，
    通过这里的统一方法执行结构化模型调用，而不需要关心底层是否走
    `with_structured_output().invoke()` 还是 OpenAI 流式兼容模式。
"""

from __future__ import annotations

import hashlib
import inspect
import json
import os
import re
from collections.abc import Callable
from pathlib import Path
from time import perf_counter, time_ns
from typing import Any, get_origin

from langchain_core.exceptions import OutputParserException
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from loguru import logger
from openai import APIConnectionError, APIStatusError, APITimeoutError, Stream
from pydantic import BaseModel, ValidationError

from study_content_opt.config import AppSettings
from study_content_opt.providers.image_collage import (
    ImageCollageTransformError,
    ImageCollageTransformResult,
    transform_invoke_input_to_image_collages,
)
from study_content_opt.providers.llm import (
    ResolvedModelRoute,
    _build_openai_request_kwargs_for_route,
    build_openai_client,
    resolve_model_routes,
)

IMAGE_COLLAGE_DIRECT_PAYLOAD_THRESHOLD_BYTES = 25 * 1024 * 1024
IMAGE_COLLAGE_RETRY_IMAGE_COUNT_THRESHOLD = 10


def invoke_structured_output_with_cache[StructuredResponseT: BaseModel](
    *,
    settings: AppSettings,
    schema: type[StructuredResponseT],
    model_factory: Callable[..., Any],
    invoke_input: Any,
    operation_name: str,
    model_role: str,
    cache_input_payload: dict[str, Any],
    response_validator: Callable[[StructuredResponseT], None] | None = None,
) -> StructuredResponseT:
    """执行带结构化输出约束的模型调用，并在可用时命中文件缓存。

    作用：
        对真实模型调用增加统一缓存层，确保同一组输入命中同一份落盘结果。

    关键输入输出：
        输入为配置、schema、模型构造器、真实调用参数和缓存签名载荷，
        输出为通过 `schema` 校验且可选通过业务级 validator 的结构化响应对象。

    调用场景：
        各文本或多模态业务节点在完成 prompt 构造后调用该函数，
        代替直接执行 `with_structured_output(...).invoke(...)`，
        同时自动获得缓存和 OpenAI structured fallback 能力。
    """

    routes = resolve_model_routes(
        settings,
        model_role=model_role,
        operation_name=operation_name,
    )
    last_error: Exception | None = None
    image_count = _count_images_in_invoke_input(invoke_input)
    request_payload_size_bytes = _estimate_request_payload_size_bytes(invoke_input)
    request_payload_size_mb = _format_size_mb(request_payload_size_bytes)
    active_invoke_input = invoke_input
    active_cache_input_payload = dict(cache_input_payload)
    active_image_count = image_count
    active_request_payload_size_bytes = request_payload_size_bytes
    active_request_payload_size_mb = request_payload_size_mb
    active_image_transform: dict[str, Any] | None = None
    if _should_pretransform_image_request(
        image_count=image_count,
        request_payload_size_bytes=request_payload_size_bytes,
    ):
        try:
            pretransform_result = transform_invoke_input_to_image_collages(
                invoke_input,
                trigger_reason="payload_threshold",
            )
            active_invoke_input = pretransform_result.invoke_input
            active_cache_input_payload = _build_transformed_cache_input_payload(
                cache_input_payload,
                transform_result=pretransform_result,
                transformed_invoke_input=active_invoke_input,
            )
            active_image_count = pretransform_result.collage_image_count
            active_request_payload_size_bytes = _estimate_request_payload_size_bytes(
                active_invoke_input
            )
            active_request_payload_size_mb = _format_size_mb(active_request_payload_size_bytes)
            active_image_transform = {
                **pretransform_result.metadata,
                "original_request_payload_size_bytes": request_payload_size_bytes,
                "original_request_payload_size_mb": request_payload_size_mb,
                "transformed_request_payload_size_bytes": active_request_payload_size_bytes,
                "transformed_request_payload_size_mb": active_request_payload_size_mb,
            }
            logger.info(
                "Transformed oversized image request into compressed collages",
                operation_name=operation_name,
                model_role=model_role,
                trigger_reason=active_image_transform["trigger_reason"],
                original_image_count=image_count,
                collage_image_count=active_image_count,
                request_payload_size_bytes=request_payload_size_bytes,
                request_payload_size_mb=request_payload_size_mb,
                transformed_request_payload_size_bytes=active_request_payload_size_bytes,
                transformed_request_payload_size_mb=active_request_payload_size_mb,
            )
        except ImageCollageTransformError as transform_error:
            logger.warning(
                "Image collage pretransform failed; continuing with original request",
                operation_name=operation_name,
                model_role=model_role,
                image_count=image_count,
                request_payload_size_bytes=request_payload_size_bytes,
                request_payload_size_mb=request_payload_size_mb,
                error_type=type(transform_error).__name__,
                error_message=str(transform_error),
            )
    normalized_request = _normalize_cache_value(active_cache_input_payload, settings)
    trace_session = _start_debug_trace_session(
        settings=settings,
        operation_name=operation_name,
        model_role=model_role,
        invoke_input=active_invoke_input,
        cache_input_payload=active_cache_input_payload,
        image_count=active_image_count,
        original_invoke_input=invoke_input if active_image_transform is not None else None,
        original_cache_input_payload=(
            cache_input_payload if active_image_transform is not None else None
        ),
        image_transform=active_image_transform,
    )

    for route_index, route in enumerate(routes, start=1):
        cache_identity = _build_cache_identity(
            settings=settings,
            schema=schema,
            operation_name=operation_name,
            model_role=model_role,
            normalized_request=normalized_request,
            route=route,
        )
        cache_key = _build_cache_key(cache_identity)
        cache_path = _build_cache_path(settings, operation_name, cache_key)

        if settings.llm_cache_enabled:
            cached_result, cache_match = _load_cached_response(
                cache_path=cache_path,
                schema=schema,
                expected_cache_key=cache_key,
                operation_name=operation_name,
                model_role=model_role,
                route=route,
                settings=settings,
                response_validator=response_validator,
            )
            if cached_result is not None:
                logger.info(
                    "Using cached structured model response",
                    operation_name=operation_name,
                    model_role=model_role,
                    provider=route.provider,
                    model=route.model,
                    credential_source=route.credential_source,
                    route_index=route_index,
                    route_count=len(routes),
                    is_fallback_route=route_index > 1,
                    cache_key=cache_key,
                    bucket_key=cache_key,
                    cache_path=str(cache_path),
                    cache_match_strategy=cache_match.get("strategy"),
                    cache_source_provider=cache_match.get("provider"),
                    cache_source_model=cache_match.get("model"),
                    cache_source_credential_source=cache_match.get("credential_source"),
                    cache_source_base_url=cache_match.get("base_url"),
                )
                if active_image_count > 0 and route.credential_source == "fallback":
                    logger.info(
                        "Vision image request reused fallback route cache",
                        operation_name=operation_name,
                        model_role=model_role,
                        model=route.model,
                        image_count=active_image_count,
                        used_fallback=True,
                        provider=route.provider,
                        credential_source=route.credential_source,
                        route_index=route_index,
                        route_count=len(routes),
                        fallback_base_url=route.base_url,
                    )
                _finalize_cache_recovered_debug_trace(
                    trace_session=trace_session,
                    result=cached_result,
                    repair_strategy=(
                        "cache_after_route_failure"
                        if _debug_trace_has_events(trace_session)
                        else None
                    ),
                )
                return cached_result

        start_ts = perf_counter()
        structured_output_strategy = _resolve_openai_structured_output_strategy(
            settings=settings,
            route=route,
            invoke_input=active_invoke_input,
        )
        provider_invoke_input = _prepare_invoke_input_for_route(
            active_invoke_input,
            route=route,
        )
        logger.info(
            "Starting structured model provider request",
            operation_name=operation_name,
            model_role=model_role,
            provider=route.provider,
            model=route.model,
            credential_source=route.credential_source,
            route_index=route_index,
            route_count=len(routes),
            is_fallback_route=route_index > 1,
            image_count=active_image_count,
            request_payload_size_bytes=active_request_payload_size_bytes,
            request_payload_size_mb=active_request_payload_size_mb,
            structured_output_strategy=structured_output_strategy,
            image_transform=active_image_transform,
        )
        raw_model = None
        success_stage = "structured_invoke"
        raw_response_payload: Any = None
        try:
            if structured_output_strategy == "streaming":
                success_stage = "openai_streaming_structured_invoke"
                result, raw_response_payload = _invoke_openai_structured_output_via_stream(
                    settings=settings,
                    schema=schema,
                    invoke_input=provider_invoke_input,
                    operation_name=operation_name,
                    route=route,
                )
            else:
                raw_model = _build_model_for_operation(
                    model_factory=model_factory,
                    settings=settings,
                    operation_name=operation_name,
                    route_override=route,
                )
                model = raw_model.with_structured_output(
                    schema,
                    **_build_structured_output_kwargs_for_route(route),
                )
                raw_response_payload = model.invoke(provider_invoke_input)
                result = schema.model_validate(raw_response_payload)
            _append_debug_trace_event(
                trace_session=trace_session,
                stage=success_stage,
                status="success",
                request_payload=provider_invoke_input,
                raw_response_payload=raw_response_payload,
                route=route,
                route_index=route_index,
                route_count=len(routes),
                duration_ms=round((perf_counter() - start_ts) * 1000, 2),
                structured_output_strategy=structured_output_strategy,
                image_transform=active_image_transform,
            )
        except Exception as error:
            duration_ms = round((perf_counter() - start_ts) * 1000, 2)
            _append_debug_trace_event(
                trace_session=trace_session,
                stage=success_stage,
                status="error",
                request_payload=provider_invoke_input,
                error=error,
                route=route,
                route_index=route_index,
                route_count=len(routes),
                duration_ms=duration_ms,
                structured_output_strategy=structured_output_strategy,
                image_transform=active_image_transform,
            )
            _write_debug_trace_snapshot(
                trace_session=trace_session,
                status="in_progress",
                result=None,
                error=error,
                repair_strategy=None,
            )
            error_log_fields = _extract_error_log_fields(error)
            logger.warning(
                "Structured model route failed",
                operation_name=operation_name,
                model_role=model_role,
                provider=route.provider,
                model=route.model,
                credential_source=route.credential_source,
                route_index=route_index,
                route_count=len(routes),
                is_fallback_route=route_index > 1,
                fallback_available=route_index < len(routes),
                error_type=type(error).__name__,
                error_message=error_log_fields["error_message"],
                error_detail=error_log_fields.get("error_detail"),
                duration_ms=duration_ms,
                structured_output_strategy=structured_output_strategy,
                image_count=active_image_count,
                request_payload_size_bytes=active_request_payload_size_bytes,
                request_payload_size_mb=active_request_payload_size_mb,
                debug_trace_path=_get_debug_trace_path(trace_session),
            )
            retry_result = _try_image_collage_retry_after_route_failure(
                settings=settings,
                schema=schema,
                model_factory=model_factory,
                original_invoke_input=invoke_input,
                original_cache_input_payload=cache_input_payload,
                operation_name=operation_name,
                model_role=model_role,
                route=route,
                route_index=route_index,
                route_count=len(routes),
                error=error,
                response_validator=response_validator,
                trace_session=trace_session,
                original_image_count=image_count,
                original_request_payload_size_bytes=request_payload_size_bytes,
                original_request_payload_size_mb=request_payload_size_mb,
            )
            if retry_result is not None:
                return retry_result
            fallback_result, fallback_trace_event = _try_openai_streaming_structured_fallback(
                settings=settings,
                schema=schema,
                invoke_input=provider_invoke_input,
                operation_name=operation_name,
                route=route,
                error=error,
                structured_output_strategy=structured_output_strategy,
                route_index=route_index,
                route_count=len(routes),
            )
            _append_prebuilt_debug_trace_event(
                trace_session=trace_session,
                event=fallback_trace_event,
            )
            if fallback_result is not None:
                result = fallback_result
                duration_ms = round((perf_counter() - start_ts) * 1000, 2)
                logger.info(
                    "Executed structured model invocation via OpenAI streaming fallback",
                    operation_name=operation_name,
                    model_role=model_role,
                    provider=route.provider,
                    model=route.model,
                    route_index=route_index,
                    route_count=len(routes),
                    is_fallback_route=route_index > 1,
                    cache_enabled=settings.llm_cache_enabled,
                    duration_ms=duration_ms,
                    structured_output_strategy="streaming",
                    image_count=active_image_count,
                    request_payload_size_bytes=active_request_payload_size_bytes,
                    request_payload_size_mb=active_request_payload_size_mb,
                )
                return _persist_successful_result(
                    settings=settings,
                    result=result,
                    operation_name=operation_name,
                    model_role=model_role,
                    schema=schema,
                    route=route,
                    route_index=route_index,
                    route_count=len(routes),
                    cache_path=cache_path,
                    cache_key=cache_key,
                    cache_identity=cache_identity,
                    normalized_request=normalized_request,
                    response_validator=response_validator,
                    trace_session=trace_session,
                    repair_strategy="openai_streaming_fallback",
                )

            google_local_repair_result, google_local_trace_event = (
                _try_google_genai_local_structured_repair(
                    schema=schema,
                    invoke_input=provider_invoke_input,
                    operation_name=operation_name,
                    route=route,
                    error=error,
                    raw_model=raw_model,
                    route_index=route_index,
                    route_count=len(routes),
                )
            )
            _append_prebuilt_debug_trace_event(
                trace_session=trace_session,
                event=google_local_trace_event,
            )
            if google_local_repair_result is not None:
                result = google_local_repair_result
                duration_ms = round((perf_counter() - start_ts) * 1000, 2)
                logger.info(
                    "Executed structured model invocation via Gemini local repair",
                    operation_name=operation_name,
                    model_role=model_role,
                    provider=route.provider,
                    model=route.model,
                    route_index=route_index,
                    route_count=len(routes),
                    is_fallback_route=route_index > 1,
                    cache_enabled=settings.llm_cache_enabled,
                    duration_ms=duration_ms,
                    structured_output_strategy=structured_output_strategy,
                    repair_strategy="google_local_json_repair",
                    image_count=active_image_count,
                    request_payload_size_bytes=active_request_payload_size_bytes,
                    request_payload_size_mb=active_request_payload_size_mb,
                )
                return _persist_successful_result(
                    settings=settings,
                    result=result,
                    operation_name=operation_name,
                    model_role=model_role,
                    schema=schema,
                    route=route,
                    route_index=route_index,
                    route_count=len(routes),
                    cache_path=cache_path,
                    cache_key=cache_key,
                    cache_identity=cache_identity,
                    normalized_request=normalized_request,
                    response_validator=response_validator,
                    trace_session=trace_session,
                    repair_strategy="google_local_json_repair",
                )

            google_retry_result, google_retry_strategy, google_retry_error, google_retry_events = (
                _try_google_genai_retry_recovery_after_first_failure(
                    settings=settings,
                    schema=schema,
                    model_factory=model_factory,
                    invoke_input=provider_invoke_input,
                    operation_name=operation_name,
                    route=route,
                    route_index=route_index,
                    route_count=len(routes),
                )
            )
            _append_prebuilt_debug_trace_events(
                trace_session=trace_session,
                events=google_retry_events,
            )
            if google_retry_result is not None:
                result = google_retry_result
                duration_ms = round((perf_counter() - start_ts) * 1000, 2)
                logger.info(
                    "Executed structured model invocation via Gemini retry recovery",
                    operation_name=operation_name,
                    model_role=model_role,
                    provider=route.provider,
                    model=route.model,
                    route_index=route_index,
                    route_count=len(routes),
                    is_fallback_route=route_index > 1,
                    cache_enabled=settings.llm_cache_enabled,
                    duration_ms=duration_ms,
                    structured_output_strategy=structured_output_strategy,
                    repair_strategy=google_retry_strategy,
                    image_count=active_image_count,
                    request_payload_size_bytes=active_request_payload_size_bytes,
                    request_payload_size_mb=active_request_payload_size_mb,
                )
                return _persist_successful_result(
                    settings=settings,
                    result=result,
                    operation_name=operation_name,
                    model_role=model_role,
                    schema=schema,
                    route=route,
                    route_index=route_index,
                    route_count=len(routes),
                    cache_path=cache_path,
                    cache_key=cache_key,
                    cache_identity=cache_identity,
                    normalized_request=normalized_request,
                    response_validator=response_validator,
                    trace_session=trace_session,
                    repair_strategy=google_retry_strategy,
                )

            last_error = google_retry_error or error
            next_route = routes[route_index] if route_index < len(routes) else None
            if next_route is not None and _should_continue_to_next_route(
                invoke_input=active_invoke_input,
                image_count=active_image_count,
                error=last_error,
                current_route=route,
                next_route=next_route,
            ):
                if active_image_count > 0 and next_route.credential_source == "fallback":
                    fallback_error_log_fields = _extract_error_log_fields(last_error)
                    logger.warning(
                        "VISION IMAGE ROUTE FALLBACK",
                        operation_name=operation_name,
                        model_role=model_role,
                        image_count=active_image_count,
                        provider=route.provider,
                        model=route.model,
                        primary_base_url=route.base_url,
                        primary_credential_source=route.credential_source,
                        fallback_provider=next_route.provider,
                        fallback_model=next_route.model,
                        fallback_base_url=next_route.base_url,
                        fallback_credential_source=next_route.credential_source,
                        error_type=type(last_error).__name__,
                        error_message=fallback_error_log_fields["error_message"],
                        error_detail=fallback_error_log_fields.get("error_detail"),
                        duration_ms=duration_ms,
                        request_payload_size_bytes=active_request_payload_size_bytes,
                        request_payload_size_mb=active_request_payload_size_mb,
                        debug_trace_path=_get_debug_trace_path(trace_session),
                    )
                continue
            _finalize_debug_trace(
                trace_session=trace_session,
                status="error",
                result=None,
                error=last_error,
                repair_strategy=None,
            )
            raise last_error from error

        duration_ms = round((perf_counter() - start_ts) * 1000, 2)
        logger.info(
            "Executed structured model invocation",
            operation_name=operation_name,
            model_role=model_role,
            provider=route.provider,
            model=route.model,
            credential_source=route.credential_source,
            route_index=route_index,
            route_count=len(routes),
            is_fallback_route=route_index > 1,
            cache_enabled=settings.llm_cache_enabled,
            duration_ms=duration_ms,
            structured_output_strategy=structured_output_strategy,
            image_count=active_image_count,
            request_payload_size_bytes=active_request_payload_size_bytes,
            request_payload_size_mb=active_request_payload_size_mb,
        )
        if active_image_count > 0 and route.credential_source == "fallback":
            logger.info(
                "Vision image fallback route succeeded",
                operation_name=operation_name,
                model_role=model_role,
                model=route.model,
                provider=route.provider,
                credential_source=route.credential_source,
                route_index=route_index,
                route_count=len(routes),
                image_count=active_image_count,
                used_fallback=True,
                fallback_base_url=route.base_url,
                duration_ms=duration_ms,
            )

        return _persist_successful_result(
            settings=settings,
            result=result,
            operation_name=operation_name,
            model_role=model_role,
            schema=schema,
            route=route,
            route_index=route_index,
            route_count=len(routes),
            cache_path=cache_path,
            cache_key=cache_key,
            cache_identity=cache_identity,
            normalized_request=normalized_request,
            response_validator=response_validator,
            trace_session=trace_session,
            repair_strategy=None,
        )

    if last_error is not None:
        _finalize_debug_trace(
            trace_session=trace_session,
            status="error",
            result=None,
            error=last_error,
            repair_strategy=None,
        )
        raise last_error
    raise RuntimeError("结构化模型调用未产出任何结果。")


def _start_debug_trace_session(
    *,
    settings: AppSettings,
    operation_name: str,
    model_role: str,
    invoke_input: Any,
    cache_input_payload: dict[str, Any],
    image_count: int,
    original_invoke_input: Any | None = None,
    original_cache_input_payload: dict[str, Any] | None = None,
    image_transform: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """初始化单次高层调用的调试 trace 会话。

    作用：
        为一次 `invoke_structured_output_with_cache()` 调用准备统一的 trace 容器，
        让多次真实 provider 尝试可以被聚合到同一份 JSON 文件中。

    调用场景：
        统一结构化调用入口在进入路由循环前调用；若调试记录关闭则返回 `None`。
    """

    if not settings.llm_debug_recording_enabled:
        return None

    invocation_id = f"{time_ns()}_{os.getpid()}"
    trace_path = _build_debug_trace_path(
        settings=settings,
        operation_name=operation_name,
        invocation_id=invocation_id,
    )
    trace_session = {
        "trace_path": trace_path,
        "written": False,
        "metadata": {
            "invocation_id": invocation_id,
            "operation_name": operation_name,
            "model_role": model_role,
            "image_count": image_count,
            "debug_directory": str(trace_path.parent),
            "invoke_input": _serialize_debug_payload(invoke_input),
            "cache_input_payload": _serialize_debug_payload(cache_input_payload),
            "writing_style": _serialize_debug_payload(
                cache_input_payload.get("writing_style")
            ),
        },
        "events": [],
        "final_outcome": None,
    }
    if original_invoke_input is not None:
        trace_session["metadata"]["original_invoke_input"] = _serialize_debug_payload(
            original_invoke_input
        )
    if original_cache_input_payload is not None:
        trace_session["metadata"]["original_cache_input_payload"] = _serialize_debug_payload(
            original_cache_input_payload
        )
    if image_transform is not None:
        trace_session["metadata"]["image_transform"] = _serialize_debug_payload(image_transform)
    return trace_session


def _build_debug_trace_path(
    *,
    settings: AppSettings,
    operation_name: str,
    invocation_id: str,
) -> Path:
    """根据操作名和调用 ID 生成调试 trace 路径。"""

    operation_dir = _slugify_operation_name(operation_name)
    return (
        settings.cache_dir
        / settings.llm_debug_recording_subdir
        / operation_dir
        / f"{invocation_id}.json"
    )


def _get_debug_trace_path(trace_session: dict[str, Any] | None) -> str | None:
    """读取当前 debug trace 最终 JSON 路径。

    作用：
        为 provider 层错误日志提供稳定的 `debug_trace_path` 字段，
        让调用失败时可以直接定位包含原始请求和返回的 trace 文件。

    调用场景：
        `invoke_structured_output_with_cache()` 和语义校验日志在记录关键失败时调用；
        若调试记录关闭或 trace session 不存在则返回 `None`。
    """

    if trace_session is None:
        return None
    trace_path = trace_session.get("trace_path")
    if trace_path is None:
        return None
    return str(trace_path)


def _append_debug_trace_event(
    *,
    trace_session: dict[str, Any] | None,
    stage: str,
    status: str,
    request_payload: Any,
    route: ResolvedModelRoute,
    route_index: int,
    route_count: int,
    duration_ms: float,
    structured_output_strategy: str | None,
    raw_response_payload: Any | None = None,
    error: Exception | None = None,
    repair_strategy: str | None = None,
    image_transform: dict[str, Any] | None = None,
) -> None:
    """向当前 trace 会话追加一条标准化事件。"""

    if trace_session is None:
        return

    event: dict[str, Any] = {
        "stage": stage,
        "status": status,
        "provider": route.provider,
        "model": route.model,
        "credential_source": route.credential_source,
        "route_index": route_index,
        "route_count": route_count,
        "duration_ms": duration_ms,
        "request_payload": _serialize_debug_payload(request_payload),
    }
    if structured_output_strategy is not None:
        event["structured_output_strategy"] = structured_output_strategy
    if raw_response_payload is not None:
        event["raw_response_payload"] = _serialize_debug_payload(raw_response_payload)
    if error is not None:
        event["error_payload"] = _serialize_debug_payload(error)
    if repair_strategy is not None:
        event["repair_strategy"] = repair_strategy
    if image_transform is not None:
        event["image_transform"] = _serialize_debug_payload(image_transform)
    trace_session["events"].append(event)


def _append_prebuilt_debug_trace_event(
    *,
    trace_session: dict[str, Any] | None,
    event: dict[str, Any] | None,
) -> None:
    """向 trace 会话追加已构造好的事件。"""

    if trace_session is None or event is None:
        return
    trace_session["events"].append(event)


def _append_prebuilt_debug_trace_events(
    *,
    trace_session: dict[str, Any] | None,
    events: list[dict[str, Any]],
) -> None:
    """批量追加预构造事件。"""

    if trace_session is None:
        return
    trace_session["events"].extend(events)


def _persist_successful_result[StructuredResponseT: BaseModel](
    *,
    settings: AppSettings,
    result: StructuredResponseT,
    operation_name: str,
    model_role: str,
    schema: type[StructuredResponseT],
    route: ResolvedModelRoute,
    route_index: int,
    route_count: int,
    cache_path: Path,
    cache_key: str,
    cache_identity: dict[str, Any],
    normalized_request: Any,
    response_validator: Callable[[StructuredResponseT], None] | None,
    trace_session: dict[str, Any] | None,
    repair_strategy: str | None,
) -> StructuredResponseT:
    """在成功返回前统一处理缓存写入与 trace 收尾。"""

    try:
        if settings.llm_cache_enabled:
            _validate_structured_response(
                result=result,
                operation_name=operation_name,
                response_validator=response_validator,
                debug_trace_path=_get_debug_trace_path(trace_session),
            )
            _write_cached_response(
                cache_path=cache_path,
                bucket_payload=_build_cache_bucket_payload(
                    settings=settings,
                    cache_key=cache_key,
                    operation_name=operation_name,
                    schema=schema,
                    cache_identity=cache_identity,
                    normalized_request=normalized_request,
                ),
                entry_payload=_build_cache_entry_payload(
                    schema=schema,
                    model_role=model_role,
                    route=route,
                    result=result,
                ),
            )
    except Exception as error:
        _finalize_debug_trace(
            trace_session=trace_session,
            status="error",
            result=None,
            error=error,
            repair_strategy=repair_strategy,
        )
        raise

    _finalize_debug_trace(
        trace_session=trace_session,
        status="success",
        result=result.model_dump(mode="json"),
        error=None,
        repair_strategy=repair_strategy,
    )
    return result


def _finalize_debug_trace(
    *,
    trace_session: dict[str, Any] | None,
    status: str,
    result: Any,
    error: Exception | None,
    repair_strategy: str | None,
    used_cache: bool = False,
) -> None:
    """为 trace 写入最终摘要并落盘。"""

    if trace_session is None or trace_session.get("written"):
        return

    _write_debug_trace_snapshot(
        trace_session=trace_session,
        status=status,
        result=result,
        error=error,
        repair_strategy=repair_strategy,
        used_cache=used_cache,
    )
    trace_session["written"] = True


def _write_debug_trace_snapshot(
    *,
    trace_session: dict[str, Any] | None,
    status: str,
    result: Any,
    error: Exception | None,
    repair_strategy: str | None,
    used_cache: bool = False,
) -> None:
    """写出当前 trace 快照，便于失败日志中的路径立即可读。

    作用：
        route 失败日志会先于整次调用收尾出现；此时写入临时最终状态，
        后续成功或失败收尾会再次覆盖同一路径，形成完整 trace。
    """

    if trace_session is None:
        return

    events = trace_session["events"]
    trace_session["final_outcome"] = {
        "status": status,
        "used_cache": used_cache,
        "used_fallback": any(
            event.get("route_index", 0) > 1
            and event.get("status") in {"success", "recovered"}
            for event in events
        ),
        "repair_strategy": repair_strategy,
        "result": _serialize_debug_payload(result),
        "error_payload": _serialize_debug_payload(error),
    }
    _write_debug_trace(trace_session)


def _debug_trace_has_events(trace_session: dict[str, Any] | None) -> bool:
    """判断当前 trace 是否已经记录过真实 provider 事件。"""

    if trace_session is None:
        return False
    return bool(trace_session.get("events"))


def _finalize_cache_recovered_debug_trace[StructuredResponseT: BaseModel](
    *,
    trace_session: dict[str, Any] | None,
    result: StructuredResponseT,
    repair_strategy: str | None,
) -> None:
    """在真实失败后被缓存恢复时落盘 trace。

    作用：
        纯缓存命中不生成调试 trace；但如果同一次高层调用中已有真实 provider
        失败事件，缓存恢复也必须写出 trace，避免日志中的 `debug_trace_path` 悬空。

    调用场景：
        路由循环中缓存命中分支返回前调用。
    """

    if not _debug_trace_has_events(trace_session):
        return
    _finalize_debug_trace(
        trace_session=trace_session,
        status="success",
        result=result.model_dump(mode="json"),
        error=None,
        repair_strategy=repair_strategy,
        used_cache=True,
    )


def _write_debug_trace(trace_session: dict[str, Any]) -> None:
    """以原子方式把调试 trace 写入磁盘。"""

    trace_path = trace_session["trace_path"]
    payload = {
        "metadata": trace_session["metadata"],
        "events": trace_session["events"],
        "final_outcome": trace_session["final_outcome"],
    }
    _write_json_payload(path=trace_path, payload=payload)


def _write_json_payload(*, path: Path, payload: dict[str, Any]) -> None:
    """把 JSON 负载以原子替换方式写入磁盘。"""

    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(f".{os.getpid()}.{time_ns()}.tmp")
    temp_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temp_path.replace(path)


def _serialize_debug_payload(payload: Any) -> Any:
    """将原始调试负载转换为稳定的 JSON 友好结构。"""

    if payload is None or isinstance(payload, str | int | float | bool):
        return payload
    if isinstance(payload, bytes):
        return {
            "type": "bytes",
            "byte_length": len(payload),
            "sha1": hashlib.sha1(payload).hexdigest(),
        }
    if isinstance(payload, Path):
        return str(payload)
    if isinstance(payload, BaseModel):
        return payload.model_dump(mode="json")
    if isinstance(payload, BaseMessage):
        return _serialize_base_message(payload)
    if isinstance(payload, Exception):
        serialized_error = {
            "type": type(payload).__name__,
            "message": str(payload),
        }
        llm_output = getattr(payload, "llm_output", None)
        if llm_output is not None:
            serialized_error["llm_output"] = _serialize_debug_payload(llm_output)
        return serialized_error
    if isinstance(payload, dict):
        return {
            str(key): _serialize_debug_payload(value)
            for key, value in payload.items()
        }
    if isinstance(payload, (list, tuple)):
        return [_serialize_debug_payload(item) for item in payload]
    return {
        "type": type(payload).__name__,
        "repr": repr(payload),
    }


def _extract_error_message(error: Exception) -> str:
    """提取适合直接写入日志的异常原因。

    作用：
        OpenAI SDK 异常的 `str(error)` 常包含完整包装对象；
        这里优先取上游 body 中的人类可读 message，便于排查 429/502 等原因。
    """

    body = getattr(error, "body", None)
    if isinstance(body, dict):
        message = body.get("message")
        if isinstance(message, str) and message.strip():
            return message.strip()
        nested_error = body.get("error")
        if isinstance(nested_error, dict):
            nested_message = nested_error.get("message")
            if isinstance(nested_message, str) and nested_message.strip():
                return nested_message.strip()
    return str(error)


def _extract_error_log_fields(error: Exception) -> dict[str, str]:
    """构造不会被日志摘要压缩的错误字段。

    作用：
        日志 formatter 会压缩超过 120 字符的字符串；这里把长错误归类为短标签，
        同时保留 `error_detail` 方便需要时查看完整上游原因。
    """

    detail = _extract_error_message(error)
    if "Proxy Read Timeout" in detail:
        return {
            "error_message": "Proxy Read Timeout",
            "error_detail": detail,
        }
    if len(detail) <= 120:
        return {"error_message": detail}
    return {
        "error_message": detail[:117] + "...",
        "error_detail": detail,
    }


def _serialize_base_message(message: BaseMessage) -> dict[str, Any]:
    """把 LangChain 消息对象转换为稳定 JSON。"""

    return {
        "message_type": type(message).__name__,
        "content": _serialize_debug_payload(message.content),
        "additional_kwargs": _serialize_debug_payload(message.additional_kwargs),
        "response_metadata": _serialize_debug_payload(getattr(message, "response_metadata", {})),
    }


def _build_cache_identity[StructuredResponseT: BaseModel](
    *,
    settings: AppSettings,
    schema: type[StructuredResponseT],
    operation_name: str,
    model_role: str,
    normalized_request: Any,
    route: ResolvedModelRoute | None = None,
) -> dict[str, Any]:
    """构造 request bucket 定位身份信息。

    作用：
        只把请求 bucket 的最小安全边界纳入缓存键，路由事实下沉到候选条目。

    调用场景：
        结构化 LLM 调用在读取或写入 bucket 文件前调用。
    """

    return {
        "cache_version": settings.llm_cache_version,
        "operation_name": operation_name,
        "schema_hash": _build_schema_hash(schema),
        "request": normalized_request,
    }


def _build_cache_bucket_payload[StructuredResponseT: BaseModel](
    *,
    settings: AppSettings,
    cache_key: str,
    operation_name: str,
    schema: type[StructuredResponseT],
    cache_identity: dict[str, Any],
    normalized_request: Any,
) -> dict[str, Any]:
    """构造 request bucket 文件的稳定外层负载。

    作用：
        保存 bucket 级定位事实，并为候选条目数组提供统一容器。

    调用场景：
        成功模型调用写入缓存前调用。
    """

    return {
        "cache_key": cache_key,
        "cache_version": settings.llm_cache_version,
        "operation_name": operation_name,
        "schema_name": schema.__name__,
        "schema_hash": cache_identity["schema_hash"],
        "request": normalized_request,
        "entries": [],
    }


def _build_cache_entry_payload[StructuredResponseT: BaseModel](
    *,
    schema: type[StructuredResponseT],
    model_role: str,
    route: ResolvedModelRoute,
    result: StructuredResponseT,
) -> dict[str, Any]:
    """构造单条候选缓存条目。

    作用：
        记录真实调用来源事实和响应内容，不写入任何运行时兼容策略。

    调用场景：
        成功模型调用写入 request bucket 时调用。
    """

    entry_identity = {
        "provider": route.provider,
        "model": route.model,
        "reasoning": route.reasoning,
        "model_role": model_role,
        "credential_source": route.credential_source,
        "base_url": route.base_url,
        "schema_hash": _build_schema_hash(schema),
    }
    return {
        "entry_key": _build_cache_key(entry_identity),
        "created_at_ns": time_ns(),
        "provider": route.provider,
        "model": route.model,
        "reasoning": route.reasoning,
        "model_role": model_role,
        "credential_source": route.credential_source,
        "base_url": route.base_url,
        "schema_name": schema.__name__,
        "schema_hash": entry_identity["schema_hash"],
        "response": result.model_dump(mode="json"),
    }


def _build_model_for_operation(
    *,
    model_factory: Callable[..., Any],
    settings: AppSettings,
    operation_name: str,
    route_override: ResolvedModelRoute | None = None,
) -> Any:
    """按调用操作名构造模型实例。

    作用：
        让模型工厂可以逐步升级为支持 `operation_name` 的新签名，
        同时兼容历史上只接收 `settings` 的旧工厂或测试桩对象。

    关键输入输出：
        输入为模型工厂、全局配置和当前操作名；
        输出为尚未附加 `with_structured_output()` 的模型实例。

    调用场景：
        `invoke_structured_output_with_cache()` 在发起真实模型调用前调用。
    """

    try:
        signature = inspect.signature(model_factory)
    except (TypeError, ValueError):
        signature = None

    if signature is not None:
        parameters = signature.parameters.values()
        accepts_operation_name = (
            "operation_name" in signature.parameters
            or any(item.kind == inspect.Parameter.VAR_KEYWORD for item in parameters)
        )
        accepts_route_override = (
            "route_override" in signature.parameters
            or any(item.kind == inspect.Parameter.VAR_KEYWORD for item in parameters)
        )
        if accepts_operation_name and accepts_route_override:
            return model_factory(
                settings,
                operation_name=operation_name,
                route_override=route_override,
            )
        if accepts_operation_name:
            return model_factory(settings, operation_name=operation_name)
        if accepts_route_override:
            return model_factory(settings, route_override=route_override)
    return model_factory(settings)


def _prepare_invoke_input_for_route(invoke_input: Any, *, route: ResolvedModelRoute) -> Any:
    """按 provider 协议规范化真实发送给模型的输入。

    作用：
        OpenAI 路由可以直接使用 Chat Completions 风格的 `image_url`；
        Gemini 原生路由则把内联 data URL 图片转换为 `media` 数据块，避免兼容网关
        把完整 data URL 当成待解码的 base64 文件引用。

    关键输入输出：
        输入为缓存层当前准备调用的通用 `invoke_input` 和解析后的路由；
        输出为仅面向该路由真实发送的输入对象。

    调用场景：
        provider 层在执行 `with_structured_output().invoke()` 或 OpenAI streaming
        fallback 之前调用。
    """

    if route.provider != "google_genai":
        return invoke_input
    return _convert_inline_data_urls_to_google_media_blocks(invoke_input)


def _convert_inline_data_urls_to_google_media_blocks(value: Any) -> Any:
    """把输入中的内联图片 data URL 转换为 Gemini media block。"""

    if isinstance(value, list):
        return [_convert_inline_data_urls_to_google_media_blocks(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_convert_inline_data_urls_to_google_media_blocks(item) for item in value)
    if isinstance(value, HumanMessage):
        return HumanMessage(
            content=_convert_inline_data_urls_to_google_media_blocks(value.content),
            additional_kwargs=value.additional_kwargs,
            response_metadata=value.response_metadata,
            name=value.name,
            id=value.id,
        )
    if isinstance(value, SystemMessage):
        return SystemMessage(
            content=_convert_inline_data_urls_to_google_media_blocks(value.content),
            additional_kwargs=value.additional_kwargs,
            response_metadata=value.response_metadata,
            name=value.name,
            id=value.id,
        )
    if isinstance(value, AIMessage):
        return AIMessage(
            content=_convert_inline_data_urls_to_google_media_blocks(value.content),
            additional_kwargs=value.additional_kwargs,
            response_metadata=value.response_metadata,
            name=value.name,
            id=value.id,
        )
    if isinstance(value, BaseMessage):
        return value.model_copy(
            update={"content": _convert_inline_data_urls_to_google_media_blocks(value.content)}
        )
    if isinstance(value, dict):
        media_part = _convert_image_part_to_google_media_block(value)
        if media_part is not None:
            return media_part
        copied = dict(value)
        if "content" in copied:
            copied["content"] = _convert_inline_data_urls_to_google_media_blocks(
                copied["content"]
            )
        return copied
    return value


def _convert_image_part_to_google_media_block(part: dict[str, Any]) -> dict[str, Any] | None:
    """把单个内联图片 part 转换为 Gemini media block。"""

    part_type = str(part.get("type", "")).strip().lower()
    if part_type not in {"image_url", "input_image"}:
        return None

    image_url_value = part.get("image_url")
    if isinstance(image_url_value, dict):
        image_url_value = image_url_value.get("url")
    if image_url_value is None:
        image_url_value = part.get("url")
    parsed_data_url = _parse_base64_data_url(str(image_url_value or ""))
    if parsed_data_url is None:
        return None

    mime_type, encoded_data = parsed_data_url
    media_part: dict[str, Any] = {
        "type": "media",
        "mime_type": mime_type,
        "data": encoded_data,
    }
    if "media_resolution" in part:
        media_part["media_resolution"] = part["media_resolution"]
    if "extras" in part:
        media_part["extras"] = part["extras"]
    return media_part


def _parse_base64_data_url(value: str) -> tuple[str, str] | None:
    """解析 `data:<mime>;base64,<payload>` 形式的内联资源。"""

    match = re.match(r"^data:([^;,]+);base64,(.*)$", value, flags=re.DOTALL)
    if match is None:
        return None
    return match.group(1), match.group(2)


def _build_schema_hash[StructuredResponseT: BaseModel](schema: type[StructuredResponseT]) -> str:
    """为结构化输出 schema 构造稳定指纹。"""

    schema_payload = json.dumps(
        schema.model_json_schema(),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha1(schema_payload.encode("utf-8")).hexdigest()


def _build_cache_key(cache_identity: dict[str, Any]) -> str:
    """根据缓存身份信息生成稳定键。"""

    serialized = json.dumps(
        cache_identity,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha1(serialized.encode("utf-8")).hexdigest()


def _build_cache_path(settings: AppSettings, operation_name: str, cache_key: str) -> Path:
    """根据操作名和缓存键定位缓存文件路径。"""

    operation_dir = _slugify_operation_name(operation_name)
    return (
        settings.cache_dir
        / settings.llm_cache_subdir
        / operation_dir
        / cache_key[:2]
        / f"{cache_key}.json"
    )


def _slugify_operation_name(operation_name: str) -> str:
    """把操作名转换成适合作为目录名的稳定字符串。"""

    normalized = re.sub(r"[^a-zA-Z0-9]+", "_", operation_name.strip().lower()).strip("_")
    return normalized or "default"


def _normalize_cache_value(value: Any, settings: AppSettings) -> Any:
    """把缓存输入归一化成可稳定序列化的 JSON 结构。"""

    if isinstance(value, str):
        return _normalize_prompt_text(value, settings)
    if isinstance(value, bytes):
        return {
            "byte_length": len(value),
            "sha1": hashlib.sha1(value).hexdigest(),
        }
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, BaseModel):
        return _normalize_cache_value(value.model_dump(mode="json"), settings)
    if isinstance(value, dict):
        return {
            str(key): _normalize_cache_value(item, settings)
            for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))
        }
    if isinstance(value, (list, tuple)):
        return [_normalize_cache_value(item, settings) for item in value]
    return value


def _count_images_in_invoke_input(invoke_input: Any) -> int:
    """统计本次请求输入中显式携带的图片 content part 数量。

    作用：
        为视觉 fallback 判断提供统一入口，避免业务层靠操作名或模型角色猜测是否真的带图。

    关键输入输出：
        输入为 `invoke_structured_output_with_cache()` 的原始 `invoke_input`；
        输出为识别到的图片 content part 数量。

    调用场景：
        结构化路由循环在决定是否允许进入 fallback、以及记录日志时调用。
    """

    if isinstance(invoke_input, str):
        return 0
    if isinstance(invoke_input, (list, tuple)):
        return sum(_count_images_in_message_input(item) for item in invoke_input)
    return _count_images_in_message_input(invoke_input)


def _count_images_in_message_input(message: Any) -> int:
    """统计单条消息对象中的图片数量。"""

    if isinstance(message, BaseMessage):
        return _count_images_in_message_content(message.content)
    if isinstance(message, dict):
        return _count_images_in_message_content(message.get("content"))
    if isinstance(message, list):
        return _count_images_in_message_content(message)
    return 0


def _count_images_in_message_content(content: Any) -> int:
    """递归统计消息 content 中的图片 part 数量。"""

    if isinstance(content, str):
        return 0
    if isinstance(content, dict):
        part_type = str(content.get("type", "")).strip().lower()
        if part_type in {"image_url", "input_image"}:
            return 1
        return _count_images_in_message_content(content.get("content"))
    if isinstance(content, (list, tuple)):
        return sum(_count_images_in_message_content(item) for item in content)
    return 0


def _estimate_request_payload_size_bytes(invoke_input: Any) -> int | None:
    """估算本次 provider 请求载荷大小。

    作用：
        把 LangChain 消息输入转换成 JSON 友好结构后计算 UTF-8 字节数，
        为超时和网关截断问题提供可直接观察的请求体量指标。

    关键输入输出：
        输入为原始 `invoke_input`；
        输出为紧凑 JSON 序列化后的字节数，若遇到不可序列化对象则返回 `None`。

    调用场景：
        结构化调用入口在真实 provider 请求前记录请求观测日志时调用。
    """

    try:
        serialized = json.dumps(
            _serialize_debug_payload(invoke_input),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
    except (TypeError, ValueError):
        return None
    return len(serialized.encode("utf-8"))


def _format_size_mb(size_bytes: int | None) -> float | None:
    """把字节数转换为 MB，便于在结构化日志里快速阅读。"""

    if size_bytes is None:
        return None
    return round(size_bytes / (1024 * 1024), 6)


def _should_pretransform_image_request(
    *,
    image_count: int,
    request_payload_size_bytes: int | None,
) -> bool:
    """判断是否应在首次 provider 调用前直接执行图片拼图压缩。

    作用：
        用 25MB 请求体阈值拦截明显过大的多图请求，避免先发一次高风险原始请求。

    关键输入输出：
        输入为图片数量和请求体估算字节数；输出为是否触发预调用压缩。

    调用场景：
        `invoke_structured_output_with_cache()` 在构造缓存身份和 trace 前调用。
    """

    return (
        image_count > 0
        and request_payload_size_bytes is not None
        and request_payload_size_bytes > IMAGE_COLLAGE_DIRECT_PAYLOAD_THRESHOLD_BYTES
    )


def _should_retry_with_image_collage(
    *,
    image_count: int,
    error: Exception,
    already_transformed: bool,
) -> bool:
    """判断路由失败后是否应做一次同路由拼图压缩重试。

    作用：
        只对超过 10 张图片的原始请求、且失败属于可恢复上游故障时触发，
        避免 schema/业务校验错误被误重试。

    关键输入输出：
        输入为原始图片数量、异常和是否已经拼图压缩；输出为是否允许 retry。

    调用场景：
        单条路由 structured 调用失败后，在 route fallback 前调用。
    """

    return (
        not already_transformed
        and image_count > IMAGE_COLLAGE_RETRY_IMAGE_COUNT_THRESHOLD
        and _is_recoverable_upstream_error(error)
    )


def _build_transformed_cache_input_payload(
    cache_input_payload: dict[str, Any],
    *,
    transform_result: ImageCollageTransformResult,
    transformed_invoke_input: Any,
) -> dict[str, Any]:
    """构造拼图压缩请求专用缓存 payload。

    作用：
        在不改变业务调用方传入对象的前提下，把实际发送请求和变换元数据纳入缓存身份。

    关键输入输出：
        输入为原业务缓存 payload、变换结果和变换后调用输入；
        输出为新增 `image_transform` 与 `transformed_invoke_input` 的 payload。

    调用场景：
        预调用压缩和失败后压缩 retry 构造缓存身份前调用。
    """

    return {
        **cache_input_payload,
        "image_transform": transform_result.metadata,
        "transformed_invoke_input": transformed_invoke_input,
    }


def _build_image_transform_metadata(
    *,
    transform_result: ImageCollageTransformResult,
    original_request_payload_size_bytes: int | None,
    transformed_request_payload_size_bytes: int | None,
) -> dict[str, Any]:
    """构造可写入日志和 trace 的图片变换元数据。"""

    return {
        **transform_result.metadata,
        "original_request_payload_size_bytes": original_request_payload_size_bytes,
        "original_request_payload_size_mb": _format_size_mb(original_request_payload_size_bytes),
        "transformed_request_payload_size_bytes": transformed_request_payload_size_bytes,
        "transformed_request_payload_size_mb": _format_size_mb(
            transformed_request_payload_size_bytes
        ),
    }


def _try_image_collage_retry_after_route_failure[StructuredResponseT: BaseModel](
    *,
    settings: AppSettings,
    schema: type[StructuredResponseT],
    model_factory: Callable[..., Any],
    original_invoke_input: Any,
    original_cache_input_payload: dict[str, Any],
    operation_name: str,
    model_role: str,
    route: ResolvedModelRoute,
    route_index: int,
    route_count: int,
    error: Exception,
    response_validator: Callable[[StructuredResponseT], None] | None,
    trace_session: dict[str, Any] | None,
    original_image_count: int,
    original_request_payload_size_bytes: int | None,
    original_request_payload_size_mb: float | None,
) -> StructuredResponseT | None:
    """在多图上游失败后执行一次同路由拼图压缩重试。

    作用：
        把超过 10 张图片的原始请求压缩成拼图请求，并在同一路由上再试一次。

    关键输入输出：
        输入为原始请求、当前路由、原始异常和 trace 会话；
        成功时输出结构化响应，未触发或未恢复时返回 `None`。

    调用场景：
        单条 provider route 原始 structured 调用失败，且 route fallback 尚未发生前调用。
    """

    if not _should_retry_with_image_collage(
        image_count=original_image_count,
        error=error,
        already_transformed=(
            trace_session is not None
            and trace_session.get("metadata", {}).get("image_transform") is not None
        ),
    ):
        return None

    try:
        transform_result = transform_invoke_input_to_image_collages(
            original_invoke_input,
            trigger_reason="retry_after_route_failure",
        )
    except ImageCollageTransformError as transform_error:
        logger.warning(
            "Image collage retry preparation failed",
            operation_name=operation_name,
            model_role=model_role,
            provider=route.provider,
            model=route.model,
            image_count=original_image_count,
            error_type=type(transform_error).__name__,
            error_message=str(transform_error),
            debug_trace_path=_get_debug_trace_path(trace_session),
        )
        _append_prebuilt_debug_trace_event(
            trace_session=trace_session,
            event={
                "stage": "image_collage_retry_prepare",
                "status": "error",
                "provider": route.provider,
                "model": route.model,
                "credential_source": route.credential_source,
                "route_index": route_index,
                "route_count": route_count,
                "error_payload": _serialize_debug_payload(transform_error),
                "repair_strategy": "image_collage_retry",
            },
        )
        return None

    transformed_invoke_input = transform_result.invoke_input
    transformed_payload_size_bytes = _estimate_request_payload_size_bytes(transformed_invoke_input)
    image_transform = _build_image_transform_metadata(
        transform_result=transform_result,
        original_request_payload_size_bytes=original_request_payload_size_bytes,
        transformed_request_payload_size_bytes=transformed_payload_size_bytes,
    )
    transformed_cache_payload = _build_transformed_cache_input_payload(
        original_cache_input_payload,
        transform_result=transform_result,
        transformed_invoke_input=transformed_invoke_input,
    )
    normalized_request = _normalize_cache_value(transformed_cache_payload, settings)
    cache_identity = _build_cache_identity(
        settings=settings,
        schema=schema,
        operation_name=operation_name,
        model_role=model_role,
        normalized_request=normalized_request,
        route=route,
    )
    cache_key = _build_cache_key(cache_identity)
    cache_path = _build_cache_path(settings, operation_name, cache_key)

    logger.warning(
        "Retrying structured model request with compressed image collages",
        operation_name=operation_name,
        model_role=model_role,
        provider=route.provider,
        model=route.model,
        route_index=route_index,
        route_count=route_count,
        original_image_count=original_image_count,
        collage_image_count=transform_result.collage_image_count,
        request_payload_size_bytes=original_request_payload_size_bytes,
        request_payload_size_mb=original_request_payload_size_mb,
        transformed_request_payload_size_bytes=transformed_payload_size_bytes,
        transformed_request_payload_size_mb=_format_size_mb(transformed_payload_size_bytes),
        debug_trace_path=_get_debug_trace_path(trace_session),
    )

    start_ts = perf_counter()
    retry_raw_model = _build_model_for_operation(
        model_factory=model_factory,
        settings=settings,
        operation_name=operation_name,
        route_override=route,
    )
    structured_output_strategy = _resolve_openai_structured_output_strategy(
        settings=settings,
        route=route,
        invoke_input=transformed_invoke_input,
    )
    provider_invoke_input = _prepare_invoke_input_for_route(
        transformed_invoke_input,
        route=route,
    )
    try:
        if structured_output_strategy == "streaming":
            retry_result, raw_response_payload = _invoke_openai_structured_output_via_stream(
                settings=settings,
                schema=schema,
                invoke_input=provider_invoke_input,
                operation_name=operation_name,
                route=route,
            )
        else:
            retry_raw_response = retry_raw_model.with_structured_output(
                schema,
                **_build_structured_output_kwargs_for_route(route),
            ).invoke(provider_invoke_input)
            raw_response_payload = retry_raw_response
            retry_result = schema.model_validate(retry_raw_response)
    except Exception as retry_error:
        _append_debug_trace_event(
            trace_session=trace_session,
            stage="image_collage_retry",
            status="error",
            request_payload=provider_invoke_input,
            error=retry_error,
            route=route,
            route_index=route_index,
            route_count=route_count,
            duration_ms=round((perf_counter() - start_ts) * 1000, 2),
            structured_output_strategy=structured_output_strategy,
            repair_strategy="image_collage_retry",
            image_transform=image_transform,
        )
        logger.warning(
            "Image collage retry failed",
            operation_name=operation_name,
            model_role=model_role,
            provider=route.provider,
            model=route.model,
            route_index=route_index,
            route_count=route_count,
            error_type=type(retry_error).__name__,
            error_message=_extract_error_message(retry_error),
            original_image_count=original_image_count,
            collage_image_count=transform_result.collage_image_count,
            debug_trace_path=_get_debug_trace_path(trace_session),
        )
        return None

    _append_debug_trace_event(
        trace_session=trace_session,
        stage="image_collage_retry",
        status="recovered",
        request_payload=provider_invoke_input,
        raw_response_payload=raw_response_payload,
        route=route,
        route_index=route_index,
        route_count=route_count,
        duration_ms=round((perf_counter() - start_ts) * 1000, 2),
        structured_output_strategy=structured_output_strategy,
        repair_strategy="image_collage_retry",
        image_transform=image_transform,
    )
    return _persist_successful_result(
        settings=settings,
        result=retry_result,
        operation_name=operation_name,
        model_role=model_role,
        schema=schema,
        route=route,
        route_index=route_index,
        route_count=route_count,
        cache_path=cache_path,
        cache_key=cache_key,
        cache_identity=cache_identity,
        normalized_request=normalized_request,
        response_validator=response_validator,
        trace_session=trace_session,
        repair_strategy="image_collage_retry",
    )


def _is_recoverable_upstream_error(error: Exception) -> bool:
    """判断异常是否属于允许进入 fallback 的上游故障。

    作用：
        把兼容网关常见的 5xx、429、连接错误、超时和坏网关文本特征统一归类为可恢复错误，
        同时避免把本地 schema/validator/参数问题误判成可重试故障。

    调用场景：
        带图请求决定是否从主路由切换到 fallback 路由时调用。
    """

    if isinstance(error, APITimeoutError | APIConnectionError):
        return True
    if isinstance(error, APIStatusError):
        return error.status_code >= 500 or error.status_code in {408, 409, 429}
    if isinstance(error, TimeoutError):
        return True

    error_text = str(error).strip().lower()
    if not error_text:
        return False
    recoverable_fragments = (
        "bad gateway",
        "gateway timeout",
        "incomplete chunked read",
        "peer closed connection",
        "timed out",
        "timeout",
        "connection error",
        "temporarily unavailable",
        "host error",
        "bad_response_status_code",
        "convert_request_failed",
        "no available channel",
        "upstream",
    )
    return any(fragment in error_text for fragment in recoverable_fragments)


def _should_continue_to_next_route(
    *,
    invoke_input: Any,
    image_count: int,
    error: Exception,
    current_route: ResolvedModelRoute,
    next_route: ResolvedModelRoute,
) -> bool:
    """判断当前失败后是否应继续尝试下一条路由。

    作用：
        在保持历史非带图 route-chain 行为的同时，把“带图请求自动切到稳定 GPT 路由”
        收敛为显式 fallback 路由 + 可恢复上游故障两类条件共同满足。

    调用场景：
        `invoke_structured_output_with_cache()` 在单条路由失败、且同路由修复策略都未命中后调用。
    """

    if image_count <= 0:
        return True
    if current_route.credential_source == "fallback":
        return False
    if next_route.credential_source != "fallback":
        return False
    return _is_recoverable_upstream_error(error)


def _normalize_prompt_text(prompt_text: str, settings: AppSettings) -> str:
    """按配置选择是否压缩 prompt 中的空白字符。"""

    if not settings.llm_cache_minify_prompt_whitespace:
        return prompt_text
    # 这里仅用于缓存键归一化，避免等价的空白差异击穿缓存。
    return " ".join(prompt_text.split())


def _try_google_genai_local_structured_repair[StructuredResponseT: BaseModel](
    *,
    schema: type[StructuredResponseT],
    invoke_input: Any,
    operation_name: str,
    route: ResolvedModelRoute,
    error: Exception,
    raw_model: Any | None,
    route_index: int,
    route_count: int,
) -> tuple[StructuredResponseT | None, dict[str, Any] | None]:
    """在 Gemini 结构化解析失败后尝试本地轻量修复。

    作用：
        针对 Gemini 原生协议常见的 fenced JSON、顶层数组、
        顶层单对象和 `thinking + text` 多段内容包装做轻量归一化，
        尽量在 provider 层直接恢复结构化对象，避免业务层被迫感知 provider 差异。

    关键输入输出：
        输入为 schema、原始调用参数、当前路由、异常对象和可选原始模型实例；
        成功时输出通过 `schema` 校验后的结构化对象，否则返回 `None`。

    调用场景：
        `invoke_structured_output_with_cache()` 在 Gemini 路由抛出
        `OutputParserException` 且 OpenAI 专用 fallback 不适用时调用。
    """

    if not _should_try_google_genai_local_structured_repair(route=route, error=error):
        return None, None

    repaired_from_error = _try_model_validate_from_google_genai_payload(
        schema=schema,
        raw_payload=getattr(error, "llm_output", None),
    )
    if repaired_from_error is not None:
        logger.info(
            "Recovered structured output from Gemini parser exception payload",
            operation_name=operation_name,
            provider=route.provider,
            model=route.model,
            repair_source="exception_llm_output",
        )
        return repaired_from_error, {
            "stage": "google_local_exception_repair",
            "status": "recovered",
            "provider": route.provider,
            "model": route.model,
            "credential_source": route.credential_source,
            "route_index": route_index,
            "route_count": route_count,
            "request_payload": _serialize_debug_payload(invoke_input),
            "raw_response_payload": _serialize_debug_payload(getattr(error, "llm_output", None)),
            "repair_strategy": "google_local_json_repair",
        }

    if getattr(error, "llm_output", None) is not None:
        return None, None

    if raw_model is None:
        return None, None

    try:
        raw_response = raw_model.invoke(invoke_input)
    except Exception as raw_error:
        logger.warning(
            "Gemini local structured repair raw invoke failed",
            operation_name=operation_name,
            provider=route.provider,
            model=route.model,
            error_type=type(raw_error).__name__,
        )
        return None, {
            "stage": "google_raw_invoke_repair",
            "status": "error",
            "provider": route.provider,
            "model": route.model,
            "credential_source": route.credential_source,
            "route_index": route_index,
            "route_count": route_count,
            "request_payload": _serialize_debug_payload(invoke_input),
            "error_payload": _serialize_debug_payload(raw_error),
            "repair_strategy": "google_local_json_repair",
        }

    repaired_from_raw_response = _try_model_validate_from_google_genai_payload(
        schema=schema,
        raw_payload=raw_response,
    )
    if repaired_from_raw_response is not None:
        logger.info(
            "Recovered structured output from Gemini raw invoke response",
            operation_name=operation_name,
            provider=route.provider,
            model=route.model,
            repair_source="raw_invoke_response",
        )
        return repaired_from_raw_response, {
            "stage": "google_raw_invoke_repair",
            "status": "recovered",
            "provider": route.provider,
            "model": route.model,
            "credential_source": route.credential_source,
            "route_index": route_index,
            "route_count": route_count,
            "request_payload": _serialize_debug_payload(invoke_input),
            "raw_response_payload": _serialize_debug_payload(raw_response),
            "repair_strategy": "google_local_json_repair",
        }
    return None, {
        "stage": "google_raw_invoke_repair",
        "status": "error",
        "provider": route.provider,
        "model": route.model,
        "credential_source": route.credential_source,
        "route_index": route_index,
        "route_count": route_count,
        "request_payload": _serialize_debug_payload(invoke_input),
        "raw_response_payload": _serialize_debug_payload(raw_response),
        "repair_strategy": "google_local_json_repair",
    }


def _try_google_genai_retry_recovery_after_first_failure[StructuredResponseT: BaseModel](
    *,
    settings: AppSettings,
    schema: type[StructuredResponseT],
    model_factory: Callable[..., Any],
    invoke_input: Any,
    operation_name: str,
    route: ResolvedModelRoute,
    route_index: int,
    route_count: int,
) -> tuple[StructuredResponseT | None, str | None, Exception | None, list[dict[str, Any]]]:
    """在首次 structured 失败后再做一次 Gemini 受控恢复尝试。

    作用：
        针对 `within_period_composition` 这类 Gemini 偶发偏离结构化输出的场景，
        在首次失败且轻量 JSON 修复未命中后，再补一次真实 structured 调用。
        若第二次仍失败且返回的是 Markdown 正文，则降级为单 section 结构。

    关键输入输出：
        输入为全局配置、schema、模型工厂、原始调用参数、操作名和当前路由；
        输出依次为恢复后的结构化结果、命中的恢复策略名和需要继续向外抛出的最终异常。

    调用场景：
        `invoke_structured_output_with_cache()` 在 Gemini 首次 structured 调用失败后调用。
    """

    if not _should_try_google_genai_second_structured_attempt(
        schema=schema,
        operation_name=operation_name,
        route=route,
    ):
        return None, None, None, []

    retry_raw_model = None
    trace_events: list[dict[str, Any]] = []
    try:
        retry_raw_model = _build_model_for_operation(
            model_factory=model_factory,
            settings=settings,
            operation_name=operation_name,
            route_override=route,
        )
        retry_raw_response = retry_raw_model.with_structured_output(schema).invoke(invoke_input)
        retry_result = schema.model_validate(retry_raw_response)
        trace_events.append(
            {
                "stage": "google_second_structured_attempt",
                "status": "recovered",
                "provider": route.provider,
                "model": route.model,
                "credential_source": route.credential_source,
                "route_index": route_index,
                "route_count": route_count,
                "request_payload": _serialize_debug_payload(invoke_input),
                "raw_response_payload": _serialize_debug_payload(retry_raw_response),
                "repair_strategy": "google_structured_retry_success",
            }
        )
        return retry_result, "google_structured_retry_success", None, trace_events
    except Exception as retry_error:
        trace_events.append(
            {
                "stage": "google_second_structured_attempt",
                "status": "error",
                "provider": route.provider,
                "model": route.model,
                "credential_source": route.credential_source,
                "route_index": route_index,
                "route_count": route_count,
                "request_payload": _serialize_debug_payload(invoke_input),
                "error_payload": _serialize_debug_payload(retry_error),
            }
        )
        logger.info(
            "Gemini second structured attempt failed",
            operation_name=operation_name,
            provider=route.provider,
            model=route.model,
            error_type=type(retry_error).__name__,
        )
        retry_local_repair_result, retry_local_trace_event = (
            _try_google_genai_local_structured_repair(
            schema=schema,
            invoke_input=invoke_input,
            operation_name=operation_name,
            route=route,
            error=retry_error,
            raw_model=retry_raw_model,
            route_index=route_index,
            route_count=route_count,
            )
        )
        if retry_local_trace_event is not None:
            trace_events.append(retry_local_trace_event)
        if retry_local_repair_result is not None:
            return (
                retry_local_repair_result,
                "google_local_json_repair_after_retry2",
                None,
                trace_events,
            )

        retry_markdown_fallback_result = _try_google_genai_markdown_single_section_fallback(
            schema=schema,
            operation_name=operation_name,
            route=route,
            error=retry_error,
        )
        if retry_markdown_fallback_result is not None:
            trace_events.append(
                {
                    "stage": "google_markdown_single_section_fallback",
                    "status": "recovered",
                    "provider": route.provider,
                    "model": route.model,
                    "credential_source": route.credential_source,
                    "route_index": route_index,
                    "route_count": route_count,
                    "request_payload": _serialize_debug_payload(invoke_input),
                    "raw_response_payload": _serialize_debug_payload(
                        getattr(retry_error, "llm_output", None)
                    ),
                    "repair_strategy": "google_markdown_single_section_after_retry2",
                }
            )
            return (
                retry_markdown_fallback_result,
                "google_markdown_single_section_after_retry2",
                None,
                trace_events,
            )
        return None, None, retry_error, trace_events


def _should_try_google_genai_second_structured_attempt[StructuredResponseT: BaseModel](
    *,
    schema: type[StructuredResponseT],
    operation_name: str,
    route: ResolvedModelRoute,
) -> bool:
    """判断是否应执行 Gemini 第二次 structured 尝试。"""

    return (
        route.provider == "google_genai"
        and operation_name == "within_period_composition"
        and _get_single_list_field_name(schema) == "sections"
    )


def _should_try_google_genai_local_structured_repair(
    *,
    route: ResolvedModelRoute,
    error: Exception,
) -> bool:
    """判断是否应启用 provider 本地 JSON 修复。

    作用：
        Gemini 和 OpenAI-compatible 路由都可能在异常中带回 fenced JSON 文本；
        当文本中混有 LaTeX 反斜杠时，LangChain parser 会先于 Pydantic 失败。

    关键输入输出：
        输入为当前路由和异常；输出为是否允许尝试从异常负载中恢复结构化对象。

    调用场景：
        结构化调用失败后，在切换路由或向外抛错前调用。
    """

    if not isinstance(error, OutputParserException):
        return False
    if route.provider == "google_genai":
        return True
    return route.provider == "openai" and getattr(error, "llm_output", None) is not None


def _try_google_genai_markdown_single_section_fallback[StructuredResponseT: BaseModel](
    *,
    schema: type[StructuredResponseT],
    operation_name: str,
    route: ResolvedModelRoute,
    error: Exception,
) -> StructuredResponseT | None:
    """把 Gemini 返回的 Markdown 正文降级为单 section 结构。

    作用：
        当 `within_period_composition` 的第二次 structured 尝试仍失败，但异常里的
        `llm_output` 已经是一篇可直接消费的 Markdown 正文时，保守地把整篇正文
        包装成单个 section，尽量保住内容与 cite。

    关键输入输出：
        输入为目标 schema、操作名、当前路由和第二次 structured 失败异常；
        成功时输出通过 schema 校验的单 section 对象，否则返回 `None`。

    调用场景：
        Gemini 第二次 structured 尝试失败且轻量 JSON 修复未命中后调用。
    """

    if not _should_try_google_genai_markdown_single_section_fallback(
        schema=schema,
        operation_name=operation_name,
        route=route,
        error=error,
    ):
        return None

    raw_markdown = _extract_google_genai_repair_payload(getattr(error, "llm_output", None))
    if not isinstance(raw_markdown, str):
        return None

    normalized_markdown = raw_markdown.strip()
    if not normalized_markdown:
        return None
    if _looks_like_json_document(normalized_markdown):
        return None
    if not _looks_like_markdown_document(normalized_markdown):
        return None

    try:
        return schema.model_validate(
            _wrap_payload_for_single_list_field_schema(
                schema,
                {"content": normalized_markdown},
            )
        )
    except ValidationError:
        return None


def _should_try_google_genai_markdown_single_section_fallback[StructuredResponseT: BaseModel](
    *,
    schema: type[StructuredResponseT],
    operation_name: str,
    route: ResolvedModelRoute,
    error: Exception,
) -> bool:
    """判断是否应启用 Gemini Markdown 单 section 降级。"""

    return (
        route.provider == "google_genai"
        and operation_name == "within_period_composition"
        and isinstance(error, OutputParserException)
        and _get_single_list_field_name(schema) == "sections"
    )


def _looks_like_json_document(text: str) -> bool:
    """判断字符串是否已经是可解析的 JSON 文本。"""

    stripped = text.strip()
    if not stripped:
        return False

    unfenced = _strip_optional_json_code_fence(stripped)
    if not unfenced or unfenced[0] not in "[{":
        return False
    try:
        json.loads(unfenced)
    except json.JSONDecodeError:
        return False
    return True


def _looks_like_markdown_document(text: str) -> bool:
    """判断字符串是否像一篇可直接消费的 Markdown 正文。"""

    stripped = text.strip()
    if not stripped:
        return False

    markdown_patterns = (
        r"(?m)^\s{0,3}#{1,6}\s+\S",
        r"(?m)^\s{0,3}(?:[-*+]\s+\S|\d+\.\s+\S)",
        r"(?m)^\s{0,3}>\s+\S",
        r"```",
        r"\[cite:[^\]]+\]",
        r"\n\s*\n",
    )
    return any(re.search(pattern, stripped) for pattern in markdown_patterns)


def _try_model_validate_from_google_genai_payload[StructuredResponseT: BaseModel](
    *,
    schema: type[StructuredResponseT],
    raw_payload: Any,
) -> StructuredResponseT | None:
    """从 Gemini 原始负载中提取可校验的结构化对象。

    作用：
        统一处理 Gemini 可能返回的 `AIMessage.content` 多段内容、
        fenced JSON 和顶层数组/单对象包装，产出适合 `schema` 校验的候选载荷。

    关键输入输出：
        输入为目标 schema 和任意原始负载；
        成功时输出 `schema` 对象，否则返回 `None`。

    调用场景：
        Gemini 本地修复逻辑会先后对异常中的 `llm_output` 和原始 `invoke()` 结果调用。
    """

    for candidate in _build_google_genai_repair_candidates(schema=schema, raw_payload=raw_payload):
        try:
            return schema.model_validate(candidate)
        except ValidationError:
            continue
    return None


def _build_google_genai_repair_candidates[StructuredResponseT: BaseModel](
    *,
    schema: type[StructuredResponseT],
    raw_payload: Any,
) -> list[Any]:
    """构造 Gemini 本地修复的候选负载列表。"""

    normalized_payload = _extract_google_genai_repair_payload(raw_payload)
    if normalized_payload is None:
        return []

    if isinstance(normalized_payload, (dict, list)):
        return [_wrap_payload_for_single_list_field_schema(schema, normalized_payload)]

    if not isinstance(normalized_payload, str):
        return []

    stripped = normalized_payload.strip()
    if not stripped:
        return []
    unfenced = _strip_optional_json_code_fence(stripped)
    try:
        parsed_payload = json.loads(unfenced)
    except json.JSONDecodeError:
        repaired_unfenced = _escape_invalid_json_backslash_escapes(unfenced)
        if repaired_unfenced == unfenced:
            return []
        try:
            parsed_payload = json.loads(repaired_unfenced)
        except json.JSONDecodeError:
            return []
    return [_wrap_payload_for_single_list_field_schema(schema, parsed_payload)]


def _escape_invalid_json_backslash_escapes(text: str) -> str:
    r"""把 JSON 字符串中的非法反斜杠转义修正为字面量反斜杠。

    作用：
        LLM 偶尔会在 JSON 字符串正文中直接输出 LaTeX 片段，如 `\ge` 或 `\bar`。
        这些对 Markdown/LaTeX 是合理文本，但对 JSON 属于非法 escape，需要在
        本地解析前改成 `\\ge`、`\\bar` 这样的字面量。

    关键输入输出：
        输入为去掉 code fence 后的 JSON 文本；输出为仅修复非法反斜杠的 JSON 文本。

    调用场景：
        本地 structured output 修复在 `json.loads()` 首次失败后调用。
    """

    valid_escape_chars = {'"', "\\", "/", "b", "f", "n", "r", "t", "u"}
    repaired_parts: list[str] = []
    changed = False
    index = 0
    while index < len(text):
        char = text[index]
        if char != "\\":
            repaired_parts.append(char)
            index += 1
            continue

        next_char = text[index + 1] if index + 1 < len(text) else ""
        if _looks_like_latex_command_escape(text, index):
            repaired_parts.append("\\\\")
            changed = True
            index += 1
        elif next_char in valid_escape_chars:
            repaired_parts.append(char)
            repaired_parts.append(next_char)
            index += 2
        else:
            # JSON 只允许固定 escape 集合；LaTeX 命令应保留为正文中的反斜杠。
            repaired_parts.append("\\\\")
            changed = True
            index += 1

    if not changed:
        return text
    return "".join(repaired_parts)


def _looks_like_latex_command_escape(text: str, slash_index: int) -> bool:
    r"""判断当前位置的反斜杠是否更像 LaTeX 命令而不是真正 JSON escape。

    作用：
        JSON 允许 `\b`、`\f`、`\n` 等单字符 escape，但 LaTeX 命令经常以这些
        字母开头，例如 `\bar`、`\frac`、`\nabla`。如果不在解析前修复，
        `json.loads()` 会把它们误读成退格、换页或换行。

    关键输入输出：
        输入为完整 JSON 文本和反斜杠位置；输出为是否应把该反斜杠当字面量保留。

    调用场景：
        `_escape_invalid_json_backslash_escapes()` 扫描模型返回文本时调用。
    """

    command_start = slash_index + 1
    if command_start >= len(text) or not text[command_start].isalpha():
        return False

    command_end = command_start
    while command_end < len(text) and text[command_end].isalpha():
        command_end += 1
    command = text[command_start:command_end]

    # 单字符命令与 JSON 原生 escape 无法可靠区分，保守交给 JSON parser。
    return len(command) > 1


def _extract_google_genai_repair_payload(raw_payload: Any) -> Any | None:
    """把 Gemini 原始响应提取为可进一步修复的核心负载。

    作用：
        忽略 `thinking` 等非结构化片段，只保留真正承载 JSON 文本的部分；
        如果输入已经是数组或字典，则直接保留。

    关键输入输出：
        输入为异常对象里的 `llm_output`、`AIMessage` 或 `invoke()` 结果；
        输出为字符串、数组、字典或 `None`。

    调用场景：
        `_build_google_genai_repair_candidates()` 在构造本地修复候选时调用。
    """

    if raw_payload is None:
        return None
    if isinstance(raw_payload, AIMessage):
        return _extract_google_genai_repair_payload(raw_payload.content)
    if isinstance(raw_payload, BaseMessage):
        return _extract_google_genai_repair_payload(raw_payload.content)
    if isinstance(raw_payload, str):
        return raw_payload
    if isinstance(raw_payload, dict):
        return raw_payload
    if isinstance(raw_payload, list):
        if _looks_like_google_genai_content_parts(raw_payload):
            text_parts = [
                item.get("text", "")
                for item in raw_payload
                if isinstance(item, dict) and item.get("type") == "text"
            ]
            joined_text = "\n".join(part.strip() for part in text_parts if part and part.strip())
            return joined_text or None
        return raw_payload
    return None


def _looks_like_google_genai_content_parts(payload: list[Any]) -> bool:
    """判断列表是否像 Gemini `AIMessage.content` 的多段内容结构。"""

    return any(
        isinstance(item, dict) and item.get("type") in {"text", "thinking"}
        for item in payload
    )


def _strip_optional_json_code_fence(text: str) -> str:
    """去掉 Gemini 常见的 ```json fenced block 包装。"""

    fenced_match = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    if fenced_match:
        return fenced_match.group(1).strip()
    return text


def _wrap_payload_for_single_list_field_schema[StructuredResponseT: BaseModel](
    schema: type[StructuredResponseT],
    payload: Any,
) -> Any:
    """为“单 list 字段 schema”补齐顶层包装。

    作用：
        兼容 Gemini 把目标结构化结果直接返回成顶层数组，
        或把单个 item 直接返回成顶层对象的情况。

    关键输入输出：
        输入为目标 schema 和任意 JSON 载荷；
        若 schema 只包含一个列表字段，则必要时自动包装成该字段对应的顶层对象。

    调用场景：
        Gemini 本地修复在 `json.loads(...)` 之后调用。
    """

    field_name = _get_single_list_field_name(schema)
    if field_name is None:
        return payload

    if isinstance(payload, list):
        return {field_name: payload}
    if isinstance(payload, dict):
        if field_name in payload:
            return payload
        return {field_name: [payload]}
    return payload


def _get_single_list_field_name[StructuredResponseT: BaseModel](
    schema: type[StructuredResponseT],
) -> str | None:
    """返回 schema 中唯一的顶层 list 字段名。"""

    if len(schema.model_fields) != 1:
        return None

    field_name, field_info = next(iter(schema.model_fields.items()))
    if get_origin(field_info.annotation) is not list:
        return None
    return field_name


def _try_openai_streaming_structured_fallback[StructuredResponseT: BaseModel](
    *,
    settings: AppSettings,
    schema: type[StructuredResponseT],
    invoke_input: Any,
    operation_name: str,
    route: ResolvedModelRoute,
    error: Exception,
    structured_output_strategy: str,
    route_index: int,
    route_count: int,
) -> tuple[StructuredResponseT | None, dict[str, Any] | None]:
    """在原生 structured output 解析失败后尝试 OpenAI 流式兼容模式。

    作用：
        针对 OpenAI-compatible 网关“流里有文本，但最终 completed body 缺少 `parsed` /
        `output`”的问题，退回到 `responses.create(stream=True)` 自行拼接 JSON 文本。

    关键输入输出：
        输入为全局配置、schema、原始调用参数、操作名、路由和原始异常；
        成功时输出通过本地 Pydantic 校验后的结构化结果，否则返回 `None`。

    调用场景：
        `invoke_structured_output_with_cache()` 的原生 structured output 调用失败后调用。
    """

    if not _should_try_openai_streaming_structured_fallback(
        settings=settings,
        route=route,
        invoke_input=invoke_input,
        error=error,
        structured_output_strategy=structured_output_strategy,
    ):
        return None, None

    try:
        result, raw_text = _invoke_openai_structured_output_via_stream(
            settings=settings,
            schema=schema,
            invoke_input=invoke_input,
            operation_name=operation_name,
            route=route,
        )
        return result, {
            "stage": "openai_streaming_fallback",
            "status": "recovered",
            "provider": route.provider,
            "model": route.model,
            "credential_source": route.credential_source,
            "route_index": route_index,
            "route_count": route_count,
            "request_payload": _serialize_debug_payload(invoke_input),
            "raw_response_payload": _serialize_debug_payload(raw_text),
            "repair_strategy": "openai_streaming_fallback",
        }
    except Exception as fallback_error:
        logger.warning(
            "OpenAI streaming structured fallback failed",
            operation_name=operation_name,
            provider=route.provider,
            model=route.model,
            error_type=type(fallback_error).__name__,
            error=str(fallback_error),
        )
        return None, {
            "stage": "openai_streaming_fallback",
            "status": "error",
            "provider": route.provider,
            "model": route.model,
            "credential_source": route.credential_source,
            "route_index": route_index,
            "route_count": route_count,
            "request_payload": _serialize_debug_payload(invoke_input),
            "error_payload": _serialize_debug_payload(fallback_error),
            "repair_strategy": "openai_streaming_fallback",
        }


def _should_try_openai_streaming_structured_fallback(
    *,
    settings: AppSettings,
    route: ResolvedModelRoute,
    invoke_input: Any,
    error: Exception,
    structured_output_strategy: str,
) -> bool:
    """判断是否应启用 OpenAI 流式 structured fallback。"""

    if structured_output_strategy != "fallback":
        return False
    if not settings.llm_openai_streaming_structured_fallback:
        return False
    if route.provider != "openai":
        return False
    if not settings.llm_openai_use_responses_api:
        return False
    if not _supports_openai_streaming_structured_input(invoke_input):
        return False
    if isinstance(error, APIStatusError) and error.status_code == 524:
        return True
    error_text = str(error)
    if "Proxy Read Timeout" in error_text:
        return True
    if "Structured Output response does not have a 'parsed' field" in error_text:
        return True
    if "'str' object has no attribute 'output'" in error_text:
        return True
    if "bad_response_body" in error_text:
        return True
    if _is_pydantic_json_invalid_error(error):
        return True
    return False


def _is_pydantic_json_invalid_error(error: Exception) -> bool:
    """判断异常是否来自 Pydantic 的 JSON 文本解析失败。

    作用：
        OpenAI-compatible structured wrapper 偶尔会拿到 `{"..."} trailing`
        这类非严格 JSON 文本，并在本地抛出 `json_invalid`。这属于可通过重新
        发起 Responses structured streaming 调用恢复的 provider 解析问题。

    关键输入输出：
        输入为结构化调用抛出的异常；输出为是否应按 JSON 解析失败处理。

    调用场景：
        `_should_try_openai_streaming_structured_fallback()` 判断是否启用
        OpenAI streaming fallback 时调用。
    """

    if not isinstance(error, ValidationError):
        return False
    return any(item.get("type") == "json_invalid" for item in error.errors())


def _resolve_openai_structured_output_strategy(
    *,
    settings: AppSettings,
    route: ResolvedModelRoute,
    invoke_input: Any,
) -> str:
    """解析当前 OpenAI 结构化输出策略。

    作用：
        把配置中的策略名称归一化为 provider 层可执行的分支，
        让业务层继续只关心“我要结构化对象”，不关心底层传输方式。

    关键输入输出：
        输入为配置、路由和本次调用输入；
        输出为 `native`、`streaming` 或 `fallback` 之一。

    调用场景：
        `invoke_structured_output_with_cache()` 在单次真实调用开始前调用。
    """

    configured = settings.llm_openai_structured_output_strategy.strip().lower()
    if configured not in {"native", "streaming", "fallback"}:
        raise ValueError(
            "SCO_LLM_OPENAI_STRUCTURED_OUTPUT_STRATEGY must be one of: "
            "native, streaming, fallback."
        )
    if configured == "streaming":
        if (
            route.provider != "openai"
            or not settings.llm_openai_use_responses_api
            or not _supports_openai_streaming_structured_input(invoke_input)
        ):
            return "native"
    return configured


def _invoke_openai_structured_output_via_stream[StructuredResponseT: BaseModel](
    *,
    settings: AppSettings,
    schema: type[StructuredResponseT],
    invoke_input: Any,
    operation_name: str,
    route: ResolvedModelRoute,
) -> tuple[StructuredResponseT, str]:
    """通过 OpenAI Responses API 流式文本拼接恢复结构化输出。

    作用：
        当兼容网关的非流式 completed body 为空时，
        直接消费 `response.output_text.delta` 事件并在本地完成 JSON 校验。

    关键输入输出：
        输入为文本 prompt、schema、配置和路由；
        输出为通过 `schema.model_validate_json(...)` 校验后的结构化对象。

    调用场景：
        原生 `with_structured_output()` 解析失败后的 provider 层兼容路径。
    """

    client = build_openai_client(
        settings,
        operation_name=operation_name,
        route_override=route,
    )
    openai_input = _convert_invoke_input_to_openai_responses_input(invoke_input)
    max_attempts = max(settings.llm_max_retries, 0) + 1
    last_error: Exception | None = None
    for attempt_index in range(1, max_attempts + 1):
        try:
            stream: Stream[Any] = client.responses.create(
                model=route.model,
                input=openai_input,
                temperature=0,
                stream=True,
                text=_build_openai_response_text_format(schema),
                **_build_openai_request_kwargs_for_route(route),
            )
            raw_text = _collect_openai_streamed_output_text(stream)
            return schema.model_validate_json(raw_text), raw_text
        except Exception as error:
            last_error = error
            if (
                attempt_index >= max_attempts
                or not _is_recoverable_upstream_error(error)
            ):
                raise
            logger.warning(
                "Retrying OpenAI streaming structured request after recoverable upstream error",
                operation_name=operation_name,
                provider=route.provider,
                model=route.model,
                credential_source=route.credential_source,
                attempt_index=attempt_index,
                max_attempts=max_attempts,
                error_type=type(error).__name__,
                error_message=_extract_error_message(error),
            )

    raise RuntimeError(
        "OpenAI streaming structured output retry loop exited unexpectedly."
    ) from last_error


def _build_openai_response_text_format[StructuredResponseT: BaseModel](
    schema: type[StructuredResponseT],
) -> dict[str, Any]:
    """构造 OpenAI Responses API 使用的严格 json_schema 输出格式。"""

    return {
        "format": {
            "type": "json_schema",
            "name": schema.__name__,
            "schema": _normalize_openai_json_schema(schema.model_json_schema()),
            "strict": True,
        }
    }


def _normalize_openai_json_schema(schema_payload: Any) -> Any:
    """把 Pydantic schema 归一化成更稳妥的 OpenAI strict json_schema。

    作用：
        为所有 object 节点补齐 `additionalProperties: false`，
        避免原始 SDK 在 strict json_schema 模式下直接拒绝请求。
    """

    if isinstance(schema_payload, dict):
        normalized = {
            key: _normalize_openai_json_schema(value)
            for key, value in schema_payload.items()
        }
        normalized.pop("default", None)
        if normalized.get("type") == "object":
            normalized.setdefault("additionalProperties", False)
            properties = normalized.get("properties")
            if isinstance(properties, dict):
                normalized["required"] = list(properties.keys())
        return normalized
    if isinstance(schema_payload, list):
        return [_normalize_openai_json_schema(item) for item in schema_payload]
    return schema_payload


def _collect_openai_streamed_output_text(stream: Stream[Any]) -> str:
    """从 OpenAI Responses API 流事件中提取完整输出文本。"""

    collected_parts: list[str] = []
    done_text: str | None = None
    event_count = 0

    for event in stream:
        event_count += 1
        event_type = getattr(event, "type", None)
        if event_type == "response.output_text.delta":
            delta = getattr(event, "delta", "")
            if isinstance(delta, str) and delta:
                collected_parts.append(delta)
        elif event_type == "response.output_text.done":
            text = getattr(event, "text", None)
            if isinstance(text, str):
                done_text = text

    final_text = done_text if done_text is not None else "".join(collected_parts)
    if not final_text:
        raise ValueError(
            "OpenAI streaming structured fallback produced empty output text."
        )
    logger.debug(
        "Collected OpenAI streamed structured output text",
        event_count=event_count,
        output_char_count=len(final_text),
    )
    return final_text


def _supports_openai_streaming_structured_input(invoke_input: Any) -> bool:
    """判断当前输入是否可转换成 OpenAI Responses API 流式输入。"""

    if isinstance(invoke_input, str):
        return True
    if isinstance(invoke_input, (list, tuple)):
        return all(_is_supported_openai_message_input(item) for item in invoke_input)
    return False


def _build_structured_output_kwargs_for_route(
    route: ResolvedModelRoute,
) -> dict[str, Any]:
    """根据路由选择 `with_structured_output()` 的兼容参数。

    作用：
        LangChain 默认会优先使用 `json_schema` 结构化输出方法，这会让
        DeepSeek OpenAI-compatible 路由在 Chat Completions 上发送
        `response_format`，而当前 DeepSeek 上游并不支持这种类型。
        对这类路由改用 `function_calling`，避免请求在 provider 入口就被拒绝。

    关键输入输出：
        输入为当前解析后的模型路由；
        输出为应传给 `with_structured_output()` 的附加关键字参数。

    调用场景：
        `invoke_structured_output_with_cache()` 在创建结构化模型包装器时调用。
    """

    if route.provider != "openai":
        return {}

    normalized_model = route.model.strip().lower()
    if normalized_model.startswith("deepseek"):
        return {"method": "function_calling"}
    return {}


def _is_supported_openai_message_input(item: Any) -> bool:
    """判断单个消息对象是否属于当前兼容层支持的类型。"""

    if isinstance(item, dict):
        return True
    if isinstance(item, BaseMessage):
        return isinstance(item, (HumanMessage, SystemMessage, AIMessage))
    return False


def _convert_invoke_input_to_openai_responses_input(invoke_input: Any) -> Any:
    """把当前调用输入转换成 OpenAI Responses API 原生输入格式。"""

    if isinstance(invoke_input, str):
        return invoke_input
    if isinstance(invoke_input, (list, tuple)):
        return [_convert_single_message_to_openai_input(item) for item in invoke_input]
    raise TypeError("Unsupported invoke_input for OpenAI streaming structured fallback.")


def _convert_single_message_to_openai_input(message: Any) -> dict[str, Any]:
    """把单条消息转换成 OpenAI Responses API 所需的 message payload。"""

    if isinstance(message, dict):
        role = str(message.get("role", "user"))
        content = message.get("content", "")
    elif isinstance(message, HumanMessage):
        role = "user"
        content = message.content
    elif isinstance(message, SystemMessage):
        role = "system"
        content = message.content
    elif isinstance(message, AIMessage):
        role = "assistant"
        content = message.content
    else:
        raise TypeError(f"Unsupported message type: {type(message).__name__}")
    return {
        "role": role,
        "content": _convert_message_content_to_openai_input_parts(content),
    }


def _convert_message_content_to_openai_input_parts(content: Any) -> list[dict[str, Any]]:
    """把 LangChain message content 转成 OpenAI Responses API content parts。"""

    if isinstance(content, str):
        return [{"type": "input_text", "text": content}]
    if isinstance(content, list):
        converted_parts: list[dict[str, Any]] = []
        for part in content:
            if isinstance(part, str):
                converted_parts.append({"type": "input_text", "text": part})
                continue
            if not isinstance(part, dict):
                raise TypeError(
                    "Unsupported message content part type for OpenAI streaming fallback."
                )
            part_type = part.get("type")
            if part_type in {"text", "input_text"}:
                converted_parts.append(
                    {
                        "type": "input_text",
                        "text": str(part.get("text", "")),
                    }
                )
                continue
            if part_type in {"image_url", "input_image"}:
                image_url_value = part.get("image_url")
                if isinstance(image_url_value, dict):
                    image_url_value = image_url_value.get("url")
                payload = {
                    "type": "input_image",
                    "image_url": str(image_url_value),
                }
                if "detail" in part:
                    payload["detail"] = part["detail"]
                converted_parts.append(payload)
                continue
            raise TypeError(
                f"Unsupported content part type for OpenAI streaming fallback: {part_type}"
            )
        return converted_parts
    raise TypeError("Unsupported message content type for OpenAI streaming fallback.")


def _load_cached_response[StructuredResponseT: BaseModel](
    *,
    cache_path: Path,
    schema: type[StructuredResponseT],
    expected_cache_key: str,
    operation_name: str,
    model_role: str,
    route: ResolvedModelRoute,
    settings: AppSettings,
    response_validator: Callable[[StructuredResponseT], None] | None = None,
) -> tuple[StructuredResponseT | None, dict[str, Any]]:
    """读取 request bucket 并按策略选择可复用候选。

    作用：
        先做精确路由匹配，再按显式 env 策略尝试兼容模型匹配。

    调用场景：
        每条模型路由真实调用前用于判断是否可以直接返回缓存。
    """

    if not cache_path.exists():
        return None, {}

    try:
        payload = json.loads(cache_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        logger.warning(
            "Ignoring malformed LLM cache file",
            operation_name=operation_name,
            cache_path=str(cache_path),
            error=str(error),
        )
        return None, {}

    if payload.get("cache_key") != expected_cache_key:
        logger.warning(
            "Ignoring mismatched LLM cache key",
            operation_name=operation_name,
            cache_path=str(cache_path),
        )
        return None, {}

    entries = payload.get("entries")
    if not isinstance(entries, list):
        # 旧版完整身份缓存没有 entries 字段；新语义下自然失效，不再兼容读取。
        return None, {}

    exact_entries = [
        entry
        for entry in entries
        if _is_exact_cache_entry_match(entry, route=route, model_role=model_role)
    ]
    compatible_entries = [
        entry
        for entry in entries
        if not _is_exact_cache_entry_match(entry, route=route, model_role=model_role)
        and _is_compatible_cache_entry_match(
            entry,
            settings=settings,
            operation_name=operation_name,
            route=route,
            model_role=model_role,
        )
    ]
    for strategy, candidates in (
        ("exact", exact_entries),
        ("compatible_model", compatible_entries),
    ):
        for entry in candidates:
            result = _validate_cached_entry_response(
                entry=entry,
                cache_path=cache_path,
                schema=schema,
                operation_name=operation_name,
                response_validator=response_validator,
            )
            if result is not None:
                return result, {
                    "strategy": strategy,
                    "provider": entry.get("provider"),
                    "model": entry.get("model"),
                    "credential_source": entry.get("credential_source"),
                    "base_url": entry.get("base_url"),
                }
            _remove_cache_entry(cache_path=cache_path, entry_key=entry.get("entry_key"))
    return None, {}


def _validate_cached_entry_response[StructuredResponseT: BaseModel](
    *,
    entry: dict[str, Any],
    cache_path: Path,
    schema: type[StructuredResponseT],
    operation_name: str,
    response_validator: Callable[[StructuredResponseT], None] | None,
) -> StructuredResponseT | None:
    """校验单条候选缓存响应。"""

    try:
        result = schema.model_validate(entry["response"])
    except (KeyError, TypeError, ValidationError) as error:
        logger.warning(
            "Ignoring invalid LLM cache payload",
            operation_name=operation_name,
            cache_path=str(cache_path),
            error=str(error),
        )
        return None
    try:
        _validate_structured_response(
            result=result,
            operation_name=operation_name,
            response_validator=response_validator,
            debug_trace_path=None,
        )
    except Exception as error:
        logger.warning(
            "Ignoring semantically invalid LLM cache payload",
            operation_name=operation_name,
            cache_path=str(cache_path),
            bad_cache_hit=True,
            error=str(error),
        )
        return None
    return result


def _is_exact_cache_entry_match(
    entry: dict[str, Any],
    *,
    route: ResolvedModelRoute,
    model_role: str,
) -> bool:
    """判断候选是否与当前路由精确匹配。"""

    return (
        entry.get("provider") == route.provider
        and entry.get("model") == route.model
        and entry.get("reasoning") == route.reasoning
        and entry.get("model_role") == model_role
        and entry.get("credential_source") == route.credential_source
        and entry.get("base_url") == route.base_url
    )


def _is_compatible_cache_entry_match(
    entry: dict[str, Any],
    *,
    settings: AppSettings,
    operation_name: str,
    route: ResolvedModelRoute,
    model_role: str,
) -> bool:
    """判断候选是否满足显式模型等价策略。"""

    if (
        entry.get("provider") != route.provider
        or entry.get("reasoning") != route.reasoning
        or entry.get("model_role") != model_role
        or entry.get("credential_source") != route.credential_source
        or entry.get("base_url") != route.base_url
    ):
        return False

    allowed_groups = settings.llm_cache_compatible_match_operations.get(operation_name, [])
    if not allowed_groups:
        return False
    candidate_model = entry.get("model")
    current_model = route.model
    for group_name in allowed_groups:
        group_models = settings.llm_cache_model_equivalence_groups.get(group_name, [])
        if current_model in group_models and candidate_model in group_models:
            return True
    return False


def _write_cached_response(
    *,
    cache_path: Path,
    bucket_payload: dict[str, Any],
    entry_payload: dict[str, Any],
) -> None:
    """以原子替换方式写入或更新 request bucket 候选。"""

    payload = bucket_payload
    if cache_path.exists():
        try:
            existing_payload = json.loads(cache_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            existing_payload = None
        if (
            isinstance(existing_payload, dict)
            and existing_payload.get("cache_key") == bucket_payload["cache_key"]
            and isinstance(existing_payload.get("entries"), list)
        ):
            payload = existing_payload
        # 旧格式或坏格式文件会被新 bucket 内容替换，避免沿用不完整 metadata。
    entries = [
        entry
        for entry in payload.get("entries", [])
        if entry.get("entry_key") != entry_payload["entry_key"]
    ]
    entries.append(entry_payload)
    payload = {**bucket_payload, "entries": entries}

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = cache_path.with_suffix(f".{os.getpid()}.{time_ns()}.tmp")
    temp_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temp_path.replace(cache_path)


def _remove_cache_entry(*, cache_path: Path, entry_key: Any) -> None:
    """从 bucket 中移除已确认不可用的候选条目。"""

    if not entry_key or not cache_path.exists():
        return
    try:
        payload = json.loads(cache_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return
    entries = payload.get("entries")
    if not isinstance(entries, list):
        return
    payload["entries"] = [entry for entry in entries if entry.get("entry_key") != entry_key]
    _write_json_payload(path=cache_path, payload=payload)


def _validate_structured_response[StructuredResponseT: BaseModel](
    *,
    result: StructuredResponseT,
    operation_name: str,
    response_validator: Callable[[StructuredResponseT], None] | None,
    debug_trace_path: str | None,
) -> None:
    """执行可选的业务级结构化结果校验。

    作用：
        在 schema 校验后执行业务语义检查，并在失败日志中带上可选 trace 路径，
        方便定位原始请求与原始模型返回。

    调用场景：
        真实调用成功返回后、缓存候选复用前都会调用；缓存候选没有真实 trace，
        因此 `debug_trace_path` 可为空。
    """

    if response_validator is None:
        return
    try:
        response_validator(result)
    except Exception as error:
        logger.warning(
            "Structured response failed semantic validation",
            operation_name=operation_name,
            error_type=type(error).__name__,
            error=str(error),
            debug_trace_path=debug_trace_path,
        )
        raise


def _safe_delete_cache_file(cache_path: Path) -> None:
    """尽力删除已确认无效的缓存文件。"""

    try:
        cache_path.unlink(missing_ok=True)
    except OSError as error:
        logger.warning(
            "Failed to delete invalid cache file",
            cache_path=str(cache_path),
            error=str(error),
        )
