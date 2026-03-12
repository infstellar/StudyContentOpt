from pathlib import Path

from study_content_opt.io.transcript import parse_subtitles


def test_parse_subtitles_from_sample() -> None:
    sample_path = Path("taska_test_input/selected_subtitles_ragflow_2025-12-08T14-13-16.txt")
    subtitles = parse_subtitles(sample_path)

    assert subtitles
    assert subtitles[0].subtitle_id == "sub_0001"
    assert subtitles[0].start_ts < subtitles[-1].end_ts

