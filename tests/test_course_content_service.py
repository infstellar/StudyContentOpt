"""用户级课程内容服务测试模块。

作用：
    验证课程同步、查询、幂等、路径安全、事务保留和跨用户隔离行为。

调用场景：
    修改课程内容服务、上游 manifest 解析或用户级提交协议时运行。
"""

from __future__ import annotations

import hashlib
import json
import shutil
import threading
from pathlib import Path

import pytest

from study_content_opt.course_content import (
    CourseContentService,
    CourseDataIntegrityError,
    CourseDownloadResponse,
    CourseRegistryConflictError,
    CourseSyncInProgressError,
    UpstreamCourseError,
)
from study_content_opt.webapp.user_context import UserId
from study_content_opt.webapp.user_data_paths import UserScope


class FakeCourseUpstreamClient:
    """提供可检查下载次数的内存上游客户端。"""

    def __init__(self, manifest: dict[str, object], files: dict[str, bytes]) -> None:
        """保存测试 manifest 和 URL 到文件内容的映射。"""

        self.manifest = manifest
        self.files = files
        self.fetch_count = 0
        self.downloads: list[str] = []

    def fetch_manifest(self, course_id: str) -> dict[str, object]:
        """返回当前测试 manifest，并记录请求次数。"""

        self.fetch_count += 1
        return self.manifest

    def download_file(self, raw_url: str, destination: Path) -> CourseDownloadResponse:
        """把内存文件写入 staging，并返回最终 URL 与响应头。"""

        self.downloads.append(raw_url)
        try:
            payload = self.files[raw_url]
        except KeyError as error:
            raise UpstreamCourseError("测试上游文件不存在。") from error
        destination.write_bytes(payload)
        return CourseDownloadResponse(final_url=raw_url, headers={})


def _scope(tmp_path: Path, user_id: int) -> UserScope:
    """构造测试用绝对用户作用域。"""

    return UserScope(user_id=UserId(value=user_id), user_data_dir=tmp_path / "user_data")


def _sha256(payload: bytes) -> str:
    """计算测试文件摘要。"""

    return hashlib.sha256(payload).hexdigest()


def _manifest(
    course_id: str = "71998",
    lesson_id: str = "524638",
    *,
    subtitle: bytes = b"# lesson\ntext",
    slides: bytes = b"%PDF-1.4\nslides",
) -> tuple[dict[str, object], dict[str, bytes]]:
    """构造包含一个完整课次和强 checksum 的上游响应。"""

    subtitle_url = f"/files/{lesson_id}/subtitle"
    slides_url = f"/files/{lesson_id}/slides.pdf"
    return (
        {
            "course_id": course_id,
            "course_name": "信号与系统",
            "lessons": [
                {
                    "sub_id": lesson_id,
                    "title": "第一讲",
                    "files": [
                        {
                            "type": "subtitle",
                            "filename": "subtitle_ragflow.md",
                            "download_url": subtitle_url,
                            "sha256": _sha256(subtitle),
                        },
                        {
                            "type": "courseware",
                            "filename": "slides.pdf",
                            "download_url": slides_url,
                            "sha256": _sha256(slides),
                        },
                    ],
                }
            ],
        },
        {subtitle_url: subtitle, slides_url: slides},
    )


def test_first_sync_builds_user_registry_queries_and_canonical_sources(tmp_path: Path) -> None:
    """首次同步应提交完整课次，并只通过逻辑 DTO 暴露当前用户数据。"""

    manifest, files = _manifest()
    upstream = FakeCourseUpstreamClient(manifest, files)
    service = CourseContentService(upstream_client=upstream)
    scope = _scope(tmp_path, 1)

    result = service.sync_course(scope, "71998")
    courses = service.list_courses(scope)
    lessons = service.list_lessons(scope, "71998")
    detail = service.get_lesson(scope, "71998", "524638")
    sources = service.resolve_lesson_sources(scope, "71998", "524638")

    assert result.status == "completed"
    assert result.succeeded_lesson_ids == ["524638"]
    assert courses[0].course_id == "71998"
    assert courses[0].name == "信号与系统"
    assert lessons[0].lesson_id == "524638"
    assert lessons[0].lesson_order == 1
    assert detail.model_dump().keys() == {
        "course_id",
        "lesson_id",
        "lesson_order",
        "title",
        "sync_status",
        "files",
    }
    assert {item.file_type for item in detail.files} == {"subtitle", "courseware"}
    assert sources.transcript_path.read_bytes() == b"# lesson\ntext"
    assert sources.slide_path.read_bytes() == b"%PDF-1.4\nslides"
    assert sources.transcript_path.is_relative_to(scope.courses_dir())
    assert sources.slide_path.is_relative_to(scope.courses_dir())

    registry = json.loads(
        (scope.courses_dir() / "course_registry.json").read_text(encoding="utf-8")
    )
    category = registry["categories"]["71998"]
    assert category["system_b_path"] == "71998"
    assert category["materials"] == [
        {
            "material_key": "courses_71998_524638",
            "artifact_path": "71998/courses_71998_524638",
        }
    ]


def test_strong_fingerprint_returns_unchanged_without_redownload_or_rewrite(
    tmp_path: Path,
) -> None:
    """稳定摘要和本地内容未变化时不得下载或重写已提交文件。"""

    manifest, files = _manifest()
    upstream = FakeCourseUpstreamClient(manifest, files)
    service = CourseContentService(upstream_client=upstream)
    scope = _scope(tmp_path, 1)
    first = service.sync_course(scope, "71998")
    registry_path = scope.courses_dir() / "course_registry.json"
    manifest_path = scope.courses_dir() / "71998" / ".course_materials_manifest.json"
    before_registry_mtime = registry_path.stat().st_mtime_ns
    before_manifest_mtime = manifest_path.stat().st_mtime_ns

    second = service.sync_course(scope, "71998")

    assert first.status == "completed"
    assert second.status == "unchanged"
    assert upstream.downloads == [
        "/files/524638/subtitle",
        "/files/524638/slides.pdf",
    ]
    assert registry_path.stat().st_mtime_ns == before_registry_mtime
    assert manifest_path.stat().st_mtime_ns == before_manifest_mtime


def test_shared_service_keeps_same_course_identity_separate_between_users(
    tmp_path: Path,
) -> None:
    """共享服务实例不得缓存上一次用户作用域。"""

    manifest, files = _manifest()
    upstream = FakeCourseUpstreamClient(manifest, files)
    service = CourseContentService(upstream_client=upstream)
    first_scope = _scope(tmp_path, 1)
    second_scope = _scope(tmp_path, 2)

    service.sync_course(first_scope, "71998")
    service.sync_course(second_scope, "71998")

    first_sources = service.resolve_lesson_sources(first_scope, "71998", "524638")
    second_sources = service.resolve_lesson_sources(second_scope, "71998", "524638")
    assert first_sources.transcript_path != second_sources.transcript_path
    assert first_sources.transcript_path.is_relative_to(first_scope.courses_dir())
    assert second_sources.transcript_path.is_relative_to(second_scope.courses_dir())
    assert len(upstream.downloads) == 4


@pytest.mark.parametrize("invalid_id", ["", "abc", "01/2", "../1"])
def test_course_service_rejects_non_numeric_logical_ids(
    tmp_path: Path,
    invalid_id: str,
) -> None:
    """服务边界不得把非数字业务 ID 解释为路径。"""

    manifest, files = _manifest()
    service = CourseContentService(upstream_client=FakeCourseUpstreamClient(manifest, files))

    with pytest.raises(ValueError, match="纯数字"):
        service.sync_course(_scope(tmp_path, 1), invalid_id)


def test_partial_sync_updates_success_and_retains_previous_failed_lesson(
    tmp_path: Path,
) -> None:
    """部分失败时应发布成功课次，同时保留失败课次的旧目录和登记。"""

    first_manifest, first_files = _manifest(lesson_id="100")
    second_manifest, second_files = _manifest(lesson_id="200")
    first_manifest["lessons"].extend(second_manifest["lessons"])  # type: ignore[union-attr]
    first_files.update(second_files)
    upstream = FakeCourseUpstreamClient(first_manifest, first_files)
    service = CourseContentService(upstream_client=upstream)
    scope = _scope(tmp_path, 1)
    service.sync_course(scope, "71998")
    retained_path = scope.courses_dir() / "71998" / "200" / "subtitle_ragflow.txt"
    retained_content = retained_path.read_bytes()

    changed_manifest, changed_files = _manifest(
        lesson_id="100",
        subtitle=b"# lesson\nchanged",
    )
    changed_manifest["lessons"].extend(second_manifest["lessons"])  # type: ignore[union-attr]
    changed_files.update(second_files)
    changed_files.pop("/files/200/slides.pdf")
    upstream.manifest = changed_manifest
    upstream.files = changed_files

    result = service.sync_course(scope, "71998")

    assert result.status == "partial"
    assert result.succeeded_lesson_ids == ["100"]
    assert [failure.lesson_id for failure in result.failures] == ["200"]
    assert result.retained_lesson_ids == ["200"]
    assert retained_path.read_bytes() == retained_content
    assert service.list_courses(scope)[0].sync_status == "partial"
    lessons = service.list_lessons(scope, "71998")
    assert [lesson.lesson_id for lesson in lessons] == ["100", "200"]
    assert {lesson.lesson_id: lesson.sync_status for lesson in lessons} == {
        "100": "completed",
        "200": "failed",
    }


def test_partial_sync_retries_previously_failed_lesson(tmp_path: Path) -> None:
    """partial 快照不得让后续同步跳过上次失败的课次。"""

    first_manifest, first_files = _manifest(lesson_id="100")
    second_manifest, second_files = _manifest(lesson_id="200")
    first_manifest["lessons"].extend(second_manifest["lessons"])  # type: ignore[union-attr]
    first_files.update(second_files)
    upstream = FakeCourseUpstreamClient(first_manifest, first_files)
    service = CourseContentService(upstream_client=upstream)
    scope = _scope(tmp_path, 1)
    service.sync_course(scope, "71998")

    changed_manifest, changed_files = _manifest(
        lesson_id="100",
        subtitle=b"# lesson\nchanged",
    )
    changed_manifest["lessons"].extend(second_manifest["lessons"])  # type: ignore[union-attr]
    changed_files.update(second_files)
    changed_files.pop("/files/200/slides.pdf")
    upstream.manifest = changed_manifest
    upstream.files = changed_files
    partial = service.sync_course(scope, "71998")
    attempts_before_retry = upstream.downloads.count("/files/200/slides.pdf")
    upstream.files["/files/200/slides.pdf"] = second_files["/files/200/slides.pdf"]

    recovered = service.sync_course(scope, "71998")

    assert partial.status == "partial"
    assert recovered.status == "completed"
    assert upstream.downloads.count("/files/200/slides.pdf") == attempts_before_retry + 1
    assert service.list_courses(scope)[0].sync_status == "completed"
    assert all(lesson.sync_status == "completed" for lesson in service.list_lessons(scope, "71998"))


def test_unexpected_download_programming_error_aborts_sync(tmp_path: Path) -> None:
    """非预期编程错误必须中止同步，不能伪装成可发布的课次失败。"""

    manifest, files = _manifest()

    class BrokenUpstream(FakeCourseUpstreamClient):
        """模拟不属于上游契约错误的实现缺陷。"""

        def download_file(
            self,
            raw_url: str,
            destination: Path,
        ) -> CourseDownloadResponse:
            """抛出应穿透课程服务的编程错误。"""

            raise RuntimeError("programming defect")

    service = CourseContentService(upstream_client=BrokenUpstream(manifest, files))
    scope = _scope(tmp_path, 1)

    with pytest.raises(RuntimeError, match="programming defect"):
        service.sync_course(scope, "71998")

    assert not (scope.courses_dir() / "71998").exists()


@pytest.mark.parametrize(
    ("raw_url", "invalid_payload"),
    [
        ("/files/524638/subtitle", b"\xff\xfe\x00"),
        ("/files/524638/slides.pdf", b"<html>upstream error</html>"),
    ],
)
def test_downloaded_source_file_type_is_verified(
    tmp_path: Path,
    raw_url: str,
    invalid_payload: bytes,
) -> None:
    """声明为字幕或 PDF 的无效响应体不得进入已提交快照。"""

    manifest, files = _manifest()
    files[raw_url] = invalid_payload
    for lesson in manifest["lessons"]:  # type: ignore[index]
        for file_info in lesson["files"]:
            if file_info["download_url"] == raw_url:
                file_info["sha256"] = _sha256(invalid_payload)
    service = CourseContentService(upstream_client=FakeCourseUpstreamClient(manifest, files))
    scope = _scope(tmp_path, 1)

    result = service.sync_course(scope, "71998")

    assert result.status == "failed"
    assert not (scope.courses_dir() / "71998").exists()


def test_missing_stable_checksums_redownloads_then_returns_unchanged(
    tmp_path: Path,
) -> None:
    """缺少可靠上游摘要时允许重下载，但相同内容不得发布新快照。"""

    manifest, files = _manifest()
    for lesson in manifest["lessons"]:  # type: ignore[index]
        for file_info in lesson["files"]:
            file_info.pop("sha256")
    upstream = FakeCourseUpstreamClient(manifest, files)
    service = CourseContentService(upstream_client=upstream)
    scope = _scope(tmp_path, 1)
    service.sync_course(scope, "71998")
    manifest_path = scope.courses_dir() / "71998" / ".course_materials_manifest.json"
    before_mtime = manifest_path.stat().st_mtime_ns

    result = service.sync_course(scope, "71998")

    assert result.status == "unchanged"
    assert len(upstream.downloads) == 4
    assert manifest_path.stat().st_mtime_ns == before_mtime


def test_registry_conflict_is_detected_before_any_file_download(tmp_path: Path) -> None:
    """初始 registry 冲突必须在产生上游文件下载副作用前失败。"""

    manifest, files = _manifest()
    upstream = FakeCourseUpstreamClient(manifest, files)
    service = CourseContentService(upstream_client=upstream)
    scope = _scope(tmp_path, 1)
    scope.courses_dir().mkdir(parents=True)
    (scope.courses_dir() / "course_registry.json").write_text(
        json.dumps(
            {
                "categories": {
                    "other": {
                        "name": "其它课程",
                        "system_b_path": "other",
                        "materials": [
                            {
                                "material_key": "other_material",
                                "artifact_path": "71998/courses_71998_524638",
                            }
                        ],
                    }
                }
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(CourseRegistryConflictError, match="artifact_path"):
        service.sync_course(scope, "71998")

    assert upstream.downloads == []
    assert not (scope.courses_dir() / "71998").exists()


def test_invalid_manifest_does_not_create_course_snapshot_or_registry(tmp_path: Path) -> None:
    """重复 sub_id 应让整份 manifest 失败且不写业务数据。"""

    manifest, files = _manifest()
    manifest["lessons"].append(manifest["lessons"][0])  # type: ignore[index,union-attr]
    scope = _scope(tmp_path, 1)
    service = CourseContentService(upstream_client=FakeCourseUpstreamClient(manifest, files))

    with pytest.raises(UpstreamCourseError, match="重复"):
        service.sync_course(scope, "71998")

    assert not (scope.courses_dir() / "71998").exists()
    assert not (scope.courses_dir() / "course_registry.json").exists()


def test_source_resolver_rejects_symlink_escaping_user_courses(tmp_path: Path) -> None:
    """已提交字幕变为跨用户根符号链接后必须按数据完整性错误拒绝。"""

    manifest, files = _manifest()
    service = CourseContentService(upstream_client=FakeCourseUpstreamClient(manifest, files))
    scope = _scope(tmp_path, 1)
    service.sync_course(scope, "71998")
    transcript = scope.courses_dir() / "71998" / "524638" / "subtitle_ragflow.txt"
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    transcript.unlink()
    transcript.symlink_to(outside)

    with pytest.raises(CourseDataIntegrityError, match="用户课程根"):
        service.resolve_lesson_sources(scope, "71998", "524638")


def test_duplicate_concurrent_sync_is_rejected_before_second_manifest_fetch(
    tmp_path: Path,
) -> None:
    """同用户同课程已有同步时，第二次请求应立即失败且不请求上游。"""

    manifest, files = _manifest()
    entered = threading.Event()
    release = threading.Event()

    class BlockingUpstream(FakeCourseUpstreamClient):
        """在第一次 manifest 请求中阻塞，以暴露操作锁窗口。"""

        def fetch_manifest(self, course_id: str) -> dict[str, object]:
            """记录请求并等待测试释放。"""

            self.fetch_count += 1
            entered.set()
            release.wait(timeout=5)
            return self.manifest

    upstream = BlockingUpstream(manifest, files)
    service = CourseContentService(upstream_client=upstream)
    scope = _scope(tmp_path, 1)
    errors: list[BaseException] = []

    def run_first_sync() -> None:
        """在线程中执行第一次同步并收集意外异常。"""

        try:
            service.sync_course(scope, "71998")
        except BaseException as error:
            errors.append(error)

    thread = threading.Thread(target=run_first_sync)
    thread.start()
    assert entered.wait(timeout=5)
    try:
        with pytest.raises(CourseSyncInProgressError):
            service.sync_course(scope, "71998")
    finally:
        release.set()
        thread.join(timeout=5)

    assert errors == []
    assert upstream.fetch_count == 1


def test_query_recovers_uncommitted_course_and_registry_from_full_backups(
    tmp_path: Path,
) -> None:
    """未标记完成的混合状态必须在查询前完整回滚到旧版。"""

    manifest, files = _manifest()
    service = CourseContentService(upstream_client=FakeCourseUpstreamClient(manifest, files))
    scope = _scope(tmp_path, 1)
    service.sync_course(scope, "71998")
    courses_dir = scope.courses_dir()
    course_dir = courses_dir / "71998"
    registry_path = courses_dir / "course_registry.json"
    course_backup = courses_dir / ".71998.backup-crash"
    registry_backup = courses_dir / ".course_registry.json.backup-crash"
    shutil.copytree(course_dir, course_backup)
    shutil.copy2(registry_path, registry_backup)

    mixed_manifest = json.loads(
        (course_dir / ".course_materials_manifest.json").read_text(encoding="utf-8")
    )
    mixed_manifest["lessons"][0]["title"] = "未提交新标题"
    (course_dir / ".course_materials_manifest.json").write_text(
        json.dumps(mixed_manifest),
        encoding="utf-8",
    )
    registry_path.write_text('{"categories": {}}', encoding="utf-8")
    log_path = courses_dir / ".course_sync_71998.json"
    log_path.write_text(
        json.dumps(
            {
                "course_id": "71998",
                "phase": "registry_published",
                "staging_name": ".71998.staging-crash",
                "course_backup_name": course_backup.name,
                "registry_backup_name": registry_backup.name,
                "old_course_exists": True,
                "old_registry_exists": True,
            }
        ),
        encoding="utf-8",
    )

    detail = service.get_lesson(scope, "71998", "524638")

    assert detail.title == "第一讲"
    assert not log_path.exists()
    assert not course_backup.exists()
    assert not registry_backup.exists()
    restored_registry = json.loads(registry_path.read_text(encoding="utf-8"))
    assert "71998" in restored_registry["categories"]


def test_query_keeps_committed_version_and_only_cleans_transaction_residue(
    tmp_path: Path,
) -> None:
    """已标记完成的事务不得回滚，只应删除 backup、staging 和日志。"""

    manifest, files = _manifest()
    service = CourseContentService(upstream_client=FakeCourseUpstreamClient(manifest, files))
    scope = _scope(tmp_path, 1)
    service.sync_course(scope, "71998")
    courses_dir = scope.courses_dir()
    course_dir = courses_dir / "71998"
    registry_path = courses_dir / "course_registry.json"
    course_backup = courses_dir / ".71998.backup-cleanup"
    registry_backup = courses_dir / ".course_registry.json.backup-cleanup"
    staging = courses_dir / ".71998.staging-cleanup"
    shutil.copytree(course_dir, course_backup)
    shutil.copy2(registry_path, registry_backup)
    staging.mkdir()

    committed_manifest = json.loads(
        (course_dir / ".course_materials_manifest.json").read_text(encoding="utf-8")
    )
    committed_manifest["lessons"][0]["title"] = "已提交新标题"
    (course_dir / ".course_materials_manifest.json").write_text(
        json.dumps(committed_manifest),
        encoding="utf-8",
    )
    log_path = courses_dir / ".course_sync_71998.json"
    log_path.write_text(
        json.dumps(
            {
                "course_id": "71998",
                "phase": "committed",
                "staging_name": staging.name,
                "course_backup_name": course_backup.name,
                "registry_backup_name": registry_backup.name,
                "old_course_exists": True,
                "old_registry_exists": True,
            }
        ),
        encoding="utf-8",
    )

    detail = service.get_lesson(scope, "71998", "524638")

    assert detail.title == "已提交新标题"
    assert not log_path.exists()
    assert not course_backup.exists()
    assert not registry_backup.exists()
    assert not staging.exists()


def test_recovery_rejects_transaction_log_for_another_course(tmp_path: Path) -> None:
    """事务日志声明的课程身份必须与日志文件名和恢复范围一致。"""

    manifest, files = _manifest()
    service = CourseContentService(upstream_client=FakeCourseUpstreamClient(manifest, files))
    scope = _scope(tmp_path, 1)
    service.sync_course(scope, "71998")
    log_path = scope.courses_dir() / ".course_sync_71998.json"
    log_path.write_text(
        json.dumps(
            {
                "course_id": "999",
                "phase": "committed",
                "staging_name": ".71998.staging-cross-course",
                "course_backup_name": ".71998.backup-cross-course",
                "registry_backup_name": ".course_registry.json.backup-cross-course",
                "old_course_exists": True,
                "old_registry_exists": True,
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(CourseDataIntegrityError, match="课程身份"):
        service.list_lessons(scope, "71998")


def test_recovery_rejects_cross_course_backup_names(tmp_path: Path) -> None:
    """当前课程的事务不得清理或恢复另一课程的临时对象。"""

    manifest, files = _manifest()
    service = CourseContentService(upstream_client=FakeCourseUpstreamClient(manifest, files))
    scope = _scope(tmp_path, 1)
    service.sync_course(scope, "71998")
    log_path = scope.courses_dir() / ".course_sync_71998.json"
    log_path.write_text(
        json.dumps(
            {
                "course_id": "71998",
                "phase": "committed",
                "staging_name": ".999.staging-cross-course",
                "course_backup_name": ".999.backup-cross-course",
                "registry_backup_name": ".course_registry.json.backup-cross-course",
                "old_course_exists": True,
                "old_registry_exists": True,
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(CourseDataIntegrityError, match="临时对象名"):
        service.list_lessons(scope, "71998")


def test_recovery_rejects_symlink_transaction_log(tmp_path: Path) -> None:
    """恢复入口不得跟随课程根内指向外部文件的事务日志符号链接。"""

    manifest, files = _manifest()
    service = CourseContentService(upstream_client=FakeCourseUpstreamClient(manifest, files))
    scope = _scope(tmp_path, 1)
    service.sync_course(scope, "71998")
    outside_log = tmp_path / "outside-transaction.json"
    outside_log.write_text("{}", encoding="utf-8")
    log_path = scope.courses_dir() / ".course_sync_71998.json"
    log_path.symlink_to(outside_log)

    with pytest.raises(CourseDataIntegrityError, match="符号链接"):
        service.list_lessons(scope, "71998")

    assert outside_log.read_text(encoding="utf-8") == "{}"


def test_recovery_rejects_symlink_transaction_backup(tmp_path: Path) -> None:
    """恢复流程不得把外部目录符号链接当作课程 backup。"""

    manifest, files = _manifest()
    service = CourseContentService(upstream_client=FakeCourseUpstreamClient(manifest, files))
    scope = _scope(tmp_path, 1)
    service.sync_course(scope, "71998")
    outside_backup = tmp_path / "outside-course-backup"
    outside_backup.mkdir()
    (outside_backup / "secret.txt").write_text("secret", encoding="utf-8")
    course_backup = scope.courses_dir() / ".71998.backup-symlink"
    course_backup.symlink_to(outside_backup, target_is_directory=True)
    registry_backup = scope.courses_dir() / ".course_registry.json.backup-symlink"
    shutil.copy2(scope.courses_dir() / "course_registry.json", registry_backup)
    log_path = scope.courses_dir() / ".course_sync_71998.json"
    log_path.write_text(
        json.dumps(
            {
                "course_id": "71998",
                "phase": "registry_published",
                "staging_name": ".71998.staging-symlink",
                "course_backup_name": course_backup.name,
                "registry_backup_name": registry_backup.name,
                "old_course_exists": True,
                "old_registry_exists": True,
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(CourseDataIntegrityError, match="符号链接"):
        service.list_lessons(scope, "71998")

    assert (outside_backup / "secret.txt").read_text(encoding="utf-8") == "secret"


def test_prepared_recovery_rejects_missing_live_objects_and_backups(
    tmp_path: Path,
) -> None:
    """prepared 日志缺少 live 与 backup 时必须拒绝无法判定的混合状态。"""

    manifest, files = _manifest()
    service = CourseContentService(upstream_client=FakeCourseUpstreamClient(manifest, files))
    scope = _scope(tmp_path, 1)
    service.sync_course(scope, "71998")
    shutil.rmtree(scope.courses_dir() / "71998")
    (scope.courses_dir() / "course_registry.json").unlink()
    log_path = scope.courses_dir() / ".course_sync_71998.json"
    log_path.write_text(
        json.dumps(
            {
                "course_id": "71998",
                "phase": "prepared",
                "staging_name": ".71998.staging-missing",
                "course_backup_name": ".71998.backup-missing",
                "registry_backup_name": ".course_registry.json.backup-missing",
                "old_course_exists": True,
                "old_registry_exists": True,
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(CourseDataIntegrityError, match="无法恢复"):
        service.list_courses(scope)


def test_two_users_can_sync_same_course_concurrently_without_shared_lock(
    tmp_path: Path,
) -> None:
    """不同用户的同名课程同步应进入各自操作锁并独立提交。"""

    manifest, files = _manifest()
    barrier = threading.Barrier(2)

    class ParallelUserUpstream(FakeCourseUpstreamClient):
        """在每个同步的首个文件处会合，证明两个用户可同时下载。"""

        def download_file(self, raw_url: str, destination: Path) -> CourseDownloadResponse:
            """首个字幕下载等待另一个用户进入，再写入文件。"""

            if raw_url.endswith("/subtitle"):
                barrier.wait(timeout=5)
            return super().download_file(raw_url, destination)

    service = CourseContentService(upstream_client=ParallelUserUpstream(manifest, files))
    scopes = [_scope(tmp_path, 1), _scope(tmp_path, 2)]
    errors: list[BaseException] = []

    def sync(scope: UserScope) -> None:
        """在线程中同步指定用户并收集异常。"""

        try:
            service.sync_course(scope, "71998")
        except BaseException as error:
            errors.append(error)

    threads = [threading.Thread(target=sync, args=(scope,)) for scope in scopes]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=5)

    assert errors == []
    assert all(
        (scope.courses_dir() / "71998" / "524638" / "subtitle_ragflow.txt").is_file()
        for scope in scopes
    )


def test_same_user_concurrent_different_courses_merges_registry_without_lost_update(
    tmp_path: Path,
) -> None:
    """同一用户不同课程可并行下载，但 registry 提交必须保留两次更新。"""

    barrier = threading.Barrier(2)

    class DynamicCourseUpstream:
        """按 course_id 动态生成单课次 manifest，并同步两个下载窗口。"""

        def fetch_manifest(self, course_id: str) -> dict[str, object]:
            """返回课程专属 URL 和 checksum。"""

            subtitle = f"# {course_id}\n".encode()
            slides = f"%PDF-{course_id}".encode()
            return {
                "course_id": course_id,
                "course_name": f"课程 {course_id}",
                "lessons": [
                    {
                        "sub_id": "10",
                        "title": "第一讲",
                        "files": [
                            {
                                "type": "subtitle",
                                "filename": "subtitle.md",
                                "download_url": f"/{course_id}/subtitle",
                                "sha256": _sha256(subtitle),
                            },
                            {
                                "type": "courseware",
                                "filename": "slides.pdf",
                                "download_url": f"/{course_id}/slides",
                                "sha256": _sha256(slides),
                            },
                        ],
                    }
                ],
            }

        def download_file(
            self,
            raw_url: str,
            destination: Path,
        ) -> CourseDownloadResponse:
            """让两个课程的字幕下载并行，再写入课程专属内容。"""

            course_id, role = raw_url.strip("/").split("/")
            if role == "subtitle":
                barrier.wait(timeout=5)
                payload = f"# {course_id}\n".encode()
            else:
                payload = f"%PDF-{course_id}".encode()
            destination.write_bytes(payload)
            return CourseDownloadResponse(final_url=raw_url, headers={})

    service = CourseContentService(upstream_client=DynamicCourseUpstream())
    scope = _scope(tmp_path, 1)
    errors: list[BaseException] = []

    def sync(course_id: str) -> None:
        """在线程中同步一门课程并收集异常。"""

        try:
            service.sync_course(scope, course_id)
        except BaseException as error:
            errors.append(error)

    threads = [threading.Thread(target=sync, args=(course_id,)) for course_id in ("100", "200")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=5)

    assert errors == []
    registry = json.loads(
        (scope.courses_dir() / "course_registry.json").read_text(encoding="utf-8")
    )
    assert set(registry["categories"]) == {"100", "200"}
    assert {course.course_id for course in service.list_courses(scope)} == {"100", "200"}


def test_registry_publish_error_rolls_back_course_snapshot_and_registry(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """registry 原子替换失败时，课程目录和 registry 都应恢复旧版本。"""

    manifest, files = _manifest()
    upstream = FakeCourseUpstreamClient(manifest, files)
    service = CourseContentService(upstream_client=upstream)
    scope = _scope(tmp_path, 1)
    service.sync_course(scope, "71998")
    old_detail = service.get_lesson(scope, "71998", "524638")
    changed_manifest, changed_files = _manifest(
        subtitle=b"# lesson\nchanged",
    )
    upstream.manifest = changed_manifest
    upstream.files = changed_files
    from study_content_opt import course_content as course_content_module

    original_write_json_atomic = course_content_module._write_json_atomic

    def fail_registry_write(path: Path, payload: object) -> None:
        """只让最终 registry 写失败，保留事务日志正常工作。"""

        if path.name == "course_registry.json":
            raise OSError("simulated registry write failure")
        original_write_json_atomic(path, payload)

    monkeypatch.setattr(course_content_module, "_write_json_atomic", fail_registry_write)

    with pytest.raises(OSError, match="simulated"):
        service.sync_course(scope, "71998")

    assert service.get_lesson(scope, "71998", "524638").title == old_detail.title
    assert not any(scope.courses_dir().glob(".course_sync_*.json"))


def test_upstream_removed_lesson_is_retained_without_implicit_delete(tmp_path: Path) -> None:
    """新 manifest 缺少旧课次时，本 change 应保留旧目录和 registry 条目。"""

    first_manifest, first_files = _manifest(lesson_id="100")
    second_manifest, second_files = _manifest(lesson_id="200")
    first_manifest["lessons"].append(second_manifest["lessons"][0])  # type: ignore[union-attr]
    first_files.update(second_files)
    upstream = FakeCourseUpstreamClient(first_manifest, first_files)
    service = CourseContentService(upstream_client=upstream)
    scope = _scope(tmp_path, 1)
    service.sync_course(scope, "71998")
    upstream.manifest, upstream.files = _manifest(lesson_id="100")

    result = service.sync_course(scope, "71998")

    assert result.status in {"completed", "unchanged"}
    assert [lesson.lesson_id for lesson in service.list_lessons(scope, "71998")] == [
        "100",
        "200",
    ]
    assert (scope.courses_dir() / "71998" / "200").is_dir()


def test_source_resolver_rejects_missing_or_duplicate_required_files(tmp_path: Path) -> None:
    """已提交课次缺少或重复字幕/PDF 时不得返回可疑源文件。"""

    manifest, files = _manifest()
    service = CourseContentService(upstream_client=FakeCourseUpstreamClient(manifest, files))
    scope = _scope(tmp_path, 1)
    service.sync_course(scope, "71998")
    lesson_dir = scope.courses_dir() / "71998" / "524638"
    (lesson_dir / "duplicate.txt").write_text("duplicate", encoding="utf-8")

    with pytest.raises(CourseDataIntegrityError, match="恰好"):
        service.resolve_lesson_sources(scope, "71998", "524638")
