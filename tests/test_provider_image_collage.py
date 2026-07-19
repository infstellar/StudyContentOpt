"""provider 图片拼图压缩测试模块。

作用：
    验证结构化视觉调用在 provider 层执行图片拼图、压缩和 prompt 说明注入。

调用场景：
    `add-provider-image-collage-fallback` 变更实现时作为图片变换辅助层的回归测试。
"""

from __future__ import annotations

import base64
from io import BytesIO

import pytest
from langchain_core.messages import HumanMessage
from PIL import Image

from study_content_opt.providers.image_collage import (
    IMAGE_COLLAGE_INSTRUCTION,
    ImageCollageTransformError,
    transform_invoke_input_to_image_collages,
)


def _make_data_url(
    *,
    color: tuple[int, int, int, int] = (255, 0, 0, 255),
    image_format: str = "PNG",
) -> str:
    """构造测试用内联图片 URL。

    作用：
        生成体积很小但可被 Pillow 解码的图片，便于测试拼图逻辑。

    关键输入输出：
        输入为 RGBA 颜色和图片格式；输出为 data URL 字符串。

    调用场景：
        本测试文件构造多模态 `HumanMessage` 时调用。
    """

    image = Image.new("RGBA", (24, 16), color)
    buffer = BytesIO()
    image.save(buffer, format=image_format)
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/{image_format.lower()};base64,{encoded}"


def _decode_data_url(data_url: str) -> Image.Image:
    """把 data URL 解码为 Pillow 图片对象。

    作用：
        让测试能检查拼图输出格式和尺寸。

    关键输入输出：
        输入为 `data:image/...;base64,...`；输出为已加载的图片对象。

    调用场景：
        断言拼图图片内容时调用。
    """

    encoded = data_url.split(",", 1)[1]
    return Image.open(BytesIO(base64.b64decode(encoded)))


def test_transform_invoke_input_to_image_collages_combines_35_images_into_9() -> None:
    """35 张内联图片应被按 4 合 1 转成 9 张 JPEG 拼图。"""

    invoke_input = [
        HumanMessage(
            content=[
                {"type": "text", "text": "请分析这些 PPT 图片。"},
                *[
                    {
                        "type": "image_url",
                        "image_url": {"url": _make_data_url(color=(index, 20, 40, 255))},
                    }
                    for index in range(35)
                ],
            ]
        )
    ]

    result = transform_invoke_input_to_image_collages(
        invoke_input,
        trigger_reason="payload_threshold",
        tile_max_side=64,
        jpeg_quality=80,
    )

    assert result.original_image_count == 35
    assert result.collage_image_count == 9
    assert result.metadata["version"]
    transformed_message = result.invoke_input[0]
    assert isinstance(transformed_message, HumanMessage)
    content = transformed_message.content
    assert isinstance(content, list)
    assert content[0]["type"] == "text"
    assert IMAGE_COLLAGE_INSTRUCTION in content[0]["text"]
    image_parts = [part for part in content if part.get("type") == "image_url"]
    assert len(image_parts) == 9
    first_collage_url = image_parts[0]["image_url"]["url"]
    assert first_collage_url.startswith("data:image/jpeg;base64,")
    first_collage = _decode_data_url(first_collage_url)
    assert first_collage.format == "JPEG"
    assert first_collage.size == (128, 128)


def test_transform_invoke_input_to_image_collages_preserves_remainder_and_label_pixels() -> None:
    """最后一组不足 4 张时应保留顺序，并只标注真实存在的图片。"""

    invoke_input = [
        HumanMessage(
            content=[
                {"type": "text", "text": "请分析这些图片。"},
                *[
                    {
                        "type": "image_url",
                        "image_url": {"url": _make_data_url(color=(40 * index, 30, 90, 255))},
                    }
                    for index in range(1, 6)
                ],
            ]
        )
    ]

    result = transform_invoke_input_to_image_collages(
        invoke_input,
        trigger_reason="payload_threshold",
        tile_max_side=32,
        jpeg_quality=90,
    )

    content = result.invoke_input[0].content
    image_parts = [part for part in content if part.get("type") == "image_url"]
    assert result.collage_image_count == 2

    second_collage = _decode_data_url(image_parts[1]["image_url"]["url"]).convert("RGB")
    assert second_collage.size == (64, 64)
    assert min(second_collage.getpixel((0, 0))) < 80
    assert all(channel > 235 for channel in second_collage.getpixel((48, 48)))


def test_transform_invoke_input_to_image_collages_flattens_transparency_to_white() -> None:
    """透明图片写入 JPEG 拼图时应使用白底，避免透明区域变黑。"""

    invoke_input = [
        HumanMessage(
            content=[
                {"type": "text", "text": "请分析透明图片。"},
                {
                    "type": "image_url",
                    "image_url": {"url": _make_data_url(color=(0, 255, 0, 0))},
                },
            ]
        )
    ]

    result = transform_invoke_input_to_image_collages(
        invoke_input,
        trigger_reason="payload_threshold",
        tile_max_side=32,
        jpeg_quality=90,
    )

    content = result.invoke_input[0].content
    image_parts = [part for part in content if part.get("type") == "image_url"]
    collage = _decode_data_url(image_parts[0]["image_url"]["url"]).convert("RGB")
    assert all(channel > 235 for channel in collage.getpixel((16, 16)))


def test_transform_invoke_input_to_image_collages_preserves_remote_urls_by_failing() -> None:
    """远程图片 URL 不应被下载或部分拼图。"""

    invoke_input = [
        HumanMessage(
            content=[
                {"type": "text", "text": "请分析远程图片。"},
                {"type": "image_url", "image_url": {"url": "https://example.com/a.png"}},
            ]
        )
    ]

    with pytest.raises(ImageCollageTransformError, match="No inline base64 images"):
        transform_invoke_input_to_image_collages(invoke_input, trigger_reason="retry_after_failure")


def test_transform_invoke_input_to_image_collages_rejects_invalid_base64() -> None:
    """图片无法完整解码时不得生成部分拼图请求。"""

    invoke_input = [
        HumanMessage(
            content=[
                {"type": "text", "text": "请分析坏图片。"},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64,not-valid"}},
            ]
        )
    ]

    with pytest.raises(ImageCollageTransformError, match="Failed to decode inline image"):
        transform_invoke_input_to_image_collages(invoke_input, trigger_reason="payload_threshold")
