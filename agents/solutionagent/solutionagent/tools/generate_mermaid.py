"""Generate Mermaid architecture and data-flow diagrams."""

from solutionagent.config import AgentConfig
from solutionagent.tools.registry import register_tool
from solutionagent.utils.file_io import ensure_output_dir, safe_write

TOOL_DEFINITION = {
    "name": "generate_mermaid_diagram",
    "description": (
        "Generate a Mermaid diagram for architecture visualization, data flows, "
        "sequence diagrams, or ER diagrams. Saved as a Markdown file."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "filename": {
                "type": "string",
                "description": "Output filename (e.g., 'architecture_overview.md')",
            },
            "title": {
                "type": "string",
                "description": "Diagram title",
            },
            "diagram_type": {
                "type": "string",
                "enum": [
                    "graph",
                    "flowchart",
                    "sequenceDiagram",
                    "classDiagram",
                    "erDiagram",
                    "gantt",
                    "stateDiagram",
                    "C4Context",
                ],
                "description": "Type of Mermaid diagram",
            },
            "mermaid_code": {
                "type": "string",
                "description": "Complete Mermaid diagram code (without the ```mermaid wrapper)",
            },
            "description": {
                "type": "string",
                "description": "Brief description of what the diagram shows",
            },
        },
        "required": ["filename", "title", "diagram_type", "mermaid_code"],
    },
}


def handle_generate_mermaid(
    filename: str,
    title: str,
    diagram_type: str,
    mermaid_code: str,
    description: str = "",
) -> str:
    output_dir = ensure_output_dir(AgentConfig().output_dir)

    content_parts = [f"# {title}"]
    if description:
        content_parts.append(f"\n{description}\n")
    content_parts.append(f"\n```mermaid\n{mermaid_code}\n```\n")

    file_path = safe_write(output_dir, filename, "\n".join(content_parts))
    return f"Mermaid diagram ({diagram_type}) saved to {file_path}"


register_tool(TOOL_DEFINITION, handle_generate_mermaid)
