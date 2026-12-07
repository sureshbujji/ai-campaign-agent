import unittest
from datetime import date

from campaignagent.lift import measure_lift
from campaignagent.models import Campaign


def _campaign(holdout_customers=100):
    return Campaign(
        "CMP-1", "Spring", "champions", "drive_repeat_purchase", 12000.0,
        "Maya Okafor", date(2026, 12, 7), date(2027, 1, 31), 10.0,
        holdout_customers=holdout_customers,
    )


class TestLift(unittest.TestCase):
    def test_positive_lift_math(self):
        report = measure_lift(_campaign(), 1000, 80, 5)
        self.assertEqual(report.exposed_rate, 0.08)
        self.assertEqual(report.holdout_rate, 0.05)
        self.assertEqual(report.lift_pct, 60.0)
        self.assertEqual(report.holdout_n, 100)
        self.assertIsNone(report.abstain_reason)
        self.assertIn("reliable", report.confidence_note)

    def test_negative_lift_math(self):
        report = measure_lift(_campaign(holdout_customers=250), 2250, 90, 14)
        self.assertEqual(report.exposed_rate, 0.04)
        self.assertEqual(report.holdout_rate, 0.056)
        self.assertEqual(report.lift_pct, -28.57)

    def test_zero_lift(self):
        report = measure_lift(_campaign(holdout_customers=150), 1350, 54, 6)
        self.assertEqual(report.lift_pct, 0.0)

    def test_abstains_small_holdout(self):
        report = measure_lift(_campaign(holdout_customers=50), 500, 40, 2)
        self.assertIsNotNone(report.abstain_reason)
        self.assertIn("below the minimum", report.abstain_reason)
        self.assertEqual(report.lift_pct, 0.0)

    def test_abstains_zero_holdout_conversions(self):
        report = measure_lift(_campaign(), 1000, 80, 0)
        self.assertIsNotNone(report.abstain_reason)
        self.assertIn("zero conversions", report.abstain_reason)

    def test_holdout_comes_from_campaign(self):
        # The caller never supplies holdout_n: the fixed holdout is used.
        report = measure_lift(_campaign(holdout_customers=200), 1800, 144, 12)
        self.assertEqual(report.holdout_n, 200)
        self.assertEqual(report.lift_pct, 33.33)

    def test_no_holdout_fixed_refused(self):
        with self.assertRaisesRegex(ValueError, "no holdout fixed"):
            measure_lift(_campaign(holdout_customers=0), 100, 10, 0)

    def test_exposed_conversions_bounded(self):
        with self.assertRaisesRegex(ValueError, "exposed_conversions"):
            measure_lift(_campaign(), 100, 101, 5)

    def test_holdout_conversions_bounded(self):
        with self.assertRaisesRegex(ValueError, "holdout_conversions"):
            measure_lift(_campaign(), 100, 10, 101)

    def test_directional_note_for_small_exposed(self):
        report = measure_lift(_campaign(), 200, 16, 5)
        self.assertIn("directional", report.confidence_note)


if __name__ == "__main__":
    unittest.main()
