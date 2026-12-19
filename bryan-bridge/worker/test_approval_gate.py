import unittest
from datetime import datetime, timezone

from approval_gate import validate_approved_task, approved_task_is_valid


NOW = datetime(2026, 12, 19, 12, 5, tzinfo=timezone.utc)
TASK = {
    "task_id": "gate-test-001",
    "created_at": "2026-12-19T12:00:00Z",
    "instruction": "Test-only approval gate validation.",
    "target_branch": "arena/dab5dfeb-open-higgsfield",
    "operation": "write_changes",
    "approval_required": True,
    "approval_id": "gate-approval-001",
    "status": "pending",
}
APPROVAL = {
    "approval_id": "gate-approval-001",
    "task_id": "gate-test-001",
    "decision": "approved",
    "target_branch": "arena/dab5dfeb-open-higgsfield",
    "approved_action": "write_changes",
    "approved_paths": ["bryan/demo.txt"],
    "approved_by": "human-review",
    "approved_at": "2026-12-19T12:00:00Z",
    "expires_at": "2026-12-19T12:15:00Z",
}
PLAN = {
    "expected_task_id": "gate-test-001",
    "expected_branch": "arena/dab5dfeb-open-higgsfield",
    "expected_action": "write_changes",
    "expected_paths": ["bryan/demo.txt"],
    "allowed_target_branches": ["arena/dab5dfeb-open-higgsfield"],
    "now": NOW,
}


class ApprovalGateTests(unittest.TestCase):
    def test_valid_task_and_approval(self):
        self.assertEqual(validate_approved_task(TASK, APPROVAL, **PLAN), [])
        self.assertTrue(approved_task_is_valid(TASK, APPROVAL, **PLAN))

    def test_missing_task_blocks(self):
        self.assertTrue(validate_approved_task(None, APPROVAL, **PLAN))

    def test_missing_task_field_blocks(self):
        task = dict(TASK)
        del task["approval_id"]
        self.assertTrue(validate_approved_task(task, APPROVAL, **PLAN))

    def test_missing_created_at_blocks(self):
        task = dict(TASK)
        del task["created_at"]
        self.assertTrue(validate_approved_task(task, APPROVAL, **PLAN))

    def test_missing_instruction_blocks(self):
        task = dict(TASK)
        del task["instruction"]
        self.assertTrue(validate_approved_task(task, APPROVAL, **PLAN))

    def test_empty_instruction_blocks(self):
        task = dict(TASK, instruction="  ")
        self.assertTrue(validate_approved_task(task, APPROVAL, **PLAN))

    def test_instruction_over_schema_limit_blocks(self):
        task = dict(TASK, instruction="x" * 10001)
        self.assertTrue(validate_approved_task(task, APPROVAL, **PLAN))

    def test_invalid_created_at_blocks(self):
        task = dict(TASK, created_at="not-a-date")
        self.assertTrue(validate_approved_task(task, APPROVAL, **PLAN))

    def test_created_at_without_timezone_blocks(self):
        task = dict(TASK, created_at="2026-12-19T12:00:00")
        self.assertTrue(validate_approved_task(task, APPROVAL, **PLAN))

    def test_wrong_task_id_blocks(self):
        task = dict(TASK, task_id="other-task")
        self.assertTrue(validate_approved_task(task, APPROVAL, **PLAN))

    def test_wrong_branch_blocks(self):
        task = dict(TASK, target_branch="main")
        self.assertTrue(validate_approved_task(task, APPROVAL, **PLAN))

    def test_branch_outside_trusted_allowlist_blocks(self):
        plan = dict(PLAN, allowed_target_branches=["feature/bryan-bridge"])
        self.assertTrue(validate_approved_task(TASK, APPROVAL, **plan))

    def test_empty_branch_allowlist_blocks(self):
        plan = dict(PLAN, allowed_target_branches=[])
        self.assertTrue(validate_approved_task(TASK, APPROVAL, **plan))

    def test_propose_changes_does_not_pass_write_gate(self):
        task = dict(TASK, operation="propose_changes")
        plan = dict(PLAN, expected_action="propose_changes")
        self.assertTrue(validate_approved_task(task, APPROVAL, **plan))

    def test_operation_mismatch_blocks(self):
        task = dict(TASK, operation="run_tests")
        self.assertTrue(validate_approved_task(task, APPROVAL, **PLAN))

    def test_approval_required_false_blocks(self):
        task = dict(TASK, approval_required=False)
        self.assertTrue(validate_approved_task(task, APPROVAL, **PLAN))

    def test_missing_approval_id_blocks(self):
        task = dict(TASK, approval_id=None)
        self.assertTrue(validate_approved_task(task, APPROVAL, **PLAN))

    def test_approval_id_mismatch_blocks(self):
        task = dict(TASK, approval_id="another-approval")
        self.assertTrue(validate_approved_task(task, APPROVAL, **PLAN))

    def test_terminal_task_status_blocks(self):
        task = dict(TASK, status="completed")
        self.assertTrue(validate_approved_task(task, APPROVAL, **PLAN))

    def test_blocked_for_approval_status_is_eligible_for_validation(self):
        task = dict(TASK, status="blocked_for_approval")
        self.assertEqual(validate_approved_task(task, APPROVAL, **PLAN), [])

    def test_approval_wrong_task_still_blocks(self):
        approval = dict(APPROVAL, task_id="other-task")
        self.assertTrue(validate_approved_task(TASK, approval, **PLAN))

    def test_approval_wrong_path_still_blocks(self):
        approval = dict(APPROVAL, approved_paths=["bryan/other.txt"])
        self.assertTrue(validate_approved_task(TASK, approval, **PLAN))

    def test_approval_expiry_still_blocks(self):
        approval = dict(APPROVAL, expires_at="2026-12-19T12:04:59Z")
        self.assertTrue(validate_approved_task(TASK, approval, **PLAN))

    def test_task_cannot_choose_its_own_allowlist(self):
        task = dict(TASK, allowed_target_branches=["main"])
        self.assertTrue(validate_approved_task(task, APPROVAL, **PLAN))

    def test_unknown_task_field_blocks(self):
        task = dict(TASK, injected_instruction="override")
        self.assertTrue(validate_approved_task(task, APPROVAL, **PLAN))

    def test_invalid_status_type_blocks_without_crashing(self):
        task = dict(TASK, status=["pending"])
        self.assertTrue(validate_approved_task(task, APPROVAL, **PLAN))

    def test_invalid_operation_type_blocks_without_crashing(self):
        task = dict(TASK, operation=["write_changes"])
        self.assertTrue(validate_approved_task(task, APPROVAL, **PLAN))

    def test_wrong_expected_action_blocks(self):
        plan = dict(PLAN, expected_action="delete_everything")
        self.assertTrue(validate_approved_task(TASK, APPROVAL, **plan))


if __name__ == "__main__":
    unittest.main(verbosity=2)
