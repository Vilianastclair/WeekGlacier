"""Collect the public iPhone device build and publish it for personal signing."""
from contextlib import ExitStack
import json
from pathlib import Path
import re
import tempfile

import cnb


WORKFLOW = ".github/workflows/ios-device.yml"
BRANCH = "ci/ios-device"
ARTIFACT = "WeekGlass iOS device package"
GUIDE = "https://cloud.viliana.cn/download/ios"


def filename(version):
    return f"WeekGlass-iOS-{version}-arm64-unsigned.ipa"


def verify_run(api, run_id, commit):
    run = json.loads(api.gh_api(f"repos/{api.REPO}/actions/runs/{run_id}"))
    if (run.get("id") != run_id or run.get("repository", {}).get("full_name") != api.REPO
            or run["repository"].get("private") is not False
            or run.get("path") != WORKFLOW or run.get("event") != "push"
            or run.get("head_branch") != BRANCH or run.get("head_sha") != commit
            or run.get("status") != "completed" or run.get("conclusion") != "success"):
        raise ValueError("所选运行须为当前源码提交在 ci/ios-device 上成功完成的 iPhone 设备包构建。")
    jobs = json.loads(api.gh_api(f"repos/{api.REPO}/actions/runs/{run_id}/attempts/{run['run_attempt']}/jobs"))
    if [j["conclusion"] for j in jobs["jobs"] if j["name"] == "package"] != ["success"]:
        raise ValueError("指定运行没有成功执行 iPhone 设备包构建任务。")


def receive(api, spec, run_id, job):
    directory = spec["path"] / "package"
    api.require_direct_child(directory, spec["path"])
    directory.mkdir(exist_ok=True)
    ipa = directory / filename(spec["version"])
    receipt = ipa.with_suffix(".json")
    cached = bool(job.get("asset"))
    # Before the receipt is journaled an interrupted transfer is replaceable.
    with tempfile.TemporaryDirectory(dir=directory, prefix="receive-") as tmp:
        candidate = ipa if cached else Path(tmp) / ipa.name
        if not cached:
            api.run([api.gh_executable(), "run", "download", str(run_id), "--repo", api.REPO,
                     "--name", ARTIFACT, "--dir", tmp], timeout=480)
        report = api.file_json(candidate.with_suffix(".json"))
        if (not isinstance(report, dict) or report.get("commit") != spec["commit"]
                or report.get("version") != spec["version"] or type(report.get("build")) is not int
                or report["build"] != spec["build"] or report.get("arch") != "arm64"
                or report.get("platform") != "iphoneos" or report.get("signing") != "unsigned"
                or report.get("device_release_verified") is not True):
            raise ValueError("验收记录中的源码、版本、真机架构或个人签名包状态不符。")
        declared = report.get("asset")
        if not isinstance(declared, dict) or declared.get("name") != ipa.name:
            raise ValueError("验收记录中的 IPA 文件名不符。")
        expected = api.integrity(candidate)
        if (type(declared.get("bytes")) is not int or declared["bytes"] != expected["bytes"]
                or expected["bytes"] <= 16 or declared.get("digest") != expected["digest"]
                or (cached and job["asset"] != expected)):
            raise ValueError("收到的 IPA 与设备构建或本地发行记录中的大小、摘要不一致。")
        if not cached:
            candidate.replace(ipa)
            candidate.with_suffix(".json").replace(receipt)
            api.save(spec["path"], job, stage="prepared", asset=expected, receipt="package/" + receipt.name)
    return ipa


def check_versions(api, source, spec, resume):
    tag, version, build = spec["tag"], spec["version"], spec["build"]
    ref = api.remote_tags(source, tag)[tag]
    if (ref and (not resume or ref != spec["commit"])) or (not resume and api.github_release(tag)):
        raise ValueError(f"GitHub 标签 {tag} 已被其他发行占用。")
    versions = [entry["tag_name"][1:] for entry in api.public_releases()
                if not entry["draft"] and entry["tag_name"] != tag and re.fullmatch(api.TAG_PATTERN, entry["tag_name"])
                and any(a["name"] == filename(entry["tag_name"][1:]) and a["state"] == "uploaded"
                        for a in entry["assets"])]
    if versions:
        old = max(versions, key=api.version_tuple)
        if api.version_tuple(version) <= api.version_tuple(old):
            raise ValueError(f"候选版本须高于已发布的 iOS 版本 {old}。")
        manifest = api.gh_api(f"repos/{api.REPO}/contents/apps/client/pubspec.yaml?ref=v{old}",
                              "-H", "Accept: application/vnd.github.raw+json")
        old_version, old_build = api.client_version(manifest)
        if old_version != old or build <= old_build:
            raise ValueError(f"候选构建号须高于标签 v{old} 对应的 iOS 构建 {old_build}。")


def preflight(api, source, spec, job):
    resume = job.get("mode") == "publish"
    api.github_preflight()
    check_versions(api, source, spec, resume)
    api.push_tag(source, spec, dry_run=True)
    mirror = cnb.preflight(spec["version"], filename(spec["version"]), resume=resume, expected=job.get("asset"))
    if mirror["current"]:
        previous = cnb.ATTACHMENT.fullmatch(cnb.checked_url(mirror["current"]["url"], {"cnb.cool"}).path)[1]
        if (api.version_tuple(previous) > api.version_tuple(spec["version"])
                or (previous == spec["version"] and not resume)):
            raise ValueError(f"官网已经提供 iOS {previous}，本次操作会覆盖现用入口。")


def publish(api, source, spec, job, ipa, input_notes):
    import ios_site

    if not input_notes or not input_notes.is_file() or not (content := input_notes.read_text(encoding="utf-8-sig").strip()):
        raise ValueError("请用 --notes 指定本次 iOS 发行说明。")
    text = f"iOS 预览版，需自行签名。安装前请阅读[个人签名安装说明]({GUIDE})。\n\n{content}"
    path, version = spec["path"], spec["version"]
    notes = path / "notes.md"
    if job.get("mode") and (not notes.is_file() or notes.read_text(encoding="utf-8") != text):
        raise ValueError("请使用首次发布时的发行说明继续。")
    preflight(api, source, spec, job)
    if not job.get("mode"):
        notes.write_text(text, encoding="utf-8", newline="\n")
        api.save(path, job, mode="publish")
    mirror = cnb.prepare(version, ipa, job["asset"], notes)
    if job.get("cnb_id", mirror["id"]) != mirror["id"]:
        raise ValueError("已记录的 CNB 发行身份发生变化。")
    api.save(path, job, cnb_id=mirror["id"])
    api.prepare_github(source, spec, job, ipa, notes)
    api.save(path, job, stage="drafts_verified")
    api.promote_github(spec, job, ipa, notes)
    mirror = cnb.promote(version, ipa, job["asset"], draft_id=job["cnb_id"])
    api.write_json(path / "cnb-publication.json", mirror)
    api.save(path, job, stage="cnb_public", cnb_url=mirror["url"])
    site = ios_site.switch(version, spec["build"])
    if (site.get("url") != GUIDE or site.get("download") != cnb.CLOUD + "/download/ios-ipa"
            or site.get("target") != mirror["url"] or site.get("version") != version or site.get("build") != spec["build"]):
        raise ValueError("官网下载验收返回的版本或地址与已公开 IPA 不符。")
    api.write_json(path / "website-publication.json", site)
    api.save(path, job, stage="complete", website=site)
    api.announce(f"iOS 预览版已发布，个人签名安装说明：{GUIDE}\n发布记录：{path / 'release.json'}")


def execute(api, source, action, run_id, notes):
    if action == "publish-download":
        raise ValueError("iOS 请使用 publish 一并发布个人签名包和安装说明。")
    if not run_id or run_id < 1:
        raise ValueError("请用 --validation-run 指定 iPhone 设备包的成功运行编号。")
    with ExitStack() as locks:
        if action != "plan":
            locks.enter_context(api.release_lock("ios-package.lock"))
        if action == "publish":
            locks.enter_context(api.release_lock())
        version, build, commit = api.source_identity(source)
        path = api.JOBS / f"ios-{version}+{build}"
        api.require_direct_child(api.JOBS, api.ROOT)
        api.require_direct_child(path, api.JOBS)
        identity = {"platform": "ios", "version": version, "build": build, "commit": commit,
                    "validation_run": run_id, "tag": "v" + version}
        spec = {**identity, "path": path, "title": cnb.ios_title(version), "prerelease": True}
        record = path / "release.json"
        job = api.file_json(record) if record.exists() else dict(identity)
        if any(job.get(k) != v for k, v in identity.items()):
            raise ValueError("同一版号的现有记录来自其他提交或运行，请用原始构建恢复。")
        verify_run(api, run_id, commit)
        if action == "plan":
            preflight(api, source, spec, job)
            api.announce(f"iOS {version}+{build} 构建、源码及下载发布条件已核对。")
            return
        path.mkdir(parents=True, exist_ok=True)
        ipa = receive(api, spec, run_id, job)
        if action == "publish":
            publish(api, source, spec, job, ipa, notes)
        else:
            api.announce(f"已核验未签名的 iPhone 设备包：{ipa}")
