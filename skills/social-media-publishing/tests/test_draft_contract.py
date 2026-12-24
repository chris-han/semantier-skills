from dataclasses import replace
import hashlib
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from draft_contract import (
    Artifact, BrowserTarget, Intent, Receipt, Status,
    Action, check_import, choose_action, verify_readback, Witness,
)


class DraftContractTests(unittest.TestCase):
    def setUp(self):
        self.data = b"exact authorized Word bytes"
        self.artifact = Artifact("project-a", "artifact-a", 3,
                                 hashlib.sha256(self.data).hexdigest(), len(self.data))
        self.target = BrowserTarget("session-a", "guest-a", "lease-a", "https://mp.weixin.qq.com",
                                    "account-a", "page-generation-a")
        self.intent = Intent("request-a", self.target, self.artifact, "draft_only")

    def test_exact_binding(self):
        self.assertEqual(check_import(self.intent, self.intent, self.artifact, self.target, self.data), Action.IMPORT)

    def test_cross_project_scope(self):
        bad = replace(self.artifact, project_ref="project-b")
        self.assertEqual(check_import(self.intent, self.intent, bad, self.target, self.data), Action.BLOCKED)

    def test_wrong_version_or_bytes(self):
        for bad in (replace(self.artifact, revision=4), replace(self.artifact, content_sha256="0"*64)):
            self.assertEqual(check_import(self.intent, self.intent, bad, self.target, self.data), Action.BLOCKED)
        self.assertEqual(check_import(self.intent, self.intent, self.artifact, self.target, b"wrong"), Action.BLOCKED)

    def test_target_or_account_or_lease_changed(self):
        for wrong in (replace(self.target, account_ref="other"), replace(self.target, lease_ref="other"),
                      replace(self.target, guest_ref="other"), replace(self.target, page_generation="new"),
                      replace(self.target, origin="https://mp.weixin.qq.com.invalid")):
            self.assertEqual(check_import(self.intent, self.intent, self.artifact, wrong, self.data), Action.BLOCKED)

    def test_mode_or_authority_mismatch(self):
        self.assertEqual(check_import(replace(self.intent, effect="publish"), self.intent, self.artifact, self.target, self.data), Action.BLOCKED)
        self.assertEqual(check_import(self.intent, None, self.artifact, self.target, self.data), Action.BLOCKED)

    def test_same_request_changed_revision_is_conflict(self):
        changed = replace(self.intent, artifact=replace(self.artifact, revision=4))
        prior = Receipt(self.intent, Status.PREFILLED)
        self.assertEqual(choose_action(changed, prior, preview_verified=True, native_draft_control=True), Action.BLOCKED)

    def test_unknown_or_verified_is_never_a_second_write(self):
        for state in (Status.SAVE_UNKNOWN, Status.DRAFT_SAVED_VERIFIED, Status.AWAITING_USER_PUBLICATION):
            self.assertEqual(choose_action(self.intent, Receipt(self.intent, state),
                                           preview_verified=True, native_draft_control=True), Action.READBACK)

    def test_draft_save_requires_native_draft_only_control_and_preview(self):
        prior=Receipt(self.intent, Status.PREFILLED)
        self.assertEqual(choose_action(self.intent, prior, preview_verified=True, native_draft_control=True), Action.RESERVE_SAVE)
        self.assertEqual(choose_action(self.intent, prior, preview_verified=True, native_draft_control=False), Action.BLOCKED)
        self.assertEqual(choose_action(self.intent, prior, preview_verified=False, native_draft_control=True), Action.BLOCKED)

    def test_prerender_or_failure_is_not_save(self):
        self.assertEqual(choose_action(self.intent, None, preview_verified=False, native_draft_control=False), Action.VERIFY_IMPORT)
        self.assertEqual(choose_action(self.intent, Receipt(self.intent, Status.FAILED),
                                        preview_verified=True, native_draft_control=True), Action.BLOCKED)

    def test_reopen_verifies_every_witness(self):
        witness = Witness("Title", ("heading","body","end"), ("heading",), (("A","B"),("1","2")), ("observed-image",))
        self.assertTrue(verify_readback(witness,witness, draft_identity="draft-1", account_matches=True, reopened_from_list=True))
        for bad in (replace(witness,title="wrong"), replace(witness,body=("heading","body")), replace(witness,headers=()),
                    replace(witness,tables=()), replace(witness,images=())):
            self.assertFalse(verify_readback(witness,bad,draft_identity="draft-1",account_matches=True,reopened_from_list=True))
        self.assertFalse(verify_readback(witness,witness,draft_identity="",account_matches=True,reopened_from_list=True))
        self.assertFalse(verify_readback(witness,witness,draft_identity="draft-1",account_matches=False,reopened_from_list=True))
        self.assertFalse(verify_readback(witness,witness,draft_identity="draft-1",account_matches=True,reopened_from_list=False))


if __name__ == "__main__":
    unittest.main()
