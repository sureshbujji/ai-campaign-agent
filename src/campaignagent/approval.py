"""Explicit approval gate for campaign launches.

No campaign is ever launched automatically, and no spend is ever
recorded without approval. The lifecycle is
draft -> staged -> approved -> launched, with rejection possible only
from staged. Approving (or rejecting) requires the approver to be the
campaign's named approver. A second approval is refused, approving a
rejected campaign is refused, launching a staged (unapproved) campaign
is refused, and launching with an incomplete checklist is refused.
Every refusal names the reason.
"""

from __future__ import annotations

from datetime import date

from .models import Campaign, LaunchChecklist


def stage_campaign(
    campaigns: list[Campaign], campaign_id: str, today: date
) -> Campaign:
    """Stage a draft campaign, pending a named approver's sign-off."""
    campaign = _find(campaigns, campaign_id)
    if campaign.status != "draft":
        raise ValueError(
            f"campaign {campaign_id} is {campaign.status}, not draft — "
            "only a draft campaign can be staged"
        )
    campaign.status = "staged"
    campaign.staged_at = today
    return campaign


def approve_campaign(
    campaigns: list[Campaign],
    campaign_id: str,
    approver: str,
    today: date,
) -> Campaign:
    """Approve a staged campaign. The approver must be the campaign's
    named approver."""
    campaign = _find(campaigns, campaign_id)
    if campaign.status == "approved":
        raise ValueError(f"campaign {campaign_id} is already approved")
    if campaign.status == "launched":
        raise ValueError(
            f"campaign {campaign_id} is already launched and cannot "
            "be approved"
        )
    if campaign.status == "rejected":
        raise ValueError(
            f"campaign {campaign_id} was rejected and cannot be approved"
        )
    if campaign.status != "staged":
        raise ValueError(
            f"campaign {campaign_id} is {campaign.status}, not staged — "
            "stage it before approval"
        )
    if approver != campaign.approver:
        raise ValueError(
            f"approver {approver!r} is not the campaign's named approver "
            f"{campaign.approver!r}"
        )
    campaign.status = "approved"
    campaign.approved_by = approver
    campaign.approved_at = today
    return campaign


def reject_campaign(
    campaigns: list[Campaign],
    campaign_id: str,
    approver: str,
    reason: str,
    today: date,
) -> Campaign:
    """Reject a staged campaign. Only the named approver may reject,
    and a reason is required."""
    campaign = _find(campaigns, campaign_id)
    if campaign.status != "staged":
        raise ValueError(
            f"campaign {campaign_id} is {campaign.status}, not staged"
        )
    if approver != campaign.approver:
        raise ValueError(
            f"approver {approver!r} is not the campaign's named approver "
            f"{campaign.approver!r}"
        )
    if not reason.strip():
        raise ValueError("a rejection reason is required")
    campaign.status = "rejected"
    campaign.approved_by = approver
    campaign.rejection_reason = reason
    campaign.approved_at = today
    return campaign


def launch_campaign(
    campaigns: list[Campaign],
    campaign_id: str,
    checklist: LaunchChecklist | None,
    today: date,
) -> Campaign:
    """Launch an approved campaign whose checklist is complete.

    Launching a staged (unapproved) campaign is refused, as is
    launching with an incomplete checklist.
    """
    campaign = _find(campaigns, campaign_id)
    if campaign.status == "launched":
        raise ValueError(f"campaign {campaign_id} is already launched")
    if campaign.status != "approved":
        raise ValueError(
            f"cannot launch campaign {campaign_id}: status is "
            f"{campaign.status} — approval by the campaign's named "
            "approver is required first"
        )
    if checklist is None or not checklist.is_ready():
        pending = checklist.pending() if checklist is not None else ["all"]
        raise ValueError(
            f"cannot launch campaign {campaign_id}: launch checklist "
            f"incomplete — pending: {', '.join(pending)}"
        )
    campaign.status = "launched"
    campaign.launched_at = today
    return campaign


def record_spend(
    campaigns: list[Campaign],
    campaign_id: str,
    amount_usd: float,
) -> None:
    """Validate that spend may be recorded for a campaign.

    Spend is recorded only after approval — a draft, staged or rejected
    campaign can never spend.
    """
    campaign = _find(campaigns, campaign_id)
    if campaign.status not in ("approved", "launched"):
        raise ValueError(
            f"cannot record spend for campaign {campaign_id}: status is "
            f"{campaign.status} — spend requires an approved campaign"
        )
    if amount_usd <= 0:
        raise ValueError(f"spend amount must be positive: {amount_usd!r}")


def _find(campaigns: list[Campaign], campaign_id: str) -> Campaign:
    for campaign in campaigns:
        if campaign.campaign_id == campaign_id:
            return campaign
    raise ValueError(f"unknown campaign {campaign_id!r}")
