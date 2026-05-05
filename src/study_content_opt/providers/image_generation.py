"""图像生成 provider 模块。

作用：
    为 `drawing_explanation` 提供图片生成入口，
    复用现有 OpenAI-compatible 路由与鉴权配置，并负责把结果写入 artifacts。

调用场景：
    `system_b` 在执行绘图解释策略时调用本模块完成图片生成与落盘。
"""

from __future__ import annotations

import base64
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from study_content_opt.config import AppSettings
from study_content_opt.providers.llm import ResolvedModelRoute, build_openai_client

DRAWING_EXPLANATION_IMAGE_MODEL = "gpt-image-2-packy"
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
) -> GeneratedImageArtifact:
    """执行绘图解释图片生成并把结果落盘。

    作用：
        使用 env 中配置的绘图模型调用 OpenAI-compatible 图片端点，
        把 base64 或字节结果写入指定 artifacts 目录。

    关键输入输出：
        输入为全局配置、prompt、输出目录和文件名前缀；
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
    )

    image_bytes = _extract_image_bytes(response)
    artifact_path = output_dir / f"{output_stem}.png"
    artifact_path.write_bytes(image_bytes)
    return GeneratedImageArtifact(
        image_url=asset_url_builder(artifact_path),
        artifact_path=artifact_path,
        model_name=resolved_model,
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


def _generate_image_with_retry(*, client: object, prompt: str, model_name: str) -> object:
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
                size="1024x1024",
                quality="high",
                response_format="b64_json",
                output_format="png",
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
