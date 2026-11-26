"""Apply the filing footer to the existing WeekGlass public pages, without replacing their content."""
import os
import re
from pathlib import Path
import sys
import tempfile
import subprocess

NUMBER = "36040202000426"
LINK = '<a class="public-security-record" href="https://beian.mps.gov.cn/#/query/webSearch?code=36040202000426" rel="noreferrer" target="_blank"><img src="/assets/weekglass-filing.png" width="18" height="20" alt="">赣公网安备36040202000426号</a>'
STYLE = ".footer .public-security-record{display:inline-flex;align-items:center;gap:6px;white-space:nowrap}.footer .public-security-record img{width:18px;height:20px;flex:none}.footer .public-security-record:hover{text-decoration:underline}"
PAGES = ("index", "pricing", "privacy", "support", "terms")
ROUTE = "    location = /assets/weekglass-filing.png {\n        alias /srv/weekglass-public/assets/weekglass-filing.png;\n    }\n"


def footer(data):
    s=data.decode("utf-8")
    m=list(re.finditer(r'<footer\b[^>]*>.*?</footer>',s,flags=re.S))
    if len(m)!=1: raise ValueError("public page must have one footer")
    if NUMBER in s:
        if m[0].group().count(LINK)!=1: raise ValueError("different existing filing entry")
    else:
        i=m[0].end()-len("</footer>")
        s=s[:i]+LINK+s[i:]
    # Refresh the previous cached stylesheet only on the pages that use it.
    s=re.sub(r'(/assets/weekglass\.css)(?:\?v=[\w.-]+)?(?=")',r'\1?v=20261126-filing',s)
    return s.encode("utf-8")


def file_map(site, icon, vhost=None):
    changed={site/(p+".html"):footer((site/(p+".html")).read_bytes()) for p in PAGES}
    css=site/"assets"/"weekglass.css"
    data=css.read_bytes()
    changed[css]=data if STYLE.encode() in data else data.rstrip()+b"\n"+STYLE.encode()+b"\n"
    changed[site/"assets"/"weekglass-filing.png"]=icon
    if vhost is not None:
        orig=vhost.read_bytes()
        if ROUTE.encode() not in orig:
            anchor=b"    location = /assets/weekglass-mark.png {"
            if orig.count(anchor)!=1 or b"location = /assets/weekglass-filing.png" in orig:
                raise ValueError("the active WeekGlass vhost has a different asset layout")
            changed[vhost]=orig.replace(anchor,ROUTE.encode()+anchor)
    return changed


def save(p, data, ref):
    fd, name=tempfile.mkstemp(dir=str(p.parent))
    try:
        with os.fdopen(fd,"wb") as f:
            os.fchown(f.fileno(),ref.st_uid,ref.st_gid)
            os.fchmod(f.fileno(),ref.st_mode & 0o777)
            f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(name,str(p))
    finally:
        if os.path.exists(name):os.unlink(name)


def deploy(site,icon,vhost):
    import fcntl
    import urllib.request
    import time
    lock=os.open("/etc/nginx/.weekglass-windows-download.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        fcntl.flock(lock,fcntl.LOCK_EX)
        updates=file_map(site,icon,vhost)
        previous={p:(p.read_bytes() if p.exists() else None, (p if p.exists() else site/"assets"/"weekglass-mark.png").stat()) for p in updates}
        changed=[]
        try:
            # Make the icon available first. The public HTML then switches in place.
            for p in sorted(updates,key=lambda p: p.suffix==".html"):
                if updates[p]==previous[p][0]:continue
                save(p,updates[p],previous[p][1]);changed.append(p)
                if p==vhost:
                    subprocess.run(["nginx","-t"], check=True)
                    subprocess.run(["systemctl","reload","nginx"], check=True)
            for attempt in range(10):
                try:
                    with urllib.request.urlopen("https://cloud.viliana.cn/assets/weekglass-filing.png",timeout=5) as r:
                        if r.read()!=icon:raise ValueError("public filing icon differs")
                    break
                except (ValueError,OSError):
                    if attempt==9:raise
                    time.sleep(.35)
            for p in PAGES:
                with urllib.request.urlopen("https://cloud.viliana.cn/"+("" if p=="index" else p),timeout=6) as r:
                    if LINK not in r.read().decode("utf-8"):raise ValueError("filing footer missing at "+p)
            print("Published filing footer: /, /pricing, /privacy, /support, /terms")
        except Exception:
            for p in reversed(changed):
                old,stat=previous[p]
                if old is None:p.unlink()
                else:save(p,old,stat)
            if vhost in changed:
                subprocess.run(["nginx","-t"],check=True);subprocess.run(["systemctl","reload","nginx"],check=True)
            raise
    finally:
        os.close(lock)


if __name__=="__main__":
    if sys.argv[1:2]==["--deploy"]:
        deploy(Path("/srv/weekglass-public"),Path(sys.argv[2]).read_bytes(),Path("/etc/nginx/conf.d/weekglass-https.conf"))
    else:
        site=Path(__file__).resolve().parents[2]/"infra/weekglass/public-site"
        for p,data in file_map(site,(site/"assets/weekglass-filing.png").read_bytes()).items():
            if not p.exists() or data!=p.read_bytes():p.write_bytes(data)
