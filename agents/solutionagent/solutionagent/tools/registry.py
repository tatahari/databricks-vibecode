"""Central tool registry mapping tool names to definitions and handlers."""

from typing import Any, Callable

_TOOL_DEFINITIONS: list[dict] = []
_TOOL_HANDLERS: dict[str, Callable[..., str]] = {}


def register_tool(definition: dict, handler: Callable[..., str]) -> None:
    _TOOL_DEFINITIONS.append(definition)
    _TOOL_HANDLERS[definition["name"]] = handler


def get_tool_definitions() -> list[dict]:
    return list(_TOOL_DEFINITIONS)


def execute_tool(tool_name: str, tool_input: dict[str, Any]) -> str:
    handler = _TOOL_HANDLERS.get(tool_name)
    if handler is None:
        return f"Error: unknown tool '{tool_name}'"
    try:
        return handler(**tool_input)
    except Exception as e:
        return f"Error executing {tool_name}: {e}"
