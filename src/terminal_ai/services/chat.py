"""Interactive conversational REPL for Terminal AI (tai chat)."""

import subprocess
from typing import Any

import click
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt

from terminal_ai.config import get_settings
from terminal_ai.services.safety import RISK_COLORS, RISK_ICONS, RiskLevel, SafetyClassifier

console = Console()
_safety = SafetyClassifier()

_HELP_TEXT = """\
[bold]Chat Mode Commands:[/bold]

  [cyan]exit / quit[/cyan]   Exit chat mode
  [cyan]clear[/cyan]         Clear conversation context and screen
  [cyan]!![/cyan]            Re-execute last generated command
  [cyan]history[/cyan]       Show commands from this session
  [cyan]help[/cyan]          Show this help

Type any natural language instruction to generate a shell command.\
"""


class ChatSession:
    """Maintains multi-turn conversation state for a chat session."""

    def __init__(
        self,
        provider_name: str | None = None,
        verbose: bool = False,
    ) -> None:
        settings = get_settings()
        self.provider_name = provider_name or settings.app.default_provider
        self.verbose = verbose
        # Rolling list of {instruction, command} pairs for conversation context
        self.turns: list[dict[str, str]] = []

    def add_turn(self, instruction: str, command: str) -> None:
        self.turns.append({"instruction": instruction, "command": command})
        # Keep only the last 20 turns to avoid bloating context
        if len(self.turns) > 20:
            self.turns = self.turns[-20:]

    def extra_context(self) -> dict[str, Any]:
        """Return recent conversation turns to include in generation context."""
        if not self.turns:
            return {}
        return {"recent_exchanges": self.turns[-3:]}

    def generate(self, instruction: str):
        """Generate a command, injecting conversation context."""
        # Import here to avoid circular imports
        from terminal_ai.services.command_generator import CommandGeneratorService

        service = CommandGeneratorService(
            provider_name=self.provider_name,
            verbose=self.verbose,
        )
        return service.generate(instruction, extra_context=self.extra_context())


def run_chat_loop(
    provider_name: str | None = None,
    verbose: bool = False,
    execute: bool = False,
    explain: bool = False,
) -> None:
    """Run the interactive chat REPL."""
    settings = get_settings()
    session = ChatSession(provider_name=provider_name, verbose=verbose)

    console.print(
        Panel(
            "[bold cyan]Terminal AI — Chat Mode[/bold cyan]\n"
            "[dim]Type natural language instructions to generate commands.\n"
            "Type [bold]help[/bold] for built-in commands, [bold]exit[/bold] to quit.[/dim]",
            border_style="cyan",
        )
    )
    console.print()

    while True:
        try:
            raw = Prompt.ask("[bold cyan]>[/bold cyan]")
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]Goodbye![/dim]")
            break

        instruction = raw.strip()
        if not instruction:
            continue

        # ── Built-in commands ──────────────────────────────────────────────────
        if instruction.lower() in ("exit", "quit", "q"):
            console.print("[dim]Goodbye![/dim]")
            break

        if instruction.lower() == "help":
            console.print(_HELP_TEXT)
            continue

        if instruction.lower() == "clear":
            session.turns.clear()
            console.clear()
            console.print("[dim]Conversation cleared.[/dim]\n")
            continue

        if instruction.lower() == "history":
            if not session.turns:
                console.print("[dim]No commands yet in this session.[/dim]\n")
            else:
                for i, turn in enumerate(session.turns[-10:], 1):
                    console.print(f"  [cyan]{i}.[/cyan] {turn['instruction']}")
                    console.print(f"     → [green]{turn['command']}[/green]")
                console.print()
            continue

        if instruction == "!!":
            if not session.turns:
                console.print("[yellow]No previous command in this session.[/yellow]\n")
                continue
            last = session.turns[-1]
            console.print(f"[dim]Re-running:[/dim] [green]{last['command']}[/green]")
            _execute_command(last["command"], settings)
            continue

        # ── Generate command ───────────────────────────────────────────────────
        with console.status("[dim]Thinking...[/dim]"):
            result = session.generate(instruction)

        if not result.success:
            console.print(f"[red]Error:[/red] {result.error}\n")
            continue

        command = result.command
        session.add_turn(instruction, command)

        # Safety classification
        level, reasons = _safety.classify(command)
        _print_command_with_safety(command, level, reasons)

        if result.explanation:
            console.print(f"[dim italic]{result.explanation}[/dim italic]")
            console.print()

        # Decide whether to execute
        should_exec = execute
        if not should_exec:
            should_exec = click.confirm("Execute?", default=False)

        if should_exec:
            _execute_command(command, settings)


def _print_command_with_safety(command: str, level: RiskLevel, reasons: list[str]) -> None:
    color = RISK_COLORS[level]
    icon = RISK_ICONS[level]
    console.print(
        f"\n[{color}]{icon} [bold]Command:[/bold][/{color}] [green]{command}[/green]"
    )
    if reasons and level not in (RiskLevel.SAFE, RiskLevel.LOW):
        console.print(
            f"  [dim]Risk: [{color}]{level.value.upper()}[/{color}] — {', '.join(reasons)}[/dim]"
        )
    console.print()


def _execute_command(command: str, settings) -> None:
    console.print("[dim]Executing...[/dim]")
    try:
        result = subprocess.run(
            command,
            shell=True,
            text=True,
            capture_output=False,
            executable=settings.app.shell,
        )
        if result.returncode != 0:
            console.print(f"[yellow]Exited with code {result.returncode}[/yellow]")
    except Exception as exc:
        console.print(f"[red]Error:[/red] {exc}")
    console.print()
