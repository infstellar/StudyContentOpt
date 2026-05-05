"""绘图解释图像 provider 测试模块。

作用：
    验证 `gpt-image-2-packy` 绘图解释调用会复用主 OpenAI-compatible 路由，
    并把返回图片稳定落盘到材料同级 artifacts 目录。

调用场景：
    调整 `study_content_opt.providers.image_generation` 后，通过 pytest 运行本文件做回归验证。
"""

from __future__ import annotations

import base64
from pathlib import Path
from types import SimpleNamespace

import pytest

from study_content_opt.config import AppSettings
from study_content_opt.providers.image_generation import (
    DRAWING_EXPLANATION_IMAGE_MODEL,
    ImageGenerationProviderError,
    generate_drawing_explanation_image,
)


def _build_settings(
    tmp_path: Path,
    *,
    api_key: str | None = "openai-key",
    image_model: str = "gpt-image-2-packy",
) -> AppSettings:
    """构造绘图解释 provider 测试所需的最小配置对象。"""

    return AppSettings(
        llm_model="test-model",
        openai_api_key=api_key,
        openai_base_url="https://openai-proxy.example/v1",
        drawing_explanation_image_model=image_model,
        cache_dir=tmp_path / ".cache",
        _env_file=None,
    )


def test_generate_drawing_explanation_image_uses_fixed_model_and_primary_route(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """绘图解释应复用 env 中的模型配置，并走主 OpenAI-compatible base URL。"""

    settings = _build_settings(tmp_path, image_model="gpt-image-2-packy-custom")
    captured_route: dict[str, object] = {}
    output_dir = tmp_path / "artifacts" / "sample_course" / "drawing_explanations"

    class _FakeImagesClient:
        """模拟 OpenAI image generate 子客户端。"""

        def generate(self, **kwargs):
            captured_route["model"] = kwargs["model"]
            captured_route["prompt"] = kwargs["prompt"]
            return SimpleNamespace(
                data=[
                    SimpleNamespace(
                        b64_json=base64.b64encode(b"fake-png-bytes").decode("ascii")
                    )
                ]
            )

    def _fake_build_openai_client(settings, *, operation_name=None, route_override=None):
        """记录 route override，并返回最小图像客户端桩。"""

        captured_route["base_url"] = route_override.base_url
        captured_route["credential_source"] = route_override.credential_source
        captured_route["route_model"] = route_override.model
        return SimpleNamespace(images=_FakeImagesClient())

    monkeypatch.setattr(
        "study_content_opt.providers.image_generation.build_openai_client",
        _fake_build_openai_client,
    )

    result = generate_drawing_explanation_image(
        settings=settings,
        prompt="为自由度概念画一张解释图。",
        output_dir=output_dir,
        output_stem="cache_key_001",
        asset_url_builder=lambda path: f"/api/assets?path={path.relative_to(tmp_path).as_posix()}",
    )

    assert captured_route["model"] == "gpt-image-2-packy-custom"
    assert captured_route["route_model"] == "gpt-image-2-packy-custom"
    assert captured_route["base_url"] == "https://openai-proxy.example/v1"
    assert captured_route["credential_source"] == "primary"
    assert result.model_name == "gpt-image-2-packy-custom"
    assert result.artifact_path.is_file()
    assert result.artifact_path.parent == output_dir
    assert result.image_url == (
        "/api/assets?path=artifacts/sample_course/drawing_explanations/cache_key_001.png"
    )
    assert result.artifact_path.read_bytes() == b"fake-png-bytes"


def test_generate_drawing_explanation_image_rejects_missing_credentials(
    tmp_path: Path,
) -> None:
    """缺少主 OpenAI-compatible key 时，应返回稳定配置错误。"""

    settings = _build_settings(tmp_path, api_key=None)

    with pytest.raises(ImageGenerationProviderError, match="OpenAI-compatible API key"):
        generate_drawing_explanation_image(
            settings=settings,
            prompt="画图",
            output_dir=tmp_path / "artifacts" / "sample_course" / "drawing_explanations",
            output_stem="cache_key_002",
            asset_url_builder=lambda path: "/api/assets?path=test.png",
        )


def test_generate_drawing_explanation_image_maps_unsupported_upstream_error(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """上游不支持图片端点时，应映射为稳定的 image generation 错误码。"""

    settings = _build_settings(tmp_path)

    class _UnsupportedImageEndpointError(RuntimeError):
        """模拟不支持图片生成端点的上游错误。"""

        status_code = 404

    class _FakeImagesClient:
        """模拟总是失败的图片客户端。"""

        def generate(self, **kwargs):
            raise _UnsupportedImageEndpointError("image generation endpoint not found")

    monkeypatch.setattr(
        "study_content_opt.providers.image_generation.build_openai_client",
        lambda settings, operation_name=None, route_override=None: SimpleNamespace(
            images=_FakeImagesClient()
        ),
    )

    with pytest.raises(ImageGenerationProviderError) as error_info:
        generate_drawing_explanation_image(
            settings=settings,
            prompt="画图",
            output_dir=tmp_path / "artifacts" / "sample_course" / "drawing_explanations",
            output_stem="cache_key_003",
            asset_url_builder=lambda path: "/api/assets?path=test.png",
        )

    assert error_info.value.error_code == "unsupported_image_generation"


def test_generate_drawing_explanation_image_retries_transient_gateway_error(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """上游偶发 502 时，应在有限次数内重试并复用最终成功结果。"""

    settings = _build_settings(tmp_path)
    attempts = {"count": 0}

    class _TransientGatewayError(RuntimeError):
        """模拟代理网关返回的瞬时 502。"""

        status_code = 502

    class _FakeImagesClient:
        """前两次失败、第三次成功的图片客户端桩。"""

        def generate(self, **kwargs):
            attempts["count"] += 1
            if attempts["count"] < 3:
                raise _TransientGatewayError("temporary upstream 502")
            return SimpleNamespace(
                data=[
                    SimpleNamespace(
                        b64_json=base64.b64encode(b"retry-success-bytes").decode("ascii")
                    )
                ]
            )

    monkeypatch.setattr(
        "study_content_opt.providers.image_generation.build_openai_client",
        lambda settings, operation_name=None, route_override=None: SimpleNamespace(
            images=_FakeImagesClient()
        ),
    )

    result = generate_drawing_explanation_image(
        settings=settings,
        prompt="画出课程目标与制造流程之间的关系。",
        output_dir=tmp_path / "artifacts" / "sample_course" / "drawing_explanations",
        output_stem="cache_key_retry",
        asset_url_builder=lambda path: "/api/assets?path=test.png",
    )

    assert attempts["count"] == 3
    assert result.artifact_path.read_bytes() == b"retry-success-bytes"
