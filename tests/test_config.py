"""应用配置加载测试模块。

作用：
    验证 `AppSettings` 对结构化配置文件和环境变量的解析优先级。

调用场景：
    开发者调整配置来源、字段类型或 `.env` 兼容逻辑后，运行本文件做回归验证。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from study_content_opt.config import AppSettings

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _write_route_file(path: Path, content: str) -> Path:
    """写入临时路由链配置文件并返回路径。

    关键输入输出：
        输入为目标路径和文件内容；
        输出为可传入 `AppSettings` 的配置文件路径。

    调用场景：
        配置层测试需要构造 YAML 或 JSON 路由链文件时使用。
    """

    path.write_text(content, encoding="utf-8")
    return path


def test_dev_user_header_is_disabled_by_default() -> None:
    """开发用户 header 必须默认关闭，避免未经确认便接受开发凭证。"""

    settings = AppSettings(llm_model="test-model", _env_file=None)

    assert getattr(settings, "dev_user_header_enabled", None) is False


def test_dev_user_header_can_be_enabled_from_env(monkeypatch) -> None:
    """本地联调需要模拟用户时，可通过显式环境变量开启开发凭证。"""

    monkeypatch.setenv("SCO_DEV_USER_HEADER_ENABLED", "true")

    settings = AppSettings(llm_model="test-model", _env_file=None)

    assert getattr(settings, "dev_user_header_enabled", None) is True


def test_user_data_dir_defaults_to_relative_infrastructure_path() -> None:
    """用户数据根默认保留相对目录名，留给后续业务接入层解析。"""

    settings = AppSettings(llm_model="test-model", _env_file=None)

    assert settings.user_data_dir == Path("user_data")
    assert not settings.user_data_dir.is_absolute()


def test_user_data_dir_can_be_overridden_from_env(monkeypatch, tmp_path: Path) -> None:
    """部署环境应能通过统一前缀覆盖用户数据共享父目录。"""

    configured_path = tmp_path / "tenant-data"
    monkeypatch.setenv("SCO_USER_DATA_DIR", str(configured_path))

    settings = AppSettings(llm_model="test-model", _env_file=None)

    assert settings.user_data_dir == configured_path


def test_course_material_upstream_settings_have_server_side_defaults() -> None:
    """课程同步网络边界应由应用配置提供稳定默认值。"""

    settings = AppSettings(llm_model="test-model", _env_file=None)

    assert settings.course_materials_api_base_url == "http://localhost:61225"
    assert settings.course_materials_connect_timeout_seconds == 5.0
    assert settings.course_materials_read_timeout_seconds == 120.0
    assert settings.course_materials_file_retry_count == 2
    assert settings.course_materials_allowed_origins == []


def test_course_material_upstream_settings_can_be_overridden_from_env(
    monkeypatch,
) -> None:
    """部署者应能通过环境变量配置上游和额外对象存储 origin。"""

    monkeypatch.setenv("SCO_COURSE_MATERIALS_API_BASE_URL", "https://courses.example")
    monkeypatch.setenv("SCO_COURSE_MATERIALS_CONNECT_TIMEOUT_SECONDS", "3.5")
    monkeypatch.setenv("SCO_COURSE_MATERIALS_READ_TIMEOUT_SECONDS", "90")
    monkeypatch.setenv("SCO_COURSE_MATERIALS_FILE_RETRY_COUNT", "4")
    monkeypatch.setenv(
        "SCO_COURSE_MATERIALS_ALLOWED_ORIGINS",
        '["https://assets.example"]',
    )

    settings = AppSettings(llm_model="test-model", _env_file=None)

    assert settings.course_materials_api_base_url == "https://courses.example"
    assert settings.course_materials_connect_timeout_seconds == 3.5
    assert settings.course_materials_read_timeout_seconds == 90.0
    assert settings.course_materials_file_retry_count == 4
    assert settings.course_materials_allowed_origins == ["https://assets.example"]


def test_loads_llm_operation_route_chains_from_yaml_file(tmp_path: Path) -> None:
    """未显式设置环境变量时，应从 YAML 文件加载并保持路由顺序。"""

    route_file = _write_route_file(
        tmp_path / "llm_route_chains.yaml",
        """
within_period_composition:
  - provider: google_genai
    model: gemini-3.1-pro
  - provider: openai
    model: gpt-5.5
    credential_source: fallback
""",
    )

    settings = AppSettings(
        llm_model="default-model",
        llm_operation_route_chains_file=route_file,
        _env_file=None,
    )

    routes = settings.llm_operation_route_chains["within_period_composition"]
    assert [route.provider for route in routes] == ["google_genai", "openai"]
    assert [route.model for route in routes] == ["gemini-3.1-pro", "gpt-5.5"]
    assert routes[1].credential_source == "fallback"


def test_loads_llm_operation_route_chains_from_json_file(tmp_path: Path) -> None:
    """未显式设置环境变量时，应从 JSON 文件加载路由链。"""

    route_file = _write_route_file(
        tmp_path / "llm_route_chains.json",
        json.dumps(
            {
                "system_b_answer_question": [
                    {"provider": "openai", "model": "gpt-5.5"},
                    {
                        "provider": "openai",
                        "model": "gpt-5.5",
                        "use_responses_api": False,
                    },
                ]
            }
        ),
    )

    settings = AppSettings(
        llm_model="default-model",
        llm_operation_route_chains_file=route_file,
        _env_file=None,
    )

    routes = settings.llm_operation_route_chains["system_b_answer_question"]
    assert len(routes) == 2
    assert routes[1].use_responses_api is False


def test_route_chains_file_can_be_selected_from_env(monkeypatch, tmp_path: Path) -> None:
    """路由链文件路径应可通过 `SCO_LLM_OPERATION_ROUTE_CHAINS_FILE` 指定。"""

    route_file = _write_route_file(
        tmp_path / "llm_route_chains.yaml",
        """
system_b_analyze_question:
  - provider: openai
    model: gpt-5.5
""",
    )
    monkeypatch.setenv("SCO_LLM_OPERATION_ROUTE_CHAINS_FILE", str(route_file))

    settings = AppSettings(llm_model="default-model", _env_file=None)

    routes = settings.llm_operation_route_chains["system_b_analyze_question"]
    assert routes[0].provider == "openai"
    assert routes[0].model == "gpt-5.5"


def test_env_route_chains_override_route_file(monkeypatch, tmp_path: Path) -> None:
    """显式环境变量应整体覆盖文件配置，而不是按 operation 合并。"""

    route_file = _write_route_file(
        tmp_path / "llm_route_chains.yaml",
        """
within_period_composition:
  - provider: google_genai
    model: gemini-3.1-pro
""",
    )
    monkeypatch.setenv(
        "SCO_LLM_OPERATION_ROUTE_CHAINS",
        json.dumps(
            {
                "within_period_composition": [
                    {"provider": "openai", "model": "gpt-5.5"},
                ]
            }
        ),
    )

    settings = AppSettings(
        llm_model="default-model",
        llm_operation_route_chains_file=route_file,
        _env_file=None,
    )

    routes = settings.llm_operation_route_chains["within_period_composition"]
    assert len(routes) == 1
    assert routes[0].provider == "openai"
    assert routes[0].model == "gpt-5.5"


def test_empty_env_route_chains_override_route_file(monkeypatch, tmp_path: Path) -> None:
    """显式空对象环境变量也应整体覆盖文件配置为空路由链。"""

    route_file = _write_route_file(
        tmp_path / "llm_route_chains.yaml",
        """
within_period_composition:
  - provider: google_genai
    model: gemini-3.1-pro
""",
    )
    monkeypatch.setenv("SCO_LLM_OPERATION_ROUTE_CHAINS", "{}")

    settings = AppSettings(
        llm_model="default-model",
        llm_operation_route_chains_file=route_file,
        _env_file=None,
    )

    assert settings.llm_operation_route_chains == {}


@pytest.mark.parametrize(
    ("filename", "content", "error_match"),
    [
        ("bad.yaml", "within_period_composition: [", "解析"),
        ("bad.json", "{", "解析"),
        ("bad.txt", "{}", "扩展名"),
        ("bad-structure.yaml", "- provider: openai", "结构"),
    ],
)
def test_route_chain_file_errors_are_explicit(
    tmp_path: Path,
    filename: str,
    content: str,
    error_match: str,
) -> None:
    """路由链文件错误应在配置构造阶段给出明确失败原因。"""

    route_file = _write_route_file(tmp_path / filename, content)

    with pytest.raises(ValueError, match=error_match):
        AppSettings(
            llm_model="default-model",
            llm_operation_route_chains_file=route_file,
            _env_file=None,
        )


def test_missing_route_chain_file_error_includes_path(tmp_path: Path) -> None:
    """配置的路由链文件不存在时，错误信息应包含路径。"""

    route_file = tmp_path / "missing.yaml"

    with pytest.raises(ValueError, match="missing.yaml"):
        AppSettings(
            llm_model="default-model",
            llm_operation_route_chains_file=route_file,
            _env_file=None,
        )


def test_loads_llm_writing_style_prompts_from_yaml_file(tmp_path: Path) -> None:
    """文风提示文件应保留空字符串和未配置字段的差异。"""

    style_file = tmp_path / "llm_writing_styles.yaml"
    style_file.write_text(
        """
version: 1
default: ""
providers:
  openai: 写作要自然清楚。
  google_genai: ""
models:
  openai:gpt-5.4: OpenAI 具体模型文风。
operations:
  within_period_composition:
    default: 组合正文文风。
    google_genai: ""
""",
        encoding="utf-8",
    )

    settings = AppSettings(
        llm_model="default-model",
        llm_writing_style_prompts_file=style_file,
        _env_file=None,
    )

    prompts = settings.llm_writing_style_prompts
    assert prompts is not None
    assert prompts.default == ""
    assert prompts.providers["openai"] == "写作要自然清楚。"
    assert prompts.providers["google_genai"] == ""
    assert prompts.models["openai:gpt-5.4"] == "OpenAI 具体模型文风。"
    assert prompts.operations["within_period_composition"]["google_genai"] == ""


def test_writing_style_prompt_file_errors_are_explicit(tmp_path: Path) -> None:
    """文风提示文件错误应包含路径和失败原因。"""

    style_file = tmp_path / "bad_writing_styles.yaml"
    style_file.write_text("providers:\n  openai:\n    nested: bad\n", encoding="utf-8")

    with pytest.raises(ValueError, match="bad_writing_styles.yaml"):
        AppSettings(
            llm_model="default-model",
            llm_writing_style_prompts_file=style_file,
            _env_file=None,
        )


def test_default_route_chain_files_register_system_b_concept_image_planner() -> None:
    """默认路由文件应登记 System B 概念图 planner，且 PPT 插入仍保留独立 operation。"""

    for route_file in [
        PROJECT_ROOT / "config" / "llm_route_chains.yaml",
        PROJECT_ROOT / "config" / "llm_route_chains.example.yaml",
    ]:
        settings = AppSettings(
            llm_model="default-model",
            llm_operation_route_chains_file=route_file,
            _env_file=None,
        )
        assert "ppt_line_insertion" in settings.llm_operation_route_chains
        assert "system_b_concept_image_enrichment_planner" in (
            settings.llm_operation_route_chains
        )
