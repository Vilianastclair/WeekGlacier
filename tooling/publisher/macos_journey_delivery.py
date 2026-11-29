"""Sign and deliver the pinned private successor to one reviewed release journey."""
import argparse
import json
from pathlib import Path
import tempfile

import macos_candidate
import macos_native_sign
import macos_preview
import macos_sign
import publisher_config as cfg
import release


def journey_matches(run, commit, build):
    repo = macos_candidate.VALIDATION_REPO
    return (run["repository"]["full_name"] == repo and run["repository"]["private"] is True
            and run["head_repository"]["full_name"] == repo and run["event"] == "push"
            and run["path"] == ".github/workflows/macos-release-journey.yml"
            and run["head_branch"] == f"validation/macos-release-ui-{build}"
            and run["head_sha"] == commit and run["run_attempt"] == 1 and run["status"] == "in_progress")


def deliver(source, fixture, journey):
    version, build, commit = release.source_identity(source)
    v, n, test_commit = release.source_identity(fixture)
    if (v, n) != (version, build):
        raise ValueError("私有验收工作区与待发布版本不同。")
    release.git(source, "merge-base", "--is-ancestor", commit, test_commit)
    release.git(source, "diff", "--exit-code", "--quiet", commit, test_commit, "--",
                "apps", "packages", "tooling/macos-account", "tooling/macos-update.json", "tooling/scripts")
    package = int(release.git(fixture, "show", f"{test_commit}:tooling/macos-release-ui/package-run"))
    if package < 1 or journey < 1:
        raise ValueError("构建或验收编号无效。")
    row = release.file_json(release.JOBS / f"macos-{version}+{build}" / "release.json")
    if (row.get("commit"), row.get("validation_run"), row.get("stage")) != (commit, package, "prepared"):
        raise ValueError("尚未从该次双架构原生运行收取正式候选。")
    repo = macos_candidate.VALIDATION_REPO
    gh = release.gh_executable()
    def get_run(number):
        return json.loads(release.gh_api(f"repos/{repo}/actions/runs/{number}"))
    origin = get_run(package)
    if not macos_native_sign.eligible(origin, commit) or origin["conclusion"] != "success":
        raise ValueError("私有后继未来自批准的原生构建。")
    if not journey_matches(get_run(journey), test_commit, build):
        raise ValueError("验收运行、分支或源码与本次投递不同。")
    cfg = json.loads(release.git(source, "show", f"{commit}:tooling/macos-account/private-successor.json"))
    dst, number = release.client_version("version: " + cfg["successor"])
    if cfg["source"] != f"{version}+{build}" or number <= build or release.version_tuple(dst) <= release.version_tuple(version):
        raise ValueError("该候选未指定后继版本。")
    settings = json.loads(release.git(source, "show", f"{commit}:tooling/macos-update.json"))
    with tempfile.TemporaryDirectory(dir=release.JOBS, prefix="macos-private-journey-") as slot:
        root = Path(slot)
        def artifact(run, name, target):
            release.run([gh,"run","download",str(run),"--repo",repo,"--name",name,"--dir",target],timeout=180)
        artifact(journey, f"{cfg.PRODUCT_NAME} private preview request", root/"request")
        request = root/"request"/"request.json"
        info = macos_preview.parse_request(request)
        if info["run"] != str(journey):
            raise ValueError("私有投递请求不是由指定运行发出。")
        artifact(package, f"{cfg.PRODUCT_NAME} private successor arm64", root/"successor")
        image = root/"successor"/f"{cfg.PRODUCT_NAME}-private-arm64-{dst}.dmg"
        if not image.is_file() or image.is_symlink():
            raise ValueError("指定构建缺少其普通签名的 Apple Silicon 后继镜像。")
        if not journey_matches(get_run(journey), test_commit, build):
            raise ValueError("私有验收运行已结束。")
        feed = root/"appcast.xml"
        macos_sign.write_journey_feed(feed, info["proof"], image, dst, number, settings["public_ed_key"])
        macos_preview.staged_activate(info, request, feed, image, number)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--fixture", required=True, type=Path)
    parser.add_argument("--journey", required=True, type=int)
    args = parser.parse_args()
    deliver(args.source, args.fixture, args.journey)
