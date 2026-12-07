"""LLM providers for drafting creative copy. Rules decide; the LLM only
suggests copy. The default provider is a deterministic offline template.
The OpenAI-compatible adapter is used only when configured via env
vars, and its key is never hardcoded. A provider failure degrades to
the rules-based copy instead of crashing.
"""

from __future__ import annotations

import json
import urllib.request
from typing import Any, Protocol

from .models import AudienceSegment, Campaign


class LLMProvider(Protocol):
    def draft_headlines(
        self, campaign: Campaign, segment: AudienceSegment
    ) -> list[str]:
        ...


class FakeProvider:
    """Deterministic offline provider: headline templates from facts."""

    name = "fake"

    def draft_headlines(
        self, campaign: Campaign, segment: AudienceSegment
    ) -> list[str]:
        return [
            f"{campaign.name} — made for {segment.name}",
            f"Your {segment.top_category or 'favourites'}, "
            f"back at Fernwood Retail",
            f"{campaign.name}: a little something for "
            f"{segment.name.lower()}",
        ]


class OpenAICompatibleProvider:
    """OpenAI-compatible chat-completions adapter (env config only).

    Configure with AI_CAMPAIGN_LLM_BASE_URL, AI_CAMPAIGN_LLM_MODEL
    and AI_CAMPAIGN_LLM_API_KEY. Never used by tests or the demo.
    """

    name = "openai-compatible"

    def __init__(self, base_url: str, model: str, api_key: str | None) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key

    def draft_headlines(
        self, campaign: Campaign, segment: AudienceSegment
    ) -> list[str]:
        prompt = (
            f"Write three short marketing headlines for a campaign named "
            f"{campaign.name!r} (objective: {campaign.objective}) aimed at "
            f"the audience segment {segment.name!r} at Fernwood Retail. "
            "Return one headline per line, no numbering."
        )
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.5,
        }
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        if self.api_key:
            request.add_header("Authorization", f"Bearer {self.api_key}")
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                body: dict[str, Any] = json.loads(response.read().decode("utf-8"))
            text = str(body["choices"][0]["message"]["content"]).strip()
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            return lines[:3] or [text]
        except (OSError, KeyError, IndexError, ValueError) as exc:
            raise RuntimeError(f"LLM provider failed: {exc}") from exc


def get_provider(config) -> LLMProvider:
    """Build the configured provider from a Config."""
    if config.llm_provider == "openai-compatible":
        if not config.llm_base_url:
            raise ValueError(
                "AI_CAMPAIGN_LLM_BASE_URL is required for the "
                "openai-compatible provider"
            )
        return OpenAICompatibleProvider(
            config.llm_base_url, config.llm_model, config.llm_api_key
        )
    return FakeProvider()
