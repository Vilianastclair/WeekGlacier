"""Import the AOT disk images from a successful native macOS acceptance run."""

from hashlib import file_digest
import json
from pathlib import Path
import re
import tempfile
import macos_delta
import publisher_config as cfg


VALIDATION_REPO = cfg.MACOS_VALIDATION_REPO
VALIDATION_BRANCH = "ci/macos-validation"
ARCHES = ("arm64", "x64")


class CandidateError(RuntimeError):
    pass


def artifact_name(arch, version):
    return cfg.macos_dmg_name(arch, version)


def native_identity(report):
    proof = report.get("code_signing")
    if not isinstance(proof, dict) or proof.get("verified") is not True:
        return False
    # Apple code requirements use the leaf certificate's SHA-1 identifier.
    from hashlib import sha1
    der = Path(__file__).with_name("macos_native_leaf.der").read_bytes()
    return (proof.get("leaf_sha1","").upper() == sha1(der).hexdigest().upper()
            and proof.get("vault_id") == cfg.MACOS_ACCOUNT_SERVICE
            and re.fullmatch(r"[0-9a-fA-F]{40}",proof.get("vault_cdhash","")) is not None)


def receipt_for(directory, commit, version, build, arch):
    name = artifact_name(arch, version)
    image = directory / name
    report = json.loads(image.with_suffix(".json").read_text(encoding="utf-8"))
    if (not isinstance(report, dict) or report.get("commit") != commit
            or report.get("version") != version or type(report.get("build")) is not int
            or report["build"] != build or report.get("arch") != arch
            or report.get("native_launch") is not True
            or (report.get("adhoc_verified") is not True and not native_identity(report))
            or report.get("course_adapter") is not True or not report.get("gatekeeper")):
        raise CandidateError(f"{arch} 候选缺少对应版本的原生运行、签名和课表解析验收。")
    expected = report.get("asset")
    if (not isinstance(expected, dict) or expected.get("name") != name
            or type(expected.get("bytes")) is not int or expected["bytes"] <= 512
            or not isinstance(expected.get("digest"), str)
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", expected["digest"])):
        raise CandidateError(f"{arch} 安装包的验收记录格式有误。")
    with image.open("rb") as stream:
        if image.stat().st_size != expected["bytes"]:
            raise CandidateError(f"{arch} 安装包传输后的大小与原始构建不同。")
        stream.seek(-512, 2)
        if stream.read(4) != b"koly":
            raise CandidateError(f"{arch} 候选缺少 Apple 磁盘映像标记。")
        stream.seek(0)
        if f"sha256:{file_digest(stream, 'sha256').hexdigest()}" != expected["digest"]:
            raise CandidateError(f"{arch} 安装包传输后的摘要与原始构建不同。")
    return report


def verify_run(gh, run, run_id, commit):
    result = json.loads(run([gh, "run", "view", str(run_id), "--repo", VALIDATION_REPO,
                             "--json", "headSha,conclusion,event,headBranch,jobs"], timeout=45))
    jobs = {entry["name"]: entry["conclusion"] for entry in result["jobs"]}
    if (result["event"] != "push" or result["headBranch"] != VALIDATION_BRANCH
            or result["headSha"] != commit or result["conclusion"] != "success"
            or jobs != {f"macOS {arch}": "success" for arch in ARCHES}):
        raise CandidateError("此运行未从当前提交通过 Apple Silicon 和 Intel 两项正式验收。")


def prepare(gh, run, run_id, commit, version, build, directory):
    verify_run(gh, run, run_id, commit)
    directory.mkdir(parents=True, exist_ok=True)
    reports = {}
    for arch in ARCHES:
        name = artifact_name(arch, version)
        image = directory / name
        report = image.with_suffix(".json")
        if image.exists() and report.exists():
            reports[arch] = receipt_for(directory, commit, version, build, arch)
            macos_delta.verify(directory,reports[arch])
            continue
        with tempfile.TemporaryDirectory(prefix=f"macos-{arch}-", dir=directory) as temporary:
            staging = Path(temporary)
            run([gh, "run", "download", str(run_id), "--repo", VALIDATION_REPO,
                 "--name", f"{cfg.PRODUCT_NAME} macOS {arch} distribution candidate", "--dir", staging], timeout=300)
            reports[arch] = receipt_for(staging, commit, version, build, arch)
            delta = macos_delta.verify(staging, reports[arch])
            if delta:
                if delta.get("delta"):
                    patch = delta["delta"]["name"]
                    (staging / patch).replace(directory / patch)
                desc = macos_delta.receipt_name(arch,version)
                (staging / desc).replace(directory / desc)
            (staging / image.name).replace(image)
            (staging / report.name).replace(report)
    return reports
