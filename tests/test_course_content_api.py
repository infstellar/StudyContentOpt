"""用户级课程内容 API 测试模块。

作用：
    验证课程同步和查询路由只接受逻辑身份，并按请求用户隔离数据。

调用场景：
    修改 FastAPI 课程 DTO、错误映射或用户作用域组装时运行。
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from fastapi.testclient import TestClient

from study_content_opt.config import AppSettings
from study_content_opt.course_content import (
    CourseContentService,
    CourseDownloadResponse,
    UpstreamCourseError,
)
from study_content_opt.webapp.main import create_webapp


class _ApiUpstream:
    """提供单课次 manifest 的 API 测试上游。"""

    def __init__(self) -> None:
        """初始化固定字幕、PDF 和调用计数。"""

        self.subtitle = b"# api lesson\n"
        self.slides = b"%PDF-1.4\napi"
        self.fetch_count = 0

    def fetch_manifest(self, course_id: str) -> dict[str, object]:
        """返回与请求课程一致的 manifest。"""

        self.fetch_count += 1
        return {
            "course_id": course_id,
            "course_name": "API 课程",
            "lessons": [
                {
                    "sub_id": "10",
                    "title": "API 第一讲",
                    "files": [
                        {
                            "type": "subtitle",
                            "filename": "subtitle.md",
                            "download_url": "/subtitle",
                            "sha256": hashlib.sha256(self.subtitle).hexdigest(),
                        },
                        {
                            "type": "courseware",
                            "filename": "slides.pdf",
                            "download_url": "/slides",
                            "sha256": hashlib.sha256(self.slides).hexdigest(),
                        },
                    ],
                }
            ],
        }

    def download_file(self, raw_url: str, destination: Path) -> CourseDownloadResponse:
        """按 URL 写入固定测试文件。"""

        destination.write_bytes(self.subtitle if raw_url == "/subtitle" else self.slides)
        return CourseDownloadResponse(final_url=raw_url, headers={})


def _write_project_registry(project_root: Path) -> None:
    """写入旧 viewer 启动仍要求的最小项目级严格 registry。"""

    courses_dir = project_root / "courses"
    courses_dir.mkdir(parents=True)
    (courses_dir / "course_registry.json").write_text(
        json.dumps(
            {
                "categories": {
                    "fixture": {
                        "name": "Fixture",
                        "system_b_path": "fixture",
                        "materials": [
                            {
                                "material_key": "fixture_material",
                                "artifact_path": "fixture/material",
                            }
                        ],
                    }
                }
            }
        ),
        encoding="utf-8",
    )


def _client(
    tmp_path: Path,
) -> tuple[TestClient, _ApiUpstream, AppSettings]:
    """创建启用开发用户 header 的测试应用。"""

    _write_project_registry(tmp_path)
    upstream = _ApiUpstream()
    settings = AppSettings(
        llm_model="test-model",
        dev_user_header_enabled=True,
        user_data_dir=Path("user_data"),
        _env_file=None,
    )
    app = create_webapp(
        project_root=tmp_path,
        artifacts_dir=tmp_path / "artifacts",
        settings=settings,
        course_content_service=CourseContentService(upstream_client=upstream),
    )
    return TestClient(app), upstream, settings


def test_course_api_syncs_and_queries_only_current_user(tmp_path: Path) -> None:
    """课程 API 应从请求 header 派生用户作用域并返回无路径 DTO。"""

    client, _upstream, _settings = _client(tmp_path)
    user_one = {"X-User-Id": "1"}
    user_two = {"X-User-Id": "2"}

    sync_response = client.post("/api/courses/71998/sync", json={}, headers=user_one)
    courses_response = client.get("/api/courses", headers=user_one)
    lessons_response = client.get("/api/courses/71998/lessons", headers=user_one)
    detail_response = client.get("/api/courses/71998/lessons/10", headers=user_one)
    other_user_response = client.get("/api/courses", headers=user_two)

    assert sync_response.status_code == 200
    assert sync_response.json()["status"] == "completed"
    assert courses_response.json() == [
        {
            "course_id": "71998",
            "name": "API 课程",
            "lesson_count": 1,
            "sync_status": "completed",
        }
    ]
    assert lessons_response.status_code == 200
    detail = detail_response.json()
    assert detail["lesson_id"] == "10"
    forbidden_fragments = (
        str(tmp_path),
        "artifact_path",
        "system_b_path",
        "download_url",
        "registry",
        "manifest",
    )
    serialized = json.dumps(detail)
    assert all(fragment not in serialized for fragment in forbidden_fragments)
    assert other_user_response.json() == []


def test_course_sync_request_rejects_unknown_location_fields_without_side_effects(
    tmp_path: Path,
) -> None:
    """任何客户端位置字段都应在调用上游或创建用户目录前被拒绝。"""

    client, upstream, _settings = _client(tmp_path)

    response = client.post(
        "/api/courses/71998/sync",
        json={"base_url": "http://internal", "courses_dir": "/tmp/escape"},
        headers={"X-User-Id": "1"},
    )

    assert response.status_code == 422
    assert upstream.fetch_count == 0
    assert not (tmp_path / "user_data" / "u_1").exists()


def test_course_api_uses_404_for_current_user_missing_course_and_lesson(
    tmp_path: Path,
) -> None:
    """不存在的当前用户课程或规范课次应统一返回 404。"""

    client, _upstream, _settings = _client(tmp_path)
    headers = {"X-User-Id": "1"}
    client.post("/api/courses/71998/sync", json={}, headers=headers)

    assert client.get("/api/courses/999/lessons", headers=headers).status_code == 404
    assert client.get("/api/courses/71998/lessons/1", headers=headers).status_code == 404


def test_course_api_rejects_non_numeric_path_ids_as_client_errors(tmp_path: Path) -> None:
    """非数字课程或课次 ID 不得进入文件系统解析。"""

    client, upstream, _settings = _client(tmp_path)
    headers = {"X-User-Id": "1"}

    course_response = client.post("/api/courses/not-a-number/sync", json={}, headers=headers)
    lesson_response = client.get("/api/courses/71998/lessons/not-a-number", headers=headers)

    assert course_response.status_code == 400
    assert lesson_response.status_code == 400
    assert upstream.fetch_count == 0


def test_course_query_maps_invalid_registry_to_conflict_for_all_routes(
    tmp_path: Path,
) -> None:
    """损坏 registry 在课程查询路由中必须统一映射为 409 数据错误。"""

    client, _upstream, settings = _client(tmp_path)
    registry_path = tmp_path / settings.user_data_dir / "u_1" / "courses" / "course_registry.json"
    registry_path.parent.mkdir(parents=True)
    registry_path.write_text(
        json.dumps(
            {
                "categories": {
                    "71998": {
                        "name": "损坏课程",
                        "system_b_path": "71998",
                        "materials": [],
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    headers = {"X-User-Id": "1"}

    responses = [
        client.get("/api/courses", headers=headers),
        client.get("/api/courses/71998/lessons", headers=headers),
        client.get("/api/courses/71998/lessons/10", headers=headers),
    ]

    assert [response.status_code for response in responses] == [409, 409, 409]


def test_course_query_rejects_registry_symlink_outside_user_scope(tmp_path: Path) -> None:
    """用户 registry 符号链接逃逸时不得读取外部内容或映射为参数错误。"""

    client, _upstream, settings = _client(tmp_path)
    outside_registry = tmp_path / "outside-registry.json"
    outside_registry.write_text('{"categories": {}}', encoding="utf-8")
    registry_path = tmp_path / settings.user_data_dir / "u_1" / "courses" / "course_registry.json"
    registry_path.parent.mkdir(parents=True)
    registry_path.symlink_to(outside_registry)

    response = client.get("/api/courses", headers={"X-User-Id": "1"})

    assert response.status_code == 409
    assert str(outside_registry) not in response.text


def test_course_sync_status_responses_hide_upstream_urls(tmp_path: Path) -> None:
    """partial/failed 响应的失败原因不得携带上游 URL 或预签名参数。"""

    class _FailingApiUpstream:
        """提供一个成功课次和一个可切换失败课次的测试上游。"""

        def __init__(self) -> None:
            """初始化课程文件和失败开关。"""

            self.fail_all = False
            self.files = {
                "/ok/subtitle": b"# ok\n",
                "/ok/slides.pdf": b"%PDF-1.4\nok",
            }

        def fetch_manifest(self, course_id: str) -> dict[str, object]:
            """返回包含成功与失败候选课次的 manifest。"""

            return {
                "course_id": course_id,
                "course_name": "失败原因测试课程",
                "lessons": [
                    {
                        "sub_id": "10",
                        "title": "可用课次",
                        "files": [
                            {
                                "type": "subtitle",
                                "filename": "ok.md",
                                "download_url": "/ok/subtitle",
                                "sha256": hashlib.sha256(self.files["/ok/subtitle"]).hexdigest(),
                            },
                            {
                                "type": "courseware",
                                "filename": "ok.pdf",
                                "download_url": "/ok/slides.pdf",
                                "sha256": hashlib.sha256(self.files["/ok/slides.pdf"]).hexdigest(),
                            },
                        ],
                    },
                    {
                        "sub_id": "20",
                        "title": "失败课次",
                        "files": [
                            {
                                "type": "subtitle",
                                "filename": "bad.md",
                                "download_url": "https://private.example/signed?token=secret/subtitle",
                            },
                            {
                                "type": "courseware",
                                "filename": "bad.pdf",
                                "download_url": "https://private.example/signed?token=secret/slides.pdf",
                            },
                        ],
                    },
                ],
            }

        def download_file(self, raw_url: str, destination: Path) -> CourseDownloadResponse:
            """成功写入第一课次，失败课次抛出包含 URL 的内部异常。"""

            if self.fail_all or raw_url.startswith("https://private.example"):
                raise UpstreamCourseError(f"download failed: {raw_url}")
            destination.write_bytes(self.files[raw_url])
            return CourseDownloadResponse(final_url=raw_url, headers={})

    upstream = _FailingApiUpstream()
    _write_project_registry(tmp_path)
    settings = AppSettings(
        llm_model="test-model",
        dev_user_header_enabled=True,
        user_data_dir=Path("user_data"),
        _env_file=None,
    )
    app = create_webapp(
        project_root=tmp_path,
        artifacts_dir=tmp_path / "artifacts",
        settings=settings,
        course_content_service=CourseContentService(upstream_client=upstream),
    )
    client = TestClient(app)

    partial_response = client.post(
        "/api/courses/71998/sync",
        json={},
        headers={"X-User-Id": "1"},
    )
    upstream.fail_all = True
    failed_response = client.post(
        "/api/courses/71998/sync",
        json={},
        headers={"X-User-Id": "2"},
    )

    assert partial_response.status_code == 200
    assert partial_response.json()["status"] == "partial"
    assert failed_response.status_code == 502
    assert "private.example" not in partial_response.text
    assert "private.example" not in failed_response.text
