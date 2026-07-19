"""验证 OpenSpec 审阅 Skill 中确定性脚本的行为。"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest

SKILL_DIR = Path(__file__).parents[1] / ".codex" / "skills" / "openspec-review-change"


def test_skill_only_enables_readonly_snapshots_on_explicit_user_request() -> None:
    """只读快照必须默认关闭，且不能作为固定审阅边界影响结论。"""

    content = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    mandatory_boundaries = content.split("## 不可绕过的边界", maxsplit=1)[1].split(
        "## 解析输入", maxsplit=1
    )[0]

    assert "默认不建立只读快照" in content
    assert "只有用户明确要求启用只读快照或文件变更守卫时" in content
    assert "未启用时不影响 coverage 或 verdict" in content
    assert "审阅只读守卫" not in mandatory_boundaries


def _load_script(name: str) -> ModuleType:
    """按文件路径加载 Skill 脚本，供项目测试直接调用。"""

    path = SKILL_DIR / "scripts" / name
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_artifact_guard_detects_added_modified_and_removed_files(tmp_path: Path) -> None:
    """产物守卫应同时报告审阅阶段出现的三类文件变化。"""

    guard = _load_script("artifact_guard.py")
    change_dir = tmp_path / "change"
    spec_dir = change_dir / "specs" / "example"
    spec_dir.mkdir(parents=True)
    proposal = change_dir / "proposal.md"
    nested_spec = spec_dir / "spec.md"
    proposal.write_text("before", encoding="utf-8")
    nested_spec.write_text("requirement", encoding="utf-8")
    snapshot = guard.build_snapshot(change_dir)

    proposal.write_text("after", encoding="utf-8")
    nested_spec.unlink()
    (change_dir / "tasks.md").write_text("new", encoding="utf-8")

    assert guard.compare_snapshot(change_dir, snapshot) == {
        "added": ["tasks.md"],
        "modified": ["proposal.md"],
        "removed": ["specs/example/spec.md"],
    }


def test_artifact_guard_snapshot_is_stable(tmp_path: Path) -> None:
    """相同产物重复快照时应得到完全一致且有序的结果。"""

    guard = _load_script("artifact_guard.py")
    change_dir = tmp_path / "change"
    change_dir.mkdir()
    (change_dir / "tasks.md").write_text("tasks", encoding="utf-8")
    (change_dir / "proposal.md").write_text("proposal", encoding="utf-8")

    first = guard.build_snapshot(change_dir)
    second = guard.build_snapshot(change_dir)

    assert first == second
    assert list(first) == ["proposal.md", "tasks.md"]


def test_artifact_guard_rejects_symlinked_artifacts(tmp_path: Path) -> None:
    """产物符号链接必须被拒绝，避免外部目标变化绕过快照。"""

    guard = _load_script("artifact_guard.py")
    external = tmp_path / "external.md"
    external.write_text("before", encoding="utf-8")
    change_dir = tmp_path / "change"
    change_dir.mkdir()
    (change_dir / "proposal.md").symlink_to(external)

    with pytest.raises(ValueError, match="符号链接"):
        guard.build_snapshot(change_dir)


def test_artifact_guard_filters_changes_by_approved_paths(tmp_path: Path) -> None:
    """统一修订后应机械识别批准范围之外的仓库变化。"""

    guard = _load_script("artifact_guard.py")
    root = tmp_path / "repo"
    (root / "src").mkdir(parents=True)
    (root / "openspec" / "changes" / "example").mkdir(parents=True)
    source = root / "src" / "service.py"
    proposal = root / "openspec" / "changes" / "example" / "proposal.md"
    source.write_text("before", encoding="utf-8")
    proposal.write_text("before", encoding="utf-8")
    snapshot = guard.build_snapshot(root)

    source.write_text("after", encoding="utf-8")
    proposal.write_text("after", encoding="utf-8")
    changes = guard.compare_snapshot(root, snapshot)

    assert guard.find_disallowed_changes(
        changes,
        ["openspec/changes/example/proposal.md"],
    ) == {"added": [], "modified": ["src/service.py"], "removed": []}


def test_artifact_guard_rejects_unsafe_excludes_and_allows(tmp_path: Path) -> None:
    """调用方不得通过参数排除源码或批准业务代码修改。"""

    guard = _load_script("artifact_guard.py")

    with pytest.raises(ValueError, match="不允许排除"):
        guard.validate_excluded_prefixes(["src"])
    with pytest.raises(ValueError, match="只允许批准具体 OpenSpec 产物"):
        guard.validate_allowed_paths(["src/service.py"])

    assert guard.validate_allowed_paths(
        ["openspec/changes/add-example/design.md"]
    ) == ("openspec/changes/add-example/design.md",)


def test_artifact_guard_detects_completed_task_count_changes(tmp_path: Path) -> None:
    """方案修订不得顺带改变实现任务的完成状态。"""

    guard = _load_script("artifact_guard.py")
    before = tmp_path / "before.md"
    after = tmp_path / "after.md"
    before.write_text("- [ ] pending\n- [x] done\n", encoding="utf-8")
    after.write_text("- [x] pending\n- [x] done\n", encoding="utf-8")

    assert guard.checked_task_count(before) == 1
    assert guard.checked_task_count(after) == 2


def test_artifact_guard_detects_swapped_task_states(tmp_path: Path) -> None:
    """完成总数不变时也必须发现具体任务状态被交换。"""

    guard = _load_script("artifact_guard.py")
    before = tmp_path / "before.md"
    after = tmp_path / "after.md"
    before.write_text("- [x] task A\n- [ ] task B\n", encoding="utf-8")
    after.write_text("- [ ] task A\n- [x] task B\n", encoding="utf-8")

    assert guard.compare_task_states(before, after) == {
        "changed": ["task A", "task B"],
        "removed_completed": [],
        "added_completed": [],
    }


def _sample_round(verdict: str = "NOT_READY", round_number: int = 1) -> dict[str, object]:
    """构造覆盖渲染契约主要字段的最小轮次报告。"""

    report: dict[str, object] = {
        "schema_version": 2,
        "change": "root-change",
        "round": round_number,
        "generated_at": "2026-07-10T12:00:00+08:00",
        "verdict": verdict,
        "summary": "实现前审阅摘要",
        "brief": {
            "raw": "重点检查 <script>alert(1)</script>",
            "focus": ["security"],
            "exclusions": [],
        },
        "validation": [
            {"change": "root-change", "valid": False, "errors": ["strict error"]}
        ],
        "references": [
            {
                "source": "root-change",
                "target": "child-change",
                "relation": "required",
                "status": "missing",
                "reason": "实现前必须存在",
            }
        ],
        "coverage": [
            {"lens": "artifact-consistency", "status": "full", "notes": "完整检查"}
        ],
        "findings": [
            {
                "id": "F-001",
                "severity": "CRITICAL",
                "lens": "security",
                "title": "缺少安全门禁",
                "problem": "可能暴露数据",
                "recommendation": "增加发布门禁",
                "confidence": 100,
                "state": "open",
                "evidence": [
                    {"path": "design.md", "line": 12, "quote": "直接开放接口"}
                ],
            }
        ],
        "decisions": [],
        "revision": {"status": "not_proposed", "summary": "", "files": []},
        "next_actions": ["处理 F-001"],
    }
    if verdict == "READY_WITH_WARNINGS":
        report["validation"] = [{"change": "root-change", "valid": True, "errors": []}]
        report["references"] = []
        finding = dict(report["findings"][0])  # type: ignore[index]
        finding["severity"] = "WARNING"
        report["findings"] = [finding]
    elif verdict == "READY":
        report["validation"] = [{"change": "root-change", "valid": True, "errors": []}]
        report["references"] = []
        report["findings"] = []
        report["next_actions"] = ["等待用户确认结束"]
    return report


def test_report_renderer_creates_markdown_and_safe_html(tmp_path: Path) -> None:
    """轮次渲染应保持统计一致并转义所有 HTML 输入。"""

    renderer = _load_script("render_report.py")
    report_path = tmp_path / "round-01.json"
    report_path.write_text(
        json.dumps(_sample_round(), ensure_ascii=False),
        encoding="utf-8",
    )

    markdown_path, html_path = renderer.render_round(report_path)

    markdown = markdown_path.read_text(encoding="utf-8")
    html = html_path.read_text(encoding="utf-8")
    assert "缺少安全门禁" in markdown
    assert "CRITICAL: 1" in markdown
    assert "缺少安全门禁" in html
    assert "CRITICAL" in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "<script>alert(1)</script>" not in html


def test_report_renderer_preserves_finding_markdown_without_rendering_images(
    tmp_path: Path,
) -> None:
    """finding 正文应保留 Markdown 结构，同时禁止 HTML 和远程图片注入。"""

    renderer = _load_script("render_report.py")
    report = _sample_round()
    report["findings"][0]["problem"] = (  # type: ignore[index]
        "## 当前行为\n\n"
        "1. 先读取配置。\n"
        "2. 再访问数据。\n\n"
        "```python\nreturn value\n```\n\n"
        "![remote](https://example.com/x.png)"
    )
    report_path = tmp_path / "round-01.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")

    markdown_path, html_path = renderer.render_round(report_path)

    markdown = markdown_path.read_text(encoding="utf-8")
    rendered = html_path.read_text(encoding="utf-8")
    assert "## 当前行为" in markdown
    assert "<h2>当前行为</h2>" in rendered
    assert "<ol>" in rendered
    assert "<pre><code" in rendered
    assert "<img" not in rendered
    assert "<script" not in rendered


def test_report_renderer_rejects_schema_v1(tmp_path: Path) -> None:
    """旧版报告必须先迁移，渲染器不长期保留兼容分支。"""

    renderer = _load_script("render_report.py")
    report = _sample_round()
    report["schema_version"] = 1
    report_path = tmp_path / "round-01.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")

    with pytest.raises(ValueError, match="schema_version 必须为 2"):
        renderer.render_round(report_path)


def test_report_renderer_summarizes_multiple_rounds(tmp_path: Path) -> None:
    """会话汇总应展示各轮结论的变化而不引入额外状态服务。"""

    renderer = _load_script("render_report.py")
    for round_number, verdict in ((1, "NOT_READY"), (2, "READY_WITH_WARNINGS")):
        path = tmp_path / f"round-{round_number:02d}.json"
        path.write_text(
            json.dumps(_sample_round(verdict, round_number), ensure_ascii=False),
            encoding="utf-8",
        )

    summary_path = renderer.render_summary(tmp_path)

    summary = summary_path.read_text(encoding="utf-8")
    assert "第 1 轮" in summary
    assert "第 2 轮" in summary
    assert "NOT_READY" in summary
    assert "READY_WITH_WARNINGS" in summary


def test_report_renderer_rejects_contradictory_ready_verdict(tmp_path: Path) -> None:
    """存在阻塞数据时不得发布标记为 READY 的报告。"""

    renderer = _load_script("render_report.py")
    report = _sample_round("READY")
    report["validation"] = [
        {"change": "root-change", "valid": False, "errors": ["strict error"]}
    ]
    report["findings"] = _sample_round("NOT_READY")["findings"]
    report_path = tmp_path / "round-01.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")

    with pytest.raises(ValueError, match="结论.*不一致"):
        renderer.render_round(report_path)


def test_report_renderer_requires_loaded_child_validation_and_complete_coverage(
    tmp_path: Path,
) -> None:
    """READY 必须覆盖所有已加载必需引用，且不能留有未检查项。"""

    renderer = _load_script("render_report.py")
    report = _sample_round("READY")
    report["references"] = [
        {
            "source": "root-change",
            "target": "child-change",
            "relation": "required",
            "status": "loaded",
            "reason": "实现依赖",
        }
    ]
    report["unchecked"] = ["生产部署配置"]
    report_path = tmp_path / "round-01.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")

    with pytest.raises(ValueError, match="结论.*不一致"):
        renderer.render_round(report_path)


def test_report_renderer_escapes_markdown_control_syntax(tmp_path: Path) -> None:
    """Markdown 报告不得允许来源文本伪造结构或触发外部图片请求。"""

    renderer = _load_script("render_report.py")
    report = _sample_round()
    report["brief"] = {
        "raw": "![remote](https://example.com/x.png)\n# fake heading",
        "focus": [],
        "exclusions": [],
    }
    report["findings"][0]["title"] = "[fake](https://example.com)"  # type: ignore[index]
    report_path = tmp_path / "round-01.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")

    markdown_path, _ = renderer.render_round(report_path)
    markdown = markdown_path.read_text(encoding="utf-8")

    assert "![remote](https://example.com/x.png)" not in markdown
    assert "\n# fake heading" not in markdown
    assert "\\!\\[remote\\]\\(https://example\\.com/x\\.png\\)" in markdown


def test_report_renderer_includes_audit_fields(tmp_path: Path) -> None:
    """HTML 必须展示引用证据、用户决定和统一修订范围。"""

    renderer = _load_script("render_report.py")
    report = _sample_round()
    report["references"][0]["evidence"] = {  # type: ignore[index]
        "path": "design.md",
        "line": 20,
        "quote": "依赖 child-change",
    }
    report["decisions"] = [
        {"finding_id": "F-001", "decision": "adjust", "note": "统一安全门禁"}
    ]
    report["revision"] = {
        "status": "applied",
        "summary": "更新总纲和子 change",
        "files": [
            {"change": "root-change", "path": "design.md", "intent": "补充安全门禁"}
        ],
        "diff_summary": "1 file changed",
        "validation_passed": True,
    }
    report_path = tmp_path / "round-01.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")

    _, html_path = renderer.render_round(report_path)
    rendered = html_path.read_text(encoding="utf-8")

    assert "design.md:20" in rendered
    assert "统一安全门禁" in rendered
    assert "补充安全门禁" in rendered
    assert "1 file changed" in rendered


def test_report_renderer_rejects_invalid_audit_links(tmp_path: Path) -> None:
    """决定必须关联 finding，已应用修订必须携带 diff 和校验结果。"""

    renderer = _load_script("render_report.py")
    report = _sample_round()
    report["decisions"] = [
        {"finding_id": "F-GHOST", "decision": "accept", "note": "不存在"}
    ]
    report_path = tmp_path / "round-01.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="不存在的 finding"):
        renderer.render_round(report_path)

    report = _sample_round()
    report["revision"] = {
        "status": "applied",
        "summary": "已修改",
        "files": [
            {"change": "root-change", "path": "design.md", "intent": "补充约束"}
        ],
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="applied.*diff_summary.*validation_passed"):
        renderer.render_round(report_path)


def test_report_summary_rejects_mixed_changes(tmp_path: Path) -> None:
    """会话汇总不得把其他根 change 的轮次静默混入。"""

    renderer = _load_script("render_report.py")
    first = _sample_round("NOT_READY", 1)
    second = _sample_round("READY", 2)
    second["change"] = "other-change"
    second["validation"][0]["change"] = "other-change"
    for report in (first, second):
        path = tmp_path / f"round-{report['round']:02d}.json"
        path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")

    with pytest.raises(ValueError, match="同一根 change"):
        renderer.render_summary(tmp_path)


def test_report_summary_rejects_filename_round_mismatch(tmp_path: Path) -> None:
    """文件名轮次必须与 JSON 内部 round 一致。"""

    renderer = _load_script("render_report.py")
    first = _sample_round("NOT_READY", 1)
    second = _sample_round("READY", 2)
    (tmp_path / "round-01.json").write_text(
        json.dumps(first, ensure_ascii=False), encoding="utf-8"
    )
    (tmp_path / "round-99.json").write_text(
        json.dumps(second, ensure_ascii=False), encoding="utf-8"
    )

    with pytest.raises(ValueError, match="文件名.*内部轮次"):
        renderer.render_summary(tmp_path)
