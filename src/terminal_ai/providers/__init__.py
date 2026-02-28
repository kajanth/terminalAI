"""AI Provider implementations."""

from terminal_ai.providers.base import BaseProvider
from terminal_ai.providers.bedrock import BedrockProvider
from terminal_ai.providers.openai_compat import OpenAICompatProvider

# Registry of available providers
PROVIDERS: dict[str, type[BaseProvider]] = {
    "bedrock": BedrockProvider,
    "openai": OpenAICompatProvider,
}


def get_provider(name: str) -> BaseProvider:
    """Get a provider instance by name.  Use 'auto' to select the first available."""
    if name == "auto":
        return get_auto_provider()
    if name not in PROVIDERS:
        available = ", ".join(PROVIDERS.keys())
        raise ValueError(f"Unknown provider '{name}'. Available: {available}, auto")
    return PROVIDERS[name]()


def get_auto_provider(priority: list[str] | None = None) -> BaseProvider:
    """Return the first available provider in the priority list.

    Args:
        priority: Ordered list of provider names to try.  Defaults to the
                  ``app.provider_priority`` setting.

    Returns:
        A ready-to-use provider instance.

    Raises:
        RuntimeError: If no configured provider is available.
    """
    if priority is None:
        from terminal_ai.config import get_settings
        priority = get_settings().app.provider_priority

    for name in priority:
        if name in PROVIDERS:
            try:
                if PROVIDERS[name].is_available():
                    return PROVIDERS[name]()
            except Exception:
                continue

    # Last resort: first registered provider regardless of availability
    if PROVIDERS:
        return next(iter(PROVIDERS.values()))()

    raise RuntimeError("No AI providers are available. Configure at least one provider.")


def get_available_providers() -> dict[str, type[BaseProvider]]:
    """Get all available providers."""
    return PROVIDERS.copy()


def register_provider(name: str, provider_class: type[BaseProvider]) -> None:
    """Register a new provider.

    Args:
        name: Provider name
        provider_class: Provider class (must inherit from BaseProvider)
    """
    if not issubclass(provider_class, BaseProvider):
        raise TypeError(f"Provider must inherit from BaseProvider")

    PROVIDERS[name] = provider_class


__all__ = [
    "BaseProvider",
    "BedrockProvider",
    "OpenAICompatProvider",
    "PROVIDERS",
    "get_provider",
    "get_auto_provider",
    "get_available_providers",
    "register_provider",
]
