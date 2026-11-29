"""Keep the WeekGlacier ICP link on its homepage, with no public security filing."""
import os
import re
from pathlib import Path
import sys
import tempfile

try:
    import publisher_config as _cfg
except ImportError:
    _cfg = None

ORIGIN = _cfg.PUBLIC_ORIGIN if _cfg else "https://cloud.viliana.cn"
SITE = Path("/srv/weekglass-public")
ICP = '<a class="icp-record" href="https://beian.miit.gov.cn/" rel="noreferrer" target="_blank">赣ICP备2026021155号</a>'
GROUP = '<nav class="filing-records" aria-label="网站备案">'
POLICE = '<a class="public-security-record" href="https://beian.mps.gov.cn/#/query/webSearch?code=36040202000426" rel="noreferrer" target="_blank"><img src="/assets/weekglass-filing.png" width="18" height="20" alt="">赣公网安备36040202000426号</a>'
NUMBER = "36040202000426"
PAGES = {"index":"/", "pricing":"/pricing", "privacy":"/privacy", "support":"/support", "terms":"/terms", "macos-download":"/download/macos"}


def footer(data, home):
    s = data.decode("utf-8")
    def replace(match):
        old = match.group()
        clean = old.replace(POLICE, "")
        if home:
            if ICP not in clean:
                if "beian.miit.gov.cn" in clean or "ICP备" in clean:
                    raise ValueError("unexpected ICP entry in the homepage footer")
                clean = clean[:-len("</footer>")] + GROUP + ICP + "</nav></footer>"
        else:
            clean = clean.replace(GROUP + ICP + "</nav>", "").replace(ICP, "")
            if clean != old and re.fullmatch(r"<footer\b[^>]*>\s*</footer>",clean):
                return ""
        return clean
    s = re.sub(r"<footer\b[^>]*>.*?</footer>",replace,s,flags=re.S)
    if NUMBER in s or s.count(ICP) != int(home):
        raise ValueError("unexpected filing links in HTML")
    return s.encode("utf-8")


def save(path, data):
    ref = path.stat()
    fd, name = tempfile.mkstemp(dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            os.fchown(f.fileno(),ref.st_uid,ref.st_gid)
            os.fchmod(f.fileno(),ref.st_mode & 0o777)
            f.write(data); f.flush(); os.fsync(f.fileno())
        os.replace(name,str(path))
    finally:
        if os.path.exists(name): os.unlink(name)


def apply(site, live):
    from urllib.request import urlopen
    changed = []
    try:
        for name, url in PAGES.items():
            p = site/(name+".html")
            if name=="macos-download" and not p.exists(): continue
            before = p.read_bytes()
            after = footer(before,url=="/")
            if before == after: continue
            if live:
                save(p,after)
                changed.append((p,before))
                with urlopen(ORIGIN+url,timeout=8) as r:
                    page = r.read().decode("utf-8")
                    if NUMBER in page or page.count(ICP)!=int(url=="/"):
                        raise ValueError("unexpected live footer at "+url)
            else: p.write_bytes(after)
    except Exception:
        for p,before in reversed(changed): save(p,before)
        raise


if __name__=="__main__":
    if sys.argv[1:2]==["--deploy"]:
        import fcntl
        with open("/etc/nginx/.weekglass-windows-download.lock","a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            apply(SITE,True)
    else:
        apply(Path(__file__).resolve().parents[2]/"infra/weekglass/public-site",False)
