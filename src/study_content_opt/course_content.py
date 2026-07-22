"""用户级课程内容服务模块。

作用：
    在显式 UserScope 内同步、登记、查询和解析课程源文件，并为 FastAPI
    课程路由提供不保存当前用户状态的应用服务。

调用场景：
    课程 API 以及后续由 HTTP 发起的生成执行链路调用。
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import shutil
import tempfile
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Protocol
from urllib.parse import urljoin, urlsplit

import httpx

from study_content_opt.course_inputs import ResolvedCourseInputs
from study_content_opt.course_registry import CourseRegistry, CourseRegistryError
from study_content_opt.webapp.models import (
    CourseFileSummary,
    CourseLessonDetail,
    CourseLessonSummary,
    CourseSummary,
    CourseSyncFailure,
    CourseSyncResult,
)
from study_content_opt.webapp.user_data_paths import (
    ScopeDir,
    UserPathEscapeError,
    UserScope,
)

_MANIFEST_NAME = ".course_materials_manifest.json"
_REGISTRY_NAME = "course_registry.json"
_TRANSACTION_PREFIX = ".course_sync_"
_NUMERIC_ID = re.compile(r"[0-9]+")


class CourseContentError(RuntimeError):
    """课程内容同步或读取错误。"""


class CourseNotFoundError(CourseContentError):
    """当前用户作用域内不存在指定课程或课次。"""


class CourseDataIntegrityError(CourseContentError):
    """已提交课程数据不再满足完整性约束。"""


class CourseRegistryConflictError(CourseContentError):
    """待登记课程材料与现有 registry 条目冲突。"""


class CourseSyncInProgressError(CourseContentError):
    """同一用户同一课程已有同步正在执行。"""


class UpstreamCourseError(CourseContentError):
    """上游 manifest 或文件请求不满足同步契约。"""


@dataclass(frozen=True, slots=True)
class CourseDownloadResponse:
    """上游文件下载结果。

    核心字段：
        final_url 是重定向后的最终 URL；headers 是响应头快照。

    调用场景：
        上游客户端下载文件后向课程服务返回校验所需元数据。
    """

    final_url: str
    headers: Mapping[str, str]


class CourseUpstreamClient(Protocol):
    """课程服务依赖的最小上游客户端协议。"""

    def fetch_manifest(self, course_id: str) -> dict[str, object]:
        """读取并返回指定课程的上游 manifest。"""

    def download_file(self, raw_url: str, destination: Path) -> CourseDownloadResponse:
        """把单个上游文件写入 destination 并返回响应元数据。"""


class HttpCourseUpstreamClient:
    """受服务端 origin allowlist 约束的课程资料 HTTP 客户端。

    核心字段：
        base_url 决定 manifest 地址和相对文件 URL 基准；allowed_origins
        额外允许独立对象存储，不接受业务请求覆盖。

    调用场景：
        FastAPI 应用启动时按 AppSettings 创建一个共享实例。
    """

    def __init__(
        self,
        *,
        base_url: str,
        connect_timeout_seconds: float,
        read_timeout_seconds: float,
        file_retry_count: int,
        allowed_origins: list[str],
    ) -> None:
        """校验并保存服务端网络配置。"""

        self._base_url = base_url.rstrip("/")
        self._timeout = httpx.Timeout(
            connect=connect_timeout_seconds,
            read=read_timeout_seconds,
            write=read_timeout_seconds,
            pool=connect_timeout_seconds,
        )
        self._file_retry_count = file_retry_count
        base_origin = _url_origin(self._base_url)
        self._allowed_origins = {base_origin}
        for raw_origin in allowed_origins:
            self._allowed_origins.add(_configured_origin(raw_origin))
        self._client = httpx.Client(timeout=self._timeout, follow_redirects=False)

    def fetch_manifest(self, course_id: str) -> dict[str, object]:
        """请求并解析指定课程的上游 manifest。"""

        _validate_numeric_id("course_id", course_id)
        url = f"{self._base_url}/api/v1/courses/{course_id}/materials/manifest"
        self._validate_url(url)
        try:
            response = self._request_stream("GET", url, {"Accept": "application/json"})
            try:
                payload = json.loads(response.read())
            finally:
                response.close()
        except UpstreamCourseError:
            raise
        except (httpx.HTTPError, OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise UpstreamCourseError("上游 manifest 请求失败。") from error
        if not isinstance(payload, dict):
            raise UpstreamCourseError("上游 manifest 根节点必须是 object。")
        return payload

    def resolve_download_url(self, raw_url: str) -> str:
        """解析相对或绝对下载 URL，并拒绝未允许 origin。"""

        resolved = urljoin(f"{self._base_url}/", raw_url)
        self._validate_url(resolved)
        return resolved

    def download_file(self, raw_url: str, destination: Path) -> CourseDownloadResponse:
        """下载单个文件到 staging，并按配置对传输失败重试。"""

        url = self.resolve_download_url(raw_url)
        for _attempt in range(self._file_retry_count + 1):
            destination.unlink(missing_ok=True)
            try:
                response = self._request_stream("GET", url, {"Accept": "*/*"})
                try:
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    with destination.open("wb") as output:
                        for chunk in response.iter_bytes():
                            output.write(chunk)
                    return CourseDownloadResponse(
                        final_url=str(response.url),
                        headers=dict(response.headers.items()),
                    )
                finally:
                    response.close()
            except UpstreamCourseError:
                destination.unlink(missing_ok=True)
                raise
            except (httpx.HTTPError, OSError):
                destination.unlink(missing_ok=True)
        raise UpstreamCourseError("上游文件下载失败。")

    def _request_stream(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str],
    ) -> httpx.Response:
        """发起不自动跟随重定向的流请求，并逐跳校验目标 origin。"""

        current_url = url
        for _redirect_count in range(10):
            self._validate_url(current_url)
            request = self._client.build_request(method, current_url, headers=headers)
            response = self._client.send(request, stream=True, follow_redirects=False)
            if response.status_code in {301, 302, 303, 307, 308}:
                location = response.headers.get("Location")
                response.close()
                if not location:
                    raise UpstreamCourseError("上游重定向缺少 Location。")
                current_url = urljoin(current_url, location)
                self._validate_url(current_url)
                continue
            self._validate_url(str(response.url))
            if response.status_code >= 400:
                response.close()
                raise UpstreamCourseError("上游响应失败。")
            return response
        raise UpstreamCourseError("上游重定向次数超过限制。")

    def _validate_url(self, url: str) -> None:
        """确保 URL 使用 HTTP(S) 且 origin 位于服务端 allowlist。"""

        origin = _url_origin(url)
        if origin not in self._allowed_origins:
            raise UpstreamCourseError(f"下载 URL origin 未被允许: {origin}")


@dataclass(frozen=True, slots=True)
class _PreparedFile:
    """完成 manifest 校验的单个上游文件计划。"""

    role: str
    source_filename: str
    download_url: str
    expected_sha256: str | None
    stable_file_id: str | None


@dataclass(frozen=True, slots=True)
class _PreparedLesson:
    """完成 manifest 校验的单个上游课次计划。"""

    lesson_id: str
    title: str
    video_name: str
    files: tuple[_PreparedFile, _PreparedFile]
    fingerprint: str
    strong_fingerprint: bool


@dataclass(frozen=True, slots=True)
class _PreparedManifest:
    """完成整体身份和重复项校验的上游课程计划。"""

    course_id: str
    course_name: str
    lessons: tuple[_PreparedLesson, ...]
    fingerprint: str
    strong_fingerprint: bool


class _FileLock:
    """基于 flock 的跨进程共享或独占锁。"""

    def __init__(self, path: Path) -> None:
        """保存锁文件路径；实际文件在进入上下文时创建。"""

        self.path = path

    @contextmanager
    def acquire(
        self,
        *,
        shared: bool = False,
        blocking: bool = True,
    ) -> Iterator[None]:
        """按指定模式持有跨进程锁，并在离开上下文时释放。"""

        self.path.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600)
        operation = fcntl.LOCK_SH if shared else fcntl.LOCK_EX
        if not blocking:
            operation |= fcntl.LOCK_NB
        try:
            fcntl.flock(descriptor, operation)
        except BlockingIOError:
            os.close(descriptor)
            raise
        try:
            yield
        finally:
            fcntl.flock(descriptor, fcntl.LOCK_UN)
            os.close(descriptor)


@dataclass(frozen=True, slots=True)
class _ScopePaths:
    """单次用户课程操作使用的安全路径和锁集合。"""

    user_scope: UserScope
    course_id: str

    @property
    def courses_dir(self) -> Path:
        """返回当前用户课程根。"""

        return self.user_scope.courses_dir()

    @property
    def course_dir(self) -> Path:
        """返回安全解析后的课程目录。"""

        raw_path = self.courses_dir / self.course_id
        if raw_path.is_symlink():
            raise CourseDataIntegrityError("课程目录不得是符号链接。")
        try:
            return self.user_scope.resolve_within(ScopeDir.COURSES, self.course_id)
        except UserPathEscapeError as error:
            raise CourseDataIntegrityError("课程目录逃出用户课程根。") from error

    @property
    def registry_path(self) -> Path:
        """返回当前用户 registry 路径。"""

        raw_path = self.courses_dir / _REGISTRY_NAME
        if raw_path.is_symlink():
            raise CourseDataIntegrityError("用户课程 registry 不得是符号链接。")
        try:
            return self.user_scope.resolve_within(ScopeDir.COURSES, _REGISTRY_NAME)
        except UserPathEscapeError as error:
            raise CourseDataIntegrityError("用户课程 registry 逃出用户课程根。") from error

    @property
    def operation_lock(self) -> _FileLock:
        """返回同用户同课程同步操作锁。"""

        return _FileLock(self.user_scope.root() / ".course_locks" / f"sync-{self.course_id}.lock")

    @property
    def registry_lock(self) -> _FileLock:
        """返回用户级 registry 读写锁。"""

        return _FileLock(self.user_scope.root() / ".course_locks" / "registry.lock")

    @property
    def course_lock(self) -> _FileLock:
        """返回单课程数据读写锁。"""

        return _FileLock(
            self.user_scope.root()
            / ".course_locks"
            / f"course-{hashlib.sha256(self.course_id.encode()).hexdigest()}.lock"
        )


class CourseContentService:
    """无可变用户状态的课程同步与查询服务。

    核心字段：
        upstream_client 只保存应用级上游通信能力，不保存当前用户或用户目录。

    调用场景：
        FastAPI 共享一个实例，每次公开调用显式传入当前请求的 UserScope。
    """

    def __init__(self, *, upstream_client: CourseUpstreamClient) -> None:
        """注入不可变的上游课程客户端。"""

        self._upstream_client = upstream_client

    def sync_course(self, user_scope: UserScope, course_id: str) -> CourseSyncResult:
        """同步当前用户的一门课程并发布完整快照。

        关键输入输出：
            输入显式用户作用域和纯数字课程 ID；输出四态同步结果。

        调用场景：
            课程同步 HTTP handler 完成请求 DTO 校验后调用。
        """

        _validate_numeric_id("course_id", course_id)
        _validate_user_scope(user_scope)
        paths = _ScopePaths(user_scope, course_id)
        try:
            with paths.operation_lock.acquire(blocking=False):
                return self._sync_with_operation_lock(user_scope, course_id, paths)
        except BlockingIOError as error:
            raise CourseSyncInProgressError(f"课程 {course_id} 已有同步正在执行。") from error

    def list_courses(self, user_scope: UserScope) -> list[CourseSummary]:
        """列出当前用户 registry 中已登记的课程摘要。"""

        _validate_user_scope(user_scope)
        courses_dir = user_scope.courses_dir()
        if not courses_dir.exists():
            return []
        _recover_user_transactions(user_scope)
        scope_paths = _ScopePaths(user_scope, "0")
        with scope_paths.registry_lock.acquire(shared=True):
            payload = _load_user_registry_payload(scope_paths.registry_path)
            result: list[CourseSummary] = []
            categories = payload["categories"]
            assert isinstance(categories, dict)
            for course_id, raw_category in categories.items():
                if not isinstance(raw_category, dict):
                    continue
                try:
                    _validate_numeric_id("course_id", str(course_id))
                except ValueError as error:
                    raise CourseDataIntegrityError("用户 registry 包含非法课程身份。") from error
                course_lock = _ScopePaths(user_scope, str(course_id)).course_lock
                with course_lock.acquire(shared=True):
                    manifest = _load_local_manifest_if_present(user_scope, str(course_id))
                    lessons = manifest.get("lessons", []) if manifest else []
                    sync_status = _manifest_sync_status(manifest)
                result.append(
                    CourseSummary(
                        course_id=str(course_id),
                        name=str(raw_category.get("name") or course_id),
                        lesson_count=len(lessons) if isinstance(lessons, list) else 0,
                        sync_status=sync_status,
                    )
                )
            return sorted(result, key=lambda item: item.course_id)

    def list_lessons(
        self,
        user_scope: UserScope,
        course_id: str,
    ) -> list[CourseLessonSummary]:
        """列出当前用户指定课程的规范课次摘要。"""

        _validate_numeric_id("course_id", course_id)
        _validate_user_scope(user_scope)
        courses_dir = user_scope.courses_dir()
        if not courses_dir.exists():
            raise CourseNotFoundError(f"课程不存在: {course_id}")
        paths = _ScopePaths(user_scope, course_id)
        _recover_course_transaction(paths)
        with paths.registry_lock.acquire(shared=True), paths.course_lock.acquire(shared=True):
            registry = _load_user_registry_payload(paths.registry_path)
            categories = registry["categories"]
            assert isinstance(categories, dict)
            if course_id not in categories:
                raise CourseNotFoundError(f"课程不存在: {course_id}")
            manifest = _load_local_manifest(user_scope, course_id)
            lessons = manifest["lessons"]
            assert isinstance(lessons, list)
            return [_lesson_summary(course_id, item) for item in lessons]

    def get_lesson(
        self,
        user_scope: UserScope,
        course_id: str,
        lesson_id: str,
    ) -> CourseLessonDetail:
        """读取当前用户单个规范课次的逻辑详情。"""

        _validate_numeric_id("lesson_id", lesson_id)
        _validate_user_scope(user_scope)
        for lesson in self.list_lessons(user_scope, course_id):
            if lesson.lesson_id == lesson_id:
                return CourseLessonDetail.model_validate(lesson.model_dump())
        raise CourseNotFoundError(f"课次不存在: {course_id}/{lesson_id}")

    def resolve_lesson_sources(
        self,
        user_scope: UserScope,
        course_id: str,
        lesson_id: str,
    ) -> ResolvedCourseInputs:
        """在当前用户已提交快照内解析唯一字幕和 PDF 源文件。"""

        _validate_numeric_id("course_id", course_id)
        _validate_numeric_id("lesson_id", lesson_id)
        _validate_user_scope(user_scope)
        paths = _ScopePaths(user_scope, course_id)
        _recover_course_transaction(paths)
        with paths.registry_lock.acquire(shared=True), paths.course_lock.acquire(shared=True):
            registry = _load_user_registry_payload(paths.registry_path)
            categories = registry["categories"]
            assert isinstance(categories, dict)
            if course_id not in categories:
                raise CourseNotFoundError(f"课程不存在: {course_id}")
            manifest = _load_local_manifest(user_scope, course_id)
            lessons = manifest["lessons"]
            assert isinstance(lessons, list)
            if not any(
                isinstance(lesson, dict) and str(lesson.get("sub_id") or "") == lesson_id
                for lesson in lessons
            ):
                raise CourseNotFoundError(f"课次不存在: {course_id}/{lesson_id}")
            raw_lesson_dir = user_scope.courses_dir() / course_id / lesson_id
            if raw_lesson_dir.is_symlink():
                raise CourseDataIntegrityError("课次目录不得是符号链接。")
            lesson_dir = user_scope.resolve_within(
                ScopeDir.COURSES,
                f"{course_id}/{lesson_id}",
            )
            if not lesson_dir.is_dir():
                raise CourseDataIntegrityError(f"课次目录不存在: {course_id}/{lesson_id}")
            try:
                transcripts = _safe_direct_files(user_scope, lesson_dir, ".txt")
                slides = _safe_direct_files(user_scope, lesson_dir, ".pdf")
            except UserPathEscapeError as error:
                raise CourseDataIntegrityError(
                    f"课次源文件逃出用户课程根: {course_id}/{lesson_id}"
                ) from error
            if len(transcripts) != 1 or len(slides) != 1:
                raise CourseDataIntegrityError(
                    f"课次源文件必须恰好包含一个字幕和一个 PDF: {course_id}/{lesson_id}"
                )
            return ResolvedCourseInputs(
                transcript_path=transcripts[0],
                slide_path=slides[0],
            )

    def _sync_with_operation_lock(
        self,
        user_scope: UserScope,
        course_id: str,
        paths: _ScopePaths,
    ) -> CourseSyncResult:
        """在同课程操作锁内执行 manifest 校验、下载和提交。"""

        _recover_course_transaction(paths)
        prepared = _prepare_manifest(
            self._upstream_client.fetch_manifest(course_id),
            course_id,
        )
        paths.courses_dir.mkdir(parents=True, exist_ok=True)
        with paths.registry_lock.acquire(shared=True):
            registry = _load_user_registry_payload(paths.registry_path)
            _merge_registry(registry, prepared, None)
        old_manifest = _load_local_manifest_if_present(user_scope, course_id)
        if (
            prepared.strong_fingerprint
            and old_manifest is not None
            and old_manifest.get("sync_complete") is True
            and old_manifest.get("sync_fingerprint") == prepared.fingerprint
            and _local_manifest_hashes_match(user_scope, course_id, old_manifest)
        ):
            return CourseSyncResult(status="unchanged", course_id=course_id)

        staging: Path | None = Path(
            tempfile.mkdtemp(prefix=f".{course_id}.staging-", dir=paths.courses_dir)
        )
        failures: list[CourseSyncFailure] = []
        succeeded: list[str] = []
        old_lessons = _manifest_lessons_by_id(old_manifest)
        if paths.course_dir.is_dir():
            _assert_tree_contains_no_symlinks(paths.course_dir)
            shutil.copytree(paths.course_dir, staging, dirs_exist_ok=True)
        try:
            new_lessons = dict(old_lessons)
            for lesson in prepared.lessons:
                lesson_staging = staging / lesson.lesson_id
                try:
                    local_lesson = self._download_lesson(lesson, lesson_staging)
                except UpstreamCourseError as error:
                    retained = new_lessons.get(lesson.lesson_id)
                    if retained is not None:
                        retained = json.loads(json.dumps(retained))
                        retained["sync_status"] = "failed"
                        new_lessons[lesson.lesson_id] = retained
                    failures.append(
                        CourseSyncFailure(
                            lesson_id=lesson.lesson_id,
                            title=lesson.title,
                            reason=_public_failure_reason(error),
                        )
                    )
                    continue
                new_lessons[lesson.lesson_id] = local_lesson
                succeeded.append(lesson.lesson_id)

            if not succeeded:
                return CourseSyncResult(
                    status="failed",
                    course_id=course_id,
                    failures=failures,
                    retained_lesson_ids=sorted(old_lessons),
                )

            local_manifest = {
                "course_id": course_id,
                "course_name": prepared.course_name,
                "sync_fingerprint": prepared.fingerprint,
                "sync_complete": not failures,
                "sync_status": "partial" if failures else "completed",
                "lessons": _order_local_lessons(new_lessons, prepared.lessons),
            }
            _write_json(staging / _MANIFEST_NAME, local_manifest)
            if (
                not failures
                and old_manifest is not None
                and old_manifest.get("sync_complete") is True
                and _same_local_course_state(
                    old_manifest,
                    local_manifest,
                )
            ):
                return CourseSyncResult(status="unchanged", course_id=course_id)

            with paths.registry_lock.acquire(), paths.course_lock.acquire():
                latest_registry = _load_user_registry_payload(paths.registry_path)
                merged_registry = _merge_registry(latest_registry, prepared, succeeded)
                _publish_snapshot(paths, staging, merged_registry)
                staging = None
            return CourseSyncResult(
                status="partial" if failures else "completed",
                course_id=course_id,
                succeeded_lesson_ids=succeeded,
                failures=failures,
                retained_lesson_ids=sorted(
                    lesson_id for lesson_id in old_lessons if lesson_id not in succeeded
                ),
            )
        finally:
            if staging is not None:
                shutil.rmtree(staging, ignore_errors=True)

    def _download_lesson(
        self,
        lesson: _PreparedLesson,
        lesson_staging: Path,
    ) -> dict[str, object]:
        """下载并校验一个完整课次，成功后返回本地 manifest 条目。"""

        download_dir = lesson_staging.parent / f".{lesson.lesson_id}.download-{uuid.uuid4().hex}"
        download_dir.mkdir(parents=True)
        files: list[dict[str, object]] = []
        try:
            for planned_file in lesson.files:
                filename = (
                    "subtitle_ragflow.txt"
                    if planned_file.role == "subtitle"
                    else _safe_pdf_filename(planned_file.source_filename, lesson.lesson_id)
                )
                destination = download_dir / filename
                download_response = self._upstream_client.download_file(
                    planned_file.download_url,
                    destination,
                )
                actual_sha256 = _sha256(destination)
                response_sha256 = next(
                    (
                        value.strip().lower()
                        for key, value in download_response.headers.items()
                        if key.lower() == "x-checksum-sha256"
                    ),
                    None,
                )
                if response_sha256 and re.fullmatch(r"[0-9a-f]{64}", response_sha256) is None:
                    raise UpstreamCourseError("上游响应 checksum 无效。")
                if (
                    planned_file.expected_sha256
                    and actual_sha256.lower() != planned_file.expected_sha256.lower()
                ):
                    raise UpstreamCourseError(
                        f"课次 {lesson.lesson_id} 的 {planned_file.role} checksum 不匹配。"
                    )
                if response_sha256 and actual_sha256.lower() != response_sha256:
                    raise UpstreamCourseError(f"课次 {lesson.lesson_id} 的响应 checksum 不匹配。")
                if planned_file.role == "subtitle":
                    try:
                        text = destination.read_text(encoding="utf-8")
                    except (OSError, UnicodeDecodeError) as error:
                        raise UpstreamCourseError("上游字幕不是有效 UTF-8 文本。") from error
                    if not text.strip() or "\x00" in text:
                        raise UpstreamCourseError("上游字幕内容无效。")
                else:
                    try:
                        with destination.open("rb") as file_obj:
                            header = file_obj.read(5)
                    except OSError as error:
                        raise UpstreamCourseError("上游 PDF 无法读取。") from error
                    if header != b"%PDF-":
                        raise UpstreamCourseError("上游课件不是有效 PDF。")
                files.append(
                    {
                        "type": planned_file.role,
                        "filename": filename,
                        "source_filename": planned_file.source_filename or None,
                        "size": destination.stat().st_size,
                        "sha256": actual_sha256,
                    }
                )
            shutil.rmtree(lesson_staging, ignore_errors=True)
            os.replace(download_dir, lesson_staging)
            return {
                "order": 0,
                "sub_id": lesson.lesson_id,
                "title": lesson.title,
                "video_name": lesson.video_name,
                "sync_fingerprint": lesson.fingerprint,
                "sync_status": "completed",
                "files": files,
            }
        finally:
            shutil.rmtree(download_dir, ignore_errors=True)


def _validate_numeric_id(field_name: str, value: str) -> None:
    """校验 API 和服务使用的课程身份必须是纯数字字符串。"""

    if not isinstance(value, str) or _NUMERIC_ID.fullmatch(value) is None:
        raise ValueError(f"{field_name} 必须是纯数字。")


def _validate_user_scope(user_scope: UserScope) -> None:
    """拒绝用户根或课程根被外部符号链接替换。"""

    root = user_scope.root()
    courses_dir = user_scope.courses_dir()
    if root.is_symlink() or courses_dir.is_symlink():
        raise CourseDataIntegrityError("用户课程根不得是符号链接。")


def _assert_tree_contains_no_symlinks(course_dir: Path) -> None:
    """在复制旧课程快照前拒绝任意直属或嵌套符号链接。"""

    for root, directories, files in os.walk(course_dir, followlinks=False):
        for name in [*directories, *files]:
            if (Path(root) / name).is_symlink():
                raise CourseDataIntegrityError("已提交课程快照包含符号链接。")


def _public_failure_reason(error: BaseException) -> str:
    """把内部下载/文件系统异常压缩为不含路径和 URL 的公开原因。"""

    if isinstance(error, UpstreamCourseError):
        return "上游文件下载或校验失败。"
    if isinstance(error, CourseDataIntegrityError):
        return "课程源文件完整性校验失败。"
    return "课次同步失败。"


def _url_origin(url: str) -> str:
    """把绝对 HTTP(S) URL 规范化为 scheme、host 和显式端口组成的 origin。"""

    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise UpstreamCourseError("课程上游 URL 必须是绝对 HTTP(S) URL。")
    if parsed.username is not None or parsed.password is not None:
        raise UpstreamCourseError("课程上游 URL 不得包含用户凭证。")
    default_port = 443 if parsed.scheme == "https" else 80
    try:
        port = parsed.port or default_port
    except ValueError as error:
        raise UpstreamCourseError("课程上游 URL 端口无效。") from error
    return f"{parsed.scheme}://{parsed.hostname.lower()}:{port}"


def _configured_origin(raw_origin: str) -> str:
    """校验部署配置中的额外 origin 不包含路径、query 或 fragment。"""

    parsed = urlsplit(raw_origin)
    if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
        raise UpstreamCourseError(f"允许下载 origin 不能包含路径: {raw_origin}")
    return _url_origin(raw_origin)


def _prepare_manifest(payload: object, expected_course_id: str) -> _PreparedManifest:
    """完整校验上游 manifest，并计算排除传输字段的稳定 fingerprint。"""

    if not isinstance(payload, dict):
        raise UpstreamCourseError("上游 manifest 根节点必须是 object。")
    raw_course_id = str(payload.get("course_id") or "").strip()
    if not raw_course_id:
        raise UpstreamCourseError("上游 manifest 缺少 course_id。")
    if raw_course_id != expected_course_id:
        raise UpstreamCourseError("上游 manifest 的 course_id 与请求不一致。")
    raw_lessons = payload.get("lessons") or payload.get("items") or payload.get("materials")
    if not isinstance(raw_lessons, list) or not raw_lessons:
        raise UpstreamCourseError("上游 manifest 必须包含非空课次数组。")
    lessons: list[_PreparedLesson] = []
    seen_ids: set[str] = set()
    for raw_lesson in raw_lessons:
        if not isinstance(raw_lesson, dict):
            raise UpstreamCourseError("上游 manifest 的课次必须是 object。")
        lesson_id = str(raw_lesson.get("sub_id") or "").strip()
        try:
            _validate_numeric_id("sub_id", lesson_id)
        except ValueError as error:
            raise UpstreamCourseError(str(error)) from error
        if lesson_id in seen_ids:
            raise UpstreamCourseError(f"上游 manifest 包含重复 sub_id: {lesson_id}")
        seen_ids.add(lesson_id)
        raw_files = raw_lesson.get("files")
        if not isinstance(raw_files, list):
            raise UpstreamCourseError(f"课次 {lesson_id} 缺少 files 数组。")
        prepared_files = [_prepare_file(item, lesson_id) for item in raw_files]
        subtitles = [item for item in prepared_files if item.role == "subtitle"]
        courseware = [item for item in prepared_files if item.role == "courseware"]
        if len(subtitles) != 1 or len(courseware) != 1 or len(prepared_files) != 2:
            raise UpstreamCourseError(f"课次 {lesson_id} 必须恰好包含一个字幕和一个 PDF。")
        title = str(raw_lesson.get("title") or "").strip()
        video_name = str(raw_lesson.get("video_name") or raw_lesson.get("name") or "").strip()
        semantic = {
            "sub_id": lesson_id,
            "title": title,
            "video_name": video_name,
            "files": [
                {
                    "role": item.role,
                    "source_filename": item.source_filename,
                    "sha256": item.expected_sha256,
                    "stable_file_id": item.stable_file_id,
                }
                for item in sorted(prepared_files, key=lambda item: item.role)
            ],
        }
        lessons.append(
            _PreparedLesson(
                lesson_id=lesson_id,
                title=title,
                video_name=video_name,
                files=(subtitles[0], courseware[0]),
                fingerprint=_fingerprint(semantic),
                strong_fingerprint=all(
                    item.expected_sha256 is not None or item.stable_file_id is not None
                    for item in prepared_files
                ),
            )
        )
    course_name = str(
        payload.get("course_name")
        or payload.get("title")
        or payload.get("name")
        or expected_course_id
    ).strip()
    semantic = {
        "course_id": expected_course_id,
        "course_name": course_name,
        "lessons": [lesson.fingerprint for lesson in lessons],
    }
    return _PreparedManifest(
        course_id=expected_course_id,
        course_name=course_name,
        lessons=tuple(lessons),
        fingerprint=_fingerprint(semantic),
        strong_fingerprint=all(lesson.strong_fingerprint for lesson in lessons),
    )


def _prepare_file(payload: object, lesson_id: str) -> _PreparedFile:
    """校验一个上游文件条目并归一化其字幕或 PDF 角色。"""

    if not isinstance(payload, dict):
        raise UpstreamCourseError(f"课次 {lesson_id} 的文件条目必须是 object。")
    raw_url = str(payload.get("download_url") or "").strip()
    if not raw_url:
        raise UpstreamCourseError(f"课次 {lesson_id} 的文件缺少 download_url。")
    source_filename = str(payload.get("filename") or payload.get("name") or "").strip()
    raw_type = str(payload.get("type") or payload.get("kind") or "").strip().lower()
    if raw_type in {"subtitle", "transcript"}:
        role = "subtitle"
    elif raw_type in {"courseware", "slides", "slide", "pdf"}:
        role = "courseware"
    elif source_filename.lower().endswith((".txt", ".md")):
        role = "subtitle"
    elif source_filename.lower().endswith(".pdf"):
        role = "courseware"
    else:
        raise UpstreamCourseError(f"课次 {lesson_id} 包含无法识别的文件角色。")
    expected_sha256 = str(payload.get("sha256") or "").strip().lower() or None
    if expected_sha256 is not None and re.fullmatch(r"[0-9a-f]{64}", expected_sha256) is None:
        raise UpstreamCourseError(f"课次 {lesson_id} 包含非法 sha256。")
    stable_file_id = str(payload.get("file_id") or payload.get("id") or "").strip() or None
    return _PreparedFile(
        role=role,
        source_filename=source_filename,
        download_url=raw_url,
        expected_sha256=expected_sha256,
        stable_file_id=stable_file_id,
    )


def _load_user_registry_payload(path: Path) -> dict[str, object]:
    """读取可为空的用户 registry 原始 payload，并校验非空 schema。"""

    if path.is_symlink():
        raise CourseDataIntegrityError("用户课程 registry 不得是符号链接。")
    if not path.exists():
        return {"categories": {}}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as error:
        raise CourseRegistryError(f"Course registry is not valid JSON: {path}") from error
    if isinstance(payload, dict) and payload.get("categories") == {}:
        return {"categories": {}}
    CourseRegistry.from_payload(payload)
    return payload


def _merge_registry(
    payload: dict[str, object],
    manifest: _PreparedManifest,
    lesson_ids: list[str] | None,
) -> dict[str, object]:
    """预检并合并课次登记，同时保留既有自定义字段。"""

    merged = json.loads(json.dumps(payload))
    categories = merged.setdefault("categories", {})
    if not isinstance(categories, dict):
        raise CourseRegistryConflictError("registry categories 必须是 object。")
    desired_ids = lesson_ids
    if desired_ids is None:
        desired_ids = [lesson.lesson_id for lesson in manifest.lessons]
    category = categories.get(manifest.course_id)
    if category is None:
        category = {
            "name": manifest.course_name,
            "system_b_path": manifest.course_id,
            "materials": [],
        }
        categories[manifest.course_id] = category
    if not isinstance(category, dict):
        raise CourseRegistryConflictError(f"课程分类冲突: {manifest.course_id}")
    materials = category.setdefault("materials", [])
    if not isinstance(materials, list):
        raise CourseRegistryConflictError(f"课程材料列表冲突: {manifest.course_id}")
    existing_by_key: dict[str, tuple[str, dict[str, object]]] = {}
    artifact_owners: dict[str, str] = {}
    for category_id, raw_category in categories.items():
        if not isinstance(raw_category, dict):
            continue
        for raw_material in raw_category.get("materials") or []:
            if not isinstance(raw_material, dict):
                continue
            key = str(raw_material.get("material_key") or "").strip()
            artifact_path = str(raw_material.get("artifact_path") or "").strip()
            existing_by_key[key] = (str(category_id), raw_material)
            artifact_owners[artifact_path] = key
    for lesson_id in desired_ids:
        key = f"courses_{manifest.course_id}_{lesson_id}"
        default_artifact = f"{manifest.course_id}/{key}"
        existing = existing_by_key.get(key)
        if existing is not None:
            existing_category, _raw_material = existing
            if existing_category != manifest.course_id:
                raise CourseRegistryConflictError(f"material_key 已被占用: {key}")
            continue
        owner = artifact_owners.get(default_artifact)
        if owner is not None and owner != key:
            raise CourseRegistryConflictError(f"artifact_path 已被占用: {default_artifact}")
        materials.append({"material_key": key, "artifact_path": default_artifact})
    if categories:
        CourseRegistry.from_payload(merged)
    return merged


def _load_local_manifest_if_present(
    user_scope: UserScope,
    course_id: str,
) -> dict[str, object] | None:
    """读取当前用户本地课程 manifest；文件不存在时返回 None。"""

    try:
        manifest_path = user_scope.resolve_within(
            ScopeDir.COURSES,
            f"{course_id}/{_MANIFEST_NAME}",
        )
    except UserPathEscapeError as error:
        raise CourseDataIntegrityError("课程 manifest 逃出用户课程根。") from error
    raw_manifest_path = user_scope.courses_dir() / course_id / _MANIFEST_NAME
    if raw_manifest_path.is_symlink():
        raise CourseDataIntegrityError("课程 manifest 不得是符号链接。")
    if not manifest_path.is_file():
        return None
    return _read_manifest(manifest_path, course_id)


def _load_local_manifest(user_scope: UserScope, course_id: str) -> dict[str, object]:
    """读取必须存在的本地课程 manifest。"""

    manifest = _load_local_manifest_if_present(user_scope, course_id)
    if manifest is None:
        raise CourseNotFoundError(f"课程不存在: {course_id}")
    return manifest


def _read_manifest(path: Path, course_id: str) -> dict[str, object]:
    """解析并执行本地 manifest 的最小完整性校验。"""

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise CourseDataIntegrityError(f"课程 manifest 不是合法 JSON: {course_id}") from error
    if not isinstance(payload, dict) or payload.get("course_id") != course_id:
        raise CourseDataIntegrityError(f"课程 manifest 身份无效: {course_id}")
    if not isinstance(payload.get("lessons"), list):
        raise CourseDataIntegrityError(f"课程 manifest 缺少 lessons: {course_id}")
    return payload


def _manifest_lessons_by_id(
    manifest: dict[str, object] | None,
) -> dict[str, dict[str, object]]:
    """把本地 manifest 课次列表转换为稳定身份映射。"""

    if manifest is None:
        return {}
    lessons = manifest["lessons"]
    assert isinstance(lessons, list)
    return {
        str(item.get("sub_id")): item
        for item in lessons
        if isinstance(item, dict) and str(item.get("sub_id") or "")
    }


def _order_local_lessons(
    lessons: dict[str, dict[str, object]],
    upstream_lessons: tuple[_PreparedLesson, ...],
) -> list[dict[str, object]]:
    """按上游顺序排列新课次，并把上游缺项的旧课次追加到末尾。"""

    upstream_order = [
        lesson.lesson_id for lesson in upstream_lessons if lesson.lesson_id in lessons
    ]
    ordered_ids = upstream_order + sorted(set(lessons) - set(upstream_order))
    result: list[dict[str, object]] = []
    for order, lesson_id in enumerate(ordered_ids, start=1):
        lesson = json.loads(json.dumps(lessons[lesson_id]))
        lesson["order"] = order
        result.append(lesson)
    return result


def _local_manifest_hashes_match(
    user_scope: UserScope,
    course_id: str,
    manifest: dict[str, object],
) -> bool:
    """校验 manifest 记录的全部本地文件摘要仍与磁盘一致。"""

    try:
        lessons = manifest["lessons"]
        assert isinstance(lessons, list)
        for lesson in lessons:
            if not isinstance(lesson, dict):
                return False
            lesson_id = str(lesson.get("sub_id") or "")
            files = lesson.get("files")
            if not isinstance(files, list):
                return False
            for file_info in files:
                if not isinstance(file_info, dict):
                    return False
                filename = str(file_info.get("filename") or "")
                path = user_scope.resolve_within(
                    ScopeDir.COURSES,
                    f"{course_id}/{lesson_id}/{filename}",
                )
                if not path.is_file() or _sha256(path) != file_info.get("sha256"):
                    return False
    except (AssertionError, KeyError, OSError, ValueError):
        return False
    return True


def _same_local_course_state(
    old_manifest: dict[str, object],
    new_manifest: dict[str, object],
) -> bool:
    """比较本地课程语义和实际摘要是否相同。"""

    return old_manifest.get("course_name") == new_manifest.get("course_name") and old_manifest.get(
        "lessons"
    ) == new_manifest.get("lessons")


def _manifest_sync_status(manifest: dict[str, object] | None) -> str:
    """读取课程 manifest 的公开同步状态，并兼容早期 manifest。"""

    if manifest is None:
        return "completed"
    raw_status = manifest.get("sync_status")
    if raw_status is None:
        return "partial" if manifest.get("sync_complete") is False else "completed"
    if raw_status not in {"completed", "partial"}:
        raise CourseDataIntegrityError("课程 manifest 的同步状态无效。")
    return str(raw_status)


def _lesson_summary(course_id: str, payload: object) -> CourseLessonSummary:
    """把已提交本地 manifest 条目转换为公开课次 DTO。"""

    if not isinstance(payload, dict):
        raise CourseDataIntegrityError(f"课程 {course_id} 包含非法课次条目。")
    try:
        raw_files = payload["files"]
        if not isinstance(raw_files, list):
            raise TypeError
        raw_status = payload.get("sync_status", "completed")
        if raw_status not in {"completed", "failed"}:
            raise ValueError
        files = [
            CourseFileSummary(
                file_type=str(item["type"]),
                size=int(item["size"]),
                sha256=str(item["sha256"]),
            )
            for item in raw_files
            if isinstance(item, dict)
        ]
        return CourseLessonSummary(
            course_id=course_id,
            lesson_id=str(payload["sub_id"]),
            lesson_order=int(payload["order"]),
            title=str(payload.get("title") or ""),
            sync_status=str(raw_status),
            files=files,
        )
    except (KeyError, TypeError, ValueError) as error:
        raise CourseDataIntegrityError(f"课程 {course_id} 的课次条目已损坏。") from error


def _safe_direct_files(user_scope: UserScope, directory: Path, suffix: str) -> list[Path]:
    """列出直属文件并校验符号链接解析结果仍在用户课程根内。"""

    result: list[Path] = []
    for candidate in directory.iterdir():
        if candidate.suffix.lower() != suffix:
            continue
        if candidate.is_symlink():
            raise UserPathEscapeError("课程源文件不得是符号链接。")
        relative = candidate.relative_to(user_scope.courses_dir())
        resolved = user_scope.resolve_within(ScopeDir.COURSES, relative)
        if resolved.is_file():
            result.append(resolved)
    return sorted(result)


def _safe_pdf_filename(source_filename: str, lesson_id: str) -> str:
    """把上游课件名清理为单个 PDF 文件名。"""

    normalized = PurePosixPath(source_filename.replace("\\", "/")).name.strip()
    normalized = re.sub(r'[:*?"<>|]', "_", normalized)
    if not normalized.lower().endswith(".pdf"):
        normalized = f"courseware_{lesson_id}.pdf"
    return normalized


def _publish_snapshot(
    paths: _ScopePaths,
    staging: Path,
    registry: dict[str, object],
) -> None:
    """发布课程目录和 registry，并在普通异常时恢复提交前状态。"""

    transaction_id = uuid.uuid4().hex
    course_backup = paths.courses_dir / f".{paths.course_id}.backup-{transaction_id}"
    registry_backup = paths.courses_dir / f".{_REGISTRY_NAME}.backup-{transaction_id}"
    old_course_exists = paths.course_dir.exists()
    old_registry_exists = paths.registry_path.exists()
    if old_registry_exists:
        shutil.copy2(paths.registry_path, registry_backup)
    transaction = {
        "course_id": paths.course_id,
        "phase": "prepared",
        "staging_name": staging.name,
        "course_backup_name": course_backup.name,
        "registry_backup_name": registry_backup.name,
        "old_course_exists": old_course_exists,
        "old_registry_exists": old_registry_exists,
    }
    log_path = _transaction_log_path(paths)
    _write_json_atomic(log_path, transaction)
    try:
        if old_course_exists:
            os.replace(paths.course_dir, course_backup)
        transaction["phase"] = "course_published"
        _write_json_atomic(log_path, transaction)
        os.replace(staging, paths.course_dir)
        _write_json_atomic(paths.registry_path, registry)
        transaction["phase"] = "registry_published"
        _write_json_atomic(log_path, transaction)
        transaction["phase"] = "committed"
        _write_json_atomic(log_path, transaction)
    except Exception:
        _rollback_transaction(paths, transaction)
        raise
    _cleanup_transaction(paths, transaction)


def _transaction_log_path(paths: _ScopePaths) -> Path:
    """返回课程事务日志路径。"""

    return paths.courses_dir / f"{_TRANSACTION_PREFIX}{paths.course_id}.json"


def _recover_user_transactions(user_scope: UserScope) -> None:
    """在读取用户课程数据前恢复该用户所有残留事务。"""

    courses_dir = user_scope.courses_dir()
    for log_path in sorted(courses_dir.glob(f"{_TRANSACTION_PREFIX}*.json")):
        if log_path.is_symlink():
            raise CourseDataIntegrityError("课程事务日志不得是符号链接。")
        course_id = log_path.stem.removeprefix(_TRANSACTION_PREFIX)
        if _NUMERIC_ID.fullmatch(course_id) is None:
            raise CourseDataIntegrityError("用户课程事务日志名称无效。")
        _recover_course_transaction(_ScopePaths(user_scope, course_id))


def _recover_course_transaction(paths: _ScopePaths) -> None:
    """按固定锁顺序恢复或清理单课程残留事务。"""

    log_path = _transaction_log_path(paths)
    if log_path.is_symlink():
        raise CourseDataIntegrityError("课程事务日志不得是符号链接。")
    if not log_path.is_file():
        return
    with paths.registry_lock.acquire(), paths.course_lock.acquire():
        if not log_path.is_file():
            return
        transaction = _read_transaction_log(log_path, expected_course_id=paths.course_id)
        phase = transaction["phase"]
        if phase == "committed":
            _cleanup_transaction(paths, transaction)
        else:
            _rollback_transaction(paths, transaction)


def _read_transaction_log(
    path: Path,
    *,
    expected_course_id: str | None = None,
) -> dict[str, object]:
    """读取并校验事务日志中仅用于恢复的阶段和对象名。"""

    if path.is_symlink():
        raise CourseDataIntegrityError("课程事务日志不得是符号链接。")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise CourseDataIntegrityError("课程事务日志不是合法 JSON。") from error
    if not isinstance(payload, dict) or payload.get("phase") not in {
        "prepared",
        "course_published",
        "registry_published",
        "committed",
    }:
        raise CourseDataIntegrityError("课程事务日志阶段无效。")
    if expected_course_id is not None and payload.get("course_id") != expected_course_id:
        raise CourseDataIntegrityError("课程事务日志课程身份无效。")
    course_id = str(payload.get("course_id") or expected_course_id or "")
    if _NUMERIC_ID.fullmatch(course_id) is None:
        raise CourseDataIntegrityError("课程事务日志课程身份无效。")
    prefixes = {
        "staging_name": f".{course_id}.staging-",
        "course_backup_name": f".{course_id}.backup-",
        "registry_backup_name": f".{_REGISTRY_NAME}.backup-",
    }
    for field in ("staging_name", "course_backup_name", "registry_backup_name"):
        value = payload.get(field)
        if (
            not isinstance(value, str)
            or not value
            or Path(value).name != value
            or not value.startswith(prefixes[field])
        ):
            raise CourseDataIntegrityError("课程事务日志临时对象名无效。")
    if not isinstance(payload.get("old_course_exists"), bool) or not isinstance(
        payload.get("old_registry_exists"),
        bool,
    ):
        raise CourseDataIntegrityError("课程事务日志旧对象状态无效。")
    return payload


def _internal_transaction_path(paths: _ScopePaths, name: str) -> Path:
    """把日志中的受信任 basename 解析到用户课程根。"""

    path = paths.courses_dir / name
    if path.parent != paths.courses_dir:
        raise CourseDataIntegrityError("课程事务临时对象路径无效。")
    if path.is_symlink():
        raise CourseDataIntegrityError("课程事务临时对象不得是符号链接。")
    try:
        resolved = path.resolve(strict=False)
        courses_root = paths.courses_dir.resolve(strict=False)
    except OSError as error:
        raise CourseDataIntegrityError("课程事务临时对象路径无法解析。") from error
    if not resolved.is_relative_to(courses_root):
        raise CourseDataIntegrityError("课程事务临时对象逃出用户课程根。")
    return path


def _rollback_transaction(
    paths: _ScopePaths,
    transaction: dict[str, object],
) -> None:
    """在提交完成标记前恢复旧课程目录和旧 registry。"""

    course_backup = _internal_transaction_path(
        paths,
        str(transaction["course_backup_name"]),
    )
    registry_backup = _internal_transaction_path(
        paths,
        str(transaction["registry_backup_name"]),
    )
    staging = _internal_transaction_path(paths, str(transaction["staging_name"]))
    old_course_exists = bool(transaction["old_course_exists"])
    old_registry_exists = bool(transaction["old_registry_exists"])
    if old_course_exists:
        if course_backup.exists():
            if not course_backup.is_dir():
                raise CourseDataIntegrityError("旧课程 backup 类型无效。")
            shutil.rmtree(paths.course_dir, ignore_errors=True)
            os.replace(course_backup, paths.course_dir)
        elif transaction["phase"] == "prepared" and paths.course_dir.is_dir():
            pass
        else:
            raise CourseDataIntegrityError("旧课程 backup 缺失，无法恢复一致状态。")
    else:
        if paths.course_dir.exists():
            if not paths.course_dir.is_dir():
                raise CourseDataIntegrityError("新课程目录类型无效。")
            shutil.rmtree(paths.course_dir)
    if old_registry_exists:
        if registry_backup.exists():
            if not registry_backup.is_file():
                raise CourseDataIntegrityError("旧 registry backup 类型无效。")
            os.replace(registry_backup, paths.registry_path)
        elif transaction["phase"] == "prepared" and paths.registry_path.is_file():
            pass
        else:
            raise CourseDataIntegrityError("旧 registry backup 缺失，无法恢复一致状态。")
    else:
        if paths.registry_path.exists():
            if not paths.registry_path.is_file():
                raise CourseDataIntegrityError("新 registry 类型无效。")
            paths.registry_path.unlink()
    shutil.rmtree(staging, ignore_errors=True)
    _cleanup_transaction(paths, transaction, keep_backups=False)


def _cleanup_transaction(
    paths: _ScopePaths,
    transaction: dict[str, object],
    *,
    keep_backups: bool = False,
) -> None:
    """清理已完成或已回滚事务留下的临时对象和日志。"""

    if not keep_backups:
        course_backup_path = _internal_transaction_path(
            paths,
            str(transaction["course_backup_name"]),
        )
        if course_backup_path.exists() and not course_backup_path.is_dir():
            raise CourseDataIntegrityError("课程 backup 类型无效。")
        shutil.rmtree(
            course_backup_path,
            ignore_errors=True,
        )
        registry_backup_path = _internal_transaction_path(
            paths,
            str(transaction["registry_backup_name"]),
        )
        if registry_backup_path.exists() and not registry_backup_path.is_file():
            raise CourseDataIntegrityError("registry backup 类型无效。")
        registry_backup_path.unlink(missing_ok=True)
    staging_path = _internal_transaction_path(
        paths,
        str(transaction["staging_name"]),
    )
    if staging_path.exists() and not staging_path.is_dir():
        raise CourseDataIntegrityError("课程 staging 类型无效。")
    shutil.rmtree(
        staging_path,
        ignore_errors=True,
    )
    _transaction_log_path(paths).unlink(missing_ok=True)


def _write_json_atomic(path: Path, payload: object) -> None:
    """通过同目录临时文件和原子替换持久化 JSON。"""

    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temp_path = Path(temp_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as file_obj:
            json.dump(payload, file_obj, ensure_ascii=False, indent=2)
            file_obj.write("\n")
            file_obj.flush()
            os.fsync(file_obj.fileno())
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)


def _write_json(path: Path, payload: object) -> None:
    """写入 staging 内尚未公开的 JSON 文件。"""

    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _fingerprint(payload: object) -> str:
    """对稳定 JSON 语义计算 SHA-256 fingerprint。"""

    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _sha256(path: Path) -> str:
    """流式计算本地文件 SHA-256。"""

    digest = hashlib.sha256()
    with path.open("rb") as file_obj:
        for chunk in iter(lambda: file_obj.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
