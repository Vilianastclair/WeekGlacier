"""Run under Linux Python with cryptography, independently of the live signer and SSH."""
import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def load(name):
    path=Path(__file__).resolve().parents[1] / (name + '.py')
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless(__import__('os').name == 'posix', 'requires POSIX advisory locks')
class AndroidRenewal(unittest.TestCase):
    def setUp(self):
        self.s=load('android_renew_on_host')
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.cfg=self.root/'config'; self.cfg.mkdir()
        self.key=Ed25519PrivateKey.generate()
        self.public=self.key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
        key=self.cfg/'key.pem'
        key.write_bytes(self.key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,
                                               serialization.NoEncryption()))
        key.chmod(0o600)
        (self.root/'.publish.lock').touch()
        (self.root/self.s.HEAD_DIR).mkdir(parents=True)
        self.now=datetime.now(timezone.utc)-timedelta(hours=1)
        self.legacy=self.create(53,'0.22.4',b'legacy')
        self.old=self.create(54,'0.22.5',b'previous')
        self.new=self.create(60,'0.22.11',b'next-release')
        for lane, pair in [('legacy-53',self.legacy),('canonical',self.old)]:
            (self.root/self.s.HEAD_DIR/(lane+'.json')).write_bytes(pair[1])
        self.approval={'schema':1,'key_id':self.s.digest(self.public),
                       'lanes':{'legacy-53':self.legacy[0],'canonical':self.old[0]}}
        self.save()

    def save(self):
        (self.cfg/'approval.json').write_text(json.dumps(self.approval))

    def create(self,build,version,apk):
        s=self.s
        def descriptor(data):
            return {'size':len(data),'sha256':s.digest(data)}
        desc=descriptor(apk)
        name='objects/{}/{}'.format(desc['sha256'][:2],desc['sha256'])
        p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(apk)
        start=s.timestamp(self.now)
        common=dict(product='weekglacier',schema=1,platform='android-arm64',channel='stable',version=version,
                    build=build,generated_at=start)
        m=dict(common,expires_at=s.timestamp(self.now+timedelta(days=30)),
               files=[dict(desc,path='weekglacier.apk',full=dict(desc,encoding='raw'),patches=[])])
        raw=s.wrap(m,self.key,self.public); desc=descriptor(raw)
        name='{}/{}/{}.json'.format(s.MAN_DIR,build,desc['sha256'])
        p=self.root/name;p.parent.mkdir(parents=True);p.write_bytes(raw)
        h=dict(common,kind='weekglacier-channel',expires_at=s.timestamp(self.now+timedelta(days=7)),
               manifest=dict(desc,path=name))
        return s.identity(h,m),s.wrap(h,self.key,self.public)

    def run_renew(self):
        return self.s.run(self.root,self.cfg,self.public,datetime.now(timezone.utc),force=True)

    def test_old_lanes_and_new_canonical_renew_with_same_bridge(self):
        self.assertEqual(self.run_renew()['status'],'renewed')
        # An incomplete transition can safely renew either signed canonical, and no other release.
        self.approval['next_canonical']=self.new[0];self.save()
        self.assertEqual(self.run_renew()['status'],'renewed')
        (self.root/self.s.HEAD_DIR/'canonical.json').write_bytes(self.new[1])
        self.assertEqual(self.run_renew()['status'],'renewed')
        self.approval['lanes']['canonical']=self.approval.pop('next_canonical');self.save()
        self.assertEqual(self.run_renew()['status'],'renewed')
        approved,selected,releases=self.s.state(self.root,self.cfg,self.public,datetime.now(timezone.utc))
        self.assertEqual(selected,{'legacy-53':self.legacy[0],'canonical':self.new[0]})

    def test_activation_preserves_legacy_and_competing_approvals(self):
        host = load('android_release_host')
        request = {'legacy': self.legacy[0], 'expected': self.old[0], 'candidate': self.new[0],
                   'head': base64.b64encode(self.new[1]).decode()}
        with patch.object(host,'ROOT',self.root), patch.object(host,'CFG',self.cfg), \
                patch.object(self.s,'PIN',self.public), patch.object(host,'control'), \
                patch.object(host,'writable_builds') as scope, patch.object(host.grp,'getgrnam'), \
                patch.object(host,'local_write',side_effect=lambda path,data,mode,gid:path.write_bytes(data)):
            with self.assertRaisesRegex(ValueError, 'Canonical approval changed'):
                host.check_or_activate(self.s,'activate',dict(request,expected=self.new[0]))
            result=host.check_or_activate(self.s,'activate',request)
            self.assertEqual(result['approved'],{'legacy-53':self.legacy[0],'canonical':self.new[0]})
            self.assertEqual(scope.call_args.args[1],[53,60])
            self.assertEqual((self.root/self.s.HEAD_DIR/'legacy-53.json').read_bytes(),self.legacy[1])
            self.assertEqual(host.check_or_activate(self.s,'activate',request),{'already_active':True})
            self.assertEqual(self.run_renew()['status'],'renewed')

    def test_unapproved_or_substituted_payload_is_rejected(self):
        p=self.root/self.s.HEAD_DIR/'canonical.json';p.write_bytes(self.new[1])
        with self.assertRaises(ValueError): self.run_renew()
        self.approval['lanes']['canonical']=dict(self.new[0],payload_sha256='0'*64);self.save()
        with self.assertRaisesRegex(ValueError,'Unapproved'): self.run_renew()


if __name__=='__main__':unittest.main()
