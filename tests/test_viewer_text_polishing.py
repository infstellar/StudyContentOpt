"""viewer 文本润色后端测试模块。

作用：
    覆盖 viewer 侧文本润色的配置、prompt、缓存和 HTTP 接口契约，
    确保该能力与原始学习材料读取逻辑解耦。

调用场景：
    新增 viewer 文本润色功能后，通过 pytest 运行本文件验证最小闭环。
"""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from study_content_opt.config import AppSettings
from study_content_opt.providers.llm import resolve_model_route
from study_content_opt.webapp.main import create_webapp
from study_content_opt.webapp.models import (
    ViewerTextPolishingRequest,
    ViewerTextPolishingResponse,
)
from study_content_opt.webapp.text_polishing import (
    VIEWER_TEXT_POLISHING_OPERATION,
    ViewerTextPolishingService,
    build_viewer_text_polishing_cache_key,
    build_viewer_text_polishing_prompt,
    build_viewer_text_polishing_source_hash,
)

from test_webapp_api import _write_sample_material


def _build_settings(
    tmp_path: Path,
    *,
    enabled: bool = True,
    min_length: int = 10,
    prompt_version: str = "viewer-v1",
) -> AppSettings:
    """构造带 viewer 润色配置的最小设置对象。"""

    return AppSettings(
        llm_model="test-model",
        cache_dir=tmp_path / ".cache",
        viewer_text_polishing_enabled=enabled,
        viewer_text_polishing_min_length=min_length,
        viewer_text_polishing_prompt_version=prompt_version,
        viewer_text_polishing_cache_subdir="viewer_text_polishing_test",
        viewer_text_polishing_api_key="viewer-polish-key",
        viewer_text_polishing_base_url="https://viewer-polish.example/v1",
        llm_operation_overrides={
            VIEWER_TEXT_POLISHING_OPERATION: {
                "provider": "openai",
                "model": "deepseek-v4",
                "credential_source": "viewer_text_polishing",
                "use_responses_api": False,
            }
        },
        _env_file=None,
    )


def _build_request(*, source_text: str = "这是一段需要润色的测试正文，它有点生硬，但是信息并不复杂。") -> ViewerTextPolishingRequest:
    """构造最小润色请求对象。"""

    return ViewerTextPolishingRequest(
        target_type="section",
        target_id="section_period_001_001",
        source_text=source_text,
        source_hash=build_viewer_text_polishing_source_hash(source_text),
    )


def test_viewer_text_polishing_settings_have_reasonable_defaults() -> None:
    """配置对象应提供 viewer 文本润色所需的最小默认值。"""

    settings = AppSettings(llm_model="test-model", _env_file=None)

    assert settings.viewer_text_polishing_enabled is False
    assert settings.viewer_text_polishing_prompt_version == "v1"
    assert settings.viewer_text_polishing_min_length > 0
    assert settings.viewer_text_polishing_cache_subdir


def test_viewer_text_polishing_route_can_use_independent_operation_override(
    tmp_path: Path,
) -> None:
    """viewer 润色应能通过独立 operation 解析专用模型路由。"""

    settings = _build_settings(tmp_path)

    route = resolve_model_route(
        settings,
        model_role="text",
        operation_name=VIEWER_TEXT_POLISHING_OPERATION,
    )

    assert route.provider == "openai"
    assert route.model == "deepseek-v4"
    assert route.base_url == "https://viewer-polish.example/v1"
    assert route.credential_source == "viewer_text_polishing"
    assert route.use_responses_api is False


def test_build_viewer_text_polishing_prompt_includes_constraints_and_style() -> None:
    """统一 prompt 应强调降 AI 味且不改事实，并允许拼接可选文风提示。"""

    prompt = build_viewer_text_polishing_prompt(
        source_text="原文内容",
        style_prompt="尽量更自然，但不要故作口语。",
    )

    assert "降低" in prompt
    assert "AI" in prompt
    assert "不要新增事实" in prompt
    assert "不要改变原意" in prompt
    assert "尽量更自然，但不要故作口语。" in prompt
    assert "原文内容" in prompt


def test_build_viewer_text_polishing_cache_key_binds_target_hash_model_and_prompt_version(
    tmp_path: Path,
) -> None:
    """缓存键应绑定目标身份、原文 hash、模型标识和 prompt 版本。"""

    settings = _build_settings(tmp_path, prompt_version="viewer-v2")
    request = _build_request()

    cache_key = build_viewer_text_polishing_cache_key(
        settings=settings,
        request=request,
    )

    assert request.target_type in cache_key
    assert request.target_id in cache_key
    assert request.source_hash in cache_key
    assert "deepseek-v4" in cache_key
    assert "viewer-v2" in cache_key


def test_viewer_text_polishing_service_uses_independent_cache_subdir_and_hits_cache(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """相同请求再次润色时应命中独立缓存目录而不重复调用模型。"""

    settings = _build_settings(tmp_path)
    request = _build_request()
    model_calls: list[str] = []

    def _fake_invoke_text_model(*, settings, prompt: str, operation_name: str) -> str:
        """记录调用并返回固定润色文本。"""

        assert operation_name == VIEWER_TEXT_POLISHING_OPERATION
        model_calls.append(prompt)
        return "润色后的正文。"

    monkeypatch.setattr(
        "study_content_opt.webapp.text_polishing.invoke_text_model",
        _fake_invoke_text_model,
    )
    service = ViewerTextPolishingService(settings=settings)

    first_response = service.polish_text(request)
    second_response = service.polish_text(request)
    cache_dir = settings.cache_dir / settings.viewer_text_polishing_cache_subdir

    assert first_response.status == "success"
    assert first_response.cache_hit is False
    assert second_response.status == "success"
    assert second_response.cache_hit is True
    assert second_response.polished_text == "润色后的正文。"
    assert len(model_calls) == 1
    assert cache_dir.exists()
    assert any(path.suffix == ".json" for path in cache_dir.rglob("*.json"))


def test_viewer_text_polishing_service_invalidates_cache_when_source_hash_changes(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """原文 hash 变化后不应复用旧缓存。"""

    settings = _build_settings(tmp_path)
    model_calls: list[str] = []

    def _fake_invoke_text_model(*, settings, prompt: str, operation_name: str) -> str:
        """按调用次数返回不同结果，便于断言是否重新触发模型。"""

        model_calls.append(prompt)
        return f"润色结果 {len(model_calls)}"

    monkeypatch.setattr(
        "study_content_opt.webapp.text_polishing.invoke_text_model",
        _fake_invoke_text_model,
    )
    service = ViewerTextPolishingService(settings=settings)

    first_request = _build_request(source_text="第一版原文内容，读起来比较硬。")
    second_request = _build_request(source_text="第二版原文内容，已经发生变化。")

    first_response = service.polish_text(first_request)
    second_response = service.polish_text(second_request)

    assert first_response.polished_text == "润色结果 1"
    assert second_response.polished_text == "润色结果 2"
    assert len(model_calls) == 2


def test_viewer_text_polishing_service_returns_safe_error_without_model_call_for_short_text(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """空文本或短文本应直接返回可回退的错误结构，而不是调用模型。"""

    settings = _build_settings(tmp_path, min_length=20)
    model_calls: list[str] = []

    def _fake_invoke_text_model(*, settings, prompt: str, operation_name: str) -> str:
        """如果被错误调用就记录下来。"""

        model_calls.append(prompt)
        return "不应调用"

    monkeypatch.setattr(
        "study_content_opt.webapp.text_polishing.invoke_text_model",
        _fake_invoke_text_model,
    )
    service = ViewerTextPolishingService(settings=settings)

    response = service.polish_text(
        ViewerTextPolishingRequest(
            target_type="section",
            target_id="section_short",
            source_text="太短了",
            source_hash=build_viewer_text_polishing_source_hash("太短了"),
        )
    )

    assert response.status == "error"
    assert response.error_code == "text_too_short"
    assert response.cache_hit is False
    assert not model_calls


def test_post_text_polish_returns_success_payload(tmp_path: Path) -> None:
    """API 成功时应返回统一响应结构和 cache_hit 标记。"""

    _write_sample_material(tmp_path)
    expected_response = ViewerTextPolishingResponse(
        target_type="section",
        target_id="section_period_001_001",
        source_hash="hash-001",
        status="success",
        polished_text="润色后的展示文本。",
        cache_hit=False,
    )
    settings = _build_settings(tmp_path)
    app = create_webapp(
        artifacts_dir=tmp_path / "artifacts",
        project_root=tmp_path,
        settings=settings,
        text_polishing_service=_StubTextPolishingService(expected_response),
    )
    client = TestClient(app)

    response = client.post(
        "/api/text-polish",
        json={
            "target_type": "section",
            "target_id": "section_period_001_001",
            "source_text": "这是一段需要润色的测试正文，它有点生硬，但是信息并不复杂。",
            "source_hash": "hash-001",
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "target_type": "section",
        "target_id": "section_period_001_001",
        "source_hash": "hash-001",
        "status": "success",
        "polished_text": "润色后的展示文本。",
        "cache_hit": False,
        "error_code": None,
        "error_message": None,
    }


def test_post_text_polish_returns_safe_error_payload_when_model_fails(tmp_path: Path) -> None:
    """模型失败时 API 应返回可安全回退的错误结构，而不是 500。"""

    _write_sample_material(tmp_path)
    settings = _build_settings(tmp_path)
    app = create_webapp(
        artifacts_dir=tmp_path / "artifacts",
        project_root=tmp_path,
        settings=settings,
        text_polishing_service=_StubTextPolishingService(
            ViewerTextPolishingResponse(
                target_type="section",
                target_id="section_period_001_001",
                source_hash="hash-001",
                status="error",
                cache_hit=False,
                error_code="model_error",
                error_message="上游模型暂时不可用。",
            )
        ),
    )
    client = TestClient(app)

    response = client.post(
        "/api/text-polish",
        json={
            "target_type": "section",
            "target_id": "section_period_001_001",
            "source_text": "这是一段需要润色的测试正文，它有点生硬，但是信息并不复杂。",
            "source_hash": "hash-001",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "error"
    assert response.json()["error_code"] == "model_error"
    assert response.json()["error_message"] == "上游模型暂时不可用。"


def test_post_text_polish_returns_safe_error_payload_when_feature_disabled(tmp_path: Path) -> None:
    """能力关闭时 API 应返回统一错误结构，便于前端直接回退原文。"""

    _write_sample_material(tmp_path)
    settings = _build_settings(tmp_path, enabled=False)
    client = TestClient(
        create_webapp(
            artifacts_dir=tmp_path / "artifacts",
            project_root=tmp_path,
            settings=settings,
        )
    )

    response = client.post(
        "/api/text-polish",
        json={
            "target_type": "section",
            "target_id": "section_period_001_001",
            "source_text": "这是一段需要润色的测试正文，它有点生硬，但是信息并不复杂。",
            "source_hash": "hash-001",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "error"
    assert response.json()["error_code"] == "disabled"


def test_post_text_polish_accepts_period_summary_target_type(tmp_path: Path) -> None:
    """API 应允许前端为 Period Summary 发起统一润色请求。"""

    _write_sample_material(tmp_path)
    expected_response = ViewerTextPolishingResponse(
        target_type="period_summary",
        target_id="period_001",
        source_hash="hash-period-001",
        status="success",
        polished_text="润色后的 period 摘要。",
        cache_hit=False,
    )
    app = create_webapp(
        artifacts_dir=tmp_path / "artifacts",
        project_root=tmp_path,
        settings=_build_settings(tmp_path),
        text_polishing_service=_StubTextPolishingService(expected_response),
    )
    client = TestClient(app)

    response = client.post(
        "/api/text-polish",
        json={
            "target_type": "period_summary",
            "target_id": "period_001",
            "source_text": "这一段先说明当前 period 的阅读目标，再概括正文如何帮助用户建立整体理解。",
            "source_hash": "hash-period-001",
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "target_type": "period_summary",
        "target_id": "period_001",
        "source_hash": "hash-period-001",
        "status": "success",
        "polished_text": "润色后的 period 摘要。",
        "cache_hit": False,
        "error_code": None,
        "error_message": None,
    }


def test_get_viewer_material_exposes_text_polishing_capability(tmp_path: Path) -> None:
    """材料详情接口应把文本润色能力和最小长度阈值透传给前端。"""

    _write_sample_material(tmp_path)
    settings = _build_settings(tmp_path, enabled=True, min_length=42)
    client = TestClient(
        create_webapp(
            artifacts_dir=tmp_path / "artifacts",
            project_root=tmp_path,
            settings=settings,
        )
    )

    response = client.get("/api/materials/sample_course")

    assert response.status_code == 200
    assert response.json()["capabilities"]["text_polishing"] is True
    assert response.json()["capabilities"]["text_polishing_min_length"] == 42


class _StubTextPolishingService:
    """最小 viewer 文本润色服务桩对象。

    作用：
        为 API 测试提供可预测的固定响应，避免测试依赖真实模型调用。
    """

    def __init__(self, response: ViewerTextPolishingResponse) -> None:
        """保存固定响应对象。"""

        self.response = response

    def polish_text(
        self,
        request: ViewerTextPolishingRequest,
    ) -> ViewerTextPolishingResponse:
        """忽略输入并返回预设响应。"""

        return self.response
