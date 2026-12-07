"""Stdlib REST API (http.server) + light-theme HTML admin console."""

from __future__ import annotations

import html
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .config import Config
from .engine import CampaignEngine

CONSOLE_CSS = """
body { font-family: system-ui, -apple-system, sans-serif; background: #f7f8fa;
  color: #1a1d21; margin: 0; padding: 24px; }
h1 { font-size: 22px; } h2 { font-size: 16px; margin-top: 28px; }
table { border-collapse: collapse; background: #fff; width: 100%; }
th, td { border: 1px solid #dfe3e8; padding: 8px 10px; text-align: left;
  font-size: 14px; }
th { background: #eef1f4; }
.badge { display: inline-block; padding: 2px 8px; border-radius: 10px;
  font-size: 12px; background: #e3f2e6; }
.badge.pending { background: #fdf3d7; }
.badge.blocked { background: #fbe3e3; }
a { color: #0b5fff; } form { margin-top: 16px; }
input, button { font-size: 14px; padding: 6px 8px; }
"""

CONSOLE_TEMPLATE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Fernwood Retail — Campaign Console</title>
<style>{css}</style></head>
<body>
<h1>Fernwood Retail — Campaign Agent Console</h1>
<p>{summary}</p>
<h2>Segments</h2>
<table><tr><th>Segment</th><th>Name</th><th>Size</th><th>Status</th>
<th>Avg spend (12m)</th><th>Top category</th></tr>
{segment_rows}
</table>
<h2>Campaigns</h2>
<table><tr><th>Campaign</th><th>Name</th><th>Segment</th><th>Objective</th>
<th>Budget</th><th>Spent</th><th>Holdout</th><th>Status</th><th>Approver</th></tr>
{campaign_rows}
</table>
<h2>Approve a campaign</h2>
<form method="post" action="/api/approve">
<label>Campaign id <input name="campaign_id" placeholder="CMP-001"></label>
<label>Approver (must be the campaign's named approver)
<input name="approver" placeholder="Maya Okafor"></label>
<button type="submit">Approve</button></form>
<p>Approval is a named sign-off: the approver must be the campaign's
named approver. Nothing is auto-launched — launch needs an approved
campaign with a complete checklist.</p>
<h2>Launch a campaign</h2>
<form method="post" action="/api/launch">
<label>Campaign id <input name="campaign_id" placeholder="CMP-001"></label>
<button type="submit">Launch</button></form>
<h2>Links</h2>
<p><a href="/api/campaigns">/api/campaigns</a> ·
<a href="/api/segments">/api/segments</a> ·
<a href="/api/stats">/api/stats</a> ·
<a href="/api/alerts">/api/alerts</a> ·
<a href="/api/audit">/api/audit</a></p>
</body></html>
"""


def _console_html(engine: CampaignEngine) -> str:
    segment_rows = []
    for segment in engine.book.segments:
        segment_rows.append(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td>"
            "<td>{}</td><td>{}</td></tr>".format(
                html.escape(segment.segment_id),
                html.escape(segment.name),
                f"{segment.size:,}",
                html.escape(segment.status),
                f"${segment.avg_spend_12m:,.2f}"
                if segment.avg_spend_12m is not None
                else "—",
                html.escape(segment.top_category or "—"),
            )
        )
    campaign_rows = []
    for campaign in engine.book.campaigns:
        badge_cls = (
            "blocked"
            if campaign.status == "rejected"
            else "pending"
            if campaign.status in ("draft", "staged")
            else ""
        )
        campaign_rows.append(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td>"
            "<td>${}</td><td>${}</td><td>{}</td>"
            '<td><span class="badge {}">{}</span></td><td>{}</td></tr>'.format(
                html.escape(campaign.campaign_id),
                html.escape(campaign.name),
                html.escape(campaign.audience_segment_id),
                html.escape(campaign.objective),
                f"{campaign.budget_usd:,.2f}",
                f"{engine.book.spend_for(campaign.campaign_id):,.2f}",
                f"{campaign.holdout_customers:,}",
                badge_cls,
                html.escape(campaign.status),
                html.escape(campaign.approver),
            )
        )
    return CONSOLE_TEMPLATE.format(
        css=CONSOLE_CSS,
        summary=html.escape(engine.summarize()).replace("\n", "<br>"),
        segment_rows="\n".join(segment_rows)
        or "<tr><td colspan=6>No segments yet.</td></tr>",
        campaign_rows="\n".join(campaign_rows)
        or "<tr><td colspan=9>No campaigns yet.</td></tr>",
    )


def make_handler(engine: CampaignEngine):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # keep test output quiet
            pass

        def _send_json(self, payload, status: int = 200) -> None:
            body = json.dumps(payload, indent=2, sort_keys=True, default=str)
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body.encode("utf-8"))))
            self.end_headers()
            self.wfile.write(body.encode("utf-8"))

        def _send_html(self, body: str, status: int = 200) -> None:
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body.encode("utf-8"))))
            self.end_headers()
            self.wfile.write(body.encode("utf-8"))

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path == "/":
                self._send_html(_console_html(engine))
                return
            if parsed.path == "/api/campaigns":
                self._send_json(
                    [c.to_dict() for c in engine.book.campaigns]
                )
                return
            if parsed.path == "/api/segments":
                self._send_json(
                    [s.to_dict() for s in engine.book.segments]
                )
                return
            if parsed.path == "/api/stats":
                self._send_json(engine.stats())
                return
            if parsed.path == "/api/alerts":
                self._send_json(
                    [a.to_dict() for a in engine.run_alerts()]
                )
                return
            if parsed.path == "/api/audit":
                self._send_json(engine.audit.read_all())
                return
            if parsed.path.startswith("/api/campaigns/"):
                campaign_id = parsed.path.split("/")[-1]
                campaign = engine.book.campaign_by_id(campaign_id)
                if campaign is None:
                    self._send_json(
                        {"error": f"unknown campaign {campaign_id!r}"},
                        status=404,
                    )
                    return
                payload = campaign.to_dict()
                payload["allocations"] = [
                    a.to_dict()
                    for a in engine.book.allocations_for(campaign_id)
                ]
                payload["spend_usd"] = engine.book.spend_for(campaign_id)
                brief = engine.book.brief_for(campaign_id)
                payload["brief"] = brief.to_dict() if brief else None
                checklist = engine.book.checklist_for(campaign_id)
                payload["checklist"] = (
                    checklist.to_dict() if checklist else None
                )
                lift = engine.book.lift_for(campaign_id)
                payload["lift"] = lift.to_dict() if lift else None
                self._send_json(payload)
                return
            self._send_json({"error": "not found"}, status=404)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            length = int(self.headers.get("Content-Length", 0) or 0)
            raw = self.rfile.read(length).decode("utf-8") if length else ""
            try:
                fields = json.loads(raw) if raw.strip().startswith("{") else {}
            except json.JSONDecodeError:
                fields = {}
            if not fields:
                fields = {
                    k: v[0] for k, v in parse_qs(raw).items() if v
                }
            try:
                if parsed.path == "/api/approve":
                    campaign = engine.approve(
                        str(fields["campaign_id"]), str(fields["approver"])
                    )
                    self._send_json(campaign.to_dict())
                elif parsed.path == "/api/launch":
                    campaign = engine.launch(str(fields["campaign_id"]))
                    self._send_json(campaign.to_dict())
                elif parsed.path == "/api/stage":
                    campaign = engine.stage(str(fields["campaign_id"]))
                    self._send_json(campaign.to_dict())
                else:
                    self._send_json({"error": "not found"}, status=404)
            except (KeyError, ValueError) as exc:
                self._send_json({"error": str(exc)}, status=400)

    return Handler


def serve(config: Config, engine: CampaignEngine) -> None:
    server = ThreadingHTTPServer(
        (config.api_host, config.api_port), make_handler(engine)
    )
    print(
        f"Serving Fernwood Retail campaign console on "
        f"http://{config.api_host}:{config.api_port}/"
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()
