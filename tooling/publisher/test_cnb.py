from email.message import Message
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from subprocess import CompletedProcess
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import cnb


VERSION = "0.22.7"
NAME = f"WeekGlacier-Setup-{VERSION}-Windows-x64.exe"
TAG, URL, ENDPOINT = cnb.target(VERSION, NAME)
BODY = b"official WeekGlacier test installer"
EXPECTED = {"bytes": len(BODY), "digest": "sha256:" + sha256(BODY).hexdigest()}
RELEASE_ID = "test-release-id"
ASSET = {"name": NAME, "size": len(BODY), "browser_download_url": URL,
         "hash_algo": "sha256", "hash_value": EXPECTED["digest"].split(":")[1]}


def reply(status, body, byte_range=None, name=NAME):
    response = BytesIO(body)
    response.status = status
    response.headers = Message()
    response.headers["Content-Disposition"] = f"attachment; filename=\"{name}\""
    if byte_range:
        response.headers["Content-Range"] = byte_range
    return response


class FakeMirror:
    def __init__(self):
        self.release = None
        self.created = 0
        self.uploaded = 0
        self.promoted = 0

    def api(self, module, action, *args, data=None, **kwargs):
        if action == "get-release-by-tag":
            return self.release
        if action == "get-by-id":
            return {"path": cnb.REPO, "access": "Developer", "visibility_level": "Public"}
        if action == "post-release":
            assert self.release is None and data["draft"] and data["target_commitish"] == "main"
            assert data["tag_name"] == TAG and args[0] == "--body-file" and args[1].is_file()
            self.created += 1
            self.release = {"tag_name": TAG, "draft": True, "id": RELEASE_ID, "assets": []}
            return self.release
        if action == "patch-release":
            assert self.release["draft"] and data["draft"] is False and self.release["assets"]
            self.promoted += 1
            self.release["draft"] = False
            return self.release
        raise AssertionError(action)

    def upload(self, release_id, installer, size):
        assert self.release["draft"] and self.release["id"] == release_id
        assert installer.read_bytes() == BODY and size == len(BODY)
        self.uploaded += 1
        self.release["assets"].append(ASSET.copy())


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.installer = self.root / NAME
        self.installer.write_bytes(BODY)
        self.notes = self.root / "notes.md"
        self.notes.write_text("WeekGlacier release", encoding="utf-8")
        self.fake = FakeMirror()
        self.enterContext(patch.object(cnb, "authenticate"))
        self.enterContext(patch.object(cnb, "api", side_effect=self.fake.api))
        self.enterContext(patch.object(cnb, "upload_asset", side_effect=self.fake.upload))
        self.public = self.enterContext(patch.object(cnb, "verify_public"))

    def test_draft_then_promote_and_resume(self):
        staged = cnb.prepare(VERSION, self.installer, EXPECTED, self.notes)
        self.assertTrue(staged["draft"])
        self.assertEqual((self.fake.created, self.fake.uploaded, self.fake.promoted), (1, 1, 0))
        self.public.assert_not_called()
        self.assertEqual(cnb.promote(VERSION, self.installer, EXPECTED)["url"], URL)
        self.assertFalse(cnb.publish(VERSION, self.installer, EXPECTED, self.notes)["draft"])
        self.assertEqual((self.fake.created, self.fake.uploaded, self.fake.promoted), (1, 1, 1))
        self.assertEqual(self.public.call_count, 2)

    def test_same_name_with_wrong_size_leaves_draft(self):
        cnb.prepare(VERSION, self.installer, EXPECTED, self.notes)
        self.fake.release["assets"][0]["size"] = len(BODY) + 1
        with self.assertRaisesRegex(cnb.CnbError, "附件大小"):
            cnb.promote(VERSION, self.installer, EXPECTED)
        self.assertEqual((self.fake.uploaded, self.fake.promoted), (1, 0))

    def test_same_size_with_wrong_digest_leaves_draft(self):
        cnb.prepare(VERSION, self.installer, EXPECTED, self.notes)
        self.fake.release["assets"][0]["hash_value"] = "f" * 64
        with self.assertRaisesRegex(cnb.CnbError, "SHA256"):
            cnb.promote(VERSION, self.installer, EXPECTED)
        self.assertTrue(self.fake.release["draft"])

    def test_fresh_preflight_rejects_a_preexisting_release(self):
        cnb.prepare(VERSION, self.installer, EXPECTED, self.notes)
        with self.assertRaisesRegex(cnb.CnbError, "已被占用"):
            cnb.preflight(VERSION, NAME)

    def test_resume_preflight_accepts_unpublished_draft(self):
        cnb.prepare(VERSION, self.installer, EXPECTED, self.notes)
        with patch.object(cnb, "range_probe", return_value=None) as probe, \
                patch.object(cnb, "current_download", return_value={"url": "current", "bytes": 50}) as current:
            observed = cnb.preflight(VERSION, NAME, resume=True)
        self.assertEqual(observed["state"], "draft")
        self.assertEqual(observed["current"]["bytes"], 50)
        probe.assert_called_once_with(URL, NAME, len(BODY), missing_ok=True)
        current.assert_called_once_with(ENDPOINT, ".exe")

    def test_resume_publicly_fetchable_draft_requires_matching_job_artifact(self):
        cnb.prepare(VERSION, self.installer, EXPECTED, self.notes)
        with patch.object(cnb, "range_probe", return_value=len(BODY)), patch.object(cnb, "current_download"):
            self.assertEqual(cnb.preflight(VERSION, NAME, resume=True, expected=EXPECTED)["state"], "draft")
            with self.assertRaises(cnb.CnbError):
                cnb.preflight(VERSION, NAME, resume=True, expected={**EXPECTED, "digest": "sha256:" + "f"*64})

    def test_missing_cnb_digest_uses_authenticated_file_while_draft(self):
        cnb.prepare(VERSION, self.installer, EXPECTED, self.notes)
        self.fake.release["assets"][0].pop("hash_algo")
        with patch.object(cnb, "verify_draft") as draft:
            cnb.promote(VERSION, self.installer, EXPECTED)
        draft.assert_called_once_with(TAG, self.installer, EXPECTED)
        self.public.assert_called_once_with(URL, self.installer, EXPECTED)

    def test_refuses_other_asset_url(self):
        cnb.prepare(VERSION, self.installer, EXPECTED, self.notes)
        self.fake.release["assets"][0]["browser_download_url"] = "https://files.example.invalid/setup.exe"
        with self.assertRaisesRegex(cnb.CnbError, "公开下载地址"):
            cnb.promote(VERSION, self.installer, EXPECTED)
        self.assertTrue(self.fake.release["draft"])


class TransportTests(unittest.TestCase):
    def test_signed_upload_checks_destination_before_transmitting(self):
        with patch.object(cnb, "api", return_value={
            "upload_url": "https://cos.cnb.cool.example.invalid/asset?temporary=signature",
            "verify_url": f"{cnb.API}/{cnb.REPO}/-/releases/{RELEASE_ID}"
                          f"/asset-upload-confirmation/ticket/path%2F{NAME}?ttl=0",
        }) as api, patch.object(cnb, "build_opener") as opener:
            with self.assertRaisesRegex(cnb.CnbError, "未经验证"):
                cnb.upload_asset(RELEASE_ID, Path(NAME), len(BODY))
        opener.assert_not_called()
        self.assertFalse(api.call_args.kwargs["data"]["overwrite"])

    def test_upload_streams_with_explicit_size_then_confirms(self):
        with tempfile.TemporaryDirectory() as root, \
                patch.object(cnb, "api", side_effect=[{
                    "upload_url": "https://cos.cnb.cool/asset?temporary=signature",
                    "verify_url": f"{cnb.API}/{cnb.REPO}/-/releases/{RELEASE_ID}"
                                  f"/asset-upload-confirmation/ticket/path%2F{NAME}?ttl=0",
                }, {}]) as api, patch.object(cnb, "build_opener") as opener:
            installer = Path(root) / NAME
            installer.write_bytes(BODY)

            def put(request, timeout):
                self.assertEqual(request.get_method(), "PUT")
                self.assertEqual(request.get_header("Content-length"), str(len(BODY)))
                self.assertEqual(request.data.read(), BODY)
                return reply(200, b"")

            opener.return_value.open.side_effect = put
            cnb.upload_asset(RELEASE_ID, installer, len(BODY))
        self.assertEqual(api.call_args.args, (
            "releases", "post-release-asset-upload-confirmation", "--release-id", RELEASE_ID,
            "--upload-token", "ticket", "--asset-path", f"path%2F{NAME}", "--ttl", "0",
        ))

    def test_nonzero_range_checks_bytes_and_full_download(self):
        with tempfile.TemporaryDirectory() as root:
            installer = Path(root) / NAME
            installer.write_bytes(BODY)
            good_range = f"bytes 1-16/{len(BODY)}"
            with patch.object(cnb, "download", side_effect=[
                reply(206, BODY[1:17], good_range), reply(200, BODY),
            ]) as download:
                cnb.verify_public(URL, installer, EXPECTED)
            self.assertEqual(download.call_args_list[0].args, (URL, (1, 16)))
            self.assertEqual(download.call_args_list[1].args, (URL,))
            with patch.object(cnb, "download", side_effect=[
                reply(206, BODY[1:17], good_range), reply(200, BODY[:-1] + b"?"),
            ]):
                with self.assertRaisesRegex(cnb.CnbError, "实际字节或 SHA256"):
                    cnb.verify_public(URL, installer, EXPECTED)

    def test_range_requires_206_and_correct_attachment_name(self):
        with patch.object(cnb, "download", return_value=reply(206, BODY, name="data.exe")):
            with self.assertRaisesRegex(cnb.CnbError, "附件名"):
                cnb.range_probe(URL, NAME, len(BODY))
        with patch.object(cnb, "download", return_value=reply(200, BODY)):
            with self.assertRaisesRegex(cnb.CnbError, "Range 206"):
                cnb.range_probe(URL, NAME, len(BODY))

    def test_only_404_counts_as_missing(self):
        with patch.object(cnb, "download", side_effect=HTTPError(URL, 404, "", {}, None)):
            self.assertIsNone(cnb.range_probe(URL, NAME, missing_ok=True))
        with patch.object(cnb, "download", side_effect=HTTPError(URL, 403, "", {}, None)):
            with self.assertRaisesRegex(cnb.CnbError, "HTTP 403"):
                cnb.range_probe(URL, NAME, missing_ok=True)

    def test_cli_uses_status_for_missing_and_hides_raw_error(self):
        with patch.object(cnb, "run_cli", return_value=CompletedProcess(
            [], 3, json.dumps({"status": 404, "data": {"error": "sensitive"}}), ""
        )):
            self.assertIsNone(cnb.api("releases", "get-release-by-tag", "--tag", TAG, missing_ok=True))
            with self.assertRaisesRegex(cnb.CnbError, r"^CNB 操作失败：.+（HTTP 404）。$"):
                cnb.api("releases", "get-release-by-tag", "--tag", TAG)

    def test_official_cli_download_is_checked_and_file_is_removed(self):
        with tempfile.TemporaryDirectory() as root:
            installer = Path(root) / NAME
            installer.write_bytes(BODY)
            downloaded = []

            def save(module, action, *args, temp):
                path = temp / "cnb-api" / NAME
                path.parent.mkdir()
                path.write_bytes(BODY)
                downloaded.append(path)
                return str(path)

            with patch.object(cnb, "api", side_effect=save):
                cnb.verify_draft(TAG, installer, EXPECTED)
            self.assertFalse(downloaded[0].exists())


if __name__ == "__main__":
    unittest.main()
