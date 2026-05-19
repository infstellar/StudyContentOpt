"""Langfuse tracing helper 测试模块。

作用：
    验证 Langfuse 接入层的开关、降级和 metadata 构造语义。

调用场景：
    开发者调整 `study_content_opt.langfuse_tracing` 时运行本文件做回归验证。
"""

from __future__ import annotations

import sys
import types
from pathlib import Path

from study_content_opt.config import AppSettings
from study_content_opt.langfuse_tracing import build_langfuse_invoke_config


class _DummyLogger:
    """测试用日志收集器。

    作用：
        捕获 helper 写出的 info/warning/debug 调用，避免测试依赖真实 loguru sink。

    核心字段含义：
        `records` 按调用顺序保存日志级别、消息和结构化字段。

    调用场景：
        Langfuse tracing helper 单元测试中使用。
    """

    def __init__(self) -> None:
        self.records: list[tuple[str, str, dict[str, object]]] = []

    def info(self, message: str, **kwargs) -> None:
        """记录 info 日志。"""

        self.records.append(("info", message, kwargs))

    def warning(self, message: str, **kwargs) -> None:
        """记录 warning 日志。"""

        self.records.append(("warning", message, kwargs))

    def debug(self, message: str, **kwargs) -> None:
        """记录 debug 日志。"""

        self.records.append(("debug", message, kwargs))


class _FakeCallbackHandler:
    """测试用 Langfuse CallbackHandler。"""


def _reset_dotenv_flag(monkeypatch) -> None:
    """重置 helper 内部 dotenv 加载标记，保证不同测试互不影响。"""

    monkeypatch.setattr("study_content_opt.langfuse_tracing._DOTENV_LOADED", False)


def test_build_langfuse_invoke_config_returns_empty_when_disabled(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """显式关闭 tracing 时不应导入或初始化 Langfuse SDK。"""

    _reset_dotenv_flag(monkeypatch)
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_BASE_URL", raising=False)
    logger = _DummyLogger()

    config = build_langfuse_invoke_config(
        AppSettings(
            llm_model="test-model",
            langfuse_tracing_enabled=False,
            _env_file=None,
        ),
        transcript=tmp_path / "lesson.txt",
        slides=None,
        output_dir=tmp_path / "artifacts",
        course_cache_key="course-key",
        logger=logger,
    )

    assert config == {}
    assert ("info", "Langfuse tracing disabled", logger.records[0][2]) in logger.records


def test_build_langfuse_invoke_config_creates_low_sensitive_metadata(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """启用 tracing 时应返回 callbacks、session、tags 和低敏 metadata。"""

    _reset_dotenv_flag(monkeypatch)
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-test")
    monkeypatch.setenv("LANGFUSE_BASE_URL", "http://localhost:3028")
    fake_langchain_module = types.SimpleNamespace(CallbackHandler=_FakeCallbackHandler)
    monkeypatch.setitem(sys.modules, "langfuse.langchain", fake_langchain_module)
    transcript_path = tmp_path / "lesson.txt"
    transcript_path.write_text("secret transcript body", encoding="utf-8")
    logger = _DummyLogger()

    config = build_langfuse_invoke_config(
        AppSettings(
            llm_model="test-model",
            vlm_model="vision-model",
            langfuse_tracing_enabled=True,
            _env_file=None,
        ),
        transcript=transcript_path,
        slides=None,
        output_dir=tmp_path / "artifacts",
        course_cache_key="course-key",
        logger=logger,
    )

    assert isinstance(config["callbacks"][0], _FakeCallbackHandler)
    assert config["run_name"] == "study-content-opt.pipeline"
    assert config["metadata"]["langfuse_session_id"] == "course-key"
    assert config["metadata"]["langfuse_tags"] == [
        "study-content-opt",
        "system-a",
        "cli",
        "env:dev",
    ]
    assert config["metadata"]["transcript_path"] == str(transcript_path)
    assert "secret transcript body" not in str(config["metadata"])


def test_build_langfuse_invoke_config_degrades_when_callback_init_fails(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """CallbackHandler 初始化失败时应安全返回空 config。"""

    class _BrokenCallbackHandler:
        """初始化时抛错的测试 handler。"""

        def __init__(self) -> None:
            raise RuntimeError("boom")

    _reset_dotenv_flag(monkeypatch)
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-test")
    monkeypatch.setenv("LANGFUSE_BASE_URL", "http://localhost:3028")
    monkeypatch.setitem(
        sys.modules,
        "langfuse.langchain",
        types.SimpleNamespace(CallbackHandler=_BrokenCallbackHandler),
    )
    logger = _DummyLogger()

    config = build_langfuse_invoke_config(
        AppSettings(
            llm_model="test-model",
            langfuse_tracing_enabled=True,
            _env_file=None,
        ),
        transcript=tmp_path / "lesson.txt",
        slides=None,
        output_dir=tmp_path / "artifacts",
        course_cache_key="course-key",
        logger=logger,
    )

    assert config == {}
    assert any(
        level == "warning" and message == "Langfuse tracing initialization failed"
        for level, message, _payload in logger.records
    )
