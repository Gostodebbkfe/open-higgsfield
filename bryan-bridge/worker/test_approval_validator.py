import unittest
from datetime import datetime, timezone

from approval_validator import validate_approval, approval_is_valid


NOW = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)
BASE = {
    "approval_id": "approval-test-002",
    "task_id": "approval-dry-run-001",
    "decision": "approved",
    "target_branch": "arena/dab5dfeb-open-higgsfield",
    "approved_action": "write_changes",
    "approved_paths": ["bryan/demo/approval_dry_run.txt"],
    "approved_by": "human-test",
    "approved_at": "2026-12-19T12:00:00Z",
    "expires_at": "2026-12-19T12:15:00Z",
    "notes": "SIMULATION ONLY",
}
EXPECTED = {
    "task_id": "approval-dry-run-001",
    "target_branch": "arena/dab5dfeb-open-higgsfield",
    "action": "write_changes",
    "requested_paths": ["bryan/demo/approval_dry_run.txt"],
    "now": NOW,
}


class ApprovalValidatorTests(unittest.TestCase):
    def test_valid_exact_scope(self):
        self.assertEqual(validate_approval(BASE, **EXPECTED), [])
        self.assertTrue(approval_is_valid(BASE, **EXPECTED))

    def test_missing_approval_blocks(self):
        self.assertTrue(validate_approval(None, **EXPECTED))

    def test_expired_approval_blocks(self):
        approval = dict(BASE, expires_at="2026-12-19T11:59:59Z")
        self.assertTrue(validate_approval(approval, **EXPECTED))

    def test_lifetime_over_fifteen_minutes_blocks(self):
        approval = dict(BASE, expires_at="2026-12-19T12:15:01Z")
        self.assertTrue(validate_approval(approval, **EXPECTED))

    def test_wrong_task_blocks(self):
        self.assertTrue(validate_approval(dict(BASE, task_id="another-task"), **EXPECTED))

    def test_wrong_branch_blocks(self):
        self.assertTrue(validate_approval(dict(BASE, target_branch="main"), **EXPECTED))

    def test_unapproved_path_blocks(self):
        approval = dict(BASE, approved_paths=["bryan/other.txt"])
        self.assertTrue(validate_approval(approval, **EXPECTED))

    def test_extra_path_blocks(self):
        approval = dict(BASE, approved_paths=BASE["approved_paths"] + ["bryan/extra.txt"])
        self.assertTrue(validate_approval(approval, **EXPECTED))

    def test_wrong_action_blocks(self):
        self.assertTrue(validate_approval(dict(BASE, approved_action="run_tests"), **EXPECTED))

    def test_future_approval_blocks(self):
        approval = dict(BASE, approved_at="2026-12-19T12:01:00Z")
        self.assertTrue(validate_approval(approval, **EXPECTED))

    def test_path_traversal_blocks(self):
        approval = dict(BASE, approved_paths=["bryan/../secret.txt"])
        self.assertTrue(validate_approval(approval, **EXPECTED))

    def test_wildcard_path_blocks(self):
        approval = dict(BASE, approved_paths=["bryan/*.txt"])
        self.assertTrue(validate_approval(approval, **EXPECTED))

    def test_git_metadata_path_blocks(self):
        approval = dict(BASE, approved_paths=[".git/config"])
        self.assertTrue(validate_approval(approval, **EXPECTED))

    def test_nested_git_metadata_path_blocks(self):
        approval = dict(BASE, approved_paths=["bryan/.git/config"])
        self.assertTrue(validate_approval(approval, **EXPECTED))

    def test_case_insensitive_git_metadata_path_blocks(self):
        approval = dict(BASE, approved_paths=["bryan/.GIT/config"])
        self.assertTrue(validate_approval(approval, **EXPECTED))

    def test_timezone_required(self):
        approval = dict(BASE, approved_at="2026-12-19T11:55:00")
        self.assertTrue(validate_approval(approval, **EXPECTED))

    def test_unknown_field_blocks(self):
        approval = dict(BASE, extra_instruction="do something else")
        self.assertTrue(validate_approval(approval, **EXPECTED))


if __name__ == "__main__":
    unittest.main(verbosity=2)
