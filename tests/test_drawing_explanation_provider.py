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


def test_generate_drawing_explanation_image_hits_provider_cache(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """相同 prompt、模型、尺寸和质量应命中 provider cache，避免重复调用图片端点。"""

    settings = _build_settings(tmp_path, image_model="gpt-image-2-packy-cache")
    calls = {"count": 0}

    class _FakeImagesClient:
        """记录图片端点调用次数的客户端桩。"""

        def generate(self, **kwargs):
            calls["count"] += 1
            return SimpleNamespace(
                data=[
                    SimpleNamespace(
                        b64_json=base64.b64encode(
                            f"cached-image-{calls['count']}".encode("ascii")
                        ).decode("ascii")
                    )
                ]
            )

    monkeypatch.setattr(
        "study_content_opt.providers.image_generation.build_openai_client",
        lambda settings, operation_name=None, route_override=None: SimpleNamespace(
            images=_FakeImagesClient()
        ),
    )

    first = generate_drawing_explanation_image(
        settings=settings,
        prompt="画一张自由度概念图。",
        output_dir=tmp_path / "artifacts" / "first",
        output_stem="image_a",
        asset_url_builder=lambda path: f"/assets/{path.name}",
    )
    second = generate_drawing_explanation_image(
        settings=settings,
        prompt="画一张自由度概念图。",
        output_dir=tmp_path / "artifacts" / "second",
        output_stem="image_b",
        asset_url_builder=lambda path: f"/other/{path.name}",
    )

    assert calls["count"] == 1
    assert first.cache_hit is False
    assert second.cache_hit is True
    assert first.artifact_path.read_bytes() == b"cached-image-1"
    assert second.artifact_path.read_bytes() == b"cached-image-1"
    assert first.image_url == "/assets/image_a.png"
    assert second.image_url == "/other/image_b.png"


@pytest.mark.parametrize(
    ("first_kwargs", "second_kwargs"),
    [
        ({"prompt": "画图 A"}, {"prompt": "画图 B"}),
        ({"image_model": "image-model-a"}, {"image_model": "image-model-b"}),
        ({"size": "1024x1024"}, {"size": "1536x1024"}),
        ({"quality": "high"}, {"quality": "medium"}),
    ],
)
def test_generate_drawing_explanation_image_cache_misses_for_identity_changes(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    first_kwargs: dict[str, str],
    second_kwargs: dict[str, str],
) -> None:
    """prompt、模型、尺寸或质量变化时应视为不同 provider cache identity。"""

    calls = {"count": 0}

    class _FakeImagesClient:
        """为每次真实生成返回不同字节，便于确认 miss。"""

        def generate(self, **kwargs):
            calls["count"] += 1
            return SimpleNamespace(
                data=[
                    SimpleNamespace(
                        b64_json=base64.b64encode(
                            f"generated-{calls['count']}".encode("ascii")
                        ).decode("ascii")
                    )
                ]
            )

    monkeypatch.setattr(
        "study_content_opt.providers.image_generation.build_openai_client",
        lambda settings, operation_name=None, route_override=None: SimpleNamespace(
            images=_FakeImagesClient()
        ),
    )

    first_settings = _build_settings(
        tmp_path,
        image_model=first_kwargs.get("image_model", "image-model-shared"),
    )
    second_settings = _build_settings(
        tmp_path,
        image_model=second_kwargs.get("image_model", "image-model-shared"),
    )
    first = generate_drawing_explanation_image(
        settings=first_settings,
        prompt=first_kwargs.get("prompt", "相同 prompt"),
        output_dir=tmp_path / "artifacts" / "first",
        output_stem="first",
        asset_url_builder=lambda path: f"/assets/{path.name}",
        size=first_kwargs.get("size", "1024x1024"),
        quality=first_kwargs.get("quality", "high"),
    )
    second = generate_drawing_explanation_image(
        settings=second_settings,
        prompt=second_kwargs.get("prompt", "相同 prompt"),
        output_dir=tmp_path / "artifacts" / "second",
        output_stem="second",
        asset_url_builder=lambda path: f"/assets/{path.name}",
        size=second_kwargs.get("size", "1024x1024"),
        quality=second_kwargs.get("quality", "high"),
    )

    assert calls["count"] == 2
    assert first.cache_hit is False
    assert second.cache_hit is False
    assert first.artifact_path.read_bytes() == b"generated-1"
    assert second.artifact_path.read_bytes() == b"generated-2"


def test_generate_drawing_explanation_image_does_not_cache_errors(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """远端错误不能写入 provider cache，后续成功请求应真实调用图片端点。"""

    settings = _build_settings(tmp_path)
    calls = {"count": 0}

    class _TransientGatewayError(RuntimeError):
        """模拟不可缓存的最终上游错误。"""

        status_code = 500

    class _FakeImagesClient:
        """第一次调用失败，第二次调用成功。"""

        def generate(self, **kwargs):
            calls["count"] += 1
            if calls["count"] <= 3:
                raise _TransientGatewayError("temporary upstream error")
            return SimpleNamespace(
                data=[
                    SimpleNamespace(
                        b64_json=base64.b64encode(b"after-error-success").decode("ascii")
                    )
                ]
            )

    monkeypatch.setattr(
        "study_content_opt.providers.image_generation.build_openai_client",
        lambda settings, operation_name=None, route_override=None: SimpleNamespace(
            images=_FakeImagesClient()
        ),
    )
    monkeypatch.setattr(
        "study_content_opt.providers.image_generation.time.sleep",
        lambda seconds: None,
    )

    with pytest.raises(ImageGenerationProviderError):
        generate_drawing_explanation_image(
            settings=settings,
            prompt="错误后重试的图",
            output_dir=tmp_path / "artifacts" / "failed",
            output_stem="failed",
            asset_url_builder=lambda path: f"/assets/{path.name}",
        )

    result = generate_drawing_explanation_image(
        settings=settings,
        prompt="错误后重试的图",
        output_dir=tmp_path / "artifacts" / "succeeded",
        output_stem="succeeded",
        asset_url_builder=lambda path: f"/assets/{path.name}",
    )

    assert calls["count"] == 4
    assert result.cache_hit is False
    assert result.artifact_path.read_bytes() == b"after-error-success"


def test_generate_drawing_explanation_image_does_not_cache_unsupported_payload(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """不支持的上游 payload 不能写入 provider cache。"""

    settings = _build_settings(tmp_path)
    calls = {"count": 0}

    class _FakeImagesClient:
        """第一次返回不支持 payload，第二次返回合法图片。"""

        def generate(self, **kwargs):
            calls["count"] += 1
            if calls["count"] == 1:
                return SimpleNamespace(data=[SimpleNamespace()])
            return SimpleNamespace(
                data=[
                    SimpleNamespace(
                        b64_json=base64.b64encode(b"valid-after-payload-error").decode("ascii")
                    )
                ]
            )

    monkeypatch.setattr(
        "study_content_opt.providers.image_generation.build_openai_client",
        lambda settings, operation_name=None, route_override=None: SimpleNamespace(
            images=_FakeImagesClient()
        ),
    )

    with pytest.raises(ImageGenerationProviderError):
        generate_drawing_explanation_image(
            settings=settings,
            prompt="payload 错误后重试的图",
            output_dir=tmp_path / "artifacts" / "failed_payload",
            output_stem="failed_payload",
            asset_url_builder=lambda path: f"/assets/{path.name}",
        )

    result = generate_drawing_explanation_image(
        settings=settings,
        prompt="payload 错误后重试的图",
        output_dir=tmp_path / "artifacts" / "succeeded_payload",
        output_stem="succeeded_payload",
        asset_url_builder=lambda path: f"/assets/{path.name}",
    )

    assert calls["count"] == 2
    assert result.cache_hit is False
    assert result.artifact_path.read_bytes() == b"valid-after-payload-error"


def test_generate_drawing_explanation_image_ignores_corrupted_provider_cache(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """cache metadata 存在但图片缺失时，应旁路损坏缓存并重新生成。"""

    settings = _build_settings(tmp_path)
    calls = {"count": 0}

    class _FakeImagesClient:
        """返回可用于重建 cache 的图片客户端桩。"""

        def generate(self, **kwargs):
            calls["count"] += 1
            return SimpleNamespace(
                data=[
                    SimpleNamespace(
                        b64_json=base64.b64encode(b"rebuilt-cache").decode("ascii")
                    )
                ]
            )

    monkeypatch.setattr(
        "study_content_opt.providers.image_generation.build_openai_client",
        lambda settings, operation_name=None, route_override=None: SimpleNamespace(
            images=_FakeImagesClient()
        ),
    )

    first = generate_drawing_explanation_image(
        settings=settings,
        prompt="会被破坏 cache 的图",
        output_dir=tmp_path / "artifacts" / "first",
        output_stem="first",
        asset_url_builder=lambda path: f"/assets/{path.name}",
    )
    for cached_image_path in (tmp_path / ".cache" / "image_generation").glob("*.png"):
        cached_image_path.unlink()
    second = generate_drawing_explanation_image(
        settings=settings,
        prompt="会被破坏 cache 的图",
        output_dir=tmp_path / "artifacts" / "second",
        output_stem="second",
        asset_url_builder=lambda path: f"/assets/{path.name}",
    )

    assert calls["count"] == 2
    assert first.cache_hit is False
    assert second.cache_hit is False
    assert second.artifact_path.read_bytes() == b"rebuilt-cache"
