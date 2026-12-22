#!/usr/bin/env python3
"""Seed qbtwebui listener and initial password on first boot in headless mode."""
import base64
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile

HASH_KEY = b"Plugin.qbtwebui.password.hash"


def bdecode(data: bytes, idx: int = 0):
    token = data[idx:idx + 1]
    if token == b"i":
        end = data.index(b"e", idx)
        return int(data[idx + 1:end]), end + 1
    if token == b"l":
        idx += 1
        items = []
        while data[idx:idx + 1] != b"e":
            item, idx = bdecode(data, idx)
            items.append(item)
        return items, idx + 1
    if token == b"d":
        idx += 1
        mapping = {}
        while data[idx:idx + 1] != b"e":
            key, idx = bdecode(data, idx)
            val, idx = bdecode(data, idx)
            mapping[key] = val
        return mapping, idx + 1
    colon = data.index(b":", idx)
    length = int(data[idx:colon])
    start = colon + 1
    return data[start:start + length], start + length


def bencode(obj) -> bytes:
    if isinstance(obj, bool):
        obj = int(obj)
    if isinstance(obj, int):
        return f"i{obj}e".encode("ascii")
    if isinstance(obj, bytes):
        return f"{len(obj)}:".encode("ascii") + obj
    if isinstance(obj, str):
        raw = obj.encode("utf-8")
        return f"{len(raw)}:".encode("ascii") + raw
    if isinstance(obj, list):
        return b"l" + b"".join(bencode(x) for x in obj) + b"e"
    if isinstance(obj, dict):
        items = sorted(
            (k.encode("utf-8") if isinstance(k, str) else k, v)
            for k, v in obj.items()
        )
        return b"d" + b"".join(bencode(k) + bencode(v) for k, v in items) + b"e"
    raise TypeError(f"Unsupported bencode type: {type(obj).__name__}")


def atomic_write(path: Path, data: bytes, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.chmod(tmp_name, mode)
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def load_bigly_config(path: Path) -> dict:
    if not path.is_file() or path.stat().st_size == 0:
        return {}
    decoded, _ = bdecode(path.read_bytes())
    if not isinstance(decoded, dict):
        raise ValueError(f"Unexpected biglybt.config root type: {type(decoded).__name__}")
    return decoded


def read_password() -> str:
    pw = os.environ.get("WEBUI_PASSWORD") or os.environ.get("PASSWORD") or ""
    if not pw:
        pw_file = os.environ.get("WEBUI_PASSWORD_FILE", "")
        if pw_file and Path(pw_file).is_file():
            pw = Path(pw_file).read_text(encoding="utf-8").rstrip("\r\n")
    return pw


def encode_password(password: str) -> bytes:
    salt = base64.urlsafe_b64encode(secrets.token_bytes(16)).rstrip(b"=").decode("ascii")
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 210000, dklen=32
    ).hex()
    return f"{salt}:{digest}".encode("ascii")


def main() -> int:
    config_dir = Path(os.environ.get("BIGLYBT_CONFIG_DIR", "/config/.biglybt"))
    cfg_path = config_dir / "biglybt.config"

    if "--check-seeded" in sys.argv[1:]:
        try:
            cfg = load_bigly_config(cfg_path)
            return 0 if cfg.get(HASH_KEY) else 1
        except Exception:
            return 1

    state_path = config_dir / "plugins" / "qbtwebui" / "state" / "settings.json"
    if not state_path.exists():
        port = int(os.environ.get("WEBUI_PORT") or "18080")
        if not 1 <= port <= 65535:
            raise ValueError(f"Invalid WEBUI_PORT: {port}")
        payload = {
            "web_ui_address": os.environ.get("WEBUI_ADDRESS") or "0.0.0.0",
            "web_ui_port": port,
            "web_ui_username": os.environ.get("WEBUI_USER") or "admin",
        }
        atomic_write(state_path, (json.dumps(payload, indent=2) + "\n").encode("utf-8"), mode=0o600)

    cfg = load_bigly_config(cfg_path)
    if not cfg.get(HASH_KEY):
        password = read_password()
        if password:
            if len(password) < 6:
                raise ValueError("WebUI password must be at least 6 characters")
            cfg[HASH_KEY] = encode_password(password)
            atomic_write(cfg_path, bencode(cfg), mode=0o600)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
