"""A full DMG always remains in the channel; only an exact old build gets a patch."""
import base64, hashlib, json, tempfile, unittest
from unittest.mock import Mock,patch
from pathlib import Path
from xml.etree import ElementTree as ET
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import cnb, macos_release as release, macos_delta as d, macos_sign as sign, macos_site as site

class MacDeltaTest(unittest.TestCase):
    def test_new_draft_receipt_survives_a_delayed_release_listing(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); installer=root/'sample.dmg';installer.write_bytes(b'dmg')
            notes=root/'notes.md';notes.write_text('Prepared release',encoding='utf-8')
            spec=dict(tag='v0.22.17',version='0.22.17',commit='a'*40,path=root)
            api=Mock();api.REPO='owner/project';api.github_release.return_value=None
            api.remote_tags.return_value={spec['tag']:spec['commit']}
            result=dict(tag_name=spec['tag'],id=17,draft=True,prerelease=False,body='Prepared release',assets=[])
            def gh(*args):
                if args[0]=='--method':
                    self.assertEqual(args[:3],('--method','POST','repos/owner/project/releases'))
                    request=json.loads(Path(args[-1]).read_text())
                    self.assertTrue(request['draft']);self.assertFalse(request['prerelease'])
                    self.assertEqual(request['target_commitish'],spec['commit'])
                    return json.dumps(result)
                self.assertEqual(args,('repos/owner/project/releases/17',))
                return json.dumps(dict(result,assets=[{'name':installer.name,'state':'uploaded'}]))
            api.gh_api.side_effect=gh
            api.write_json.side_effect=lambda p,v:p.write_text(json.dumps(v))
            api.verify_asset.side_effect=lambda r,p,e:any(a['name']==p.name for a in r['assets'])
            job={}
            out=release.github_assets(api,root,spec,[(installer,{})],notes,job)
            self.assertEqual(out['assets'][0]['name'],installer.name);self.assertEqual(job['github_id'],17)
            api.github_release.assert_called_once_with(spec['tag'])

    def make(self,root,arch='arm64',patch_size=19):
        version='0.22.19';build=71;old=69
        def data(name,content):
            p=root/name;p.write_bytes(content)
            return {'name':name,'bytes':len(content),'digest':'sha256:'+hashlib.sha256(content).hexdigest()}
        target=data(f'WeekGlacier-macOS-{arch}-{version}.dmg',b'A'*100)
        patch=data(d.name(arch,old,build),b'D'*patch_size)
        src={'name':f'WeekGlacier-macOS-{arch}-0.22.18.dmg','bytes':89,'digest':'sha256:'+'c'*64}
        report={'version':version,'build':build,'arch':arch,'asset':target}
        row={'schema':1,'format':4,'tool':'Sparkle 2.10.1 BinaryDelta','arch':arch,'target':{'version':version,'build':build,'asset':target},'source':{'version':'0.22.18','build':old,'asset':src},'delta':patch,'reconstruction_verified':True,'target_cdhash':'b'*40,'status':'delta' if patch_size<100 else 'full-is-smaller'}
        (root/d.receipt_name(arch,version)).write_text(json.dumps(row));return row,report
    def test_each_arch_signed_enclosures_and_site(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);key=Ed25519PrivateKey.generate();feeds={}
            for arch in ('arm64','x64'):
                row,report=self.make(root,arch)
                self.assertEqual(d.verify(root,report),row)
                prev=((),row['source']['version'],{arch:{'name':row['source']['asset']['name'],'size':89,'digest':row['source']['asset']['digest'],'state':'uploaded'}})
                patch=d.applicable(row,prev,arch);version=report['version'];new=report['build'];old=row['source']['build']
                url=site.delta_target(version,arch,old,new);self.assertEqual(cnb.target(version,patch['name'])[1],url)
                feeds[arch]=raw=sign.appcast(key,archive=root/report['asset']['name'],url=site.target(version,arch),version=version,build=new,pinned_key=sign.public(key),delta=(old,root/patch['name'],url))
                body,comment=raw.split(b'<!-- sparkle-signatures:\n');sig=comment.split(b'\n')[0].split(b': ')[1]
                key.public_key().verify(base64.b64decode(sig),body)
                item=ET.fromstring(body).find('./channel/item')
                full=item.find('enclosure');delta=item.find(site.NS+'deltas')[0]
                self.assertEqual(delta.get(site.NS+'deltaFrom'),str(old));self.assertEqual(delta.get('url'),url)
                self.assertEqual(full.get('url'),site.target(version,arch))
                for node,entry in ((full,report['asset']),(delta,patch)):
                    self.assertEqual(int(node.get('length')),entry['bytes'])
                    key.public_key().verify(base64.b64decode(node.get(site.NS+'edSignature')),(root/entry['name']).read_bytes())
            template=b'    location = / {\n'
            home=site.BUTTON.encode('utf8')
            result=site.files(version,new,{a:base64.b64encode(v).decode() for a,v in feeds.items()},template,home)
            self.assertIn(url.encode(),result[site.SITE/'macos-x64.xml'])
    def test_exact_old_archive_and_measured_fallback(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);row,rep=self.make(root,patch_size=120)
            self.assertEqual(d.verify(root,rep),row)
            meta=row['source']['asset'];prev=((),'0.22.18',{'arm64':{'name':meta['name'],'size':89,'digest':meta['digest'],'state':'uploaded'}})
            self.assertIsNone(d.applicable(row,prev,'arm64'));self.assertIsNone(d.applicable(None,None,'arm64'))
            with self.assertRaisesRegex(ValueError,'旧版'):d.applicable(row,((),'0.22.17',prev[2]),'arm64')
            with self.assertRaisesRegex(ValueError,'上一公开'):d.applicable(None,prev,'arm64')
            (root/row['delta']['name']).write_bytes(b'X'*120)
            with self.assertRaisesRegex(ValueError,'摘要'):d.verify(root,rep)
    def test_full_only_first_release_is_unchanged(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);row,rep=self.make(root);key=Ed25519PrivateKey.generate()
            raw=sign.appcast(key,archive=root/rep['asset']['name'],url=site.target(rep['version'],'arm64'),version=rep['version'],build=rep['build'],pinned_key=sign.public(key))
            channel=ET.fromstring(raw).find('./channel')
            self.assertEqual(channel.findtext('title'),'WeekGlacier')
            item=channel.find('item')
            self.assertEqual(item.findtext('title'),'WeekGlacier '+rep['version'])
            self.assertIsNone(item.find(site.NS+'deltas'));self.assertIsNotNone(item.find('enclosure'))

    def test_macos_sign_and_site_emit_weekglacier_feed_urls_and_branding(self):
        self.assertEqual(sign.feed_url('arm64'), 'https://cloud.viliana.cn/updates/weekglacier/macos/arm64/appcast.xml')
        self.assertEqual(sign.feed_url('x64'), 'https://cloud.viliana.cn/updates/weekglacier/macos/x64/appcast.xml')
        self.assertIn('/assets/weekglacier-mark.png', site.PAGE)
        self.assertIn('<title>下载 WeekGlacier macOS 版</title>', site.PAGE)
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);key=Ed25519PrivateKey.generate();feeds={}
            for arch in ('arm64','x64'):
                _,report=self.make(root,arch)
                feeds[arch]=sign.appcast(key,archive=root/report['asset']['name'],url=site.target(report['version'],arch),version=report['version'],build=report['build'],pinned_key=sign.public(key))
            result=site.files(report['version'],report['build'],{a:base64.b64encode(v).decode() for a,v in feeds.items()},b'    location = / {\n',site.BUTTON.encode('utf8'))
            snippet=result[site.SNIPPET].decode('ascii')
            self.assertIn('location = /updates/weekglacier/macos/arm64/appcast.xml', snippet)
            self.assertIn('location = /updates/weekglacier/macos/x64/appcast.xml', snippet)

    def test_publisher_stages_four_verified_assets_before_switching_either_feed(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp);pkg=base/'package';pkg.mkdir();notes=base/'source-notes.md';notes.write_text('Native release')
            reports={};rows={}
            for arch in ('arm64','x64'):rows[arch],reports[arch]=self.make(pkg,arch)
            old={'draft':False,'prerelease':False,'tag_name':'v0.22.18','assets':[
                {'name':r['source']['asset']['name'],'size':89,'digest':r['source']['asset']['digest'],'state':'uploaded'} for r in rows.values()]}
            api=Mock();api.public_releases.return_value=[old];api.version_tuple.side_effect=lambda x:tuple(map(int,x.split('.')))
            api.TOOLS=Path(__file__).resolve().parent;key=Ed25519PrivateKey.generate()
            def run(args,**kw):
                if args[-1]=='public':return sign.public(key)
                if 'sign-feed' in args:
                    val=lambda k:args[args.index(k)+1]
                    v=val('--version');b=int(val('--build'));f=val('--delta');o=int(val('--from-build'));a=f.name.split('-')[2]
                    val('--output').write_bytes(sign.appcast(key,archive=val('--archive'),url=val('--url'),version=v,build=b,pinned_key=val('--pinned-key'),delta=(o,f,site.delta_target(v,a,o,b))))
            api.run.side_effect=run
            staged=[];promoted=[]
            def mirror(v,a,e):
                self.assertEqual(a.stat().st_size,e['bytes']);promoted.append(a.name);return {'url':cnb.target(v,a.name)[1]}
            def switch(v,b,feeds):
                self.assertEqual(set(staged),set(promoted));self.assertEqual(len(promoted),4)
                self.assertEqual(set(feeds),{'arm64','x64'})
                for a,raw in feeds.items():
                    i=ET.fromstring(raw).find('./channel/item')
                    self.assertIn(i.find('enclosure').get('url').split('/')[-1],promoted)
                    self.assertIn(i.find(site.NS+'deltas')[0].get('url').split('/')[-1],promoted)
                return {'url':'test-local'}
            with patch.object(release,'updater_settings'),patch.object(release,'upgrade_evidence'),patch.object(release,'github_assets',return_value={'draft':False}),patch.object(cnb,'prepare',side_effect=lambda v,a,e,n:staged.append(a.name)),patch.object(cnb,'promote',side_effect=mirror),patch.object(site,'switch',side_effect=switch):
                job={'mode':'publish','validation_run':1}
                release.publish(api,base,'0.22.19',71,'a'*40,base,reports,notes,9,job)
                self.assertEqual(job['stage'],'published');self.assertEqual(set(job['delta']),{'arm64','x64'})
