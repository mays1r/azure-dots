"""Download only the pinned, detached-signature-verified additions to CachyOS."""

import base64
import concurrent.futures
import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

VALID_HOSTS = {"archive.archlinux.org", "mirror.cachyos.org"}


def checked(path, digest, size):
    if not path.is_file() or path.stat().st_size != size:
        return False
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == digest


def verify(file, keyring):
    proc = subprocess.run(
        [
            "gpg",
            "--batch",
            "--no-auto-key-retrieve",
            "--homedir",
            str(keyring),
            "--status-fd",
            "1",
            "--verify",
            str(file) + ".sig",
            str(file),
        ],
        check=False,
        capture_output=True,
    )
    if (
        proc.returncode
        or b"VALIDSIG " not in proc.stdout
        or any(
            b" " + status + b" " in proc.stdout
            for status in (b"REVKEYSIG", b"EXPKEYSIG", b"EXPSIG", b"BADSIG")
        )
    ):
        raise RuntimeError(
            f"Signature verification failed for {file.name}: {proc.stderr.decode(errors='replace')}"
        )


def package(line, cache, keyring, offline):
    name, version, digest, url, length, signature = line.split()
    src = urlsplit(url)
    if (
        src.scheme != "https"
        or src.hostname not in VALID_HOSTS
        or src.query
        or src.fragment
    ):
        raise ValueError("Unexpected URL in the package lock")
    filename = Path(src.path).name
    if not filename.startswith(name + "-") or not filename.endswith(".pkg.tar.zst"):
        raise ValueError(f"Invalid package {filename}")
    file = cache / filename
    size = int(length)
    if not checked(file, digest, size):
        if offline:
            raise RuntimeError(f"Missing or changed cached package: {filename}")
        urls = [url]
        if src.hostname == "archive.archlinux.org":
            urls.append(
                f"https://archive.archlinux.org/packages/{name[0]}/{name}/{filename}"
            )
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            dest = Path(tmp) / filename
            for address in urls:
                code = subprocess.run(
                    [
                        "curl",
                        "--proto",
                        "=https",
                        "--proto-redir",
                        "=https",
                        "-fsSL",
                        "--retry",
                        "2",
                        "--max-time",
                        "200",
                        "-o",
                        str(dest),
                        address,
                    ],
                    check=False,
                ).returncode
                if not code and checked(dest, digest, size):
                    os.replace(dest, file)
                    break
            else:
                raise RuntimeError(
                    f"Missing pinned package {name} {version}. Supply the matching file in the cache."
                )
    sig = cache / (filename + ".sig")
    if sig.is_symlink() or file.is_symlink():
        raise ValueError("Use a regular local package cache")
    sig.write_bytes(base64.b64decode(signature, validate=True))
    verify(file, keyring)
    return file


def main(cache, keyring):
    lock = Path(__file__).with_name("packages.lock").read_text().splitlines()
    cache.mkdir(parents=True, exist_ok=True)
    names = {row.split()[0] for row in lock}
    if len(names) != len(lock) or not {"waybar", "niri", "python-pyqt6"}.issubset(
        names
    ):
        raise ValueError("Incomplete package list")
    offline = os.getenv("OFFLINE") == "1"
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        files = list(pool.map(lambda row: package(row, cache, keyring, offline), lock))
    for file in files:
        print(file)
    print(f"Verified {len(files)} package signatures.", file=sys.stderr)


if __name__ == "__main__":
    main(*(Path(arg).resolve() for arg in sys.argv[1:]))
