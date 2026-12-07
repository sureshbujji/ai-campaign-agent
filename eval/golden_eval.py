"""Golden eval for ai-campaign-agent: hand-computed expectations.

Run: PYTHONPATH=src python3 eval/golden_eval.py
Every check is named and asserts a value computed by hand here, not by
re-running the code under test.
"""

from __future__ import annotations

import json
import sys
import tempfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from campaignagent import alerts as alerts_mod  # noqa: E402
from campaignagent import approval  # noqa: E402
from campaignagent import checklist as checklist_mod  # noqa: E402
from campaignagent.allocation import allocate_budget  # noqa: E402
from campaignagent.briefs import generate_brief  # noqa: E402
from campaignagent.config import Config  # noqa: E402
from campaignagent.demo import run_demo  # noqa: E402
from campaignagent.engine import CampaignEngine  # noqa: E402
from campaignagent.intake import (  # noqa: E402
    ingest_campaigns,
    parse_campaigns_file,
    parse_customers_file,
)
from campaignagent.lift import measure_lift  # noqa: E402
from campaignagent.models import Campaign, CampaignBook, Customer  # noqa: E402
from campaignagent.providers import FakeProvider  # noqa: E402
from campaignagent.segmentation import assign_segment, segment_customers  # noqa: E402

PASSED = 0
FAILED = 0
FAILURES: list[str] = []


def check(name: str, actual, expected) -> None:
    global PASSED, FAILED
    if actual == expected:
        PASSED += 1
    else:
        FAILED += 1
        FAILURES.append(f"{name}: expected {expected!r}, got {actual!r}")


def check_raises(name: str, fn, fragment: str) -> None:
    global PASSED, FAILED
    try:
        fn()
    except ValueError as exc:
        if fragment in str(exc):
            PASSED += 1
        else:
            FAILED += 1
            FAILURES.append(
                f"{name}: error {exc!r} does not contain {fragment!r}"
            )
        return
    FAILED += 1
    FAILURES.append(f"{name}: expected ValueError containing {fragment!r}")


def _customers() -> list[Customer]:
    return [
        Customer("C1", "a@example.com", "Fremont, CA", 10, 8, 1500.0, "home"),
        Customer("C2", "b@example.com", "Fremont, CA", 20, 6, 1000.0, "home"),
        Customer("C3", "c@example.com", "Fremont, CA", 5, 10, 2500.0, "apparel"),
        Customer("C4", "d@example.com", "Fremont, CA", 50, 5, 500.0, "grocery"),
        Customer("C5", "e@example.com", "Fremont, CA", 80, 4, 300.0, "home"),
        Customer("C6", "f@example.com", "Fremont, CA", 10, 1, 50.0, "beauty"),
        Customer("C7", "g@example.com", "Fremont, CA", 200, 3, 400.0, "electronics"),
        Customer("C8", "h@example.com", "Fremont, CA", 100, 2, 100.0, "grocery"),
    ]


def _campaign(**overrides) -> Campaign:
    spec = {
        "campaign_id": "CMP-T-001",
        "name": "Spring Home Refresh",
        "audience_segment_id": "champions",
        "objective": "drive_repeat_purchase",
        "budget_usd": 12000.0,
        "approver": "Maya Okafor",
        "start_date": date(2026, 12, 7),
        "end_date": date(2027, 1, 31),
        "holdout_pct": 10.0,
        "holdout_customers": 100,
    }
    spec.update(overrides)
    return Campaign(**spec)


def main() -> int:
    # -- segmentation (hand-computed over 8 customers) ----------------
    customers = _customers()
    check("assign champions", assign_segment(customers[0]), "champions")
    check("assign loyalists", assign_segment(customers[3]), "loyalists")
    check("assign new", assign_segment(customers[5]), "new")
    check("assign at_risk", assign_segment(customers[6]), "at_risk")
    check("assign browsers", assign_segment(customers[7]), "browsers")

    segments = segment_customers(customers, min_segment_customers=2)
    by_id = {s.segment_id: s for s in segments}
    check("champions size", by_id["champions"].size, 3)
    check("champions profiled", by_id["champions"].status, "profiled")
    check("champions avg spend", by_id["champions"].avg_spend_12m, 1666.67)
    check("champions avg purchases", by_id["champions"].avg_purchases_12m, 8.0)
    check("champions top category", by_id["champions"].top_category, "home")
    check("loyalists size", by_id["loyalists"].size, 2)
    check("loyalists avg spend", by_id["loyalists"].avg_spend_12m, 400.0)
    check("loyalists avg purchases", by_id["loyalists"].avg_purchases_12m, 4.5)
    check("new insufficient_data", by_id["new"].status, "insufficient_data")
    check("vip size 0", by_id["vip"].size, 0)
    check("vip insufficient_data", by_id["vip"].status, "insufficient_data")

    # -- allocation (champions, $12,000: 35/25/20/8/12 shares) --------
    allocs = allocate_budget("CMP-T-001", "champions", 12000.0)
    by_channel = {a.channel: a.amount_usd for a in allocs}
    check("alloc email", by_channel["email"], 4200.0)
    check("alloc social", by_channel["social"], 3000.0)
    check("alloc search", by_channel["search"], 2400.0)
    check("alloc display", by_channel["display"], 960.0)
    check("alloc influencer", by_channel["influencer"], 1440.0)
    check(
        "alloc total == budget",
        round(sum(by_channel.values()), 2),
        12000.0,
    )
    # Minimum-spend floor: $300 champions — display ($24) and influencer
    # ($36) fall below the $50 floor and are redistributed over the
    # survivors (weights 0.35/0.25/0.20 of 0.80).
    small = allocate_budget("CMP-T-001", "champions", 300.0)
    small_by = {a.channel: a.amount_usd for a in small}
    check("floor email", small_by["email"], 131.25)
    check("floor social", small_by["social"], 93.75)
    check("floor search", small_by["search"], 75.0)
    check("floor display excluded", small_by["display"], 0.0)
    check("floor influencer excluded", small_by["influencer"], 0.0)
    check(
        "floor total == budget",
        round(sum(small_by.values()), 2),
        300.0,
    )
    check_raises(
        "alloc unknown segment",
        lambda: allocate_budget("CMP-T-001", "nope", 1000.0),
        "unknown segment",
    )

    # -- briefs ---------------------------------------------------------
    provider = FakeProvider()
    brief = generate_brief(
        _campaign(), by_id["champions"], provider
    )
    check("brief tone", brief.tone, "warm")
    check("brief cta", brief.cta, "Shop the new collection")
    check("brief headlines", len(brief.headlines), 3)
    check("brief compliance notes", len(brief.compliance_notes), 5)
    check(
        "brief holdout note",
        any("Holdout customers must never be targeted" in n for n in brief.compliance_notes),
        True,
    )
    check_raises(
        "brief refused: insufficient audience",
        lambda: generate_brief(_campaign(), by_id["new"], provider),
        "no approved audience",
    )
    check_raises(
        "brief refused: no budget",
        lambda: generate_brief(
            _campaign(budget_usd=0.0), by_id["champions"], provider
        ),
        "no approved budget",
    )

    # -- checklist ------------------------------------------------------
    cl = checklist_mod.new_checklist("CMP-T-001")
    check_raises(
        "checklist out of order",
        lambda: checklist_mod.complete_item(cl, "budget_approved", date(2026, 12, 5)),
        "must be completed first",
    )
    checklist_mod.complete_item(cl, "audience_locked", date(2026, 12, 5))
    checklist_mod.complete_item(cl, "budget_approved", date(2026, 12, 5))
    check("checklist not ready", cl.is_ready(), False)
    check("checklist pending", cl.pending(), ["brief_approved", "tracking_configured", "legal_review"])

    # -- lift -----------------------------------------------------------
    report = measure_lift(_campaign(), 1000, 80, 5)
    check("lift exposed rate", report.exposed_rate, 0.08)
    check("lift holdout rate", report.holdout_rate, 0.05)
    check("lift pct", report.lift_pct, 60.0)
    check("lift reliable", "reliable" in report.confidence_note, True)
    small_holdout = measure_lift(_campaign(holdout_customers=50), 500, 40, 2)
    check("lift abstains small holdout", small_holdout.abstain_reason is not None, True)
    check("lift abstains lift 0", small_holdout.lift_pct, 0.0)
    zero_holdout = measure_lift(_campaign(), 1000, 80, 0)
    check("lift abstains zero holdout conv", zero_holdout.abstain_reason is not None, True)
    check_raises(
        "lift conversions exceed exposed",
        lambda: measure_lift(_campaign(), 100, 101, 5),
        "exposed_conversions",
    )

    # -- approval gate --------------------------------------------------
    book_campaigns = [_campaign()]
    check_raises(
        "approve draft refused",
        lambda: approval.approve_campaign(
            book_campaigns, "CMP-T-001", "Maya Okafor", date(2026, 12, 5)
        ),
        "not staged",
    )
    approval.stage_campaign(book_campaigns, "CMP-T-001", date(2026, 12, 5))
    check_raises(
        "approve wrong approver",
        lambda: approval.approve_campaign(
            book_campaigns, "CMP-T-001", "Tom Reyes", date(2026, 12, 5)
        ),
        "not the campaign's named approver",
    )
    approval.approve_campaign(
        book_campaigns, "CMP-T-001", "Maya Okafor", date(2026, 12, 5)
    )
    check("approved status", book_campaigns[0].status, "approved")
    check_raises(
        "re-approval refused",
        lambda: approval.approve_campaign(
            book_campaigns, "CMP-T-001", "Maya Okafor", date(2026, 12, 5)
        ),
        "already approved",
    )
    check_raises(
        "launch incomplete checklist refused",
        lambda: approval.launch_campaign(
            book_campaigns, "CMP-T-001", cl, date(2026, 12, 5)
        ),
        "checklist incomplete",
    )
    check_raises(
        "spend on staged refused",
        lambda: approval.record_spend(
            [_campaign()], "CMP-T-001", 100.0
        ),
        "spend requires an approved campaign",
    )

    # -- intake ---------------------------------------------------------
    with tempfile.TemporaryDirectory() as tmp:
        bad = Path(tmp) / "bad.jsonl"
        bad.write_text(
            '{"customer_id": "C1", "email": "not-an-email", "region": "X", '
            '"last_purchase_days_ago": 1, "purchases_12m": 1, '
            '"spend_12m": 10.0, "category_affinity": "home"}\n',
            encoding="utf-8",
        )
        check_raises(
            "intake bad email names line+field",
            lambda: parse_customers_file(bad),
            "line 1: field 'email'",
        )
        dup = Path(tmp) / "dup.jsonl"
        dup.write_text(
            '{"campaign_id": "CMP-1", "name": "A", "audience_segment_id": "champions", '
            '"objective": "win_back", "budget_usd": 100.0, "approver": "Maya Okafor", '
            '"start_date": "2026-12-07", "end_date": "2026-12-31", "holdout_pct": 10.0}\n'
            '{"campaign_id": "CMP-1", "name": "B", "audience_segment_id": "champions", '
            '"objective": "win_back", "budget_usd": 100.0, "approver": "Maya Okafor", '
            '"start_date": "2026-12-07", "end_date": "2026-12-31", "holdout_pct": 10.0}\n',
            encoding="utf-8",
        )
        check_raises(
            "intake duplicate campaign id",
            lambda: parse_campaigns_file(dup),
            "line 2: duplicate campaign_id",
        )
        bad_obj = Path(tmp) / "bad_obj.jsonl"
        bad_obj.write_text(
            '{"campaign_id": "CMP-2", "name": "A", "audience_segment_id": "champions", '
            '"objective": "spam_everyone", "budget_usd": 100.0, "approver": "Maya Okafor", '
            '"start_date": "2026-12-07", "end_date": "2026-12-31", "holdout_pct": 10.0}\n',
            encoding="utf-8",
        )
        check_raises(
            "intake bad objective",
            lambda: parse_campaigns_file(bad_obj),
            "field 'objective'",
        )
        check_raises(
            "intake unknown segment refused",
            lambda: ingest_campaigns(
                [], parse_campaigns_file(bad_obj.with_name("ok.jsonl"))
                if False else [_campaign(audience_segment_id="ghost")],
                {"champions"},
            ),
            "unknown audience segment",
        )

    # -- alerts ---------------------------------------------------------
    with tempfile.TemporaryDirectory() as tmp:
        config = Config.from_env(data_dir=tmp)
        engine = CampaignEngine(config)
        engine.add_customers(customers)
        engine.segment()
        campaign = _campaign()
        engine.add_campaigns([campaign])
        engine.stage("CMP-T-001", today=date(2026, 11, 27))
        engine.approve("CMP-T-001", "Maya Okafor", today=date(2026, 12, 5))
        engine.record_spend("CMP-T-001", "email", 10800.0, today=date(2026, 12, 5))
        fired = engine.run_alerts(today=date(2026, 12, 5))
        kinds = sorted(a.kind for a in fired)
        check("alert budget utilisation fires", "budget_utilisation" in kinds, True)
        fired_again = engine.run_alerts(today=date(2026, 12, 5))
        check("alert cooldown suppresses re-fire", len(fired_again), 0)

    # -- demo aggregates ------------------------------------------------
    with tempfile.TemporaryDirectory() as tmp:
        config = Config.from_env(data_dir=tmp)
        engine = CampaignEngine(config)
        report_demo = run_demo(engine)
        check("demo customers", report_demo["customers"], 2392)
        check("demo champions", report_demo["segments"]["champions"]["size"], 400)
        check("demo vip", report_demo["segments"]["vip"]["size"], 12)
        check("demo vip insufficient", report_demo["segments"]["vip"]["status"], "insufficient_data")
        check("demo campaigns", report_demo["campaigns"], 4)
        check("demo CMP-001 allocation", report_demo["allocations"]["CMP-001"], 12000.0)
        check("demo CMP-001 lift", report_demo["lift_001"]["lift_pct"], 33.33)
        check("demo CMP-003 lift", report_demo["lift_003"]["lift_pct"], -28.57)
        check("demo CMP-004 abstains", report_demo["lift_004"]["abstain_reason"] is not None, True)
        check("demo launched", report_demo["launched"], "CMP-001")
        check("demo alerts", report_demo["alerts_fired"], 5)
        check(
            "demo alert kinds",
            report_demo["alert_kinds"],
            ["budget_utilisation", "launch_backlog", "low_holdout_size", "underperforming_lift"],
        )
        check("demo refused count", len(report_demo["refused"]), 6)

    print(f"golden eval: {PASSED} passed, {FAILED} failed")
    for failure in FAILURES:
        print(f"  FAIL: {failure}")
    return 0 if FAILED == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
