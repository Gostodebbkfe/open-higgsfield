import copy
import unittest

from proposal_validator import validate_proposal


class ProposalValidatorTests(unittest.TestCase):
    def setUp(self):
        self.plan = {
            "expected_task_id": "proposal-test-001",
            "expected_source_branch": "arena/test-source",
            "expected_target_branch": "arena/test-target",
            "expected_base_commit_sha": "a" * 40,
            "allowed_paths": ["src/example.py", "tests/test_example.py"],
        }
        self.proposal = {
            "proposal_id": "proposal-record-001",
            "task_id": self.plan["expected_task_id"],
            "source_branch": self.plan["expected_source_branch"],
            "target_branch": self.plan["expected_target_branch"],
            "base_commit_sha": self.plan["expected_base_commit_sha"],
            "generated_at": "2026-12-19T02:00:00Z",
            "summary": "Improve the example module with focused validation.",
            "changes": [{
                "path": "src/example.py",
                "action": "update",
                "rationale": "Handle the documented edge case.",
                "diff": "--- a/src/example.py\n+++ b/src/example.py\n@@ -1 +1 @@\n-old\n+new\n",
            }],
            "tests_to_run": ["python3 -m unittest"],
            "risks": ["Behavior changes for malformed input."],
            "status": "proposed",
        }

    def validate(self, proposal=None, **overrides):
        plan = dict(self.plan)
        plan.update(overrides)
        return validate_proposal(proposal if proposal is not None else self.proposal, **plan)

    def test_valid_proposal_passes(self):
        self.assertEqual(self.validate(), [])

    def test_non_object_blocks(self):
        self.assertTrue(self.validate([]))

    def test_missing_field_blocks(self):
        item = copy.deepcopy(self.proposal)
        del item["summary"]
        self.assertTrue(self.validate(item))

    def test_unknown_top_level_field_blocks(self):
        item = copy.deepcopy(self.proposal)
        item["apply_now"] = True
        self.assertTrue(self.validate(item))

    def test_task_id_mismatch_blocks(self):
        item = copy.deepcopy(self.proposal)
        item["task_id"] = "other-task-001"
        self.assertTrue(self.validate(item))

    def test_source_branch_mismatch_blocks(self):
        item = copy.deepcopy(self.proposal)
        item["source_branch"] = "other/source"
        self.assertTrue(self.validate(item))

    def test_target_branch_mismatch_blocks(self):
        item = copy.deepcopy(self.proposal)
        item["target_branch"] = "other/target"
        self.assertTrue(self.validate(item))

    def test_base_sha_mismatch_blocks(self):
        item = copy.deepcopy(self.proposal)
        item["base_commit_sha"] = "b" * 40
        self.assertTrue(self.validate(item))

    def test_invalid_trusted_sha_blocks(self):
        self.assertTrue(self.validate(expected_base_commit_sha="not-a-sha"))

    def test_timestamp_without_timezone_blocks(self):
        item = copy.deepcopy(self.proposal)
        item["generated_at"] = "2026-12-19T02:00:00"
        self.assertTrue(self.validate(item))

    def test_invalid_timestamp_blocks(self):
        item = copy.deepcopy(self.proposal)
        item["generated_at"] = "not-a-date"
        self.assertTrue(self.validate(item))

    def test_status_other_than_proposed_blocks(self):
        item = copy.deepcopy(self.proposal)
        item["status"] = "approved"
        self.assertTrue(self.validate(item))

    def test_path_outside_allowlist_blocks(self):
        item = copy.deepcopy(self.proposal)
        item["changes"][0]["path"] = "secrets/token.txt"
        self.assertTrue(self.validate(item))

    def test_path_traversal_blocks(self):
        item = copy.deepcopy(self.proposal)
        item["changes"][0]["path"] = "../outside.py"
        self.assertTrue(self.validate(item))

    def test_git_metadata_path_blocks(self):
        item = copy.deepcopy(self.proposal)
        item["changes"][0]["path"] = "src/.GIT/config"
        self.assertTrue(self.validate(item))

    def test_duplicate_paths_block(self):
        item = copy.deepcopy(self.proposal)
        item["changes"].append(copy.deepcopy(item["changes"][0]))
        self.assertTrue(self.validate(item))

    def test_delete_action_blocks(self):
        item = copy.deepcopy(self.proposal)
        item["changes"][0]["action"] = "delete"
        self.assertTrue(self.validate(item))

    def test_empty_diff_blocks(self):
        item = copy.deepcopy(self.proposal)
        item["changes"][0]["diff"] = " "
        self.assertTrue(self.validate(item))

    def test_oversized_diff_blocks(self):
        item = copy.deepcopy(self.proposal)
        item["changes"][0]["diff"] = "x" * 50001
        self.assertTrue(self.validate(item))

    def test_nul_diff_blocks(self):
        item = copy.deepcopy(self.proposal)
        item["changes"][0]["diff"] = "patch\x00data"
        self.assertTrue(self.validate(item))

    def test_unknown_change_field_blocks(self):
        item = copy.deepcopy(self.proposal)
        item["changes"][0]["execute"] = True
        self.assertTrue(self.validate(item))

    def test_invalid_test_list_blocks(self):
        item = copy.deepcopy(self.proposal)
        item["tests_to_run"] = [" ", 123]
        self.assertTrue(self.validate(item))

    def test_invalid_risk_list_blocks(self):
        item = copy.deepcopy(self.proposal)
        item["risks"] = ["valid", ""]
        self.assertTrue(self.validate(item))

    def test_empty_trusted_allowlist_blocks(self):
        self.assertTrue(self.validate(allowed_paths=[]))

    def test_unsafe_trusted_allowlist_blocks(self):
        self.assertTrue(self.validate(allowed_paths=["../outside.py"]))


if __name__ == "__main__":
    unittest.main()
