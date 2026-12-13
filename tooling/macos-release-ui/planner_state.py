"""Read only this disposable planner's fixture row and appearance."""
import hashlib, json, pathlib, plistlib, sqlite3, sys, time
from contextlib import closing
from datetime import datetime
from uuid import UUID
root=pathlib.Path.home()/'Library/Containers/com.viliana.weekglacier/Data/Library'
out=pathlib.Path(sys.argv[2])
def snapshot():
    dbs=list((root/'Application Support').rglob('weekglacier.sqlite3'))
    if len(dbs)!=1:raise ValueError('The installed app did not create its database')
    with closing(sqlite3.connect(dbs[0].as_uri()+'?mode=ro',uri=True)) as db:
        rows=db.execute("select id,title,start_utc,end_utc,time_zone_id,color_key,notes,is_all_day from events where title=? and deleted_at_utc is null",('Orchid61',)).fetchall()
    if len(rows)!=1 or not rows[0][0] or datetime.fromisoformat(rows[0][2].replace('Z','+00:00'))>=datetime.fromisoformat(rows[0][3].replace('Z','+00:00')):raise ValueError('The saved test event was not found')
    pref=root/'Preferences/com.viliana.weekglacier.plist'
    prefs=plistlib.loads(pref.read_bytes())
    mode=next((v for k,v in prefs.items() if k in ('appearance_v1','flutter.appearance_v1')),None)
    saved=json.loads(mode)
    if saved['mode']!='light':raise ValueError('Saved appearance is not light')
    device=next((v for k,v in prefs.items() if k in ('cloud_installation_device_id','flutter.cloud_installation_device_id')),None)
    hashed=hashlib.sha256(str(UUID(device)).encode()).hexdigest()
    if hashed!=json.loads((out.parent/'subject.json').read_text())['install_device_sha256']:raise ValueError('Installation device differs from initial OAuth request')
    return dict(event=list(rows[0]),appearance=saved,device_sha256=hashed)
for i in range(36):
    try:data=snapshot();break
    except (ValueError,TypeError,FileNotFoundError):
        if i==35:raise
        time.sleep(.4)
if sys.argv[1]=='baseline':out.write_text(json.dumps(data))
else:
    if data!=json.loads(out.read_text()):raise ValueError('Fixture event or appearance changed')
print('Verified one normal saved event and light appearance')
