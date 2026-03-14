"""Conversation history management for multi-turn Claude API interactions."""


class ConversationHistory:
    def __init__(self, max_messages: int = 200):
        self._messages: list[dict] = []
        self._max_messages = max_messages

    def add_user_message(self, content: str) -> None:
        self._messages.append({"role": "user", "content": content})

    def add_assistant_message(self, content_blocks: list) -> None:
        """Serialize API response content blocks into storable dicts."""
        serialized = []
        for block in content_blocks:
            if hasattr(block, "type"):
                if block.type == "text":
                    serialized.append({"type": "text", "text": block.text})
                elif block.type == "tool_use":
                    serialized.append(
                        {
                            "type": "tool_use",
                            "id": block.id,
                            "name": block.name,
                            "input": block.input,
                        }
                    )
            elif isinstance(block, dict):
                serialized.append(block)
        if serialized:
            self._messages.append({"role": "assistant", "content": serialized})

    def add_tool_results(self, tool_results: list[dict]) -> None:
        """Add tool results as a user message (per Claude API requirements)."""
        self._messages.append({"role": "user", "content": tool_results})

    def get_messages(self) -> list[dict]:
        self._truncate_if_needed()
        return list(self._messages)

    def clear(self) -> None:
        self._messages.clear()

    def _truncate_if_needed(self) -> None:
        if len(self._messages) > self._max_messages:
            # Keep first 2 messages + last N for context continuity
            keep = self._max_messages - 2
            self._messages = self._messages[:2] + self._messages[-keep:]
