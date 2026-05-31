"""LangGraph Studio 课程运行 helper 测试模块。

作用：
    验证 Studio 课程运行 helper 能按课程身份构造图初始 state，并通过
    LangGraph SDK 向本地 Agent Server 提交运行。

调用场景：
    调整 Studio 调试入口、课程缓存键或 LangGraph SDK 调用方式时运行。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from study_content_opt import studio_course_run
from study_content_opt.course_cache import build_course_cache_key


class _FakeThreadsClient:
    """LangGraph threads client 测试替身。"""

    def __init__(self, parent: _FakeLangGraphClient) -> None:
        """保存父 fake client 以便记录调用。"""

        self._parent = parent

    def create(self, **kwargs):
        """记录 thread 创建参数并返回固定 thread 标识。"""

        self._parent.created_thread_kwargs = kwargs
        return {"thread_id": "thread-test"}


class _FakeRunsClient:
    """LangGraph runs client 测试替身。"""

    def __init__(self, parent: _FakeLangGraphClient) -> None:
        """保存父 fake client 以便记录调用。"""

        self._parent = parent

    def create(self, thread_id, assistant_id, **kwargs):
        """记录 run 创建参数并返回固定 run 标识。"""

        self._parent.created_run_args = (thread_id, assistant_id)
        self._parent.created_run_kwargs = kwargs
        return {"run_id": "run-test"}


class _FakeLangGraphClient:
    """LangGraph SDK client 测试替身。"""

    def __init__(self) -> None:
        """初始化 thread/run 子客户端与调用记录。"""

        self.threads = _FakeThreadsClient(self)
        self.runs = _FakeRunsClient(self)
        self.created_thread_kwargs: dict[str, object] | None = None
        self.created_run_args: tuple[str, str] | None = None
        self.created_run_kwargs: dict[str, object] | None = None


def _create_valid_course_dir(project_root: Path) -> tuple[Path, Path]:
    """创建可供 Studio helper 解析的课程目录。"""

    course_dir = project_root / "courses" / "71998" / "1"
    course_dir.mkdir(parents=True)
    transcript_path = course_dir / "lesson.txt"
    slide_path = course_dir / "slides.pdf"
    transcript_path.write_text("demo", encoding="utf-8")
    slide_path.write_bytes(b"%PDF-1.4\n")
    (project_root / "courses" / "course_registry.json").write_text(
        json.dumps(
            {
                "categories": {
                    "71998": {
                        "name": "信号与系统",
                        "system_b_path": "71998",
                        "materials": [
                            {
                                "material_key": "courses_71998_1",
                                "artifact_path": "71998/courses_71998_1",
                            }
                        ],
                    }
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return transcript_path, slide_path


def test_build_studio_course_initial_state_matches_cli_inputs(tmp_path: Path) -> None:
    """Studio helper 构造的初始 state 应与 CLI 课程运行语义对齐。"""

    transcript_path, slide_path = _create_valid_course_dir(tmp_path)

    request = studio_course_run.build_studio_course_run_request(
        project_root=tmp_path,
        course_id="71998",
        lesson_id="1",
        output_dir=None,
        server_url="http://127.0.0.1:2024",
    )

    assert request.initial_state == {
        "transcript_path": str(transcript_path),
        "slide_path": str(slide_path),
        "output_dir": str(tmp_path / "artifacts" / "71998" / "courses_71998_1"),
        "material_key": "courses_71998_1",
        "course_cache_key": build_course_cache_key(
            transcript_path=transcript_path,
            slide_path=slide_path,
        ),
    }


def test_submit_studio_course_run_uses_langgraph_sdk(tmp_path: Path, monkeypatch) -> None:
    """提交 Studio run 时应创建 thread 并向 system_a assistant 发起 run。"""

    _create_valid_course_dir(tmp_path)
    fake_client = _FakeLangGraphClient()
    monkeypatch.setattr(
        studio_course_run,
        "get_sync_client",
        lambda *, url: fake_client,
    )

    result = studio_course_run.submit_studio_course_run(
        project_root=tmp_path,
        course_id="71998",
        lesson_id="1",
        output_dir=None,
        server_url="http://127.0.0.1:2024",
    )

    assert result.thread_id == "thread-test"
    assert result.run_id == "run-test"
    assert fake_client.created_thread_kwargs == {
        "metadata": {
            "course_id": "71998",
            "lesson_id": "1",
            "launcher": "run_course_in_studio",
        }
    }
    assert fake_client.created_run_args == ("thread-test", "system_a")
    assert fake_client.created_run_kwargs is not None
    assert fake_client.created_run_kwargs["input"]["output_dir"].endswith(
        "artifacts/71998/courses_71998_1"
    )
    assert fake_client.created_run_kwargs["input"]["material_key"] == "courses_71998_1"


def test_submit_studio_course_run_reports_server_connection_failure(
    tmp_path: Path, monkeypatch
) -> None:
    """本地 Agent Server 不可用时应提示先启动 Studio server。"""

    _create_valid_course_dir(tmp_path)

    def _raise_connection_error(*, url):
        """模拟 SDK 在连接本地 server 时失败。"""

        raise RuntimeError(f"cannot connect to {url}")

    monkeypatch.setattr(studio_course_run, "get_sync_client", _raise_connection_error)

    with pytest.raises(studio_course_run.StudioCourseRunError) as exc_info:
        studio_course_run.submit_studio_course_run(
            project_root=tmp_path,
            course_id="71998",
            lesson_id="1",
            output_dir=None,
            server_url="http://127.0.0.1:2024",
        )

    assert "run_langgraph_studio_in_tmux.sh" in str(exc_info.value)


def test_studio_course_run_cli_outputs_thread_run_and_studio_url(
    tmp_path: Path, monkeypatch
) -> None:
    """CLI helper 成功提交后应输出 Studio URL、thread/run 标识和输出目录。"""

    _create_valid_course_dir(tmp_path)
    fake_client = _FakeLangGraphClient()
    monkeypatch.setattr(
        studio_course_run,
        "get_sync_client",
        lambda *, url: fake_client,
    )

    runner = CliRunner()
    result = runner.invoke(
        studio_course_run.app,
        [
            "--project-root",
            str(tmp_path),
            "--course-id",
            "71998",
            "--lesson-id",
            "1",
        ],
    )

    assert result.exit_code == 0
    assert "https://smith.langchain.com/studio/?baseUrl=http://127.0.0.1:2024" in result.output
    assert "thread-test" in result.output
    assert "run-test" in result.output
    assert "artifacts/71998/courses_71998_1" in result.output
