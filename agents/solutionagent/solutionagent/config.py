"""Agent configuration."""

import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class AgentConfig:
    model: str = field(
        default_factory=lambda: os.environ.get(
            "SOLUTIONAGENT_MODEL", "claude-sonnet-4-20250514"
        )
    )
    max_tokens: int = 16384
    temperature: float = 0.3
    output_dir: Path = field(default_factory=lambda: Path("./output"))
    max_conversation_turns: int = 100
