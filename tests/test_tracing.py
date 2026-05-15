"""Phoenix tracing 初始化测试模块。

作用：
    验证 CLI 侧的 Phoenix 自动埋点初始化逻辑会按预期读取配置，
    并避免在同一进程内重复注册 instrumentation。

调用场景：
    开发者调整 tracing 初始化逻辑后，通过 pytest 运行本文件做最小回归验证。
"""

from __future__ import annotations

import sys
import types

from study_content_opt.config import AppSettings
from study_content_opt.tracing import _normalize_phoenix_http_endpoint, setup_tracing


def test_normalize_phoenix_http_endpoint_appends_traces_path() -> None:
    """基础 Phoenix 地址应被规范成 OTLP traces endpoint。"""

    assert _normalize_phoenix_http_endpoint(None) is None
    assert _normalize_phoenix_http_endpoint("http://127.0.0.1:6006") == (
        "http://127.0.0.1:6006/v1/traces"
    )
    assert _normalize_phoenix_http_endpoint("http://127.0.0.1:6006/") == (
        "http://127.0.0.1:6006/v1/traces"
    )
    assert _normalize_phoenix_http_endpoint("http://127.0.0.1:6006/v1/traces") == (
        "http://127.0.0.1:6006/v1/traces"
    )


def test_setup_tracing_registers_phoenix_auto_instrument_once(monkeypatch) -> None:
    """启用 Phoenix tracing 时应只注册一次自动埋点。"""

    register_calls: list[dict[str, object]] = []
    dotenv_calls: list[dict[str, object]] = []

    def fake_register(**kwargs):
        """记录 Phoenix 注册参数，避免测试依赖真实 SDK。"""

        register_calls.append(kwargs)
        return object()

    def fake_load_dotenv(*_args, **kwargs):
        """记录 dotenv 加载调用，确认初始化会补齐 `.env` 环境变量。"""

        dotenv_calls.append(kwargs)
        return True

    monkeypatch.setenv("PHOENIX_COLLECTOR_ENDPOINT", "http://127.0.0.1:6006")
    monkeypatch.setitem(sys.modules, "phoenix.otel", types.SimpleNamespace(register=fake_register))
    monkeypatch.setattr("study_content_opt.tracing.load_dotenv", fake_load_dotenv)
    monkeypatch.setattr("study_content_opt.tracing._TRACING_INITIALIZED", False)

    settings = AppSettings(
        llm_model="test-model",
        phoenix_tracing_enabled=True,
        phoenix_project_name="phoenix-test-project",
    )

    first_result = setup_tracing(settings)
    second_result = setup_tracing(settings)

    assert first_result is True
    assert second_result is False
    assert dotenv_calls == [{"override": False}]
    assert register_calls == [
        {
            "project_name": "phoenix-test-project",
            "auto_instrument": True,
            "batch": False,
            "endpoint": "http://127.0.0.1:6006/v1/traces",
            "protocol": "http/protobuf",
        }
    ]


def test_setup_tracing_skips_when_disabled(monkeypatch) -> None:
    """未启用 tracing 时不应尝试加载 Phoenix SDK。"""

    monkeypatch.setattr("study_content_opt.tracing._TRACING_INITIALIZED", False)
    settings = AppSettings(llm_model="test-model", phoenix_tracing_enabled=False)

    result = setup_tracing(settings)

    assert result is False
