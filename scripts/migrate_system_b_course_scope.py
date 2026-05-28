"""迁移 System B 数据到课程分类作用域的命令行脚本。

作用：
    为历史 artifacts 写入 `course_scope`，并把 `artifacts/system_b` 存储迁移到
    `profile_scope_id` 格式。

调用场景：
    开发者在项目根目录运行 `uv run python scripts/migrate_system_b_course_scope.py`。
"""

from __future__ import annotations

import argparse
from pathlib import Path

from study_content_opt.system_b.course_scope_migration import migrate_system_b_course_scope


def main() -> None:
    """解析命令行参数并执行迁移。"""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--artifacts-dir", type=Path, default=Path("artifacts"))
    parser.add_argument("--data-dir", type=Path, default=Path("artifacts/system_b"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    project_root = args.project_root.resolve()
    artifacts_dir = (
        args.artifacts_dir
        if args.artifacts_dir.is_absolute()
        else project_root / args.artifacts_dir
    )
    data_dir = args.data_dir if args.data_dir.is_absolute() else project_root / args.data_dir
    result = migrate_system_b_course_scope(
        project_root=project_root,
        artifacts_dir=artifacts_dir,
        data_dir=data_dir,
        dry_run=args.dry_run,
    )
    mode = "DRY-RUN" if args.dry_run else "UPDATED"
    for path in result.planned_writes:
        print(f"{mode}: {path}")


if __name__ == "__main__":
    main()
