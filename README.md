# ai-campaign-agent

A production-grade marketing campaign planner for a fictional demo
brand, **Fernwood Retail**. Given customer records, it validates
intake, profiles rule-based audience segments, allocates campaign
budgets across channels with weighted scores, generates creative
briefs (rules decide, an LLM only suggests copy), tracks launch
checklists, measures lift against a holdout fixed at campaign
creation, and stages every campaign launch behind an explicit
named-approver gate — a campaign is never auto-launched and no spend
is ever recorded without approval. When a segment or a holdout is too
small to trust, the system abstains instead of inventing a profile or
a lift number.

**All demo data is fictional.** The brand "Fernwood Retail", every
customer, campaign, audience, date and number is invented. This is a
demo with synthetic data, not real marketing advice — never point it
at a real ad account or real customer data without checking your
privacy and data-handling obligations first.

Stdlib-only Python 3.12 — no third-party dependencies.

## What it does

- **Campaign/audience intake** (JSONL or JSON) with strict validation.
  A file is wholesale-rejected on any invalid record, and the error
  names the bad line and field. Duplicate campaign ids are rejected
  (within a file and against the existing book), and campaigns naming
  an unknown audience segment are refused.
- **Audience segmentation**: rule-based RFM segments (recency,
  frequency, monetary value, category affinity) — VIP Whales,
  Champions, Loyalists, New Customers, At-Risk Lapsed, Browsers —
  checked in priority order so every customer lands in exactly one
  segment. Each segment reports its size, its named defining rules,
  and profile stats; a segment below the minimum customer count
  abstains (`insufficient_data`) instead of being profiled on too few
  customers.
- **Channel-mix and budget allocation**: a campaign budget is split
  across email, social, search, display and influencer by per-segment
  weighted scores, with a per-channel reason. The total always equals
  the budget exactly (largest-remainder rounding to cents), never
  more. A channel whose share falls below the minimum-spend floor
  gets $0 with a named reason, and its share is redistributed over
  the surviving channels.
- **Creative-brief generation**: FakeLLM + OpenAI-compatible provider
  adapter (API key from env only, never hardcoded). Rules decide the
  tone, key message, CTA and the mandatory compliance notes; the LLM
  only suggests headline options, and a provider failure falls back
  to rules-based headlines. Generation refuses when the campaign has
  no approved audience (segment missing or `insufficient_data`) or no
  approved budget.
- **Launch checklists**: per-campaign checklist (audience locked,
  budget approved, brief approved, tracking configured, legal review)
  with dependency order — an item cannot be completed before the ones
  it depends on. A campaign cannot be marked launch-ready until all
  items are complete.
- **Lift measurement against a holdout**: exposed vs holdout
  conversion comparison with lift %, and a confidence note. The
  holdout is fixed at campaign creation — the measurement always uses
  the campaign's stored holdout size, so a caller can never swap in a
  smaller or more favourable holdout, and exposed counts cannot exceed
  the audience left after the holdout. When the holdout is too small,
  the measurement abstains (`insufficient_data`).
- **Approval gate**: campaign launches live staged → approved →
  launched, with rejection possible only from staged. Approving or
  rejecting requires the approver to be the campaign's named approver.
  A second approval is refused, approving a rejected campaign is
  refused, launching a staged (unapproved) campaign is refused, and
  launching with an incomplete checklist is refused. Every refusal
  names the reason. Spend is recorded only after approval.
- **Alerts** on threshold breaches (budget utilisation, low holdout
  size, launch backlog, underperforming lift) with severity and
  persisted cooldowns, so a second identical run fires 0 alerts.
- **Providers**: a deterministic offline FakeLLM plus an
  OpenAI-compatible provider. Rules decide; the LLM only drafts
  headlines. A provider failure falls back to rules-based copy.
- **Persistence**: atomic JSON store + append-only JSONL audit log.
- **Serve** a stdlib REST API + light-theme HTML admin console
  (campaigns, segments, stats, alerts, audit, and approve/launch
  forms).

## Architecture

```
src/campaignagent/
├── config.py          explicit kwargs > AI_CAMPAIGN_* env vars; explicit data_dir only
├── models.py          Customer, AudienceSegment, Campaign,
│                      ChannelAllocation, CreativeBrief, LaunchChecklist,
│                      LiftReport, SpendRecord, Alert, CampaignBook
├── intake.py          strict validation (wholesale-reject, names the bad field),
│                      duplicate detection, unknown-segment refusal
├── segmentation.py    rule-based RFM segments, priority order, honest
│                      insufficient_data abstention
├── allocation.py      per-segment channel weights, largest-remainder
│                      rounding, minimum-spend floor
├── briefs.py          rules decide tone/message/CTA/compliance; LLM
│                      only suggests headlines; refusal without an
│                      approved audience or budget
├── checklist.py       dependency-ordered launch checklist
├── lift.py            exposed vs fixed-holdout lift, honest
│                      insufficient_data abstention
├── approval.py        campaign lifecycle + the named-approver gate;
│                      spend only after approval
├── alerts.py          threshold rules, severity, persisted cooldowns
├── providers.py       LLMProvider protocol; deterministic offline FakeProvider;
│                      OpenAI-compatible adapter via env only (never used by tests/demo)
├── store.py           atomic JSON store + append-only JSONL audit log
├── engine.py          orchestrates intake → segmentation → allocation →
│                      brief → checklist → approval → launch/spend;
│                      lift; alerts; stats
├── demo.py            fictional Fernwood Retail (2,392 customers,
│                      4 campaigns, 25% holdouts)
├── api.py             stdlib http.server REST API + HTML admin console
└── cli.py             ingest-customers / ingest-campaigns / segment /
                       allocate / brief / approve-brief / checklist /
                       check / stage / approve / reject / launch /
                       spend / lift / alerts / stats / show / serve /
                       demo / eval
eval/golden_eval.py    72 named checks with hand-computed expectations
examples/              small fictional Fernwood samples (JSONL)
tests/                 unittest, one file per module
```

## How to run

```bash
# Demo (fictional Fernwood Retail, 2,392 customers, 4 campaigns)
PYTHONPATH=src python3 -m campaignagent --data-dir /tmp/ca-demo demo

# Your own customers + campaigns (JSONL, or a JSON list/book)
PYTHONPATH=src python3 -m campaignagent --data-dir /tmp/ca-data ingest-customers examples/fernwood_customers.jsonl
PYTHONPATH=src python3 -m campaignagent --data-dir /tmp/ca-data segment
PYTHONPATH=src python3 -m campaignagent --data-dir /tmp/ca-data ingest-campaigns examples/fernwood_campaigns.jsonl
PYTHONPATH=src python3 -m campaignagent --data-dir /tmp/ca-data allocate CMP-EX-001
PYTHONPATH=src python3 -m campaignagent --data-dir /tmp/ca-data brief CMP-EX-001
PYTHONPATH=src python3 -m campaignagent --data-dir /tmp/ca-data approve-brief CMP-EX-001
PYTHONPATH=src python3 -m campaignagent --data-dir /tmp/ca-data checklist CMP-EX-001
PYTHONPATH=src python3 -m campaignagent --data-dir /tmp/ca-data check CMP-EX-001 audience_locked
PYTHONPATH=src python3 -m campaignagent --data-dir /tmp/ca-data stage CMP-EX-001
PYTHONPATH=src python3 -m campaignagent --data-dir /tmp/ca-data approve CMP-EX-001 --approver "Maya Okafor"
PYTHONPATH=src python3 -m campaignagent --data-dir /tmp/ca-data reject CMP-EX-001 --approver "Maya Okafor" --reason "budget too high"
PYTHONPATH=src python3 -m campaignagent --data-dir /tmp/ca-data launch CMP-EX-001
PYTHONPATH=src python3 -m campaignagent --data-dir /tmp/ca-data spend CMP-EX-001 email 4200
PYTHONPATH=src python3 -m campaignagent --data-dir /tmp/ca-data lift CMP-EX-001 300 24 6
PYTHONPATH=src python3 -m campaignagent --data-dir /tmp/ca-data show CMP-EX-001
PYTHONPATH=src python3 -m campaignagent --data-dir /tmp/ca-data alerts
PYTHONPATH=src python3 -m campaignagent --data-dir /tmp/ca-data stats

# Admin console (http://127.0.0.1:8084/)
PYTHONPATH=src python3 -m campaignagent --data-dir /tmp/ca-data serve

# Golden eval
PYTHONPATH=src python3 eval/golden_eval.py
```

Configuration is explicit kwargs > `AI_CAMPAIGN_*` env vars. The
data directory is explicit-only (`--data-dir` or
`AI_CAMPAIGN_DATA_DIR`); the code never writes to your home
directory or any implicit path.

## Test results

Run with `PYTHONPATH=src python3 -m unittest discover -s tests -t .`
(Python 3.12.3, stdlib unittest). All suites passing:

| Suite | Tests |
|---|---|
| test_config | 8 |
| test_models | 11 |
| test_store | 5 |
| test_intake | 19 |
| test_segmentation | 11 |
| test_allocation | 8 |
| test_briefs | 7 |
| test_checklist | 7 |
| test_lift | 10 |
| test_approval | 19 |
| test_alerts | 10 |
| test_providers | 6 |
| test_engine | 15 |
| test_demo | 9 |
| test_api | 10 |
| test_cli | 11 |
| **Total** | **166** |

Golden eval: **72/72 passed**
(`PYTHONPATH=src python3 eval/golden_eval.py` — checks include strict
intake naming the bad line and field (bad email, duplicate campaign id
in file, bad objective, unknown segment), segmentation math (3
champions, avg spend $1,666.67, avg purchases 8.0, top category home;
2 loyalists, avg spend $400.00; new/VIP abstain), allocation math
(champions $12,000 → email $4,200, social $3,000, search $2,400,
display $960, influencer $1,440; the $300 floor case excludes display
and influencer and redistributes to $131.25 / $93.75 / $75.00), brief
refusals (insufficient audience, no budget), checklist ordering,
lift math (8% vs 5% → +60.00% lift; 4% vs 5.6% → −28.57%;
abstention on a 50-customer holdout and on zero holdout conversions),
the approval gate (approve a draft refused, wrong approver refused,
re-approval refused, launch with an incomplete checklist refused,
spend on a staged campaign refused), the alert rules (budget
utilisation fires at 90% and the cooldown suppresses the re-fire),
and the demo aggregates.)

## Demo verification

`--data-dir /tmp/ca-demo demo` produces: 2,392 customers in 6
segments — VIP 12 (`insufficient_data`), Champions 400, Loyalists
700, New 500, At-Risk 300, Browsers 480 (5 profiled); 4 campaigns
with 25% holdouts fixed at creation (CMP-001 100, CMP-002 75,
CMP-003 125, CMP-004 3); allocations totalling $29,000
(CMP-001 $12,000, CMP-002 $8,000, CMP-003 $5,000, CMP-004 $4,000);
3 briefs (CMP-004's is refused — its VIP segment is too small to
profile); **CMP-001 approved by Maya Okafor and launched**,
CMP-003 approved by Priya Nair, CMP-002 and CMP-004 staged;
**$11,000 spent on CMP-001** (91.7% of its $12,000 budget);
**lift +33.33% for CMP-001** (8.0% exposed vs 6.0% holdout,
directional) and **−28.57% for CMP-003** (4.0% vs 5.6%);
CMP-004's lift abstains (3-customer holdout); **5 alerts fired, of
4 kinds** (budget utilisation — CMP-001 at 91.7%; low holdout size —
CMP-002's 75 and CMP-004's 3; launch backlog — CMP-002 staged since
2026-11-27; underperforming lift — CMP-003 at −28.57%). Gate verified
live: `approve CMP-001 --approver "Tom Reyes"` is refused (not the
campaign's named approver — Maya Okafor is); a second approval of
CMP-001 is refused ("already approved"); `launch CMP-002` is refused
(status is staged — approval is required first); `spend CMP-002
email 50` is refused (spend requires an approved campaign). The demo
is seeded, so the same output repeats across fresh data directories.

## Honest limitations

- Segments are fixed RFM rules, not learned clusters; they do not
  adapt to a real customer base, and the priority order means a
  customer who matches an earlier rule never appears in a later one.
- Channel weights are fixed per-segment affinities, not measured
  performance — real allocation should be re-fit from observed
  channel returns.
- Lift is a simple two-proportion comparison with no significance
  test; the confidence note is a sample-size heuristic, not a
  p-value.
- The brief's headlines are drafted by a deterministic offline
  template by default; the optional OpenAI-compatible adapter needs a
  reachable endpoint and key, and its draft is never checked for
  accuracy.
- Alerts are threshold checks over the local book, not a live
  monitoring system; spend, conversions and dates come from the book
  as entered.

## License

MIT — see `LICENSE`.
