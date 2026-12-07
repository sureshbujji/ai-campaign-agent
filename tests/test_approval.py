import unittest
from datetime import date

from campaignagent import approval
from campaignagent.models import Campaign, LaunchChecklist, ChecklistItem

TODAY = date(2026, 12, 5)


def _campaign(status="draft"):
    return Campaign(
        "CMP-1", "Spring", "champions", "drive_repeat_purchase", 12000.0,
        "Maya Okafor", date(2026, 12, 7), date(2027, 1, 31), 10.0,
        status=status,
    )


def _ready_checklist():
    return LaunchChecklist(
        "CMP-1",
        [ChecklistItem(k, k, done=True) for k in
         ("audience_locked", "budget_approved", "brief_approved",
          "tracking_configured", "legal_review")],
    )


def _incomplete_checklist():
    return LaunchChecklist(
        "CMP-1",
        [ChecklistItem("audience_locked", "a", done=True),
         ChecklistItem("budget_approved", "b", done=False)],
    )


class TestApproval(unittest.TestCase):
    def test_stage_draft(self):
        campaigns = [_campaign()]
        staged = approval.stage_campaign(campaigns, "CMP-1", TODAY)
        self.assertEqual(staged.status, "staged")
        self.assertEqual(staged.staged_at, TODAY)

    def test_stage_non_draft_refused(self):
        campaigns = [_campaign(status="staged")]
        with self.assertRaisesRegex(ValueError, "not draft"):
            approval.stage_campaign(campaigns, "CMP-1", TODAY)

    def test_approve_happy_path(self):
        campaigns = [_campaign(status="staged")]
        approved = approval.approve_campaign(
            campaigns, "CMP-1", "Maya Okafor", TODAY
        )
        self.assertEqual(approved.status, "approved")
        self.assertEqual(approved.approved_by, "Maya Okafor")
        self.assertEqual(approved.approved_at, TODAY)

    def test_approve_wrong_approver_refused(self):
        campaigns = [_campaign(status="staged")]
        with self.assertRaisesRegex(ValueError, "not the campaign's named approver"):
            approval.approve_campaign(campaigns, "CMP-1", "Tom Reyes", TODAY)

    def test_approve_draft_refused(self):
        campaigns = [_campaign()]
        with self.assertRaisesRegex(ValueError, "not staged"):
            approval.approve_campaign(campaigns, "CMP-1", "Maya Okafor", TODAY)

    def test_reapproval_refused(self):
        campaigns = [_campaign(status="approved")]
        with self.assertRaisesRegex(ValueError, "already approved"):
            approval.approve_campaign(campaigns, "CMP-1", "Maya Okafor", TODAY)

    def test_approve_launched_refused(self):
        campaigns = [_campaign(status="launched")]
        with self.assertRaisesRegex(ValueError, "already launched"):
            approval.approve_campaign(campaigns, "CMP-1", "Maya Okafor", TODAY)

    def test_reject_happy_path(self):
        campaigns = [_campaign(status="staged")]
        rejected = approval.reject_campaign(
            campaigns, "CMP-1", "Maya Okafor", "budget too high", TODAY
        )
        self.assertEqual(rejected.status, "rejected")
        self.assertEqual(rejected.rejection_reason, "budget too high")

    def test_reject_requires_reason(self):
        campaigns = [_campaign(status="staged")]
        with self.assertRaisesRegex(ValueError, "rejection reason is required"):
            approval.reject_campaign(campaigns, "CMP-1", "Maya Okafor", "  ", TODAY)

    def test_reject_non_staged_refused(self):
        campaigns = [_campaign(status="approved")]
        with self.assertRaisesRegex(ValueError, "not staged"):
            approval.reject_campaign(campaigns, "CMP-1", "Maya Okafor", "x", TODAY)

    def test_approve_rejected_refused(self):
        campaigns = [_campaign(status="rejected")]
        with self.assertRaisesRegex(ValueError, "was rejected"):
            approval.approve_campaign(campaigns, "CMP-1", "Maya Okafor", TODAY)

    def test_launch_happy_path(self):
        campaigns = [_campaign(status="approved")]
        launched = approval.launch_campaign(
            campaigns, "CMP-1", _ready_checklist(), TODAY
        )
        self.assertEqual(launched.status, "launched")
        self.assertEqual(launched.launched_at, TODAY)

    def test_launch_staged_refused(self):
        campaigns = [_campaign(status="staged")]
        with self.assertRaisesRegex(ValueError, "approval.*required first"):
            approval.launch_campaign(
                campaigns, "CMP-1", _ready_checklist(), TODAY
            )

    def test_launch_incomplete_checklist_refused(self):
        campaigns = [_campaign(status="approved")]
        with self.assertRaisesRegex(ValueError, "checklist incomplete"):
            approval.launch_campaign(
                campaigns, "CMP-1", _incomplete_checklist(), TODAY
            )

    def test_launch_no_checklist_refused(self):
        campaigns = [_campaign(status="approved")]
        with self.assertRaisesRegex(ValueError, "checklist incomplete"):
            approval.launch_campaign(campaigns, "CMP-1", None, TODAY)

    def test_launch_twice_refused(self):
        campaigns = [_campaign(status="launched")]
        with self.assertRaisesRegex(ValueError, "already launched"):
            approval.launch_campaign(
                campaigns, "CMP-1", _ready_checklist(), TODAY
            )

    def test_spend_requires_approval(self):
        for status in ("draft", "staged", "rejected"):
            campaigns = [_campaign(status=status)]
            with self.assertRaisesRegex(
                ValueError, "spend requires an approved campaign"
            ):
                approval.record_spend(campaigns, "CMP-1", 100.0)

    def test_spend_allowed_when_approved_or_launched(self):
        for status in ("approved", "launched"):
            campaigns = [_campaign(status=status)]
            approval.record_spend(campaigns, "CMP-1", 100.0)  # no raise

    def test_unknown_campaign(self):
        with self.assertRaisesRegex(ValueError, "unknown campaign"):
            approval.approve_campaign([], "CMP-9", "Maya Okafor", TODAY)


if __name__ == "__main__":
    unittest.main()
