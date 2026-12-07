import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from campaignagent.cli import main


class TestCli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, *argv):
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["--data-dir", self.data_dir, *argv])
        return code, out.getvalue(), err.getvalue()

    def test_demo(self):
        code, out, _ = self._run("demo")
        self.assertEqual(code, 0)
        self.assertIn("Demo brand: Fernwood Retail", out)
        self.assertIn("Customers: 2,392", out)
        self.assertIn("Launched: CMP-001", out)
        self.assertIn("Alerts fired: 5", out)

    def test_ingest_segment_allocate(self):
        root = Path(__file__).resolve().parents[1]
        code, out, _ = self._run(
            "ingest-customers", str(root / "examples" / "fernwood_customers.jsonl")
        )
        self.assertEqual(code, 0)
        self.assertIn("Ingested 5 customer(s)", out)
        code, out, _ = self._run("segment")
        self.assertEqual(code, 0)
        self.assertIn("insufficient_data", out)
        code, out, _ = self._run(
            "ingest-campaigns", str(root / "examples" / "fernwood_campaigns.jsonl")
        )
        self.assertEqual(code, 0)
        self.assertIn("Ingested 2 campaign(s)", out)
        code, out, _ = self._run("allocate", "CMP-EX-001")
        self.assertEqual(code, 0)
        self.assertIn("$12,000.00 total", out)

    def test_ingest_rejected(self):
        bad = Path(self.tmp.name) / "bad.jsonl"
        bad.write_text(
            '{"customer_id": "C1", "email": "bad", "region": "X", '
            '"last_purchase_days_ago": 1, "purchases_12m": 1, '
            '"spend_12m": 10.0, "category_affinity": "home"}\n',
            encoding="utf-8",
        )
        code, _, err = self._run("ingest-customers", str(bad))
        self.assertEqual(code, 1)
        self.assertIn("Ingest rejected", err)

    def test_approve_and_launch_flow(self):
        self._run("demo")
        code, _, err = self._run("approve", "CMP-003", "--approver", "Priya Nair")
        self.assertEqual(code, 1)  # already approved by the demo
        self.assertIn("already approved", err)
        code, out, _ = self._run("show", "CMP-003")
        self.assertEqual(code, 0)
        self.assertIn("CMP-003", out)

    def test_launch_staged_refused(self):
        self._run("demo")
        code, _, err = self._run("launch", "CMP-002")
        self.assertEqual(code, 1)
        self.assertIn("approval", err)

    def test_spend_refused_before_approval(self):
        self._run("demo")
        code, _, err = self._run("spend", "CMP-002", "email", "100")
        self.assertEqual(code, 1)
        self.assertIn("spend requires", err)

    def test_lift_abstains(self):
        self._run("demo")
        code, out, _ = self._run("lift", "CMP-004", "9", "1", "0")
        self.assertEqual(code, 0)
        self.assertIn("Lift abstains", out)

    def test_stats_and_alerts(self):
        self._run("demo")
        code, out, _ = self._run("stats")
        self.assertEqual(code, 0)
        self.assertIn("Total spend: $11,000.00", out)
        # Second alerts run: cooldown suppresses everything.
        code, out, _ = self._run("alerts")
        self.assertEqual(code, 0)
        self.assertIn("No alerts fired", out)

    def test_checklist_and_check(self):
        self._run("demo")
        code, out, _ = self._run("checklist", "CMP-002")
        self.assertEqual(code, 0)
        self.assertIn("Launch-ready: False", out)
        code, _, err = self._run("check", "CMP-002", "legal_review")
        self.assertEqual(code, 0)

    def test_unknown_campaign(self):
        code, _, err = self._run("show", "CMP-9")
        self.assertEqual(code, 1)
        self.assertIn("Unknown campaign", err)

    def test_eval_command(self):
        code, out, _ = self._run("eval")
        self.assertEqual(code, 0)
        self.assertIn("72 passed, 0 failed", out)


if __name__ == "__main__":
    unittest.main()
