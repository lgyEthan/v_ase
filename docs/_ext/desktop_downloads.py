"""Link the bundled manual to its installers. The Markdown links work on GitHub."""

import os
import re
from pathlib import Path

from docutils import nodes
from sphinx.errors import ConfigError


PUBLIC_DOWNLOAD = re.compile(
    r"https://github\.com/lgyEthan/v_ase/releases/download/v(?P<version>\d+\.\d+\.\d+)/"
    r"(?:v_ase-(?P=version)-(?P<asset>(?:mac-(?:arm64|x64)\.(?:dmg|zip)|win-x64\.(?:exe|zip)))"
    r"|desktop-SHA256SUMS\.txt)"
)


def local_asset_url(root, version, asset, page_dir):
    filename = f"v_ase-{version}-{asset}" if asset else "SHA256SUMS.txt"
    candidates = root.glob(f"*/{filename}") if asset else [root / filename]
    matches = [path for path in candidates if path.is_file()]
    if len(matches) != 1:
        raise ConfigError(f"Expected one file named {filename} under {root}")
    return Path(os.path.relpath(matches[0], page_dir)).as_posix()


def desktop_downloads(app, tree):
    if app.env.docname != "desktop":
        return
    table = next(tree.findall(nodes.table))
    local = app.config.desktop_bundle_dir
    versions = set()
    for link in tree.findall(nodes.reference):
        match = PUBLIC_DOWNLOAD.fullmatch(link.get("refuri", ""))
        if not match:
            continue
        versions.add(match["version"])
        if local:
            root = Path(local).resolve()
            if app.builder.name == "html":
                page_dir = Path(app.builder.get_outfilename("desktop")).parent
            elif app.builder.name == "latex":
                page_dir = root  # The PDF ships beside the platform directories.
            else:
                raise ConfigError("desktop_bundle_dir supports HTML and PDF manuals")
            link["refuri"] = local_asset_url(root, app.config.release, match["asset"], page_dir)
    if len(versions) != 1:
        raise ConfigError("The desktop download table must reference one published release")
    version = app.config.release if local else versions.pop()
    caption = nodes.paragraph("", "", nodes.strong(text=f"v_ase {version} downloads"))
    table.parent.insert(table.parent.index(table), caption)
    if local:
        table.parent.insert(table.parent.index(table) + 1, nodes.paragraph(
            text="The Mac downloads in this bundle are signed locally. Apple has not notarized them."
        ))


def setup(app):
    app.add_config_value("desktop_bundle_dir", "", "env")
    app.connect("doctree-read", desktop_downloads)
    return {"parallel_read_safe": True, "parallel_write_safe": True}
