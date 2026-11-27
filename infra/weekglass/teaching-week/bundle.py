"""Package only changed API source files and their expected live originals."""
import io
from pathlib import Path
import re
import subprocess
import sys
import tarfile

BASE = "4142079"  # server source for schedule-20261118-macos1
ROOT = Path(__file__).resolve().parent


def pack(repo, revision, destination):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(repo), *args])

    commit = git("rev-parse", "--verify", revision + "^{commit}").decode().strip()
    changed = git("diff", "--no-renames", "--name-status", BASE, commit, "--",
                  "server/contracts", "server/runtime/weekglass_server").decode().splitlines()
    files = []
    for line in changed:
        how, file = line.split("\t")
        if how not in ("A", "M") or not re.fullmatch(
                r"server/(contracts/sync-v1\.openapi\.json|runtime/weekglass_server/[a-zA-Z0-9_]+\.py)", file):
            raise ValueError("Unexpected deployment input: " + line)
        files.append((how, file))
    if not files:
        raise ValueError("Empty API update")
    with tarfile.open(destination, "w:gz") as tar:
        def write(name, data):
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            entry.mode = 0o644
            tar.addfile(entry, io.BytesIO(data))
        write("release.sh", (ROOT / "release.sh").read_bytes().replace(b"\r\n", b"\n"))
        write("source-commit", (commit + "\n").encode())
        write("paths", "".join(f"{how} {file[7:]}\n" for how, file in files).encode())
        for how, file in files:
            if how == "M":
                write("before/" + file[7:], git("show", BASE + ":" + file))
            write("after/" + file[7:], git("show", commit + ":" + file))
    return commit


if __name__ == "__main__":
    print(pack(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])))
