"""用户数据路径解析基础设施测试模块。

作用：
    验证每用户目录布局、名义类型边界和不可信相对路径的安全解析规则。

调用场景：
    多用户业务服务接入路径解析器之前，以及后续调整用户目录布局时运行。
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from study_content_opt.webapp.user_context import UserContext, UserId
from study_content_opt.webapp.user_data_paths import (
    ScopeDir,
    UserPathEscapeError,
    UserScope,
    resolve_user_scope,
)


def _scope(user_data_dir: Path, user_id: int = 1) -> UserScope:
    """构造测试用用户作用域。

    关键输入输出：
        输入绝对用户数据根和数字 ID；输出经过名义类型包装的 `UserScope`。

    调用场景：
        路径安全用例需要减少重复构造代码时使用。
    """

    return UserScope(user_id=UserId(value=user_id), user_data_dir=user_data_dir)


@pytest.mark.parametrize("user_id", [0, 3, 9_223_372_036_854_775_807])
def test_user_scope_infrastructure_maps_supported_user_ids_to_absolute_roots(
    tmp_path: Path,
    user_id: int,
) -> None:
    """基础设施应把完整用户 ID 范围稳定映射到绝对用户根。"""

    scope = _scope(tmp_path / "user_data", user_id)

    assert scope.root() == tmp_path / "user_data" / f"u_{user_id}"
    assert scope.root().is_absolute()


def test_user_scope_infrastructure_exposes_expected_directory_layout(
    tmp_path: Path,
) -> None:
    """基础设施访问器应完整表达目录布局，但不代表业务已实现隔离。"""

    scope = _scope(tmp_path / "user_data", 0)
    root = tmp_path / "user_data" / "u_0"

    assert scope.root() == root
    assert scope.courses_dir() == root / "courses"
    assert scope.artifacts_dir() == root / "artifacts"
    assert scope.cache_dir() == root / "cache"
    assert scope.system_b_dir() == root / "artifacts" / "system_b"


def test_different_user_scopes_never_share_or_contain_each_others_paths(
    tmp_path: Path,
) -> None:
    """任一用户访问器路径都不能落入另一用户的目录树。"""

    scopes = [_scope(tmp_path / "user_data", user_id) for user_id in (0, 3)]
    paths = [
        [
            scope.root(),
            scope.courses_dir(),
            scope.artifacts_dir(),
            scope.cache_dir(),
            scope.system_b_dir(),
        ]
        for scope in scopes
    ]

    for left in paths[0]:
        for right in paths[1]:
            assert left != right
            assert not left.is_relative_to(right)
            assert not right.is_relative_to(left)


def test_user_scope_is_frozen_and_accessors_are_stable(tmp_path: Path) -> None:
    """用户作用域构造后不可变，同一访问器必须稳定返回同一路径。"""

    scope = _scope(tmp_path / "user_data", 3)

    assert scope.artifacts_dir() == scope.artifacts_dir()
    with pytest.raises(FrozenInstanceError):
        scope.user_data_dir = tmp_path / "other"  # type: ignore[misc]


@pytest.mark.parametrize("invalid_user", [0, 3, UserId(value=3), object()])
def test_resolve_user_scope_rejects_non_user_context_at_runtime(
    tmp_path: Path,
    invalid_user: object,
) -> None:
    """resolver 不能把裸 ID 或其他对象猜测为请求用户上下文。"""

    with pytest.raises(TypeError, match="UserContext"):
        resolve_user_scope(invalid_user, tmp_path / "user_data")  # type: ignore[arg-type]


@pytest.mark.parametrize("invalid_user_id", [0, 3, object()])
def test_user_scope_constructor_rejects_non_user_id_at_runtime(
    tmp_path: Path,
    invalid_user_id: object,
) -> None:
    """直接构造作用域时也必须立即执行名义身份类型校验。"""

    with pytest.raises(TypeError, match="UserId"):
        UserScope(  # type: ignore[arg-type]
            user_id=invalid_user_id,
            user_data_dir=tmp_path / "user_data",
        )


def test_resolve_user_scope_uses_user_context_identity(tmp_path: Path) -> None:
    """请求入口应只从 `UserContext.user_id` 派生用户作用域。"""

    scope = resolve_user_scope(
        UserContext(user_id=UserId(value=3)),
        tmp_path / "user_data",
    )

    assert scope.user_id == UserId(value=3)
    assert scope.root() == tmp_path / "user_data" / "u_3"


def test_relative_user_data_dir_is_rejected_by_all_construction_paths() -> None:
    """配置相对路径必须由后续接入层解析，作用域本身不能猜测基准。"""

    user = UserContext(user_id=UserId(value=0))

    with pytest.raises(ValueError, match="绝对路径"):
        resolve_user_scope(user, Path("user_data"))
    with pytest.raises(ValueError, match="绝对路径"):
        UserScope(user_id=user.user_id, user_data_dir=Path("user_data"))


def test_scope_dir_only_exposes_specific_user_subdirectories() -> None:
    """不可信路径不能选择用户根作为宽泛的安全边界。"""

    assert list(ScopeDir) == [
        ScopeDir.COURSES,
        ScopeDir.ARTIFACTS,
        ScopeDir.CACHE,
        ScopeDir.SYSTEM_B,
    ]
    assert not hasattr(ScopeDir, "ROOT")


@pytest.mark.parametrize(
    ("target", "relative", "suffix"),
    [
        (ScopeDir.COURSES, "math/lesson-1.md", "courses/math/lesson-1.md"),
        (ScopeDir.ARTIFACTS, "math/lesson-1", "artifacts/math/lesson-1"),
        (ScopeDir.CACHE, Path("llm_calls/key.json"), "cache/llm_calls/key.json"),
        (ScopeDir.SYSTEM_B, "course/question.json", "artifacts/system_b/course/question.json"),
    ],
)
def test_resolve_within_keeps_valid_nested_paths_in_selected_target(
    tmp_path: Path,
    target: ScopeDir,
    relative: str | Path,
    suffix: str,
) -> None:
    """合法的多层相对路径应解析到所选具体子目录内。"""

    scope = _scope(tmp_path / "user_data")

    result = scope.resolve_within(target, relative)

    assert result == (scope.root() / suffix).resolve(strict=False)
    assert result.is_relative_to(scope.resolve_within(target, relative).parent.parent)


@pytest.mark.parametrize(
    ("target", "relative"),
    [
        (ScopeDir.ARTIFACTS, "../../u_0/artifacts/secret"),
        (ScopeDir.CACHE, "../artifacts/secret"),
        (ScopeDir.ARTIFACTS, "/etc/passwd"),
        (ScopeDir.COURSES, Path("/home/example/course.md")),
        (ScopeDir.ARTIFACTS, ""),
        (ScopeDir.ARTIFACTS, "."),
    ],
)
def test_resolve_within_rejects_escape_absolute_and_empty_paths(
    tmp_path: Path,
    target: ScopeDir,
    relative: str | Path,
) -> None:
    """越界、绝对及等价于基准目录的输入必须统一失败。"""

    with pytest.raises(UserPathEscapeError):
        _scope(tmp_path / "user_data").resolve_within(target, relative)


def test_resolve_within_rejects_cross_user_symbolic_link(tmp_path: Path) -> None:
    """位于本用户目录内、实际指向其他用户的符号链接必须被拒绝。"""

    user_data_dir = tmp_path / "user_data"
    user_0_artifacts = user_data_dir / "u_0" / "artifacts"
    user_1_artifacts = user_data_dir / "u_1" / "artifacts"
    user_0_artifacts.mkdir(parents=True)
    user_1_artifacts.mkdir(parents=True)
    (user_1_artifacts / "evil_link").symlink_to(user_0_artifacts, target_is_directory=True)

    with pytest.raises(UserPathEscapeError):
        _scope(user_data_dir).resolve_within(
            ScopeDir.ARTIFACTS,
            "evil_link/secret.json",
        )


def test_resolve_within_accepts_valid_path_below_symbolic_link_ancestor(
    tmp_path: Path,
) -> None:
    """基准和落点两端都解析 realpath，祖先软链接不应造成误判。"""

    real_parent = tmp_path / "real"
    real_parent.mkdir()
    linked_parent = tmp_path / "linked"
    linked_parent.symlink_to(real_parent, target_is_directory=True)
    scope = _scope(linked_parent / "user_data")

    result = scope.resolve_within(ScopeDir.ARTIFACTS, "math/lesson-1")

    assert result == (
        real_parent / "user_data" / "u_1" / "artifacts" / "math" / "lesson-1"
    ).resolve(strict=False)


def test_path_infrastructure_has_no_side_effects_and_does_not_claim_business_isolation(
    tmp_path: Path,
) -> None:
    """本阶段只计算布局，不能提前创建用户目录或宣称业务数据已隔离。"""

    user_data_dir = tmp_path / "user_data"
    scope = _scope(user_data_dir, 0)

    scope.root()
    scope.courses_dir()
    scope.artifacts_dir()
    scope.cache_dir()
    scope.system_b_dir()
    scope.resolve_within(ScopeDir.ARTIFACTS, "math/lesson-1.json")

    assert not user_data_dir.exists()
