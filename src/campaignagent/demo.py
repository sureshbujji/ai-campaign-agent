"""Fictional demo brand: Fernwood Retail.

Every customer, campaign, date and number here is invented. The demo
runs the full pipeline — intake, segmentation, allocation, briefs,
checklists, the approval gate, launch, spend, lift measurement and
alerts — and leaves most campaigns pending a named approver's sign-off,
except for one campaign that is approved and launched by its named
approver. Nothing is auto-launched and no spend is recorded without
approval.

Customers are generated deterministically (fixed arithmetic, no
randomness), so the same output repeats across fresh data directories.
Two situations are baked in on purpose: the VIP segment has only 12
customers, below the 30 needed to profile reliably, so its brief and
audience lock are refused; and the win-back campaign has sat staged
since 2026-11-27, so it trips the launch-backlog alert.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from .engine import CampaignEngine
from .models import Campaign, Customer

BRAND = "Fernwood Retail"
DEMO_TODAY = date(2026, 12, 5)

CAMPAIGNS = [
    {
        "campaign_id": "CMP-001",
        "name": "Spring Home Refresh",
        "audience_segment_id": "champions",
        "objective": "drive_repeat_purchase",
        "budget_usd": 12000.0,
        "approver": "Maya Okafor",
        "start_date": date(2026, 12, 7),
        "end_date": date(2027, 1, 31),
        "holdout_pct": 25.0,
    },
    {
        "campaign_id": "CMP-002",
        "name": "Win-Back At-Risk",
        "audience_segment_id": "at_risk",
        "objective": "win_back",
        "budget_usd": 8000.0,
        "approver": "Tom Reyes",
        "start_date": date(2026, 12, 7),
        "end_date": date(2027, 1, 15),
        "holdout_pct": 25.0,
    },
    {
        "campaign_id": "CMP-003",
        "name": "New Customer Welcome",
        "audience_segment_id": "new",
        "objective": "acquire_new",
        "budget_usd": 5000.0,
        "approver": "Priya Nair",
        "start_date": date(2026, 12, 7),
        "end_date": date(2026, 12, 31),
        "holdout_pct": 25.0,
    },
    {
        "campaign_id": "CMP-004",
        "name": "VIP Private Preview",
        "audience_segment_id": "vip",
        "objective": "drive_repeat_purchase",
        "budget_usd": 4000.0,
        "approver": "Maya Okafor",
        "start_date": date(2026, 12, 7),
        "end_date": date(2027, 1, 31),
        "holdout_pct": 25.0,
    },
]

# (prefix, count, recency range, frequency range, spend range, categories)
# Ranges are chosen so each group matches exactly one segment rule.
CUSTOMER_GROUPS = [
    ("VIP", 12, (5, 25), (8, 14), (5000.0, 9000.0), ("home", "electronics")),
    ("CHP", 400, (5, 30), (6, 12), (1000.0, 4000.0), ("home", "apparel")),
    ("LOY", 700, (31, 90), (4, 8), (300.0, 1200.0), ("home", "grocery", "apparel")),
    ("NEW", 500, (5, 45), (0, 1), (20.0, 200.0), ("home", "beauty", "sports")),
    ("ATR", 300, (121, 300), (2, 6), (100.0, 800.0), ("apparel", "electronics")),
    ("BRW", 480, (46, 120), (2, 3), (50.0, 299.0), ("home", "sports", "grocery")),
]


def build_customers() -> list[Customer]:
    """Generate the deterministic fictional customer base (2,392)."""
    customers: list[Customer] = []
    for prefix, count, rec_range, freq_range, spend_range, categories in (
        CUSTOMER_GROUPS
    ):
        rec_span = rec_range[1] - rec_range[0] + 1
        freq_span = freq_range[1] - freq_range[0] + 1
        spend_span = spend_range[1] - spend_range[0]
        for i in range(count):
            recency = rec_range[0] + (i * 7) % rec_span
            freq = freq_range[0] + (i * 3) % freq_span
            spend = round(
                spend_range[0] + ((i * 137) % 1000) / 1000 * spend_span, 2
            )
            customers.append(
                Customer(
                    customer_id=f"C-{prefix}-{i + 1:05d}",
                    email=f"customer-{prefix.lower()}-{i + 1}@example.com",
                    region="Fremont, CA",
                    last_purchase_days_ago=recency,
                    purchases_12m=freq,
                    spend_12m=spend,
                    category_affinity=categories[i % len(categories)],
                )
            )
    return customers


def run_demo(engine: CampaignEngine) -> dict[str, Any]:
    """Seed the fictional Fernwood Retail book and run the pipeline."""
    today = DEMO_TODAY
    customers = build_customers()
    engine.add_customers(customers)
    segments = engine.segment()
    campaigns = [
        Campaign(**spec) for spec in CAMPAIGNS
    ]
    engine.add_campaigns(campaigns)

    allocations: dict[str, list] = {}
    for campaign in campaigns:
        allocations[campaign.campaign_id] = engine.allocate(campaign.campaign_id)

    refused: list[dict[str, str]] = []

    # Creative briefs: the VIP brief is refused (segment too small).
    briefs: dict[str, Any] = {}
    for campaign_id in ("CMP-001", "CMP-002", "CMP-003"):
        briefs[campaign_id] = engine.brief(campaign_id)
    try:
        engine.brief("CMP-004")
    except ValueError as exc:
        refused.append({"campaign_id": "CMP-004", "reason": str(exc)})
    engine.approve_brief("CMP-001")
    engine.approve_brief("CMP-002")
    engine.approve_brief("CMP-003")

    # Checklists: CMP-001 and CMP-003 complete; CMP-002 stops at
    # legal_review; CMP-004 cannot even lock its audience.
    for campaign_id in ("CMP-001", "CMP-003"):
        for key in (
            "audience_locked",
            "budget_approved",
            "brief_approved",
            "tracking_configured",
            "legal_review",
        ):
            engine.complete_checklist_item(campaign_id, key, today=today)
    for key in (
        "audience_locked",
        "budget_approved",
        "brief_approved",
        "tracking_configured",
    ):
        engine.complete_checklist_item("CMP-002", key, today=today)
    try:
        engine.complete_checklist_item("CMP-004", "audience_locked", today=today)
    except ValueError as exc:
        refused.append({"campaign_id": "CMP-004", "reason": str(exc)})

    # Approval gate: stage all four; CMP-002 was staged 8 days ago.
    for campaign_id in ("CMP-001", "CMP-003", "CMP-004"):
        engine.stage(campaign_id, today=today)
    engine.stage("CMP-002", today=date(2026, 11, 27))

    try:
        engine.approve("CMP-001", "Tom Reyes", today=today)
    except ValueError as exc:
        refused.append({"campaign_id": "CMP-001", "reason": str(exc)})
    engine.approve("CMP-001", "Maya Okafor", today=today)
    engine.approve("CMP-003", "Priya Nair", today=today)
    try:
        engine.approve("CMP-001", "Maya Okafor", today=today)
    except ValueError as exc:
        refused.append({"campaign_id": "CMP-001", "reason": str(exc)})
    try:
        engine.launch("CMP-002", today=today)
    except ValueError as exc:
        refused.append({"campaign_id": "CMP-002", "reason": str(exc)})
    try:
        engine.launch("CMP-004", today=today)
    except ValueError as exc:
        refused.append({"campaign_id": "CMP-004", "reason": str(exc)})
    engine.launch("CMP-001", today=today)

    # Spend: CMP-001 spends $11,000 of its $12,000 budget (91.7%).
    for channel, amount in (
        ("email", 4200.0),
        ("social", 3000.0),
        ("search", 2400.0),
        ("display", 960.0),
        ("influencer", 440.0),
    ):
        engine.record_spend("CMP-001", channel, amount, today=today)

    # Lift: CMP-001 lifts +33.33%; CMP-003 underperforms at -28.57%;
    # CMP-004's holdout (3 customers) is too small, so it abstains.
    lift_001 = engine.record_lift("CMP-001", 300, 24, 6)
    lift_003 = engine.record_lift("CMP-003", 375, 15, 7)
    lift_004 = engine.record_lift("CMP-004", 9, 1, 0)

    fired = engine.run_alerts(today=today)

    return {
        "brand": BRAND,
        "customers": len(customers),
        "segments": {
            s.segment_id: {"size": s.size, "status": s.status}
            for s in segments
        },
        "campaigns": len(campaigns),
        "allocations": {
            cid: round(sum(a.amount_usd for a in allocs), 2)
            for cid, allocs in allocations.items()
        },
        "briefs": sorted(briefs),
        "refused": refused,
        "launched": "CMP-001",
        "approved": ["CMP-001", "CMP-003"],
        "lift_001": lift_001.to_dict(),
        "lift_003": lift_003.to_dict(),
        "lift_004": lift_004.to_dict(),
        "alerts_fired": len(fired),
        "alert_kinds": sorted({a.kind for a in fired}),
        "stats": engine.stats(),
        "summary": engine.summarize(),
    }
