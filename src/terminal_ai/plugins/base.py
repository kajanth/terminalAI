"""Base plugin interface for Terminal AI extensions."""

from abc import ABC
from typing import Any


class BasePlugin(ABC):
    """Base class for Terminal AI plugins.

    Plugins can modify instructions before they're sent to the AI
    and/or modify commands after they're generated.

    Example usage:
        class SafetyPlugin(BasePlugin):
            name = "safety"
            description = "Adds safety checks to dangerous commands"

            def post_process(self, command: str) -> str:
                # Add confirmation for rm commands
                if command.startswith("rm "):
                    return f"echo 'About to run: {command}' && read -p 'Continue? ' && {command}"
                return command
    """

    name: str = "base"
    description: str = "Base plugin"
    version: str = "1.0.0"

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        """Initialize the plugin.

        Args:
            config: Optional plugin configuration
        """
        self.config = config or {}
        self._enabled = True

    @property
    def enabled(self) -> bool:
        """Check if plugin is enabled."""
        return self._enabled

    def enable(self) -> None:
        """Enable the plugin."""
        self._enabled = True

    def disable(self) -> None:
        """Disable the plugin."""
        self._enabled = False

    def pre_process(self, instruction: str) -> str:
        """Process instruction before sending to AI.

        Override this method to modify instructions.

        Args:
            instruction: User's natural language instruction

        Returns:
            Modified instruction
        """
        return instruction

    def post_process(self, command: str) -> str:
        """Process command after receiving from AI.

        Override this method to modify generated commands.

        Args:
            command: Generated CLI command

        Returns:
            Modified command
        """
        return command

    def on_execute_before(self, command: str) -> bool:
        """Called before command execution.

        Override to add validation or modification before execution.

        Args:
            command: Command about to be executed

        Returns:
            True to proceed with execution, False to abort
        """
        return True

    def on_execute_after(self, command: str, return_code: int, output: str) -> None:
        """Called after command execution.

        Override to add logging, notifications, etc.

        Args:
            command: Executed command
            return_code: Command exit code
            output: Command output
        """
        pass


class PluginManager:
    """Manager for loading and running plugins."""

    def __init__(self) -> None:
        """Initialize the plugin manager."""
        self._plugins: dict[str, BasePlugin] = {}

    def register(self, plugin: BasePlugin) -> None:
        """Register a plugin.

        Args:
            plugin: Plugin instance to register
        """
        self._plugins[plugin.name] = plugin

    def unregister(self, name: str) -> None:
        """Unregister a plugin by name.

        Args:
            name: Plugin name to unregister
        """
        if name in self._plugins:
            del self._plugins[name]

    def get(self, name: str) -> BasePlugin | None:
        """Get a plugin by name.

        Args:
            name: Plugin name

        Returns:
            Plugin instance or None
        """
        return self._plugins.get(name)

    def list_plugins(self) -> list[BasePlugin]:
        """Get all registered plugins.

        Returns:
            List of registered plugins
        """
        return list(self._plugins.values())

    def run_pre_process(self, instruction: str) -> str:
        """Run instruction through all enabled plugin pre-processors.

        Args:
            instruction: Original instruction

        Returns:
            Processed instruction
        """
        result = instruction
        for plugin in self._plugins.values():
            if plugin.enabled:
                result = plugin.pre_process(result)
        return result

    def run_post_process(self, command: str) -> str:
        """Run command through all enabled plugin post-processors.

        Args:
            command: Generated command

        Returns:
            Processed command
        """
        result = command
        for plugin in self._plugins.values():
            if plugin.enabled:
                result = plugin.post_process(result)
        return result

    def check_execute_allowed(self, command: str) -> bool:
        """Check if all plugins allow command execution.

        Args:
            command: Command to execute

        Returns:
            True if execution is allowed
        """
        for plugin in self._plugins.values():
            if plugin.enabled and not plugin.on_execute_before(command):
                return False
        return True

    def notify_execute_complete(
        self, command: str, return_code: int, output: str
    ) -> None:
        """Notify all plugins of command execution completion.

        Args:
            command: Executed command
            return_code: Exit code
            output: Command output
        """
        for plugin in self._plugins.values():
            if plugin.enabled:
                plugin.on_execute_after(command, return_code, output)
