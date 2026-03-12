from __future__ import annotations

from langchain_openai import ChatOpenAI

from study_content_opt.config import AppSettings


def build_text_model(settings: AppSettings) -> ChatOpenAI:
    if not settings.llm_model:
        raise RuntimeError("SCO_LLM_MODEL is not configured.")
    return ChatOpenAI(
        model=settings.llm_model,
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url,
        temperature=0,
    )


def build_vision_model(settings: AppSettings) -> ChatOpenAI:
    model_name = settings.vlm_model or settings.llm_model
    if not model_name:
        raise RuntimeError("SCO_VLM_MODEL or SCO_LLM_MODEL is not configured.")
    return ChatOpenAI(
        model=model_name,
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url,
        temperature=0,
    )

