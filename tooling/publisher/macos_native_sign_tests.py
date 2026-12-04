"""Checks for the local production signing boundary; no private key access."""
from pathlib import Path
import plistlib
import struct
import tempfile
import unittest

import macos_native_sign as s


class NativeSigningTests(unittest.TestCase):
    def test_only_first_private_same_repo_push_to_exact_workflow_and_commit(self):
        commit = "5"*40
        good = dict(repository=dict(full_name=s.REPO, private=True), head_repository=dict(full_name=s.REPO),
                    event="push", path=s.WORKFLOW, head_branch=s.BRANCH, head_sha=commit,
                    run_attempt=1, status="in_progress", conclusion=None)
        self.assertTrue(s.eligible(good, commit))
        for change in [dict(event="pull_request_target"), dict(head_sha="0"*40), dict(run_attempt=2),
                       dict(repository=dict(full_name=s.REPO, private=False)),
                       dict(head_repository=dict(full_name="outsider/project")), dict(head_branch="test"),
                       dict(path=".github/workflows/test.yml"), dict(status="completed", conclusion="failure")]:
            with self.subTest(change=change):
                self.assertFalse(s.eligible(good | change, commit))

    def test_only_matching_product_seal_and_entitlements_are_signed(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d/"MachO").write_bytes(bytes.fromhex("cffaedfe") + struct.pack("<I", 0x100000c))
            (d/"Requirement.bin").write_bytes(s.requirement(s.APP))
            info = dict(CFBundleIdentifier=s.APP, CFBundleExecutable="WeekGlacier", CFBundlePackageType="APPL",
                        CFBundleShortVersionString="0.22.12", CFBundleVersion="61")
            ent = {"com.apple.security.app-sandbox": True}
            (d/"Info.plist").write_bytes(plistlib.dumps(info))
            (d/"Entitlements.plist").write_bytes(plistlib.dumps(ent))
            cdhash = bytes(range(20))
            (d/"CodeResources").write_bytes(plistlib.dumps({"files2":{
                "XPCServices/WeekGlacierAccount.xpc": {"cdhash": cdhash}}}))
            component = {"cdhashes":[cdhash.hex()]}
            def check(**changes):
                a = dict(d=d, key="app-a-arm64", version="0.22.12+61", approved_entitlements=ent, component=component)
                return s.validate_request(**(a | changes))
            self.assertEqual(check(), s.APP)
            for diff in [dict(key="app-a-x64"), dict(version="0.22.13+62"),
                         dict(component={"cdhashes":[]}), dict(approved_entitlements={})]:
                with self.subTest(diff=diff), self.assertRaises(ValueError):
                    check(**diff)
            (d/"Requirement.bin").write_bytes(s.requirement(s.APP + ".other"))
            with self.assertRaisesRegex(ValueError, "requirement"):
                check()


if __name__ == "__main__":
    unittest.main()
