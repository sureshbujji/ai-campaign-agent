"""Audience segmentation: rule-based RFM segments over customer records.

Segments are assigned by recency / frequency / monetary rules, checked in
priority order — the first matching rule wins, so every customer lands in
exactly one segment. A segment with fewer customers than
``min_segment_customers`` is reported as ``insufficient_data`` instead of
being profiled on a sample too small to trust.
"""

from __future__ import annotations

from collections import Counter
from typing import Callable

from .models import AudienceSegment, Customer

# (segment_id, name, defining rules, predicate) — checked in order.
SEGMENT_RULES: tuple[
    tuple[str, str, list[str], Callable[[Customer], bool]], ...
] = (
    (
        "vip",
        "VIP Whales",
        ["spend_12m >= $5,000"],
        lambda c: c.spend_12m >= 5000,
    ),
    (
        "champions",
        "Champions",
        [
            "recency <= 30 days",
            "purchases_12m >= 6",
            "spend_12m >= $1,000",
        ],
        lambda c: (
            c.last_purchase_days_ago <= 30
            and c.purchases_12m >= 6
            and c.spend_12m >= 1000
        ),
    ),
    (
        "loyalists",
        "Loyalists",
        [
            "recency <= 90 days",
            "purchases_12m >= 4",
            "spend_12m >= $300",
        ],
        lambda c: (
            c.last_purchase_days_ago <= 90
            and c.purchases_12m >= 4
            and c.spend_12m >= 300
        ),
    ),
    (
        "new",
        "New Customers",
        ["recency <= 45 days", "purchases_12m <= 1"],
        lambda c: (
            c.last_purchase_days_ago <= 45 and c.purchases_12m <= 1
        ),
    ),
    (
        "at_risk",
        "At-Risk Lapsed",
        ["recency > 120 days", "purchases_12m >= 2"],
        lambda c: (
            c.last_purchase_days_ago > 120 and c.purchases_12m >= 2
        ),
    ),
    (
        "browsers",
        "Browsers",
        ["all remaining customers"],
        lambda c: True,
    ),
)


def assign_segment(customer: Customer) -> str:
    """Return the segment id for one customer (first matching rule wins)."""
    for segment_id, _name, _rules, predicate in SEGMENT_RULES:
        if predicate(customer):
            return segment_id
    raise AssertionError("browsers rule must match every customer")


def segment_customers(
    customers: list[Customer], min_segment_customers: int = 30
) -> list[AudienceSegment]:
    """Profile every segment over the customer list.

    Returns one AudienceSegment per rule, in rule order. Segments below
    ``min_segment_customers`` come back with status ``insufficient_data``
    and no profile stats — the system abstains rather than profiling on
    too few customers.
    """
    members: dict[str, list[Customer]] = {
        segment_id: [] for segment_id, _, _, _ in SEGMENT_RULES
    }
    for customer in customers:
        members[assign_segment(customer)].append(customer)

    segments: list[AudienceSegment] = []
    for segment_id, name, rules, _predicate in SEGMENT_RULES:
        group = members[segment_id]
        size = len(group)
        if size < min_segment_customers:
            segments.append(
                AudienceSegment(
                    segment_id=segment_id,
                    name=name,
                    defining_rules=list(rules),
                    size=size,
                    status="insufficient_data",
                    abstain_reason=(
                        f"segment has {size} customer(s), below the "
                        f"minimum of {min_segment_customers} needed to "
                        "profile reliably"
                    ),
                )
            )
            continue
        avg_spend = sum(c.spend_12m for c in group) / size
        avg_purchases = sum(c.purchases_12m for c in group) / size
        top_category = Counter(c.category_affinity for c in group).most_common(
            1
        )[0][0]
        segments.append(
            AudienceSegment(
                segment_id=segment_id,
                name=name,
                defining_rules=list(rules),
                size=size,
                status="profiled",
                avg_spend_12m=round(avg_spend, 2),
                avg_purchases_12m=round(avg_purchases, 2),
                top_category=top_category,
            )
        )
    return segments


def segment_summary(segments: list[AudienceSegment]) -> dict:
    return {
        "segments": len(segments),
        "profiled": sum(1 for s in segments if s.status == "profiled"),
        "insufficient_data": [
            s.segment_id for s in segments if s.status == "insufficient_data"
        ],
        "total_customers": sum(s.size for s in segments),
    }
