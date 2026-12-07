"""Configuration for ai-campaign-agent.

Precedence: explicit keyword argument > AI_CAMPAIGN_* env var > default.

The data directory is explicit-only: there is no implicit default path and
the code never writes to the user's home directory. A caller must pass
``data_dir`` or set ``AI_CAMPAIGN_DATA_DIR``.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    return value if value not in (None, "") else default


def _env_float(name: str, default: float) -> float:
    raw = _env(name)
    if raw is None:
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ValueError(f"Invalid float for {name}: {raw!r}") from exc


def _env_int(name: str, default: int) -> int:
    raw = _env(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"Invalid int for {name}: {raw!r}") from exc


@dataclass(frozen=True)
class Config:
    """Runtime configuration. All fields have explicit defaults except data_dir."""

    data_dir: str
    # Minimum customers in a segment before it can be profiled reliably.
    min_segment_customers: int = 30
    # Minimum holdout customers before a lift measurement is reported.
    min_holdout_customers: int = 100
    # Minimum spend (USD) for a channel to receive any allocation.
    min_channel_spend_usd: float = 50.0
    # Budget utilisation (spent / budget) at or above this fires an alert.
    budget_utilisation_threshold: float = 0.90
    # Lift below this fraction fires an underperforming-lift alert.
    underperforming_lift_pct: float = -2.0
    # A staged campaign older than this many days fires a launch-backlog alert.
    launch_backlog_days: int = 7
    alert_cooldown_minutes: int = 60
    api_host: str = "127.0.0.1"
    api_port: int = 8084
    llm_provider: str = "fake"  # "fake" | "openai-compatible"
    llm_base_url: str | None = None
    llm_model: str = "fake-campaign-copy-drafter"
    llm_api_key: str | None = field(default=None, repr=False)

    @classmethod
    def from_env(cls, data_dir: str | None = None, **overrides) -> "Config":
        """Build a Config from env vars, overridden by explicit kwargs."""
        env_data_dir = _env("AI_CAMPAIGN_DATA_DIR")
        resolved_dir = data_dir if data_dir is not None else env_data_dir
        if not resolved_dir:
            raise ValueError(
                "data_dir is required: pass it explicitly or set "
                "AI_CAMPAIGN_DATA_DIR"
            )
        kwargs: dict = {
            "data_dir": resolved_dir,
            "min_segment_customers": _env_int(
                "AI_CAMPAIGN_MIN_SEGMENT_CUSTOMERS", 30
            ),
            "min_holdout_customers": _env_int(
                "AI_CAMPAIGN_MIN_HOLDOUT_CUSTOMERS", 100
            ),
            "min_channel_spend_usd": _env_float(
                "AI_CAMPAIGN_MIN_CHANNEL_SPEND_USD", 50.0
            ),
            "budget_utilisation_threshold": _env_float(
                "AI_CAMPAIGN_BUDGET_UTILISATION_THRESHOLD", 0.90
            ),
            "underperforming_lift_pct": _env_float(
                "AI_CAMPAIGN_UNDERPERFORMING_LIFT_PCT", -2.0
            ),
            "launch_backlog_days": _env_int(
                "AI_CAMPAIGN_LAUNCH_BACKLOG_DAYS", 7
            ),
            "alert_cooldown_minutes": _env_int(
                "AI_CAMPAIGN_ALERT_COOLDOWN_MIN", 60
            ),
            "api_host": _env("AI_CAMPAIGN_API_HOST", "127.0.0.1") or "127.0.0.1",
            "api_port": _env_int("AI_CAMPAIGN_API_PORT", 8084),
            "llm_provider": _env("AI_CAMPAIGN_LLM_PROVIDER", "fake") or "fake",
            "llm_base_url": _env("AI_CAMPAIGN_LLM_BASE_URL"),
            "llm_model": _env(
                "AI_CAMPAIGN_LLM_MODEL", "fake-campaign-copy-drafter"
            )
            or "fake-campaign-copy-drafter",
            "llm_api_key": _env("AI_CAMPAIGN_LLM_API_KEY"),
        }
        kwargs.update({k: v for k, v in overrides.items() if v is not None})
        return cls(**kwargs)
