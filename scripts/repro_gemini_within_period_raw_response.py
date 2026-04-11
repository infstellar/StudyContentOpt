"""Gemini `within_period_composition` 原始响应复现脚本。

作用：
    在不修改业务代码的前提下，直接复用项目现有的 prompt 构造逻辑与模型路由配置，
    单独抓取 Gemini 对 `within_period_composition` 的原始文本响应、元数据和
    structured output 解析异常，帮助定位“模型到底返回了什么”。

调用场景：
    当 `within_period_composition` 在 Gemini 路由上频繁出现 `OutputParserException` 时，
    开发者可以运行本脚本，把同一类 prompt 送给 Gemini 原生 `invoke()`，
    再对同一 prompt 走一次 `with_structured_output()`，对比两条路径的差异。
"""

from __future__ import annotations

import json
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any

import typer
from langchain_core.exceptions import OutputParserException
from pydantic import BaseModel

from study_content_opt.config import AppSettings
from study_content_opt.providers.llm import (
    ResolvedModelRoute,
    build_text_model,
    resolve_model_routes,
)
from study_content_opt.system_a.graphs.assembly.models import StrategyFragment
from study_content_opt.system_a.graphs.assembly.prompts import (
    build_within_period_composition_prompt,
    render_fragments_for_composition,
)
from study_content_opt.system_a.graphs.assembly.schemas import LLMComposedSectionResponse

app = typer.Typer(add_completion=False)


class ArtifactPeriodInput(BaseModel):
    """复现脚本使用的 period 输入对象。

    作用：
        从现有 `learning_material.json` 中抽取最小但足够真实的 period 标题、
        教学目标和 fragments，避免为了复现再运行一遍完整业务链。

    关键输入输出：
        输入来自离线产物 JSON；
        输出为脚本内部统一消费的最小 period 视图。

    调用场景：
        `load_period_input_from_artifact()` 在读取真实产物时返回该对象。
    """

    period_id: str
    title: str
    teaching_goal: str
    fragments: list[StrategyFragment]


def _find_gemini_route(settings: AppSettings) -> ResolvedModelRoute:
    """解析 `within_period_composition` 的 Gemini 路由。

    作用：
        优先复用项目现有的 operation 路由配置，避免脚本和业务使用不同模型来源。

    关键输入输出：
        输入为全局配置；
        输出为第一个 `provider == "google_genai"` 的路由对象。

    调用场景：
        脚本真正发起 Gemini 请求前调用。
    """

    routes = resolve_model_routes(
        settings,
        model_role="text",
        operation_name="within_period_composition",
    )
    for route in routes:
        if route.provider == "google_genai":
            return route
    raise RuntimeError(
        "未在 `within_period_composition` 的路由链中找到 Gemini 路由，请先检查环境配置。"
    )


def _load_json(path: Path) -> dict[str, Any]:
    """读取 JSON 文件。

    作用：
        为后续从离线产物中提取 period 和 fragments 提供统一入口。

    关键输入输出：
        输入为 JSON 文件路径；
        输出为反序列化后的字典对象。

    调用场景：
        `load_period_input_from_artifact()` 调用。
    """

    return json.loads(path.read_text(encoding="utf-8"))


def load_period_input_from_artifact(
    *,
    artifact_path: Path,
    period_id: str,
    fragment_limit: int,
) -> ArtifactPeriodInput:
    """从现有离线产物中抽取复现所需的最小输入。

    作用：
        使用已经生成好的 `learning_material.json` 作为 prompt 素材来源，
        让复现更贴近真实失败场景，同时避免重跑前置图节点。

    关键输入输出：
        输入为离线产物路径、目标 period 和参与复现的 fragment 数量上限；
        输出为包含 period 元信息和 fragments 的最小输入对象。

    调用场景：
        CLI 入口在构造 prompt 前调用。
    """

    payload = _load_json(artifact_path)
    period_payload = next(
        (item for item in payload["content_core"]["periods"] if item["period_id"] == period_id),
        None,
    )
    if period_payload is None:
        raise RuntimeError(f"在 {artifact_path} 中找不到 period_id={period_id}。")

    fragment_payloads = [
        item
        for item in payload["fragments"]
        if item.get("period_id") == period_id
        and item.get("source_tag") != "raw_material_restatement"
        and item.get("strategy_name") != "raw_material_restatement"
    ]
    if not fragment_payloads:
        raise RuntimeError(
            f"在 {artifact_path} 中找不到 period_id={period_id} 的可融合 fragments。"
        )

    selected_fragments = [
        StrategyFragment.model_validate(item)
        for item in fragment_payloads[: max(fragment_limit, 1)]
    ]
    return ArtifactPeriodInput(
        period_id=period_payload["period_id"],
        title=period_payload["title"],
        teaching_goal=period_payload["teaching_goal"],
        fragments=selected_fragments,
    )


def build_repro_prompt(period_input: ArtifactPeriodInput) -> str:
    """构造最小但贴近真实场景的 composition prompt。

    作用：
        直接复用业务中的 prompt 模板，把问题收敛到“Gemini 对这一类 prompt 的返回形态”。

    关键输入输出：
        输入为 period 最小输入对象；
        输出为可直接发给 Gemini 的 prompt 字符串。

    调用场景：
        发起原始调用和 structured output 调用前调用。
    """

    return build_within_period_composition_prompt(
        period_id=period_input.period_id,
        period_title=period_input.title,
        teaching_goal=period_input.teaching_goal,
        fragment_text=render_fragments_for_composition(period_input.fragments),
        integration_hint_text="\n".join(
            [
                "- 先按主题合并重复表达，再保留原有细节与 cite。",
                "- 尽量输出少量但完整的 sections，避免纯总结式压缩。",
                "- 保持 Markdown 标题层级清晰，段末保留 cite。",
            ]
        ),
        style_instruction="",
    )


def _json_safe(value: Any) -> Any:
    """把复杂对象递归转换成可 JSON 序列化的结构。

    作用：
        尽量保留 LangChain 消息对象、Pydantic 模型和异常对象中的调试信息，
        避免因为对象不可序列化而丢失关键上下文。

    关键输入输出：
        输入为任意 Python 对象；
        输出为 JSON 兼容对象。

    调用场景：
        脚本在落盘原始响应和异常信息时调用。
    """

    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, BaseModel):
        return _json_safe(value.model_dump(mode="json"))
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(item) for item in value]
    if hasattr(value, "model_dump") and callable(value.model_dump):
        try:
            return _json_safe(value.model_dump(mode="json"))
        except TypeError:
            return _json_safe(value.model_dump())
    if hasattr(value, "__dict__"):
        return {
            "__class__": type(value).__name__,
            **{
                key: _json_safe(item)
                for key, item in vars(value).items()
                if not key.startswith("_")
            },
        }
    return repr(value)


def _extract_exception_payload(error: Exception) -> dict[str, Any]:
    """提取异常中的关键调试字段。

    作用：
        对 `OutputParserException` 等异常统一采集 `llm_output`、错误类型和堆栈信息，
        便于后续设计本地 JSON 修复逻辑时判断输入格式。

    关键输入输出：
        输入为异常对象；
        输出为适合落盘分析的异常摘要。

    调用场景：
        structured output 调用失败后调用。
    """

    payload = {
        "error_type": type(error).__name__,
        "error_message": str(error),
        "traceback": traceback.format_exc(),
    }
    llm_output = getattr(error, "llm_output", None)
    if llm_output is not None:
        payload["llm_output"] = _json_safe(llm_output)
    return payload


def _extract_raw_response_payload(raw_response: Any) -> dict[str, Any]:
    """提取 Gemini 原始响应的关键字段。

    作用：
        在尽量少做假设的前提下保存 `content`、`response_metadata` 和 `usage_metadata`，
        帮助判断模型是否返回了 Markdown、fenced JSON 或其他混合格式。

    关键输入输出：
        输入为 `model.invoke()` 的返回对象；
        输出为适合调试分析的字典结果。

    调用场景：
        原始 `invoke()` 成功后调用。
    """

    payload = {
        "response_type": type(raw_response).__name__,
        "content": _json_safe(getattr(raw_response, "content", None)),
        "additional_kwargs": _json_safe(getattr(raw_response, "additional_kwargs", None)),
        "response_metadata": _json_safe(getattr(raw_response, "response_metadata", None)),
        "usage_metadata": _json_safe(getattr(raw_response, "usage_metadata", None)),
    }
    if hasattr(raw_response, "model_dump") and callable(raw_response.model_dump):
        try:
            payload["model_dump"] = _json_safe(raw_response.model_dump(mode="json"))
        except TypeError:
            payload["model_dump"] = _json_safe(raw_response.model_dump())
    return payload


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    """把调试结果写入 JSON 文件。"""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


@app.command()
def run(
    artifact_path: Path = typer.Option(
        Path("artifacts/courses_64598_1/learning_material.json"),
        help="用于构造复现 prompt 的离线产物路径。",
        exists=True,
        dir_okay=False,
        file_okay=True,
    ),
    period_id: str = typer.Option(
        "period_001",
        help="用于构造复现 prompt 的目标 period_id。",
    ),
    fragment_limit: int = typer.Option(
        4,
        min=1,
        help="参与复现的可融合 fragment 数量上限。",
    ),
    output_dir: Path = typer.Option(
        Path("artifacts/debug_repros"),
        help="调试结果写出目录。",
        file_okay=False,
        dir_okay=True,
    ),
) -> None:
    """执行 Gemini 原始响应与 structured output 复现。

    作用：
        同一 prompt 下先抓原始响应，再抓 structured output 异常，
        让开发者能直接看到 Gemini 偏离 schema 的具体形态。

    调用场景：
        例如：
        `python scripts/repro_gemini_within_period_raw_response.py run --period-id period_001`
    """

    settings = AppSettings()
    gemini_route = _find_gemini_route(settings)
    period_input = load_period_input_from_artifact(
        artifact_path=artifact_path,
        period_id=period_id,
        fragment_limit=fragment_limit,
    )
    prompt = build_repro_prompt(period_input)
    raw_model = build_text_model(
        settings,
        operation_name="within_period_composition",
        route_override=gemini_route,
    )

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = output_dir / f"gemini_within_period_{period_id}_{timestamp}.json"

    result_payload: dict[str, Any] = {
        "runtime": {
            "provider": gemini_route.provider,
            "model": gemini_route.model,
            "base_url": gemini_route.base_url,
            "period_id": period_input.period_id,
            "fragment_limit": fragment_limit,
            "prompt_length": len(prompt),
            "artifact_path": str(artifact_path),
        },
        "selected_fragments": [
            {
                "cite_id": item.cite_id,
                "strategy_name": item.strategy_name,
                "content_type": item.content_type,
                "content_preview": item.content[:200],
            }
            for item in period_input.fragments
        ],
        "prompt_preview": prompt[:4000],
    }

    try:
        raw_response = raw_model.invoke(prompt)
        result_payload["raw_invoke"] = {
            "ok": True,
            "payload": _extract_raw_response_payload(raw_response),
        }
    except Exception as error:  # pragma: no cover - 这里是调试脚本的运行时保护
        result_payload["raw_invoke"] = {
            "ok": False,
            "payload": _extract_exception_payload(error),
        }

    try:
        structured_result = raw_model.with_structured_output(
            LLMComposedSectionResponse
        ).invoke(prompt)
        result_payload["structured_invoke"] = {
            "ok": True,
            "payload": _json_safe(structured_result),
        }
    except OutputParserException as error:
        result_payload["structured_invoke"] = {
            "ok": False,
            "payload": _extract_exception_payload(error),
        }
    except Exception as error:  # pragma: no cover - 这里是调试脚本的运行时保护
        result_payload["structured_invoke"] = {
            "ok": False,
            "payload": _extract_exception_payload(error),
        }

    _write_json(output_path, result_payload)
    print(f"调试结果已写入: {output_path}")


if __name__ == "__main__":
    app()
