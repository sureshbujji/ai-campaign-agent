import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from campaignagent.config import Config
from campaignagent.engine import CampaignEngine
from campaignagent.models import Campaign, Customer

TODAY = date(2026, 12, 5)


def _customers():
    customers = []
    for i in range(35):
        customers.append(
            Customer(f"C-CH-{i}", f"ch{i}@example.com", "Fremont, CA",
                     10, 8, 1500.0, "home")
        )
    for i in range(40):
        customers.append(
            Customer(f"C-LO-{i}", f"lo{i}@example.com", "Fremont, CA",
                     50, 5, 500.0, "grocery")
        )
    return customers


def _campaign(**overrides):
    spec = {
        "campaign_id": "CMP-1",
        "name": "Spring",
        "audience_segment_id": "champions",
        "objective": "drive_repeat_purchase",
        "budget_usd": 12000.0,
        "approver": "Maya Okafor",
        "start_date": date(2026, 12, 7),
        "end_date": date(2027, 1, 31),
        "holdout_pct": 10.0,
    }
    spec.update(overrides)
    return Campaign(**spec)


class TestEngine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.engine = CampaignEngine(Config.from_env(data_dir=self.tmp.name))

    def tearDown(self):
        self.tmp.cleanup()

    def test_ingest_and_segment(self):
        self.engine.add_customers(_customers())
        segments = self.engine.segment()
        by_id = {s.segment_id: s for s in segments}
        self.assertEqual(by_id["champions"].size, 35)
        self.assertEqual(by_id["champions"].status, "profiled")
        self.assertEqual(by_id["loyalists"].size, 40)
        self.assertEqual(by_id["vip"].status, "insufficient_data")

    def test_campaign_holdout_fixed_at_creation(self):
        self.engine.add_customers(_customers())
        self.engine.segment()
        self.engine.add_campaigns([_campaign()])
        campaign = self.engine.book.campaign_by_id("CMP-1")
        # 10% of 35 champions = 3.5, which rounds to 4.
        self.assertEqual(campaign.holdout_customers, 4)

    def test_campaign_unknown_segment_refused(self):
        self.engine.add_customers(_customers())
        self.engine.segment()
        with self.assertRaisesRegex(ValueError, "unknown audience segment"):
            self.engine.add_campaigns([_campaign(audience_segment_id="ghost")])

    def test_allocate_total_equals_budget(self):
        self.engine.add_customers(_customers())
        self.engine.segment()
        self.engine.add_campaigns([_campaign()])
        allocs = self.engine.allocate("CMP-1")
        self.assertEqual(
            round(sum(a.amount_usd for a in allocs), 2), 12000.0
        )

    def test_brief_and_approve_brief(self):
        self.engine.add_customers(_customers())
        self.engine.segment()
        self.engine.add_campaigns([_campaign()])
        brief = self.engine.brief("CMP-1")
        self.assertEqual(brief.status, "draft")
        approved = self.engine.approve_brief("CMP-1")
        self.assertEqual(approved.status, "approved")
        with self.assertRaisesRegex(ValueError, "already approved"):
            self.engine.approve_brief("CMP-1")

    def test_checklist_flow_blocks_brief_approved(self):
        self.engine.add_customers(_customers())
        self.engine.segment()
        self.engine.add_campaigns([_campaign()])
        self.engine.brief("CMP-1")
        self.engine.complete_checklist_item("CMP-1", "audience_locked", TODAY)
        self.engine.complete_checklist_item("CMP-1", "budget_approved", TODAY)
        with self.assertRaisesRegex(ValueError, "not approved"):
            self.engine.complete_checklist_item("CMP-1", "brief_approved", TODAY)
        self.engine.approve_brief("CMP-1")
        self.engine.complete_checklist_item("CMP-1", "brief_approved", TODAY)

    def test_full_gate_flow(self):
        self.engine.add_customers(_customers())
        self.engine.segment()
        self.engine.add_campaigns([_campaign()])
        self.engine.allocate("CMP-1")
        self.engine.brief("CMP-1")
        self.engine.approve_brief("CMP-1")
        for key in ("audience_locked", "budget_approved", "brief_approved",
                    "tracking_configured", "legal_review"):
            self.engine.complete_checklist_item("CMP-1", key, TODAY)
        with self.assertRaisesRegex(ValueError, "approval"):
            self.engine.launch("CMP-1", TODAY)
        self.engine.stage("CMP-1", TODAY)
        with self.assertRaisesRegex(ValueError, "named approver"):
            self.engine.approve("CMP-1", "Tom Reyes", TODAY)
        self.engine.approve("CMP-1", "Maya Okafor", TODAY)
        launched = self.engine.launch("CMP-1", TODAY)
        self.assertEqual(launched.status, "launched")

    def test_spend_only_after_approval(self):
        self.engine.add_customers(_customers())
        self.engine.segment()
        self.engine.add_campaigns([_campaign()])
        with self.assertRaisesRegex(ValueError, "spend requires"):
            self.engine.record_spend("CMP-1", "email", 100.0, TODAY)
        self.engine.stage("CMP-1", TODAY)
        self.engine.approve("CMP-1", "Maya Okafor", TODAY)
        record = self.engine.record_spend("CMP-1", "email", 100.0, TODAY)
        self.assertEqual(record.amount_usd, 100.0)
        self.assertEqual(self.engine.book.spend_for("CMP-1"), 100.0)

    def test_spend_unknown_channel_refused(self):
        self.engine.add_customers(_customers())
        self.engine.segment()
        self.engine.add_campaigns([_campaign()])
        self.engine.stage("CMP-1", TODAY)
        self.engine.approve("CMP-1", "Maya Okafor", TODAY)
        with self.assertRaisesRegex(ValueError, "unknown channel"):
            self.engine.record_spend("CMP-1", "carrier_pigeon", 100.0, TODAY)

    def test_lift_uses_fixed_holdout(self):
        self.engine.add_customers(_customers())
        self.engine.segment()
        self.engine.add_campaigns([_campaign()])
        campaign = self.engine.book.campaign_by_id("CMP-1")
        # Holdout is 4 customers; lift must abstain (below 100).
        report = self.engine.record_lift("CMP-1", 31, 3, 0)
        self.assertIsNotNone(report.abstain_reason)
        self.assertEqual(report.holdout_n, campaign.holdout_customers)

    def test_lift_exposed_beyond_audience_refused(self):
        self.engine.add_customers(_customers())
        self.engine.segment()
        self.engine.add_campaigns([_campaign()])
        with self.assertRaisesRegex(ValueError, "exceeds the exposed audience"):
            self.engine.record_lift("CMP-1", 32, 3, 0)

    def test_persistence_across_engines(self):
        self.engine.add_customers(_customers())
        engine2 = CampaignEngine(Config.from_env(data_dir=self.tmp.name))
        self.assertEqual(len(engine2.book.customers), 75)

    def test_audit_log_written(self):
        self.engine.add_customers(_customers())
        entries = self.engine.audit.read_all()
        self.assertTrue(any(e["action"] == "ingest_customers" for e in entries))

    def test_stats(self):
        self.engine.add_customers(_customers())
        self.engine.segment()
        self.engine.add_campaigns([_campaign()])
        stats = self.engine.stats()
        self.assertEqual(stats["customers"], 75)
        self.assertEqual(stats["campaigns"], 1)
        self.assertEqual(stats["total_budget_usd"], 12000.0)
        self.assertEqual(stats["campaigns_by_status"]["draft"], 1)

    def test_ingest_from_file(self):
        path = Path(self.tmp.name) / "customers.jsonl"
        path.write_text(
            "\n".join(
                json.dumps({
                    "customer_id": f"C-{i}",
                    "email": f"c{i}@example.com",
                    "region": "Fremont, CA",
                    "last_purchase_days_ago": 10,
                    "purchases_12m": 8,
                    "spend_12m": 1500.0,
                    "category_affinity": "home",
                })
                for i in range(3)
            ),
            encoding="utf-8",
        )
        customers = self.engine.ingest_customers(path)
        self.assertEqual(len(customers), 3)


if __name__ == "__main__":
    unittest.main()
