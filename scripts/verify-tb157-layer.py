"""Reproduce the public TB-157 layer from committed Git blobs, entirely in memory."""

import gzip
import hashlib
import io
import os
from pathlib import Path
import subprocess
import tarfile


SERVICE = "4141b1fee705cf243d9a2aaa80cd0bfc43b182fb"
TREE = "879592f8c399c3cfd2557c1b40cabcdf438a70ba"
# PR 61 head 9cf97bb4758901ddb04deb542c765b7cc06d15a0, 2026-12-28 18:16:17 UTC.
# The reviewed archive uses the head timestamp even though the pin is the merge.
MTIME = 1798481777
TAR_SHA256 = "e6e15193413eb4edfa4c888d6f168fdf897d039eefbbaa2ad1aec9212a7a32f7"
LAYER_SHA256 = "5c1a7b10f226070a09248c63c78d1afb491598a5b81e52128b12e608c5165ce9"
FILES = (
    "404.html",
    "accordion-links-20261228.js",
    "index.html",
    "pages-20261228-v3.css",
    "privacy.html",
    "qrcodegen-20261228.js",
    "server/index.js",
    "server/status-monitor.js",
    "styles-20261228-v3.css",
    "support.html",
    "train-20261228-v4.js",
    "train-v1.html",
)


def git(repo, *args):
    return subprocess.check_output(
        ["git", "--no-replace-objects", "-C", str(repo), *args],
        env={"PATH": os.environ["PATH"], "GIT_NO_LAZY_FETCH": "1",
             "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"},
    )


def committed_files(root):
    service = root / "03-Website"
    pin = git(root, "ls-tree", "HEAD", "--", "03-Website")
    if pin != f"160000 commit {SERVICE}\t03-Website\n".encode():
        raise SystemExit("TB-157 requires the reviewed 03-Website gitlink")
    if service.is_symlink() or not service.is_dir():
        raise SystemExit("Missing local 03-Website submodule directory")
    if git(service, "rev-parse", "HEAD", "HEAD^{tree}") != f"{SERVICE}\n{TREE}\n".encode():
        raise SystemExit("TB-157 service checkout or tree mismatch")
    return {name: git(service, "cat-file", "blob", f"{TREE}:{name}") for name in FILES}


def make_layer(files):
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name in FILES:
            data = files[name]
            member = tarfile.TarInfo("app/" + name)
            member.mtime = MTIME
            member.mode = 0o600 if name.startswith("server/") else 0o644
            member.size = len(data)
            tar.addfile(member, io.BytesIO(data))
    raw = output.getvalue()
    if hashlib.sha256(raw).hexdigest() != TAR_SHA256:
        raise SystemExit("TB-157 uncompressed layer mismatch")

    # GzipFile writes a portable OS byte and no original filename.
    compressed = io.BytesIO()
    with gzip.GzipFile(fileobj=compressed, mode="wb", compresslevel=6, mtime=0) as stream:
        stream.write(raw)
    layer = compressed.getvalue()
    if len(layer) != 46094 or hashlib.sha256(layer).hexdigest() != LAYER_SHA256:
        raise SystemExit("TB-157 compressed layer mismatch")
    return layer


if __name__ == "__main__":
    blobs = committed_files(Path(__file__).resolve().parents[1])
    verified = make_layer(blobs)
    print(f"TB-157 verified service {SERVICE} tree {TREE}")
    print(f"TB-157 verified {len(blobs)} files, {len(verified)} bytes, sha256:{LAYER_SHA256}")
