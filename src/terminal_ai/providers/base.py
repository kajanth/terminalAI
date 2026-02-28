"""Base provider interface for AI backends."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class GenerationResult:
    """Result from command generation."""

    command: str
    success: bool = True
    error: str | None = None
    explanation: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def failure(cls, error: str) -> "GenerationResult":
        """Create a failure result."""
        return cls(command="", success=False, error=error)


class BaseProvider(ABC):
    """Abstract base class for AI providers.

    To add a new provider:
    1. Create a new class inheriting from BaseProvider
    2. Implement the generate_command method
    3. Optionally override is_available and get_system_prompt
    4. Register in providers/__init__.py
    """

    name: str = "base"
    description: str = "Base provider (abstract)"

    def __init__(self) -> None:
        """Initialize the provider."""
        self._initialized = False

    @classmethod
    def is_available(cls) -> bool:
        """Check if this provider is available and properly configured.

        Override this method to add provider-specific availability checks.
        """
        return True

    @abstractmethod
    def generate_command(self, instruction: str, context: dict[str, Any] | None = None) -> GenerationResult:
        """Generate a CLI command from a natural language instruction.

        Args:
            instruction: Natural language instruction from user
            context: Optional context (e.g., current directory, OS info)

        Returns:
            GenerationResult with the generated command or error
        """
        pass

    def get_system_prompt(self, shell: str | None = None) -> str:
        """Get the system prompt for command generation.

        Override this method to customize the system prompt.

        Args:
            shell: Optional detected shell name (bash, zsh, fish, etc.)
        """
        shell_hint = f" compatible with {shell}" if shell else ""
        return f"""You are a CLI command generator. Your task is to convert natural language instructions into accurate shell commands{shell_hint}.

Rules:
1. Only output the command itself, no explanations or markdown
2. Use common Unix/Linux commands that work on macOS and Linux
3. Prefer simple, safe commands over complex ones
4. If multiple commands are needed, chain them with && or ;
5. Never output dangerous commands without safeguards (rm -rf /, etc.)
6. For file operations, prefer relative paths unless absolute paths are specified
7. If the instruction is unclear, output the most likely intended command
{f'8. Target {shell} syntax specifically.' if shell else ''}

Output format: Just the command, nothing else."""

    def explain_command(self, command: str, instruction: str | None = None) -> str:
        """Return a brief plain-English explanation of a shell command.

        Override in provider subclasses for a real LLM-powered explanation.
        The default falls back to a minimal description.

        Args:
            command: The generated shell command.
            instruction: Original user instruction (for context).

        Returns:
            One or two sentence explanation string.
        """
        return f"Executes: {command}"

    def stream_command(
        self,
        instruction: str,
        context: dict[str, Any] | None = None,
        on_token: Any | None = None,
    ) -> GenerationResult:
        """Stream a command token-by-token, calling on_token for each chunk.

        Override in provider subclasses that support streaming.  The default
        implementation falls back to a single blocking generate_command call.

        Args:
            instruction: Natural language instruction.
            context: Optional context information.
            on_token: Callable(str) invoked for each streamed token chunk.

        Returns:
            GenerationResult (same as generate_command).
        """
        result = self.generate_command(instruction, context)
        if on_token and result.success:
            on_token(result.command)
        return result

    def _build_prompt(self, instruction: str, context: dict[str, Any] | None = None) -> str:
        """Build the full prompt with context.

        Args:
            instruction: User's instruction
            context: Optional context information

        Returns:
            Formatted prompt string
        """
        parts = [f"Instruction: {instruction}"]

        if context:
            if "cwd" in context:
                parts.append(f"Current directory: {context['cwd']}")
            if "os" in context:
                parts.append(f"Operating system: {context['os']}")
            if "shell" in context:
                parts.append(f"Shell: {context['shell']}")
            if "recent_exchanges" in context:
                exchanges = context["recent_exchanges"]
                parts.append("Recent conversation:")
                for ex in exchanges:
                    parts.append(f"  User: {ex['instruction']}")
                    parts.append(f"  Command: {ex['command']}")

        return "\n".join(parts)

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} name={self.name}>"
