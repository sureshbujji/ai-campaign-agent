import json
import tempfile
import threading
import unittest
import urllib.request
import urllib.error

from campaignagent.api import make_handler
from campaignagent.config import Config
from campaignagent.demo import run_demo
from campaignagent.engine import CampaignEngine
from http.server import ThreadingHTTPServer


def _fetch(base, path, method="GET", payload=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        base + path, data=data, method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8")


class TestApi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.engine = CampaignEngine(Config.from_env(data_dir=self.tmp.name))
        run_demo(self.engine)
        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0), make_handler(self.engine)
        )
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(
            target=self.server.serve_forever, daemon=True
        )
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def test_console_html(self):
        status, body = _fetch(self.base, "/")
        self.assertEqual(status, 200)
        self.assertIn("Fernwood Retail", body)
        self.assertIn("CMP-001", body)

    def test_list_campaigns(self):
        status, body = _fetch(self.base, "/api/campaigns")
        self.assertEqual(status, 200)
        campaigns = json.loads(body)
        self.assertEqual(len(campaigns), 4)
        self.assertEqual(campaigns[0]["campaign_id"], "CMP-001")

    def test_list_segments(self):
        status, body = _fetch(self.base, "/api/segments")
        self.assertEqual(status, 200)
        segments = json.loads(body)
        self.assertEqual(len(segments), 6)
        vip = next(s for s in segments if s["segment_id"] == "vip")
        self.assertEqual(vip["status"], "insufficient_data")

    def test_stats(self):
        status, body = _fetch(self.base, "/api/stats")
        self.assertEqual(status, 200)
        stats = json.loads(body)
        self.assertEqual(stats["campaigns"], 4)
        self.assertEqual(stats["total_spend_usd"], 11000.0)

    def test_campaign_detail(self):
        status, body = _fetch(self.base, "/api/campaigns/CMP-001")
        self.assertEqual(status, 200)
        detail = json.loads(body)
        self.assertEqual(detail["status"], "launched")
        self.assertEqual(len(detail["allocations"]), 5)
        self.assertEqual(detail["lift"]["lift_pct"], 33.33)
        self.assertIsNotNone(detail["brief"])
        self.assertIsNotNone(detail["checklist"])

    def test_unknown_campaign_404(self):
        status, body = _fetch(self.base, "/api/campaigns/CMP-9")
        self.assertEqual(status, 404)

    def test_approve_via_api(self):
        # CMP-003 is approved already; use CMP-002 (staged) with the
        # wrong approver first, then the right one.
        status, body = _fetch(
            self.base, "/api/approve",
            method="POST",
            payload={"campaign_id": "CMP-002", "approver": "Maya Okafor"},
        )
        self.assertEqual(status, 400)
        status, body = _fetch(
            self.base, "/api/approve",
            method="POST",
            payload={"campaign_id": "CMP-002", "approver": "Tom Reyes"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["status"], "approved")

    def test_launch_refused_via_api(self):
        # CMP-002's checklist is incomplete, so launch is refused even
        # after approval.
        _fetch(
            self.base, "/api/approve",
            method="POST",
            payload={"campaign_id": "CMP-002", "approver": "Tom Reyes"},
        )
        status, body = _fetch(
            self.base, "/api/launch",
            method="POST",
            payload={"campaign_id": "CMP-002"},
        )
        self.assertEqual(status, 400)
        self.assertIn("checklist incomplete", body)

    def test_audit_endpoint(self):
        status, body = _fetch(self.base, "/api/audit")
        self.assertEqual(status, 200)
        entries = json.loads(body)
        self.assertTrue(any(e["action"] == "launch" for e in entries))

    def test_unknown_route_404(self):
        status, _ = _fetch(self.base, "/api/nope")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
