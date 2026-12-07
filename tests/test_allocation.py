import unittest

from campaignagent.allocation import allocate_budget, allocation_total


class TestAllocation(unittest.TestCase):
    def test_champions_full_budget(self):
        allocs = allocate_budget("CMP-1", "champions", 12000.0)
        by_channel = {a.channel: a.amount_usd for a in allocs}
        self.assertEqual(by_channel["email"], 4200.0)
        self.assertEqual(by_channel["social"], 3000.0)
        self.assertEqual(by_channel["search"], 2400.0)
        self.assertEqual(by_channel["display"], 960.0)
        self.assertEqual(by_channel["influencer"], 1440.0)
        self.assertEqual(allocation_total(allocs), 12000.0)

    def test_total_never_exceeds_budget(self):
        for budget in (999.99, 1234.56, 77.77, 10000.0):
            allocs = allocate_budget("CMP-1", "new", budget)
            self.assertLessEqual(allocation_total(allocs), budget)
            self.assertEqual(allocation_total(allocs), round(budget, 2))

    def test_all_channels_present_with_reasons(self):
        allocs = allocate_budget("CMP-1", "at_risk", 8000.0)
        self.assertEqual(len(allocs), 5)
        for alloc in allocs:
            self.assertTrue(alloc.reason)
            self.assertGreater(alloc.amount_usd, 0)

    def test_min_spend_floor_excludes_and_redistributes(self):
        allocs = allocate_budget("CMP-1", "champions", 300.0)
        by_channel = {a.channel: a.amount_usd for a in allocs}
        self.assertEqual(by_channel["display"], 0.0)
        self.assertEqual(by_channel["influencer"], 0.0)
        self.assertEqual(by_channel["email"], 131.25)
        self.assertEqual(by_channel["social"], 93.75)
        self.assertEqual(by_channel["search"], 75.0)
        self.assertEqual(allocation_total(allocs), 300.0)
        display = next(a for a in allocs if a.channel == "display")
        self.assertIn("minimum-spend floor", display.reason)

    def test_tiny_budget_funds_strongest_channel(self):
        allocs = allocate_budget("CMP-1", "champions", 40.0)
        by_channel = {a.channel: a.amount_usd for a in allocs}
        self.assertEqual(by_channel["email"], 40.0)
        self.assertEqual(allocation_total(allocs), 40.0)

    def test_weights_differ_by_segment(self):
        champions = {
            a.channel: a.weight
            for a in allocate_budget("CMP-1", "champions", 10000.0)
        }
        new = {
            a.channel: a.weight
            for a in allocate_budget("CMP-1", "new", 10000.0)
        }
        self.assertGreater(champions["email"], new["email"])
        self.assertGreater(new["social"], champions["social"])

    def test_unknown_segment_refused(self):
        with self.assertRaisesRegex(ValueError, "unknown segment"):
            allocate_budget("CMP-1", "ghost", 1000.0)

    def test_nonpositive_budget_refused(self):
        with self.assertRaisesRegex(ValueError, "budget must be positive"):
            allocate_budget("CMP-1", "champions", 0.0)


if __name__ == "__main__":
    unittest.main()
