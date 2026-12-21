"""Small, non-secret cloud recovery experiment for RFID Phase 1."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import zipfile

BASE = "688e5d31c40c8b42efd2d1d883c6cb20c20638c5"
TRACKED = Path("tools/cloud_poc_phase1.py")
NOTE = Path("cloud-poc-state-note.txt")
MARKER = "\n# Phase 1 recovery state marker\n"
NOTE_BYTES = b"Non-secret Phase 1 recovery fixture.\n"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(*args, data=None):
    return subprocess.run(
        ["git", *args], input=data, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, check=True
    ).stdout


def test():
    start = time.monotonic()
    result = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=480
    )
    output = result.stdout.decode("utf-8", errors="replace")
    count = re.search(r"Ran (\d+) tests? in ([\d.]+)s", output)
    summary = re.search(r"^(?:OK|FAILED)(?: \(([^)]*)\))?\s*$", output, re.M)
    details = summary.group(1) if summary and summary.group(1) else ""
    numbers = {k: int(v) for k, v in re.findall(r"(failures|errors|skipped|expected failures|unexpected successes)=(\d+)", details)}
    report = {
        "exit_code": result.returncode,
        "tests": int(count.group(1)) if count else None,
        "seconds": round(time.monotonic() - start, 3),
        "details": numbers,
    }
    print("POC_TEST_RESULT=" + json.dumps(report, sort_keys=True), flush=True)
    if result.returncode or not count or not summary or int(count.group(1)) == 0:
        raise SystemExit("Tests failed or did not run; inspect the test command in an isolated environment.")
    return report


def verify_checkout():
    head = git("rev-parse", "HEAD").decode().strip()
    expected = os.environ["GITHUB_SHA"]
    if head != expected:
        raise SystemExit("Checkout does not match workflow commit.")
    git("merge-base", "--is-ancestor", BASE, head)
    return head


def build():
    head = verify_checkout()
    results = test()
    if NOTE.exists():
        raise SystemExit("Fixture path already exists.")
    with TRACKED.open("ab") as f:
        f.write(MARKER.encode())
    with NOTE.open("xb") as f:
        f.write(NOTE_BYTES)
    patch = git("diff", "--binary", "--", str(TRACKED))
    if not patch:
        raise SystemExit("Tracked fixture diff is empty.")
    report = {
        "base_commit": BASE, "workflow_commit": head,
        "python": sys.version.split()[0], "test": results,
        "dependency": "Python standard library for database tests",
        "restore_fixture": {
            "tracked_path": str(TRACKED), "tracked_sha256": digest(TRACKED.read_bytes()),
            "note_path": str(NOTE), "note_sha256": digest(NOTE.read_bytes()),
            "patch_sha256": digest(patch),
        },
    }
    bundle = Path(os.environ["RUNNER_TEMP"]) / "rfid-phase1.zip"
    with zipfile.ZipFile(bundle, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("report.json", json.dumps(report, indent=2, sort_keys=True) + "\n")
        z.writestr("state.patch", patch)
        z.writestr("state-note.txt", NOTE_BYTES)
    raw = bundle.read_bytes()
    encoded = base64.b64encode(raw).decode()
    sha = digest(raw)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
        f.write("bundle=" + encoded + "\nsha256=" + sha + "\n")
    print("POC_BUNDLE_META=" + json.dumps({"sha256": sha, "bytes": len(raw)}, sort_keys=True))
    print("POC_BUNDLE_B64=" + encoded, flush=True)


def restore():
    head = verify_checkout()
    raw = base64.b64decode(os.environ["BUNDLE_B64"], validate=True)
    if digest(raw) != os.environ["BUNDLE_SHA256"]:
        raise SystemExit("Bundle hash mismatch.")
    import io
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if sorted(z.namelist()) != ["report.json", "state-note.txt", "state.patch"]:
            raise SystemExit("Unexpected bundle members.")
        report = json.loads(z.read("report.json"))
        patch = z.read("state.patch")
        note = z.read("state-note.txt")
    if report["workflow_commit"] != head or report["base_commit"] != BASE:
        raise SystemExit("Commit mismatch.")
    fixture = report["restore_fixture"]
    if digest(patch) != fixture["patch_sha256"] or digest(note) != fixture["note_sha256"]:
        raise SystemExit("Fixture hash mismatch.")
    git("apply", "--check", "-", data=patch)
    git("apply", "-", data=patch)
    with NOTE.open("xb") as f:
        f.write(note)
    if digest(TRACKED.read_bytes()) != fixture["tracked_sha256"]:
        raise SystemExit("Tracked state mismatch.")
    results = test()
    print("POC_RESTORE_RESULT=" + json.dumps({
        "commit": head, "sha256": digest(raw), "bytes": len(raw),
        "tracked_and_untracked_verified": True, "test": results
    }, sort_keys=True), flush=True)


if __name__ == "__main__":
    {"build": build, "restore": restore}[sys.argv[1]]()
