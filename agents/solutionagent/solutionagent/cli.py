"""Rich-based terminal UI for the Solutions Architect agent."""

from __future__ import annotations

import json
import sys

import anthropic
from dotenv import load_dotenv
from rich.console import Console
from rich.live import Live
from rich.markdown import Markdown
from rich.panel import Panel
from rich.rule import Rule
from rich.text import Text

from solutionagent.agent import SolutionAgent
from solutionagent.config import AgentConfig
from solutionagent.utils.file_io import list_output_files


class DisplayManager:
    """Handles all terminal output using Rich."""

    def __init__(self, console: Console | None = None) -> None:
        self.console = console or Console()
        self._live: Live | None = None

    # -- Banner & help --------------------------------------------------------

    def show_banner(self, config: AgentConfig) -> None:
        self.console.print()
        self.console.print(
            Panel(
                "[bold]Databricks Solutions Architect Agent[/bold]\n\n"
                "Senior SA with expertise in Lakehouse Platform, Unity Catalog, "
                "DLT, Workflows, ML/GenAI, and production architecture design.\n\n"
                f"[dim]Model: {config.model}  |  Output: {config.output_dir}/[/dim]\n"
                "[dim]Type your question or describe a use case. /help for commands.[/dim]",
                title="[bold blue]Solution Agent[/bold blue]",
                border_style="blue",
                padding=(1, 2),
            )
        )

    def show_help(self) -> None:
        self.console.print(
            Panel(
                "[bold]Commands:[/bold]\n"
                "  /help     Show this help message\n"
                "  /clear    Clear conversation history\n"
                "  /output   List generated files\n"
                "  /model    Show current model\n"
                "  /quit     Exit the agent",
                title="Help",
                border_style="dim",
            )
        )

    # -- Streaming display ----------------------------------------------------

    def start_streaming(self) -> None:
        self._live = Live(
            Text("Thinking...", style="dim italic"),
            console=self.console,
            refresh_per_second=8,
            vertical_overflow="visible",
        )
        self._live.start()

    def update_streaming_text(self, text: str) -> None:
        if self._live is not None:
            self._live.update(Markdown(text))

    def finish_streaming(self) -> None:
        if self._live is not None:
            self._live.stop()
            self._live = None

    # -- Tool display ---------------------------------------------------------

    def show_tool_call(self, tool_name: str, tool_input: dict) -> None:
        # Compact display of inputs (truncate large values)
        compact = {}
        for k, v in tool_input.items():
            if isinstance(v, str) and len(v) > 120:
                compact[k] = v[:120] + "..."
            elif isinstance(v, list):
                compact[k] = f"[{len(v)} items]"
            else:
                compact[k] = v

        self.console.print(
            Panel(
                f"[bold yellow]{tool_name}[/bold yellow]\n"
                f"[dim]{json.dumps(compact, indent=2)}[/dim]",
                title="[yellow]Tool Call[/yellow]",
                border_style="yellow",
                padding=(0, 1),
            )
        )

    def show_tool_result(self, tool_name: str, result: str) -> None:
        self.console.print(
            Panel(
                f"[green]{result}[/green]",
                title=f"[green]Result: {tool_name}[/green]",
                border_style="green",
                padding=(0, 1),
            )
        )

    # -- Output listing -------------------------------------------------------

    def show_output_files(self, config: AgentConfig) -> None:
        files = list_output_files(config.output_dir)
        if not files:
            self.console.print("[dim]No generated files yet.[/dim]")
            return
        self.console.print("[bold]Generated files:[/bold]")
        for f in files[:20]:
            size = f.stat().st_size
            self.console.print(f"  {f.relative_to(config.output_dir)}  [dim]({size} bytes)[/dim]")


def main() -> None:
    load_dotenv()

    config = AgentConfig()
    console = Console()
    display = DisplayManager(console)

    # Validate API key
    if not anthropic.Anthropic().api_key:
        console.print(
            "[red]Error: ANTHROPIC_API_KEY not set. "
            "Copy .env.example to .env and add your key.[/red]"
        )
        sys.exit(1)

    agent = SolutionAgent(config, display)
    display.show_banner(config)

    while True:
        try:
            console.print()
            user_input = console.input("[bold cyan]You>[/bold cyan] ").strip()

            if not user_input:
                continue

            # Handle commands
            cmd = user_input.lower()
            if cmd in ("/quit", "/exit", "/q"):
                console.print("[dim]Goodbye![/dim]")
                break
            if cmd == "/clear":
                agent.conversation.clear()
                console.print("[dim]Conversation cleared.[/dim]")
                continue
            if cmd == "/help":
                display.show_help()
                continue
            if cmd == "/output":
                display.show_output_files(config)
                continue
            if cmd == "/model":
                console.print(f"[dim]Model: {config.model}[/dim]")
                continue

            console.print(Rule("[bold]Assistant[/bold]", style="blue"))
            agent.process_message(user_input)

        except KeyboardInterrupt:
            console.print("\n[dim]Use /quit to exit.[/dim]")
        except anthropic.AuthenticationError:
            console.print(
                "[red]Authentication failed. Check your ANTHROPIC_API_KEY.[/red]"
            )
            break
        except anthropic.RateLimitError:
            console.print("[red]Rate limited. Please wait and try again.[/red]")
        except anthropic.APIError as e:
            console.print(f"[red]API Error: {e}[/red]")
