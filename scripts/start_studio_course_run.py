"""LangGraph Studio 课程运行脚本。

作用：
    提供 `uv run python scripts/start_studio_course_run.py` 入口，
    把课程 ID 和课次编号提交到 LangGraph 本地 Agent Server。

调用场景：
    项目根 `run_course_in_studio.sh` 收集参数后调用该脚本。
"""

from __future__ import annotations

from study_content_opt.studio_course_run import app

if __name__ == "__main__":
    app()
