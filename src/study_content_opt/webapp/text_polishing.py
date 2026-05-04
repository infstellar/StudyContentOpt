"""viewer 文本润色服务模块。

作用：
    在 webapp 层封装展示用文本润色能力，包括 prompt 构造、缓存键生成、
    模型调用和错误回退，确保该能力不写回原始学习材料产物。

调用场景：
    FastAPI `POST /api/text-polish` 接口和相关测试会复用这里的服务对象。
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from loguru import logger

from study_content_opt.config import AppSettings
from study_content_opt.providers.llm import invoke_text_model, resolve_model_route
from study_content_opt.webapp.models import (
    ViewerTextPolishingRequest,
    ViewerTextPolishingResponse,
)

VIEWER_TEXT_POLISHING_OPERATION = "viewer_text_polishing"


def build_viewer_text_polishing_source_hash(source_text: str) -> str:
    """计算用于缓存和去重的原文指纹。

    作用：
        用统一归一化规则把原文映射成稳定 hash，避免空白差异导致缓存误分裂。

    关键输入输出：
        输入为原始展示文本；输出为 sha256 十六进制字符串。

    调用场景：
        前端可自行生成 hash；后端也会在接收请求后再次计算确保一致。
    """

    normalized = source_text.replace("\r\n", "\n").strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def build_viewer_text_polishing_prompt(
    *,
    source_text: str,
    style_prompt: str = "",
) -> str:
    """构造统一的 viewer 文本润色 prompt。

    作用：
        把“降低 AI 味但不改事实”的约束集中在一处，供 section 和 fragment 共用。

    关键输入输出：
        输入为原文和可选文风补充要求；输出为完整 prompt 字符串。

    调用场景：
        `ViewerTextPolishingService` 在发起模型调用前调用。
    """

    style_block = f"\n- 额外文风要求：{style_prompt.strip()}" if style_prompt.strip() else ""
    return (
        "你是一个只负责润色展示文本的编辑器。\n"
        "请把下面的中文内容润色得更自然、更像人写的说明文字，重点是降低模板感、口号感和 AI 味。\n"
        "必须严格遵守以下要求：\n"
        "- 不要新增事实、例子、结论或引用。\n"
        "- 不要改变原意，不要删掉关键信息。\n"
        "- 原文中的 `[cite:...]` 标记如果存在，必须完整保留，不要改写格式。\n"
        "- 尽量保留原有 Markdown 结构、列表和强调格式。\n"
        "- 不要解释你做了什么，不要输出前言、后记或说明。\n"
        "- 只输出润色后的正文。"
        f"{style_block}\n\n"
        "原文如下：\n"
        "<<<SOURCE>>>\n"
        f"{source_text}\n"
        "<<<END>>>"
    )


def build_viewer_text_polishing_cache_key(
    *,
    settings: AppSettings,
    request: ViewerTextPolishingRequest,
) -> str:
    """为单次润色请求构造稳定缓存键。

    作用：
        把目标身份、原文 hash、模型路由和 prompt 版本绑定到同一键上，
        保证缓存命中与失效都可解释。

    调用场景：
        读写 viewer 文本润色缓存前调用。
    """

    route = resolve_model_route(
        settings,
        model_role="text",
        operation_name=VIEWER_TEXT_POLISHING_OPERATION,
    )
    parts = [
        request.target_type,
        request.target_id,
        request.source_hash,
        route.provider,
        route.model,
        settings.viewer_text_polishing_prompt_version,
    ]
    return "__".join(_sanitize_cache_key_component(item) for item in parts)


class ViewerTextPolishingService:
    """viewer 文本润色服务。

    作用：
        串联输入校验、prompt 构造、独立缓存和模型调用，
        对前端只暴露“成功结果或安全回退错误”两类响应。

    核心字段含义：
        `settings` 提供能力开关、最小长度阈值、缓存目录和模型路由配置。

    调用场景：
        FastAPI 文本润色接口在收到前端请求后调用。
    """

    def __init__(self, *, settings: AppSettings) -> None:
        """初始化 viewer 文本润色服务。"""

        self.settings = settings

    def polish_text(
        self,
        request: ViewerTextPolishingRequest,
    ) -> ViewerTextPolishingResponse:
        """执行单次 viewer 文本润色。

        作用：
            在不修改原始材料的前提下，为 section 或 fragment 返回展示层润色结果。

        关键输入输出：
            输入为目标身份、原文和原文 hash；
            输出为统一响应 DTO，成功时带润色文本，失败时带错误码。

        调用场景：
            `POST /api/text-polish` 路由直接调用。
        """

        normalized_source_text = request.source_text.strip()
        actual_source_hash = build_viewer_text_polishing_source_hash(request.source_text)
        normalized_request = request.model_copy(
            update={
                "source_text": normalized_source_text,
                "source_hash": actual_source_hash,
            }
        )
        if not self.settings.viewer_text_polishing_enabled:
            return self._build_error_response(
                request=normalized_request,
                error_code="disabled",
                error_message="viewer 文本润色能力当前未开启。",
            )
        if not normalized_source_text:
            return self._build_error_response(
                request=normalized_request,
                error_code="empty_text",
                error_message="原文为空，无法执行润色。",
            )
        if _count_meaningful_text_length(normalized_source_text) < (
            self.settings.viewer_text_polishing_min_length
        ):
            return self._build_error_response(
                request=normalized_request,
                error_code="text_too_short",
                error_message="文本长度低于最小润色阈值。",
            )

        cache_key = build_viewer_text_polishing_cache_key(
            settings=self.settings,
            request=normalized_request,
        )
        cache_path = self._build_cache_path(cache_key)
        cached_text = self._load_cached_text(cache_path=cache_path, request=normalized_request)
        if cached_text is not None:
            return ViewerTextPolishingResponse(
                target_type=normalized_request.target_type,
                target_id=normalized_request.target_id,
                source_hash=normalized_request.source_hash,
                status="success",
                polished_text=cached_text,
                cache_hit=True,
            )

        prompt = build_viewer_text_polishing_prompt(
            source_text=normalized_source_text,
            style_prompt=self.settings.viewer_text_polishing_style_prompt,
        )
        try:
            polished_text = invoke_text_model(
                settings=self.settings,
                prompt=prompt,
                operation_name=VIEWER_TEXT_POLISHING_OPERATION,
            ).strip()
        except Exception as error:
            logger.warning(
                "Viewer text polishing model invocation failed",
                operation_name=VIEWER_TEXT_POLISHING_OPERATION,
                target_type=normalized_request.target_type,
                target_id=normalized_request.target_id,
                error_type=type(error).__name__,
            )
            return self._build_error_response(
                request=normalized_request,
                error_code="model_error",
                error_message=str(error) or "润色模型调用失败。",
            )
        if not polished_text:
            return self._build_error_response(
                request=normalized_request,
                error_code="model_error",
                error_message="润色模型返回了空内容。",
            )

        self._write_cached_text(
            cache_path=cache_path,
            request=normalized_request,
            polished_text=polished_text,
        )
        return ViewerTextPolishingResponse(
            target_type=normalized_request.target_type,
            target_id=normalized_request.target_id,
            source_hash=normalized_request.source_hash,
            status="success",
            polished_text=polished_text,
            cache_hit=False,
        )

    def _build_cache_path(self, cache_key: str) -> Path:
        """根据缓存键解析 viewer 文本润色缓存文件路径。"""

        return (
            self.settings.cache_dir
            / self.settings.viewer_text_polishing_cache_subdir
            / f"{cache_key}.json"
        )

    def _load_cached_text(
        self,
        *,
        cache_path: Path,
        request: ViewerTextPolishingRequest,
    ) -> str | None:
        """读取并校验单条 viewer 文本润色缓存。"""

        if not cache_path.is_file():
            return None
        try:
            payload = json.loads(cache_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None
        if (
            payload.get("target_type") != request.target_type
            or payload.get("target_id") != request.target_id
            or payload.get("source_hash") != request.source_hash
        ):
            return None
        polished_text = str(payload.get("polished_text") or "").strip()
        return polished_text or None

    def _write_cached_text(
        self,
        *,
        cache_path: Path,
        request: ViewerTextPolishingRequest,
        polished_text: str,
    ) -> None:
        """把成功的润色结果写入独立缓存目录。"""

        route = resolve_model_route(
            self.settings,
            model_role="text",
            operation_name=VIEWER_TEXT_POLISHING_OPERATION,
        )
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(
            json.dumps(
                {
                    "target_type": request.target_type,
                    "target_id": request.target_id,
                    "source_hash": request.source_hash,
                    "prompt_version": self.settings.viewer_text_polishing_prompt_version,
                    "provider": route.provider,
                    "model": route.model,
                    "polished_text": polished_text,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    def _build_error_response(
        self,
        *,
        request: ViewerTextPolishingRequest,
        error_code: str,
        error_message: str,
    ) -> ViewerTextPolishingResponse:
        """构造统一的安全回退错误响应。"""

        return ViewerTextPolishingResponse(
            target_type=request.target_type,
            target_id=request.target_id,
            source_hash=request.source_hash,
            status="error",
            cache_hit=False,
            error_code=error_code,
            error_message=error_message,
        )


def _count_meaningful_text_length(source_text: str) -> int:
    """统计去掉空白后的有效文本长度。"""

    return len(re.sub(r"\s+", "", source_text))


def _sanitize_cache_key_component(value: str) -> str:
    """把缓存键片段规整为文件系统友好的短字符串。"""

    normalized = re.sub(r"[^0-9A-Za-z._-]+", "_", value.strip())
    normalized = normalized.strip("_")
    return normalized or "unknown"
