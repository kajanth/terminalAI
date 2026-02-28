"""AWS Bedrock provider implementation."""

import json
import random
import time
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError

# Error codes Bedrock returns when it is temporarily overloaded / rate-limiting.
# These are safe to retry with exponential back-off.
_RETRYABLE_CODES = {
    "ServiceUnavailableException",
    "ThrottlingException",
    "TooManyRequestsException",
    "ModelTimeoutException",
    "ModelErrorException",
    "InternalServerException",
}

from terminal_ai.config import get_settings
from terminal_ai.providers.base import BaseProvider, GenerationResult


class BedrockProvider(BaseProvider):
    """AWS Bedrock provider for command generation."""

    name = "bedrock"
    description = "AWS Bedrock (Claude, Titan, etc.)"

    def __init__(self) -> None:
        """Initialize the Bedrock provider."""
        super().__init__()
        self._client = None
        self._settings = get_settings()

    @classmethod
    def is_available(cls) -> bool:
        """Check if Bedrock is available."""
        try:
            settings = get_settings()
            session_kwargs = {}

            if settings.aws.profile:
                session_kwargs["profile_name"] = settings.aws.profile
            if settings.aws.region:
                session_kwargs["region_name"] = settings.aws.region

            session = boto3.Session(**session_kwargs)
            # Try to get credentials - this will fail if not configured
            credentials = session.get_credentials()
            return credentials is not None
        except Exception:
            return False

    @property
    def client(self):
        """Lazy-load the Bedrock client."""
        if self._client is None:
            session_kwargs = {}

            if self._settings.aws.profile:
                session_kwargs["profile_name"] = self._settings.aws.profile
            if self._settings.aws.region:
                session_kwargs["region_name"] = self._settings.aws.region
            if self._settings.aws.access_key_id:
                session_kwargs["aws_access_key_id"] = self._settings.aws.access_key_id
            if self._settings.aws.secret_access_key:
                session_kwargs["aws_secret_access_key"] = self._settings.aws.secret_access_key
            if self._settings.aws.session_token:
                session_kwargs["aws_session_token"] = self._settings.aws.session_token

            session = boto3.Session(**session_kwargs)
            self._client = session.client("bedrock-runtime")

        return self._client

    def generate_command(
        self, instruction: str, context: dict[str, Any] | None = None
    ) -> GenerationResult:
        """Generate a CLI command using Bedrock (with exponential-backoff retries)."""
        model_id = self._settings.bedrock.model_id
        prompt = self._build_prompt(instruction, context)

        for attempt in range(self._settings.bedrock.max_retries + 1):
            try:
                if "anthropic" in model_id.lower():
                    return self._invoke_anthropic(model_id, prompt)
                elif "amazon" in model_id.lower():
                    return self._invoke_titan(model_id, prompt)
                elif "meta" in model_id.lower():
                    return self._invoke_llama(model_id, prompt)
                else:
                    return self._invoke_converse(model_id, prompt)

            except ClientError as e:
                error_code = e.response.get("Error", {}).get("Code", "Unknown")
                error_msg = e.response.get("Error", {}).get("Message", str(e))

                if error_code in _RETRYABLE_CODES and attempt < self._settings.bedrock.max_retries:
                    delay = self._backoff_delay(attempt)
                    time.sleep(delay)
                    continue

                return GenerationResult.failure(f"AWS Error ({error_code}): {error_msg}")

            except BotoCoreError as e:
                return GenerationResult.failure(f"Boto Error: {str(e)}")
            except Exception as e:
                return GenerationResult.failure(f"Unexpected error: {str(e)}")

        return GenerationResult.failure("Max retries exceeded — Bedrock is unavailable, try again later.")

    def _invoke_anthropic(self, model_id: str, prompt: str) -> GenerationResult:
        """Invoke Anthropic Claude models."""
        body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": self._settings.bedrock.max_tokens,
            "temperature": self._settings.bedrock.temperature,
            "system": self.get_system_prompt(),
            "messages": [{"role": "user", "content": prompt}],
        }

        response = self.client.invoke_model(
            modelId=model_id,
            body=json.dumps(body),
            contentType="application/json",
            accept="application/json",
        )

        result = json.loads(response["body"].read())
        command = result["content"][0]["text"].strip()

        return GenerationResult(
            command=command,
            metadata={
                "model": model_id,
                "usage": result.get("usage", {}),
            },
        )

    def _invoke_titan(self, model_id: str, prompt: str) -> GenerationResult:
        """Invoke Amazon Titan models."""
        full_prompt = f"{self.get_system_prompt()}\n\nUser: {prompt}\n\nAssistant:"

        body = {
            "inputText": full_prompt,
            "textGenerationConfig": {
                "maxTokenCount": self._settings.bedrock.max_tokens,
                "temperature": self._settings.bedrock.temperature,
                "stopSequences": ["\n\nUser:"],
            },
        }

        response = self.client.invoke_model(
            modelId=model_id,
            body=json.dumps(body),
            contentType="application/json",
            accept="application/json",
        )

        result = json.loads(response["body"].read())
        command = result["results"][0]["outputText"].strip()

        return GenerationResult(
            command=command,
            metadata={"model": model_id},
        )

    def _invoke_llama(self, model_id: str, prompt: str) -> GenerationResult:
        """Invoke Meta Llama models."""
        full_prompt = f"<s>[INST] <<SYS>>\n{self.get_system_prompt()}\n<</SYS>>\n\n{prompt} [/INST]"

        body = {
            "prompt": full_prompt,
            "max_gen_len": self._settings.bedrock.max_tokens,
            "temperature": self._settings.bedrock.temperature,
        }

        response = self.client.invoke_model(
            modelId=model_id,
            body=json.dumps(body),
            contentType="application/json",
            accept="application/json",
        )

        result = json.loads(response["body"].read())
        command = result["generation"].strip()

        return GenerationResult(
            command=command,
            metadata={"model": model_id},
        )

    def _invoke_converse(self, model_id: str, prompt: str) -> GenerationResult:
        """Use the Converse API for compatible models."""
        response = self.client.converse(
            modelId=model_id,
            messages=[{"role": "user", "content": [{"text": prompt}]}],
            system=[{"text": self.get_system_prompt()}],
            inferenceConfig={
                "maxTokens": self._settings.bedrock.max_tokens,
                "temperature": self._settings.bedrock.temperature,
            },
        )

        command = response["output"]["message"]["content"][0]["text"].strip()

        return GenerationResult(
            command=command,
            metadata={
                "model": model_id,
                "usage": response.get("usage", {}),
            },
        )

    def explain_command(self, command: str, instruction: str | None = None) -> str:
        """Return a brief plain-English explanation of the command using Bedrock Converse."""
        try:
            model_id = self._settings.bedrock.model_id
            user_msg = f"Shell command to explain: {command}"
            if instruction:
                user_msg += f'\n(It was generated for: "{instruction}")'

            response = self.client.converse(
                modelId=model_id,
                messages=[{"role": "user", "content": [{"text": user_msg}]}],
                system=[{
                    "text": (
                        "You are a shell command explainer. Given a shell command, "
                        "provide a concise 1-2 sentence plain-English explanation of what it does. "
                        "Do not repeat the command itself. Be direct and clear."
                    )
                }],
                inferenceConfig={"maxTokens": 150, "temperature": 0.2},
            )
            return response["output"]["message"]["content"][0]["text"].strip()
        except Exception:
            return f"Executes: {command}"

    def stream_command(
        self,
        instruction: str,
        context: dict[str, Any] | None = None,
        on_token: Any | None = None,
    ) -> GenerationResult:
        """Stream a command using the Bedrock Converse streaming API (with retries)."""
        model_id = self._settings.bedrock.model_id
        prompt = self._build_prompt(instruction, context)

        for attempt in range(self._settings.bedrock.max_retries + 1):
            try:
                response = self.client.converse_stream(
                    modelId=model_id,
                    messages=[{"role": "user", "content": [{"text": prompt}]}],
                    system=[{"text": self.get_system_prompt()}],
                    inferenceConfig={
                        "maxTokens": self._settings.bedrock.max_tokens,
                        "temperature": self._settings.bedrock.temperature,
                    },
                )

                chunks: list[str] = []
                usage: dict = {}

                for event in response.get("stream", []):
                    if "contentBlockDelta" in event:
                        delta = event["contentBlockDelta"].get("delta", {})
                        token = delta.get("text", "")
                        if token:
                            chunks.append(token)
                            if on_token:
                                on_token(token)
                    elif "metadata" in event:
                        usage = event["metadata"].get("usage", {})

                command = "".join(chunks).strip()
                return GenerationResult(
                    command=command,
                    metadata={"model": model_id, "usage": usage},
                )

            except ClientError as e:
                error_code = e.response.get("Error", {}).get("Code", "Unknown")
                if error_code in _RETRYABLE_CODES and attempt < self._settings.bedrock.max_retries:
                    time.sleep(self._backoff_delay(attempt))
                    continue
                return GenerationResult.failure(f"Bedrock stream error ({error_code}): {e}")
            except BotoCoreError as e:
                return GenerationResult.failure(f"Bedrock stream error: {e}")
            except Exception as e:
                return GenerationResult.failure(f"Unexpected stream error: {e}")

        return GenerationResult.failure("Max retries exceeded — Bedrock is unavailable, try again later.")

    def _backoff_delay(self, attempt: int) -> float:
        """Calculate jittered exponential back-off delay.

        Formula: min(base * 2^attempt, max) + random jitter (0–25%).
        """
        cfg = self._settings.bedrock
        delay = min(cfg.retry_base_delay * (2 ** attempt), cfg.retry_max_delay)
        # Add up to 25% random jitter to avoid thundering-herd
        jitter = delay * 0.25 * random.random()
        return delay + jitter
