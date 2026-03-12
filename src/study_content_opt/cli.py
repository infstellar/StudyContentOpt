from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from study_content_opt.config import AppSettings
from study_content_opt.graph.builder import build_graph
from study_content_opt.logging import setup_logging

app = typer.Typer(add_completion=False)
console = Console()


@app.callback()
def main() -> None:
    """Study Content Opt command group."""


@app.command()
def run(
    transcript: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    slides: Annotated[Path | None, typer.Option(exists=True, dir_okay=False)] = None,
    output_dir: Annotated[Path | None, typer.Option(file_okay=False)] = None,
) -> None:
    settings = AppSettings()
    chosen_output_dir = output_dir or settings.output_dir
    logger = setup_logging(settings, chosen_output_dir)
    logger.info(
        "Starting pipeline",
        transcript=str(transcript),
        slides=str(slides) if slides else None,
        output_dir=str(chosen_output_dir),
    )
    graph = build_graph(settings)
    state = graph.invoke(
        {
            "transcript_path": str(transcript),
            "slide_path": str(slides) if slides else None,
            "output_dir": str(chosen_output_dir),
        }
    )
    logger.info(
        "Pipeline completed",
        artifacts=len(state.get("artifact_paths", [])),
        validation_issues=len(state.get("validation_issues", [])),
    )
    console.print(f"Artifacts written to: {chosen_output_dir}")
    for artifact_path in state.get("artifact_paths", []):
        console.print(f"- {artifact_path}")
    if state.get("validation_issues"):
        console.print("Validation issues:")
        for issue in state["validation_issues"]:
            console.print(f"- {issue}")


if __name__ == "__main__":
    app()
