"""Generate Databricks notebooks in source format."""

from pathlib import Path

from solutionagent.config import AgentConfig
from solutionagent.tools.registry import register_tool
from solutionagent.utils.file_io import ensure_output_dir, safe_write
from solutionagent.utils.formatting import assemble_notebook, format_notebook_cell

TOOL_DEFINITION = {
    "name": "generate_notebook",
    "description": (
        "Generate a Databricks notebook file (.py or .sql) with proper cell structure. "
        "Creates runnable notebooks following Databricks source format with "
        "# COMMAND ---------- cell separators. Use for data engineering, ML, analytics, "
        "or setup tasks."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "filename": {
                "type": "string",
                "description": "Notebook filename ending with .py or .sql (e.g., 'bronze_ingestion.py')",
            },
            "title": {
                "type": "string",
                "description": "Human-readable title shown in the header cell",
            },
            "description": {
                "type": "string",
                "description": "Brief description of what the notebook does",
            },
            "cells": {
                "type": "array",
                "description": "Ordered list of notebook cells",
                "items": {
                    "type": "object",
                    "properties": {
                        "cell_type": {
                            "type": "string",
                            "enum": ["code", "markdown", "sql", "python", "scala", "r"],
                            "description": "Cell type. 'code' uses the notebook's default language.",
                        },
                        "content": {
                            "type": "string",
                            "description": "The cell content (code or markdown text)",
                        },
                    },
                    "required": ["cell_type", "content"],
                },
            },
            "language": {
                "type": "string",
                "enum": ["python", "sql"],
                "description": "Primary notebook language. Defaults to 'python'.",
            },
        },
        "required": ["filename", "title", "cells"],
    },
}


def handle_generate_notebook(
    filename: str,
    title: str,
    cells: list[dict],
    description: str = "",
    language: str = "python",
) -> str:
    output_dir = ensure_output_dir(AgentConfig().output_dir)

    # Build header cell
    header_md = f"# {title}"
    if description:
        header_md += f"\n\n{description}"
    formatted_cells = [format_notebook_cell("markdown", header_md, language)]

    # Build content cells
    for cell in cells:
        formatted_cells.append(
            format_notebook_cell(cell["cell_type"], cell["content"], language)
        )

    notebook_content = assemble_notebook(formatted_cells)
    file_path = safe_write(output_dir, filename, notebook_content)
    return f"Notebook saved to {file_path} ({len(cells)} cells, language={language})"


register_tool(TOOL_DEFINITION, handle_generate_notebook)
