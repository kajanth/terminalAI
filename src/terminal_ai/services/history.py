"""Command history service."""

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from terminal_ai.config import get_settings


@dataclass
class HistoryEntry:
    """A single history entry."""

    instruction: str
    command: str
    timestamp: str
    provider: str = "bedrock"
    tokens: dict | None = None  # {prompt_tokens, completion_tokens, model, ...}

    @classmethod
    def create(
        cls,
        instruction: str,
        command: str,
        provider: str = "bedrock",
        tokens: dict | None = None,
    ) -> "HistoryEntry":
        """Create a new history entry with current timestamp."""
        return cls(
            instruction=instruction,
            command=command,
            timestamp=datetime.now().isoformat(),
            provider=provider,
            tokens=tokens,
        )


class HistoryService:
    """Service for managing command history."""

    def __init__(self, history_file: Path | None = None) -> None:
        """Initialize the history service.

        Args:
            history_file: Optional path to history file
        """
        self._settings = get_settings()
        self._history_file = history_file or self._get_default_history_path()
        self._ensure_history_file()

    def _get_default_history_path(self) -> Path:
        """Get the default history file path."""
        # Use XDG data directory if available, otherwise ~/.terminal-ai
        xdg_data = Path(
            Path.home(),
            ".local",
            "share",
            "terminal-ai",
        )
        xdg_data.mkdir(parents=True, exist_ok=True)
        return xdg_data / "history.json"

    def _ensure_history_file(self) -> None:
        """Ensure the history file exists."""
        if not self._history_file.exists():
            self._history_file.parent.mkdir(parents=True, exist_ok=True)
            self._history_file.write_text("[]")

    def _load_history(self) -> list[dict]:
        """Load history from file."""
        try:
            content = self._history_file.read_text()
            raw: list[dict] = json.loads(content)
            # Ensure backward-compat: old entries may not have `tokens`
            for entry in raw:
                entry.setdefault("tokens", None)
            return raw
        except (json.JSONDecodeError, FileNotFoundError):
            return []

    def _save_history(self, history: list[dict]) -> None:
        """Save history to file."""
        self._history_file.write_text(json.dumps(history, indent=2))

    def add_entry(
        self,
        instruction: str,
        command: str,
        provider: str = "bedrock",
        tokens: dict | None = None,
    ) -> None:
        """Add a new entry to history.

        Args:
            instruction: The user's instruction
            command: The generated command
            provider: The provider that generated the command
            tokens: Optional token usage dict from provider metadata
        """
        if not self._settings.app.history_enabled:
            return

        entry = HistoryEntry.create(instruction, command, provider, tokens)
        history = self._load_history()
        history.append(asdict(entry))

        # Trim to max history size
        max_history = self._settings.app.max_history
        if len(history) > max_history:
            history = history[-max_history:]

        self._save_history(history)

    def get_recent(self, count: int = 10) -> list[HistoryEntry]:
        """Get recent history entries."""
        history = self._load_history()
        recent = history[-count:] if count < len(history) else history
        return [HistoryEntry(**entry) for entry in reversed(recent)]

    def get_all(self) -> list[HistoryEntry]:
        """Return all history entries in chronological order."""
        return [HistoryEntry(**entry) for entry in self._load_history()]

    def search(self, query: str) -> list[HistoryEntry]:
        """Search history for matching entries.

        Args:
            query: Search query

        Returns:
            List of matching HistoryEntry objects
        """
        history = self._load_history()
        query_lower = query.lower()

        matches = [
            entry
            for entry in history
            if query_lower in entry["instruction"].lower()
            or query_lower in entry["command"].lower()
        ]

        return [HistoryEntry(**entry) for entry in reversed(matches)]

    def clear(self) -> None:
        """Clear all history."""
        self._save_history([])
