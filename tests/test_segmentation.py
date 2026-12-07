import unittest

from campaignagent.models import Customer
from campaignagent.segmentation import assign_segment, segment_customers


def _customer(recency, freq, spend, category="home"):
    return Customer("C1", "a@example.com", "Fremont, CA", recency, freq, spend, category)


class TestSegmentation(unittest.TestCase):
    def test_assign_priority_vip_first(self):
        # Spend >= 5000 is VIP even with champion-like recency/frequency.
        self.assertEqual(assign_segment(_customer(5, 10, 6000.0)), "vip")

    def test_assign_champions(self):
        self.assertEqual(assign_segment(_customer(10, 8, 1500.0)), "champions")

    def test_assign_loyalists(self):
        self.assertEqual(assign_segment(_customer(50, 5, 500.0)), "loyalists")

    def test_assign_new(self):
        self.assertEqual(assign_segment(_customer(10, 1, 50.0)), "new")

    def test_assign_at_risk(self):
        self.assertEqual(assign_segment(_customer(200, 3, 400.0)), "at_risk")

    def test_assign_browsers_fallthrough(self):
        self.assertEqual(assign_segment(_customer(100, 2, 100.0)), "browsers")

    def test_champions_boundary(self):
        # Exactly on the boundary still counts as a champion.
        self.assertEqual(assign_segment(_customer(30, 6, 1000.0)), "champions")
        # One day later, it is a loyalist instead.
        self.assertEqual(assign_segment(_customer(31, 6, 1000.0)), "loyalists")

    def test_segment_sizes_and_profiles(self):
        customers = [
            _customer(10, 8, 1500.0, "home"),
            _customer(20, 6, 1000.0, "home"),
            _customer(5, 10, 2500.0, "apparel"),
            _customer(50, 5, 500.0, "grocery"),
            _customer(80, 4, 300.0, "home"),
        ]
        segments = segment_customers(customers, min_segment_customers=2)
        by_id = {s.segment_id: s for s in segments}
        self.assertEqual(by_id["champions"].size, 3)
        self.assertEqual(by_id["champions"].status, "profiled")
        self.assertEqual(by_id["champions"].avg_spend_12m, 1666.67)
        self.assertEqual(by_id["champions"].avg_purchases_12m, 8.0)
        self.assertEqual(by_id["champions"].top_category, "home")
        self.assertEqual(by_id["loyalists"].size, 2)
        self.assertEqual(by_id["loyalists"].avg_spend_12m, 400.0)

    def test_insufficient_data_abstention(self):
        customers = [_customer(10, 1, 50.0, "beauty")]
        segments = segment_customers(customers, min_segment_customers=30)
        by_id = {s.segment_id: s for s in segments}
        self.assertEqual(by_id["new"].status, "insufficient_data")
        self.assertIsNone(by_id["new"].avg_spend_12m)
        self.assertIn("below the minimum", by_id["new"].abstain_reason)
        self.assertEqual(by_id["vip"].size, 0)

    def test_defining_rules_named(self):
        segments = segment_customers([], min_segment_customers=30)
        by_id = {s.segment_id: s for s in segments}
        self.assertIn("recency <= 30 days", by_id["champions"].defining_rules)
        self.assertIn("spend_12m >= $5,000", by_id["vip"].defining_rules)

    def test_all_six_segments_present(self):
        segments = segment_customers([], min_segment_customers=30)
        self.assertEqual(len(segments), 6)
        self.assertEqual(
            [s.segment_id for s in segments],
            ["vip", "champions", "loyalists", "new", "at_risk", "browsers"],
        )


if __name__ == "__main__":
    unittest.main()
