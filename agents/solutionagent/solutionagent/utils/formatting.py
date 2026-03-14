"""Databricks notebook format helpers."""

NOTEBOOK_HEADER = "# Databricks notebook source"
CELL_SEPARATOR = "\n\n# COMMAND ----------\n\n"
MAGIC_PREFIX = "# MAGIC "


def format_notebook_cell(
    cell_type: str, content: str, primary_language: str = "python"
) -> str:
    """Format a single cell for Databricks source format."""
    if cell_type == "markdown":
        lines = content.split("\n")
        magic_lines = [f"{MAGIC_PREFIX}%md"]
        for line in lines:
            magic_lines.append(f"{MAGIC_PREFIX}{line}")
        return "\n".join(magic_lines)

    if cell_type in (primary_language, "code"):
        return content

    # Cross-language magic cell (e.g., %sql in a Python notebook)
    lines = content.split("\n")
    magic_lines = [f"{MAGIC_PREFIX}%{cell_type}"]
    for line in lines:
        magic_lines.append(f"{MAGIC_PREFIX}{line}")
    return "\n".join(magic_lines)


def assemble_notebook(cells: list[str]) -> str:
    """Assemble formatted cells into a complete Databricks notebook."""
    return NOTEBOOK_HEADER + "\n\n" + CELL_SEPARATOR.join(cells)
