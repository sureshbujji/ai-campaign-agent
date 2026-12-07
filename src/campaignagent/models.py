"""Domain models for ai-campaign-agent.

All models are plain dataclasses with ``to_dict`` / ``from_dict`` pairs so
the book serialises to plain JSON. Dates are ISO strings in dict form.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

CHANNELS = ("email", "social", "search", "display", "influencer")
CAMPAIGN_OBJECTIVES = (
    "drive_repeat_purchase",
    "win_back",
    "acquire_new",
    "brand_awareness",
    "clearance",
)
CAMPAIGN_STATUSES = ("draft", "staged", "approved", "launched", "rejected")
SEGMENT_STATUSES = ("profiled", "insufficient_data")
BRIEF_STATUSES = ("draft", "approved")
TONES = ("warm", "playful", "premium", "urgent", "informative")

CHECKLIST_KEYS = (
    "audience_locked",
    "budget_approved",
    "brief_approved",
    "tracking_configured",
    "legal_review",
)

CHECKLIST_LABELS = {
    "audience_locked": "Audience locked (segment profiled, holdout fixed)",
    "budget_approved": "Budget approved",
    "brief_approved": "Creative brief approved",
    "tracking_configured": "Tracking configured (exposed/holdout tagged)",
    "legal_review": "Legal review passed",
}

# A checklist item may only be completed once every earlier item is done.
CHECKLIST_ORDER = CHECKLIST_KEYS


def _parse_date(value: str | date | None) -> date | None:
    if value is None or isinstance(value, date):
        return value
    return date.fromisoformat(value)


def _iso_date(value: date | None) -> str | None:
    return value.isoformat() if value is not None else None


@dataclass
class Customer:
    customer_id: str
    email: str
    region: str
    last_purchase_days_ago: int  # recency
    purchases_12m: int  # frequency
    spend_12m: float  # monetary value, USD
    category_affinity: str  # e.g. "home", "apparel", "electronics", "grocery"

    def to_dict(self) -> dict[str, Any]:
        return {
            "customer_id": self.customer_id,
            "email": self.email,
            "region": self.region,
            "last_purchase_days_ago": self.last_purchase_days_ago,
            "purchases_12m": self.purchases_12m,
            "spend_12m": self.spend_12m,
            "category_affinity": self.category_affinity,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Customer":
        return cls(
            customer_id=data["customer_id"],
            email=data["email"],
            region=data["region"],
            last_purchase_days_ago=data["last_purchase_days_ago"],
            purchases_12m=data["purchases_12m"],
            spend_12m=data["spend_12m"],
            category_affinity=data["category_affinity"],
        )


@dataclass
class AudienceSegment:
    segment_id: str
    name: str
    # Human-readable defining rules, e.g. "recency <= 30 days".
    defining_rules: list[str] = field(default_factory=list)
    size: int = 0
    status: str = "insufficient_data"  # profiled | insufficient_data
    # Profile stats, only when status == "profiled".
    avg_spend_12m: float | None = None
    avg_purchases_12m: float | None = None
    top_category: str | None = None
    abstain_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "segment_id": self.segment_id,
            "name": self.name,
            "defining_rules": list(self.defining_rules),
            "size": self.size,
            "status": self.status,
            "avg_spend_12m": self.avg_spend_12m,
            "avg_purchases_12m": self.avg_purchases_12m,
            "top_category": self.top_category,
            "abstain_reason": self.abstain_reason,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AudienceSegment":
        return cls(
            segment_id=data["segment_id"],
            name=data["name"],
            defining_rules=list(data.get("defining_rules", [])),
            size=data.get("size", 0),
            status=data.get("status", "insufficient_data"),
            avg_spend_12m=data.get("avg_spend_12m"),
            avg_purchases_12m=data.get("avg_purchases_12m"),
            top_category=data.get("top_category"),
            abstain_reason=data.get("abstain_reason"),
        )


@dataclass
class Campaign:
    campaign_id: str
    name: str
    audience_segment_id: str
    objective: str
    budget_usd: float
    approver: str  # named approver; the only person who may approve launch
    start_date: date
    end_date: date
    holdout_pct: float  # fixed at creation; never changed afterwards
    status: str = "draft"  # draft | staged | approved | launched | rejected
    holdout_customers: int = 0  # fixed at creation from segment size
    approved_by: str | None = None
    rejection_reason: str | None = None
    staged_at: date | None = None
    approved_at: date | None = None
    launched_at: date | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "campaign_id": self.campaign_id,
            "name": self.name,
            "audience_segment_id": self.audience_segment_id,
            "objective": self.objective,
            "budget_usd": self.budget_usd,
            "approver": self.approver,
            "start_date": self.start_date.isoformat(),
            "end_date": self.end_date.isoformat(),
            "holdout_pct": self.holdout_pct,
            "status": self.status,
            "holdout_customers": self.holdout_customers,
            "approved_by": self.approved_by,
            "rejection_reason": self.rejection_reason,
            "staged_at": _iso_date(self.staged_at),
            "approved_at": _iso_date(self.approved_at),
            "launched_at": _iso_date(self.launched_at),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Campaign":
        return cls(
            campaign_id=data["campaign_id"],
            name=data["name"],
            audience_segment_id=data["audience_segment_id"],
            objective=data["objective"],
            budget_usd=data["budget_usd"],
            approver=data["approver"],
            start_date=date.fromisoformat(data["start_date"]),
            end_date=date.fromisoformat(data["end_date"]),
            holdout_pct=data["holdout_pct"],
            status=data.get("status", "draft"),
            holdout_customers=data.get("holdout_customers", 0),
            approved_by=data.get("approved_by"),
            rejection_reason=data.get("rejection_reason"),
            staged_at=_parse_date(data.get("staged_at")),
            approved_at=_parse_date(data.get("approved_at")),
            launched_at=_parse_date(data.get("launched_at")),
        )


@dataclass
class ChannelAllocation:
    campaign_id: str
    channel: str
    amount_usd: float
    weight: float  # weighted score share for this channel (0..1)
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "campaign_id": self.campaign_id,
            "channel": self.channel,
            "amount_usd": self.amount_usd,
            "weight": self.weight,
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ChannelAllocation":
        return cls(
            campaign_id=data["campaign_id"],
            channel=data["channel"],
            amount_usd=data["amount_usd"],
            weight=data["weight"],
            reason=data["reason"],
        )


@dataclass
class CreativeBrief:
    campaign_id: str
    headlines: list[str] = field(default_factory=list)
    key_message: str = ""
    cta: str = ""
    tone: str = "warm"
    compliance_notes: list[str] = field(default_factory=list)
    status: str = "draft"  # draft | approved
    generated_by: str = "fake"

    def to_dict(self) -> dict[str, Any]:
        return {
            "campaign_id": self.campaign_id,
            "headlines": list(self.headlines),
            "key_message": self.key_message,
            "cta": self.cta,
            "tone": self.tone,
            "compliance_notes": list(self.compliance_notes),
            "status": self.status,
            "generated_by": self.generated_by,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CreativeBrief":
        return cls(
            campaign_id=data["campaign_id"],
            headlines=list(data.get("headlines", [])),
            key_message=data.get("key_message", ""),
            cta=data.get("cta", ""),
            tone=data.get("tone", "warm"),
            compliance_notes=list(data.get("compliance_notes", [])),
            status=data.get("status", "draft"),
            generated_by=data.get("generated_by", "fake"),
        )


@dataclass
class ChecklistItem:
    key: str
    label: str
    done: bool = False
    completed_at: date | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "done": self.done,
            "completed_at": _iso_date(self.completed_at),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ChecklistItem":
        return cls(
            key=data["key"],
            label=data["label"],
            done=data.get("done", False),
            completed_at=_parse_date(data.get("completed_at")),
        )


@dataclass
class LaunchChecklist:
    campaign_id: str
    items: list[ChecklistItem] = field(default_factory=list)

    def is_ready(self) -> bool:
        return bool(self.items) and all(item.done for item in self.items)

    def pending(self) -> list[str]:
        return [item.key for item in self.items if not item.done]

    def to_dict(self) -> dict[str, Any]:
        return {
            "campaign_id": self.campaign_id,
            "items": [item.to_dict() for item in self.items],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "LaunchChecklist":
        return cls(
            campaign_id=data["campaign_id"],
            items=[
                ChecklistItem.from_dict(i) for i in data.get("items", [])
            ],
        )


@dataclass
class LiftReport:
    campaign_id: str
    exposed_n: int
    exposed_conversions: int
    holdout_n: int
    holdout_conversions: int
    exposed_rate: float = 0.0
    holdout_rate: float = 0.0
    lift_pct: float = 0.0
    confidence_note: str = ""
    abstain_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "campaign_id": self.campaign_id,
            "exposed_n": self.exposed_n,
            "exposed_conversions": self.exposed_conversions,
            "holdout_n": self.holdout_n,
            "holdout_conversions": self.holdout_conversions,
            "exposed_rate": self.exposed_rate,
            "holdout_rate": self.holdout_rate,
            "lift_pct": self.lift_pct,
            "confidence_note": self.confidence_note,
            "abstain_reason": self.abstain_reason,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "LiftReport":
        return cls(
            campaign_id=data["campaign_id"],
            exposed_n=data["exposed_n"],
            exposed_conversions=data["exposed_conversions"],
            holdout_n=data["holdout_n"],
            holdout_conversions=data["holdout_conversions"],
            exposed_rate=data.get("exposed_rate", 0.0),
            holdout_rate=data.get("holdout_rate", 0.0),
            lift_pct=data.get("lift_pct", 0.0),
            confidence_note=data.get("confidence_note", ""),
            abstain_reason=data.get("abstain_reason"),
        )


@dataclass
class SpendRecord:
    campaign_id: str
    channel: str
    amount_usd: float
    recorded_at: date

    def to_dict(self) -> dict[str, Any]:
        return {
            "campaign_id": self.campaign_id,
            "channel": self.channel,
            "amount_usd": self.amount_usd,
            "recorded_at": self.recorded_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SpendRecord":
        return cls(
            campaign_id=data["campaign_id"],
            channel=data["channel"],
            amount_usd=data["amount_usd"],
            recorded_at=date.fromisoformat(data["recorded_at"]),
        )


@dataclass
class Alert:
    kind: str
    severity: str  # high | medium | low
    message: str
    campaign_id: str | None = None
    key: str = ""
    fired_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "severity": self.severity,
            "message": self.message,
            "campaign_id": self.campaign_id,
            "key": self.key,
            "fired_at": self.fired_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Alert":
        return cls(
            kind=data["kind"],
            severity=data["severity"],
            message=data["message"],
            campaign_id=data.get("campaign_id"),
            key=data.get("key", ""),
            fired_at=data.get("fired_at"),
        )


@dataclass
class CampaignBook:
    customers: list[Customer] = field(default_factory=list)
    segments: list[AudienceSegment] = field(default_factory=list)
    campaigns: list[Campaign] = field(default_factory=list)
    allocations: list[ChannelAllocation] = field(default_factory=list)
    briefs: list[CreativeBrief] = field(default_factory=list)
    checklists: list[LaunchChecklist] = field(default_factory=list)
    lift_reports: list[LiftReport] = field(default_factory=list)
    spend: list[SpendRecord] = field(default_factory=list)
    alerts_state: dict[str, str] = field(default_factory=dict)

    def customer_by_id(self, customer_id: str) -> Customer | None:
        for customer in self.customers:
            if customer.customer_id == customer_id:
                return customer
        return None

    def segment_by_id(self, segment_id: str) -> AudienceSegment | None:
        for segment in self.segments:
            if segment.segment_id == segment_id:
                return segment
        return None

    def campaign_by_id(self, campaign_id: str) -> Campaign | None:
        for campaign in self.campaigns:
            if campaign.campaign_id == campaign_id:
                return campaign
        return None

    def brief_for(self, campaign_id: str) -> CreativeBrief | None:
        for brief in self.briefs:
            if brief.campaign_id == campaign_id:
                return brief
        return None

    def checklist_for(self, campaign_id: str) -> LaunchChecklist | None:
        for checklist in self.checklists:
            if checklist.campaign_id == campaign_id:
                return checklist
        return None

    def lift_for(self, campaign_id: str) -> LiftReport | None:
        for report in self.lift_reports:
            if report.campaign_id == campaign_id:
                return report
        return None

    def allocations_for(self, campaign_id: str) -> list[ChannelAllocation]:
        return [a for a in self.allocations if a.campaign_id == campaign_id]

    def spend_for(self, campaign_id: str) -> float:
        return sum(
            s.amount_usd for s in self.spend if s.campaign_id == campaign_id
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "customers": [c.to_dict() for c in self.customers],
            "segments": [s.to_dict() for s in self.segments],
            "campaigns": [c.to_dict() for c in self.campaigns],
            "allocations": [a.to_dict() for a in self.allocations],
            "briefs": [b.to_dict() for b in self.briefs],
            "checklists": [c.to_dict() for c in self.checklists],
            "lift_reports": [r.to_dict() for r in self.lift_reports],
            "spend": [s.to_dict() for s in self.spend],
            "alerts_state": dict(self.alerts_state),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CampaignBook":
        return cls(
            customers=[
                Customer.from_dict(c) for c in data.get("customers", [])
            ],
            segments=[
                AudienceSegment.from_dict(s)
                for s in data.get("segments", [])
            ],
            campaigns=[
                Campaign.from_dict(c) for c in data.get("campaigns", [])
            ],
            allocations=[
                ChannelAllocation.from_dict(a)
                for a in data.get("allocations", [])
            ],
            briefs=[
                CreativeBrief.from_dict(b) for b in data.get("briefs", [])
            ],
            checklists=[
                LaunchChecklist.from_dict(c)
                for c in data.get("checklists", [])
            ],
            lift_reports=[
                LiftReport.from_dict(r)
                for r in data.get("lift_reports", [])
            ],
            spend=[
                SpendRecord.from_dict(s) for s in data.get("spend", [])
            ],
            alerts_state=dict(data.get("alerts_state", {})),
        )
