"""CLI: ingest-customers / ingest-campaigns / segment / allocate / brief /
approve-brief / checklist / stage / approve / reject / launch / spend /
lift / alerts / stats / show / serve / demo / eval.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from .api import serve
from .config import Config
from .demo import run_demo
from .engine import CampaignEngine


def _engine(args) -> CampaignEngine:
    config = Config.from_env(data_dir=args.data_dir)
    return CampaignEngine(config)


def _print_json(payload) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True, default=str))


def _parse_date(value: str) -> date:
    return date.fromisoformat(value)


def cmd_ingest_customers(args) -> int:
    engine = _engine(args)
    try:
        customers = engine.ingest_customers(args.file)
    except ValueError as exc:
        print(f"Ingest rejected: {exc}", file=sys.stderr)
        return 1
    print(f"Ingested {len(customers)} customer(s).")
    return 0


def cmd_ingest_campaigns(args) -> int:
    engine = _engine(args)
    try:
        campaigns = engine.ingest_campaigns(args.file)
    except ValueError as exc:
        print(f"Ingest rejected: {exc}", file=sys.stderr)
        return 1
    print(f"Ingested {len(campaigns)} campaign(s).")
    for campaign in campaigns:
        print(f"  {campaign.campaign_id}: {campaign.name} — "
              f"segment {campaign.audience_segment_id}, "
              f"budget ${campaign.budget_usd:,.2f}, "
              f"holdout {campaign.holdout_customers} customers "
              f"({campaign.holdout_pct:.0f}%), approver {campaign.approver}")
    return 0


def cmd_segment(args) -> int:
    engine = _engine(args)
    segments = engine.segment()
    for segment in segments:
        if segment.status == "profiled":
            print(f"  {segment.segment_id}: {segment.name} — "
                  f"{segment.size:,} customers, avg spend "
                  f"${segment.avg_spend_12m:,.2f}, top category "
                  f"{segment.top_category}")
        else:
            print(f"  {segment.segment_id}: {segment.name} — "
                  f"{segment.size:,} customers, insufficient_data: "
                  f"{segment.abstain_reason}")
    return 0


def cmd_allocate(args) -> int:
    engine = _engine(args)
    try:
        allocations = engine.allocate(args.campaign_id)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    total = sum(a.amount_usd for a in allocations)
    print(f"Allocation for {args.campaign_id}: ${total:,.2f} total")
    for alloc in allocations:
        print(f"  {alloc.channel}: ${alloc.amount_usd:,.2f} "
              f"(weight {alloc.weight:.2f}) — {alloc.reason}")
    return 0


def cmd_brief(args) -> int:
    engine = _engine(args)
    try:
        brief = engine.brief(args.campaign_id)
    except ValueError as exc:
        print(f"Brief refused: {exc}", file=sys.stderr)
        return 1
    _print_json(brief.to_dict())
    return 0


def cmd_approve_brief(args) -> int:
    engine = _engine(args)
    try:
        brief = engine.approve_brief(args.campaign_id)
    except ValueError as exc:
        print(f"Cannot approve brief: {exc}", file=sys.stderr)
        return 1
    print(f"Brief for {brief.campaign_id} approved.")
    return 0


def cmd_checklist(args) -> int:
    engine = _engine(args)
    try:
        checklist = engine.checklist(args.campaign_id)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    for item in checklist.items:
        print(f"  [{'x' if item.done else ' '}] {item.key}: {item.label}")
    print(f"Launch-ready: {checklist.is_ready()}")
    return 0


def cmd_check(args) -> int:
    engine = _engine(args)
    try:
        checklist = engine.complete_checklist_item(
            args.campaign_id, args.item
        )
    except ValueError as exc:
        print(f"Cannot complete checklist item: {exc}", file=sys.stderr)
        return 1
    print(f"Checklist item {args.item} complete for {args.campaign_id}. "
          f"Launch-ready: {checklist.is_ready()}")
    return 0


def cmd_stage(args) -> int:
    engine = _engine(args)
    try:
        campaign = engine.stage(args.campaign_id)
    except ValueError as exc:
        print(f"Cannot stage campaign: {exc}", file=sys.stderr)
        return 1
    print(f"Campaign {campaign.campaign_id} staged — pending approval "
          f"by {campaign.approver}. Nothing launches automatically.")
    return 0


def cmd_approve(args) -> int:
    engine = _engine(args)
    try:
        campaign = engine.approve(args.campaign_id, args.approver)
    except ValueError as exc:
        print(f"Cannot approve campaign: {exc}", file=sys.stderr)
        return 1
    print(f"Campaign {campaign.campaign_id} approved by "
          f"{campaign.approved_by}. It is still not launched — launch is "
          f"a separate step.")
    return 0


def cmd_reject(args) -> int:
    engine = _engine(args)
    try:
        campaign = engine.reject(
            args.campaign_id, args.approver, args.reason
        )
    except ValueError as exc:
        print(f"Cannot reject campaign: {exc}", file=sys.stderr)
        return 1
    print(f"Campaign {campaign.campaign_id} rejected by "
          f"{campaign.approved_by}: {campaign.rejection_reason}")
    return 0


def cmd_launch(args) -> int:
    engine = _engine(args)
    try:
        campaign = engine.launch(args.campaign_id)
    except ValueError as exc:
        print(f"Cannot launch campaign: {exc}", file=sys.stderr)
        return 1
    print(f"Campaign {campaign.campaign_id} launched.")
    return 0


def cmd_spend(args) -> int:
    engine = _engine(args)
    try:
        engine.record_spend(args.campaign_id, args.channel, args.amount)
    except ValueError as exc:
        print(f"Cannot record spend: {exc}", file=sys.stderr)
        return 1
    print(f"Recorded ${args.amount:,.2f} spend on {args.channel} for "
          f"{args.campaign_id}.")
    return 0


def cmd_lift(args) -> int:
    engine = _engine(args)
    try:
        report = engine.record_lift(
            args.campaign_id,
            args.exposed_n,
            args.exposed_conversions,
            args.holdout_conversions,
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if report.abstain_reason is not None:
        print(f"Lift abstains: {report.abstain_reason}")
        return 0
    _print_json(report.to_dict())
    return 0


def cmd_alerts(args) -> int:
    engine = _engine(args)
    fired = engine.run_alerts()
    if not fired:
        print("No alerts fired.")
        return 0
    for alert in fired:
        print(f"[{alert.severity}] {alert.kind}: {alert.message}")
    return 0


def cmd_stats(args) -> int:
    engine = _engine(args)
    _print_json(engine.stats())
    print(engine.summarize())
    return 0


def cmd_show(args) -> int:
    engine = _engine(args)
    campaign = engine.book.campaign_by_id(args.campaign_id)
    if campaign is None:
        print(f"Unknown campaign {args.campaign_id!r}", file=sys.stderr)
        return 1
    _print_json(campaign.to_dict())
    print(f"Spent: ${engine.book.spend_for(args.campaign_id):,.2f}")
    for alloc in engine.book.allocations_for(args.campaign_id):
        print(f"  {alloc.channel}: ${alloc.amount_usd:,.2f} — {alloc.reason}")
    checklist = engine.book.checklist_for(args.campaign_id)
    if checklist is not None:
        print(f"Launch-ready: {checklist.is_ready()} "
              f"(pending: {', '.join(checklist.pending()) or 'none'})")
    lift = engine.book.lift_for(args.campaign_id)
    if lift is not None:
        print(f"Lift: {lift.lift_pct:.2f}% "
              f"({lift.confidence_note or lift.abstain_reason})")
    return 0


def cmd_serve(args) -> int:
    config = Config.from_env(data_dir=args.data_dir)
    engine = CampaignEngine(config)
    serve(config, engine)
    return 0


def cmd_demo(args) -> int:
    engine = _engine(args)
    report = run_demo(engine)
    print(f"Demo brand: {report['brand']}")
    print(f"Customers: {report['customers']:,}")
    for segment_id, info in report["segments"].items():
        print(f"  {segment_id}: {info['size']:,} customers — {info['status']}")
    print(f"Campaigns: {report['campaigns']} · "
          f"Briefs: {len(report['briefs'])} "
          f"({', '.join(report['briefs'])})")
    for campaign_id, total in report["allocations"].items():
        print(f"  {campaign_id} allocated ${total:,.2f}")
    print(f"Approved: {', '.join(report['approved'])} · "
          f"Launched: {report['launched']}")
    for refusal in report["refused"]:
        print(f"  refused {refusal['campaign_id']}: {refusal['reason']}")
    print(f"Lift CMP-001: {report['lift_001']['lift_pct']:.2f}% "
          f"({report['lift_001']['confidence_note']})")
    print(f"Lift CMP-003: {report['lift_003']['lift_pct']:.2f}% "
          f"({report['lift_003']['confidence_note']})")
    print(f"Lift CMP-004 abstains: {report['lift_004']['abstain_reason']}")
    print(f"Alerts fired: {report['alerts_fired']} "
          f"({', '.join(report['alert_kinds'])})")
    print(report["summary"])
    return 0


def cmd_eval(args) -> int:
    eval_dir = Path(__file__).resolve().parents[2] / "eval"
    sys.path.insert(0, str(eval_dir))
    import golden_eval

    return golden_eval.main()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="campaignagent")
    parser.add_argument("--data-dir", default=None, help="explicit data directory")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("ingest-customers", help="ingest customers (JSONL/JSON)")
    p.add_argument("file")
    p.set_defaults(func=cmd_ingest_customers)

    p = sub.add_parser("ingest-campaigns", help="ingest campaigns (JSONL/JSON)")
    p.add_argument("file")
    p.set_defaults(func=cmd_ingest_campaigns)

    p = sub.add_parser("segment", help="profile audience segments")
    p.set_defaults(func=cmd_segment)

    p = sub.add_parser("allocate", help="allocate a campaign budget")
    p.add_argument("campaign_id")
    p.set_defaults(func=cmd_allocate)

    p = sub.add_parser("brief", help="generate a creative brief")
    p.add_argument("campaign_id")
    p.set_defaults(func=cmd_brief)

    p = sub.add_parser("approve-brief", help="approve a creative brief")
    p.add_argument("campaign_id")
    p.set_defaults(func=cmd_approve_brief)

    p = sub.add_parser("checklist", help="show a campaign's launch checklist")
    p.add_argument("campaign_id")
    p.set_defaults(func=cmd_checklist)

    p = sub.add_parser("check", help="complete a checklist item")
    p.add_argument("campaign_id")
    p.add_argument("item")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("stage", help="stage a campaign for approval")
    p.add_argument("campaign_id")
    p.set_defaults(func=cmd_stage)

    p = sub.add_parser("approve", help="approve a staged campaign (named approver)")
    p.add_argument("campaign_id")
    p.add_argument("--approver", required=True)
    p.set_defaults(func=cmd_approve)

    p = sub.add_parser("reject", help="reject a staged campaign")
    p.add_argument("campaign_id")
    p.add_argument("--approver", required=True)
    p.add_argument("--reason", required=True)
    p.set_defaults(func=cmd_reject)

    p = sub.add_parser("launch", help="launch an approved campaign")
    p.add_argument("campaign_id")
    p.set_defaults(func=cmd_launch)

    p = sub.add_parser("spend", help="record spend (approved/launched only)")
    p.add_argument("campaign_id")
    p.add_argument("channel")
    p.add_argument("amount", type=float)
    p.set_defaults(func=cmd_spend)

    p = sub.add_parser("lift", help="measure lift vs the fixed holdout")
    p.add_argument("campaign_id")
    p.add_argument("exposed_n", type=int)
    p.add_argument("exposed_conversions", type=int)
    p.add_argument("holdout_conversions", type=int)
    p.set_defaults(func=cmd_lift)

    p = sub.add_parser("alerts", help="run alert rules")
    p.set_defaults(func=cmd_alerts)

    p = sub.add_parser("stats", help="show book stats")
    p.set_defaults(func=cmd_stats)

    p = sub.add_parser("show", help="show a campaign and its state")
    p.add_argument("campaign_id")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("serve", help="serve the REST API + admin console")
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("demo", help="run the fictional Fernwood Retail demo")
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser("eval", help="run the golden eval")
    p.set_defaults(func=cmd_eval)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)
