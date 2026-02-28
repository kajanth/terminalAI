"""Example plugins demonstrating the plugin system."""

from terminal_ai.plugins.base import BasePlugin


class SafetyPlugin(BasePlugin):
    """Plugin that adds safety checks for dangerous commands."""

    name = "safety"
    description = "Adds safety confirmations for potentially dangerous commands"
    version = "1.0.0"

    # Commands considered dangerous
    DANGEROUS_PATTERNS = [
        "rm -rf",
        "rm -r /",
        "dd if=",
        "mkfs",
        "> /dev/",
        "chmod 777",
        "chmod -R 777",
    ]

    def post_process(self, command: str) -> str:
        """Add safety confirmation for dangerous commands."""
        for pattern in self.DANGEROUS_PATTERNS:
            if pattern in command:
                # Wrap in a confirmation prompt
                return f'echo "⚠️  Potentially dangerous command detected" && echo "{command}" && read -p "Are you sure? (y/N) " confirm && [ "$confirm" = "y" ] && {command}'
        return command


class GitPlugin(BasePlugin):
    """Plugin with Git-specific enhancements."""

    name = "git"
    description = "Enhances Git-related commands"
    version = "1.0.0"

    def pre_process(self, instruction: str) -> str:
        """Add Git context to instructions."""
        git_keywords = ["commit", "push", "pull", "branch", "merge", "rebase", "stash"]

        if any(keyword in instruction.lower() for keyword in git_keywords):
            # Could add git status context here
            return f"{instruction} (Git repository context)"
        return instruction


class VerbosePlugin(BasePlugin):
    """Plugin that adds verbose flags to commands."""

    name = "verbose"
    description = "Adds verbose output to supported commands"
    version = "1.0.0"

    VERBOSE_FLAGS = {
        "cp": "-v",
        "mv": "-v",
        "rm": "-v",
        "mkdir": "-v",
        "rsync": "-v",
        "tar": "-v",
    }

    def __init__(self, config=None):
        super().__init__(config)
        self._enabled = False  # Disabled by default

    def post_process(self, command: str) -> str:
        """Add verbose flags to supported commands."""
        for cmd, flag in self.VERBOSE_FLAGS.items():
            if command.startswith(f"{cmd} ") and flag not in command:
                return command.replace(f"{cmd} ", f"{cmd} {flag} ", 1)
        return command
