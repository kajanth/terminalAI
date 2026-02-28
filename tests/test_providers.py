"""Tests for providers."""

import pytest
from unittest.mock import MagicMock, patch

from terminal_ai.providers.base import BaseProvider, GenerationResult
from terminal_ai.providers import get_provider, register_provider, get_available_providers


class TestGenerationResult:
    """Tests for GenerationResult class."""

    def test_success_result(self):
        """Test creating a successful result."""
        result = GenerationResult(command="ls -la", success=True)
        assert result.success
        assert result.command == "ls -la"
        assert result.error is None

    def test_failure_result(self):
        """Test creating a failure result."""
        result = GenerationResult.failure("Something went wrong")
        assert not result.success
        assert result.command == ""
        assert result.error == "Something went wrong"


class TestProviderRegistry:
    """Tests for provider registry functions."""

    def test_get_provider_returns_instance(self):
        """Test that get_provider returns a provider instance."""
        provider = get_provider("bedrock")
        assert provider is not None
        assert provider.name == "bedrock"

    def test_get_provider_unknown_raises(self):
        """Test that unknown provider raises ValueError."""
        with pytest.raises(ValueError, match="Unknown provider"):
            get_provider("nonexistent")

    def test_register_custom_provider(self):
        """Test registering a custom provider."""

        class CustomProvider(BaseProvider):
            name = "custom"
            description = "Custom test provider"

            def generate_command(self, instruction, context=None):
                return GenerationResult(command=f"echo {instruction}")

        register_provider("custom", CustomProvider)

        try:
            provider = get_provider("custom")
            assert provider.name == "custom"
        finally:
            # Clean up
            from terminal_ai.providers import PROVIDERS
            del PROVIDERS["custom"]

    def test_get_available_providers(self):
        """Test getting available providers."""
        providers = get_available_providers()
        assert "bedrock" in providers


class TestBaseProvider:
    """Tests for BaseProvider abstract class."""

    def test_get_system_prompt(self):
        """Test that system prompt is reasonable."""

        class TestProvider(BaseProvider):
            name = "test"

            def generate_command(self, instruction, context=None):
                return GenerationResult(command="test")

        provider = TestProvider()
        prompt = provider.get_system_prompt()

        assert "command" in prompt.lower()
        assert len(prompt) > 50  # Should be substantial

    def test_build_prompt_with_context(self):
        """Test building prompt with context."""

        class TestProvider(BaseProvider):
            name = "test"

            def generate_command(self, instruction, context=None):
                return GenerationResult(command="test")

        provider = TestProvider()
        prompt = provider._build_prompt(
            "list files",
            context={"cwd": "/home/user", "os": "Linux"},
        )

        assert "list files" in prompt
        assert "/home/user" in prompt
        assert "Linux" in prompt
