# Course Materials Layout Generalization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让课程资料下载脚本可以整理 `64570` 这类与 `64598` 相同 zip 结构的资料包，而不是按课程号硬编码跳过。

**Architecture:** 保持现有 bash 脚本为唯一实现入口，通过识别 zip 顶层目录结构是否满足“多课次目录，每个目录包含 PDF 与 `subtitle_ragflow.md`”来决定是否自动整理。使用 `pytest + subprocess` 对脚本做黑盒回归测试，覆盖失败提示与整理结果。

**Tech Stack:** Bash、pytest、Python subprocess、zipfile

---

### Task 1: 为通用资料包整理补充失败测试

**Files:**
- Create: `tests/test_download_course_materials_script.py`
- Test: `tests/test_download_course_materials_script.py`

- [ ] **Step 1: 写出失败测试**

```python
def test_download_script_reorganizes_generic_material_zip(tmp_path: Path) -> None:
    ...
    assert result.returncode == 0
    assert "课程目录整理完成" in result.stdout
    assert (project_copy / "courses" / "64570" / "1" / "subtitle_ragflow.txt").exists()
```

- [ ] **Step 2: 运行测试确认当前实现失败**

Run: `pytest tests/test_download_course_materials_script.py::test_download_script_reorganizes_generic_material_zip -v`
Expected: FAIL，输出仍包含“当前自动解压整理仅兼容 64598”的提示，且缺少新生成的课次目录。

- [ ] **Step 3: 确认测试夹具只依赖本地临时 zip 与伪造 curl**

```python
stub_dir = tmp_path / "bin"
env["PATH"] = f"{stub_dir}:{env['PATH']}"
```

- [ ] **Step 4: 重新运行单测，确保失败原因稳定**

Run: `pytest tests/test_download_course_materials_script.py::test_download_script_reorganizes_generic_material_zip -v`
Expected: 仍为 FAIL，失败点集中在脚本未整理目录，而不是环境错误。

- [ ] **Step 5: 提交当前测试变更**

```bash
git add tests/test_download_course_materials_script.py
git commit -m "test: cover generic course materials layout"
```

### Task 2: 泛化 bash 整理逻辑

**Files:**
- Modify: `courses/download_course_materials.sh`
- Test: `tests/test_download_course_materials_script.py`

- [ ] **Step 1: 以最小改动修改函数命名、注释与结构探测逻辑**

```bash
ensure_course_layout_from_material_zip() {
  ...
  if [[ "${#source_dirs[@]}" -eq 0 ]]; then
    echo "未在 zip 中找到课程目录，无法整理: $zip_path" >&2
    exit 1
  fi
}
```

- [ ] **Step 2: 为每个顶层目录增加结构校验**

```bash
material_pdf_count="$(find "$source_dir" -mindepth 1 -maxdepth 1 -type f -name '*.pdf' | wc -l)"
if [[ "$material_pdf_count" -lt 1 || ! -f "$source_dir/subtitle_ragflow.md" ]]; then
  echo "当前自动解压整理仅兼容标准课程资料包结构，已跳过目录整理。"
  return 0
fi
```

- [ ] **Step 3: 保留现有整理行为并更新入口调用**

```bash
ensure_course_layout_from_material_zip "$COURSE_ID" "$OUTPUT"
```

- [ ] **Step 4: 运行单测确认转绿**

Run: `pytest tests/test_download_course_materials_script.py::test_download_script_reorganizes_generic_material_zip -v`
Expected: PASS，且脚本输出“课程目录整理完成”。

- [ ] **Step 5: 提交脚本修复**

```bash
git add courses/download_course_materials.sh tests/test_download_course_materials_script.py
git commit -m "fix: support generic course materials layout"
```

### Task 3: 回归验证

**Files:**
- Test: `tests/test_download_course_materials_script.py`

- [ ] **Step 1: 运行完整相关测试**

Run: `pytest tests/test_download_course_materials_script.py tests/test_dev_launcher.py -v`
Expected: PASS，0 failures。

- [ ] **Step 2: 检查脚本帮助信息仍可用**

Run: `bash courses/download_course_materials.sh --help`
Expected: exit 0，并输出用法说明。

- [ ] **Step 3: 记录验证结论后再汇报完成**

```text
仅在拿到最新测试输出后，才说明“修复已验证”。
```
