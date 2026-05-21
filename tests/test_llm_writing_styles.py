"""LLM 文风提示解析测试模块。

作用：
    验证外部文风配置的匹配优先级、显式禁用和旧字段兼容回退。

调用场景：
    调整模型路由、prompt 构造或文风配置格式后运行，避免文风提示被错误注入。
"""

from __future__ import annotations

from pathlib import Path

from study_content_opt.config import AppSettings
from study_content_opt.providers.llm import LLMOperationOverride, ResolvedModelRoute
from study_content_opt.providers.llm_writing_styles import resolve_llm_writing_style


def _write_style_file(path: Path, content: str) -> Path:
    """写入测试用文风配置文件并返回路径。"""

    path.write_text(content, encoding="utf-8")
    return path


def test_resolves_writing_style_by_specificity(tmp_path: Path) -> None:
    """resolver 应按 operation 模型、operation provider、operation default 逐级匹配。"""

    style_file = _write_style_file(
        tmp_path / "llm_writing_styles.yaml",
        """
version: 1
default: 全局文风。
providers:
  openai: OpenAI provider 文风。
models:
  openai:gpt-5.4: OpenAI 模型文风。
operations:
  within_period_composition:
    default: composition 默认文风。
    openai: composition OpenAI 文风。
    openai:gpt-5.5: composition GPT-5.5 文风。
""",
    )
    settings = AppSettings(
        llm_model="gpt-5.4",
        llm_writing_style_prompts_file=style_file,
        _env_file=None,
    )

    result = resolve_llm_writing_style(
        settings,
        operation_name="within_period_composition",
        model_role="text",
        route_override=ResolvedModelRoute(provider="openai", model="gpt-5.5"),
    )

    assert result.style_instruction == "composition GPT-5.5 文风。"
    assert result.match_source == "operations.within_period_composition.openai:gpt-5.5"
    assert result.style_hash
    assert result.to_cache_payload()["injected"] is True


def test_explicit_empty_string_disables_fallback(tmp_path: Path) -> None:
    """命中空字符串时应关闭文风提示，并停止回退到旧环境变量。"""

    style_file = _write_style_file(
        tmp_path / "llm_writing_styles.yaml",
        """
version: 1
providers:
  openai: OpenAI provider 文风。
  google_genai: ""
""",
    )
    settings = AppSettings(
        llm_model="gpt-5.4",
        llm_writing_style_prompt="旧字段文风。",
        llm_writing_style_prompts_file=style_file,
        _env_file=None,
    )

    result = resolve_llm_writing_style(
        settings,
        operation_name="period_section_plan",
        model_role="text",
        route_override=ResolvedModelRoute(provider="google_genai", model="gemini-3.1-pro"),
    )

    assert result.style_instruction == ""
    assert result.match_source == "providers.google_genai"
    assert result.to_cache_payload()["injected"] is False


def test_unconfigured_operation_falls_back_to_model_and_provider(tmp_path: Path) -> None:
    """未配置 operation 时仍应使用 provider 或精确模型文风。"""

    style_file = _write_style_file(
        tmp_path / "llm_writing_styles.yaml",
        """
version: 1
providers:
  openai: OpenAI provider 文风。
models:
  openai:gpt-5.4: OpenAI 模型文风。
  openai:gpt-5.*: 通配符不应生效。
""",
    )
    settings = AppSettings(
        llm_model="gpt-5.4",
        llm_writing_style_prompts_file=style_file,
        _env_file=None,
    )

    exact_result = resolve_llm_writing_style(
        settings,
        operation_name="not_configured",
        model_role="text",
        route_override=ResolvedModelRoute(provider="openai", model="gpt-5.4"),
    )
    fallback_result = resolve_llm_writing_style(
        settings,
        operation_name="not_configured",
        model_role="text",
        route_override=ResolvedModelRoute(provider="openai", model="gpt-5.5"),
    )

    assert exact_result.style_instruction == "OpenAI 模型文风。"
    assert exact_result.match_source == "models.openai:gpt-5.4"
    assert fallback_result.style_instruction == "OpenAI provider 文风。"
    assert fallback_result.match_source == "providers.openai"


def test_legacy_prompt_is_used_only_when_yaml_has_no_match(tmp_path: Path) -> None:
    """YAML 完全未命中时才使用旧的单段文风字段。"""

    style_file = _write_style_file(
        tmp_path / "llm_writing_styles.yaml",
        """
version: 1
providers:
  openai: OpenAI provider 文风。
""",
    )
    settings = AppSettings(
        llm_model="gemini-3.1-pro",
        llm_provider="google_genai",
        llm_writing_style_prompt="旧字段文风。",
        llm_writing_style_prompts_file=style_file,
        _env_file=None,
    )

    result = resolve_llm_writing_style(
        settings,
        operation_name="period_section_plan",
        model_role="text",
    )

    assert result.style_instruction == "旧字段文风。"
    assert result.match_source == "env.SCO_LLM_WRITING_STYLE_PROMPT"


def test_resolver_uses_primary_route_and_not_fallback_route(tmp_path: Path) -> None:
    """第一版按主路由解析文风，不为 route chain fallback 重新生成 prompt。"""

    style_file = _write_style_file(
        tmp_path / "llm_writing_styles.yaml",
        """
version: 1
providers:
  google_genai: ""
  openai: OpenAI provider 文风。
""",
    )
    settings = AppSettings(
        llm_model="gpt-5.4",
        llm_writing_style_prompts_file=style_file,
        llm_operation_route_chains={
            "within_period_composition": [
                LLMOperationOverride(provider="google_genai", model="gemini-3.1-pro"),
                LLMOperationOverride(provider="openai", model="gpt-5.5"),
            ]
        },
        _env_file=None,
    )

    result = resolve_llm_writing_style(
        settings,
        operation_name="within_period_composition",
        model_role="text",
    )

    assert result.style_instruction == ""
    assert result.match_source == "providers.google_genai"
