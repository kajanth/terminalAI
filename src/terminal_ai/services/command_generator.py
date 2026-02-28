"""Command generation service."""

import os
import platform
from typing import Any, Callable

from rich.console import Console

from terminal_ai.config import get_settings
from terminal_ai.providers import get_provider
from terminal_ai.providers.base import GenerationResult
from terminal_ai.services.history import HistoryService


class CommandGeneratorService:
    """Service for generating CLI commands from natural language."""

    def __init__(
        self,
        provider_name: str | None = None,
        verbose: bool = False,
    ) -> None:
        settings = get_settings()
        self._provider_name = provider_name or settings.app.default_provider
        self._verbose = verbose
        self._console = Console() if verbose else None
        self._history = HistoryService() if settings.app.history_enabled else None
        self._plugins: list[Any] = []
        # Auto-load user plugins from ~/.config/tai/plugins/
        self._auto_load_plugins()

    def register_plugin(self, plugin: Any) -> None:
        """Register a plugin for pre/post processing."""
        self._plugins.append(plugin)

    def generate(
        self,
        instruction: str,
        explain: bool = False,
        on_stream_token: Callable[[str], None] | None = None,
        extra_context: dict[str, Any] | None = None,
    ) -> GenerationResult:
        """Generate a CLI command from natural language.

        Args:
            instruction: Natural language instruction.
            explain: If True, fetch a plain-English explanation after generation.
            on_stream_token: Callback invoked per streamed token (enables streaming).
            extra_context: Extra context dict to merge (e.g. chat history).

        Returns:
            GenerationResult with the generated command.
        """
        if self._verbose:
            self._console.print(f"[dim]Using provider: {self._provider_name}[/dim]")

        processed = self._pre_process(instruction)
        context = self._build_context(extra_context)

        if self._verbose:
            self._console.print(f"[dim]Context: {context}[/dim]")

        try:
            provider = get_provider(self._provider_name)
        except (ValueError, RuntimeError) as e:
            return GenerationResult.failure(str(e))

        if self._verbose:
            self._console.print("[dim]Generating command...[/dim]")

        # Use streaming if a callback was supplied and the provider supports it
        if on_stream_token is not None and hasattr(provider, "stream_command"):
            result = provider.stream_command(processed, context, on_token=on_stream_token)
        else:
            result = provider.generate_command(processed, context)

        if result.success:
            result.command = self._post_process(result.command)

            # Optionally fetch an explanation
            if explain and hasattr(provider, "explain_command"):
                try:
                    result.explanation = provider.explain_command(result.command, instruction)
                except Exception:
                    pass  # explanation failure is non-fatal

            # Persist to history with token usage
            if self._history:
                tokens = result.metadata.get("usage") or None
                self._history.add_entry(
                    instruction,
                    result.command,
                    provider=provider.name,
                    tokens=tokens,
                )

        return result

    # ── Context helpers ────────────────────────────────────────────────────────

    def _build_context(self, extra: dict[str, Any] | None = None) -> dict[str, Any]:
        """Build context information for the AI."""
        ctx: dict[str, Any] = {
            "cwd": os.getcwd(),
            "os": platform.system(),
            "shell": self._detect_shell(),
            "user": os.environ.get("USER", "unknown"),
        }
        if extra:
            ctx.update(extra)
        return ctx

    def _detect_shell(self) -> str:
        """Auto-detect the running shell from the environment."""
        settings = get_settings()
        if settings.app.auto_detect_shell:
            shell_env = os.environ.get("SHELL", "")
            for name in ("zsh", "bash", "fish", "ksh", "dash"):
                if name in shell_env:
                    return name
            if os.environ.get("ZSH_VERSION"):
                return "zsh"
            if os.environ.get("BASH_VERSION"):
                return "bash"
            if os.environ.get("FISH_VERSION"):
                return "fish"
        return settings.app.shell

    def _pre_process(self, instruction: str) -> str:
        """Run instruction through plugin pre-processors."""
        result = instruction
        for plugin in self._plugins:
            if hasattr(plugin, "pre_process"):
                result = plugin.pre_process(result)
        return result

    def _post_process(self, command: str) -> str:
        """Run command through plugin post-processors."""
        result = command
        for plugin in self._plugins:
            if hasattr(plugin, "post_process"):
                result = plugin.post_process(result)
        return result

    def _auto_load_plugins(self) -> None:
        """Discover and register user plugins from ~/.config/tai/plugins/."""
        try:
            from terminal_ai.services.plugin_loader import discover_plugins
            for plugin in discover_plugins():
                self._plugins.append(plugin)
        except Exception:
            pass  # Plugin loading failure must never crash the app
