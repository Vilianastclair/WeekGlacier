from datetime import timedelta
import io
import json
from pathlib import Path
import random
import shutil
import sys
import tarfile
import tempfile
import types
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cloud


def wire(index, store, expected):
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode='w') as tar:
        records = {'INDEX.json': json.dumps({'files': index, 'expected_head': expected}).encode(),
                   **{name: (store / name).read_bytes() for name in index}}
        for name, data in records.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            tar.addfile(entry, io.BytesIO(data))
    return output.getvalue()


class CloudTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='weekglacier-cloud-test-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.key = Ed25519PrivateKey.generate()
        self.public = self.key.public_key()
        self.old = self.root / 'published'
        self.candidate = self.root / 'candidate'
        self.first = self.root / 'first'
        self.first.mkdir()
        (self.first / 'weekglacier_updater.exe').write_bytes(b'helper executable fixture')
        payload = random.Random(55).randbytes(65536)
        (self.first / 'weekglacier.exe').write_bytes(payload + b'1')
        self.next = self.root / 'next'
        shutil.copytree(self.first, self.next)
        (self.next / 'weekglacier.exe').write_bytes(payload + b'2')
        cloud.signed.build_publication(self.first, [], self.old, self.key, '0.22.6', 55)
        self.old_head = self.old / cloud.signed.channel_path()
        self.old_desc = cloud.describe(self.old_head.read_bytes())
        self.old_release, self.old_manifest, _ = cloud.candidate_at(self.old, self.public, cloud.WINDOWS)
        self.old_release['active'] = True
        self.baseline = {'version': '0.22.6', 'build': 55, 'platform': cloud.WINDOWS,
                         'routes': {'stable': self.old_release}}
        (self.old / '.publish.lock').touch()

    def build(self):
        with patch.object(cloud, 'public_key', return_value=self.public), \
                patch.object(cloud.signed, 'load_private', return_value=self.key), \
                patch.object(cloud, 'matching_windows_base', return_value=self.first):
            result = cloud.build_candidate(cloud.WINDOWS, '0.22.7', 56, self.next, self.candidate, self.baseline)
        snapshot, manifest, files = cloud.candidate_at(self.candidate, self.public, cloud.WINDOWS)
        snapshot['active'] = True
        return result, snapshot, manifest, files

    def remote(self, action, data=b''):
        source = cloud.ssh.REMOTE_SCRIPT.replace(
            "WINDOWS_ROOT = Path('/srv/weekglass/updates/weekglacier/v1')", f'WINDOWS_ROOT = Path({str(self.old)!r})')
        fake_fcntl = types.SimpleNamespace(LOCK_EX=2, flock=lambda *args: None)
        stdout = io.StringIO()
        with patch.dict(sys.modules, {'fcntl': fake_fcntl}), patch.object(sys, 'argv', ['helper', action]), \
                patch.object(sys, 'stdin', io.TextIOWrapper(io.BytesIO(data), encoding='utf-8')), \
                patch.object(sys, 'stdout', stdout), \
                patch('shutil.disk_usage', return_value=types.SimpleNamespace(free=12 * 1024 ** 3)):
            exec(compile(source, 'local_windows_remote', 'exec'), {})
        return json.loads(stdout.getvalue())

    def test_local_candidate_is_signed_incremental_and_reused(self):
        first, _, manifest, _ = self.build()
        self.assertEqual(first['base'], str(self.first))
        self.assertTrue(any(record['patches'] for record in manifest['files']))
        later, _, _, _ = self.build()
        self.assertTrue(later['reused'])
        self.assertEqual(first['candidate'], later['candidate'])
        (self.next / 'weekglacier.exe').write_bytes(b'unrelated replacement')
        with self.assertRaisesRegex(ValueError, '已有本地'):
            self.build()

    def test_windows_build_requires_both_weekglacier_executables(self):
        missing_main = self.root / 'missing-main'
        missing_main.mkdir()
        (missing_main / 'weekglacier_updater.exe').write_bytes(b'helper')
        with patch.object(cloud, 'public_key', return_value=self.public):
            with self.assertRaisesRegex(ValueError, 'weekglacier.exe'):
                cloud.build_candidate(cloud.WINDOWS, '0.22.7', 56, missing_main, self.candidate, self.baseline)
        missing_updater = self.root / 'missing-updater'
        missing_updater.mkdir()
        (missing_updater / 'weekglacier.exe').write_bytes(b'main')
        with patch.object(cloud, 'public_key', return_value=self.public):
            with self.assertRaisesRegex(ValueError, 'weekglacier_updater.exe'):
                cloud.build_candidate(cloud.WINDOWS, '0.22.7', 56, missing_updater, self.candidate, self.baseline)

    def test_version_and_build_must_both_advance(self):
        for version, build in [('0.22.6', 56), ('0.22.7', 55), ('0.9.99', 56)]:
            with self.subTest(version=version, build=build), self.assertRaisesRegex(ValueError, '高于'):
                cloud.require_successor(version, build, self.old_release)

    def test_cas_checks_expected_head_and_advances_only_windows(self):
        # Ensure another platform and an in-flight old manifest survive publication.
        android = self.old / 'channel-variants/android-arm64/stable/legacy-53.json'
        android.parent.mkdir(parents=True)
        android.write_bytes(b'unchanged Android route')
        old_manifest = self.old / self.old_release['manifest']['path']
        old_manifest_bytes = old_manifest.read_bytes()
        _, active, _, index = self.build()
        self.assertEqual(self.remote('windows-release-preflight')['head'], self.old_desc)
        with self.assertRaisesRegex(ValueError, 'changed before'):
            self.remote('windows-release-activate', wire(index, self.candidate, {'sha256': '0' * 64, 'size': 1}))
        self.assertEqual(cloud.describe(self.old_head.read_bytes()), self.old_desc)
        used = self.remote('windows-release-activate', wire(index, self.candidate, self.old_desc))
        self.assertEqual(used['uploaded_files'], len(index))
        self.assertEqual(cloud.describe(self.old_head.read_bytes()), active['head'])
        self.assertEqual(android.read_bytes(), b'unchanged Android route')
        self.assertEqual(old_manifest.read_bytes(), old_manifest_bytes)
        with self.assertRaisesRegex(ValueError, 'advance the build'):
            self.remote('windows-release-activate', wire(index, self.candidate, active['head']))
        self.assertEqual(list(self.old.glob('.incoming-*')), [])

    def test_interrupted_activation_is_resumed_by_live_release_identity(self):
        _, active, manifest, index = self.build()
        with patch.object(cloud, 'public_key', return_value=self.public), \
                patch.object(cloud, 'live_route', side_effect=[(active, manifest), (active, manifest)]), \
                patch.object(cloud, 'verify_live_windows', return_value={'verified': True}) as verify, \
                patch.object(cloud.ssh, 'activate_windows_release') as upload:
            output = cloud.activate_windows_candidate('0.22.7', 56, self.candidate, self.baseline)
        self.assertTrue(output['upload']['already_active'])
        self.assertEqual(output['verification'], {'verified': True})
        verify.assert_called_once()
        upload.assert_not_called()

    def test_since_renewed_baseline_uses_fresh_lock_fingerprint(self):
        _, active, manifest, index = self.build()
        renewed = {**self.old_release, 'head': {'size': 720, 'sha256': '1' * 64}}
        with patch.object(cloud, 'public_key', return_value=self.public), \
                patch.object(cloud, 'live_route', side_effect=[(renewed, self.old_manifest), (active, manifest)]), \
                patch.object(cloud, 'verify_live_windows', return_value={'verified': True}), \
                patch.object(cloud.ssh, 'activate_windows_release', return_value={}) as upload:
            cloud.activate_windows_candidate('0.22.7', 56, self.candidate, self.baseline)
        upload.assert_called_once_with(self.candidate, index, renewed['head'])

    def test_preflight_prevents_activation_without_renewal(self):
        with patch.object(cloud, 'probe', return_value=self.baseline), \
                patch.object(cloud.ssh, 'windows_release_preflight', return_value={'head': self.old_desc}), \
                patch.object(cloud, 'renewal_task_ready', return_value=False), \
                patch.object(cloud, 'activate_windows_candidate') as activate:
            with self.assertRaisesRegex(ValueError, '独立续签任务'):
                cloud.publish_candidate(cloud.WINDOWS, '0.22.7', 56, self.candidate, self.baseline)
            with patch.object(cloud.android, 'preflight', side_effect=ValueError('Android 续签未就绪')), self.assertRaisesRegex(ValueError, 'Android 续签'):
                cloud.publish_candidate(cloud.ANDROID, '0.22.7', 56, self.candidate, {})
        activate.assert_not_called()

    def test_expired_signed_windows_release_can_be_enrolled_for_renewal(self):
        current = {**self.old_release, 'active': False}
        with patch.object(cloud, 'public_key', return_value=self.public), \
                patch.object(cloud, 'live_route', return_value=(current, self.old_manifest)), \
                patch.object(cloud, 'approval_path', return_value=self.root / 'approval.json'), \
                patch.object(cloud, 'secure_directory', return_value=self.root), \
                patch.object(cloud.ssh, 'windows_release_preflight', return_value={'head': self.old_desc}), \
                patch.object(cloud, 'release_key', return_value=self.key), \
                patch.object(cloud, 'verify_live_windows') as verify:
            approved = cloud.approve_current()
            self.assertTrue(cloud.same_release(approved, current))
            verify.assert_called_once_with(self.root, current, self.old_manifest)


    def test_windows_renewal_keeps_payload_and_rejects_replacement(self):
        old = cloud.signed.verify_channel(self.old_head.read_bytes(), self.public)
        now = cloud.wg.utcnow() + timedelta(seconds=1)
        signature, docs = cloud.renewal_documents(old, self.old_manifest, self.key, now)
        renewal_store = self.root / 'renewal'
        for name, data in docs.items():
            cloud.wg.write_atomic(renewal_store / name, data)
        index = {name: cloud.describe(data) for name, data in docs.items()}
        result = self.remote('windows-release-renew', wire(index, renewal_store, self.old_desc))
        self.assertEqual(result['uploaded_files'], 2)
        self.assertTrue(cloud.same_release(signature, self.old_release))
        self.assertEqual(signature['head'], cloud.describe(self.old_head.read_bytes()))
        self.assertTrue((self.old / self.old_release['manifest']['path']).exists())
        forged = {**self.old_manifest, 'files': [{**entry, 'sha256': 'b' * 64} if
                                                 entry['path'] == 'weekglacier.exe' else entry
                                                 for entry in self.old_manifest['files']]}
        live = cloud.signed.verify_channel(self.old_head.read_bytes(), self.public)
        _, docs = cloud.renewal_documents(live, forged, self.key, now + timedelta(seconds=1))
        for name, data in docs.items():
            cloud.wg.write_atomic(renewal_store / name, data)
        index = {name: cloud.describe(data) for name, data in docs.items()}
        with self.assertRaisesRegex(ValueError, 'may not modify'):
            self.remote('windows-release-renew', wire(index, renewal_store, signature['head']))
        self.assertEqual(signature['head'], cloud.describe(self.old_head.read_bytes()))

    def test_public_verification_reconstructs_full_and_delta_and_exercises_resume(self):
        _, active, manifest, _ = self.build()
        etag = '"test-content-etag"'
        def fetch(origin, name, limit, headers=None, method='GET'):
            data = (self.candidate / name).read_bytes()
            if method == 'HEAD':
                return b'', {'Content-Length': str(len(data)), 'ETag': etag}, 200
            if headers:
                if headers.get('If-None-Match') == etag:
                    return b'', {'ETag': etag}, 304
                self.assertEqual(headers, {'Range': 'bytes=0-0', 'If-Range': etag})
                return data[:1], {'ETag': etag, 'Content-Range': f'bytes 0-0/{len(data)}'}, 206
            return data, {'ETag': etag}, 200
        with patch.object(cloud.http, 'fetch', side_effect=fetch), \
                patch.object(cloud, 'WINDOWS_BASE', self.first):
            result = cloud.verify_live_windows(self.root, active, manifest)
        self.assertEqual(result['full']['full_files'], 2)
        self.assertEqual(result['upgrade']['patched_files'], 1)
        self.assertEqual(result['upgrade']['reused_files'], 1)
        self.assertTrue(result['conditional_304'] and result['range_206'])

    def test_independent_preflight_then_publishes_and_approves_exact_live_identity(self):
        _, active, _, _ = self.build()
        approval = self.root / 'approval.json'
        with patch.object(cloud, 'public_key', return_value=self.public), \
                patch.object(cloud, 'approval_path', return_value=approval), \
                patch.object(cloud, 'probe', return_value=self.baseline), \
                patch.object(cloud.ssh, 'windows_release_preflight', return_value={'head': self.old_desc}), \
                patch.object(cloud, 'renewal_task_ready', return_value=True), \
                patch.object(cloud, 'activate_windows_candidate', return_value={'live': active}) as activate:
            cloud.save_approval(self.public, self.old_release)
            result = cloud.publish_candidate(cloud.WINDOWS, '0.22.7', 56, self.candidate, self.baseline)
            loaded = cloud.load_approval(self.public)
            self.assertEqual(result['renewal'], loaded)
            self.assertTrue(cloud.same_release(active, loaded))
            activate.assert_called_once()


if __name__ == '__main__':
    unittest.main()
