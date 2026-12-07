"""Threshold alerts with persisted cooldowns.

Rules (all evaluated against the book on each run):
- budget_utilisation: a campaign's recorded spend reaches
  ``budget_utilisation_threshold`` of its budget.
- low_holdout_size: a campaign's fixed holdout is below
  ``min_holdout_customers`` — its lift can never be measured reliably.
- launch_backlog: a campaign has sat staged longer than
  ``launch_backlog_days`` without approval.
- underperforming_lift: a measured lift is below
  ``underperforming_lift_pct``.

A fired alert is recorded in the book's alerts_state with a timestamp;
re-running inside the cooldown fires nothing for the same key.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

from .config import Config
from .models import Alert, CampaignBook


def _cooldown_ok(
    alerts_state: dict[str, str], key: str, now: datetime, cooldown_minutes: int
) -> bool:
    last = alerts_state.get(key)
    if last is None:
        return True
    try:
        last_dt = datetime.fromisoformat(last)
    except ValueError:
        return True
    if last_dt.tzinfo is None:
        last_dt = last_dt.replace(tzinfo=timezone.utc)
    return (now - last_dt) >= timedelta(minutes=cooldown_minutes)


def run_alerts(
    book: CampaignBook,
    config: Config,
    today: date | None = None,
    now: datetime | None = None,
) -> list[Alert]:
    """Evaluate alert rules and return only newly fired alerts."""
    today = today or date.today()
    now = now or datetime.now(timezone.utc)
    fired: list[Alert] = []

    def fire(alert: Alert) -> None:
        if _cooldown_ok(
            book.alerts_state, alert.key, now, config.alert_cooldown_minutes
        ):
            book.alerts_state[alert.key] = now.isoformat()
            alert.fired_at = now.isoformat()
            fired.append(alert)

    for campaign in book.campaigns:
        # 1. Budget utilisation.
        spent = book.spend_for(campaign.campaign_id)
        if campaign.budget_usd > 0:
            utilisation = spent / campaign.budget_usd
            if utilisation >= config.budget_utilisation_threshold:
                fire(
                    Alert(
                        kind="budget_utilisation",
                        severity="high" if utilisation >= 1.0 else "medium",
                        message=(
                            f"Campaign {campaign.campaign_id} "
                            f"({campaign.name}) has spent "
                            f"${spent:,.2f} of its "
                            f"${campaign.budget_usd:,.2f} budget "
                            f"({utilisation:.0%} utilised)"
                        ),
                        campaign_id=campaign.campaign_id,
                        key=(
                            f"budget_utilisation:{campaign.campaign_id}:"
                            f"{spent:.2f}"
                        ),
                    )
                )
        # 2. Low holdout size.
        if 0 < campaign.holdout_customers < config.min_holdout_customers:
            fire(
                Alert(
                    kind="low_holdout_size",
                    severity="medium",
                    message=(
                        f"Campaign {campaign.campaign_id} "
                        f"({campaign.name}) has a fixed holdout of only "
                        f"{campaign.holdout_customers} customer(s), below "
                        f"the {config.min_holdout_customers} needed to "
                        "measure lift reliably"
                    ),
                    campaign_id=campaign.campaign_id,
                    key=f"low_holdout_size:{campaign.campaign_id}",
                )
            )
        # 3. Launch backlog.
        if (
            campaign.status == "staged"
            and campaign.staged_at is not None
            and (today - campaign.staged_at).days
            > config.launch_backlog_days
        ):
            fire(
                Alert(
                    kind="launch_backlog",
                    severity="medium",
                    message=(
                        f"Campaign {campaign.campaign_id} "
                        f"({campaign.name}) has been staged for "
                        f"{(today - campaign.staged_at).days} days "
                        "without approval"
                    ),
                    campaign_id=campaign.campaign_id,
                    key=f"launch_backlog:{campaign.campaign_id}",
                )
            )
        # 4. Underperforming lift.
        report = book.lift_for(campaign.campaign_id)
        if report is not None and report.abstain_reason is None:
            if report.lift_pct < config.underperforming_lift_pct:
                fire(
                    Alert(
                        kind="underperforming_lift",
                        severity="high",
                        message=(
                            f"Campaign {campaign.campaign_id} "
                            f"({campaign.name}) lift is "
                            f"{report.lift_pct:.2f}%, below the "
                            f"{config.underperforming_lift_pct:.2f}% "
                            "threshold"
                        ),
                        campaign_id=campaign.campaign_id,
                        key=(
                            f"underperforming_lift:{campaign.campaign_id}:"
                            f"{report.lift_pct:.2f}"
                        ),
                    )
                )
    return fired


def alert_summary(alerts: list[Alert]) -> dict[str, Any]:
    return {
        "fired": len(alerts),
        "by_kind": {
            kind: sum(1 for a in alerts if a.kind == kind)
            for kind in sorted({a.kind for a in alerts})
        },
    }
