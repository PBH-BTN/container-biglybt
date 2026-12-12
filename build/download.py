"""Fetch official stable BiglyBT. Verify before extracting or executing."""
import hashlib
import json
import re
import subprocess
from pathlib import Path


def fetch(url, path, sha=None):
    subprocess.run(["curl", "--proto", "=https", "--proto-redir", "=https",
                    "-fsSL", "--retry", "5", "--retry-all-errors",
                    "--connect-timeout", "20", "--max-time", "300",
                    "-o", path, url], check=True)
    data = Path(path).read_bytes()
    if sha and hashlib.sha256(data).hexdigest() != sha:
        raise ValueError(f"SHA256 mismatch for {url}")
    return data


release = json.loads(fetch(
    "https://api.github.com/repos/BiglySoftware/BiglyBT/releases/latest", "bigly.json"))
asset = next(a for a in release["assets"] if a["name"] == "GitHub_BiglyBT_unix.tar.gz")
sha = re.fullmatch(r"sha256:([0-9a-f]{64})", asset["digest"])[1]
fetch(asset["browser_download_url"], "bigly.tgz", sha)
subprocess.run(["tar", "--no-same-owner", "-xzf", "bigly.tgz", "-C", "/opt"], check=True)
Path("/opt/biglybt/.image-version").write_text(release["tag_name"] + "\n")
if not Path("/opt/biglybt/biglybt").is_file():
    raise ValueError("Unexpected BiglyBT layout")
print("BiglyBT", release["tag_name"])
