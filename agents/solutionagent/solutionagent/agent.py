"""Core agent: Claude API calls with streaming and tool-use loop."""

from __future__ import annotations

import anthropic

from solutionagent.config import AgentConfig
from solutionagent.conversation import ConversationHistory
from solutionagent.system_prompt import SYSTEM_PROMPT
from solutionagent.tools import execute_tool, get_tool_definitions

# Type alias for the display callback interface
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from solutionagent.cli import DisplayManager


class SolutionAgent:
    def __init__(self, config: AgentConfig, display: DisplayManager) -> None:
        self.client = anthropic.Anthropic()
        self.config = config
        self.display = display
        self.conversation = ConversationHistory(
            max_messages=config.max_conversation_turns * 2
        )

    def process_message(self, user_message: str) -> None:
        """Process a user message through the full agentic tool-use loop."""
        self.conversation.add_user_message(user_message)

        max_iterations = 25  # Safety limit for tool-use loops
        for _ in range(max_iterations):
            response = self._call_claude()

            # Extract tool-use blocks
            tool_use_blocks = [
                block for block in response.content if block.type == "tool_use"
            ]

            if not tool_use_blocks:
                # No tools requested — final response. We're done.
                break

            # Add assistant response (with tool_use blocks) to history
            self.conversation.add_assistant_message(response.content)

            # Execute each tool
            tool_results = []
            for tool_block in tool_use_blocks:
                self.display.show_tool_call(tool_block.name, tool_block.input)
                result = execute_tool(tool_block.name, tool_block.input)
                self.display.show_tool_result(tool_block.name, result)
                tool_results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": tool_block.id,
                        "content": result,
                    }
                )

            # Add tool results and loop for next Claude response
            self.conversation.add_tool_results(tool_results)

    def _call_claude(self) -> anthropic.types.Message:
        """Make a streaming API call to Claude and display output live."""
        self.display.start_streaming()
        text_buffer = ""

        try:
            with self.client.messages.stream(
                model=self.config.model,
                max_tokens=self.config.max_tokens,
                system=SYSTEM_PROMPT,
                tools=get_tool_definitions(),
                messages=self.conversation.get_messages(),
                temperature=self.config.temperature,
            ) as stream:
                for text in stream.text_stream:
                    text_buffer += text
                    self.display.update_streaming_text(text_buffer)

                final_message = stream.get_final_message()
        finally:
            self.display.finish_streaming()

        # Store the assistant message in conversation history
        self.conversation.add_assistant_message(final_message.content)

        return final_message
