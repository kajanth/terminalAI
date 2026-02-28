"""CLI argument handling for Terminal AI."""

import subprocess
from typing import Callable

import click
from rich.console import Console

from terminal_ai.config import get_settings

console = Console()


class TerminalAICLI(click.Group):
    """Custom CLI group with plugin support."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._plugins: list[Callable] = []

    def register_plugin_commands(self, plugin_commands: list[click.Command]) -> None:
        """Register commands from plugins."""
        for cmd in plugin_commands:
            self.add_command(cmd)

    def invoke(self, ctx: click.Context):
        # If the first remaining arg isn't a known subcommand, skip subcommand
        # dispatch entirely and invoke only the group callback (which reads
        # ctx.args as the natural-language instruction).  Without this, Click
        # raises "No such command 'find all log files…'" for any instruction
        # whose first word doesn't match a registered subcommand name.
        remaining = ctx.protected_args + ctx.args
        if remaining:
            first = remaining[0]
            if self.get_command(ctx, first) is None:
                return click.Command.invoke(self, ctx)
        return super().invoke(ctx)


def create_cli() -> click.Group:
    """Create and configure the CLI application."""

    @click.group(
        cls=TerminalAICLI,
        invoke_without_command=True,
        # allow_extra_args lets remaining positional words (the instruction)
        # pass through without being parsed as options or subcommands.
        context_settings=dict(allow_extra_args=True, ignore_unknown_options=True),
    )
    @click.option("--execute", "-e", is_flag=True, default=False, help="Execute the generated command")
    @click.option("--yes", "-y", is_flag=True, default=False, help="Skip confirmation when executing")
    @click.option(
        "--provider", "-p",
        type=click.Choice(["bedrock", "openai", "auto"]),
        default=None,
        help="AI provider to use (auto = first available)",
    )
    @click.option("--verbose", "-v", is_flag=True, default=False, help="Enable verbose output")
    @click.option("--dry-run", is_flag=True, default=False, help="Show command but don't execute")
    @click.option("--explain", "-x", is_flag=True, default=False, help="Show plain-English explanation of the command")
    @click.option("--stream", "-s", is_flag=True, default=False, help="Stream output tokens as they are generated")
    @click.option(
        "--output", "-o",
        type=click.Choice(["pretty", "shell"]),
        default="pretty",
        help="Output mode: 'pretty' (default) or 'shell' (raw command only, for eval/piping)",
    )
    @click.option("--chat", is_flag=True, default=False, help="Enter interactive chat/REPL mode")
    @click.version_option(package_name="terminal-ai")
    @click.pass_context
    def cli(
        ctx: click.Context,
        execute: bool,
        yes: bool,
        provider: str | None,
        verbose: bool,
        dry_run: bool,
        explain: bool,
        stream: bool,
        output: str,
        chat: bool,
    ) -> None:
        """
        Convert natural language instructions to CLI commands.

        \b
        Examples:
          tai "list all files sorted by size"
          tai -e "show disk usage"
          tai -e -y "git status"
          tai --explain "find files larger than 100MB"
          tai --stream "count lines in all python files"
          tai --output shell "list directories" | xargs ...
          tai --chat
          tai !!
        """
        ctx.ensure_object(dict)
        settings = get_settings()

        ctx.obj["execute"] = execute
        ctx.obj["yes"] = yes
        ctx.obj["provider"] = provider or settings.app.default_provider
        ctx.obj["verbose"] = verbose or settings.app.verbose
        ctx.obj["dry_run"] = dry_run
        ctx.obj["explain"] = explain
        ctx.obj["stream"] = stream or settings.app.stream
        ctx.obj["output"] = output
        ctx.obj["settings"] = settings

        if ctx.invoked_subcommand is not None:
            return

        # ── Chat mode ──────────────────────────────────────────────────────────
        if chat:
            from terminal_ai.services.chat import run_chat_loop
            run_chat_loop(
                provider_name=ctx.obj["provider"],
                verbose=ctx.obj["verbose"],
                execute=execute,
                explain=explain,
            )
            return

        # Collect any remaining positional words as the instruction.
        # Click puts the potential subcommand token in ctx.protected_args
        # and anything after it in ctx.args, so we need both.
        instruction: str | None = " ".join(ctx.protected_args + ctx.args).strip() or None

        # ── No instruction ────────────────────────────────────────────────────
        if not instruction:
            click.echo(ctx.get_help())
            return

        # ── `!!` shortcut: re-show last command ───────────────────────────────
        if instruction == "!!":
            from terminal_ai.services.history import HistoryService
            entries = HistoryService().get_recent(1)
            if not entries:
                console.print("[yellow]No previous command in history.[/yellow]")
                ctx.exit(1)
                return
            last = entries[0]
            console.print(f"[dim]Repeating:[/dim] [cyan]{last.instruction}[/cyan]")
            _display_result(last.command, ctx.obj)
            return

        # ── Normal generation ─────────────────────────────────────────────────
        from terminal_ai.services.command_generator import CommandGeneratorService

        service = CommandGeneratorService(
            provider_name=ctx.obj["provider"],
            verbose=ctx.obj["verbose"],
        )

        if ctx.obj["stream"]:
            # Stream mode: print tokens inline
            if ctx.obj["output"] == "shell":
                # Raw stream — useful for eval
                result = service.generate(
                    instruction,
                    explain=explain,
                    on_stream_token=lambda t: print(t, end="", flush=True),
                )
                print()  # final newline
            else:
                console.print("[dim]Streaming:[/dim] ", end="", highlight=False)
                result = service.generate(
                    instruction,
                    explain=explain,
                    on_stream_token=lambda t: console.print(t, end="", highlight=False),
                )
                console.print()
        else:
            with console.status("[dim]Thinking...[/dim]"):
                result = service.generate(instruction, explain=explain)

        if result.success:
            _display_result(result.command, ctx.obj, explanation=result.explanation)
        else:
            console.print(f"[red]Error:[/red] {result.error}")
            ctx.exit(1)

    # ── Subcommands ───────────────────────────────────────────────────────────

    @cli.command()
    @click.pass_context
    def config(ctx: click.Context) -> None:
        """Show current configuration."""
        settings = ctx.obj.get("settings") or get_settings()

        console.print("\n[bold]Current Configuration:[/bold]\n")
        console.print(f"  [cyan]Default provider:[/cyan] {settings.app.default_provider}")
        console.print(f"  [cyan]Provider priority:[/cyan] {settings.app.provider_priority}")
        console.print(f"  [cyan]Auto-detect shell:[/cyan] {settings.app.auto_detect_shell}")
        console.print(f"  [cyan]Safe mode:[/cyan] {settings.app.safe_mode}")
        console.print(f"  [cyan]Streaming:[/cyan] {settings.app.stream}")
        console.print()
        console.print("[bold]Bedrock:[/bold]")
        console.print(f"  [cyan]AWS Region:[/cyan] {settings.aws.region}")
        console.print(f"  [cyan]Model ID:[/cyan] {settings.bedrock.model_id}")
        console.print()
        console.print("[bold]OpenAI-compatible:[/bold]")
        console.print(f"  [cyan]Base URL:[/cyan] {settings.openai.base_url or 'https://api.openai.com/v1'}")
        console.print(f"  [cyan]Model:[/cyan] {settings.openai.model}")
        console.print(f"  [cyan]API Key:[/cyan] {'set ✓' if settings.openai.api_key else 'not set'}")
        console.print()
        console.print("[bold]App:[/bold]")
        console.print(f"  [cyan]Confirm before execute:[/cyan] {settings.app.confirm_before_execute}")
        console.print(f"  [cyan]Shell:[/cyan] {settings.app.shell}")
        console.print()

    @cli.command()
    @click.argument("count", type=int, default=10)
    @click.option("--search", "-s", default=None, help="Filter history by keyword")
    @click.option("--clear", is_flag=True, default=False, help="Clear all history")
    @click.pass_context
    def history(ctx: click.Context, count: int, search: str | None, clear: bool) -> None:
        """Show (or search/clear) command history.

        \b
        Examples:
          tai history
          tai history 20
          tai history --search docker
          tai history --clear
        """
        from terminal_ai.services.history import HistoryService

        hs = HistoryService()

        if clear:
            hs.clear()
            console.print("[green]History cleared.[/green]")
            return

        if search:
            entries = hs.search(search)
            header = f"History matching [bold]{search!r}[/bold]"
        else:
            entries = hs.get_recent(count)
            header = f"Recent Commands (last {count})"

        if not entries:
            console.print("[dim]No history entries found.[/dim]")
            return

        console.print(f"\n[bold]{header}:[/bold]\n")
        for i, entry in enumerate(entries, 1):
            console.print(f"  {i}. [cyan]{entry.instruction}[/cyan]")
            console.print(f"     → [green]{entry.command}[/green]")
            if entry.tokens:
                tot = entry.tokens.get("total_tokens", 0)
                model = entry.tokens.get("model", "")
                console.print(f"     [dim]{model} · {tot} tokens[/dim]")
            console.print()

    @cli.command(name="chat")
    @click.option("--execute", "-e", is_flag=True, default=False, help="Auto-execute generated commands")
    @click.option("--explain", "-x", is_flag=True, default=False, help="Show explanation for each command")
    @click.pass_context
    def chat_cmd(ctx: click.Context, execute: bool, explain: bool) -> None:
        """Enter interactive conversational chat mode.

        Keep context between prompts — ask follow-up questions like
        'do the same for .log files' and the AI remembers prior commands.
        """
        from terminal_ai.services.chat import run_chat_loop
        settings = ctx.obj.get("settings") or get_settings()
        provider = ctx.obj.get("provider") if ctx.obj else settings.app.default_provider

        run_chat_loop(
            provider_name=provider,
            verbose=ctx.obj.get("verbose", False) if ctx.obj else False,
            execute=execute,
            explain=explain,
        )

    @cli.command()
    @click.pass_context
    def stats(ctx: click.Context) -> None:
        """Show token usage and estimated cost statistics."""
        from terminal_ai.services.stats import StatsService

        summary = StatsService().get_summary()

        console.print("\n[bold]Usage Statistics:[/bold]\n")
        console.print(f"  [cyan]Total requests:[/cyan] {summary.total_requests}")
        console.print(f"  [cyan]Prompt tokens:[/cyan]  {summary.total_prompt_tokens:,}")
        console.print(f"  [cyan]Output tokens:[/cyan]  {summary.total_completion_tokens:,}")
        console.print(f"  [cyan]Total tokens:[/cyan]   {summary.total_tokens:,}")

        if summary.estimated_cost_usd > 0:
            console.print(f"  [cyan]Est. cost:[/cyan]      ${summary.estimated_cost_usd:.4f} USD")
        else:
            console.print("  [cyan]Est. cost:[/cyan]      n/a (model pricing unknown or $0)")

        if summary.by_provider:
            console.print()
            console.print("[bold]By provider:[/bold]")
            for pname, ps in sorted(summary.by_provider.items()):
                cost_str = f"  ~${ps.estimated_cost_usd:.4f}" if ps.estimated_cost_usd else ""
                console.print(f"  [cyan]{pname}[/cyan]: {ps.requests} requests{cost_str}")

        console.print()

    @cli.command()
    @click.pass_context
    def providers(ctx: click.Context) -> None:
        """List available AI providers and their status."""
        from terminal_ai.providers import get_available_providers

        available = get_available_providers()

        console.print("\n[bold]Available Providers:[/bold]\n")
        for name, provider_class in available.items():
            ok = provider_class.is_available()
            status = "[green]✓ ready[/green]" if ok else "[red]✗ not configured[/red]"
            console.print(f"  {status}  [cyan]{name}[/cyan] — {provider_class.description}")
        console.print()

    return cli


def _display_result(
    command: str,
    options: dict,
    explanation: str | None = None,
) -> None:
    """Display the generated command and optionally execute it."""
    from terminal_ai.services.safety import RISK_COLORS, RISK_ICONS, RiskLevel, SafetyClassifier

    output_mode = options.get("output", "pretty")

    # ── Shell output mode: print raw command only ──────────────────────────────
    if output_mode == "shell":
        print(command)
        return

    # ── Pretty mode ────────────────────────────────────────────────────────────
    classifier = SafetyClassifier()
    risk_level, reasons = classifier.classify(command)
    color = RISK_COLORS[risk_level]
    icon = RISK_ICONS[risk_level]

    console.print()
    console.print(f"[{color}]{icon}[/{color}] [bold]Generated Command:[/bold]")
    console.print(f"  [green]{command}[/green]")

    if risk_level not in (RiskLevel.SAFE, RiskLevel.LOW) and reasons:
        console.print(
            f"  [dim]Risk: [{color}]{risk_level.value.upper()}[/{color}] — {', '.join(reasons)}[/dim]"
        )

    if explanation:
        console.print(f"\n  [dim italic]{explanation}[/dim italic]")

    console.print()

    if options.get("dry_run"):
        console.print("[dim]Dry run — command not executed.[/dim]")
        return

    if options.get("execute"):
        settings = options.get("settings") or get_settings()

        # In safe mode, block HIGH/CRITICAL unless --yes is explicit
        if settings.app.safe_mode and risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL):
            if not options.get("yes"):
                console.print(
                    f"[red]Blocked:[/red] [{color}]{risk_level.value.upper()}[/{color}] risk command "
                    f"— pass [bold]-y/--yes[/bold] to override safe mode."
                )
                return

        should_execute = options.get("yes") or not settings.app.confirm_before_execute

        if not should_execute:
            should_execute = click.confirm("Execute this command?", default=False)

        if should_execute:
            console.print("[dim]Executing...[/dim]\n")
            try:
                proc = subprocess.run(command, shell=True, text=True, capture_output=False)
                if proc.returncode != 0:
                    console.print(f"\n[yellow]Command exited with code {proc.returncode}[/yellow]")
            except Exception as e:
                console.print(f"\n[red]Execution error:[/red] {e}")
        else:
            console.print("[dim]Command not executed.[/dim]")
