import tempfile
import unittest
from pathlib import Path

from campaignagent.intake import (
    ingest_campaigns,
    ingest_customers,
    parse_campaigns_file,
    parse_customers_file,
)

GOOD_CUSTOMER = (
    '{"customer_id": "C1", "email": "a@example.com", "region": "Fremont, CA", '
    '"last_purchase_days_ago": 10, "purchases_12m": 8, "spend_12m": 1500.0, '
    '"category_affinity": "home"}'
)

GOOD_CAMPAIGN = (
    '{"campaign_id": "CMP-1", "name": "Spring", "audience_segment_id": "champions", '
    '"objective": "win_back", "budget_usd": 8000.0, "approver": "Maya Okafor", '
    '"start_date": "2026-12-07", "end_date": "2027-01-15", "holdout_pct": 10.0}'
)


def _write(tmp: str, name: str, text: str) -> Path:
    path = Path(tmp) / name
    path.write_text(text, encoding="utf-8")
    return path


class TestIntakeCustomers(unittest.TestCase):
    def test_parse_jsonl(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(tmp, "c.jsonl", GOOD_CUSTOMER + "\n")
            customers = parse_customers_file(path)
            self.assertEqual(len(customers), 1)
            self.assertEqual(customers[0].customer_id, "C1")

    def test_parse_json_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(tmp, "c.json", "[" + GOOD_CUSTOMER + "]")
            self.assertEqual(len(parse_customers_file(path)), 1)

    def test_parse_json_book(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(tmp, "c.json", '{"customers": [' + GOOD_CUSTOMER + "]}")
            self.assertEqual(len(parse_customers_file(path)), 1)

    def test_missing_field_names_line_and_field(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = GOOD_CUSTOMER.replace('"email": "a@example.com", ', "")
            path = _write(tmp, "c.jsonl", bad + "\n")
            with self.assertRaisesRegex(ValueError, "line 1.*'email'"):
                parse_customers_file(path)

    def test_bad_email(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = GOOD_CUSTOMER.replace("a@example.com", "not-an-email")
            path = _write(tmp, "c.jsonl", bad + "\n")
            with self.assertRaisesRegex(ValueError, "line 1.*'email'"):
                parse_customers_file(path)

    def test_negative_spend(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = GOOD_CUSTOMER.replace("1500.0", "-5.0")
            path = _write(tmp, "c.jsonl", bad + "\n")
            with self.assertRaisesRegex(ValueError, "line 1.*'spend_12m'"):
                parse_customers_file(path)

    def test_bad_category(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = GOOD_CUSTOMER.replace('"home"', '"yachts"')
            path = _write(tmp, "c.jsonl", bad + "\n")
            with self.assertRaisesRegex(ValueError, "line 1.*'category_affinity'"):
                parse_customers_file(path)

    def test_duplicate_within_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(tmp, "c.jsonl", GOOD_CUSTOMER + "\n" + GOOD_CUSTOMER + "\n")
            with self.assertRaisesRegex(ValueError, "line 2.*duplicate customer_id"):
                parse_customers_file(path)

    def test_duplicate_against_book(self):
        customers = parse_customers_file.__wrapped__ if False else None
        from campaignagent.models import Customer

        existing = [
            Customer("C1", "a@example.com", "Fremont, CA", 1, 1, 1.0, "home")
        ]
        with self.assertRaisesRegex(ValueError, "already in the book"):
            ingest_customers(
                existing,
                [Customer("C1", "b@example.com", "Fremont, CA", 2, 2, 2.0, "home")],
            )

    def test_invalid_json_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(tmp, "c.jsonl", "{oops\n")
            with self.assertRaisesRegex(ValueError, "line 1: invalid JSON"):
                parse_customers_file(path)

    def test_empty_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(tmp, "c.jsonl", "")
            with self.assertRaisesRegex(ValueError, "empty intake file"):
                parse_customers_file(path)


class TestIntakeCampaigns(unittest.TestCase):
    def test_parse_campaign(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(tmp, "c.jsonl", GOOD_CAMPAIGN + "\n")
            campaigns = parse_campaigns_file(path)
            self.assertEqual(campaigns[0].budget_usd, 8000.0)
            self.assertEqual(campaigns[0].holdout_pct, 10.0)

    def test_bad_objective(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = GOOD_CAMPAIGN.replace("win_back", "spam")
            path = _write(tmp, "c.jsonl", bad + "\n")
            with self.assertRaisesRegex(ValueError, "line 1.*'objective'"):
                parse_campaigns_file(path)

    def test_nonpositive_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = GOOD_CAMPAIGN.replace("8000.0", "0.0")
            path = _write(tmp, "c.jsonl", bad + "\n")
            with self.assertRaisesRegex(ValueError, "line 1.*'budget_usd'"):
                parse_campaigns_file(path)

    def test_holdout_out_of_range(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = GOOD_CAMPAIGN.replace("10.0}", "75.0}")
            path = _write(tmp, "c.jsonl", bad + "\n")
            with self.assertRaisesRegex(ValueError, "line 1.*'holdout_pct'"):
                parse_campaigns_file(path)

    def test_end_before_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = GOOD_CAMPAIGN.replace("2027-01-15", "2026-12-01")
            path = _write(tmp, "c.jsonl", bad + "\n")
            with self.assertRaisesRegex(ValueError, "line 1.*'end_date'"):
                parse_campaigns_file(path)

    def test_duplicate_within_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(tmp, "c.jsonl", GOOD_CAMPAIGN + "\n" + GOOD_CAMPAIGN + "\n")
            with self.assertRaisesRegex(ValueError, "line 2.*duplicate campaign_id"):
                parse_campaigns_file(path)

    def test_unknown_segment_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(tmp, "c.jsonl", GOOD_CAMPAIGN + "\n")
            campaigns = parse_campaigns_file(path)
            with self.assertRaisesRegex(ValueError, "unknown audience segment"):
                ingest_campaigns([], campaigns, {"loyalists"})

    def test_duplicate_against_book(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(tmp, "c.jsonl", GOOD_CAMPAIGN + "\n")
            campaigns = parse_campaigns_file(path)
            with self.assertRaisesRegex(ValueError, "already in the book"):
                ingest_campaigns(list(campaigns), campaigns, {"champions"})


if __name__ == "__main__":
    unittest.main()
