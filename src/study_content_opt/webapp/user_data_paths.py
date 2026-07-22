"""用户数据路径解析基础设施模块。

作用：
    定义每用户目录布局，并安全解析位于具体用户子目录内的不可信相对路径。

调用场景：
    后续多用户子 change 接入课程、产物、缓存或 System B 数据路径时使用。
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from study_content_opt.webapp.user_context import UserContext, UserId


class UserPathEscapeError(ValueError):
    """表示不可信路径为空、为绝对路径或逃出指定用户子目录。"""


class ScopeDir(Enum):
    """允许作为不可信相对路径安全边界的用户子目录。"""

    COURSES = "courses"
    ARTIFACTS = "artifacts"
    CACHE = "cache"
    SYSTEM_B = "system_b"


@dataclass(frozen=True, slots=True)
class UserScope:
    """单个用户的不可变数据目录作用域。

    核心字段：
        `user_id` 表示名义用户身份，`user_data_dir` 是已解析的绝对共享父目录。

    调用场景：
        下游服务需要获得用户目录，或安全解析外部相对路径时使用。
    """

    user_id: UserId
    user_data_dir: Path

    def __post_init__(self) -> None:
        """在作用域构造时校验身份类型和绝对路径不变量。"""

        if not isinstance(self.user_id, UserId):
            raise TypeError("user_id 必须是 UserId。")
        if not isinstance(self.user_data_dir, Path):
            raise TypeError("user_data_dir 必须是 Path。")
        if not self.user_data_dir.is_absolute():
            raise ValueError("user_data_dir 必须是绝对路径。")

    def root(self) -> Path:
        """返回当前用户的数据根，供可信的目录布局代码调用。"""

        return self.user_data_dir / f"u_{self.user_id.value}"

    def courses_dir(self) -> Path:
        """返回当前用户的课程内容及课程注册表目录。"""

        return self.root() / "courses"

    def artifacts_dir(self) -> Path:
        """返回当前用户的生成产物目录。"""

        return self.root() / "artifacts"

    def cache_dir(self) -> Path:
        """返回当前用户的派生缓存目录。"""

        return self.root() / "cache"

    def system_b_dir(self) -> Path:
        """返回当前用户位于产物目录内的 System B 数据目录。"""

        return self.artifacts_dir() / "system_b"

    def resolve_within(self, target: ScopeDir, relative: str | Path) -> Path:
        """在指定用户子目录内安全解析不可信相对路径。

        关键输入输出：
            `target` 选择内部定义的安全边界，`relative` 是外部相对路径；成功时
            返回跟随已有符号链接后的绝对路径，越界或空输入时抛出专用异常。

        调用场景：
            后续服务处理注册表字段、URL 参数或文件扫描结果时使用。
        """

        if not isinstance(target, ScopeDir):
            raise TypeError("target 必须是 ScopeDir。")
        if not isinstance(relative, (str, Path)):
            raise TypeError("relative 必须是 str 或 Path。")

        relative_path = Path(relative)
        if relative_path.is_absolute():
            raise UserPathEscapeError("relative 必须是相对路径。")

        base = self._base_for(target).resolve(strict=False)
        destination = (base / relative_path).resolve(strict=False)
        if destination == base:
            raise UserPathEscapeError("relative 不能指向基准目录自身。")
        if not destination.is_relative_to(base):
            raise UserPathEscapeError("路径落点逃出了指定的用户子目录。")
        return destination

    def _base_for(self, target: ScopeDir) -> Path:
        """把受限枚举映射为本作用域的具体子目录访问器结果。"""

        match target:
            case ScopeDir.COURSES:
                return self.courses_dir()
            case ScopeDir.ARTIFACTS:
                return self.artifacts_dir()
            case ScopeDir.CACHE:
                return self.cache_dir()
            case ScopeDir.SYSTEM_B:
                return self.system_b_dir()


def resolve_user_scope(user: UserContext, user_data_dir: Path) -> UserScope:
    """从请求用户上下文构造用户数据目录作用域。

    关键输入输出：
        输入请求级 `UserContext` 和绝对共享父目录，输出不可变 `UserScope`。

    调用场景：
        后续业务接入层已按项目根解析配置路径后，为一次请求建立路径边界时使用。
    """

    if not isinstance(user, UserContext):
        raise TypeError("user 必须是 UserContext。")
    return UserScope(user_id=user.user_id, user_data_dir=user_data_dir)
