"""Token usage and cost tracking.

Reads accumulated token metadata from history and aggregates it into
per-provider / per-model summaries with estimated USD costs.
"""

from dataclasses import dataclass, field


# Cost per 1 million tokens (USD) keyed by model name fragment (case-insensitive).
# (input_cost_per_1M, output_cost_per_1M)
_PRICING: dict[str, tuple[float, float]] = {
    # ── OpenAI ───────────────────────────────────────────────────────────────
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gpt-4-turbo": (10.00, 30.00),
    "gpt-3.5-turbo": (0.50, 1.50),
    # ── Anthropic via AWS Bedrock ─────────────────────────────────────────────
    "claude-3-haiku": (0.25, 1.25),
    "claude-3-sonnet": (3.00, 15.00),
    "claude-3-opus": (15.00, 75.00),
    "claude-3-5-sonnet": (3.00, 15.00),
    "claude-3-5-haiku": (0.80, 4.00),
    # ── Groq (approximate free-tier pricing) ─────────────────────────────────
    "llama3-8b": (0.05, 0.08),
    "llama3-70b": (0.59, 0.79),
    "llama-3.1-8b": (0.05, 0.08),
    "llama-3.1-70b": (0.59, 0.79),
    "mixtral-8x7b": (0.24, 0.24),
    "gemma2-9b": (0.20, 0.20),
    # ── Together AI (approximate) ─────────────────────────────────────────────
    "mistral-7b": (0.20, 0.20),
    "together-llama": (0.20, 0.20),
}


def _estimate_cost(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Estimate USD cost for the given model and token counts."""
    model_lower = model.lower()
    for fragment, (input_cost, output_cost) in _PRICING.items():
        if fragment in model_lower:
            return (prompt_tokens * input_cost + completion_tokens * output_cost) / 1_000_000
    return 0.0  # unknown model → no cost estimate


@dataclass
class ProviderStats:
    """Statistics for a single provider."""

    requests: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    estimated_cost_usd: float = 0.0


@dataclass
class UsageSummary:
    """Aggregated usage statistics across all history."""

    total_requests: int = 0
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0
    by_provider: dict[str, ProviderStats] = field(default_factory=dict)


class StatsService:
    """Aggregates token usage and cost from the command history."""

    def __init__(self) -> None:
        from terminal_ai.services.history import HistoryService

        self._history = HistoryService()

    def get_summary(self) -> UsageSummary:
        """Return aggregated token/cost summary from all history entries."""
        summary = UsageSummary()

        for entry in self._history.get_all():
            tokens: dict = entry.tokens or {}
            prompt_t = tokens.get("prompt_tokens", 0)
            completion_t = tokens.get("completion_tokens", 0)
            model = tokens.get("model", "")

            cost = _estimate_cost(model, prompt_t, completion_t)
            provider = entry.provider or "unknown"

            summary.total_requests += 1
            summary.total_prompt_tokens += prompt_t
            summary.total_completion_tokens += completion_t
            summary.total_tokens += prompt_t + completion_t
            summary.estimated_cost_usd += cost

            if provider not in summary.by_provider:
                summary.by_provider[provider] = ProviderStats()
            ps = summary.by_provider[provider]
            ps.requests += 1
            ps.prompt_tokens += prompt_t
            ps.completion_tokens += completion_t
            ps.estimated_cost_usd += cost

        return summary
