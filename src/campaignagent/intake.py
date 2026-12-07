"""Customer and campaign intake: strict validation.

A file is wholesale-rejected on any invalid record, and the error names
the bad line and field. Duplicate customer/campaign ids are rejected,
both within a file and against the existing book. A campaign naming an
unknown audience segment is refused.
"""

from __future__ import annotations

import json
import math
import re
from datetime import date
from pathlib import Path
from typing import Any

from .models import (
    CAMPAIGN_OBJECTIVES,
    Campaign,
    Customer,
)

CUSTOMER_REQUIRED_FIELDS = (
    "customer_id",
    "email",
    "region",
    "last_purchase_days_ago",
    "purchases_12m",
    "spend_12m",
    "category_affinity",
)

CAMPAIGN_REQUIRED_FIELDS = (
    "campaign_id",
    "name",
    "audience_segment_id",
    "objective",
    "budget_usd",
    "approver",
    "start_date",
    "end_date",
    "holdout_pct",
)

CATEGORIES = ("home", "apparel", "electronics", "grocery", "beauty", "sports")

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _validate_customer(record: dict[str, Any], line_no: int) -> Customer:
    if not isinstance(record, dict):
        raise ValueError(f"line {line_no}: record must be an object")
    for field_name in CUSTOMER_REQUIRED_FIELDS:
        value = record.get(field_name)
        if value is None or (isinstance(value, str) and not value.strip()):
            raise ValueError(
                f"line {line_no}: missing required field {field_name!r}"
            )
    email = str(record["email"]).strip()
    if not _EMAIL_RE.match(email):
        raise ValueError(
            f"line {line_no}: field 'email' must be a valid email address: "
            f"{email!r}"
        )
    for field_name in ("last_purchase_days_ago", "purchases_12m"):
        value = record[field_name]
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(
                f"line {line_no}: field {field_name!r} must be an integer: "
                f"{value!r}"
            )
        if value < 0:
            raise ValueError(
                f"line {line_no}: field {field_name!r} must be >= 0: {value!r}"
            )
    try:
        spend = float(record["spend_12m"])
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"line {line_no}: field 'spend_12m' must be a number: "
            f"{record['spend_12m']!r}"
        ) from exc
    if not math.isfinite(spend) or spend < 0:
        raise ValueError(
            f"line {line_no}: field 'spend_12m' must be >= 0: "
            f"{record['spend_12m']!r}"
        )
    category = str(record["category_affinity"]).strip()
    if category not in CATEGORIES:
        raise ValueError(
            f"line {line_no}: field 'category_affinity' must be one of "
            f"{', '.join(CATEGORIES)}: {category!r}"
        )
    return Customer(
        customer_id=str(record["customer_id"]).strip(),
        email=email,
        region=str(record["region"]).strip(),
        last_purchase_days_ago=int(record["last_purchase_days_ago"]),
        purchases_12m=int(record["purchases_12m"]),
        spend_12m=spend,
        category_affinity=category,
    )


def _validate_campaign(record: dict[str, Any], line_no: int) -> Campaign:
    if not isinstance(record, dict):
        raise ValueError(f"line {line_no}: record must be an object")
    for field_name in CAMPAIGN_REQUIRED_FIELDS:
        value = record.get(field_name)
        if value is None or (isinstance(value, str) and not value.strip()):
            raise ValueError(
                f"line {line_no}: missing required field {field_name!r}"
            )
    objective = str(record["objective"]).strip()
    if objective not in CAMPAIGN_OBJECTIVES:
        raise ValueError(
            f"line {line_no}: field 'objective' must be one of "
            f"{', '.join(CAMPAIGN_OBJECTIVES)}: {objective!r}"
        )
    try:
        budget = float(record["budget_usd"])
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"line {line_no}: field 'budget_usd' must be a number: "
            f"{record['budget_usd']!r}"
        ) from exc
    if not math.isfinite(budget) or budget <= 0:
        raise ValueError(
            f"line {line_no}: field 'budget_usd' must be positive: "
            f"{record['budget_usd']!r}"
        )
    try:
        holdout_pct = float(record["holdout_pct"])
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"line {line_no}: field 'holdout_pct' must be a number: "
            f"{record['holdout_pct']!r}"
        ) from exc
    if not 0 < holdout_pct < 50:
        raise ValueError(
            f"line {line_no}: field 'holdout_pct' must be between 0 and 50: "
            f"{record['holdout_pct']!r}"
        )
    try:
        start_date = date.fromisoformat(str(record["start_date"]).strip())
    except ValueError as exc:
        raise ValueError(
            f"line {line_no}: field 'start_date' must be an ISO date: "
            f"{record['start_date']!r}"
        ) from exc
    try:
        end_date = date.fromisoformat(str(record["end_date"]).strip())
    except ValueError as exc:
        raise ValueError(
            f"line {line_no}: field 'end_date' must be an ISO date: "
            f"{record['end_date']!r}"
        ) from exc
    if end_date <= start_date:
        raise ValueError(
            f"line {line_no}: field 'end_date' must be after 'start_date': "
            f"{record['end_date']!r}"
        )
    return Campaign(
        campaign_id=str(record["campaign_id"]).strip(),
        name=str(record["name"]).strip(),
        audience_segment_id=str(record["audience_segment_id"]).strip(),
        objective=objective,
        budget_usd=budget,
        approver=str(record["approver"]).strip(),
        start_date=start_date,
        end_date=end_date,
        holdout_pct=holdout_pct,
    )


def _read_records(path: str | Path, key: str) -> list[dict[str, Any]]:
    """Read a file as JSONL, a JSON list, or a JSON {"<key>": [...]} book."""
    text = Path(path).read_text(encoding="utf-8")
    stripped = text.strip()
    if not stripped:
        raise ValueError("empty intake file")
    parsed: Any = None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        parsed = None
    if isinstance(parsed, list):
        return parsed
    if isinstance(parsed, dict) and key in parsed:
        book = parsed.get(key, [])
        if not isinstance(book, list):
            raise ValueError("JSON intake file must be a list or a book object")
        return book
    records: list[dict[str, Any]] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError(f"line {line_no}: invalid JSON: {exc}") from exc
    return records


def parse_customers_file(path: str | Path) -> list[Customer]:
    """Parse a customers file (JSONL, or a JSON list / {"customers": [...]}).

    Raises ValueError naming the bad line and field on any invalid record.
    """
    records = _read_records(path, "customers")
    customers: list[Customer] = []
    seen: set[str] = set()
    for i, record in enumerate(records, start=1):
        customer = _validate_customer(record, line_no=i)
        if customer.customer_id in seen:
            raise ValueError(
                f"line {i}: duplicate customer_id "
                f"{customer.customer_id!r} within the file"
            )
        seen.add(customer.customer_id)
        customers.append(customer)
    return customers


def parse_campaigns_file(path: str | Path) -> list[Campaign]:
    """Parse a campaigns file (JSONL, or a JSON list / {"campaigns": [...]}).

    Raises ValueError naming the bad line and field on any invalid record.
    """
    records = _read_records(path, "campaigns")
    campaigns: list[Campaign] = []
    seen: set[str] = set()
    for i, record in enumerate(records, start=1):
        campaign = _validate_campaign(record, line_no=i)
        if campaign.campaign_id in seen:
            raise ValueError(
                f"line {i}: duplicate campaign_id "
                f"{campaign.campaign_id!r} within the file"
            )
        seen.add(campaign.campaign_id)
        campaigns.append(campaign)
    return campaigns


def ingest_customers(
    book_customers: list[Customer], customers: list[Customer]
) -> list[Customer]:
    """Append parsed customers to the book, rejecting ids already in it."""
    existing = {c.customer_id for c in book_customers}
    for customer in customers:
        if customer.customer_id in existing:
            raise ValueError(
                f"duplicate customer_id {customer.customer_id!r} "
                "already in the book"
            )
        existing.add(customer.customer_id)
    book_customers.extend(customers)
    return customers


def ingest_campaigns(
    book_campaigns: list[Campaign],
    campaigns: list[Campaign],
    known_segment_ids: set[str],
) -> list[Campaign]:
    """Append parsed campaigns to the book.

    Rejects ids already in the book and campaigns naming an unknown
    audience segment.
    """
    existing = {c.campaign_id for c in book_campaigns}
    for campaign in campaigns:
        if campaign.campaign_id in existing:
            raise ValueError(
                f"duplicate campaign_id {campaign.campaign_id!r} "
                "already in the book"
            )
        if campaign.audience_segment_id not in known_segment_ids:
            raise ValueError(
                f"campaign {campaign.campaign_id!r} names unknown "
                f"audience segment "
                f"{campaign.audience_segment_id!r}"
            )
        existing.add(campaign.campaign_id)
    book_campaigns.extend(campaigns)
    return campaigns
