"""模型工厂模块。

作用：
    统一创建文本模型和视觉模型实例，隔离 provider 细节。

调用场景：
    当启发式节点替换成真实 LLM/VLM 调用后，会从这里构造模型。
"""

from __future__ import annotations

from langchain_openai import ChatOpenAI

from study_content_opt.config import AppSettings


def build_text_model(settings: AppSettings) -> ChatOpenAI:
    """创建文本模型实例。

    作用：
        用于 period/chunk 切分、总结和结构化输出等文本推理任务。

    调用场景：
        后续真实文本节点初始化时调用。
    """

    if not settings.llm_model:
        raise RuntimeError("SCO_LLM_MODEL is not configured.")
    return ChatOpenAI(
        model=settings.llm_model,
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url,
        temperature=0,
        request_timeout=settings.llm_request_timeout_seconds,
        max_retries=settings.llm_max_retries,
    )


def build_vision_model(settings: AppSettings) -> ChatOpenAI:
    """创建视觉模型实例。

    作用：
        用于理解图片型 slide、板书、公式布局等视觉内容。

    调用场景：
        后续真实 VLM 节点初始化时调用。
    """

    model_name = settings.vlm_model or settings.llm_model
    if not model_name:
        raise RuntimeError("SCO_VLM_MODEL or SCO_LLM_MODEL is not configured.")
    return ChatOpenAI(
        model=model_name,
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url,
        temperature=0,
        request_timeout=settings.llm_request_timeout_seconds,
        max_retries=settings.llm_max_retries,
    )
