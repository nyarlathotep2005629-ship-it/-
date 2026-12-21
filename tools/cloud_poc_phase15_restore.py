"""Restore the synthetic Phase 1 fixture extracted from the Drive ZIP.

The archive was read and validated outside the public repository. Only the
public-safe patch and note are included here; the private ZIP is never logged.
"""
import json
from pathlib import Path
import time

from cloud_poc_phase1 import BASE, TRACKED, NOTE, digest, git, test, verify_checkout

PATCH = "diff --git a/tools/cloud_poc_phase1.py b/tools/cloud_poc_phase1.py\nindex 06e28cf..bcfa0eb 100644\n--- a/tools/cloud_poc_phase1.py\n+++ b/tools/cloud_poc_phase1.py\n@@ -128,3 +128,5 @@ def restore():\n \n if __name__ == \"__main__\":\n     {\"build\": build, \"restore\": restore}[sys.argv[1]]()\n+\n+# Phase 1 recovery state marker\n".encode("utf-8")
NOTE_BYTES = "Non-secret Phase 1 recovery fixture.\n".encode("utf-8")
PATCH_SHA256 = "175705f3a26e97bcb05590e47fc6854d2e1718ba0cca3e3aacd3101b43eca7aa"
NOTE_SHA256 = "62cbb379b4c72352b0a4178627de155b3ed1d170f055d670b48d9cee182a4153"
TRACKED_SHA256 = "eea314d61c84386b5170623d589009974e7390adf552f3f5d37e82e22c77ad8f"


def main():
    start = time.monotonic()
    head = verify_checkout()
    if NOTE.exists() or digest(PATCH) != PATCH_SHA256 or digest(NOTE_BYTES) != NOTE_SHA256:
        raise SystemExit("Fixture precondition failed.")
    git("apply", "--check", "-", data=PATCH)
    git("apply", "-", data=PATCH)
    with NOTE.open("xb") as output:
        output.write(NOTE_BYTES)
    if digest(TRACKED.read_bytes()) != TRACKED_SHA256 or digest(NOTE.read_bytes()) != NOTE_SHA256:
        raise SystemExit("Restored file hash mismatch.")
    result = test()
    if result["tests"] != 19 or result["details"]:
        raise SystemExit("Expected 19 passing tests without skips.")
    print("POC_PHASE15_RESULT=" + json.dumps({
        "commit": head, "base": BASE, "patch_sha256": PATCH_SHA256,
        "note_sha256": NOTE_SHA256, "tracked_sha256": TRACKED_SHA256,
        "tests": result, "seconds": round(time.monotonic() - start, 3)
    }, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
