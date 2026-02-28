"""OpenAI-compatible provider implementation.

Supports any OpenAI API-compatible backend, including:
  - OpenAI (api.openai.com)
  - Groq (api.groq.com/openai)
  - Together AI (api.together.xyz)
  - Fireworks AI (api.fireworks.ai/inference)
  - Anyscale (api.endpoints.anyscale.com)
  - Ollama (http://localhost:11434/v1)
  - LM Studio (http://localhost:1234/v1)
  - vLLM / any self-hosted OpenAI-compatible server
  - Azure OpenAI (set OPENAI_BASE_URL appropriately)
"""

from typing import Any

from terminal_ai.config import get_settings
from terminal_ai.providers.base import BaseProvider, GenerationResult


class OpenAICompatProvider(BaseProvider):
    """Provider for any OpenAI-compatible API endpoint."""

    name = "openai"
    description = "OpenAI-compatible API (OpenAI, Groq, Ollama, LM Studio, etc.)"

    def __init__(self) -> None:
        """Initialize the provider."""
        super().__init__()
        self._client = None
        self._settings = get_settings()

    @classmethod
    def is_available(cls) -> bool:
        """Check if an OpenAI-compatible API key/endpoint is configured."""
        try:
            settings = get_settings()
            oai = settings.openai
            # Available if we have a key OR any explicit base_url was set
            return bool(oai.api_key) or bool(oai.base_url)
        except Exception:
            return False

    @property
    def client(self):
        """Lazy-load the OpenAI client."""
        if self._client is None:
            try:
                from openai import OpenAI
            except ImportError as exc:
                raise RuntimeError(
                    "The 'openai' package is required for this provider. "
                    "Install it with: pip install openai"
                ) from exc

            oai = self._settings.openai
            kwargs: dict[str, Any] = {}

            if oai.api_key:
                kwargs["api_key"] = oai.api_key
            else:
                # Some local servers (Ollama) don't require a real key
                kwargs["api_key"] = "not-required"

            if oai.base_url:
                kwargs["base_url"] = oai.base_url

            if oai.timeout:
                kwargs["timeout"] = oai.timeout

            self._client = OpenAI(**kwargs)
        return self._client

    def generate_command(
        self, instruction: str, context: dict[str, Any] | None = None
    ) -> GenerationResult:
        """Generate a CLI command using an OpenAI-compatible endpoint."""
        try:
            oai = self._settings.openai
            shell = (context or {}).get("shell")
            prompt = self._build_prompt(instruction, context)

            response = self.client.chat.completions.create(
                model=oai.model,
                messages=[
                    {"role": "system", "content": self.get_system_prompt(shell=shell)},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=oai.max_tokens,
                temperature=oai.temperature,
            )

            command = response.choices[0].message.content or ""
            command = self._strip_fences(command)

            usage = {}
            if response.usage:
                usage = {
                    "prompt_tokens": response.usage.prompt_tokens,
                    "completion_tokens": response.usage.completion_tokens,
                    "total_tokens": response.usage.total_tokens,
                    "model": response.model,
                }

            return GenerationResult(
                command=command,
                metadata={
                    "model": response.model,
                    "provider": "openai-compat",
                    "base_url": oai.base_url or "https://api.openai.com/v1",
                    "usage": usage,
                },
            )

        except Exception as e:
            return self._wrap_error(e)

    def stream_command(
        self,
        instruction: str,
        context: dict[str, Any] | None = None,
        on_token: Any | None = None,
    ) -> GenerationResult:
        """Stream the generated command token-by-token."""
        try:
            oai = self._settings.openai
            shell = (context or {}).get("shell")
            prompt = self._build_prompt(instruction, context)

            chunks: list[str] = []
            model_name = oai.model

            with self.client.chat.completions.create(
                model=oai.model,
                messages=[
                    {"role": "system", "content": self.get_system_prompt(shell=shell)},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=oai.max_tokens,
                temperature=oai.temperature,
                stream=True,
            ) as stream:  # type: ignore[attr-defined]
                for chunk in stream:
                    token = chunk.choices[0].delta.content or ""
                    if token:
                        chunks.append(token)
                        if on_token:
                            on_token(token)
                if hasattr(stream, "model"):
                    model_name = stream.model or oai.model

            command = self._strip_fences("".join(chunks))
            return GenerationResult(
                command=command,
                metadata={"model": model_name, "provider": "openai-compat"},
            )

        except Exception as e:
            return self._wrap_error(e)

    def explain_command(self, command: str, instruction: str | None = None) -> str:
        """Return a brief plain-English explanation of the command."""
        try:
            oai = self._settings.openai
            user_msg = f"Command: {command}"
            if instruction:
                user_msg += f"\n(Generated from: \"{instruction}\")"

            response = self.client.chat.completions.create(
                model=oai.model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are a shell command explainer. Given a shell command, "
                            "provide a concise 1-2 sentence plain-English explanation of what it does. "
                            "Do not repeat the command itself. Be direct and clear."
                        ),
                    },
                    {"role": "user", "content": user_msg},
                ],
                max_tokens=120,
                temperature=0.2,
            )
            return (response.choices[0].message.content or "").strip()
        except Exception:
            return f"Executes: {command}"

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _strip_fences(text: str) -> str:
        """Remove markdown code fences that some models emit."""
        text = text.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            inner = [ln for ln in lines[1:] if ln.strip() != "```"]
            return "\n".join(inner).strip()
        return text

    def _wrap_error(self, exc: Exception) -> GenerationResult:
        msg = str(exc)
        if "authentication" in msg.lower() or "api_key" in msg.lower() or "401" in msg:
            return GenerationResult.failure(
                f"Authentication failed — check OPENAI_API_KEY. Detail: {msg}"
            )
        if "connect" in msg.lower():
            return GenerationResult.failure(
                f"Cannot reach '{self._settings.openai.base_url or 'api.openai.com'}'. Detail: {msg}"
            )
        return GenerationResult.failure(f"OpenAI API error: {msg}")
