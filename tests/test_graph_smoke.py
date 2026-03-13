from pathlib import Path

from study_content_opt.config import AppSettings
from study_content_opt.system_a.builder import build_graph


def test_graph_smoke(tmp_path: Path) -> None:
    graph = build_graph(AppSettings(output_dir=tmp_path, llm_model=None))
    result = graph.invoke(
        {
            "transcript_path": (
                "taska_test_input/selected_subtitles_ragflow_2025-12-08T14-13-16.txt"
            ),
            "slide_path": "taska_test_input/ppt_51050_267750-1.pdf",
            "output_dir": str(tmp_path),
        }
    )

    assert result["structured_lecture"].sections
    assert (tmp_path / "structured_lecture.json").exists()
    assert (tmp_path / "structured_lecture.md").exists()
