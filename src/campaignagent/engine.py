"""Orchestration: intake -> segmentation -> allocation -> brief ->
checklist -> approval gate -> launch -> spend -> lift measurement,
with alerts, stats, persistence and audit.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from . import approval
from .alerts import run_alerts
from .allocation import allocate_budget
from .briefs import generate_brief
from .checklist import complete_item as _complete_item
from .checklist import new_checklist
from .config import Config
from .intake import (
    ingest_campaigns,
    ingest_customers,
    parse_campaigns_file,
    parse_customers_file,
)
from .lift import measure_lift
from .models import (
    CHANNELS,
    Alert,
    AudienceSegment,
    Campaign,
    CampaignBook,
    ChannelAllocation,
    CreativeBrief,
    Customer,
    LaunchChecklist,
    LiftReport,
    SpendRecord,
)
from .providers import get_provider
from .segmentation import segment_customers
from .store import AuditLog, JsonStore


class CampaignEngine:
    """Owns the book, its persistence, and every workflow step."""

    def __init__(self, config: Config) -> None:
        self.config = config
        self.data_dir = Path(config.data_dir)
        self.store = JsonStore(self.data_dir / "book.json")
        self.audit = AuditLog(self.data_dir / "audit.jsonl")
        raw = self.store.load(None)
        self.book = CampaignBook.from_dict(raw) if raw is not None else CampaignBook()

    def save(self) -> None:
        self.store.save(self.book.to_dict())

    def _audit(self, action: str, **fields: Any) -> None:
        self.audit.append({"action": action, **fields})

    # -- intake ------------------------------------------------------
    def ingest_customers(self, path: str | Path) -> list[Customer]:
        customers = parse_customers_file(path)
        ingest_customers(self.book.customers, customers)
        self.save()
        self._audit(
            "ingest_customers",
            count=len(customers),
            ids=[c.customer_id for c in customers],
        )
        return customers

    def add_customers(self, customers: list[Customer]) -> list[Customer]:
        ingest_customers(self.book.customers, customers)
        self.save()
        self._audit(
            "ingest_customers",
            count=len(customers),
            ids=[c.customer_id for c in customers],
        )
        return customers

    def ingest_campaigns(self, path: str | Path) -> list[Campaign]:
        campaigns = parse_campaigns_file(path)
        return self.add_campaigns(campaigns)

    def add_campaigns(self, campaigns: list[Campaign]) -> list[Campaign]:
        known = {s.segment_id for s in self.book.segments}
        ingest_campaigns(self.book.campaigns, campaigns, known)
        for campaign in campaigns:
            self._fix_holdout(campaign)
        self.save()
        self._audit(
            "ingest_campaigns",
            count=len(campaigns),
            ids=[c.campaign_id for c in campaigns],
        )
        return campaigns

    def _fix_holdout(self, campaign: Campaign) -> None:
        """Fix the holdout at creation from the segment size.

        The holdout is ``holdout_pct`` of the segment, fixed once here
        and never changed afterwards.
        """
        segment = self.book.segment_by_id(campaign.audience_segment_id)
        if segment is None:
            raise ValueError(
                f"campaign {campaign.campaign_id!r} names unknown "
                f"audience segment {campaign.audience_segment_id!r}"
            )
        campaign.holdout_customers = int(
            round(segment.size * campaign.holdout_pct / 100)
        )

    # -- segmentation ------------------------------------------------
    def segment(self) -> list[AudienceSegment]:
        segments = segment_customers(
            self.book.customers, self.config.min_segment_customers
        )
        self.book.segments = segments
        self.save()
        self._audit(
            "segment",
            total_customers=len(self.book.customers),
            profiled=sum(
                1 for s in segments if s.status == "profiled"
            ),
            insufficient_data=[
                s.segment_id for s in segments if s.status == "insufficient_data"
            ],
        )
        return segments

    # -- allocation --------------------------------------------------
    def allocate(self, campaign_id: str) -> list[ChannelAllocation]:
        campaign = self._campaign(campaign_id)
        allocations = allocate_budget(
            campaign.campaign_id,
            campaign.audience_segment_id,
            campaign.budget_usd,
            self.config.min_channel_spend_usd,
        )
        self.book.allocations = [
            a
            for a in self.book.allocations
            if a.campaign_id != campaign_id
        ] + allocations
        self.save()
        self._audit(
            "allocate",
            campaign_id=campaign_id,
            total_usd=round(
                sum(a.amount_usd for a in allocations), 2
            ),
        )
        return allocations

    # -- creative brief ----------------------------------------------
    def brief(self, campaign_id: str) -> CreativeBrief:
        campaign = self._campaign(campaign_id)
        segment = self.book.segment_by_id(campaign.audience_segment_id)
        provider = get_provider(self.config)
        brief = generate_brief(campaign, segment, provider)
        existing = self.book.brief_for(campaign_id)
        if existing is not None:
            self.book.briefs.remove(existing)
        self.book.briefs.append(brief)
        self.save()
        self._audit("brief", campaign_id=campaign_id, tone=brief.tone)
        return brief

    def approve_brief(self, campaign_id: str) -> CreativeBrief:
        brief = self.book.brief_for(campaign_id)
        if brief is None:
            raise ValueError(
                f"campaign {campaign_id} has no creative brief to approve"
            )
        if brief.status == "approved":
            raise ValueError(
                f"brief for campaign {campaign_id} is already approved"
            )
        brief.status = "approved"
        self.save()
        self._audit("approve_brief", campaign_id=campaign_id)
        return brief

    # -- checklist ---------------------------------------------------
    def checklist(self, campaign_id: str) -> LaunchChecklist:
        self._campaign(campaign_id)
        checklist = self.book.checklist_for(campaign_id)
        if checklist is None:
            checklist = new_checklist(campaign_id)
            self.book.checklists.append(checklist)
            self.save()
            self._audit("checklist_created", campaign_id=campaign_id)
        return checklist

    def complete_checklist_item(
        self, campaign_id: str, key: str, today: date | None = None
    ) -> LaunchChecklist:
        today = today or date.today()
        checklist = self.checklist(campaign_id)
        if key == "audience_locked":
            campaign = self._campaign(campaign_id)
            segment = self.book.segment_by_id(campaign.audience_segment_id)
            if segment is None or segment.status != "profiled":
                raise ValueError(
                    "cannot lock audience: segment "
                    f"{campaign.audience_segment_id!r} is not profiled"
                )
        if key == "brief_approved":
            brief = self.book.brief_for(campaign_id)
            if brief is None or brief.status != "approved":
                raise ValueError(
                    "cannot complete brief_approved: the creative brief "
                    f"for campaign {campaign_id} is not approved"
                )
        _complete_item(checklist, key, today)
        self.save()
        self._audit(
            "checklist_item", campaign_id=campaign_id, item=key
        )
        return checklist

    # -- approval gate -----------------------------------------------
    def stage(self, campaign_id: str, today: date | None = None) -> Campaign:
        today = today or date.today()
        campaign = approval.stage_campaign(
            self.book.campaigns, campaign_id, today
        )
        self.save()
        self._audit("stage", campaign_id=campaign_id)
        return campaign

    def approve(
        self, campaign_id: str, approver: str, today: date | None = None
    ) -> Campaign:
        today = today or date.today()
        campaign = approval.approve_campaign(
            self.book.campaigns, campaign_id, approver, today
        )
        self.save()
        self._audit(
            "approve", campaign_id=campaign_id, approver=approver
        )
        return campaign

    def reject(
        self,
        campaign_id: str,
        approver: str,
        reason: str,
        today: date | None = None,
    ) -> Campaign:
        today = today or date.today()
        campaign = approval.reject_campaign(
            self.book.campaigns, campaign_id, approver, reason, today
        )
        self.save()
        self._audit(
            "reject", campaign_id=campaign_id, approver=approver, reason=reason
        )
        return campaign

    def launch(
        self, campaign_id: str, today: date | None = None
    ) -> Campaign:
        today = today or date.today()
        checklist = self.book.checklist_for(campaign_id)
        campaign = approval.launch_campaign(
            self.book.campaigns, campaign_id, checklist, today
        )
        self.save()
        self._audit("launch", campaign_id=campaign_id)
        return campaign

    # -- spend ---------------------------------------------------------
    def record_spend(
        self,
        campaign_id: str,
        channel: str,
        amount_usd: float,
        today: date | None = None,
    ) -> SpendRecord:
        today = today or date.today()
        if channel not in CHANNELS:
            raise ValueError(
                f"unknown channel {channel!r}: must be one of "
                f"{', '.join(CHANNELS)}"
            )
        approval.record_spend(self.book.campaigns, campaign_id, amount_usd)
        record = SpendRecord(
            campaign_id=campaign_id,
            channel=channel,
            amount_usd=amount_usd,
            recorded_at=today,
        )
        self.book.spend.append(record)
        self.save()
        self._audit(
            "spend",
            campaign_id=campaign_id,
            channel=channel,
            amount_usd=amount_usd,
        )
        return record

    # -- lift ----------------------------------------------------------
    def record_lift(
        self,
        campaign_id: str,
        exposed_n: int,
        exposed_conversions: int,
        holdout_conversions: int,
    ) -> LiftReport:
        campaign = self._campaign(campaign_id)
        segment = self.book.segment_by_id(campaign.audience_segment_id)
        if segment is not None and exposed_n > max(
            0, segment.size - campaign.holdout_customers
        ):
            raise ValueError(
                f"exposed_n {exposed_n} exceeds the exposed audience "
                f"({segment.size - campaign.holdout_customers} customers "
                f"after the fixed holdout of "
                f"{campaign.holdout_customers})"
            )
        report = measure_lift(
            campaign,
            exposed_n,
            exposed_conversions,
            holdout_conversions,
            self.config.min_holdout_customers,
        )
        existing = self.book.lift_for(campaign_id)
        if existing is not None:
            self.book.lift_reports.remove(existing)
        self.book.lift_reports.append(report)
        self.save()
        self._audit(
            "lift",
            campaign_id=campaign_id,
            lift_pct=report.lift_pct,
            abstain_reason=report.abstain_reason,
        )
        return report

    # -- alerts / stats ------------------------------------------------
    def run_alerts(
        self,
        today: date | None = None,
        now: datetime | None = None,
    ) -> list[Alert]:
        fired = run_alerts(self.book, self.config, today=today, now=now)
        if fired:
            self.save()
            for alert in fired:
                self._audit(
                    "alert",
                    kind=alert.kind,
                    campaign_id=alert.campaign_id,
                    message=alert.message,
                )
        return fired

    def stats(self) -> dict[str, Any]:
        return {
            "customers": len(self.book.customers),
            "segments": len(self.book.segments),
            "segments_profiled": sum(
                1 for s in self.book.segments if s.status == "profiled"
            ),
            "campaigns": len(self.book.campaigns),
            "campaigns_by_status": {
                status: sum(
                    1 for c in self.book.campaigns if c.status == status
                )
                for status in (
                    "draft",
                    "staged",
                    "approved",
                    "launched",
                    "rejected",
                )
            },
            "total_budget_usd": round(
                sum(c.budget_usd for c in self.book.campaigns), 2
            ),
            "total_spend_usd": round(
                sum(s.amount_usd for s in self.book.spend), 2
            ),
            "briefs": len(self.book.briefs),
            "launch_ready": sum(
                1
                for cl in self.book.checklists
                if cl.is_ready()
            ),
            "audit_entries": self.audit.count(),
        }

    def summarize(self) -> str:
        stats = self.stats()
        lines = [
            f"Customers: {stats['customers']} · Segments: "
            f"{stats['segments']} ({stats['segments_profiled']} profiled) · "
            f"Campaigns: {stats['campaigns']}",
            f"Total budget: ${stats['total_budget_usd']:,.2f} · "
            f"Total spend: ${stats['total_spend_usd']:,.2f}",
            "Campaigns by status: "
            + ", ".join(
                f"{k} {v}"
                for k, v in stats["campaigns_by_status"].items()
                if v
            ),
            f"Briefs: {stats['briefs']} · Launch-ready: "
            f"{stats['launch_ready']}",
        ]
        return "\n".join(lines)

    def _campaign(self, campaign_id: str) -> Campaign:
        campaign = self.book.campaign_by_id(campaign_id)
        if campaign is None:
            raise ValueError(f"unknown campaign {campaign_id!r}")
        return campaign
