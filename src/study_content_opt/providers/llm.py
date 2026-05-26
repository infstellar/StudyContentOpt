"""模型工厂模块。

作用：
    统一创建文本模型和视觉模型实例，隔离 provider 细节，
    并支持按 operation 路由到不同的上游协议与模型。

调用场景：
    segmentation、assembly、slide_processing 等需要真实 LLM/VLM 调用时，
    都会通过这里获取具体的 LangChain chat model。
"""

from __future__ import annotations

import ast
import json
from dataclasses import dataclass
from typing import Any

from langchain_openai import ChatOpenAI
from loguru import logger
from openai import OpenAI

from study_content_opt.config import AppSettings, LLMOperationOverride

OPENAI_COMPATIBLE_USER_AGENT = (
    "codex_vscode/0.129.0-alpha.15 "
    "(Ubuntu 22.4.0; x86_64) unknown (VS Code; 26.506.21252)"
)
"""OpenAI-compatible 请求统一使用的 User-Agent。"""


@dataclass(frozen=True)
class ResolvedModelRoute:
    """单次调用的最终模型路由结果。

    作用：
        把 provider 层真正需要的调用信息整理成稳定对象，
        避免后续构造缓存键和实例化模型时重复推导。

    调用场景：
        `build_text_model()`、`build_vision_model()` 和缓存层都会读取该对象。
    """

    provider: str
    model: str
    base_url: str | None = None
    credential_source: str = "primary"
    use_responses_api: bool | None = None
    reasoning: dict[str, Any] | None = None


def _normalize_provider_name(provider_name: str | None) -> str:
    """把 provider 名称归一化到项目内部使用的枚举值。

    作用：
        兼容环境变量和覆盖配置里可能出现的别名写法，
        例如 `google`、`gemini`、`google_genai` 统一视为 Gemini 原生协议。

    关键输入输出：
        输入为原始 provider 名称；
        输出为项目内部统一使用的 provider 标识。

    调用场景：
        解析默认 provider 和 operation override 时调用。
    """

    normalized = (provider_name or "openai").strip().lower()
    if normalized in {"google", "google_genai", "gemini"}:
        return "google_genai"
    return normalized or "openai"


def _normalize_credential_source(credential_source: str | None) -> str:
    """把路由凭证来源归一化到稳定标识。

    作用：
        兼容 route chain 配置里可能出现的空值或大小写差异，
        让 provider 层、缓存层和日志层都基于同一组标识判断不同凭证池。

    关键输入输出：
        输入为原始凭证来源字符串；
        输出为归一化后的凭证来源名称；空值默认回退到 `primary`。

    调用场景：
        解析 `LLMOperationOverride` 与构造 `ResolvedModelRoute` 时调用。
    """

    normalized = (credential_source or "primary").strip().lower()
    return normalized or "primary"


def _looks_like_gemini_model(model_name: str | None) -> bool:
    """判断模型名是否明显指向 Gemini 系列。

    作用：
        为旧版 `llm_operation_model_overrides` 提供兼容推断，
        让历史配置在未显式填写 provider 时也能切到 Gemini 原生客户端。

    关键输入输出：
        输入为模型名字符串；
        输出为是否应视为 Gemini 模型。

    调用场景：
        `resolve_model_route()` 处理旧配置兼容逻辑时调用。
    """

    return bool(model_name and model_name.strip().lower().startswith("gemini"))


def _resolve_openai_reasoning_model_alias(
    *,
    provider: str,
    model: str,
) -> tuple[str, dict[str, Any] | None]:
    """解析 OpenAI 推理强度别名模型名。

    作用：
        兼容 `gpt-5.4-high` 这类“基础模型 + reasoning 档位”简写，
        让项目内仍然向真实模型名发请求，同时把档位转换成标准
        `reasoning={"effort": ...}` 请求参数。

    关键输入输出：
        输入为 provider 与原始模型名；
        输出为真实模型名和可选 reasoning 配置。

    调用场景：
        `resolve_model_routes()` 在构造 OpenAI 路由时调用。
    """

    if provider != "openai":
        return model, None

    normalized_model = model.strip()
    lower_model = normalized_model.lower()
    for effort in ("minimal", "low", "medium", "high", "none"):
        suffix = f"-{effort}"
        if not lower_model.endswith(suffix):
            continue
        base_model = normalized_model[: -len(suffix)].strip()
        if not base_model.lower().startswith("gpt-5"):
            continue
        return base_model, {"effort": effort}
    return normalized_model, None


def _infer_openai_route_use_responses_api(
    *,
    provider: str,
    model: str,
    explicit_use_responses_api: bool | None,
    reasoning: dict[str, Any] | None = None,
) -> bool | None:
    """推断单条 OpenAI-compatible 路由是否应启用 Responses API。

    作用：
        允许路由显式覆写 `use_responses_api`，同时为已知不兼容 Responses API
        结构化输出的模型提供安全默认值，避免把全局开关错误套用到所有上游。

    关键输入输出：
        输入为 provider、模型名、显式配置值和可选 reasoning 配置；
        若路由携带 reasoning 配置，则强制返回 `True`；
        否则若调用方已显式声明则原样返回；
        若是 `deepseek-*` 这类 OpenAI-compatible 模型且未显式声明，则返回 `False`；
        其他情况返回 `None`，表示继续沿用全局配置。

    调用场景：
        `resolve_model_routes()` 在构造每条 `ResolvedModelRoute` 时调用。
    """

    if reasoning is not None:
        return True
    if explicit_use_responses_api is not None:
        return explicit_use_responses_api
    if provider != "openai":
        return None

    normalized_model = model.strip().lower()
    if normalized_model.startswith("deepseek"):
        # DeepSeek 经由当前 OpenAI-compatible 网关时，结构化 Responses API
        # 会在请求转换阶段直接失败；这里保守回退到 Chat Completions 路径。
        return False
    return None


def _resolve_default_model_name(settings: AppSettings, *, model_role: str) -> str:
    """根据模型角色解析默认模型名。

    作用：
        在没有 operation 级覆盖时，统一决定文本和视觉调用的默认模型。

    关键输入输出：
        输入为全局配置和模型角色；
        输出为默认模型名。

    调用场景：
        `resolve_model_route()` 在推导最终路由时调用。
    """

    if model_role == "vision":
        return settings.vlm_model or settings.llm_model
    return settings.llm_model


def _resolve_default_base_url(
    settings: AppSettings,
    *,
    provider: str,
    credential_source: str = "primary",
) -> str | None:
    """根据 provider 解析默认上游地址。

    作用：
        为不同协议选择对应的默认网关地址，同时允许 Gemini 原生协议复用现有网关地址。

    关键输入输出：
        输入为全局配置和 provider；
        输出为该 provider 对应的默认 base_url。

    调用场景：
        `resolve_model_route()` 在推导最终路由时调用。
    """

    if provider == "google_genai":
        return settings.google_base_url or settings.openai_base_url
    if provider == "openai" and credential_source == "viewer_text_polishing":
        return settings.viewer_text_polishing_base_url or settings.openai_base_url
    if provider == "openai" and credential_source == "fallback":
        # fallback URL 未单独配置时，保守复用主路由地址，避免把“是否启用 fallback”
        # 与“是否已经补齐全部环境变量”强绑定在一起。
        return settings.openai_fallback_base_url or settings.openai_base_url
    return settings.openai_base_url


def _resolve_openai_api_key(settings: AppSettings, *, route: ResolvedModelRoute) -> str | None:
    """根据路由身份选择 OpenAI-compatible 凭证。

    作用：
        支持 fallback 路由走独立 API key，同时保证未配置 fallback key 时仍能回退到主 key。

    关键输入输出：
        输入为全局配置与已解析路由；
        输出为当前路由应使用的 API key。

    调用场景：
        `ChatOpenAI` 与原生 `OpenAI` 客户端构造前调用。
    """

    if route.credential_source == "viewer_text_polishing":
        return settings.viewer_text_polishing_api_key or settings.openai_api_key
    if route.credential_source == "fallback":
        return settings.openai_fallback_api_key or settings.openai_api_key
    return settings.openai_api_key


def _build_openai_default_headers() -> dict[str, str]:
    """构造 OpenAI-compatible 请求的默认请求头。

    作用：
        统一覆盖 provider 层发往 OpenAI-compatible 网关的 `User-Agent`，
        便于上游网关按稳定客户端标识做观测、兼容或限流策略。

    关键输入输出：
        无输入；
        输出为可直接传给 LangChain `ChatOpenAI` 与原生 `OpenAI` SDK 的请求头字典。

    调用场景：
        provider 层创建 OpenAI-compatible 客户端时调用。
    """

    return {"User-Agent": OPENAI_COMPATIBLE_USER_AGENT}


def _resolve_explicit_override(
    settings: AppSettings,
    *,
    operation_name: str | None,
) -> LLMOperationOverride | None:
    """读取按 operation 配置的显式覆盖项。

    作用：
        优先消费新版 `llm_operation_overrides`，
        让调用方可以同时覆盖 provider、model 和 base_url。

    关键输入输出：
        输入为全局配置和当前操作名；
        输出为匹配到的覆盖配置对象，若没有则返回 `None`。

    调用场景：
        `resolve_model_route()` 在计算最终路由前调用。
    """

    if not operation_name:
        return None
    return settings.llm_operation_overrides.get(operation_name)


def _resolve_route_chain(
    settings: AppSettings,
    *,
    operation_name: str | None,
) -> list[LLMOperationOverride]:
    """读取按 operation 配置的有序路由链。

    作用：
        支持为单个 operation 声明“主路由 + fallback 路由”的候选列表，
        让协议切换和模型切换成为 provider 层配置，而不是业务层特判。

    关键输入输出：
        输入为全局配置和当前操作名；
        输出为该操作配置的路由链；未配置时返回空列表。

    调用场景：
        `resolve_model_routes()` 在计算单次调用的候选模型顺序时调用。
    """

    if not operation_name:
        return []
    return settings.llm_operation_route_chains.get(operation_name, [])


def _build_route_from_override(
    settings: AppSettings,
    *,
    model_role: str,
    default_provider: str,
    default_model: str,
    override: LLMOperationOverride,
) -> ResolvedModelRoute:
    """把单个 override 配置解析成可执行路由。

    作用：
        统一处理 provider/model/base_url 的缺省补全逻辑，
        确保路由链中的每个候选项都能被稳定解析。

    调用场景：
        `resolve_model_routes()` 在消费显式 override 和 fallback 链时调用。
    """

    provider = _normalize_provider_name(override.provider or default_provider)
    model, reasoning = _resolve_openai_reasoning_model_alias(
        provider=provider,
        model=override.model or default_model,
    )
    credential_source = _normalize_credential_source(override.credential_source)
    base_url = override.base_url or _resolve_default_base_url(
        settings,
        provider=provider,
        credential_source=credential_source,
    )
    use_responses_api = _infer_openai_route_use_responses_api(
        provider=provider,
        model=model,
        explicit_use_responses_api=override.use_responses_api,
        reasoning=reasoning,
    )
    return ResolvedModelRoute(
        provider=provider,
        model=model,
        base_url=base_url,
        credential_source=credential_source,
        use_responses_api=use_responses_api,
        reasoning=reasoning,
    )


def resolve_model_routes(
    settings: AppSettings,
    *,
    model_role: str,
    operation_name: str | None = None,
) -> list[ResolvedModelRoute]:
    """根据操作名和模型角色解析候选调用路由链。

    作用：
        把 operation 级模型选择统一抽象成“按顺序尝试的候选路由列表”，
        让主模型失败后可切换到备用模型，同时保持业务层只依赖单一调用入口。

    关键输入输出：
        输入为全局配置、模型角色和可选操作名；
        输出为至少包含一个 `ResolvedModelRoute` 的有序列表，第一个元素即主路由。

    调用场景：
        provider 层和缓存层需要决定是否存在 fallback 路由时调用。
    """

    default_provider = _normalize_provider_name(settings.llm_provider)
    default_model = _resolve_default_model_name(settings, model_role=model_role)

    route_chain = _resolve_route_chain(settings, operation_name=operation_name)
    if route_chain:
        return [
            _build_route_from_override(
                settings,
                model_role=model_role,
                default_provider=default_provider,
                default_model=default_model,
                override=item,
            )
            for item in route_chain
        ]

    explicit_override = _resolve_explicit_override(settings, operation_name=operation_name)
    if explicit_override is not None:
        return [
            _build_route_from_override(
                settings,
                model_role=model_role,
                default_provider=default_provider,
                default_model=default_model,
                override=explicit_override,
            )
        ]

    legacy_override_model = None
    if operation_name:
        legacy_override_model = settings.llm_operation_model_overrides.get(operation_name)
    if legacy_override_model:
        provider = default_provider
        if _looks_like_gemini_model(legacy_override_model):
            # 兼容旧配置：当只覆写模型名且明显是 Gemini 模型时，自动切到原生 Gemini provider。
            provider = "google_genai"
        resolved_model, reasoning = _resolve_openai_reasoning_model_alias(
            provider=provider,
            model=legacy_override_model,
        )
        return [
            ResolvedModelRoute(
                provider=provider,
                model=resolved_model,
                base_url=_resolve_default_base_url(
                    settings,
                    provider=provider,
                    credential_source="primary",
                ),
                credential_source="primary",
                use_responses_api=_infer_openai_route_use_responses_api(
                    provider=provider,
                    model=resolved_model,
                    explicit_use_responses_api=None,
                    reasoning=reasoning,
                ),
                reasoning=reasoning,
            )
        ]

    resolved_default_model, reasoning = _resolve_openai_reasoning_model_alias(
        provider=default_provider,
        model=default_model,
    )
    return [
        ResolvedModelRoute(
            provider=default_provider,
            model=resolved_default_model,
            base_url=_resolve_default_base_url(
                settings,
                provider=default_provider,
                credential_source="primary",
            ),
            credential_source="primary",
            use_responses_api=_infer_openai_route_use_responses_api(
                provider=default_provider,
                model=resolved_default_model,
                explicit_use_responses_api=None,
                reasoning=reasoning,
            ),
            reasoning=reasoning,
        )
    ]


def resolve_model_route(
    settings: AppSettings,
    *,
    model_role: str,
    operation_name: str | None = None,
) -> ResolvedModelRoute:
    """根据操作名和模型角色解析实际调用路由。

    作用：
        统一封装默认模型、旧版 model override 和新版 provider/model override，
        让业务层只关心 `operation_name`，不直接处理 provider 分叉。

    关键输入输出：
        输入为全局配置、模型角色和可选操作名；
        输出为包含 provider、model、base_url 的最终路由对象。

    调用场景：
        模型工厂和缓存签名构造都会复用该函数。
    """

    return resolve_model_routes(
        settings,
        model_role=model_role,
        operation_name=operation_name,
    )[0]


def resolve_model_name(
    settings: AppSettings,
    *,
    model_role: str,
    operation_name: str | None = None,
) -> str:
    """根据操作名和模型角色解析实际模型名。

    作用：
        兼容缓存层和现有测试对旧接口的调用习惯，只暴露最终模型名。

    关键输入输出：
        输入为全局配置、模型角色和可选操作名；
        输出为本次调用应使用的模型名字符串。

    调用场景：
        缓存签名和测试代码仍会复用该轻量接口。
    """

    return resolve_model_route(
        settings,
        model_role=model_role,
        operation_name=operation_name,
    ).model


def _build_openai_chat_model(
    *,
    settings: AppSettings,
    route: ResolvedModelRoute,
) -> ChatOpenAI:
    """构造 OpenAI 兼容协议的聊天模型。

    作用：
        为默认 OpenAI / OpenAI-compatible 上游创建统一的 LangChain 客户端。

    关键输入输出：
        输入为全局配置和已解析路由；
        输出为 `ChatOpenAI` 实例。

    调用场景：
        `build_text_model()` 和 `build_vision_model()` 在路由到 openai provider 时调用。
    """

    openai_extra_options = _build_openai_extra_options_for_route(
        settings,
        route=route,
    )
    return ChatOpenAI(
        model=route.model,
        api_key=_resolve_openai_api_key(settings, route=route),
        base_url=route.base_url,
        default_headers=_build_openai_default_headers(),
        temperature=0,
        request_timeout=settings.llm_request_timeout_seconds,
        max_retries=settings.llm_max_retries,
        **_build_openai_request_kwargs_for_route(route),
        **openai_extra_options,
    )


def build_openai_client(
    settings: AppSettings,
    *,
    operation_name: str | None = None,
    route_override: ResolvedModelRoute | None = None,
) -> OpenAI:
    """创建 OpenAI 原生 SDK 客户端。

    作用：
        为需要直接访问 `responses.create(..., stream=True)` 的兼容层
        提供和 LangChain 路由一致的原生 OpenAI 客户端。

    关键输入输出：
        输入为全局配置、可选操作名和路由覆盖；
        输出为已绑定 `api_key` / `base_url` / 超时 / 重试参数的 `OpenAI` 客户端。

    调用场景：
        provider 层在 OpenAI structured output 原生解析失败后，
        会使用该客户端走流式兼容模式。
    """

    route = route_override or resolve_model_route(
        settings,
        model_role="text",
        operation_name=operation_name,
    )
    if route.provider != "openai":
        raise ValueError("Only the openai provider can build a native OpenAI client.")
    return OpenAI(
        api_key=_resolve_openai_api_key(settings, route=route),
        base_url=route.base_url,
        default_headers=_build_openai_default_headers(),
        timeout=settings.llm_request_timeout_seconds,
        max_retries=settings.llm_max_retries,
    )


def _build_openai_extra_options(settings: AppSettings) -> dict[str, Any]:
    """构造 OpenAI 客户端的附加参数。

    作用：
        统一管理 Responses API 相关配置，让项目默认优先走 Responses API，
        同时保留对 OpenAI-compatible 代理的显式回退开关。

    关键输入输出：
        输入为全局配置；
        输出为可直接传给 `ChatOpenAI` 的附加关键字参数。

    调用场景：
        `_build_openai_chat_model()` 在实例化 `ChatOpenAI` 前调用。
    """

    options: dict[str, Any] = {
        "use_responses_api": settings.llm_openai_use_responses_api,
        "use_previous_response_id": settings.llm_openai_use_previous_response_id,
    }
    if settings.llm_openai_output_version:
        options["output_version"] = settings.llm_openai_output_version
    return options


def _build_openai_extra_options_for_route(
    settings: AppSettings,
    *,
    route: ResolvedModelRoute,
) -> dict[str, Any]:
    """根据路由覆写 OpenAI 客户端附加参数。

    作用：
        允许个别 OpenAI-compatible 路由关闭 Responses API，
        同时不影响项目其他默认仍走 Responses API 的调用。

    关键输入输出：
        输入为全局配置和已解析路由；
        输出为可直接传给 `ChatOpenAI` 的附加关键字参数。

    调用场景：
        `_build_openai_chat_model()` 在创建 OpenAI-compatible 客户端前调用。
    """

    options = _build_openai_extra_options(settings)
    if route.use_responses_api is None:
        return options
    options["use_responses_api"] = route.use_responses_api
    if not route.use_responses_api:
        options.pop("output_version", None)
    return options


def _build_openai_request_kwargs_for_route(route: ResolvedModelRoute) -> dict[str, Any]:
    """根据路由补齐 OpenAI 请求体相关字段。

    作用：
        把模型别名展开后的 request-body 参数集中封装，
        避免 LangChain 客户端与原生 SDK fallback 各自重复维护。

    关键输入输出：
        输入为已解析路由；
        输出为可直接合并到 OpenAI 请求参数中的字段集合。

    调用场景：
        `_build_openai_chat_model()` 与 OpenAI streaming fallback 请求都会复用。
    """

    if route.reasoning is None:
        return {}
    return {"reasoning": route.reasoning}


def _build_google_genai_chat_model(
    *,
    settings: AppSettings,
    route: ResolvedModelRoute,
) -> Any:
    """构造 Gemini 原生协议的聊天模型。

    作用：
        当某次调用被路由到 `google_genai` provider 时，
        使用 `ChatGoogleGenerativeAI` 以 Gemini 原生协议访问上游。

    关键输入输出：
        输入为全局配置和已解析路由；
        输出为 `ChatGoogleGenerativeAI` 实例。

    调用场景：
        `build_text_model()` 和 `build_vision_model()` 在路由到 Gemini provider 时调用。
    """

    try:
        from langchain_google_genai import ChatGoogleGenerativeAI
    except ModuleNotFoundError as error:
        raise RuntimeError(
            "Gemini 原生 provider 需要安装 `langchain-google-genai` 依赖。"
        ) from error

    api_key = settings.google_api_key or settings.openai_api_key
    return ChatGoogleGenerativeAI(
        model=route.model,
        api_key=api_key,
        base_url=route.base_url,
        temperature=0,
        request_timeout=settings.llm_request_timeout_seconds,
        max_retries=settings.llm_max_retries,
    )


def _build_chat_model(
    *,
    settings: AppSettings,
    model_role: str,
    operation_name: str | None,
    route_override: ResolvedModelRoute | None = None,
) -> Any:
    """按路由结果构造具体的 LangChain chat model。

    作用：
        作为 provider 层的统一分发入口，避免文本和视觉调用各自维护一套 provider 判断。

    关键输入输出：
        输入为全局配置、模型角色和操作名；
        输出为支持 `.invoke()` / `.with_structured_output()` 的 chat model。

    调用场景：
        `build_text_model()` 和 `build_vision_model()` 的底层实现都会复用。
    """

    route = route_override or resolve_model_route(
        settings,
        model_role=model_role,
        operation_name=operation_name,
    )
    logger.debug(
        "Building chat model",
        requested_provider=settings.llm_provider,
        resolved_provider=route.provider,
        model=route.model,
        credential_source=route.credential_source,
        operation_name=operation_name,
        model_role=model_role,
        base_url=route.base_url,
        timeout_seconds=settings.llm_request_timeout_seconds,
        max_retries=settings.llm_max_retries,
    )

    if route.provider == "google_genai":
        return _build_google_genai_chat_model(settings=settings, route=route)
    if route.provider == "openai":
        return _build_openai_chat_model(settings=settings, route=route)
    raise ValueError(f"Unsupported LLM provider: {route.provider}")


def build_text_model(
    settings: AppSettings,
    *,
    operation_name: str | None = None,
    route_override: ResolvedModelRoute | None = None,
) -> Any:
    """创建文本模型实例。

    作用：
        用于 period/chunk 切分、总结和结构化输出等文本推理任务。

    调用场景：
        文本类 graph 节点和策略执行器在初始化模型时调用。
    """

    return _build_chat_model(
        settings=settings,
        model_role="text",
        operation_name=operation_name,
        route_override=route_override,
    )


def _extract_text_block_content(value: Any) -> str | None:
    """从单个 provider content block 中提取文本字段。"""

    if not isinstance(value, dict):
        return None
    if value.get("type") == "text" and isinstance(value.get("text"), str):
        return value["text"]
    return None


def _parse_serialized_content_block(value: str) -> Any | None:
    """尝试解析被字符串化的 provider content block。"""

    stripped = value.strip()
    if not stripped or stripped[0] not in "[{":
        return None
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        pass
    try:
        return ast.literal_eval(stripped)
    except (SyntaxError, ValueError):
        return None


def extract_text_response_content(response: Any) -> str:
    """从聊天模型响应中提取纯文本正文。

    作用：
        兼容 LangChain/OpenAI-compatible 返回的字符串、消息对象和分段内容列表，
        为不需要结构化 schema 的轻量文本调用提供统一提取逻辑。

    关键输入输出：
        输入为 `model.invoke(...)` 的原始返回值；
        输出为拼接后的纯文本字符串。

    调用场景：
        viewer 文本润色、system_b 自由文本生成等非结构化文本调用会复用该函数。
    """

    content = getattr(response, "content", response)
    block_text = _extract_text_block_content(content)
    if block_text is not None:
        return block_text
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
                continue
            item_text = _extract_text_block_content(item)
            if item_text is not None:
                parts.append(item_text)
                continue
            parts.append(str(item))
        return "\n".join(part for part in parts if part)
    if isinstance(content, str):
        parsed_content = _parse_serialized_content_block(content)
        parsed_text = _extract_text_block_content(parsed_content)
        if parsed_text is not None:
            return parsed_text
        if isinstance(parsed_content, list):
            parsed_parts: list[str] = []
            for item in parsed_content:
                item_text = _extract_text_block_content(item)
                if item_text is None:
                    parsed_parts = []
                    break
                parsed_parts.append(item_text)
            if parsed_parts:
                return "\n".join(parsed_parts)
    return str(content)


def invoke_text_model(
    settings: AppSettings,
    *,
    prompt: str,
    operation_name: str | None = None,
    route_override: ResolvedModelRoute | None = None,
) -> str:
    """执行一次非结构化文本模型调用并返回纯文本。

    作用：
        为无需 schema 的简单文本任务提供统一入口，避免业务层重复处理
        `build_text_model(...).invoke(...)` 与响应文本提取细节。

    关键输入输出：
        输入为配置、prompt 和可选 operation 路由信息；
        输出为模型返回的纯文本字符串。

    调用场景：
        viewer 文本润色等轻量展示层改写任务调用。
    """

    model = build_text_model(
        settings,
        operation_name=operation_name,
        route_override=route_override,
    )
    return extract_text_response_content(model.invoke(prompt))


def build_vision_model(
    settings: AppSettings,
    *,
    operation_name: str | None = None,
    route_override: ResolvedModelRoute | None = None,
) -> Any:
    """创建视觉模型实例。

    作用：
        用于理解图片型 slide、板书、公式布局等视觉内容。

    调用场景：
        视觉类 slide 处理节点和多模态策略在初始化模型时调用。
    """

    return _build_chat_model(
        settings=settings,
        model_role="vision",
        operation_name=operation_name,
        route_override=route_override,
    )
