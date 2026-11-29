"""Verify native delta receipts and bind them to the preceding public Mac release."""
from hashlib import file_digest
import json
from pathlib import Path
import re
import publisher_config as cfg
VERSION=r'(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}'
def require(ok,message):
    if not ok:raise ValueError(message)
def digest_ok(a):
    return isinstance(a,dict) and type(a.get('bytes')) is int and a['bytes']>0 and isinstance(a.get('digest'),str) and re.fullmatch('sha256:[0-9a-f]{64}',a['digest']) is not None
def receipt_name(arch,version):return cfg.macos_delta_receipt_name(arch,version)
def name(arch,old,new):return cfg.macos_delta_name(arch,old,new)
def verify(path,report):
    arch=report['arch'];version=report['version'];build=report['build']
    file=path/receipt_name(arch,version)
    if not file.is_file():return None
    row=json.loads(file.read_text(encoding='utf8'))
    require(row.get('schema')==1 and row.get('format')==4 and row.get('tool')=='Sparkle 2.10.1 BinaryDelta' and row.get('arch')==arch and row.get('target')=={'version':version,'build':build,'asset':report['asset']},'差量回执与原生目标安装包不一致')
    if row.get('status')=='first-release':
        require(row.get('source') is None and 'delta' not in row,'首发回执有意外的来源或补丁')
        return row
    src=row.get('source') or {};old=src.get('build')
    require(type(old) is int and 0<old<build and re.fullmatch(VERSION,str(src.get('version'))) and digest_ok(src.get('asset')) and src['asset']['name']==cfg.macos_dmg_name(arch,src["version"]),'差量来源不属于此架构的旧正式包')
    item=row.get('delta')
    require(digest_ok(item) and item.get('name')==name(arch,old,build) and row.get('reconstruction_verified') is True and re.fullmatch('[0-9a-f]{40}',str(row.get('target_cdhash'))),'差量缺少原生重建和签名验证')
    patch=path/item['name']
    require(patch.is_file() and not patch.is_symlink() and patch.stat().st_size==item['bytes'],'差量附件缺失或大小与回执不一致')
    with patch.open('rb') as f:require('sha256:'+file_digest(f,'sha256').hexdigest()==item['digest'],'差量附件与原生生成记录摘要不同')
    require(row.get('status')==('delta' if item['bytes']<report['asset']['bytes'] else 'full-is-smaller'),'差量选择与实测传输大小不一致')
    return row
def previous(releases,version):
    def tup(v):return tuple(map(int,v.split('.')))
    found=[]
    for r in releases:
        tag=r['tag_name']
        if r['draft'] or r['prerelease'] or not re.fullmatch('v'+VERSION,tag) or tup(tag[1:])>=tup(version):continue
        v=tag[1:];a={x['name']:x for x in r['assets']};names={k:cfg.macos_dmg_name(k,v) for k in ('arm64','x64')}
        if all(n in a for n in names.values()):
            found.append((tup(v),v,{k:a[n] for k,n in names.items()}))
    return max(found,key=lambda r:r[0]) if found else None
def applicable(row,prev,arch):
    if not prev:
        require(row is None or row['status']=='first-release','当前无旧版，差量却指定了来源');return None
    require(row is not None and row['status'] in ('delta','full-is-smaller'),'需要当前双架构构建针对上一公开 macOS 版生成并验证的差量回执')
    _,v,assets=prev;m=assets[arch];src=row['source']
    require(src['version']==v and src['asset']=={'name':m['name'],'bytes':m['size'],'digest':m.get('digest')} and m['state']=='uploaded','旧版 macOS 或磁盘映像与补丁实际来源不同')
    return row['delta'] if row['status']=='delta' else None
