import unittest
from datetime import date

from campaignagent.checklist import (
    checklist_status,
    complete_item,
    new_checklist,
)

TODAY = date(2026, 12, 5)


class TestChecklist(unittest.TestCase):
    def test_new_checklist_has_five_items_in_order(self):
        checklist = new_checklist("CMP-1")
        self.assertEqual(
            [i.key for i in checklist.items],
            [
                "audience_locked",
                "budget_approved",
                "brief_approved",
                "tracking_configured",
                "legal_review",
            ],
        )
        self.assertFalse(checklist.is_ready())

    def test_complete_in_order(self):
        checklist = new_checklist("CMP-1")
        for key in (
            "audience_locked",
            "budget_approved",
            "brief_approved",
            "tracking_configured",
            "legal_review",
        ):
            complete_item(checklist, key, TODAY)
        self.assertTrue(checklist.is_ready())
        self.assertEqual(checklist.pending(), [])

    def test_out_of_order_refused(self):
        checklist = new_checklist("CMP-1")
        with self.assertRaisesRegex(ValueError, "must be completed first"):
            complete_item(checklist, "legal_review", TODAY)
        with self.assertRaisesRegex(ValueError, "must be completed first"):
            complete_item(checklist, "brief_approved", TODAY)

    def test_double_complete_refused(self):
        checklist = new_checklist("CMP-1")
        complete_item(checklist, "audience_locked", TODAY)
        with self.assertRaisesRegex(ValueError, "already complete"):
            complete_item(checklist, "audience_locked", TODAY)

    def test_unknown_item_refused(self):
        checklist = new_checklist("CMP-1")
        with self.assertRaisesRegex(ValueError, "unknown checklist item"):
            complete_item(checklist, "free_lunch", TODAY)

    def test_completed_at_recorded(self):
        checklist = new_checklist("CMP-1")
        item = complete_item(checklist, "audience_locked", TODAY)
        self.assertTrue(item.done)
        self.assertEqual(item.completed_at, TODAY)

    def test_status_dict(self):
        checklist = new_checklist("CMP-1")
        complete_item(checklist, "audience_locked", TODAY)
        status = checklist_status(checklist)
        self.assertFalse(status["ready"])
        self.assertEqual(status["pending"][0], "budget_approved")
        self.assertEqual(len(status["items"]), 5)


if __name__ == "__main__":
    unittest.main()
