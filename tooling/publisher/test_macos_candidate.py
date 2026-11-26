from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

import macos_candidate as candidate


COMMIT = "c" * 40
VERSION = "0.22.8"
BUILD = 57


class MacOSCandidateTests(unittest.TestCase):
    def fixture(self, directory, arch, **options):
        name = candidate.artifact_name(arch, VERSION)
        image = directory / name
        data = b"container" + b"koly" + b"\0" * 508
        image.write_bytes(data)
        report = {"commit": COMMIT, "version": VERSION, "build": BUILD, "arch": arch,
                  "native_launch": True, "adhoc_verified": True, "course_adapter": True,
                  "gatekeeper": "local signature verified; no Apple notarization",
                  "asset": {"name": name, "bytes": len(data), "digest": f"sha256:{sha256(data).hexdigest()}"},
                  **options}
        image.with_suffix(".json").write_text(json.dumps(report), encoding="utf-8")
        return image, report

    def test_rejects_receipt_without_native_checks(self):
        with tempfile.TemporaryDirectory() as folder:
            for field in ("native_launch", "adhoc_verified", "course_adapter"):
                with self.subTest(field=field):
                    self.fixture(Path(folder), "arm64", **{field: False})
                    with self.assertRaisesRegex(candidate.CandidateError, "原生运行"):
                        candidate.receipt_for(Path(folder), COMMIT, VERSION, BUILD, "arm64")

    def test_rejects_wrong_contents_even_with_same_size(self):
        with tempfile.TemporaryDirectory() as folder:
            image, report = self.fixture(Path(folder), "arm64")
            image.write_bytes(b"Container" + image.read_bytes()[9:])
            self.assertEqual(image.stat().st_size, report["asset"]["bytes"])
            with self.assertRaisesRegex(candidate.CandidateError, "摘要"):
                candidate.receipt_for(Path(folder), COMMIT, VERSION, BUILD, "arm64")

    def test_preparation_reuses_only_receipts_from_complete_dual_run(self):
        response = {"event": "push", "headSha": COMMIT, "headBranch": candidate.VALIDATION_BRANCH,
                    "conclusion": "success", "jobs": [{"name": f"macOS {x}", "conclusion": "success"}
                                                       for x in candidate.ARCHES]}

        def api(args, **_):
            if args[2] == "view":
                return json.dumps(response)
            arch = args[args.index("--name") + 1].split()[2]
            self.fixture(args[args.index("--dir") + 1], arch)

        with tempfile.TemporaryDirectory() as folder:
            run = Mock(side_effect=api)
            self.assertEqual(set(candidate.prepare("gh", run, 7, COMMIT, VERSION, BUILD, Path(folder))),
                             set(candidate.ARCHES))
            candidate.prepare("gh", run, 7, COMMIT, VERSION, BUILD, Path(folder))
            self.assertEqual(run.call_count, 4)
            response["jobs"].pop()
            with self.assertRaisesRegex(candidate.CandidateError, "Intel"):
                candidate.prepare("gh", run, 7, COMMIT, VERSION, BUILD, Path(folder))
