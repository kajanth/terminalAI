"""Configuration management for Terminal AI."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# User-level config always wins when present; project-level .env overlays on top.
_USER_CFG = Path.home() / ".config" / "tai" / ".env"
_ENV_FILES: list[str] = [str(_USER_CFG), ".env"] if _USER_CFG.exists() else [".env"]


class AWSSettings(BaseSettings):
    """AWS-specific configuration."""

    model_config = SettingsConfigDict(env_prefix="AWS_", env_file=_ENV_FILES, env_file_encoding="utf-8", extra="ignore")

    region: str = Field(default="us-east-1", description="AWS region")
    profile: str | None = Field(default=None, description="AWS profile name")
    access_key_id: str | None = Field(default=None, description="AWS access key ID")
    secret_access_key: str | None = Field(default=None, description="AWS secret access key")
    session_token: str | None = Field(default=None, description="AWS session token for STS temporary credentials")


class BedrockSettings(BaseSettings):
    """Bedrock-specific configuration."""

    model_config = SettingsConfigDict(env_prefix="BEDROCK_", env_file=_ENV_FILES, env_file_encoding="utf-8", extra="ignore")

    model_id: str = Field(
        default="anthropic.claude-3-sonnet-20240229-v1:0",
        description="Bedrock model ID to use",
    )
    max_tokens: int = Field(default=1024, description="Maximum tokens in response")
    temperature: float = Field(default=0.1, description="Model temperature")
    max_retries: int = Field(default=4, description="Max retry attempts on throttling/overload")
    retry_base_delay: float = Field(default=1.0, description="Base delay (seconds) for exponential backoff")
    retry_max_delay: float = Field(default=30.0, description="Maximum delay (seconds) between retries")


class OpenAISettings(BaseSettings):
    """Settings for any OpenAI-compatible API provider.

    Works with OpenAI, Groq, Together AI, Fireworks AI, Anyscale,
    Ollama (http://localhost:11434/v1), LM Studio (http://localhost:1234/v1),
    vLLM and any other OpenAI-compatible server.
    """

    model_config = SettingsConfigDict(env_prefix="OPENAI_", env_file=_ENV_FILES, env_file_encoding="utf-8", extra="ignore")

    api_key: str | None = Field(default=None, description="API key (set OPENAI_API_KEY)")
    base_url: str | None = Field(
        default=None,
        description="Base URL override, e.g. http://localhost:11434/v1 for Ollama",
    )
    model: str = Field(
        default="gpt-4o-mini",
        description="Model name to use (e.g. gpt-4o, llama3, mixtral-8x7b-32768)",
    )
    max_tokens: int = Field(default=1024, description="Maximum tokens in response")
    temperature: float = Field(default=0.1, description="Sampling temperature")
    timeout: float | None = Field(default=30.0, description="Request timeout in seconds")


class AppSettings(BaseSettings):
    """Application-specific configuration."""

    model_config = SettingsConfigDict(env_prefix="TERMINAL_AI_", env_file=_ENV_FILES, env_file_encoding="utf-8", extra="ignore")

    confirm_before_execute: bool = Field(
        default=True, description="Confirm before executing commands"
    )
    verbose: bool = Field(default=False, description="Enable verbose output")
    default_provider: Literal["bedrock", "openai", "auto"] = Field(
        default="bedrock", description="Default AI provider (use 'auto' to try all in priority order)"
    )
    shell: str = Field(default="/bin/zsh", description="Shell to use for command execution")
    history_enabled: bool = Field(default=True, description="Enable command history")
    max_history: int = Field(default=100, description="Maximum history entries")
    auto_detect_shell: bool = Field(
        default=True, description="Auto-detect current shell from environment"
    )
    safe_mode: bool = Field(
        default=False, description="Refuse CRITICAL/HIGH risk commands without explicit --yes"
    )
    stream: bool = Field(
        default=False, description="Stream command tokens as they are generated (where supported)"
    )
    provider_priority: list[str] = Field(
        default_factory=lambda: ["openai", "bedrock"],
        description="Provider try-order when default_provider='auto'",
    )


class Settings(BaseSettings):
    """Main settings container."""

    model_config = SettingsConfigDict(
        env_file=_ENV_FILES,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    aws: AWSSettings = Field(default_factory=AWSSettings)
    bedrock: BedrockSettings = Field(default_factory=BedrockSettings)
    openai: OpenAISettings = Field(default_factory=OpenAISettings)
    app: AppSettings = Field(default_factory=AppSettings)


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


def reload_settings() -> Settings:
    """Reload settings (clears cache)."""
    get_settings.cache_clear()
    return get_settings()
