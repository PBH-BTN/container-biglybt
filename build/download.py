"""Fetch official stable BiglyBT. Verify before extracting or executing."""
import hashlib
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


# Pin both downloads to the same stable release without consuming GitHub API quota.
base = "https://github.com/BiglySoftware/BiglyBT/releases"
redirect = subprocess.check_output(
    ["curl", "-fsS", "--retry", "5", "--retry-all-errors", "--max-time", "60",
     "-o", "/dev/null", "-w", "%{redirect_url}", f"{base}/latest"], text=True)
tag = re.fullmatch(re.escape(base) + r"/tag/(v[0-9.]+)", redirect)[1]
url = f"{base}/download/{tag}"
sums = fetch(f"{url}/GitHub_sha256sum.txt", "sums").decode().splitlines()
asset = "GitHub_BiglyBT_unix.tar.gz"
sha, = (line.split()[0] for line in sums if line.split() and line.split()[-1].lstrip("*") == asset)
fetch(f"{url}/{asset}", "bigly.tgz", sha)
subprocess.run(["tar", "--no-same-owner", "-xzf", "bigly.tgz", "-C", "/opt"], check=True)
Path("/opt/biglybt/.image-version").write_text(tag + "\n")
if not Path("/opt/biglybt/biglybt").is_file():
    raise ValueError("Unexpected BiglyBT layout")
print("BiglyBT", tag)
