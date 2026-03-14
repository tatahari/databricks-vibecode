"""Save generic artifacts (Terraform, YAML, shell scripts, etc.)."""

from solutionagent.config import AgentConfig
from solutionagent.tools.registry import register_tool
from solutionagent.utils.file_io import ensure_output_dir, safe_write

TOOL_DEFINITION = {
    "name": "save_artifact",
    "description": (
        "Save any structured output to a file. Use for Terraform configurations, "
        "YAML files, shell scripts, DAB configs, documentation, or anything that "
        "doesn't fit the other specialized generators."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "filename": {
                "type": "string",
                "description": "Output filename (e.g., 'main.tf', 'cluster_policy.json', 'setup.sh')",
            },
            "content": {
                "type": "string",
                "description": "Complete file content to save",
            },
            "artifact_type": {
                "type": "string",
                "enum": [
                    "terraform",
                    "yaml",
                    "json",
                    "shell",
                    "markdown",
                    "python",
                    "sql",
                    "other",
                ],
                "description": "Type of artifact for display formatting",
            },
            "description": {
                "type": "string",
                "description": "Brief description of the artifact's purpose",
            },
        },
        "required": ["filename", "content", "artifact_type"],
    },
}


def handle_save_artifact(
    filename: str,
    content: str,
    artifact_type: str,
    description: str = "",
) -> str:
    output_dir = ensure_output_dir(AgentConfig().output_dir)
    file_path = safe_write(output_dir, filename, content)
    size = len(content.encode("utf-8"))
    desc = f" — {description}" if description else ""
    return f"Artifact ({artifact_type}) saved to {file_path} ({size} bytes){desc}"


register_tool(TOOL_DEFINITION, handle_save_artifact)
