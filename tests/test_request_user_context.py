"""开发环境请求用户上下文测试模块。

作用：
    验证多用户第一阶段提供独立的用户上下文模块，后续测试再逐步锁定其行为。

调用场景：
    开发请求身份解析、路由接入或配置开关变化时运行。
"""

from __future__ import annotations

import json
from importlib import import_module
from importlib.util import find_spec
from pathlib import Path
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI, HTTPException
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from study_content_opt.config import AppSettings
from study_content_opt.webapp.user_context import (
    UserContext,
    UserId,
    get_current_user_context,
    parse_development_user_id,
)


def test_request_user_context_module_exists() -> None:
    """身份解析必须位于独立模块，避免各路由自行读取具体凭证。"""

    assert find_spec("study_content_opt.webapp.user_context") is not None


def test_request_user_context_module_exposes_nominal_identity_boundary() -> None:
    """统一入口应暴露名义身份类型、开发凭证结构和唯一解析 dependency。"""

    module = import_module("study_content_opt.webapp.user_context")

    assert hasattr(module, "UserId")
    assert hasattr(module, "UserContext")
    assert hasattr(module, "DevelopmentUserCredential")
    assert hasattr(module, "parse_development_user_id")
    assert hasattr(module, "get_current_user_context")


@pytest.mark.parametrize("value", [0, 3, 9_223_372_036_854_775_807])
def test_user_id_accepts_signed_64_bit_non_negative_values(value: int) -> None:
    """default、普通用户和 signed 64-bit 上限都应保留精确数值。"""

    assert UserId(value=value).value == value


@pytest.mark.parametrize("value", [-1, 9_223_372_036_854_775_808, True])
def test_user_id_rejects_values_outside_nominal_identity_domain(value: int) -> None:
    """负数、超上限值和布尔值都不能伪装成内部用户身份。"""

    with pytest.raises((TypeError, ValueError)):
        UserId(value=value)


@pytest.mark.parametrize("raw_value", ["0", "3", "9223372036854775807"])
def test_parse_development_user_id_accepts_canonical_ascii_decimal(raw_value: str) -> None:
    """开发凭证只接受规范 ASCII 十进制文本。"""

    assert parse_development_user_id([raw_value]) == UserId(value=int(raw_value))


@pytest.mark.parametrize(
    "header_values",
    [
        [],
        ["3", "4"],
        [" 3"],
        ["3 "],
        ["３"],
        ["+3"],
        ["-1"],
        ["1.5"],
        [""],
        ["abc"],
        ["001"],
        ["9223372036854775808"],
        ["../3"],
        ["3/4"],
        ["."],
    ],
)
def test_parse_development_user_id_rejects_non_canonical_values(
    header_values: list[str],
) -> None:
    """非规范值必须以稳定错误码拒绝，不能进入用户身份或路径语义。"""

    with pytest.raises(HTTPException) as exc_info:
        parse_development_user_id(header_values)

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail["error_code"] == "invalid_user_id"
    assert isinstance(exc_info.value.detail["error_message"], str)
    assert exc_info.value.detail["error_message"].strip()


def _build_context_client(*, header_enabled: bool) -> TestClient:
    """构造只暴露用户上下文结果的测试应用。

    关键输入输出：
        输入为开发 header 开关；输出使用真实统一 dependency 的 TestClient。

    调用场景：
        测试凭证门禁、default fallback 和未注册数字 ID 时使用。
    """

    app = FastAPI()
    app.state.settings = AppSettings(
        llm_model="test-model",
        dev_user_header_enabled=header_enabled,
        _env_file=None,
    )

    @app.get("/context")
    def read_context(
        user_context: Annotated[UserContext, Depends(get_current_user_context)],
    ) -> dict[str, int]:
        """把名义用户身份投影为便于 HTTP 断言的数字。"""

        return {"user_id": user_context.user_id.value}

    return TestClient(app)


def _write_minimal_course_registry(project_root: Path) -> None:
    """写入最小注册表，使 webapp 路由测试不依赖仓库真实数据。"""

    courses_dir = project_root / "courses"
    courses_dir.mkdir(parents=True)
    (courses_dir / "course_registry.json").write_text(
        json.dumps(
            {
                "categories": {
                    "test": {
                        "name": "测试课程",
                        "system_b_path": "test",
                        "materials": [
                            {
                                "material_key": "missing_material",
                                "artifact_path": "test/missing_material",
                            }
                        ],
                    }
                }
            }
        ),
        encoding="utf-8",
    )


def _build_webapp_client(
    project_root: Path,
    *,
    header_enabled: bool,
) -> tuple[TestClient, FastAPI]:
    """构造使用临时空数据目录的完整 webapp。

    关键输入输出：
        输入为临时项目根目录和开发 header 开关；输出测试客户端及应用实例。

    调用场景：
        验证 `/api` router 门禁、健康检查例外和 dependency 图时使用。
    """

    from study_content_opt.webapp.main import create_webapp

    _write_minimal_course_registry(project_root)
    settings = AppSettings(
        llm_model="test-model",
        dev_user_header_enabled=header_enabled,
        _env_file=None,
    )
    app = create_webapp(
        artifacts_dir=project_root / "artifacts",
        project_root=project_root,
        settings=settings,
    )
    return TestClient(app), app


def test_missing_development_credential_uses_default_user() -> None:
    """开发请求无凭证时必须兼容现有调用并解析为 default 用户。"""

    response = _build_context_client(header_enabled=False).get("/context")

    assert response.status_code == 200
    assert response.json() == {"user_id": 0}


def test_enabled_development_credential_selects_requested_user() -> None:
    """显式开启开关后，合法 header 应解析为对应请求用户。"""

    response = _build_context_client(header_enabled=True).get(
        "/context",
        headers={"X-User-Id": "3"},
    )

    assert response.status_code == 200
    assert response.json() == {"user_id": 3}


def test_unregistered_canonical_user_id_is_accepted() -> None:
    """第一阶段没有用户注册表，语法合法的用户 ID 不应被额外拒绝。"""

    response = _build_context_client(header_enabled=True).get(
        "/context",
        headers={"X-User-Id": "812345"},
    )

    assert response.status_code == 200
    assert response.json() == {"user_id": 812345}


def test_query_user_id_does_not_override_default_identity() -> None:
    """业务 query 参数不能成为当前请求的身份来源。"""

    response = _build_context_client(header_enabled=True).get("/context?user_id=3")

    assert response.status_code == 200
    assert response.json() == {"user_id": 0}


def test_disabled_development_credential_returns_stable_error_contract() -> None:
    """开关关闭时必须拒绝 header，且不能静默回落到 default 用户。"""

    response = _build_context_client(header_enabled=False).get(
        "/context",
        headers={"X-User-Id": "3"},
    )

    assert response.status_code == 400
    detail = response.json()["detail"]
    assert detail["error_code"] == "development_credential_not_allowed"
    assert isinstance(detail["error_message"], str)
    assert detail["error_message"].strip()


def test_invalid_development_credential_returns_stable_error_contract() -> None:
    """开关开启时，非规范 header 必须返回数字状态、错误码和可读提示。"""

    response = _build_context_client(header_enabled=True).get(
        "/context",
        headers={"X-User-Id": "001"},
    )

    assert response.status_code == 400
    detail = response.json()["detail"]
    assert detail["error_code"] == "invalid_user_id"
    assert isinstance(detail["error_message"], str)
    assert detail["error_message"].strip()


def test_healthz_does_not_parse_development_credential(tmp_path: Path) -> None:
    """健康检查位于受保护 router 外，非法 header 不应影响探活。"""

    client, _ = _build_webapp_client(tmp_path, header_enabled=True)

    response = client.get("/healthz", headers={"X-User-Id": "001"})

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def _collect_dependency_calls(dependant) -> list[object]:
    """递归收集 FastAPI dependency 图中的 callable。"""

    calls = [dependant.call]
    for dependency in dependant.dependencies:
        calls.extend(_collect_dependency_calls(dependency))
    return calls


def test_every_api_route_uses_router_and_explicit_user_context_dependency(
    tmp_path: Path,
) -> None:
    """所有 `/api` 路由都必须同时受 router 默认门禁并显式获得上下文。"""

    _, app = _build_webapp_client(tmp_path, header_enabled=False)
    api_routes = [
        route
        for route in app.routes
        if isinstance(route, APIRoute) and route.path.startswith("/api")
    ]

    assert api_routes
    assert all(
        _collect_dependency_calls(route.dependant).count(get_current_user_context) >= 2
        for route in api_routes
    )


def test_router_and_endpoint_reuse_one_user_context_resolution(tmp_path: Path) -> None:
    """同一 callable 的 router 和参数依赖应命中 FastAPI 请求级缓存。"""

    client, app = _build_webapp_client(tmp_path, header_enabled=False)
    calls = 0

    def resolve_once() -> UserContext:
        """记录 dependency 实际执行次数并返回固定 default 用户。"""

        nonlocal calls
        calls += 1
        return UserContext(user_id=UserId(value=0))

    app.dependency_overrides[get_current_user_context] = resolve_once

    response = client.get("/api/materials")

    assert response.status_code == 200
    assert calls == 1


def test_development_user_context_stage_does_not_yet_isolate_single_user_data(
    tmp_path: Path,
) -> None:
    """本阶段只定义开发身份入口，两个用户仍会调用同一个现有单用户服务。"""

    client, _ = _build_webapp_client(tmp_path, header_enabled=True)

    first_response = client.get("/api/materials", headers={"X-User-Id": "1"})
    second_response = client.get("/api/materials", headers={"X-User-Id": "2"})

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    assert first_response.json() == second_response.json()
