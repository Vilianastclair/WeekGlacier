from contextlib import redirect_stdout
from copy import deepcopy
from io import BytesIO, StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cnb
import ios_release as ios
import ios_site
import release as app


class IosReleaseTests(unittest.TestCase):
    version, build, commit, run_id = "1.2.3", 67, "a" * 40, 3456

    def setUp(self):
        self.run = dict(id=self.run_id, repository=dict(full_name=app.REPO, private=False),
                        path=ios.WORKFLOW, event="push", head_branch=ios.BRANCH, head_sha=self.commit,
                        status="completed", conclusion="success", run_attempt=1)
        self.jobs = dict(jobs=[dict(name="package", conclusion="success")])
        self.enterContext(patch.object(app, "gh_api", side_effect=lambda path: json.dumps(
            self.jobs if path.endswith("/jobs") else self.run)))

    def test_only_successful_public_device_workflow_at_source_commit(self):
        ios.verify_run(app, self.run_id, self.commit)
        for field, value in (("path", ".github/workflows/ios-planner.yml"), ("head_sha", "b" * 40),
                             ("head_branch", "elsewhere"), ("event", "pull_request"),
                             ("conclusion", "skipped"), ("repository", dict(full_name=app.REPO, private=True))):
            with self.subTest(field=field), patch.dict(self.run, {field: value}), self.assertRaises(ValueError):
                ios.verify_run(app, self.run_id, self.commit)
        self.jobs["jobs"][0]["conclusion"] = "skipped"
        with self.assertRaises(ValueError):
            ios.verify_run(app, self.run_id, self.commit)

    def test_candidate_must_advance_existing_ios_preview_version_and_build(self):
        releases = [
            dict(tag_name="v1.2.2", draft=False, prerelease=True, assets=[
                dict(name=ios.filename("1.2.2"), state="uploaded")]),
            dict(tag_name="v9.0.0", draft=False, prerelease=False, assets=[
                dict(name="WeekGlacier-Android-9.0.0-arm64.apk", state="uploaded")]),
        ]
        spec = dict(version=self.version, build=self.build, commit=self.commit, tag="v" + self.version)
        with (patch.object(app, "remote_tags", return_value={spec["tag"]: None}),
              patch.object(app, "github_release", return_value=None),
              patch.object(app, "public_releases", return_value=releases),
              patch.object(app, "gh_api", return_value="version: 1.2.2+66\n")):
            ios.check_versions(app, None, spec, False)
            with self.assertRaisesRegex(ValueError, "构建号"):
                ios.check_versions(app, None, {**spec, "build": 66}, False)
            releases.append(dict(tag_name="v2.0.0", draft=False, prerelease=True,
                                 assets=[dict(name=ios.filename("2.0.0"), state="uploaded")]))
            with self.assertRaisesRegex(ValueError, "候选版本"):
                ios.check_versions(app, None, spec, False)

    def test_drafts_personal_signing_flags_and_resume_after_site_failure(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        jobs = root / ".release-jobs"
        notes = root / "changes.md"
        notes.write_text("本次变化", encoding="utf-8")
        name = ios.filename(self.version)
        tag, url, endpoint = cnb.target(self.version, name)
        self.assertEqual(endpoint, "https://cloud.viliana.cn/download/ios-ipa")
        raw = b"fake device package fixture"
        self.gh = self.cn = self.ref = None
        events = []
        self.enterContext(patch.object(app, "ROOT", root))
        self.enterContext(patch.object(app, "JOBS", jobs))
        self.enterContext(patch.object(app, "source_identity", return_value=(self.version, self.build, self.commit)))
        self.enterContext(patch.object(app, "github_preflight"))
        self.enterContext(patch.object(app, "public_releases", return_value=[]))
        self.enterContext(patch.object(app, "get_public_json", side_effect=lambda _: deepcopy(self.gh)))
        self.enterContext(patch.object(app, "remote_tags", side_effect=lambda *a: {tag: self.ref}))
        self.enterContext(patch.object(app, "push_tag", side_effect=lambda *a, dry_run=False:
                                      None if dry_run else setattr(self, "ref", self.commit)))
        self.enterContext(patch.object(cnb, "authenticate"))
        self.enterContext(patch.object(cnb, "tag_exists", return_value=False))
        self.enterContext(patch.object(cnb, "range_probe", return_value=None))
        self.enterContext(patch.object(cnb, "current_download", return_value=None))
        self.enterContext(patch.object(cnb, "verify_public"))
        def head(*a, **kw):
            response = BytesIO()
            response.status, response.headers = 200, {"Content-Length": str(len(raw))}
            return response
        self.enterContext(patch.object(app, "urlopen", side_effect=head))
        def gh_api(*args):
            if args[:2] == ("--method", "POST"):
                events.append("gh_draft")
                request = app.file_json(args[-1])
                self.assertEqual(request["target_commitish"], self.commit)
                self.assertEqual(request["make_latest"], "false")
                self.assertTrue(request["prerelease"] and request["draft"])
                self.gh = dict(**request, id=9, assets=[], html_url="https://example.test/release")
                return json.dumps(self.gh)
            if args[0].endswith("/releases/9"):
                return json.dumps(self.gh)
            return json.dumps(self.jobs if args[0].endswith("/jobs") else self.run)
        self.enterContext(patch.object(app, "gh_api", side_effect=gh_api))
        # A newly created draft is not immediately visible in the tag listing.
        self.enterContext(patch.object(app, "github_release", return_value=None))
        def cli(command, **kwargs):
            if command[1:3] == ["run", "download"]:
                events.append("download")
                self.assertEqual(command[command.index("--name") + 1], ios.ARTIFACT)
                ipa = Path(command[-1]) / name
                ipa.write_bytes(raw)
                self.expected = app.integrity(ipa)
                app.write_json(ipa.with_suffix(".json"), dict(commit=self.commit, version=self.version, build=self.build,
                               arch="arm64", platform="iphoneos", signing="unsigned", device_release_verified=True,
                               asset={"name": name, **self.expected}))
            elif command[2] == "upload":
                events.append("gh_asset")
                self.gh["assets"].append(dict(name=name, state="uploaded", size=len(raw),
                                              digest=self.expected["digest"], browser_download_url="https://example.test/ipa"))
            elif command[2] == "edit":
                events.append("gh_public")
                for flag in ("--draft=false", "--prerelease", "--latest=false"):
                    self.assertIn(flag, command)
                self.assertTrue(self.cn["draft"] and bool(self.cn["assets"]))
                self.gh["draft"] = False
            else:
                self.fail(command)
        self.enterContext(patch.object(app, "run", side_effect=cli))
        def cn_api(module, action, *args, data=None, **kw):
            if action == "get-release-by-tag":
                return deepcopy(self.cn)
            if action == "get-by-id":
                return dict(path=cnb.REPO, visibility_level="Public", access="Developer")
            if action == "post-release":
                events.append("cn_draft")
                self.assertTrue(data["draft"] and data["prerelease"])
                self.assertEqual(data["make_latest"], "false")
                self.cn = dict(**data, id="100", assets=[], body=Path(args[1]).read_text(encoding="utf-8"))
                return deepcopy(self.cn)
            if action == "patch-release":
                events.append("cn_public")
                self.assertEqual(data, dict(draft=False, prerelease=True, make_latest="false"))
                self.cn.update(data)
                return deepcopy(self.cn)
            self.fail(action)
        self.enterContext(patch.object(cnb, "api", side_effect=cn_api))
        def upload(release_id, ipa, size):
            events.append("cn_asset")
            self.cn["assets"].append(dict(name=name, size=size, hash_algo="sha256",
                                          hash_value=self.expected["digest"].split(":")[1]))
        self.enterContext(patch.object(cnb, "upload_asset", side_effect=upload))
        def site(version, build):
            events.append("site")
            self.assertFalse(self.cn["draft"] or self.gh["draft"])
            if events.count("site") == 1:
                raise ValueError("site unavailable")
            return dict(url=ios.GUIDE, download=endpoint, target=url, version=version, build=build)
        self.enterContext(patch.object(ios_site, "switch", side_effect=site))
        args = ["publish", "--platform", "ios", "--source", str(root), "--validation-run", str(self.run_id), "--notes", str(notes)]
        with redirect_stdout(StringIO()):
            self.assertEqual(app.main(args), 1)
            self.assertEqual(app.main(args), 0)
        record = app.file_json(jobs / f"ios-{self.version}+{self.build}" / "release.json")
        self.assertEqual((record["stage"], record["commit"], record["website"]["target"]), ("complete", self.commit, url))
        self.assertEqual(events, ["download", "cn_draft", "cn_asset", "gh_draft", "gh_asset",
                                  "gh_public", "cn_public", "site", "site"])
        self.assertIn("需自行签名", self.gh["name"])
        self.assertEqual((self.cn["name"], self.cn["body"]), (self.gh["name"], self.gh["body"]))
        self.assertIn(ios.GUIDE, self.cn["body"])
        # Production release verification remains strict for the other platforms.
        with self.assertRaises(app.ReleaseError):
            app.verify_download(tag, Path(name), self.expected)
        with self.assertRaises(cnb.CnbError):
            cnb.check_release(self.cn, tag)
