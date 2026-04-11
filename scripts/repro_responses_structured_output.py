"""Responses API 结构化输出最小复现脚本。

作用：
    用最小提示词和最小 schema 复现当前 `Responses API + structured output`
    在兼容网关下可能出现的“响应已完成但 `output` 为空”问题。

调用场景：
    当 `segment_periods` 在 LangChain 的 `with_structured_output()` 解析阶段失败时，
    开发者可以先运行本脚本确认问题来自上游响应体，还是来自业务侧 prompt/schema。
"""

from __future__ import annotations

import json
import traceback
from typing import Annotated, Any, Literal

import typer
from langchain_openai import ChatOpenAI
from openai import OpenAI
from pydantic import BaseModel, ConfigDict, Field

from study_content_opt.config import AppSettings

app = typer.Typer(add_completion=False)


class ReproPeriodItem(BaseModel):
    """最小 period 项 schema。

    作用：
        用尽量少的字段模拟项目里的 period 结构化输出，
        避免把问题归因到业务 schema 过大或字段过多。

    关键输入输出：
        输入为模型结构化输出中的单个 period 对象；
        输出为本地用于校验的最小 Pydantic 模型。

    调用场景：
        原始 OpenAI SDK 路径和 LangChain structured output 路径都会复用。
    """

    model_config = ConfigDict(extra="forbid")

    start_subtitle_id: str = Field(description="起始字幕 ID。")
    end_subtitle_id: str = Field(description="结束字幕 ID。")
    title: str = Field(description="该 period 的标题。")


class ReproResponse(BaseModel):
    """最小结构化响应 schema。

    作用：
        只保留一个 `periods` 数组，用来测试 json_schema 结构化输出是否稳定返回。

    关键输入输出：
        输入为模型完整结构化输出；
        输出为本地用于校验的顶层 Pydantic 模型。

    调用场景：
        本脚本的两条复现链路都会以它作为目标 schema。
    """

    model_config = ConfigDict(extra="forbid")

    periods: list[ReproPeriodItem]


def build_repro_prompt() -> str:
    """构造最小复现提示词。

    作用：
        用极短的输入减少业务上下文对复现结果的干扰，
        把关注点收敛到 Responses API 的结构化输出能力上。

    关键输入输出：
        输出为单条字符串 prompt。

    调用场景：
        发起原始 OpenAI SDK 请求和 LangChain 请求前调用。
    """

    return (
        "请输出一个 periods 数组，且只包含 1 个对象。"
        "该对象需要包含 start_subtitle_id、end_subtitle_id、title 三个字段。"
        "示例语义可以是：从 sub_0001 到 sub_0003，标题为课程开场。"
    )


def build_openai_client(settings: AppSettings) -> OpenAI:
    """构造最小 OpenAI SDK 客户端。

    作用：
        直接绕过 LangChain，单独验证兼容网关对 Responses API 的原始返回是否正常。

    关键输入输出：
        输入为应用配置；
        输出为已经注入 `api_key` 和 `base_url` 的 OpenAI 客户端。

    调用场景：
        `run_raw_repro()` 在发起最小复现请求前调用。
    """

    return OpenAI(
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url,
        timeout=settings.llm_request_timeout_seconds,
        max_retries=settings.llm_max_retries,
    )


def build_langchain_model(settings: AppSettings) -> ChatOpenAI:
    """构造与项目当前配置一致的 LangChain 模型。

    作用：
        尽量保持和业务代码一致的 `Responses API` 相关参数，
        复现 `with_structured_output()` 的真实报错路径。

    关键输入输出：
        输入为应用配置；
        输出为尚未绑定 schema 的 `ChatOpenAI` 实例。

    调用场景：
        `run_langchain_repro()` 在执行最小 LangChain 复现前调用。
    """

    return ChatOpenAI(
        model=settings.llm_model,
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url,
        temperature=0,
        request_timeout=settings.llm_request_timeout_seconds,
        max_retries=settings.llm_max_retries,
        use_responses_api=settings.llm_openai_use_responses_api,
        use_previous_response_id=settings.llm_openai_use_previous_response_id,
        output_version=settings.llm_openai_output_version,
    )


def build_response_text_format() -> dict[str, Any]:
    """构造最小 json_schema 输出约束。

    作用：
        显式告诉 Responses API 使用结构化输出，而不是依赖 SDK 或 LangChain 的隐式包装。

    关键输入输出：
        输出为 `responses.create()` 可直接使用的 `text.format` 配置。

    调用场景：
        `run_raw_repro()` 在发请求时调用。
    """

    return {
        "format": {
            "type": "json_schema",
            "name": "ReproResponse",
            "schema": ReproResponse.model_json_schema(),
            "strict": True,
        }
    }


def summarize_raw_response(response: Any) -> dict[str, Any]:
    """提取原始响应中的关键调试字段。

    作用：
        聚焦展示是否出现 `status=completed` 但 `output=[]` 的异常现象，
        避免默认打印过长原始对象。

    关键输入输出：
        输入为 OpenAI SDK 的响应对象；
        输出为适合终端打印的摘要字典。

    调用场景：
        `run_raw_repro()` 在拿到响应后调用。
    """

    output = getattr(response, "output", None)
    output_text = getattr(response, "output_text", None)
    usage = getattr(response, "usage", None)
    usage_dict = usage.model_dump() if hasattr(usage, "model_dump") else usage
    return {
        "id": getattr(response, "id", None),
        "status": getattr(response, "status", None),
        "model": getattr(response, "model", None),
        "object": getattr(response, "object", None),
        "created_at": getattr(response, "created_at", None),
        "output_count": len(output) if isinstance(output, list) else None,
        "output_text": output_text,
        "has_incomplete_details": getattr(response, "incomplete_details", None) is not None,
        "usage": usage_dict,
    }


def summarize_chat_completion(response: Any) -> dict[str, Any]:
    """提取 chat.completions 响应中的关键调试字段。

    作用：
        统一展示结构化输出是否真正出现在 message content 中，
        方便与 Responses API 的空 `output` 现象做并排对比。

    关键输入输出：
        输入为 Chat Completions 响应对象；
        输出为适合终端打印的摘要字典。

    调用场景：
        `run_chat_completions_repro()` 在拿到响应后调用。
    """

    choices = getattr(response, "choices", None) or []
    first_choice = choices[0] if choices else None
    message = getattr(first_choice, "message", None) if first_choice is not None else None
    usage = getattr(response, "usage", None)
    usage_dict = usage.model_dump() if hasattr(usage, "model_dump") else usage
    return {
        "id": getattr(response, "id", None),
        "model": getattr(response, "model", None),
        "object": getattr(response, "object", None),
        "choices_count": len(choices),
        "finish_reason": getattr(first_choice, "finish_reason", None),
        "message_content": getattr(message, "content", None),
        "message_refusal": getattr(message, "refusal", None),
        "usage": usage_dict,
    }


def print_runtime_config(settings: AppSettings) -> None:
    """打印本次复现依赖的关键运行配置。

    作用：
        让排查时能快速确认请求是否仍然指向同一个模型和兼容网关。

    关键输入输出：
        输入为应用配置；
        输出为终端中的 JSON 文本。

    调用场景：
        脚本启动后首先打印一次。
    """

    print(
        json.dumps(
            {
                "llm_provider": settings.llm_provider,
                "llm_model": settings.llm_model,
                "openai_base_url": settings.openai_base_url,
                "llm_openai_use_responses_api": settings.llm_openai_use_responses_api,
                "llm_openai_output_version": settings.llm_openai_output_version,
                "llm_openai_use_previous_response_id": (
                    settings.llm_openai_use_previous_response_id
                ),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def run_raw_repro(settings: AppSettings, prompt: str, show_full_response: bool) -> None:
    """执行原始 OpenAI SDK 复现。

    作用：
        不经过 LangChain，直接观察兼容网关返回的响应体是否为空或异常。

    关键输入输出：
        输入为应用配置、prompt 和是否打印完整响应；
        输出为终端中的响应摘要和可选完整 JSON。

    调用场景：
        用户需要确认问题是否已经发生在上游返回阶段时调用。
    """

    client = build_openai_client(settings)
    response = client.responses.create(
        model=settings.llm_model,
        input=prompt,
        temperature=0,
        tool_choice="auto",
        truncation="disabled",
        text=build_response_text_format(),
    )
    print("=== RAW RESPONSES API SUMMARY ===")
    print(json.dumps(summarize_raw_response(response), ensure_ascii=False, indent=2))

    if show_full_response:
        print("=== RAW RESPONSES API FULL BODY ===")
        print(response.model_dump_json(indent=2))

    output = getattr(response, "output", None)
    if isinstance(output, list) and not output:
        print("检测到 `status=completed` 但 `output=[]`，这与日志中的异常现象一致。")


def run_chat_completions_repro(
    settings: AppSettings,
    prompt: str,
    show_full_response: bool,
) -> None:
    """执行原始 Chat Completions 复现。

    作用：
        验证同一兼容网关在 `chat.completions` 路径下，
        是否能正常返回结构化 JSON 内容。

    关键输入输出：
        输入为应用配置、prompt 和是否打印完整响应；
        输出为终端中的响应摘要、可选完整 JSON 以及解析结果。

    调用场景：
        用户需要对比 `Responses API` 与 `chat.completions` 的兼容性时调用。
    """

    client = build_openai_client(settings)
    response = client.chat.completions.create(
        model=settings.llm_model,
        messages=[
            {
                "role": "user",
                "content": prompt,
            }
        ],
        temperature=0,
        response_format={
            "type": "json_schema",
            "json_schema": {
                "name": "ReproResponse",
                "schema": ReproResponse.model_json_schema(),
                "strict": True,
            },
        },
    )
    print("=== RAW CHAT COMPLETIONS SUMMARY ===")
    print(json.dumps(summarize_chat_completion(response), ensure_ascii=False, indent=2))

    if show_full_response:
        print("=== RAW CHAT COMPLETIONS FULL BODY ===")
        print(response.model_dump_json(indent=2))

    choices = getattr(response, "choices", None) or []
    first_choice = choices[0] if choices else None
    message = getattr(first_choice, "message", None) if first_choice is not None else None
    content = getattr(message, "content", None)
    if isinstance(content, str) and content.strip():
        print("=== RAW CHAT COMPLETIONS PARSED JSON ===")
        parsed = ReproResponse.model_validate_json(content)
        print(parsed.model_dump_json(indent=2))
    else:
        print("chat.completions 未返回可解析的 message content。")


def run_langchain_repro(settings: AppSettings, prompt: str) -> None:
    """执行 LangChain structured output 复现。

    作用：
        复现项目里 `with_structured_output()` 的真实调用路径，
        验证是否会抛出与日志一致的解析异常。

    关键输入输出：
        输入为应用配置和 prompt；
        成功时输出结构化结果，失败时输出异常类型和完整堆栈。

    调用场景：
        用户需要确认项目中的报错是否能在最小脚本里稳定复现时调用。
    """

    print("=== LANGCHAIN STRUCTURED OUTPUT REPRO ===")
    model = build_langchain_model(settings).with_structured_output(ReproResponse)
    try:
        # 这里刻意保持和业务代码一致的调用方式，便于复现相同异常。
        result = ReproResponse.model_validate(model.invoke(prompt))
    except Exception as error:
        print(f"LangChain 异常类型: {type(error).__name__}")
        print(f"LangChain 异常信息: {error}")
        print("=== LANGCHAIN TRACEBACK ===")
        print(traceback.format_exc())
        return

    print("=== LANGCHAIN STRUCTURED OUTPUT RESULT ===")
    print(result.model_dump_json(indent=2))


@app.command()
def run(
    mode: Annotated[
        Literal["raw", "chat", "langchain", "both"],
        typer.Option(
            help="选择只复现 Responses API、只复现 chat.completions、只复现 LangChain，或组合复现。"
        ),
    ] = "both",
    show_full_response: Annotated[
        bool,
        typer.Option(help="是否打印原始 Responses API 返回的完整 JSON。"),
    ] = False,
    prompt: Annotated[
        str | None,
        typer.Option(help="可选自定义 prompt；留空时使用脚本内置最小 prompt。"),
    ] = None,
) -> None:
    """运行 Responses API 结构化输出最小复现。

    作用：
        这是一个单文件排障入口，用来快速验证当前网关和模型是否会返回空 `output`，
        以及该异常是否会继续触发 LangChain 的 structured output 解析失败。

    调用场景：
        例如：
        `uv run python scripts/repro_responses_structured_output.py --mode both`
    """

    settings = AppSettings()
    actual_prompt = prompt or build_repro_prompt()

    print("=== RUNTIME CONFIG ===")
    print_runtime_config(settings)
    print("=== PROMPT ===")
    print(actual_prompt)

    if mode in {"raw", "both"}:
        run_raw_repro(settings, actual_prompt, show_full_response=show_full_response)

    if mode in {"chat", "both"}:
        run_chat_completions_repro(
            settings,
            actual_prompt,
            show_full_response=show_full_response,
        )

    if mode in {"langchain", "both"}:
        run_langchain_repro(settings, actual_prompt)


if __name__ == "__main__":
    app()
