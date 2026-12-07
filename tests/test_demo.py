import tempfile
import unittest

from campaignagent.config import Config
from campaignagent.demo import build_customers, run_demo
from campaignagent.engine import CampaignEngine
from campaignagent.segmentation import assign_segment


class TestDemo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.engine = CampaignEngine(Config.from_env(data_dir=self.tmp.name))

    def tearDown(self):
        self.tmp.cleanup()

    def test_customer_count(self):
        self.assertEqual(len(build_customers()), 2392)

    def test_customer_segments_exact(self):
        customers = build_customers()
        counts = {}
        for customer in customers:
            segment = assign_segment(customer)
            counts[segment] = counts.get(segment, 0) + 1
        self.assertEqual(counts["vip"], 12)
        self.assertEqual(counts["champions"], 400)
        self.assertEqual(counts["loyalists"], 700)
        self.assertEqual(counts["new"], 500)
        self.assertEqual(counts["at_risk"], 300)
        self.assertEqual(counts["browsers"], 480)

    def test_demo_full_run(self):
        report = run_demo(self.engine)
        self.assertEqual(report["brand"], "Fernwood Retail")
        self.assertEqual(report["customers"], 2392)
        self.assertEqual(report["campaigns"], 4)
        self.assertEqual(report["launched"], "CMP-001")
        self.assertEqual(report["approved"], ["CMP-001", "CMP-003"])
        self.assertEqual(report["alerts_fired"], 5)
        self.assertEqual(
            report["alert_kinds"],
            ["budget_utilisation", "launch_backlog", "low_holdout_size",
             "underperforming_lift"],
        )

    def test_demo_segments(self):
        report = run_demo(self.engine)
        self.assertEqual(report["segments"]["champions"]["size"], 400)
        self.assertEqual(report["segments"]["champions"]["status"], "profiled")
        self.assertEqual(report["segments"]["vip"]["size"], 12)
        self.assertEqual(
            report["segments"]["vip"]["status"], "insufficient_data"
        )

    def test_demo_allocations_sum_to_budgets(self):
        report = run_demo(self.engine)
        self.assertEqual(report["allocations"]["CMP-001"], 12000.0)
        self.assertEqual(report["allocations"]["CMP-002"], 8000.0)
        self.assertEqual(report["allocations"]["CMP-003"], 5000.0)
        self.assertEqual(report["allocations"]["CMP-004"], 4000.0)

    def test_demo_lift_numbers(self):
        report = run_demo(self.engine)
        self.assertEqual(report["lift_001"]["lift_pct"], 33.33)
        self.assertEqual(report["lift_003"]["lift_pct"], -28.57)
        self.assertIsNotNone(report["lift_004"]["abstain_reason"])
        self.assertEqual(report["lift_001"]["holdout_n"], 100)
        self.assertEqual(report["lift_003"]["holdout_n"], 125)

    def test_demo_refusals_recorded(self):
        report = run_demo(self.engine)
        self.assertEqual(len(report["refused"]), 6)
        refused_ids = [r["campaign_id"] for r in report["refused"]]
        self.assertIn("CMP-004", refused_ids)
        self.assertIn("CMP-002", refused_ids)

    def test_demo_spend_and_stats(self):
        report = run_demo(self.engine)
        stats = report["stats"]
        self.assertEqual(stats["total_spend_usd"], 11000.0)
        self.assertEqual(stats["campaigns_by_status"]["launched"], 1)
        self.assertEqual(stats["campaigns_by_status"]["approved"], 1)
        self.assertEqual(stats["campaigns_by_status"]["staged"], 2)
        self.assertEqual(stats["launch_ready"], 2)

    def test_demo_deterministic(self):
        report1 = run_demo(self.engine)
        tmp2 = tempfile.TemporaryDirectory()
        engine2 = CampaignEngine(Config.from_env(data_dir=tmp2.name))
        report2 = run_demo(engine2)
        tmp2.cleanup()
        self.assertEqual(report1["customers"], report2["customers"])
        self.assertEqual(report1["allocations"], report2["allocations"])
        self.assertEqual(
            report1["lift_001"]["lift_pct"], report2["lift_001"]["lift_pct"]
        )


if __name__ == "__main__":
    unittest.main()
