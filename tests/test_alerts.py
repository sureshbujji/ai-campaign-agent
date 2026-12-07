import unittest
from datetime import date, datetime, timezone

from campaignagent.alerts import run_alerts
from campaignagent.config import Config
from campaignagent.models import Campaign, CampaignBook, LiftReport, SpendRecord

TODAY = date(2026, 12, 5)
NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)


def _config(tmp):
    return Config.from_env(data_dir=tmp)


def _campaign(**overrides):
    spec = {
        "campaign_id": "CMP-1",
        "name": "Spring",
        "audience_segment_id": "champions",
        "objective": "drive_repeat_purchase",
        "budget_usd": 10000.0,
        "approver": "Maya Okafor",
        "start_date": date(2026, 12, 7),
        "end_date": date(2027, 1, 31),
        "holdout_pct": 10.0,
        "holdout_customers": 200,
        "status": "approved",
    }
    spec.update(overrides)
    return Campaign(**spec)


class TestAlerts(unittest.TestCase):
    def test_budget_utilisation_fires_at_threshold(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            book = CampaignBook(campaigns=[_campaign()])
            book.spend.append(
                SpendRecord("CMP-1", "email", 9000.0, TODAY)
            )
            fired = run_alerts(book, _config(tmp), today=TODAY, now=NOW)
            self.assertEqual(len(fired), 1)
            self.assertEqual(fired[0].kind, "budget_utilisation")
            self.assertEqual(fired[0].severity, "medium")

    def test_budget_utilisation_below_threshold_quiet(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            book = CampaignBook(campaigns=[_campaign()])
            book.spend.append(
                SpendRecord("CMP-1", "email", 8999.0, TODAY)
            )
            self.assertEqual(
                run_alerts(book, _config(tmp), today=TODAY, now=NOW), []
            )

    def test_budget_over_100_is_high(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            book = CampaignBook(campaigns=[_campaign()])
            book.spend.append(
                SpendRecord("CMP-1", "email", 10500.0, TODAY)
            )
            fired = run_alerts(book, _config(tmp), today=TODAY, now=NOW)
            self.assertEqual(fired[0].severity, "high")

    def test_low_holdout_fires(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            book = CampaignBook(campaigns=[_campaign(holdout_customers=10)])
            fired = run_alerts(book, _config(tmp), today=TODAY, now=NOW)
            self.assertEqual([a.kind for a in fired], ["low_holdout_size"])

    def test_launch_backlog_fires(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            book = CampaignBook(
                campaigns=[
                    _campaign(status="staged", staged_at=date(2026, 11, 27))
                ]
            )
            fired = run_alerts(book, _config(tmp), today=TODAY, now=NOW)
            self.assertEqual([a.kind for a in fired], ["launch_backlog"])

    def test_launch_backlog_within_window_quiet(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            book = CampaignBook(
                campaigns=[
                    _campaign(status="staged", staged_at=date(2026, 12, 1))
                ]
            )
            self.assertEqual(
                run_alerts(book, _config(tmp), today=TODAY, now=NOW), []
            )

    def test_underperforming_lift_fires(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            book = CampaignBook(
                campaigns=[_campaign()],
                lift_reports=[
                    LiftReport("CMP-1", 2250, 90, 250, 14, 0.04, 0.056, -28.57,
                               "reliable")
                ],
            )
            fired = run_alerts(book, _config(tmp), today=TODAY, now=NOW)
            self.assertEqual([a.kind for a in fired], ["underperforming_lift"])
            self.assertEqual(fired[0].severity, "high")

    def test_good_lift_quiet(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            book = CampaignBook(
                campaigns=[_campaign()],
                lift_reports=[
                    LiftReport("CMP-1", 1000, 80, 100, 5, 0.08, 0.05, 60.0,
                               "reliable")
                ],
            )
            self.assertEqual(
                run_alerts(book, _config(tmp), today=TODAY, now=NOW), []
            )

    def test_abstained_lift_quiet(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            book = CampaignBook(
                campaigns=[_campaign()],
                lift_reports=[
                    LiftReport("CMP-1", 100, 8, 10, 0, 0.0, 0.0, 0.0, "",
                               abstain_reason="too small")
                ],
            )
            self.assertEqual(
                run_alerts(book, _config(tmp), today=TODAY, now=NOW), []
            )

    def test_cooldown_suppresses_refire(self):
        import tempfile
        from datetime import timedelta

        with tempfile.TemporaryDirectory() as tmp:
            book = CampaignBook(campaigns=[_campaign(holdout_customers=10)])
            config = _config(tmp)
            first = run_alerts(book, config, today=TODAY, now=NOW)
            self.assertEqual(len(first), 1)
            second = run_alerts(book, config, today=TODAY, now=NOW)
            self.assertEqual(second, [])
            later = run_alerts(
                book, config, today=TODAY,
                now=NOW + timedelta(minutes=61),
            )
            self.assertEqual(len(later), 1)


if __name__ == "__main__":
    unittest.main()
