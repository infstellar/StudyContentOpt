"""CLI 命令测试模块。

作用：
    验证 `study-content-opt run` 在显式文件模式与课程目录自动解析模式下的参数行为，
    并确保目录模式保持“严格报错、不做兜底”的约束。

调用场景：
    开发者调整 CLI 参数解析逻辑后，通过 pytest 运行本文件做回归验证。
"""

from __future__ import annotations

import json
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


class _CapturingLogger(_DummyLogger):
    """测试用日志捕获对象。

    作用：
        保存 CLI 写出的 info 日志消息和结构化字段，用于断言收尾摘要已进入日志。

    核心字段含义：
        `infos` 按调用顺序保存 `(message, extra)` 元组。

    调用场景：
        验证终端收尾输出同步写入 logger 时使用。
    """

    def __init__(self) -> None:
        self.infos: list[tuple[str, dict[str, object]]] = []

    def info(self, message: str, **kwargs) -> None:
        """记录 info 日志的消息和结构化字段。"""

        self.infos.append((message, kwargs))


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
        self.captured_config: dict[str, object] | None = None

    def invoke(
        self,
        state: dict[str, str],
        config: dict[str, object] | None = None,
    ) -> dict[str, object]:
        """记录 CLI 传入状态和可选 config，并返回最小成功结果。"""

        self.captured_state = state
        self.captured_config = config
        return {"artifact_paths": [], "validation_issues": []}


class _FailingGraph:
    """测试用失败图对象。

    作用：
        模拟系统 A 主图在执行期间抛出业务异常，验证 CLI 仍会刷新 Langfuse。

    调用场景：
        Langfuse flush finally 语义测试中使用。
    """

    def invoke(
        self,
        state: dict[str, str],
        config: dict[str, object] | None = None,
    ) -> dict[str, object]:
        """抛出固定异常，模拟主图失败。"""

        raise RuntimeError("graph failed")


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


def _patch_langfuse_cli_runtime(
    monkeypatch,
    *,
    invoke_config: dict[str, object] | None = None,
) -> list[str]:
    """替换 CLI 中的 Langfuse helper，避免测试依赖真实 Langfuse 服务。"""

    flush_calls: list[str] = []
    monkeypatch.setattr(
        "study_content_opt.cli.build_langfuse_invoke_config",
        lambda *_args, **_kwargs: invoke_config or {},
    )
    monkeypatch.setattr(
        "study_content_opt.cli.flush_langfuse_traces",
        lambda _logger: flush_calls.append("flushed"),
    )
    return flush_calls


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
    flush_calls = _patch_langfuse_cli_runtime(monkeypatch)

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
    assert dummy_graph.captured_config is None
    assert flush_calls == ["flushed"]


def test_run_accepts_course_identity_and_uses_registered_artifact_path(
    tmp_path: Path, monkeypatch
) -> None:
    """验证课程身份模式会通过注册表选择产物目录并传递 material_key。"""

    course_dir = tmp_path / "courses" / "71998" / "13"
    course_dir.mkdir(parents=True)
    transcript_path = course_dir / "subtitle_ragflow.txt"
    slide_path = course_dir / "ppt_71998_557998.pdf"
    transcript_path.write_text("demo transcript", encoding="utf-8")
    slide_path.write_bytes(b"%PDF-1.4\n")
    registry_path = tmp_path / "courses" / "course_registry.json"
    registry_path.write_text(
        json.dumps(
            {
                "categories": {
                    "71998": {
                        "name": "信号与系统",
                        "system_b_path": "71998",
                        "materials": [
                            {
                                "material_key": "courses_71998_13",
                                "artifact_path": "71998/courses_71998_13",
                            }
                        ],
                    }
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SCO_LLM_MODEL", "test-model")
    dummy_graph = _patch_cli_runtime(monkeypatch)
    flush_calls = _patch_langfuse_cli_runtime(monkeypatch)

    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "run",
            "--course-id",
            "71998",
            "--lesson-id",
            "13",
        ],
    )

    assert result.exit_code == 0
    assert dummy_graph.captured_state is not None
    assert dummy_graph.captured_state["transcript_path"] == str(transcript_path)
    assert dummy_graph.captured_state["slide_path"] == str(slide_path)
    assert dummy_graph.captured_state["output_dir"] == str(
        tmp_path / "artifacts" / "71998" / "courses_71998_13"
    )
    assert dummy_graph.captured_state["material_key"] == "courses_71998_13"
    assert flush_calls == ["flushed"]


def test_run_maps_legacy_lesson_order_to_stable_sub_id(
    tmp_path: Path, monkeypatch
) -> None:
    """验证 CLI 课程身份模式会按当前 manifest 把旧序号映射到 sub_id。"""

    course_root = tmp_path / "courses" / "71998"
    course_dir = course_root / "524606"
    course_dir.mkdir(parents=True)
    transcript_path = course_dir / "subtitle_ragflow.txt"
    slide_path = course_dir / "ppt_71998_524606.pdf"
    transcript_path.write_text("demo transcript", encoding="utf-8")
    slide_path.write_bytes(b"%PDF-1.4\n")
    (course_root / ".course_materials_manifest.json").write_text(
        json.dumps(
            {
                "course_id": "71998",
                "lessons": [
                    {
                        "order": 1,
                        "sub_id": "524606",
                        "title": "2026-03-16第1-2节",
                        "video_name": "第一课",
                        "files": [],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (tmp_path / "courses" / "course_registry.json").write_text(
        json.dumps(
            {
                "categories": {
                    "71998": {
                        "name": "信号与系统",
                        "system_b_path": "71998",
                        "materials": [
                            {
                                "material_key": "courses_71998_524606",
                                "artifact_path": "71998/courses_71998_524606",
                            }
                        ],
                    }
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SCO_LLM_MODEL", "test-model")
    dummy_graph = _patch_cli_runtime(monkeypatch)
    flush_calls = _patch_langfuse_cli_runtime(monkeypatch)

    result = CliRunner().invoke(
        app,
        [
            "run",
            "--course-id",
            "71998",
            "--lesson-id",
            "1",
        ],
    )

    assert result.exit_code == 0
    assert dummy_graph.captured_state is not None
    assert dummy_graph.captured_state["transcript_path"] == str(transcript_path)
    assert dummy_graph.captured_state["slide_path"] == str(slide_path)
    assert dummy_graph.captured_state["output_dir"] == str(
        tmp_path / "artifacts" / "71998" / "courses_71998_524606"
    )
    assert dummy_graph.captured_state["material_key"] == "courses_71998_524606"
    assert flush_calls == ["flushed"]


def test_enrich_material_uses_canonical_course_identity(
    tmp_path: Path, monkeypatch
) -> None:
    """System B enrichment CLI 应复用课程身份解析，旧序号映射到 stable sub_id。"""

    course_root = tmp_path / "courses" / "71998"
    course_dir = course_root / "524606"
    course_dir.mkdir(parents=True)
    (course_dir / "subtitle_ragflow.txt").write_text("demo transcript", encoding="utf-8")
    (course_dir / "ppt_71998_524606.pdf").write_bytes(b"%PDF-1.4\n")
    (course_root / ".course_materials_manifest.json").write_text(
        json.dumps(
            {
                "course_id": "71998",
                "lessons": [
                    {
                        "order": 1,
                        "sub_id": "524606",
                        "title": "2026-03-16第1-2节",
                        "video_name": "第一课",
                        "files": [],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (tmp_path / "courses" / "course_registry.json").write_text(
        json.dumps(
            {
                "categories": {
                    "71998": {
                        "name": "信号与系统",
                        "system_b_path": "71998",
                        "materials": [
                            {
                                "material_key": "courses_71998_524606",
                                "artifact_path": "71998/courses_71998_524606",
                            }
                        ],
                    }
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    material_dir = tmp_path / "artifacts" / "71998" / "courses_71998_524606"
    material_dir.mkdir(parents=True)
    (material_dir / "learning_material.json").write_text("{}", encoding="utf-8")
    captured: dict[str, object] = {}

    class _FakeEnrichmentService:
        """捕获 CLI 传给 System B enrichment service 的参数。"""

        def __init__(self, **kwargs) -> None:
            captured["init"] = kwargs

        def enrich_material(self, *, material_key: str, material_path: Path):
            captured["material_key"] = material_key
            captured["material_path"] = material_path
            return type(
                "Result",
                (),
                {"added_patch_ids": [], "skipped_action_hashes": [], "validation_issues": []},
            )()

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SCO_LLM_MODEL", "test-model")
    monkeypatch.setattr(
        "study_content_opt.cli.SystemBConceptImageEnrichmentService",
        _FakeEnrichmentService,
    )

    result = CliRunner().invoke(
        app,
        [
            "enrich-material",
            "--course-id",
            "71998",
            "--lesson-id",
            "1",
        ],
    )

    assert result.exit_code == 0, result.output
    assert captured["material_key"] == "courses_71998_524606"
    assert captured["material_path"] == material_dir / "learning_material.json"
    storage = captured["init"]["storage"]
    assert storage._system_b_material_path_resolver("courses_71998_524606") == (
        "71998/courses_71998_524606"
    )


def test_run_logs_final_artifacts_and_validation_issue_details(
    tmp_path: Path, monkeypatch
) -> None:
    """验证 CLI 收尾展示的产物路径和校验问题会同步写入日志。"""

    transcript_path = tmp_path / "lesson.txt"
    transcript_path.write_text("demo transcript", encoding="utf-8")
    output_dir = tmp_path / "artifacts"
    logger = _CapturingLogger()
    artifact_path = output_dir / "validation_issues.json"

    class _GraphWithIssues:
        """返回带校验问题的最小图，用于触发 CLI 收尾日志。"""

        def invoke(
            self,
            state: dict[str, str],
            config: dict[str, object] | None = None,
        ) -> dict[str, object]:
            """返回固定产物和问题列表，避免执行真实图。"""

            return {
                "artifact_paths": [str(artifact_path)],
                "validation_issues": ["issue one", "issue two"],
            }

    monkeypatch.setattr(
        "study_content_opt.cli.setup_logging",
        lambda *_args, **_kwargs: logger,
    )
    monkeypatch.setattr("study_content_opt.cli.build_graph", lambda _settings: _GraphWithIssues())
    flush_calls = _patch_langfuse_cli_runtime(monkeypatch)

    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "run",
            "--transcript",
            str(transcript_path),
            "--output-dir",
            str(output_dir),
        ],
    )

    assert result.exit_code == 0
    assert flush_calls == ["flushed"]
    logged_messages = [message for message, _extra in logger.infos]
    assert f"Artifacts written to: {output_dir}" in logged_messages
    assert f"Artifact written: {artifact_path}" in logged_messages
    assert "Validation issues:" in logged_messages
    assert "- issue one" in logged_messages
    assert "- issue two" in logged_messages


def test_run_rejects_course_dir_with_multiple_txt_files(tmp_path: Path, monkeypatch) -> None:
    """验证目录模式遇到多个字幕文件时会直接报错，而不是自行猜测。"""

    course_dir = tmp_path / "courses" / "broken_course"
    course_dir.mkdir(parents=True)
    (course_dir / "a.txt").write_text("a", encoding="utf-8")
    (course_dir / "b.txt").write_text("b", encoding="utf-8")
    (course_dir / "slides.pdf").write_bytes(b"%PDF-1.4\n")
    _patch_cli_runtime(monkeypatch)
    _patch_langfuse_cli_runtime(monkeypatch)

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


def test_run_passes_langfuse_config_to_graph(tmp_path: Path, monkeypatch) -> None:
    """验证启用 Langfuse tracing 时 CLI 会把 callbacks config 传给主图。"""

    transcript_path = tmp_path / "lesson.txt"
    transcript_path.write_text("demo transcript", encoding="utf-8")
    output_dir = tmp_path / "artifacts"
    dummy_graph = _patch_cli_runtime(monkeypatch)
    fake_callback = object()
    flush_calls = _patch_langfuse_cli_runtime(
        monkeypatch,
        invoke_config={
            "callbacks": [fake_callback],
            "metadata": {"langfuse_session_id": "course-key"},
            "tags": ["study-content-opt"],
        },
    )

    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "run",
            "--transcript",
            str(transcript_path),
            "--output-dir",
            str(output_dir),
        ],
    )

    assert result.exit_code == 0
    assert dummy_graph.captured_config is not None
    assert dummy_graph.captured_config["callbacks"] == [fake_callback]
    assert flush_calls == ["flushed"]


def test_run_flushes_langfuse_when_graph_fails(tmp_path: Path, monkeypatch) -> None:
    """验证主图失败时 CLI 仍刷新 Langfuse，并保留原始异常。"""

    transcript_path = tmp_path / "lesson.txt"
    transcript_path.write_text("demo transcript", encoding="utf-8")
    monkeypatch.setenv("SCO_LLM_MODEL", "test-model")
    monkeypatch.setattr(
        "study_content_opt.cli.setup_logging",
        lambda *_args, **_kwargs: _DummyLogger(),
    )
    monkeypatch.setattr("study_content_opt.cli.build_graph", lambda _settings: _FailingGraph())
    flush_calls = _patch_langfuse_cli_runtime(monkeypatch)

    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "run",
            "--transcript",
            str(transcript_path),
        ],
    )

    assert result.exit_code != 0
    assert isinstance(result.exception, RuntimeError)
    assert str(result.exception) == "graph failed"
    assert flush_calls == ["flushed"]
