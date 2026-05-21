"""LLM 文风提示解析模块。

作用：
    根据 operation、模型角色和最终模型路由，从外部 YAML 文风配置中解析实际
    应注入 prompt 的文风提示。

调用场景：
    系统 A 组装阶段在构造 prompt 前调用本模块，缓存和调试记录也复用解析结果
    中的来源与稳定指纹。
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

from study_content_opt.config import AppSettings
from study_content_opt.providers.llm import ResolvedModelRoute, resolve_model_route


_MISSING = object()


@dataclass(frozen=True)
class LLMWritingStyleResolution:
    """单次 LLM 调用的文风解析结果。

    作用：
        保存最终文风文本、匹配来源和稳定 hash，供 prompt、缓存和调试记录复用。

    核心字段含义：
        `style_instruction` 是实际注入 prompt 的文本；`match_source` 说明命中的
        配置层级；`style_hash` 是文本稳定指纹，空字符串也会得到稳定 hash。

    调用场景：
        系统 A 各 prompt 调用点解析文风后，把文本传给模板，并把缓存载荷写入
        `cache_input_payload`。
    """

    style_instruction: str
    match_source: str
    style_hash: str

    def to_cache_payload(self) -> dict[str, Any]:
        """生成适合放入缓存输入和 debug trace 的文风摘要。

        关键输入输出：
            无额外输入；
            输出包含是否注入、匹配来源、文本长度和稳定 hash。

        调用场景：
            业务调用 `invoke_structured_output_with_cache()` 前拼入
            `cache_input_payload`。
        """

        return {
            "injected": bool(self.style_instruction.strip()),
            "source": self.match_source,
            "length": len(self.style_instruction),
            "hash": self.style_hash,
        }


def resolve_llm_writing_style(
    settings: AppSettings,
    *,
    operation_name: str,
    model_role: str,
    route_override: ResolvedModelRoute | None = None,
) -> LLMWritingStyleResolution:
    """解析当前调用应使用的文风提示。

    作用：
        基于主路由或传入路由按 operation、model、provider、default 和旧字段顺序
        查找文风提示；命中空字符串时显式关闭文风并停止回退。

    关键输入输出：
        输入为全局配置、operation 名称、模型角色和可选已解析路由；
        输出为包含文本、来源和 hash 的 `LLMWritingStyleResolution`。

    调用场景：
        prompt 构造前调用。第一版只基于主路由解析，不随 route chain fallback
        每次尝试重新生成 prompt。
    """

    route = route_override or resolve_model_route(
        settings,
        model_role=model_role,
        operation_name=operation_name,
    )
    prompts = settings.llm_writing_style_prompts
    provider = route.provider
    model_key = f"{provider}:{route.model}"

    if prompts is not None:
        operation_map = prompts.operations.get(operation_name)
        if operation_map is not None:
            matched = _get_exact(operation_map, model_key)
            if matched is not _MISSING:
                return _build_resolution(
                    style_instruction=matched,
                    match_source=f"operations.{operation_name}.{model_key}",
                )
            matched = _get_exact(operation_map, provider)
            if matched is not _MISSING:
                return _build_resolution(
                    style_instruction=matched,
                    match_source=f"operations.{operation_name}.{provider}",
                )
            matched = _get_exact(operation_map, "default")
            if matched is not _MISSING:
                return _build_resolution(
                    style_instruction=matched,
                    match_source=f"operations.{operation_name}.default",
                )

        matched = _get_exact(prompts.models, model_key)
        if matched is not _MISSING:
            return _build_resolution(
                style_instruction=matched,
                match_source=f"models.{model_key}",
            )

        matched = _get_exact(prompts.providers, provider)
        if matched is not _MISSING:
            return _build_resolution(
                style_instruction=matched,
                match_source=f"providers.{provider}",
            )

        if prompts.default is not None:
            return _build_resolution(
                style_instruction=prompts.default,
                match_source="default",
            )

    legacy_prompt = settings.llm_writing_style_prompt
    if legacy_prompt:
        return _build_resolution(
            style_instruction=legacy_prompt,
            match_source="env.SCO_LLM_WRITING_STYLE_PROMPT",
        )

    return _build_resolution(style_instruction="", match_source="none")


def _get_exact(mapping: dict[str, str], key: str) -> str | object:
    """按精确键读取配置值，保留空字符串作为有效命中。"""

    if key in mapping:
        return mapping[key]
    return _MISSING


def _build_resolution(
    *,
    style_instruction: str,
    match_source: str,
) -> LLMWritingStyleResolution:
    """构造文风解析结果并生成稳定 hash。"""

    return LLMWritingStyleResolution(
        style_instruction=style_instruction,
        match_source=match_source,
        style_hash=hashlib.sha1(style_instruction.encode("utf-8")).hexdigest(),
    )
