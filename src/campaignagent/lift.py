"""Lift measurement against a fixed holdout.

The holdout is fixed at campaign creation: the campaign stores
``holdout_pct`` and ``holdout_customers``, and a measurement always uses
the campaign's stored holdout size — the caller supplies only the
exposed counts and the holdout conversions, so a smaller or more
favourable holdout can never be swapped in after the fact. Lift is
``(exposed_rate - holdout_rate) / holdout_rate``. When the holdout is
too small to trust, the measurement abstains with ``insufficient_data``
instead of reporting a noisy number.
"""

from __future__ import annotations

from .models import Campaign, LiftReport


def measure_lift(
    campaign: Campaign,
    exposed_n: int,
    exposed_conversions: int,
    holdout_conversions: int,
    min_holdout_customers: int = 100,
) -> LiftReport:
    """Compare exposed vs holdout conversion, using the fixed holdout.

    ``holdout_n`` always comes from the campaign — the holdout fixed at
    creation — never from the caller.
    """
    holdout_n = campaign.holdout_customers
    if exposed_n <= 0:
        raise ValueError("exposed_n must be positive")
    if holdout_n <= 0:
        raise ValueError(
            f"campaign {campaign.campaign_id} has no holdout fixed at "
            "creation (holdout_customers is 0)"
        )
    if not 0 <= exposed_conversions <= exposed_n:
        raise ValueError(
            "exposed_conversions must be between 0 and exposed_n: "
            f"{exposed_conversions!r}"
        )
    if not 0 <= holdout_conversions <= holdout_n:
        raise ValueError(
            "holdout_conversions must be between 0 and the fixed holdout "
            f"size {holdout_n}: {holdout_conversions!r}"
        )
    report = LiftReport(
        campaign_id=campaign.campaign_id,
        exposed_n=exposed_n,
        exposed_conversions=exposed_conversions,
        holdout_n=holdout_n,
        holdout_conversions=holdout_conversions,
    )
    if holdout_n < min_holdout_customers:
        report.abstain_reason = (
            f"holdout of {holdout_n} customer(s) is below the minimum of "
            f"{min_holdout_customers} needed to measure lift reliably"
        )
        report.confidence_note = (
            "insufficient_data: lift not reported — holdout too small"
        )
        return report
    report.exposed_rate = exposed_conversions / exposed_n
    report.holdout_rate = holdout_conversions / holdout_n
    if report.holdout_rate == 0:
        report.abstain_reason = (
            "holdout had zero conversions — lift is undefined"
        )
        report.confidence_note = (
            "insufficient_data: lift not reported — no holdout conversions"
        )
        return report
    report.lift_pct = round(
        (report.exposed_rate - report.holdout_rate) / report.holdout_rate * 100,
        2,
    )
    if exposed_n >= 1000 and holdout_n >= 100:
        report.confidence_note = (
            "reliable: exposed and holdout samples meet the minimum sizes"
        )
    else:
        report.confidence_note = (
            "directional: samples are small — treat the lift as indicative"
        )
    return report
