"""Inventory installed Python packages and locate version-specific source distributions."""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path
import re
import shutil
import sys
from urllib.parse import urlsplit
from urllib.request import urlopen


SOURCE_PACKAGES = frozenset({'ase', 'matscipy', 'certifi', 'mdapy'})


def source_distribution(name, version, archive_directory):
    endpoint = f"https://pypi.org/pypi/{name}/{version}/json"
    with urlopen(endpoint, timeout=30) as response:
        data = json.load(response)
    sources = [item for item in data["urls"] if item["packagetype"] == "sdist" and not item["yanked"]]
    if len(sources) != 1 or not sources[0]["url"].startswith("https://files.pythonhosted.org/"):
        raise ValueError(f"Expected one source distribution for {name} {version}.")
    item = sources[0]
    url = urlsplit(item["url"])
    filename = Path(url.path).name
    if filename != item["filename"] or not filename.endswith((".tar.gz", ".zip")):
        raise ValueError(f"Unexpected source archive name for {name} {version}.")
    digest = item["digests"]["sha256"]
    archive = archive_directory / filename
    with urlopen(item["url"], timeout=120) as response:
        with archive.open("wb") as output:
            while chunk := response.read(1024 * 1024):
                output.write(chunk)
    with archive.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != digest:
            raise ValueError(f"Source distribution digest mismatch for {name} {version}.")
    return {"url": item["url"], "sha256": digest, "archive": archive.relative_to(archive_directory.parent).as_posix()}


def runtime_licenses(runtime):
    if (runtime / "v_ase-desktop-runtime.json").exists():
        raise ValueError("Generate license information before sealing the runtime manifest.")
    archive_directory = runtime / "third-party-sources"
    if archive_directory.exists():
        shutil.rmtree(archive_directory)
    archive_directory.mkdir()
    records = []
    distributions = list(importlib.metadata.distributions())
    distributions.extend(importlib.metadata.distributions(path=[str(runtime / "ptm")]))
    for distribution in sorted(distributions, key=lambda item: item.name.lower()):
        metadata = distribution.metadata
        name, version = metadata["Name"], distribution.version
        notices = []
        for file in distribution.files or ():
            if not re.search(r"(?:^|[._-])(license[s]?|licence[s]?|copying|notice[s]?|copyright)(?:$|[._-])", file.name, re.I):
                continue
            path = distribution.locate_file(file).resolve()
            if path.is_relative_to(runtime) and path.is_file():
                notices.append(path.relative_to(runtime).as_posix())
        classifiers = [item for item in metadata.get_all("Classifier", []) if item.startswith("License ::")]
        notice = metadata.get("License-Expression") or metadata.get("License")
        record = {
            "name": name, "version": version, "license": str(notice) if notice else None,
            "classifiers": classifiers, "notices": sorted(set(notices)),
            "project": f"https://pypi.org/project/{name}/{version}/",
        }
        if name.lower().replace("_", "-") in SOURCE_PACKAGES:
            if not notices:
                raise ValueError(f"The installed {name} distribution is missing its license notice.")
            record["source_distribution"] = source_distribution(name, version, archive_directory)
        records.append(record)
    if SOURCE_PACKAGES - {item["name"].lower() for item in records}:
        raise ValueError("The staged runtime is missing a required source distribution.")
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python-build", required=True)
    parser.add_argument("--python-archive-name", required=True)
    parser.add_argument("--python-archive-sha256", required=True)
    args = parser.parse_args()
    runtime = Path(sys.prefix).resolve()
    obj = {
        "python_build": {
            "url": f"https://github.com/astral-sh/python-build-standalone/releases/tag/{args.python_build}",
            "archive": f"https://github.com/astral-sh/python-build-standalone/releases/download/{args.python_build}/{args.python_archive_name}",
            "archive_sha256": args.python_archive_sha256,
        },
        "distributions": runtime_licenses(runtime),
    }
    (runtime / "third-party-python.json").write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
