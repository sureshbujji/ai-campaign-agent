import unittest
from datetime import date

from campaignagent.briefs import generate_brief
from campaignagent.models import AudienceSegment, Campaign
from campaignagent.providers import FakeProvider


def _campaign(**overrides):
    spec = {
        "campaign_id": "CMP-1",
        "name": "Spring Home Refresh",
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


def _segment(**overrides):
    spec = {
        "segment_id": "champions",
        "name": "Champions",
        "defining_rules": ["recency <= 30 days"],
        "size": 2000,
        "status": "profiled",
        "avg_spend_12m": 1500.0,
        "avg_purchases_12m": 8.0,
        "top_category": "home",
    }
    spec.update(overrides)
    return AudienceSegment(**spec)


class TestBriefs(unittest.TestCase):
    def test_brief_contents(self):
        brief = generate_brief(_campaign(), _segment(), FakeProvider())
        self.assertEqual(brief.tone, "warm")
        self.assertEqual(brief.cta, "Shop the new collection")
        self.assertIn("early access", brief.key_message)
        self.assertEqual(len(brief.headlines), 3)
        self.assertEqual(brief.status, "draft")
        self.assertEqual(brief.generated_by, "fake")

    def test_compliance_notes_mandatory(self):
        brief = generate_brief(_campaign(), _segment(), FakeProvider())
        self.assertEqual(len(brief.compliance_notes), 5)
        joined = " ".join(brief.compliance_notes)
        self.assertIn("unsubscribe", joined)
        self.assertIn("Holdout customers must never be targeted", joined)
        self.assertIn("USD", joined)

    def test_tone_and_cta_by_objective(self):
        cases = {
            "win_back": ("warm", "Come back and save"),
            "acquire_new": ("playful", "Discover Fernwood"),
            "brand_awareness": ("premium", "Visit Fernwood Retail"),
            "clearance": ("urgent", "Shop clearance now"),
        }
        for objective, (tone, cta) in cases.items():
            brief = generate_brief(
                _campaign(objective=objective), _segment(), FakeProvider()
            )
            self.assertEqual(brief.tone, tone, objective)
            self.assertEqual(brief.cta, cta, objective)

    def test_refuses_insufficient_audience(self):
        segment = _segment(status="insufficient_data", size=12,
                           abstain_reason="too small")
        with self.assertRaisesRegex(ValueError, "no approved audience"):
            generate_brief(_campaign(), segment, FakeProvider())

    def test_refuses_missing_segment(self):
        with self.assertRaisesRegex(ValueError, "no audience segment"):
            generate_brief(_campaign(), None, FakeProvider())

    def test_refuses_no_budget(self):
        with self.assertRaisesRegex(ValueError, "no approved budget"):
            generate_brief(_campaign(budget_usd=0.0), _segment(), FakeProvider())

    def test_provider_failure_falls_back(self):
        class BrokenProvider:
            name = "broken"

            def draft_headlines(self, campaign, segment):
                raise RuntimeError("LLM down")

        brief = generate_brief(_campaign(), _segment(), BrokenProvider())
        self.assertEqual(len(brief.headlines), 2)
        self.assertIn("Spring Home Refresh", brief.headlines[0])


if __name__ == "__main__":
    unittest.main()
