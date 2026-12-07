import unittest
from datetime import date

from campaignagent.models import (
    AudienceSegment,
    Campaign,
    CampaignBook,
    ChannelAllocation,
    ChecklistItem,
    CreativeBrief,
    Customer,
    LaunchChecklist,
    LiftReport,
    SpendRecord,
)


class TestModels(unittest.TestCase):
    def test_customer_roundtrip(self):
        customer = Customer(
            "C1", "a@example.com", "Fremont, CA", 10, 8, 1500.0, "home"
        )
        restored = Customer.from_dict(customer.to_dict())
        self.assertEqual(restored, customer)

    def test_campaign_roundtrip(self):
        campaign = Campaign(
            "CMP-1", "Spring", "champions", "win_back", 8000.0,
            "Maya Okafor", date(2026, 12, 7), date(2027, 1, 15), 10.0,
            status="staged", holdout_customers=150,
            staged_at=date(2026, 11, 27),
        )
        restored = Campaign.from_dict(campaign.to_dict())
        self.assertEqual(restored, campaign)
        self.assertEqual(restored.start_date, date(2026, 12, 7))

    def test_segment_defaults(self):
        segment = AudienceSegment("vip", "VIP Whales")
        self.assertEqual(segment.status, "insufficient_data")
        self.assertIsNone(segment.avg_spend_12m)

    def test_checklist_is_ready(self):
        checklist = LaunchChecklist(
            "CMP-1",
            [ChecklistItem("audience_locked", "Audience", done=True)],
        )
        self.assertTrue(checklist.is_ready())
        self.assertEqual(checklist.pending(), [])

    def test_checklist_pending(self):
        checklist = LaunchChecklist(
            "CMP-1",
            [
                ChecklistItem("audience_locked", "Audience", done=True),
                ChecklistItem("budget_approved", "Budget", done=False),
            ],
        )
        self.assertFalse(checklist.is_ready())
        self.assertEqual(checklist.pending(), ["budget_approved"])

    def test_allocation_roundtrip(self):
        alloc = ChannelAllocation("CMP-1", "email", 4200.0, 0.35, "reason")
        self.assertEqual(
            ChannelAllocation.from_dict(alloc.to_dict()), alloc
        )

    def test_brief_roundtrip(self):
        brief = CreativeBrief(
            "CMP-1", ["H1"], "msg", "cta", "warm",
            ["note"], status="approved", generated_by="fake",
        )
        self.assertEqual(CreativeBrief.from_dict(brief.to_dict()), brief)

    def test_lift_roundtrip(self):
        report = LiftReport("CMP-1", 1000, 80, 100, 5, 0.08, 0.05, 60.0,
                            "reliable")
        self.assertEqual(LiftReport.from_dict(report.to_dict()), report)

    def test_spend_roundtrip(self):
        record = SpendRecord("CMP-1", "email", 100.0, date(2026, 12, 5))
        self.assertEqual(SpendRecord.from_dict(record.to_dict()), record)

    def test_book_lookups(self):
        book = CampaignBook(
            customers=[Customer("C1", "a@example.com", "Fremont, CA", 1, 1, 1.0, "home")],
            campaigns=[Campaign("CMP-1", "N", "champions", "win_back", 1.0,
                                "A", date(2026, 12, 7), date(2026, 12, 31), 10.0)],
        )
        self.assertIsNotNone(book.customer_by_id("C1"))
        self.assertIsNone(book.customer_by_id("nope"))
        self.assertIsNotNone(book.campaign_by_id("CMP-1"))
        self.assertEqual(book.spend_for("CMP-1"), 0)

    def test_book_roundtrip(self):
        book = CampaignBook(
            customers=[Customer("C1", "a@example.com", "Fremont, CA", 1, 1, 1.0, "home")],
            segments=[AudienceSegment("vip", "VIP", size=1)],
        )
        restored = CampaignBook.from_dict(book.to_dict())
        self.assertEqual(len(restored.customers), 1)
        self.assertEqual(restored.segments[0].segment_id, "vip")


if __name__ == "__main__":
    unittest.main()
