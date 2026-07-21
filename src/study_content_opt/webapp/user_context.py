"""开发环境请求用户上下文模块。

作用：
    集中定义请求级用户身份及开发凭证解析入口，避免业务路由自行读取凭证。

调用场景：
    FastAPI 用户数据路由在处理请求前，通过统一 dependency 获取当前用户身份。
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from fastapi import HTTPException, Request

from study_content_opt.config import AppSettings

MAX_USER_ID = 9_223_372_036_854_775_807
_CANONICAL_USER_ID_PATTERN = re.compile(r"(?:0|[1-9][0-9]*)")


@dataclass(frozen=True, slots=True)
class UserId:
    """用户身份值对象。

    核心字段：
        `value` 保存内部数字用户 ID；后续用户数据边界使用该类型而非裸整数。

    调用场景：
        请求凭证解析成功或无凭证回落到 default 用户时构造。
    """

    value: int

    def __post_init__(self) -> None:
        """校验用户 ID 必须是 signed 64-bit 范围内的非负整数。"""

        if type(self.value) is not int:
            raise TypeError("用户 ID 必须是整数。")
        if not 0 <= self.value <= MAX_USER_ID:
            raise ValueError("用户 ID 必须位于 signed 64-bit 非负范围内。")


@dataclass(frozen=True, slots=True)
class DevelopmentUserCredential:
    """开发环境 header 凭证来源。

    核心字段：
        `header_name` 标识凭证入口，`raw_value` 保留完成严格校验的原始文本。

    调用场景：
        开发凭证开关开启且请求提供 `X-User-Id` 时记录身份来源。
    """

    header_name: str
    raw_value: str


@dataclass(frozen=True, slots=True)
class UserContext:
    """单次请求的当前用户上下文。

    核心字段：
        `user_id` 是名义用户身份；`development_credential` 仅记录开发凭证来源。

    调用场景：
        FastAPI 路由通过统一 dependency 获得当前请求用户时使用。
    """

    user_id: UserId
    development_credential: DevelopmentUserCredential | None = None


def parse_development_user_id(header_values: Sequence[str]) -> UserId:
    """解析开发用户 ID header。

    关键输入输出：
        输入为请求中全部 `X-User-Id` 值；输出为通过规范校验的 `UserId`。

    调用场景：
        统一请求 dependency 在开发凭证开关开启后调用。
    """

    if len(header_values) != 1:
        raise _credential_error(
            "invalid_user_id",
            "X-User-Id 必须恰好提供一次。",
        )

    raw_value = header_values[0]
    if _CANONICAL_USER_ID_PATTERN.fullmatch(raw_value) is None:
        raise _credential_error(
            "invalid_user_id",
            "X-User-Id 必须是规范的 ASCII 十进制用户 ID。",
        )

    try:
        return UserId(value=int(raw_value))
    except (TypeError, ValueError) as error:
        raise _credential_error(
            "invalid_user_id",
            "X-User-Id 超出允许的用户 ID 范围。",
        ) from error


def get_current_user_context(request: Request) -> UserContext:
    """解析当前 FastAPI 请求的用户上下文。

    关键输入输出：
        输入为请求对象；输出请求级 `UserContext`，错误时由后续实现返回统一 HTTP 错误。

    调用场景：
        `/api` router 及具体用户数据路由作为同一 dependency 引用。
    """

    settings = _get_request_settings(request)
    header_values = request.headers.getlist("X-User-Id")
    if not header_values:
        return UserContext(user_id=UserId(value=0))

    if not settings.dev_user_header_enabled:
        raise _credential_error(
            "development_credential_not_allowed",
            "当前服务未启用开发用户凭证。",
        )

    user_id = parse_development_user_id(header_values)
    return UserContext(
        user_id=user_id,
        development_credential=DevelopmentUserCredential(
            header_name="X-User-Id",
            raw_value=header_values[0],
        ),
    )


def _get_request_settings(request: Request) -> AppSettings:
    """读取应用工厂保存的稳定配置。

    关键输入输出：
        输入为请求对象；输出应用级 `AppSettings`，缺失时抛出配置错误。

    调用场景：
        用户上下文 dependency 判断开发凭证开关时使用。
    """

    settings = getattr(request.app.state, "settings", None)
    if not isinstance(settings, AppSettings):
        raise RuntimeError("FastAPI 应用未配置 AppSettings。")
    return settings


def _credential_error(error_code: str, error_message: str) -> HTTPException:
    """构造开发凭证的稳定 HTTP 错误结构。

    关键输入输出：
        输入为机器错误码和可读提示；输出 HTTP 400 异常。

    调用场景：
        开发凭证门禁或用户 ID 语法校验失败时使用。
    """

    return HTTPException(
        status_code=400,
        detail={
            "error_code": error_code,
            "error_message": error_message,
        },
    )
