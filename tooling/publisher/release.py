"""WeekGlacier release workflow. Run from the publisher checkout, not from a client build directory."""
from __future__ import annotations

import argparse
import contextlib
from datetime import datetime, timezone
import hashlib
import json
import msvcrt
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import cnb
import macos_candidate
import publisher_config as cfg
import website

REPO = cfg.GITHUB_REPO
REMOTE = f"https://github.com/{REPO}.git"
API = f"https://api.github.com/repos/{REPO}"
TAG_PATTERN = r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
VERSION_RE = re.compile(r"^version:\s*(" + TAG_PATTERN[1:] + r")\+([1-9][0-9]*)\s*$", re.M)
PLATFORMS = ("windows-x64", "android-arm64")
POWERSHELL = ("powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File")
ROOT = Path(__file__).absolute().parents[2]
SHORT = Path("C:/WG/development")
if SHORT.is_dir() and SHORT.samefile(ROOT):
    ROOT = SHORT
TOOLS = ROOT / "tooling/publisher"
JOBS = ROOT / ".release-jobs"


class ReleaseError(RuntimeError):
    pass


def announce(message):
    print(message, flush=True)


def destination(name, operation, *args, **kwargs):
    try:
        return operation(*args, **kwargs)
    except (OSError, ValueError, RuntimeError) as exc:
        raise ReleaseError(f"{name}：{exc}") from exc


def run(command, *, cwd=ROOT, capture=True, timeout=None, log=None):
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GH_PROMPT_DISABLED": "1",
           "GCM_INTERACTIVE": "Never", "PYTHONUTF8": "1"}
    if Path(command[0]).name.lower() in ("gh", "gh.exe") and list(command[1:3]) == ["release", "upload"]:
        # The authenticated release endpoint timed out large HTTP/2 uploads;
        # the same attachment completed over HTTP/1.1 on this release host.
        settings = [opt for opt in env.get("GODEBUG", "").split(",") if opt and not opt.startswith("http2client=")]
        env["GODEBUG"] = ",".join([*settings, "http2client=0"])
    if Path(command[0]).name.lower() == "powershell.exe":
        # A pwsh parent may have injected Core modules that Windows PowerShell cannot load.
        env = {key: value for key, value in env.items() if key.upper() != "PSMODULEPATH"}
    try:
        if log is not None:
            with log.open("a", encoding="utf-8") as stream:
                stream.write(f"\n{datetime.now(timezone.utc).isoformat()}\n")
                with subprocess.Popen([str(p) for p in command], cwd=cwd, env=env,
                                      stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT, encoding="utf-8", errors="replace") as child:
                    for line in child.stdout:
                        stream.write(line)
                        stream.flush()
                        print(line, end="", flush=True)
                    if child.wait():
                        raise ReleaseError(f"构建失败，退出码 {child.returncode}。日志：{log}")
            return None
        result = subprocess.run([str(p) for p in command], cwd=cwd, env=env,
                                stdin=subprocess.DEVNULL, timeout=timeout,
                                capture_output=capture, encoding="utf-8", errors="replace")
    except FileNotFoundError as exc:
        raise ReleaseError(f"缺少运行工具：{command[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise ReleaseError(f"工具执行超时：{Path(command[0]).name}") from exc
    if result.returncode:
        detail = (result.stderr or result.stdout or "").strip() if capture else ""
        raise ReleaseError(f"{Path(command[0]).name} 执行失败，退出码 {result.returncode}"
                           + (f"：{detail}" if detail else "。查看上方日志。"))
    return result.stdout if capture else None


def git(source, *args, **options):
    return run(["git", "-c", "core.longpaths=true", "-C", source, *args], **options).strip()


def client_version(text):
    matches = list(VERSION_RE.finditer(text))
    if len(matches) != 1:
        raise ReleaseError("源码 pubspec.yaml 必须含有唯一的版本及构建号，例如 0.22.7+56。")
    match = matches[0]
    version, build = match.group(1), int(match.group(5))
    if build > 2100000000:
        raise ReleaseError("构建号超出 Android 可用范围。")
    return version, build


def version_tuple(version):
    if not re.fullmatch(TAG_PATTERN, "v" + version):
        raise ReleaseError(f"无法识别正式版本：{version}")
    return tuple(int(x) for x in version.split("."))


def artifact_name(platform, version):
    if platform == "windows-x64":
        return cfg.windows_installer_name(version)
    return cfg.android_apk_name(version)


def get_public_json(url):
    req = Request(url, headers={"User-Agent": cfg.USER_AGENT,
                                "Accept": "application/vnd.github+json",
                                "X-GitHub-Api-Version": "2022-11-28"})
    with urlopen(req, timeout=25) as response:
        return json.load(response)


def public_releases():
    page = 1
    releases = []
    while True:
        batch = get_public_json(API + f"/releases?per_page=100&page={page}")
        if not isinstance(batch, list):
            raise ReleaseError("GitHub 发行列表格式异常。")
        releases.extend(batch)
        if len(batch) < 100:
            return releases
        page += 1


def latest_download(releases, platform, exclude=None):
    versions = []
    for release in releases:
        tag = release["tag_name"]
        if release["draft"] or release["prerelease"] or tag == exclude or not re.fullmatch(TAG_PATTERN, tag):
            continue
        version = tag[1:]
        if any(a["name"] == artifact_name(platform, version) and a["state"] == "uploaded"
               for a in release["assets"]):
            versions.append(version)
    if not versions:
        raise ReleaseError("GitHub 未找到该平台已有的正式安装包。")
    return max(versions, key=version_tuple)


def remote_tags(source, *tags):
    refs = [f"refs/tags/{tag}{suffix}" for tag in tags for suffix in ("", "^{}")]
    result = git(source, "ls-remote", "--tags", REMOTE, *refs, timeout=35)
    found = dict((ref, sha) for sha, ref in (line.split() for line in result.splitlines()))
    return {tag: found.get(f"refs/tags/{tag}^{{}}", found.get(f"refs/tags/{tag}")) for tag in tags}


def cloud_python():
    configured = cfg.env("WEEKGLACIER_UPDATE_PYTHON", "WEEKGLASS_UPDATE_PYTHON")
    if configured:
        return Path(configured)
    own_venv = ROOT / ".venv-updates/Scripts/python.exe"
    if own_venv.is_file():
        return own_venv
    return ROOT.parent / ".venv-updates/Scripts/python.exe"


def cloud(action, platform, *args, capture=True):
    return run([cloud_python(), TOOLS / "cloud.py", action, "--platform", platform, *args],
               capture=capture, timeout=100 if action in ("probe", "preflight") else None)


def source_identity(source):
    if not source.is_dir():
        raise ReleaseError(f"源码目录不存在：{source}")
    root = Path(git(source, "rev-parse", "--show-toplevel"))
    if not root.samefile(source):
        raise ReleaseError("请选择 Git 源码工作区的根目录。")
    if git(source, "status", "--porcelain=v1", "--untracked-files=all"):
        raise ReleaseError("源码工作区有未提交的文件。发行版必须来自一个确定的 Git 提交。")
    commit = git(source, "rev-parse", "--verify", "HEAD^{commit}")
    return (*client_version(git(source, "show", f"{commit}:apps/client/pubspec.yaml")), commit)


def file_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                     dir=path.parent, prefix=".journal-", delete=False) as temp:
        try:
            json.dump(value, temp, ensure_ascii=False, indent=2)
            temp.write("\n")
            temp.flush()
            os.fsync(temp.fileno())
        except BaseException:
            temp.close()
            Path(temp.name).unlink(missing_ok=True)
            raise
    Path(temp.name).replace(path)


def new_enough(version, build, old_version, old_build):
    return version_tuple(version) > version_tuple(old_version) and build > old_build


def inspect(source, platform, *, plan_only=False, local_only=False):
    version, build, commit = source_identity(source)
    tag = f"v{version}"
    path = JOBS / f"{platform}-{version}+{build}"
    journal = path / "release.json"
    job = file_json(journal) if journal.is_file() else None
    active_release = job and job.get("commit") == commit and job.get("mode")
    download = latest_download(public_releases(), platform, exclude=tag if active_release else None)
    baseline = json.loads(cloud("probe", platform))
    stable_tag = f"v{download}"
    refs = remote_tags(source, stable_tag, tag)
    ancestor = refs[stable_tag]
    if not ancestor:
        raise ReleaseError(f"已有发行版缺少远端源码标签：{stable_tag}")
    old_version, old_build = client_version(git(source, "show", f"{ancestor}:apps/client/pubspec.yaml"))
    if old_version != download:
        raise ReleaseError(f"GitHub 标签 {stable_tag} 的源码版本与安装包不一致。")
    announce(f"源码：{version}+{build}  {commit[:12]}\n"
             f"GitHub 下载：{download}+{old_build}\n"
             f"应用内更新：{baseline['version']}+{baseline['build']}")
    if job and job["commit"] != commit:
        raise ReleaseError(f"{version}+{build} 已用于其他提交，请使用新版本及构建号。")
    errors = []
    exact_baseline = local_only and commit == ancestor and (version, build) == (download, old_build)
    cloud_current = (baseline["version"], baseline["build"])
    if not local_only and not active_release and commit == ancestor and (version, build) == (download, old_build) == cloud_current:
        raise ReleaseError("当前源码就是正式版。请提交新的版本号和构建号后再发布。")
    if not exact_baseline and not new_enough(version, build, download, old_build):
        errors.append("版本号和构建号都须高于该平台的 GitHub 正式版。")
    if not (exact_baseline and cloud_current == (version, build)) and not new_enough(version, build, *cloud_current):
        if not (active_release and job["mode"] == "publish" and cloud_current == (version, build)):
            errors.append("版本号和构建号都须高于该平台的应用内正式版。")
    try:
        git(source, "merge-base", "--is-ancestor", ancestor, commit)
    except ReleaseError:
        errors.append(f"源码需包含本平台的正式版提交 {stable_tag}。")
    if refs[tag] is not None and not ((active_release or exact_baseline) and refs[tag] == commit):
        errors.append(f"GitHub 标签 {tag} 已被使用。请选择新版本。")
    if plan_only and active_release:
        announce("发现现有发布记录，正式操作会从已完成的阶段继续。")
    if errors:
        raise ReleaseError("\n".join(errors))
    if exact_baseline:
        announce("本次仅从正式标签生成本地验收包。")
    return {"platform": platform, "version": version, "build": build, "tag": tag, "commit": commit,
            "baseline": baseline, "path": path}, job


@contextlib.contextmanager
def release_lock(name="running.lock"):
    JOBS.mkdir(parents=True, exist_ok=True)
    with (JOBS / name).open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise ReleaseError("发布器正在执行另一项操作。") from exc
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


@contextlib.contextmanager
def operation_lock(platform, action):
    with contextlib.ExitStack() as locks:
        if platform == "android-arm64":
            locks.enter_context(release_lock("android-package.lock"))
        if platform != "android-arm64" or action != "prepare":
            locks.enter_context(release_lock())
        yield


def save(job_path, job, **changes):
    job.update(changes, updated_at=datetime.now(timezone.utc).isoformat())
    write_json(job_path / "release.json", job)


def require_direct_child(path, parent):
    if path.is_symlink() or path.is_junction() or path.resolve().parent != parent.resolve():
        raise ReleaseError(f"发布目录指向预期位置之外：{path}")


def isolated_build(source, spec, job_path, output):
    worktree = job_path / "src"
    require_direct_child(worktree, job_path)
    # Remove only an interrupted, registered release worktree owned by this job.
    if worktree.exists():
        registered = git(source, "worktree", "list", "--porcelain")
        candidates = [Path(line[9:]) for line in registered.splitlines() if line.startswith("worktree ")]
        if not any(p.exists() and p.samefile(worktree) for p in candidates):
            raise ReleaseError(f"发现未登记的构建目录：{worktree}")
        git(source, "worktree", "remove", "--force", worktree)
    git(source, "worktree", "add", "--detach", worktree, spec["commit"])
    try:
        run([*POWERSHELL, TOOLS / "BuildCandidate.ps1", "-Platform", spec["platform"], "-Source", worktree,
             "-Output", output, "-Version", spec["version"], "-Build", spec["build"]],
            log=job_path / "build.log")
    finally:
        require_direct_child(worktree, job_path)
        try:
            git(source, "worktree", "remove", "--force", worktree)
        except ReleaseError as error:
            # The build deposits its verified package outside the disposable src.
            # A Windows file lock during cleanup must not undo that result or
            # mask a build error already in flight. Never remove an unregistered tree.
            warning = f"构建工作区未清理：{worktree}\n{error}"
            (job_path / "cleanup.log").write_text(warning, encoding="utf-8")
            announce(warning)


def integrity(path):
    with path.open("rb") as stream:
        return {"bytes": path.stat().st_size, "digest": "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest()}


def runtime_inventory(root):
    if root.is_symlink() or root.is_junction():
        raise ReleaseError(f"更新载荷目录被重定向：{root}")
    inventory = {}
    for folder, directories, files in os.walk(root):
        for name in directories + files:
            entry = Path(folder) / name
            if entry.is_symlink() or entry.is_junction():
                raise ReleaseError(f"更新载荷包含重定向文件：{entry}")
            if name in files:
                inventory[entry.relative_to(root).as_posix()] = integrity(entry)
    if cfg.WINDOWS_EXE_NAME not in inventory or cfg.WINDOWS_UPDATER_NAME not in inventory:
        raise ReleaseError("Windows 更新载荷缺少正式运行文件。")
    return inventory


def prepare(source, spec, job):
    path = spec["path"]
    require_direct_child(JOBS, ROOT)
    require_direct_child(path, JOBS)
    path.mkdir(parents=True, exist_ok=True)
    if job is None:
        job = {k: spec[k] for k in ("platform", "version", "build", "tag", "commit")}
        save(path, job, stage="planned")
    build_dir = path / "package"
    require_direct_child(build_dir, path)
    installer = build_dir / artifact_name(spec["platform"], spec["version"])
    target = (build_dir / cfg.windows_runtime_dir_name(spec['version'])
              if spec["platform"] == "windows-x64" else installer)
    if job.get("asset"):
        if not installer.is_file() or integrity(installer) != job["asset"] or not target.exists():
            raise ReleaseError(f"已有安装包与发布记录不符：{installer}。已保留记录，未重新生成同一发行包。")
        announce(f"复用已验收安装包：{installer}")
    else:
        if build_dir.exists():
            shutil.rmtree(build_dir)
        build_dir.mkdir()
        announce("正在从指定提交构建并验证安装包。")
        started = time.perf_counter()
        isolated_build(source, spec, path, build_dir)
        if not installer.is_file() or not target.exists():
            raise ReleaseError("构建脚本未生成约定的安装包和更新载荷。")
        save(path, job, stage="prepared", asset=integrity(installer),
             windows_runtime=runtime_inventory(target) if spec["platform"] == "windows-x64" else None,
             toolchain=file_json(ROOT / "tooling/versions.json"),
             package_seconds=round(time.perf_counter() - started, 1))
        announce(f"安装包：{installer}")
    return job, installer, target


def gh_executable():
    configured = cfg.env("WEEKGLACIER_GH", "WEEKGLASS_GH")
    if configured:
        return Path(configured)
    found = shutil.which("gh")
    if found:
        return Path(found)
    return cfg.toolchain_dir() / "github-cli/gh.exe"


def gh_api(*args):
    return run([gh_executable(), "api", *args], timeout=45)


def github_preflight():
    gh = gh_executable()
    try:
        run([gh, "auth", "status", "--hostname", "github.com"], timeout=30)
    except ReleaseError as exc:
        if not gh.is_file():
            raise
        raise ReleaseError(f"GitHub CLI 未通过登录检查。先运行：& '{gh}' auth login --hostname github.com") from exc
    if gh_api(f"repos/{REPO}", "--jq", ".permissions.push").strip() != "true":
        raise ReleaseError(f"当前 GitHub CLI 登录没有 {cfg.PRODUCT_NAME} 仓库的写权限。")


def push_tag(source, spec, *, dry_run=False):
    # Git uses the existing gh login for only this command. No token enters argv.
    path = gh_executable().as_posix()
    quoted = "'" + path.replace("'", "'\\''") + "'"
    refspec = f"{spec['commit']}:refs/tags/{spec['tag']}"
    git(source, "-c", "credential.helper=", "-c", f"credential.helper=!{quoted} auth git-credential",
        "push", *(["--dry-run"] if dry_run else []), REMOTE, refspec, timeout=180)


def github_release(tag):
    pages = json.loads(gh_api(f"repos/{REPO}/releases?per_page=100", "--paginate", "--slurp"))
    items = [item for page in pages for item in page if item["tag_name"] == tag]
    if len(items) > 1:
        raise ReleaseError(f"GitHub 存在同标签的多个发行记录：{tag}")
    return items[0] if items else None


def recorded_github_release(tag, job, preview):
    if preview and job.get("github_release_id") is not None:
        release = json.loads(gh_api(f"repos/{REPO}/releases/{int(job['github_release_id'])}"))
        if (release.get("id"), release.get("tag_name")) != (job["github_release_id"], tag):
            raise ReleaseError("GitHub 草稿编号与源码标签不一致。")
        return release
    return github_release(tag)


def create_preview_draft(spec, notes):
    # The release list can lag immediately after creation. The POST response
    # contains the new draft and its stable ID; drafts cannot be fetched by tag.
    with tempfile.TemporaryDirectory(prefix="github-draft-", dir=spec["path"]) as tmp:
        payload = Path(tmp) / "draft.json"
        write_json(payload, {"tag_name": spec["tag"], "target_commitish": spec["commit"], "name": spec["title"],
                             "body": notes.read_text(encoding="utf-8"), "draft": True, "prerelease": True,
                             "make_latest": "false"})
        result = json.loads(gh_api("--method", "POST", f"repos/{REPO}/releases", "--input", payload))
    if result.get("tag_name") != spec["tag"] or result.get("draft") is not True:
        raise ReleaseError("GitHub 创建预览草稿后未返回指定的草稿记录。")
    return result


def verify_asset(release, installer, expected):
    same_name = [a for a in release["assets"] if a["name"] == installer.name]
    if not same_name:
        return False
    if len(same_name) != 1 or same_name[0]["state"] != "uploaded" or \
            (same_name[0]["size"], same_name[0].get("digest")) != (expected["bytes"], expected["digest"]):
        raise ReleaseError(f"GitHub 已有同名附件，内容与本次安装包不一致：{installer.name}")
    return True


def verify_download(tag, installer, expected, *, prerelease=False):
    for attempt in range(4):
        try:
            release = get_public_json(API + f"/releases/tags/{tag}")
            break
        except HTTPError as exc:
            if exc.code != 404 or attempt == 3:
                raise
            time.sleep(2 ** attempt)
    if release["draft"] or release["prerelease"] is not prerelease or not verify_asset(release, installer, expected):
        raise ReleaseError("GitHub 尚未提供指定发行类型的安装包。")
    asset = next(a for a in release["assets"] if a["name"] == installer.name)
    req = Request(asset["browser_download_url"], method="HEAD", headers={"User-Agent": cfg.USER_AGENT})
    with urlopen(req, timeout=30) as response:
        if response.status != 200 or int(response.headers.get("Content-Length", -1)) != expected["bytes"]:
            raise ReleaseError("公开下载链接未返回完整安装包的长度。")
    return release["html_url"]


def expected_redirect_bytes(installer, expected):
    start = min(65536, expected["bytes"] - 16)
    if start <= 0:
        raise ReleaseError("安装包过小，无法验证非零起点的续传。")
    with installer.open("rb") as stream:
        stream.seek(start)
        sample = stream.read(16)
    if len(sample) != 16:
        raise ReleaseError("读取安装包的续传校验段失败。")
    return {**expected, "range_start": start, "range_bytes": sample.hex()}


def prepare_github(source, spec, job, installer, notes):
    path, tag = spec["path"], spec["tag"]
    preview = spec.get("prerelease", False)
    title = spec.get("title", f"{cfg.PRODUCT_NAME} {spec['version']}")
    if remote_tags(source, tag)[tag] != spec["commit"]:
        push_tag(source, spec)
    if remote_tags(source, tag)[tag] != spec["commit"]:
        raise ReleaseError("远端 Git 标签未指向本次源码提交。")
    release = recorded_github_release(tag, job, preview)
    gh = gh_executable()
    if release is None and preview:
        release = create_preview_draft(spec, notes)
    elif release is None:
        run([gh, "release", "create", tag, "--repo", REPO, "--verify-tag", "--draft",
             "--title", title, "--notes-file", notes], timeout=60)
        release = github_release(tag)
    if not release:
        raise ReleaseError("GitHub 发行列表暂未返回新建草稿，请用原命令继续。")
    if (release["prerelease"] is not preview or (preview and release.get("name") != title)
            or (release.get("body") or "").replace("\r\n", "\n").strip() != notes.read_text(encoding="utf-8")):
        raise ReleaseError("GitHub 已有发行记录与本次发行说明不一致。")
    if job.get("github_release_id") not in (None, release["id"]) or any(
            a["name"] != installer.name for a in release["assets"]):
        raise ReleaseError("GitHub 发行记录或附件已被其他操作修改。")
    if job.get("github_release_id") is None:
        save(path, job, github_release_id=release["id"])
    starter = [a for a in release["assets"] if a["name"] == installer.name and a["state"] == "starter"]
    if release["draft"] and len(starter) == len(release["assets"]) == 1 and starter[0]["size"] == 0:
        # GitHub can leave an empty starter on an interrupted upload. Only this private draft is eligible.
        gh_api("--method", "DELETE", f"repos/{REPO}/releases/assets/{int(starter[0]['id'])}")
        release = recorded_github_release(tag, job, preview)
        if not release or release["id"] != job["github_release_id"]:
            raise ReleaseError("恢复上传时 GitHub 草稿已变化。")
    if not verify_asset(release, installer, job["asset"]):
        if not release["draft"]:
            raise ReleaseError("该标签已公开但缺少本次附件。")
        announce("正在上传 GitHub 安装包。")
        run([gh, "release", "upload", tag, installer, "--repo", REPO], capture=False, timeout=900)
        release = recorded_github_release(tag, job, preview)
        if not release or not verify_asset(release, installer, job["asset"]):
            raise ReleaseError("GitHub 未返回已验证的安装包附件。")
    return release


def promote_github(spec, job, installer, notes, release=None):
    path, tag = spec["path"], spec["tag"]
    preview = spec.get("prerelease", False)
    if release is None:
        release = recorded_github_release(tag, job, preview)
    if not release or release["id"] != job["github_release_id"] or release["prerelease"] is not preview or \
            (preview and release.get("name") != spec["title"]) or \
            (release.get("body") or "").replace("\r\n", "\n").strip() != notes.read_text(encoding="utf-8") or \
            len(release["assets"]) != 1 or not verify_asset(release, installer, job["asset"]):
        raise ReleaseError("GitHub 发行内容已变化，未转为正式发行。")
    if release["draft"]:
        run([gh_executable(), "release", "edit", tag, "--repo", REPO, "--draft=false",
             *(["--prerelease", "--latest=false"] if preview else [])], timeout=60)
    link = verify_download(tag, installer, job["asset"], prerelease=preview)
    save(path, job, stage="github_public", github_url=link)
    announce(f"公开下载已验证：{link}")


def publish_github(source, spec, job, installer, notes):
    release = prepare_github(source, spec, job, installer, notes)
    promote_github(spec, job, installer, notes, release)


def publish(source, spec, job, mode, input_notes):
    path = spec["path"]
    if not input_notes or not input_notes.is_file():
        raise ReleaseError("请选择 UTF8 格式的 Markdown 发行说明。")
    note_text = input_notes.read_text(encoding="utf-8-sig").strip()
    if not note_text:
        raise ReleaseError("发行说明为空。")
    if job and job.get("mode") and job["mode"] != mode:
        raise ReleaseError("同一版本已有发布记录。请使用当时的发布方式重试。")
    full_downloads = mode == "publish"
    if mode == "publish":
        # Verify route management before ever staging a GitHub draft or Git tag.
        announce("正在核对应用内更新和续签权限。")
        announce(cloud("preflight", spec["platform"]).strip())
    github_preflight()
    push_tag(source, spec, dry_run=True)
    if not (job and job.get("mode")) and github_release(spec["tag"]):
        raise ReleaseError("该标签已有 GitHub 发行记录，请使用新版本。")
    if full_downloads:
        announce("正在核对 CNB 和官网下载入口。")
        destination("CNB", cnb.preflight, spec["version"], artifact_name(spec["platform"], spec["version"]),
                    resume=bool(job and job.get("mode")), expected=(job or {}).get("asset"))
        redirect_baseline = destination("官网下载", website.preflight)
    reused = bool(job and job.get("asset"))
    job, installer, target = prepare(source, spec, job)
    # A build may take minutes. Re-read online limits before staging any remote changes.
    fresh, _ = inspect(source, spec["platform"])
    if fresh["commit"] != spec["commit"]:
        raise ReleaseError("构建期间原工作区切换了 Git 提交，请选回本次候选包的提交。")
    notes = path / "notes.md"
    if job.get("mode") and (not notes.is_file() or notes.read_text(encoding="utf-8") != note_text):
        raise ReleaseError("请使用首次发布时的同一份发行说明继续本次发布。")
    if not job.get("mode"):
        notes.write_text(note_text, encoding="utf-8", newline="\n")
        save(path, job, mode=mode)
    if full_downloads:
        redirect_base = path / "website-baseline.json"
        if not redirect_base.exists():
            write_json(redirect_base, redirect_baseline)
    if mode == "publish":
        base = path / "baseline.json"
        store = path / "update"
        if not base.exists():
            write_json(base, fresh["baseline"])
        options = ["--version", spec["version"], "--build", str(spec["build"]),
                   "--store", store, "--baseline", base]
        if not job.get("cloud_prepared"):
            if reused and spec["platform"] == "windows-x64" and runtime_inventory(target) != job["windows_runtime"]:
                raise ReleaseError("Windows 更新文件与首次验包结果不一致。发布停止，保留已验证的安装包。")
            announce("正在生成并验证应用内更新载荷。")
            result = json.loads(cloud("build", spec["platform"], *options, "--target", target))
            write_json(path / "update-candidate.json", result)
            save(path, job, cloud_prepared=True)
    if full_downloads:
        announce("正在准备 CNB 和 GitHub 的安装包草稿。")
        destination("CNB", cnb.prepare, spec["version"], installer, job["asset"], notes)
        prepare_github(source, spec, job, installer, notes)
        save(path, job, stage="downloads_prepared")
        promote_github(spec, job, installer, notes)
        announce("正在公开并验收 CNB 安装包。")
        cnb_release = destination("CNB", cnb.promote, spec["version"], installer, job["asset"])
        write_json(path / "cnb-publication.json", cnb_release)
        save(path, job, stage="cnb_public", cnb_url=cnb_release["url"])
        announce("正在切换并验收官网下载入口。")
        website_report = destination("官网下载", website.switch, spec["version"], cnb_release["url"],
                                     expected_redirect_bytes(installer, job["asset"]), file_json(redirect_base))
        write_json(path / "website-publication.json", website_report)
        save(path, job, stage="website_verified", website_report="website-publication.json")
    else:
        publish_github(source, spec, job, installer, notes)
    if mode == "publish":
        announce("正在切换并验收应用内更新频道。")
        result = json.loads(cloud("publish", spec["platform"], *options))
        write_json(path / "update-publication.json", result)
        save(path, job, update_report="update-publication.json")
    save(path, job, stage="complete")
    final_message = ("应用内更新、CNB 下载和 GitHub 源码与安装包已发布。" if full_downloads else
                     "GitHub 安装包已发布。应用内更新频道保持原状。")
    announce(f"{final_message}\n发布记录：{path / 'release.json'}")


def check_destinations(platform, source, spec, job):
    failures = 0
    checks = [("安装包构建", lambda: run([*POWERSHELL, TOOLS / "BuildCandidate.ps1", "-CheckOnly",
                                               "-Platform", platform, "-Source", source], timeout=90)),
                        ("GitHub 下载", github_preflight),
                        ("应用内更新", lambda: cloud("preflight", platform))]
    if platform in PLATFORMS:
        version = spec["version"]
        checks += [("CNB 下载", lambda: cnb.preflight(version, artifact_name(platform, version),
                                                     resume=bool(job and job.get("mode")), expected=(job or {}).get("asset"))),
                   ("官网下载", website.preflight)]
    for name, check in checks:
        try:
            check()
        except (OSError, ValueError, RuntimeError) as exc:
            announce(f"{name}检查未通过：{exc}")
            failures += 1
        else:
            announce(f"{name}检查通过。")
    return failures


def prepare_macos(source, action, validation_run, notes=None, upgrade_run=None):
    if action == "publish-download":
        raise ReleaseError("macOS 需用 publish 同时发布安装包和已签名的自动更新源。")
    if not validation_run or validation_run < 1:
        raise ReleaseError("请用 --validation-run 指定正式 macOS 候选的验收编号。")
    version, build, commit = source_identity(source)
    path = JOBS / f"macos-{version}+{build}"
    gh = gh_executable()
    announce(f"源码：{version}+{build}  {commit[:12]}")
    if action == "plan":
        destination("macOS 验收", macos_candidate.verify_run, gh, run, validation_run, commit)
        announce("两种架构的 macOS 发行候选已完成原生构建及启动。")
        return
    with contextlib.ExitStack() as locks:
        locks.enter_context(release_lock("macos-package.lock"))
        if action == "publish":
            locks.enter_context(release_lock())
        record = path / "release.json"
        prior = file_json(record) if record.is_file() else {}
        if prior and (prior.get("commit"), prior.get("validation_run")) != (commit, validation_run):
            raise ReleaseError("同一构建已有其他来源的候选，请使用原运行编号。")
        reports = destination("macOS 验收", macos_candidate.prepare, gh, run, validation_run,
                              commit, version, build, path / "package")
        if not prior:
            prior = {"platform":"macos","version":version,"build":build,"commit":commit,
                     "validation_run":validation_run,"stage":"prepared","builds":reports}
            write_json(record,prior)
        if action == "publish":
            import macos_release
            destination("macOS 正式发布", macos_release.publish, sys.modules[__name__], source,
                        version, build, commit, path, reports, notes, upgrade_run, prior)
        else:
            announce(f"两种架构的 DMG 已核验：{record}")


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=f"{cfg.PRODUCT_NAME} 发布脚本")
    parser.add_argument("action", choices=("plan", "prepare", "publish", "publish-download"))
    parser.add_argument("--platform", choices=(*PLATFORMS, "macos", "ios"), required=True)
    parser.add_argument("--source", type=Path, help="Git 工作区路径，默认使用目标平台的开发工作区")
    parser.add_argument("--notes", type=Path)
    parser.add_argument("--validation-run", type=int, help="iOS 真机包构建或 macOS 双架构验收的运行编号")
    parser.add_argument("--upgrade-run", type=int, help="macOS 单次真实升级验收运行编号")
    args = parser.parse_args(argv)
    platform_source = {"windows-x64": "windows", "android-arm64": "android", "macos": "macos", "ios": "ios"}[args.platform]
    source = (args.source or ROOT.parent / "source" / platform_source).absolute()
    try:
        if args.platform == "ios":
            import ios_release
            destination("iOS", ios_release.execute, sys.modules[__name__], source, args.action,
                        args.validation_run, args.notes)
            return 0
        if args.platform == "macos":
            prepare_macos(source, args.action, args.validation_run, args.notes, args.upgrade_run)
            return 0
        if args.action == "plan":
            spec, job = inspect(source, args.platform, plan_only=True)
            announce("版本、源码和标签检查通过。")
            return int(bool(check_destinations(args.platform, source, spec, job)))
        else:
            with operation_lock(args.platform, args.action):
                spec, job = inspect(source, args.platform, local_only=args.action == "prepare")
                if args.action == "prepare":
                    prepare(source, spec, job)
                    announce(f"发布记录：{spec['path'] / 'release.json'}")
                else:
                    publish(source, spec, job, args.action, args.notes)
        return 0
    except (ReleaseError, OSError, ValueError, KeyError, URLError) as exc:
        announce(f"操作停止：{exc}")
        return 1
    except KeyboardInterrupt:
        announce("操作已中断。再次执行相同操作可继续本次发布。")
        return 130


if __name__ == "__main__":
    sys.exit(main())
