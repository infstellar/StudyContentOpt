"""图像生成 provider 模块。

作用：
    为 `drawing_explanation` 提供图片生成入口，
    复用现有 OpenAI-compatible 路由与鉴权配置，并负责把结果写入 artifacts。

调用场景：
    `system_b` 在执行绘图解释策略时调用本模块完成图片生成与落盘。
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable

from loguru import logger

from study_content_opt.config import AppSettings
from study_content_opt.providers.llm import ResolvedModelRoute, build_openai_client

DRAWING_EXPLANATION_IMAGE_MODEL = "gpt-image-2-packy"
IMAGE_GENERATION_SIZE = "1024x1024"
IMAGE_GENERATION_QUALITY = "high"
IMAGE_GENERATION_RESPONSE_FORMAT = "b64_json"
IMAGE_GENERATION_OUTPUT_FORMAT = "png"
_IMAGE_PROVIDER_CACHE_VERSION = "image_provider_cache_v1"
_TRANSIENT_IMAGE_ERROR_STATUS_CODES = {408, 429, 500, 502, 503, 504}
_MAX_IMAGE_GENERATION_ATTEMPTS = 3
_IMAGE_GENERATION_RETRY_DELAY_SECONDS = 1.0


@dataclass(frozen=True)
class GeneratedImageArtifact:
    """单张已落盘图片结果。

    作用：
        表示 provider 已经拿到图片并完成持久化后的最小结果，
        供上层继续补充业务元信息。
    """

    image_url: str
    artifact_path: Path
    model_name: str
    cache_hit: bool = False


@dataclass(frozen=True)
class _ImageProviderCacheIdentity:
    """图片 provider 缓存身份。

    作用：
        表达会影响生成图片语义的最小字段，用于稳定计算 provider cache key。

    核心字段含义：
        `prompt` 是最终绘图提示词；`model_name`、`size` 和 `quality` 共同限定
        图片模型的输出空间；`cache_version` 用于未来显式失效旧缓存。

    调用场景：
        `generate_drawing_explanation_image()` 在远端调用前后读取和写入缓存时使用。
    """

    cache_version: str
    model_name: str
    prompt: str
    size: str
    quality: str


class ImageGenerationProviderError(RuntimeError):
    """图像生成 provider 稳定错误。

    作用：
        把配置缺失、上游不支持和模型错误统一映射成稳定错误码，
        便于 webapp 和前端展示一致的失败状态。
    """

    def __init__(self, error_code: str, message: str) -> None:
        super().__init__(message)
        self.error_code = error_code


def generate_drawing_explanation_image(
    *,
    settings: AppSettings,
    prompt: str,
    output_dir: Path,
    output_stem: str,
    asset_url_builder: Callable[[Path], str],
    size: str = IMAGE_GENERATION_SIZE,
    quality: str = IMAGE_GENERATION_QUALITY,
) -> GeneratedImageArtifact:
    """执行绘图解释图片生成并把结果落盘。

    作用：
        使用 env 中配置的绘图模型调用 OpenAI-compatible 图片端点，
        把 base64 或字节结果写入指定 artifacts 目录。

    关键输入输出：
        输入为全局配置、prompt、输出目录、文件名前缀和生成尺寸/质量；
        输出为可供 viewer 访问的图片 URL 与本地 artifact 路径。

    调用场景：
        `LearnerProfileService.invoke_manual_strategy()` 在缓存未命中时调用。
    """

    if not settings.openai_api_key:
        raise ImageGenerationProviderError(
            "configuration_error",
            "OpenAI-compatible API key is required for drawing explanation image generation.",
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    resolved_model = settings.drawing_explanation_image_model or DRAWING_EXPLANATION_IMAGE_MODEL
    artifact_path = output_dir / f"{output_stem}.png"
    cache_identity = _ImageProviderCacheIdentity(
        cache_version=_IMAGE_PROVIDER_CACHE_VERSION,
        model_name=resolved_model,
        prompt=prompt,
        size=size,
        quality=quality,
    )
    cached_bytes = _load_cached_image_bytes(settings=settings, identity=cache_identity)
    if cached_bytes is not None:
        artifact_path.write_bytes(cached_bytes)
        logger.info(
            "Using cached image provider response",
            model=resolved_model,
            size=size,
            quality=quality,
            cache_key=_build_image_provider_cache_key(cache_identity),
            artifact_path=str(artifact_path),
        )
        return GeneratedImageArtifact(
            image_url=asset_url_builder(artifact_path),
            artifact_path=artifact_path,
            model_name=resolved_model,
            cache_hit=True,
        )

    route_override = ResolvedModelRoute(
        provider="openai",
        model=resolved_model,
        base_url=settings.openai_base_url,
        credential_source="primary",
        use_responses_api=False,
    )
    client = build_openai_client(
        settings,
        operation_name=None,
        route_override=route_override,
    )
    response = _generate_image_with_retry(
        client=client,
        prompt=prompt,
        model_name=resolved_model,
        size=size,
        quality=quality,
    )

    image_bytes = _extract_image_bytes(response)
    _write_cached_image_bytes(
        settings=settings,
        identity=cache_identity,
        image_bytes=image_bytes,
        metadata={
            "provider": route_override.provider,
            "base_url": route_override.base_url,
            "response_format": IMAGE_GENERATION_RESPONSE_FORMAT,
            "output_format": IMAGE_GENERATION_OUTPUT_FORMAT,
        },
    )
    artifact_path.write_bytes(image_bytes)
    logger.info(
        "Generated image provider response",
        model=resolved_model,
        size=size,
        quality=quality,
        cache_key=_build_image_provider_cache_key(cache_identity),
        artifact_path=str(artifact_path),
    )
    return GeneratedImageArtifact(
        image_url=asset_url_builder(artifact_path),
        artifact_path=artifact_path,
        model_name=resolved_model,
        cache_hit=False,
    )


def _extract_image_bytes(response: object) -> bytes:
    """从 OpenAI image generate 响应中提取图片字节。

    作用：
        兼容 `b64_json`、原始 bytes 或少量代理网关自定义字段，
        减少不同 OpenAI-compatible 上游的返回差异。
    """

    data = getattr(response, "data", None) or []
    if not data:
        raise ImageGenerationProviderError("model_error", "Image generation returned no image data.")
    first_item = data[0]
    b64_payload = getattr(first_item, "b64_json", None)
    if isinstance(b64_payload, str) and b64_payload:
        return base64.b64decode(b64_payload)
    bytes_payload = getattr(first_item, "bytes", None)
    if isinstance(bytes_payload, bytes) and bytes_payload:
        return bytes_payload
    raise ImageGenerationProviderError(
        "model_error",
        "Image generation returned an unsupported image payload format.",
    )


def _generate_image_with_retry(
    *,
    client: object,
    prompt: str,
    model_name: str,
    size: str,
    quality: str,
) -> object:
    """执行图片生成，并为瞬时网关错误提供有限重试。

    作用：
        针对 OpenAI-compatible 代理常见的偶发 502/503 做短暂重试，
        减少前端手动触发策略时因为单次瞬时失败而直接报错。
    """

    last_error: Exception | None = None
    for attempt in range(1, _MAX_IMAGE_GENERATION_ATTEMPTS + 1):
        try:
            return client.images.generate(
                model=model_name,
                prompt=prompt,
                size=size,
                quality=quality,
                response_format=IMAGE_GENERATION_RESPONSE_FORMAT,
                output_format=IMAGE_GENERATION_OUTPUT_FORMAT,
            )
        except Exception as error:
            status_code = getattr(error, "status_code", None)
            if status_code in {400, 404, 405, 501}:
                raise ImageGenerationProviderError(
                    "unsupported_image_generation",
                    str(error) or "The upstream gateway does not support image generation.",
                ) from error
            last_error = error
            if (
                status_code not in _TRANSIENT_IMAGE_ERROR_STATUS_CODES
                or attempt >= _MAX_IMAGE_GENERATION_ATTEMPTS
            ):
                break
            time.sleep(_IMAGE_GENERATION_RETRY_DELAY_SECONDS)
    raise ImageGenerationProviderError(
        "model_error",
        str(last_error) if last_error else "Image generation request failed.",
    ) from last_error


def _load_cached_image_bytes(
    *,
    settings: AppSettings,
    identity: _ImageProviderCacheIdentity,
) -> bytes | None:
    """读取 provider cache 中的图片字节。

    作用：
        在远端图片调用前尝试复用同 prompt/model/size/quality 的成功图片。

    关键输入输出：
        输入为配置和 cache identity；命中时返回图片字节，未命中或损坏时返回 None。

    调用场景：
        `generate_drawing_explanation_image()` 真实请求图片模型前调用。
    """

    metadata_path, image_path = _image_provider_cache_paths(settings, identity)
    if not metadata_path.exists() or not image_path.exists():
        return None
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except Exception as error:  # noqa: BLE001
        logger.warning(
            "Ignoring unreadable image provider cache metadata",
            cache_metadata_path=str(metadata_path),
            error=str(error),
        )
        return None
    expected_identity = _image_provider_cache_identity_payload(identity)
    if metadata.get("identity") != expected_identity:
        logger.warning(
            "Ignoring mismatched image provider cache metadata",
            cache_metadata_path=str(metadata_path),
        )
        return None
    try:
        return image_path.read_bytes()
    except OSError as error:
        logger.warning(
            "Ignoring unreadable image provider cache image",
            cache_image_path=str(image_path),
            error=str(error),
        )
        return None


def _write_cached_image_bytes(
    *,
    settings: AppSettings,
    identity: _ImageProviderCacheIdentity,
    image_bytes: bytes,
    metadata: dict[str, Any],
) -> None:
    """把成功生成的图片写入 provider cache。

    作用：
        使用临时文件和原子替换写入 metadata 与图片，避免其他进程读到半写入文件。

    关键输入输出：
        输入为 cache identity、图片字节和诊断 metadata；无返回值。

    调用场景：
        图片模型真实生成且 `_extract_image_bytes()` 成功后调用。
    """

    metadata_path, image_path = _image_provider_cache_paths(settings, identity)
    metadata_path.parent.mkdir(parents=True, exist_ok=True)
    cache_payload = {
        "identity": _image_provider_cache_identity_payload(identity),
        "cache_key": _build_image_provider_cache_key(identity),
        "prompt_hash": _hash_text(identity.prompt),
        "model_name": identity.model_name,
        "size": identity.size,
        "quality": identity.quality,
        "created_at": datetime.now(UTC).isoformat(),
        "diagnostics": metadata,
    }
    _atomic_write_bytes(image_path, image_bytes)
    _atomic_write_text(
        metadata_path,
        json.dumps(
            cache_payload,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        )
        + "\n",
    )


def _image_provider_cache_paths(
    settings: AppSettings,
    identity: _ImageProviderCacheIdentity,
) -> tuple[Path, Path]:
    """解析 provider cache metadata 与图片路径。"""

    cache_key = _build_image_provider_cache_key(identity)
    cache_dir = settings.cache_dir / "image_generation"
    return cache_dir / f"{cache_key}.json", cache_dir / f"{cache_key}.png"


def _build_image_provider_cache_key(identity: _ImageProviderCacheIdentity) -> str:
    """根据图片语义 identity 生成稳定 cache key。"""

    return _hash_payload(_image_provider_cache_identity_payload(identity))


def _image_provider_cache_identity_payload(
    identity: _ImageProviderCacheIdentity,
) -> dict[str, str]:
    """把 cache identity 转换为可序列化 payload。"""

    return {
        "cache_version": identity.cache_version,
        "model_name": identity.model_name,
        "prompt": identity.prompt,
        "size": identity.size,
        "quality": identity.quality,
    }


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    """原子写入二进制文件。"""

    tmp_path = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp_path.write_bytes(data)
    os.replace(tmp_path, path)


def _atomic_write_text(path: Path, text: str) -> None:
    """原子写入文本文件。"""

    tmp_path = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp_path.write_text(text, encoding="utf-8")
    os.replace(tmp_path, path)


def _hash_text(value: str) -> str:
    """计算文本 SHA-256 hash。"""

    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _hash_payload(payload: dict[str, str]) -> str:
    """计算 JSON payload SHA-256 hash。"""

    normalized = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()
