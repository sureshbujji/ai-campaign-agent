"""Creative-brief generation.

Rules decide the brief's structure, tone, key message, CTA and the
mandatory compliance notes. The LLM only suggests headline options.
Generation refuses when the campaign has no approved audience (the
segment is missing or ``insufficient_data``) or no approved budget
(budget missing or not positive).
"""

from __future__ import annotations

from .models import AudienceSegment, Campaign, CreativeBrief
from .providers import LLMProvider

TONE_BY_OBJECTIVE = {
    "drive_repeat_purchase": "warm",
    "win_back": "warm",
    "acquire_new": "playful",
    "brand_awareness": "premium",
    "clearance": "urgent",
}

KEY_MESSAGE_BY_OBJECTIVE = {
    "drive_repeat_purchase": (
        "Thank loyal customers with early access to the new season's "
        "home collection."
    ),
    "win_back": (
        "We miss you — here is a reason to come back to Fernwood Retail."
    ),
    "acquire_new": (
        "Discover Fernwood Retail: quality home goods, honest prices, "
        "easy returns."
    ),
    "brand_awareness": (
        "Fernwood Retail — the neighbourhood store for a home you love."
    ),
    "clearance": (
        "Last chance: clearance prices on the season's home collection, "
        "while stock lasts."
    ),
}

CTA_BY_OBJECTIVE = {
    "drive_repeat_purchase": "Shop the new collection",
    "win_back": "Come back and save",
    "acquire_new": "Discover Fernwood",
    "brand_awareness": "Visit Fernwood Retail",
    "clearance": "Shop clearance now",
}

# Compliance notes are mandatory on every brief, regardless of provider.
COMPLIANCE_NOTES = [
    "Do not promise a discount, price or offer that is not in the "
    "approved offer sheet.",
    "Email copy must include a working unsubscribe link and the "
    "Fernwood Retail postal address.",
    "No claims about health, safety or earnings; no before/after "
    "claims without evidence.",
    "Holdout customers must never be targeted — the holdout is fixed "
    "at campaign creation and is excluded from every channel.",
    "All prices in USD; state the offer end date wherever a deadline "
    "is mentioned.",
]


def generate_brief(
    campaign: Campaign,
    segment: AudienceSegment | None,
    provider: LLMProvider,
) -> CreativeBrief:
    """Build a creative brief for a campaign.

    Refuses when the campaign has no approved audience or no approved
    budget. A provider failure falls back to rules-based headlines.
    """
    if segment is None:
        raise ValueError(
            f"campaign {campaign.campaign_id} has no audience segment "
            f"{campaign.audience_segment_id!r}: brief refused"
        )
    if segment.status != "profiled":
        raise ValueError(
            f"campaign {campaign.campaign_id} has no approved audience: "
            f"segment {segment.segment_id} is {segment.status} "
            f"({segment.abstain_reason})"
        )
    if campaign.budget_usd <= 0:
        raise ValueError(
            f"campaign {campaign.campaign_id} has no approved budget "
            f"(${campaign.budget_usd:.2f}): brief refused"
        )
    tone = TONE_BY_OBJECTIVE[campaign.objective]
    try:
        headlines = provider.draft_headlines(campaign, segment)
    except RuntimeError:
        headlines = []
    if not headlines:
        headlines = [
            f"{campaign.name} — for {segment.name}",
            f"A little something for {segment.name.lower()} "
            f"at Fernwood Retail",
        ]
    return CreativeBrief(
        campaign_id=campaign.campaign_id,
        headlines=headlines,
        key_message=KEY_MESSAGE_BY_OBJECTIVE[campaign.objective],
        cta=CTA_BY_OBJECTIVE[campaign.objective],
        tone=tone,
        compliance_notes=list(COMPLIANCE_NOTES),
        status="draft",
        generated_by=getattr(provider, "name", "unknown"),
    )
