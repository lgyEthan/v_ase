"""Verify and unpack a platform-specific Cycles add-on selected by the user."""

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import stat
import tempfile
import zipfile

MAX_ARCHIVE_BYTES = 256 * 1024 * 1024
MAX_UNPACKED_BYTES = 512 * 1024 * 1024
_DIGEST = re.compile(r"[a-f0-9]{64}")
_SAFE_COMPONENT = re.compile(r"[A-Za-z0-9_.+-]+")


def executable_name():
    return "cycles.exe" if os.name == "nt" else "cycles"


def platform_id():
    operating_system = {"Darwin": "darwin", "Windows": "win32", "Linux": "linux"}.get(platform.system())
    machine = {"aarch64": "arm64", "arm64": "arm64", "x86_64": "x64", "amd64": "x64"}.get(platform.machine().lower())
    return f"{operating_system}-{machine}"


def installed_executable(root):
    root = Path(root)
    try:
        version = (root / "active").read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return None
    if not _DIGEST.fullmatch(version):
        return None
    executable = root / version / executable_name()
    return executable if executable.is_file() and not executable.is_symlink() else None


def selected_executable(root):
    """Read a standalone executable chosen using the desktop file picker."""
    try:
        value = json.loads((Path(root) / "executable.json").read_text(encoding="utf-8"))
        if not isinstance(value, str):
            return None
        executable = Path(value)
        if executable.is_absolute() and executable.name.lower() == executable_name() and executable.is_file():
            return executable
    except (OSError, ValueError):
        pass
    return None


def install_archive(source, root, expected_digest):
    source = Path(source)
    root = Path(root)
    if not _DIGEST.fullmatch(expected_digest) or source.stat().st_size > MAX_ARCHIVE_BYTES:
        raise ValueError("This Cycles archive exceeds the installation limit or has no trusted checksum.")
    checksum = hashlib.sha256()
    with source.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            checksum.update(block)
    if checksum.hexdigest() != expected_digest:
        raise ValueError("This Cycles ZIP does not match the verified download for this version and platform.")

    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="install-", dir=root) as stage:
        extracted = Path(stage) / "engine"
        extracted.mkdir()
        with zipfile.ZipFile(source) as package:
            entries = package.infolist()
            if len(entries) > 12000 or sum(entry.file_size for entry in entries) > MAX_UNPACKED_BYTES:
                raise ValueError("This Cycles archive exceeds the unpacked installation limit.")
            known = set()
            for entry in entries:
                path = PurePosixPath(entry.filename)
                filetype = stat.S_IFMT(entry.external_attr >> 16)
                if (not path.parts or path.is_absolute() or any(
                    part in (".", "..") or not _SAFE_COMPONENT.fullmatch(part)
                    for part in path.parts
                ) or filetype not in (0, stat.S_IFREG, stat.S_IFDIR)):
                    raise ValueError("The Cycles ZIP contains an unsupported path or file type.")
                normalized = path.as_posix().casefold()
                if normalized in known:
                    raise ValueError("The Cycles ZIP contains duplicate paths.")
                known.add(normalized)
                target = extracted.joinpath(*path.parts)
                if entry.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with package.open(entry) as input_stream, target.open("xb") as output:
                        shutil.copyfileobj(input_stream, output, 1024 * 1024)
        manifest = json.loads((extracted / "cycles-addon.json").read_text(encoding="utf-8"))
        if manifest.get("version") != 1 or manifest.get("platform") != platform_id():
            raise ValueError("This Cycles ZIP is for a different operating system or processor.")
        executable = extracted / executable_name()
        if not executable.is_file() or not (extracted / "LICENSES").is_dir():
            raise ValueError("The Cycles ZIP is missing the executable or license notices.")
        executable.chmod(0o755)
        destination = root / expected_digest
        if not destination.exists():
            extracted.rename(destination)
        pointer = Path(stage) / "active"
        pointer.write_text(expected_digest + "\n", encoding="ascii")
        os.replace(pointer, root / "active")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive")
    parser.add_argument("destination")
    parser.add_argument("sha256")
    args = parser.parse_args()
    try:
        install_archive(args.archive, args.destination, args.sha256)
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
