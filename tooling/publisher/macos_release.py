"""Publish accepted native disk images; keep the private build and release channels distinct."""
import json
from pathlib import Path
import tempfile

import cnb
import macos_candidate as mc
import macos_delta
import macos_site as site
import publisher_config as cfg


def updater_settings(reports, key):
    for arch, report in reports.items():
        if not mc.native_identity(report):
            raise ValueError(f"{arch} 缺少受系统验证的 {cfg.PRODUCT_NAME} 正式签名和固定账号服务。")
        cfg_report = report.get("updater") or {}
        if (cfg_report.get("public_ed_key") != key or cfg_report.get("feed_url") != f"{site.ORIGIN}{cfg.MACOS_UPDATES_PREFIX}/{arch}/appcast.xml"
                or not all(cfg_report.get(k) is True for k in ("require_signed_feed","verify_before_extraction","installer_xpc"))):
            raise ValueError(f"{arch} 正式包的更新地址、公钥或安装服务与签名频道不一致。")


def accepted_upgrade(r, run_id, package_run, build):
    return (isinstance(r,dict) and "error" not in r and r.get("journey_run") == run_id
            and r.get("candidate_run") == package_run and r.get("previousBuild") == build
            and type(r.get("build")) is int and r["build"] > build
            and all(type(r.get(k)) is int and r[k] > 0 for k in ("pid","previousPid"))
            and r["pid"] != r["previousPid"] and r.get("application") == cfg.BUNDLE_ID
            and r.get("credentialOwner") == cfg.MACOS_ACCOUNT_SERVICE
            and r.get("protected_request") == "/v1/me/account"
            and r.get("authorization_after_upgrade") == "none" and r.get("authorization_ui_seen") is False
            and all(r.get(k) is True for k in ("same_bundle_path","sparkle_relaunch","schedule","appearance",
                    "plannerFrame","sameAccountAndDevice","authenticatedAccountRequest","baseline_label","successor_label")))


def upgrade_evidence(api, source, run_id, package_run, commit, build, path):
    if not run_id:
        raise ValueError("正式发布需要真实 macOS 跨版本升级的成功运行编号 --upgrade-run。")
    prior = path / "upgrade-acceptance.json"
    if prior.is_file():
        previous = api.file_json(prior)
        if (previous["run"] == run_id and previous["commit"] == commit and previous["from_build"] == build
                and accepted_upgrade(previous["receipt"],run_id,package_run,build)):
            return previous
        raise ValueError("本次发布已有不同的升级验收来源")
    gh = api.gh_executable()
    run = json.loads(api.gh_api(f"repos/{mc.VALIDATION_REPO}/actions/runs/{run_id}"))
    if (run.get("conclusion") != "success" or run.get("event") != "push"
            or run.get("path") != ".github/workflows/macos-release-journey.yml"
            or run.get("head_branch") != f"validation/macos-release-ui-{build}"):
        raise ValueError("指定运行未完成正式客户端的真实升级验收")
    if run["head_sha"] != commit:
        # Fixture-only changes may have a distinct commit. A change to app code,
        # dependencies or native packaging needs evidence for that actual candidate.
        api.git(source, "diff", "--exit-code", "--quiet", commit,run["head_sha"],"--",
                "apps/client/lib","apps/client/macos","apps/client/pubspec.yaml","apps/client/pubspec.lock",
                "packages","tooling/scripts/package-macos.sh")
    with tempfile.TemporaryDirectory(dir=path,prefix="upgrade-evidence-") as scratch:
        api.run([gh,"run","download",str(run_id),"--repo",mc.VALIDATION_REPO,"--name",
                 f"{cfg.PRODUCT_NAME} macOS upgrade evidence","--dir",scratch],timeout=180)
        found = list(Path(scratch).rglob("update-result.json"))
        if len(found) != 1 or not any(Path(scratch).rglob("successor.png")):
            raise ValueError("真实升级运行缺少新版回执或原生窗口截图")
        r = api.file_json(found[0])
        if not accepted_upgrade(r, run_id, package_run, build):
            raise ValueError("新版尚未证明日程、偏好、登录和自动重启后的周历一并可用")
        record = {"run":run_id,"commit":commit,"test_commit":run["head_sha"],"from_build":build,"to_build":r["build"],"receipt":r}
        api.write_json(prior,record)
        return record


def github_assets(api, source, spec, files, notes, job):
    tag, commit = spec["tag"],spec["commit"]
    ref = api.remote_tags(source,tag)[tag]
    if ref not in (None,commit): raise ValueError("GitHub 版本标签已被其他提交占用")
    if ref is None: api.push_tag(source,spec)
    if api.remote_tags(source,tag)[tag] != commit: raise ValueError("公开源码标签与构建提交不同")
    gh = api.gh_executable()
    def recorded():
        if job.get("github_id") is None:
            return api.github_release(tag)
        item = json.loads(api.gh_api(f"repos/{api.REPO}/releases/{int(job['github_id'])}"))
        if item.get("tag_name") != tag or item.get("id") != job["github_id"]:
            raise ValueError("GitHub 草稿编号与此次 macOS 发行不同")
        return item
    release = recorded()
    if release is None:
        # A newly created draft may not be visible in the release list yet.
        with tempfile.TemporaryDirectory(dir=spec["path"],prefix="macos-draft-") as tmp:
            payload = Path(tmp)/"draft.json"
            api.write_json(payload,dict(tag_name=tag,target_commitish=commit,name=f"{cfg.PRODUCT_NAME} {spec['version']} macOS",
                                         body=notes.read_text(encoding="utf-8"),draft=True,prerelease=False,make_latest="false"))
            release = json.loads(api.gh_api("--method","POST",f"repos/{api.REPO}/releases","--input",payload))
        if release.get("tag_name") != tag or release.get("draft") is not True:
            raise ValueError("GitHub 创建草稿后未返回这次 macOS 发行记录")
    names = {p.name for p,_ in files}
    if (not release or release["prerelease"] or any(a["name"] not in names for a in release["assets"])
            or (release.get("body") or "").replace("\r\n","\n").strip() != notes.read_text(encoding="utf-8").strip()
            or job.get("github_id",release["id"]) != release["id"]):
        raise ValueError("GitHub 已有发行的说明或附件与待发布版本不一致")
    job["github_id"] = release["id"]
    api.write_json(spec["path"]/"release.json",job)
    for asset, expected in files:
        starter = [a for a in release["assets"] if a["name"] == asset.name and a["state"] == "starter" and a["size"] == 0]
        if release["draft"] and len(starter) == 1 and len([a for a in release["assets"] if a["name"] == asset.name]) == 1:
            api.gh_api("--method","DELETE",f"repos/{api.REPO}/releases/assets/{int(starter[0]['id'])}")
            release = recorded()
            if not release or release["id"] != job["github_id"] or not release["draft"]:
                raise ValueError("GitHub 草稿发生变化")
        if not api.verify_asset(release,asset,expected):
            if not release["draft"]: raise ValueError("GitHub 已公开发行缺少本次附件")
            api.run([gh,"release","upload",tag,asset,"--repo",api.REPO],timeout=900)
    release = recorded()
    if set(a["name"] for a in release["assets"]) != names or not all(api.verify_asset(release,p,e) for p,e in files):
        raise ValueError("GitHub 发行附件与待发布的 macOS 安装包及差量不一致")
    return release


def publish(api, source, version, build, commit, path, reports, notes, upgrade_run, job):
    if notes is None or not notes.is_file() or not notes.read_text(encoding="utf-8-sig").strip():
        raise ValueError("需要 macOS 发行说明")
    record = path/"release.json"
    gh = api.gh_executable()
    api.github_preflight()
    key = api.run([api.cloud_python(),api.TOOLS/"macos_sign.py","public"]).strip()
    updater_settings(reports,key)
    upgrade_evidence(api,source,upgrade_run,job["validation_run"],commit,build,path)
    # Check production is ready to register a Mac before making binaries public.
    api.run(["ssh","-o","BatchMode=yes","-o","StrictHostKeyChecking=yes","wuhan",
             """docker exec weekglass-api-1 python -c "from weekglass_server.protocol import SPEC; assert 'macos' in SPEC['components']['schemas']['DeviceInput']['properties']['platform']['enum']" """],timeout=30)
    tag = "v"+version
    public = api.public_releases()
    previous = macos_delta.previous(public,version)
    for rel in public:
        if rel["draft"] or rel["prerelease"] or rel["tag_name"] == tag: continue
        v = rel["tag_name"].removeprefix("v")
        if any(a["name"] == mc.artifact_name(x,v) for x in mc.ARCHES for a in rel["assets"]):
            if api.version_tuple(v) >= api.version_tuple(version):
                raise ValueError("GitHub 已有不低于候选版的 macOS 正式版本")
    spec = {"version":version,"build":build,"tag":tag,"commit":commit,"path":path}
    frozen_notes = path/"notes.md"
    content = notes.read_text(encoding="utf-8-sig").strip()
    if frozen_notes.exists() and frozen_notes.read_text(encoding="utf-8") != content:
        raise ValueError("该次发行的记录中已有不同的发行说明")
    frozen_notes.write_text(content,encoding="utf-8")
    if not job.get("mode"):
        if api.remote_tags(source,tag)[tag] or cnb.release_for(tag) or cnb.tag_exists(tag):
            raise ValueError("新发行的公开标签已被占用")
        job["mode"]="publish"
        api.write_json(record,job)
    files, feeds, delta_records = [], {}, {}
    for arch in mc.ARCHES:
        asset = path/"package"/mc.artifact_name(arch,version)
        expected = reports[arch]["asset"]
        cnb_url = site.target(version,arch)
        feed = path/(arch+"-appcast.xml")
        row=macos_delta.verify(asset.parent,reports[arch])
        patch=macos_delta.applicable(row,previous,arch)
        flags=[]
        if patch:
            binary=asset.parent/patch["name"]
            flags=["--delta",binary,"--from-build",str(row["source"]["build"])]
            files.append((binary,patch))
        if row:delta_records[arch]=row
        api.run([api.cloud_python(),api.TOOLS/"macos_sign.py","sign-feed","--archive",asset,"--url",
                 cnb_url,"--version",version,"--build",str(build),"--pinned-key",key,"--output",feed,*flags],timeout=120)
        files.append((asset,expected))
        feeds[arch] = feed.read_bytes()
    for asset,expected in files:
        cnb.prepare(version,asset,expected,frozen_notes)
    release = github_assets(api,source,spec,files,frozen_notes,job)
    # All disk images and applicable deltas exist in both drafts before promotion.
    if release["draft"]:
        api.run([gh,"release","edit",tag,"--repo",api.REPO,"--draft=false","--latest=false"],timeout=65)
    links = [api.verify_download(tag,a,e) for a,e in files]
    mirror = [cnb.promote(version,a,e)["url"] for a,e in files]
    routes = site.switch(version,build,feeds)
    job.update(stage="published",github=links,cnb=mirror,website=routes,upgrade_run=upgrade_run,delta=delta_records)
    api.write_json(record,job)
    api.announce("macOS 已正式上线："+routes["url"])
