import os
import unittest

from campaignagent.config import Config


class TestConfig(unittest.TestCase):
    def test_defaults(self):
        config = Config.from_env(data_dir="/tmp/ca-test")
        self.assertEqual(config.min_segment_customers, 30)
        self.assertEqual(config.min_holdout_customers, 100)
        self.assertEqual(config.min_channel_spend_usd, 50.0)
        self.assertEqual(config.budget_utilisation_threshold, 0.90)
        self.assertEqual(config.underperforming_lift_pct, -2.0)
        self.assertEqual(config.launch_backlog_days, 7)
        self.assertEqual(config.alert_cooldown_minutes, 60)
        self.assertEqual(config.api_host, "127.0.0.1")
        self.assertEqual(config.api_port, 8084)
        self.assertEqual(config.llm_provider, "fake")

    def test_data_dir_required(self):
        with self.assertRaises(ValueError):
            Config.from_env(data_dir=None)

    def test_explicit_kwarg_wins_over_env(self):
        os.environ["AI_CAMPAIGN_API_PORT"] = "9999"
        try:
            config = Config.from_env(data_dir="/tmp/ca-test", api_port=8084)
            self.assertEqual(config.api_port, 8084)
        finally:
            del os.environ["AI_CAMPAIGN_API_PORT"]

    def test_env_var_used(self):
        os.environ["AI_CAMPAIGN_MIN_SEGMENT_CUSTOMERS"] = "5"
        try:
            config = Config.from_env(data_dir="/tmp/ca-test")
            self.assertEqual(config.min_segment_customers, 5)
        finally:
            del os.environ["AI_CAMPAIGN_MIN_SEGMENT_CUSTOMERS"]

    def test_env_data_dir(self):
        os.environ["AI_CAMPAIGN_DATA_DIR"] = "/tmp/ca-env"
        try:
            config = Config.from_env()
            self.assertEqual(config.data_dir, "/tmp/ca-env")
        finally:
            del os.environ["AI_CAMPAIGN_DATA_DIR"]

    def test_invalid_float_env(self):
        os.environ["AI_CAMPAIGN_MIN_CHANNEL_SPEND_USD"] = "not-a-number"
        try:
            with self.assertRaises(ValueError):
                Config.from_env(data_dir="/tmp/ca-test")
        finally:
            del os.environ["AI_CAMPAIGN_MIN_CHANNEL_SPEND_USD"]

    def test_llm_api_key_from_env_only(self):
        os.environ["AI_CAMPAIGN_LLM_API_KEY"] = "sk-test"
        try:
            config = Config.from_env(data_dir="/tmp/ca-test")
            self.assertEqual(config.llm_api_key, "sk-test")
        finally:
            del os.environ["AI_CAMPAIGN_LLM_API_KEY"]

    def test_frozen(self):
        config = Config.from_env(data_dir="/tmp/ca-test")
        with self.assertRaises(AttributeError):
            config.api_port = 1234  # type: ignore[misc]


if __name__ == "__main__":
    unittest.main()
