"""provider 层图片拼图压缩模块。

作用：
    为结构化视觉模型调用提供通用的内联图片拼图、压缩和提示注入能力。

调用场景：
    `llm_cache.invoke_structured_output_with_cache()` 在请求体过大或多图请求失败后调用，
    将原始多模态输入转换成更少的拼图图片输入。
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from io import BytesIO
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from PIL import Image, ImageDraw, ImageFont, UnidentifiedImageError

IMAGE_COLLAGE_TRANSFORM_VERSION = "image_collage_v1"
IMAGE_COLLAGE_INSTRUCTION = (
    "The attached images may be compressed collages. "
    "Each tile label image_001, image_002, ... corresponds to the original image order. "
    "Use the textual PPT reference list for slide/page identity."
)
_DATA_URL_PREFIX = "data:image/"


class ImageCollageTransformError(ValueError):
    """图片拼图压缩准备失败。

    作用：
        明确区分“无法安全构造拼图请求”和 provider 原始调用失败。

    调用场景：
        调用方在预调用压缩或失败后重试准备阶段捕获该异常。
    """


@dataclass(frozen=True)
class ImageCollageTransformResult:
    """图片拼图压缩结果。

    作用：
        同时返回变换后的模型输入、数量统计和可写入缓存/trace 的元数据。

    核心字段：
        `invoke_input` 是变换后可直接发送给模型的输入；
        `metadata` 记录变换版本、触发原因和图片数量；
        `original_image_count` 与 `collage_image_count` 用于日志和断言。

    调用场景：
        provider 层完成拼图压缩后把该对象交给 LLM 调用和缓存身份构造逻辑。
    """

    invoke_input: Any
    metadata: dict[str, Any]
    original_image_count: int
    collage_image_count: int


@dataclass(frozen=True)
class _InlineImagePart:
    """可处理的内联图片 part。

    作用：
        记录图片在请求中的出现顺序和解码后的图像，避免拼图时丢失顺序。

    调用场景：
        `_extract_inline_images_from_content()` 扫描消息 content 时使用。
    """

    index: int
    image: Image.Image


def transform_invoke_input_to_image_collages(
    invoke_input: Any,
    *,
    trigger_reason: str,
    tile_max_side: int = 768,
    jpeg_quality: int = 80,
) -> ImageCollageTransformResult:
    """把通用多模态输入转换成拼图压缩输入。

    作用：
        提取所有内联 base64 图片，按每 4 张一组生成带序号标签的 JPEG 拼图，
        并把原消息中的图片 part 替换为拼图图片 part。

    关键输入输出：
        输入为 `invoke_structured_output_with_cache()` 的通用 `invoke_input`；
        输出为变换结果对象，包含新的 `invoke_input` 和变换元数据。

    调用场景：
        请求 payload 超过阈值时预先调用，或多图请求上游失败后用于同路由重试。
    """

    inline_images = _extract_inline_images_from_invoke_input(invoke_input)
    if not inline_images:
        raise ImageCollageTransformError("No inline base64 images available for collage.")

    collage_urls = _build_collage_data_urls(
        inline_images=inline_images,
        tile_max_side=tile_max_side,
        jpeg_quality=jpeg_quality,
    )
    transformed_input = _replace_images_with_collages(
        invoke_input=invoke_input,
        collage_urls=collage_urls,
    )
    metadata = {
        "version": IMAGE_COLLAGE_TRANSFORM_VERSION,
        "trigger_reason": trigger_reason,
        "original_image_count": len(inline_images),
        "collage_image_count": len(collage_urls),
        "tile_max_side": tile_max_side,
        "jpeg_quality": jpeg_quality,
    }
    return ImageCollageTransformResult(
        invoke_input=transformed_input,
        metadata=metadata,
        original_image_count=len(inline_images),
        collage_image_count=len(collage_urls),
    )


def _extract_inline_images_from_invoke_input(invoke_input: Any) -> list[_InlineImagePart]:
    """从通用调用输入中提取内联图片。

    作用：
        支持字符串、消息列表、LangChain message 和 dict message 等常见输入形态。

    关键输入输出：
        输入为任意调用输入；输出为按出现顺序排列的内联图片列表。

    调用场景：
        拼图变换前统计和解码图片时调用。
    """

    images: list[_InlineImagePart] = []
    if isinstance(invoke_input, str):
        return images
    if isinstance(invoke_input, (list, tuple)):
        for item in invoke_input:
            _extend_inline_images_from_message(item, images)
        return images
    _extend_inline_images_from_message(invoke_input, images)
    return images


def _extend_inline_images_from_message(message: Any, images: list[_InlineImagePart]) -> None:
    """从单条消息中追加内联图片。"""

    if isinstance(message, BaseMessage):
        _extract_inline_images_from_content(message.content, images)
        return
    if isinstance(message, dict):
        _extract_inline_images_from_content(message.get("content"), images)
        return
    if isinstance(message, list):
        _extract_inline_images_from_content(message, images)


def _extract_inline_images_from_content(content: Any, images: list[_InlineImagePart]) -> None:
    """递归扫描消息 content 中的内联图片 part。"""

    if isinstance(content, str):
        return
    if isinstance(content, dict):
        part_type = str(content.get("type", "")).strip().lower()
        if part_type in {"image_url", "input_image"}:
            image_url = _extract_image_url_value(content)
            if image_url.startswith(_DATA_URL_PREFIX):
                images.append(
                    _InlineImagePart(
                        index=len(images) + 1,
                        image=_decode_inline_image(image_url),
                    )
                )
            return
        _extract_inline_images_from_content(content.get("content"), images)
        return
    if isinstance(content, (list, tuple)):
        for item in content:
            _extract_inline_images_from_content(item, images)


def _decode_inline_image(data_url: str) -> Image.Image:
    """把内联 data URL 解码为 RGB 图片。"""

    try:
        _, encoded = data_url.split(",", 1)
        image_bytes = base64.b64decode(encoded, validate=True)
        image = Image.open(BytesIO(image_bytes))
        image.load()
    except (ValueError, OSError, UnidentifiedImageError) as error:
        raise ImageCollageTransformError("Failed to decode inline image.") from error

    if image.mode in {"RGBA", "LA"} or (
        image.mode == "P" and "transparency" in image.info
    ):
        # JPEG 不支持透明通道，统一铺白底，避免透明区域变黑。
        rgba_image = image.convert("RGBA")
        background = Image.new("RGBA", rgba_image.size, (255, 255, 255, 255))
        background.alpha_composite(rgba_image)
        return background.convert("RGB")
    return image.convert("RGB")


def _build_collage_data_urls(
    *,
    inline_images: list[_InlineImagePart],
    tile_max_side: int,
    jpeg_quality: int,
) -> list[str]:
    """根据内联图片列表生成拼图 data URL。"""

    collage_urls: list[str] = []
    for start in range(0, len(inline_images), 4):
        group = inline_images[start : start + 4]
        collage = _build_single_collage(group=group, tile_max_side=tile_max_side)
        buffer = BytesIO()
        collage.save(
            buffer,
            format="JPEG",
            quality=max(1, min(jpeg_quality, 95)),
            optimize=True,
        )
        encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
        collage_urls.append(f"data:image/jpeg;base64,{encoded}")
    return collage_urls


def _build_single_collage(
    *,
    group: list[_InlineImagePart],
    tile_max_side: int,
) -> Image.Image:
    """生成单张 2x2 拼图。"""

    tile_size = max(tile_max_side, 1)
    collage = Image.new("RGB", (tile_size * 2, tile_size * 2), (255, 255, 255))
    for group_index, image_part in enumerate(group):
        x_offset = (group_index % 2) * tile_size
        y_offset = (group_index // 2) * tile_size
        tile = _fit_image_to_tile(image_part.image, tile_size)
        collage.paste(tile, (x_offset, y_offset))
        _draw_tile_label(
            image=collage,
            label=f"image_{image_part.index:03d}",
            x=x_offset,
            y=y_offset,
        )
    return collage


def _fit_image_to_tile(image: Image.Image, tile_size: int) -> Image.Image:
    """把图片按比例缩放并居中放入固定 tile。"""

    fitted = Image.new("RGB", (tile_size, tile_size), (255, 255, 255))
    working = image.copy()
    working.thumbnail((tile_size, tile_size), Image.Resampling.LANCZOS)
    x_offset = (tile_size - working.width) // 2
    y_offset = (tile_size - working.height) // 2
    fitted.paste(working, (x_offset, y_offset))
    return fitted


def _draw_tile_label(*, image: Image.Image, label: str, x: int, y: int) -> None:
    """在 tile 左上角绘制序号标签。"""

    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default()
    padding = 4
    bbox = draw.textbbox((0, 0), label, font=font)
    width = bbox[2] - bbox[0]
    height = bbox[3] - bbox[1]
    rectangle = [
        x,
        y,
        x + width + padding * 2,
        y + height + padding * 2,
    ]
    draw.rectangle(rectangle, fill=(255, 255, 255), outline=(0, 0, 0))
    draw.text((x + padding, y + padding), label, fill=(0, 0, 0), font=font)


def _replace_images_with_collages(*, invoke_input: Any, collage_urls: list[str]) -> Any:
    """把原请求中的图片 part 替换为拼图图片 part。"""

    if isinstance(invoke_input, list):
        remaining_urls = list(collage_urls)
        return [
            _replace_images_in_message(item, remaining_urls=remaining_urls)
            for item in invoke_input
        ]
    if isinstance(invoke_input, tuple):
        remaining_urls = list(collage_urls)
        return tuple(
            _replace_images_in_message(item, remaining_urls=remaining_urls)
            for item in invoke_input
        )
    remaining_urls = list(collage_urls)
    return _replace_images_in_message(invoke_input, remaining_urls=remaining_urls)


def _replace_images_in_message(message: Any, *, remaining_urls: list[str]) -> Any:
    """替换单条消息中的图片 part。"""

    if isinstance(message, HumanMessage):
        return HumanMessage(
            content=_replace_images_in_content(message.content, remaining_urls=remaining_urls),
            additional_kwargs=message.additional_kwargs,
            response_metadata=message.response_metadata,
            name=message.name,
            id=message.id,
        )
    if isinstance(message, SystemMessage):
        return SystemMessage(
            content=_replace_images_in_content(message.content, remaining_urls=remaining_urls),
            additional_kwargs=message.additional_kwargs,
            response_metadata=message.response_metadata,
            name=message.name,
            id=message.id,
        )
    if isinstance(message, AIMessage):
        return AIMessage(
            content=_replace_images_in_content(message.content, remaining_urls=remaining_urls),
            additional_kwargs=message.additional_kwargs,
            response_metadata=message.response_metadata,
            name=message.name,
            id=message.id,
        )
    if isinstance(message, BaseMessage):
        return message.model_copy(
            update={
                "content": _replace_images_in_content(
                    message.content,
                    remaining_urls=remaining_urls,
                )
            }
        )
    if isinstance(message, dict):
        copied = dict(message)
        copied["content"] = _replace_images_in_content(
            copied.get("content"),
            remaining_urls=remaining_urls,
        )
        return copied
    if isinstance(message, list):
        return _replace_images_in_content(message, remaining_urls=remaining_urls)
    return message


def _replace_images_in_content(content: Any, *, remaining_urls: list[str]) -> Any:
    """替换消息 content 中的图片 part，并注入拼图说明。"""

    if isinstance(content, str):
        return f"{IMAGE_COLLAGE_INSTRUCTION}\n\n{content}"
    if isinstance(content, list):
        replaced_parts: list[Any] = []
        instruction_inserted = False
        emitted_collages = False
        for part in content:
            if _is_image_part(part):
                if not emitted_collages:
                    replaced_parts.extend(_build_collage_image_parts(remaining_urls))
                    remaining_urls.clear()
                    emitted_collages = True
                continue
            if (
                not instruction_inserted
                and isinstance(part, dict)
                and str(part.get("type", "")).strip().lower() in {"text", "input_text"}
            ):
                copied_part = dict(part)
                copied_part["text"] = (
                    f"{IMAGE_COLLAGE_INSTRUCTION}\n\n{copied_part.get('text', '')}"
                )
                replaced_parts.append(copied_part)
                instruction_inserted = True
                continue
            replaced_parts.append(_replace_images_in_content(part, remaining_urls=remaining_urls))

        if not instruction_inserted:
            replaced_parts.insert(0, {"type": "text", "text": IMAGE_COLLAGE_INSTRUCTION})
        if not emitted_collages and remaining_urls:
            replaced_parts.extend(_build_collage_image_parts(remaining_urls))
            remaining_urls.clear()
        return replaced_parts
    if isinstance(content, dict):
        if _is_image_part(content):
            if not remaining_urls:
                return content
            return _build_collage_image_parts(remaining_urls)
        copied = dict(content)
        copied["content"] = _replace_images_in_content(
            copied.get("content"),
            remaining_urls=remaining_urls,
        )
        return copied
    return content


def _build_collage_image_parts(collage_urls: list[str]) -> list[dict[str, Any]]:
    """构造拼图图片 content parts。"""

    return [
        {
            "type": "image_url",
            "image_url": {"url": collage_url},
        }
        for collage_url in collage_urls
    ]


def _is_image_part(part: Any) -> bool:
    """判断 content part 是否为图片。"""

    if not isinstance(part, dict):
        return False
    return str(part.get("type", "")).strip().lower() in {"image_url", "input_image"}


def _extract_image_url_value(part: dict[str, Any]) -> str:
    """从图片 part 中读取 URL 字符串。"""

    image_url = part.get("image_url")
    if isinstance(image_url, dict):
        image_url = image_url.get("url")
    if image_url is None:
        image_url = part.get("url")
    return str(image_url or "")
