"""Tool registry — imports all tools to trigger registration."""

from solutionagent.tools.registry import get_tool_definitions, execute_tool  # noqa: F401

# Import each tool module so its register_tool() call runs at import time.
from solutionagent.tools import generate_notebook as _nb  # noqa: F401
from solutionagent.tools import generate_mermaid as _md  # noqa: F401
from solutionagent.tools import generate_workflow as _wf  # noqa: F401
from solutionagent.tools import save_artifact as _sa  # noqa: F401
