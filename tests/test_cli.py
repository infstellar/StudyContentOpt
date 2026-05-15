"""CLI 命令测试模块。

作用：
    验证 `study-content-opt run` 在显式文件模式与课程目录自动解析模式下的参数行为，
    并确保目录模式保持“严格报错、不做兜底”的约束。

调用场景：
    开发者调整 CLI 参数解析逻辑后，通过 pytest 运行本文件做回归验证。
"""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from study_content_opt.cli import app


class _DummyLogger:
    """测试用空日志对象。

    作用：
        提供与正式 logger 一致的方法接口，避免 CLI 测试依赖真实日志落盘。

    调用场景：
        `run` 命令在测试中被 monkeypatch 后使用。
    """

    def info(self, *_args, **_kwargs) -> None:
        """吞掉 info 日志调用。"""

    def debug(self, *_args, **_kwargs) -> None:
        """吞掉 debug 日志调用。"""

    def exception(self, *_args, **_kwargs) -> None:
        """吞掉 exception 日志调用。"""


class _DummyGraph:
    """测试用空图对象。

    作用：
        捕获 CLI 传入的初始状态，避免测试真正执行整条处理图。

    核心字段含义：
        `captured_state` 保存最近一次 `invoke()` 接收到的状态字典。

    调用场景：
        `run` 命令在测试中被 monkeypatch 后使用。
    """

    def __init__(self) -> None:
        self.captured_state: dict[str, str] | None = None

    def invoke(self, state: dict[str, str]) -> dict[str, object]:
        """记录 CLI 传入状态并返回最小成功结果。"""

        self.captured_state = state
        return {"artifact_paths": [], "validation_issues": []}


def _patch_cli_runtime(monkeypatch) -> _DummyGraph:
    """把 CLI 运行时依赖替换成轻量测试桩。

    作用：
        用空 logger 与空 graph 隔离外部副作用，让测试只关注参数解析结果。

    关键输入输出：
        输入为 pytest monkeypatch；输出为可供断言的 dummy graph。

    调用场景：
        每个 CLI 测试开始时调用。
    """

    dummy_graph = _DummyGraph()
    monkeypatch.setattr(
        "study_content_opt.cli.setup_logging",
        lambda *_args, **_kwargs: _DummyLogger(),
    )
    monkeypatch.setattr("study_content_opt.cli.build_graph", lambda _settings: dummy_graph)
    return dummy_graph


def test_run_accepts_course_dir_and_resolves_single_txt_and_pdf(
    tmp_path: Path, monkeypatch
) -> None:
    """验证 `--course-dir` 会严格解析目录中的唯一 txt 与 pdf 文件。"""

    course_dir = tmp_path / "courses" / "demo_course"
    course_dir.mkdir(parents=True)
    transcript_path = course_dir / "selected_subtitles_demo.txt"
    slide_path = course_dir / "course_slides.pdf"
    transcript_path.write_text("demo transcript", encoding="utf-8")
    slide_path.write_bytes(b"%PDF-1.4\n")
    output_dir = tmp_path / "artifacts" / "demo_course"
    dummy_graph = _patch_cli_runtime(monkeypatch)

    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "run",
            "--course-dir",
            str(course_dir),
            "--output-dir",
            str(output_dir),
        ],
    )

    assert result.exit_code == 0
    assert dummy_graph.captured_state is not None
    assert dummy_graph.captured_state["transcript_path"] == str(transcript_path)
    assert dummy_graph.captured_state["slide_path"] == str(slide_path)
    assert dummy_graph.captured_state["output_dir"] == str(output_dir)


def test_run_initializes_phoenix_tracing_before_graph_invoke(tmp_path: Path, monkeypatch) -> None:
    """验证 `run` 命令在执行图之前会触发 Phoenix tracing 初始化。"""

    transcript_path = tmp_path / "transcript.txt"
    slide_path = tmp_path / "slides.pdf"
    transcript_path.write_text("demo transcript", encoding="utf-8")
    slide_path.write_bytes(b"%PDF-1.4\n")
    dummy_graph = _patch_cli_runtime(monkeypatch)
    setup_calls: list[object] = []

    def fake_setup_tracing(settings) -> bool:
        """记录 tracing 初始化时收到的 settings。"""

        setup_calls.append(settings)
        return True

    monkeypatch.setattr("study_content_opt.cli.setup_tracing", fake_setup_tracing)
    monkeypatch.setenv("SCO_LLM_MODEL", "test-model")
    monkeypatch.setenv("SCO_PHOENIX_TRACING_ENABLED", "true")

    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "run",
            "--transcript",
            str(transcript_path),
            "--slides",
            str(slide_path),
        ],
    )

    assert result.exit_code == 0
    assert len(setup_calls) == 1
    assert setup_calls[0].phoenix_tracing_enabled is True
    assert dummy_graph.captured_state is not None


def test_run_rejects_course_dir_with_multiple_txt_files(tmp_path: Path, monkeypatch) -> None:
    """验证目录模式遇到多个字幕文件时会直接报错，而不是自行猜测。"""

    course_dir = tmp_path / "courses" / "broken_course"
    course_dir.mkdir(parents=True)
    (course_dir / "a.txt").write_text("a", encoding="utf-8")
    (course_dir / "b.txt").write_text("b", encoding="utf-8")
    (course_dir / "slides.pdf").write_bytes(b"%PDF-1.4\n")
    _patch_cli_runtime(monkeypatch)

    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "run",
            "--course-dir",
            str(course_dir),
        ],
    )

    assert result.exit_code != 0
    assert "必须且只能有 1 个字幕 txt 文件" in result.output


def test_webapp_uses_8174_as_default_port(monkeypatch) -> None:
    """验证 `webapp` 命令未显式传端口时默认监听 8174。"""

    captured: dict[str, object] = {}
    monkeypatch.setenv("SCO_LLM_MODEL", "test-model")

    def fake_create_webapp(*, artifacts_dir, settings):
        """返回一个可识别对象，避免测试真正创建 FastAPI 应用。"""

        captured["artifacts_dir"] = artifacts_dir
        captured["settings"] = settings
        return "fake-app"

    def fake_uvicorn_run(app_obj, *, host, port) -> None:
        """记录 uvicorn 启动参数，便于断言默认端口。"""

        captured["app"] = app_obj
        captured["host"] = host
        captured["port"] = port

    import sys
    import types

    monkeypatch.setattr("study_content_opt.cli.create_webapp", fake_create_webapp)
    monkeypatch.setitem(sys.modules, "uvicorn", types.SimpleNamespace(run=fake_uvicorn_run))

    runner = CliRunner()
    result = runner.invoke(app, ["webapp"])

    assert result.exit_code == 0
    assert captured["app"] == "fake-app"
    assert captured["settings"].llm_model
    assert captured["host"] == "0.0.0.0"
    assert captured["port"] == 8174
