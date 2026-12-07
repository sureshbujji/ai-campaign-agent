import unittest
from datetime import date

from campaignagent.config import Config
from campaignagent.models import AudienceSegment, Campaign
from campaignagent.providers import (
    FakeProvider,
    OpenAICompatibleProvider,
    get_provider,
)


def _campaign():
    return Campaign(
        "CMP-1", "Spring Home Refresh", "champions", "drive_repeat_purchase",
        12000.0, "Maya Okafor", date(2026, 12, 7), date(2027, 1, 31), 10.0,
    )


def _segment():
    return AudienceSegment(
        "champions", "Champions", ["recency <= 30 days"], 2000, "profiled",
        1500.0, 8.0, "home",
    )


class TestProviders(unittest.TestCase):
    def test_fake_provider_headlines(self):
        headlines = FakeProvider().draft_headlines(_campaign(), _segment())
        self.assertEqual(len(headlines), 3)
        self.assertIn("Spring Home Refresh", headlines[0])
        self.assertIn("Champions", headlines[0])

    def test_fake_provider_deterministic(self):
        provider = FakeProvider()
        self.assertEqual(
            provider.draft_headlines(_campaign(), _segment()),
            provider.draft_headlines(_campaign(), _segment()),
        )

    def test_get_provider_fake_by_default(self):
        config = Config.from_env(data_dir="/tmp/ca-test")
        self.assertIsInstance(get_provider(config), FakeProvider)

    def test_get_provider_openai_requires_base_url(self):
        config = Config.from_env(
            data_dir="/tmp/ca-test", llm_provider="openai-compatible"
        )
        with self.assertRaisesRegex(ValueError, "AI_CAMPAIGN_LLM_BASE_URL"):
            get_provider(config)

    def test_get_provider_openai_builds(self):
        config = Config.from_env(
            data_dir="/tmp/ca-test",
            llm_provider="openai-compatible",
            llm_base_url="https://example.invalid/v1",
            llm_model="test-model",
            llm_api_key="sk-test",
        )
        provider = get_provider(config)
        self.assertIsInstance(provider, OpenAICompatibleProvider)
        self.assertEqual(provider.model, "test-model")

    def test_openai_provider_failure_raises_runtime(self):
        provider = OpenAICompatibleProvider(
            "https://127.0.0.1:1/v1", "test-model", None
        )
        with self.assertRaises(RuntimeError):
            provider.draft_headlines(_campaign(), _segment())


if __name__ == "__main__":
    unittest.main()
