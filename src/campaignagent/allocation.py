"""Channel-mix and budget allocation.

Each segment has a weighted score (share) per channel — the weights are
the segment's channel affinity, already normalised to sum to 1.0. The
allocation is ``budget * weight`` per channel, rounded to cents with
largest-remainder rounding so the total is exactly the budget, never
more. A channel whose share falls below the minimum-spend floor gets $0
and a named reason, and its share is redistributed proportionally over
the surviving channels.
"""

from __future__ import annotations

from .models import CHANNELS, ChannelAllocation

# Per-segment channel weights (shares, sum to 1.0 per segment).
SEGMENT_CHANNEL_WEIGHTS: dict[str, dict[str, float]] = {
    "vip": {
        "email": 0.30,
        "social": 0.15,
        "search": 0.20,
        "display": 0.10,
        "influencer": 0.25,
    },
    "champions": {
        "email": 0.35,
        "social": 0.25,
        "search": 0.20,
        "display": 0.08,
        "influencer": 0.12,
    },
    "loyalists": {
        "email": 0.30,
        "social": 0.25,
        "search": 0.20,
        "display": 0.10,
        "influencer": 0.15,
    },
    "new": {
        "email": 0.15,
        "social": 0.35,
        "search": 0.25,
        "display": 0.10,
        "influencer": 0.15,
    },
    "at_risk": {
        "email": 0.40,
        "social": 0.20,
        "search": 0.15,
        "display": 0.10,
        "influencer": 0.15,
    },
    "browsers": {
        "email": 0.20,
        "social": 0.30,
        "search": 0.25,
        "display": 0.15,
        "influencer": 0.10,
    },
}

CHANNEL_REASONS: dict[str, dict[str, str]] = {
    "vip": {
        "email": "highest-value customers respond to personal email",
        "social": "light social presence for brand reinforcement",
        "search": "captures high-intent branded search",
        "display": "retargeting only — low priority for VIPs",
        "influencer": "concierge-style influencer seeding fits VIPs",
    },
    "champions": {
        "email": "strongest affinity — champions open email most",
        "social": "champions share and advocate on social",
        "search": "high-intent search for repeat purchases",
        "display": "small retargeting slice to stay top of mind",
        "influencer": "creator picks resonate with engaged buyers",
    },
    "loyalists": {
        "email": "loyalists are email-first repeat buyers",
        "social": "steady social engagement from loyalists",
        "search": "repeat-purchase search intent",
        "display": "retargeting to nudge the next purchase",
        "influencer": "creator content keeps loyalists engaged",
    },
    "new": {
        "email": "welcome-series email, small share for new buyers",
        "social": "new customers are found on social first",
        "search": "non-brand search captures new demand",
        "display": "prospecting display for awareness",
        "influencer": "creator discovery drives first purchase",
    },
    "at_risk": {
        "email": "win-back email is the cheapest reactivation lever",
        "social": "social reminders for lapsed buyers",
        "search": "branded search catches returning buyers",
        "display": "retargeting to win back lapsed buyers",
        "influencer": "creator content re-introduces the brand",
    },
    "browsers": {
        "email": "light email to convert browsers",
        "social": "browsers live on social — largest share",
        "search": "search captures browsing intent",
        "display": "prospecting display for browsers",
        "influencer": "creator discovery for casual browsers",
    },
}


def _largest_remainder_cents(
    budget_cents: int, weights: dict[str, float]
) -> dict[str, int]:
    """Split ``budget_cents`` across weights, summing exactly to the budget."""
    total_weight = sum(weights.values())
    raw: dict[str, float] = {
        ch: budget_cents * w / total_weight for ch, w in weights.items()
    }
    floors = {ch: int(raw[ch]) for ch in weights}
    remainder = budget_cents - sum(floors.values())
    # Hand the leftover cents to the largest fractional parts.
    order = sorted(weights, key=lambda ch: (raw[ch] - floors[ch], ch), reverse=True)
    for ch in order[:remainder]:
        floors[ch] += 1
    return floors


def allocate_budget(
    campaign_id: str,
    segment_id: str,
    budget_usd: float,
    min_channel_spend_usd: float = 50.0,
) -> list[ChannelAllocation]:
    """Allocate a campaign budget across channels for a segment.

    Returns one allocation per channel. Channels below the minimum-spend
    floor get $0 with a named reason, and their share is redistributed.
    The allocated total always equals the budget exactly.
    """
    if budget_usd <= 0:
        raise ValueError(f"budget must be positive: {budget_usd!r}")
    if segment_id not in SEGMENT_CHANNEL_WEIGHTS:
        raise ValueError(f"unknown segment {segment_id!r}")
    weights = dict(SEGMENT_CHANNEL_WEIGHTS[segment_id])
    reasons = CHANNEL_REASONS[segment_id]

    # Drop channels whose original share is below the minimum-spend
    # floor, redistributing their share proportionally over the survivors.
    # The floor is evaluated once, against the original shares.
    total_weight = sum(weights.values())
    excluded = [
        ch
        for ch, w in weights.items()
        if budget_usd * w / total_weight < min_channel_spend_usd
    ]
    if len(excluded) == len(weights):
        # Every channel is below the floor: fund the single strongest
        # channel rather than funding nothing.
        best = max(weights, key=lambda ch: weights[ch])
        excluded = [ch for ch in weights if ch != best]
    for ch in excluded:
        del weights[ch]

    budget_cents = int(round(budget_usd * 100))
    cents = _largest_remainder_cents(budget_cents, weights)
    total_weight = sum(weights.values())

    allocations: list[ChannelAllocation] = []
    for channel in CHANNELS:
        if channel in excluded:
            allocations.append(
                ChannelAllocation(
                    campaign_id=campaign_id,
                    channel=channel,
                    amount_usd=0.0,
                    weight=SEGMENT_CHANNEL_WEIGHTS[segment_id][channel],
                    reason=(
                        f"excluded: share ${budget_usd * SEGMENT_CHANNEL_WEIGHTS[segment_id][channel]:.2f} "
                        f"is below the ${min_channel_spend_usd:.2f} "
                        "minimum-spend floor"
                    ),
                )
            )
        else:
            allocations.append(
                ChannelAllocation(
                    campaign_id=campaign_id,
                    channel=channel,
                    amount_usd=cents[channel] / 100,
                    # Effective share after redistribution over survivors.
                    weight=round(weights[channel] / total_weight, 4),
                    reason=reasons[channel],
                )
            )
    return allocations


def allocation_total(allocations: list[ChannelAllocation]) -> float:
    return round(sum(a.amount_usd for a in allocations), 2)
