"""LLM 调用缓存模块。

作用：
    在 providers 层统一封装结构化 LLM/VLM 调用的文件缓存逻辑，
    为 segmentation、assembly 等图节点提供稳定可复现的缓存入口。

调用场景：
    各业务模块在构造好 prompt 或多模态消息后，
    通过这里的统一方法执行 `with_structured_output().invoke()`。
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
from typing import Any

from loguru import logger
from pydantic import BaseModel, ValidationError

from study_content_opt.config import AppSettings
from study_content_opt.providers.llm import ResolvedModelRoute, resolve_model_route, resolve_model_routes


def invoke_structured_output_with_cache[StructuredResponseT: BaseModel](
    *,
    settings: AppSettings,
    schema: type[StructuredResponseT],
    model_factory: Callable[..., Any],
    invoke_input: Any,
    operation_name: str,
    model_role: str,
    cache_input_payload: dict[str, Any],
) -> StructuredResponseT:
    """执行带结构化输出约束的模型调用，并在可用时命中文件缓存。

    作用：
        对真实模型调用增加统一缓存层，确保同一组输入命中同一份落盘结果。

    关键输入输出：
        输入为配置、schema、模型构造器、真实调用参数和缓存签名载荷，
        输出为通过 `schema` 校验后的结构化响应对象。

    调用场景：
        各文本或多模态业务节点在完成 prompt 构造后调用该函数，
        代替直接执行 `with_structured_output(...).invoke(...)`。
    """

    normalized_request = _normalize_cache_value(cache_input_payload, settings)
    routes = resolve_model_routes(
        settings,
        model_role=model_role,
        operation_name=operation_name,
    )
    last_error: Exception | None = None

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
            cached_result = _load_cached_response(
                cache_path=cache_path,
                schema=schema,
                expected_cache_key=cache_key,
                operation_name=operation_name,
            )
            if cached_result is not None:
                logger.info(
                    "Using cached structured model response",
                    operation_name=operation_name,
                    model_role=model_role,
                    provider=route.provider,
                    model=route.model,
                    route_index=route_index,
                    route_count=len(routes),
                    is_fallback_route=route_index > 1,
                    cache_key=cache_key,
                    cache_path=str(cache_path),
                )
                return cached_result

        start_ts = perf_counter()
        try:
            model = _build_model_for_operation(
                model_factory=model_factory,
                settings=settings,
                operation_name=operation_name,
                route_override=route,
            ).with_structured_output(schema)
            result = schema.model_validate(model.invoke(invoke_input))
        except Exception as error:
            duration_ms = round((perf_counter() - start_ts) * 1000, 2)
            last_error = error
            logger.warning(
                "Structured model route failed",
                operation_name=operation_name,
                model_role=model_role,
                provider=route.provider,
                model=route.model,
                route_index=route_index,
                route_count=len(routes),
                is_fallback_route=route_index > 1,
                fallback_available=route_index < len(routes),
                error_type=type(error).__name__,
                duration_ms=duration_ms,
            )
            if route_index < len(routes):
                continue
            raise

        duration_ms = round((perf_counter() - start_ts) * 1000, 2)
        logger.info(
            "Executed structured model invocation",
            operation_name=operation_name,
            model_role=model_role,
            provider=route.provider,
            model=route.model,
            route_index=route_index,
            route_count=len(routes),
            is_fallback_route=route_index > 1,
            cache_enabled=settings.llm_cache_enabled,
            duration_ms=duration_ms,
        )

        if settings.llm_cache_enabled:
            _write_cached_response(
                cache_path=cache_path,
                payload={
                    "cache_key": cache_key,
                    "cache_version": settings.llm_cache_version,
                    "operation_name": operation_name,
                    "model_role": model_role,
                    "provider": route.provider,
                    "model": cache_identity["model"],
                    "schema_name": schema.__name__,
                    "schema_hash": cache_identity["schema_hash"],
                    "request": normalized_request,
                    "response": result.model_dump(mode="json"),
                },
            )

        return result

    if last_error is not None:
        raise last_error
    raise RuntimeError("结构化模型调用未产出任何结果。")


def _build_cache_identity[StructuredResponseT: BaseModel](
    *,
    settings: AppSettings,
    schema: type[StructuredResponseT],
    operation_name: str,
    model_role: str,
    normalized_request: Any,
    route: ResolvedModelRoute | None = None,
) -> dict[str, Any]:
    """构造用于生成缓存键的稳定身份信息。"""

    resolved_route = route or resolve_model_route(
        settings,
        model_role=model_role,
        operation_name=operation_name,
    )
    identity: dict[str, Any] = {
        "cache_version": settings.llm_cache_version,
        "operation_name": operation_name,
        "provider": resolved_route.provider,
        "model_role": model_role,
        "model": resolved_route.model,
        "schema_name": schema.__name__,
        "schema_hash": _build_schema_hash(schema),
        "request": normalized_request,
    }
    if resolved_route.base_url:
        # 这里把实际生效的 base_url 纳入签名，避免不同上游网关共享同一份缓存。
        identity["base_url"] = resolved_route.base_url
    if not settings.llm_cache_ignore_temperature_in_key:
        identity["temperature"] = 0
    return identity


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


def _normalize_prompt_text(prompt_text: str, settings: AppSettings) -> str:
    """按配置选择是否压缩 prompt 中的空白字符。"""

    if not settings.llm_cache_minify_prompt_whitespace:
        return prompt_text
    # 这里仅用于缓存键归一化，避免等价的空白差异击穿缓存。
    return " ".join(prompt_text.split())


def _load_cached_response[StructuredResponseT: BaseModel](
    *,
    cache_path: Path,
    schema: type[StructuredResponseT],
    expected_cache_key: str,
    operation_name: str,
) -> StructuredResponseT | None:
    """读取并校验结构化缓存响应。"""

    if not cache_path.exists():
        return None

    try:
        payload = json.loads(cache_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        logger.warning(
            "Ignoring malformed LLM cache file",
            operation_name=operation_name,
            cache_path=str(cache_path),
            error=str(error),
        )
        return None

    if payload.get("cache_key") != expected_cache_key:
        logger.warning(
            "Ignoring mismatched LLM cache key",
            operation_name=operation_name,
            cache_path=str(cache_path),
        )
        return None

    try:
        return schema.model_validate(payload["response"])
    except (KeyError, TypeError, ValidationError) as error:
        logger.warning(
            "Ignoring invalid LLM cache payload",
            operation_name=operation_name,
            cache_path=str(cache_path),
            error=str(error),
        )
        return None


def _write_cached_response(*, cache_path: Path, payload: dict[str, Any]) -> None:
    """以原子替换方式写入结构化缓存响应。"""

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = cache_path.with_suffix(f".{os.getpid()}.{time_ns()}.tmp")
    temp_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temp_path.replace(cache_path)
