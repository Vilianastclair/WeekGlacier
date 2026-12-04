import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import release as app


class ReleaseTests(unittest.TestCase):
    def test_src_cleanup_error_does_not_override_the_build_result(self):
        for successful in (True, False):
            with self.subTest(successful=successful), tempfile.TemporaryDirectory() as name:
                job = Path(name)
                def git_step(source, *args):
                    if "remove" in args:
                        raise app.ReleaseError("working tree busy")
                with (patch.object(app, "git", side_effect=git_step),
                      patch.object(app, "announce"),
                      patch.object(app, "run", side_effect=None if successful else app.ReleaseError("compiler failed"))):
                    if successful:
                        app.isolated_build(job, self.spec, job, job / "package")
                    else:
                        with self.assertRaisesRegex(app.ReleaseError, "compiler failed"):
                            app.isolated_build(job, self.spec, job, job / "package")
                self.assertIn("working tree busy", (job / "cleanup.log").read_text(encoding="utf-8"))

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.installer = self.root / app.artifact_name("windows-x64", "0.22.7")
        self.installer.write_bytes(b"candidate installer")
        self.notes = self.root / "notes.md"
        self.notes.write_text("New version", encoding="utf-8")
        self.job = {"asset": app.integrity(self.installer)}
        self.spec = {"version": "0.22.7", "build": 56, "tag": "v0.22.7", "commit": "a" * 40,
                     "platform": "windows-x64", "path": self.root, "baseline": {"version": "0.22.6", "build": 55}}

    def test_versions_order_and_platform_inventory(self):
        self.assertEqual(app.client_version("name: weekglacier\nversion: 0.22.10+58\n"), ("0.22.10", 58))
        self.assertTrue(app.new_enough("0.22.10", 58, "0.22.9", 57))
        self.assertFalse(app.new_enough("0.22.10", 57, "0.22.9", 57))
        with self.assertRaises(app.ReleaseError):
            app.client_version("version: 0.22.10+058\n")
        windows = dict(tag_name="v0.22.6", draft=False, prerelease=False,
                       assets=[dict(name=app.artifact_name("windows-x64", "0.22.6"), state="uploaded")])
        android = dict(tag_name="v0.22.5", draft=False, prerelease=False,
                       assets=[dict(name=app.artifact_name("android-arm64", "0.22.5"), state="uploaded")])
        self.assertEqual(app.latest_download([android, windows], "windows-x64"), "0.22.6")
        self.assertEqual(app.latest_download([windows, android], "android-arm64"), "0.22.5")

    def test_windows_runtime_inventory_changes_with_payload(self):
        runtime = self.root / "runtime"
        runtime.mkdir()
        (runtime / "weekglacier.exe").write_bytes(b"client")
        helper = runtime / "weekglacier_updater.exe"
        with self.assertRaisesRegex(app.ReleaseError, "缺少正式运行文件"):
            app.runtime_inventory(runtime)
        helper.write_bytes(b"helper")
        inventory = app.runtime_inventory(runtime)
        helper.write_bytes(b"update")
        self.assertNotEqual(inventory, app.runtime_inventory(runtime))

    def test_cloud_preflight_failure_precedes_github_and_build(self):
        with (patch.object(app, "cloud", side_effect=app.ReleaseError("cloud approval unavailable")) as cloud,
              patch.object(app, "github_preflight") as github,
              patch.object(app, "prepare") as prepare):
            with self.assertRaisesRegex(app.ReleaseError, "cloud approval unavailable"):
                app.publish(self.root, self.spec, self.job, "publish", self.notes)
            cloud.assert_called_once_with("preflight", "windows-x64")
            github.assert_not_called()
            prepare.assert_not_called()

    def test_download_only_never_switches_cloud(self):
        with (patch.object(app, "cloud") as cloud, patch.object(app.cnb, "prepare") as cnb,
              patch.object(app.website, "switch") as website, patch.object(app, "github_preflight"),
              patch.object(app, "push_tag") as push, patch.object(app, "github_release", return_value=None),
              patch.object(app, "prepare", return_value=(self.job, self.installer, self.installer)),
              patch.object(app, "inspect", return_value=(self.spec, self.job)),
              patch.object(app, "publish_github") as github):
            app.publish(self.root, self.spec, self.job, "publish-download", self.notes)
        cloud.assert_not_called()
        cnb.assert_not_called()
        website.assert_not_called()
        push.assert_called_once_with(self.root, self.spec, dry_run=True)
        github.assert_called_once()
        self.assertEqual(app.file_json(self.root / "release.json")["stage"], "complete")

    def test_windows_release_stages_both_downloads_before_publication(self):
        stages = []
        self.job["windows_runtime"] = {}
        cnb_url = "https://example.test/cnb/download"
        redirect_base = {"target": "https://example.test/old"}

        def cloud(action, platform, *args):
            stages.append(action)
            return json.dumps({"verified": True})

        def step(name, result=None):
            def run(*args, **kwargs):
                stages.append(name)
                return result
            return run

        with (patch.object(app, "cloud", side_effect=cloud), patch.object(app, "github_preflight"),
              patch.object(app, "push_tag"), patch.object(app, "github_release", return_value=None),
              patch.object(app, "prepare", return_value=(self.job, self.installer, self.installer)),
              patch.object(app, "inspect", return_value=(self.spec, self.job)),
              patch.object(app, "runtime_inventory", return_value={}),
              patch.object(app.cnb, "preflight", side_effect=step("cnb_preflight")),
              patch.object(app.website, "preflight", side_effect=step("website_preflight", redirect_base)),
              patch.object(app.cnb, "prepare", side_effect=step("cnb_draft")),
              patch.object(app, "prepare_github", side_effect=step("github_draft")),
              patch.object(app, "promote_github", side_effect=step("github_public")),
              patch.object(app.cnb, "promote", side_effect=step("cnb_public", {"url": cnb_url})),
              patch.object(app.website, "switch", side_effect=step("website_switch", {"verified": True})) as redirect):
            app.publish(self.root, self.spec, self.job, "publish", self.notes)

        self.assertEqual(stages, ["preflight", "cnb_preflight", "website_preflight", "build", "cnb_draft",
                                  "github_draft", "github_public", "cnb_public", "website_switch", "publish"])
        redirect.assert_called_once_with("0.22.7", cnb_url, {
            **self.job["asset"], "range_start": 3, "range_bytes": b"didate installer".hex(),
        }, redirect_base)
        for name in ("cnb-publication.json", "website-publication.json", "update-publication.json"):
            self.assertTrue((self.root / name).is_file())
        self.assertEqual(app.file_json(self.root / "release.json")["stage"], "complete")

    def test_cnb_preflight_failure_stops_before_publication(self):
        with (patch.object(app, "cloud", return_value="{}"), patch.object(app, "github_preflight"),
              patch.object(app, "push_tag") as push, patch.object(app, "github_release", return_value=None),
              patch.object(app.cnb, "preflight", side_effect=RuntimeError("not logged in")),
              patch.object(app.cnb, "prepare") as cnb_prepare, patch.object(app, "prepare_github") as github_prepare,
              patch.object(app.website, "switch") as website_switch):
            with self.assertRaisesRegex(app.ReleaseError, "CNB：not logged in"):
                app.publish(self.root, self.spec, self.job, "publish", self.notes)
        push.assert_called_once_with(self.root, self.spec, dry_run=True)
        cnb_prepare.assert_not_called()
        github_prepare.assert_not_called()
        website_switch.assert_not_called()

    def test_resume_after_ambiguous_github_publication_without_reupload(self):
        state = {"tag": None, "release": None, "commands": []}
        uploaded = dict(name=self.installer.name, state="uploaded",
                        size=self.job["asset"]["bytes"], digest=self.job["asset"]["digest"])
        def gh_command(command, **kwargs):
            action = command[2]
            state["commands"].append(action)
            if action == "create":
                state["release"] = dict(id=7, draft=True, prerelease=False, body="New version", assets=[])
            elif action == "upload":
                state["release"]["assets"].append(uploaded)
            elif action == "edit":
                state["release"]["draft"] = False
                raise app.ReleaseError("lost connection after GitHub changed status")

        with (patch.object(app, "remote_tags", side_effect=lambda source, tag: {tag: state["tag"]}),
              patch.object(app, "push_tag", side_effect=lambda source, spec: state.update(tag=spec["commit"])),
              patch.object(app, "github_release", side_effect=lambda tag: copy.deepcopy(state["release"])),
              patch.object(app, "run", side_effect=gh_command),
              patch.object(app, "verify_download", return_value="https://example.test/release") as verify):
            with self.assertRaisesRegex(app.ReleaseError, "lost connection"):
                app.publish_github(self.root, self.spec, self.job, self.installer, self.notes)
            self.job = app.file_json(self.root / "release.json")
            app.publish_github(self.root, self.spec, self.job, self.installer, self.notes)
        self.assertEqual(state["commands"], ["create", "upload", "edit"])
        self.assertEqual(self.job["stage"], "github_public")
        verify.assert_called_once()

    def test_wrong_remote_asset_stops_before_promoting(self):
        release = dict(id=7, draft=True, prerelease=False, body="New version",
                       assets=[dict(name=self.installer.name, state="uploaded", size=1, digest="sha256:bad")])
        with (patch.object(app, "remote_tags", return_value={self.spec["tag"]: self.spec["commit"]}),
              patch.object(app, "github_release", return_value=release), patch.object(app, "run") as run):
            with self.assertRaisesRegex(app.ReleaseError, "内容与本次安装包不一致"):
                app.publish_github(self.root, self.spec, self.job, self.installer, self.notes)
            run.assert_not_called()

    def test_interrupted_empty_asset_is_retried_only_in_private_draft(self):
        starter = {"name": self.installer.name, "state": "starter", "size": 0, "id": 20}
        uploaded = {"name": self.installer.name, "state": "uploaded", "size": self.job["asset"]["bytes"],
                    "digest": self.job["asset"]["digest"]}
        def draft(assets):
            return dict(id=7, draft=True, prerelease=False, body="New version", assets=assets)
        with (patch.object(app, "remote_tags", return_value={self.spec["tag"]: self.spec["commit"]}),
              patch.object(app, "github_release", side_effect=[draft([starter]), draft([]), draft([uploaded])]),
              patch.object(app, "gh_api") as api, patch.object(app, "run") as run,
              patch.object(app, "verify_download", return_value="https://example.test/release")):
            app.publish_github(self.root, self.spec, self.job, self.installer, self.notes)
        api.assert_called_once_with("--method", "DELETE", f"repos/{app.REPO}/releases/assets/20")
        self.assertEqual([call.args[0][2] for call in run.call_args_list], ["upload", "edit"])


if __name__ == "__main__":
    unittest.main()
