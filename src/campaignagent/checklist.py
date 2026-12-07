"""Launch checklists: per-campaign, dependency-ordered.

Items must be completed in order: audience_locked -> budget_approved ->
brief_approved -> tracking_configured -> legal_review. Completing an
item out of order is refused. A campaign is launch-ready only when every
item is complete.
"""

from __future__ import annotations

from datetime import date

from .models import (
    CHECKLIST_LABELS,
    CHECKLIST_ORDER,
    ChecklistItem,
    LaunchChecklist,
)


def new_checklist(campaign_id: str) -> LaunchChecklist:
    return LaunchChecklist(
        campaign_id=campaign_id,
        items=[
            ChecklistItem(key=key, label=CHECKLIST_LABELS[key])
            for key in CHECKLIST_ORDER
        ],
    )


def complete_item(
    checklist: LaunchChecklist, key: str, today: date
) -> ChecklistItem:
    """Mark one checklist item done, enforcing dependency order."""
    if key not in CHECKLIST_ORDER:
        raise ValueError(f"unknown checklist item {key!r}")
    index = CHECKLIST_ORDER.index(key)
    for earlier_key in CHECKLIST_ORDER[:index]:
        earlier = next(
            item for item in checklist.items if item.key == earlier_key
        )
        if not earlier.done:
            raise ValueError(
                f"cannot complete {key!r}: {earlier_key!r} must be "
                "completed first"
            )
    item = next(item for item in checklist.items if item.key == key)
    if item.done:
        raise ValueError(f"checklist item {key!r} is already complete")
    item.done = True
    item.completed_at = today
    return item


def checklist_status(checklist: LaunchChecklist) -> dict:
    return {
        "campaign_id": checklist.campaign_id,
        "ready": checklist.is_ready(),
        "pending": checklist.pending(),
        "items": [
            {"key": item.key, "label": item.label, "done": item.done}
            for item in checklist.items
        ],
    }
