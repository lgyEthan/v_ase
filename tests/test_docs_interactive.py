"""Contracts for compact navigation, exact captures, and the live logo."""

from __future__ import annotations

from hashlib import sha256
import json
import re
import tomllib
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
DEMO_BLOCK = re.compile(
    r"^```\{vase-demo\}\s+(?P<scene>[a-z0-9-]+)\s*$\n"
    r"(?P<body>.*?)^```\s*$",
    re.MULTILINE | re.DOTALL,
)
TOCTREE = re.compile(
    r"^```\{toctree\}\s*$\n(?P<body>.*?)^```\s*$",
    re.MULTILINE | re.DOTALL,
)


def _toctree_entries(text: str) -> list[str]:
    entries: list[str] = []
    for match in TOCTREE.finditer(text):
        for raw_line in match.group("body").splitlines():
            line = raw_line.strip()
            if line and not line.startswith((":", "#")):
                titled = re.fullmatch(r".+?\s*<([^<>]+)>", line)
                entries.append(titled.group(1) if titled else line)
    return entries


def test_sidebar_exposes_independent_features_without_workflow_parent():
    index = (DOCS / "index.md").read_text(encoding="utf-8")
    entries = _toctree_entries(index)
    assert len(entries) == len(set(entries))
    assert "workflows" not in entries
    for feature in ("move", "rotate", "scale", "constraints", "commensurate",
                    "rdf", "isosurfaces", "field-planes", "chatgpt-local"):
        assert feature in entries
    for page in ("move", "rotate", "constraints"):
        guide = (DOCS / f"{page}.md").read_text(encoding="utf-8")
        assert "{download}" in guide
        assert guide.count("{figure} assets/steps/") >= 2


def test_only_logo_is_live_and_scientific_captures_are_static():
    demo_blocks = []
    direct_images: list[tuple[Path, str, str]] = []
    for path in (*sorted(DOCS.glob("*.md")), *sorted((DOCS / "ko").glob("*.md"))):
        text = path.read_text(encoding="utf-8")
        for line in text.splitlines():
            image = re.fullmatch(r"!\[(.+)]\(([^)]+)\)", line)
            if image:
                direct_images.append((path, image.group(1), image.group(2)))
        demo_blocks.extend((path, match) for match in DEMO_BLOCK.finditer(text))

    assert [(page.relative_to(DOCS).as_posix(), match.group("scene")) for page, match in demo_blocks] == [
        ("index.md", "logo"), ("ko/index.md", "logo")
    ]
    assert len(direct_images) >= 18

    for page, alt, target in direct_images:
        assert alt.strip(), f"{page.name} has an image without alt text"
        assert target.removeprefix("../").startswith("assets/"), f"{page.name} uses a non-versioned image"
        assert (page.parent / target).is_file(), f"{page.name} references missing {target}"

    scientific_pages = {
        "camera.md": "readme_cu5o4_view_appearance.png",
        "insertion-regions.md": "readme_add_atoms.png",
        "constraints.md": "readme_constraints.png",
        "scalar-colors.md": "readme_atom_colorscale.png",
        "isosurfaces.md": "readme_volumetric.png",
        "registry.md": "readme_registry_map.png",
        "worked-examples.md": "readme_measurement.png",
    }
    for filename, asset in scientific_pages.items():
        for folder in (DOCS, DOCS / "ko"):
            assert f"assets/{asset}" in (folder / filename).read_text(encoding="utf-8")

    scene_dir = DOCS / "_interactive" / "scenes"
    scene_files = {path.stem for path in scene_dir.glob("*.json")}
    assert scene_files == {"logo"}


def test_walkthrough_stills_match_the_published_gif_sources():
    from PIL import Image

    assets = DOCS / "assets"
    steps = assets / "steps"
    manifest = json.loads((steps / "manifest.json").read_text(encoding="utf-8"))
    assert manifest
    for still in manifest:
        source = assets / still["source"]
        assert sha256(source.read_bytes()).hexdigest() == still["source_sha256"]
        with Image.open(source) as gif, Image.open(steps / still["file"]) as png:
            gif.seek(still["frame"])
            crop = gif.convert("RGB").crop(still["crop"])
            assert crop.size == png.size, still["file"]
            assert crop.tobytes() == png.convert("RGB").tobytes(), still["file"]


def test_interactive_scene_payloads_and_distribution_contract():
    scene_dir = DOCS / "_interactive" / "scenes"
    payload = json.loads((scene_dir / "logo.json").read_text(encoding="utf-8"))
    assert payload["schema"] == "v_ase.html-view.v1"
    assert payload["frames"]
    assert payload["referenceImage"] == "v_ase-castle.png"

    frame, = payload["frames"]
    profile = payload["exportProfile"]
    camera = profile["composition"]["camera"]
    assert camera == payload["settings"]["camera"]
    assert profile["width"] == profile["height"]
    assert camera["aspect"] == 1 and camera["projection"] == "orthographic"
    assert profile["options"]["renderMode"] == "studio-shadow"
    motion = payload["flagAnimation"]
    assert 1 <= motion["fps"] <= 60
    indices = motion["atomIndices"]
    assert indices == sorted(set(indices))
    assert 0 < len(indices) < len(frame["positions"])
    assert 0 <= indices[0] < indices[-1] < len(frame["positions"])
    assert len(motion["frames"]) >= motion["fps"]
    assert all(len(values) == 3 * len(indices) for values in motion["frames"])
    starting_positions = [coord for i in indices for coord in frame["positions"][i]]
    assert motion["frames"][0] == pytest.approx(starting_positions, abs=5.1e-6)
    assert motion["frames"][len(motion["frames"]) // 4] != motion["frames"][0]

    extension = (DOCS / "_ext" / "vase_demo.py").read_text(encoding="utf-8")
    assert 'HTML_BUILDERS = {"html", "dirhtml", "singlehtml"}' in extension
    assert 'return [nodes.image(uri=fallback, alt=alt)]' in extension
    # The standalone renderer's local imports must ship with the docs runtime.
    # Otherwise Sphinx succeeds while the interactive logo fails in the browser.
    import ast
    import re
    module = ast.parse(extension)
    runtime = next(ast.literal_eval(node.value) for node in module.body
                   if isinstance(node, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == 'RUNTIME_FILES' for t in node.targets))
    for name in runtime:
        if name.endswith('.js'):
            source = (ROOT / 'v_ase/static' / name).read_text()
            for dependency in re.findall(r"from\s+['\"]\./([^'\"]+)['\"]", source):
                assert dependency.split('?')[0] in (*runtime, 'vendor/three.module.js')

    manifest = (ROOT / "MANIFEST.in").read_text(encoding="utf-8")
    assert "recursive-include docs/_ext *.py" in manifest
    assert "recursive-include docs/_interactive *.html *.json" in manifest


def test_public_docs_links_use_latest_until_stable_exists():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    assert "readthedocs.io/en/stable/" not in readme
    assert "version=stable" not in readme
    assert "readthedocs.io/en/latest/" in readme
    assert "/en/latest/" in project["project"]["urls"]["Documentation"]
    assert project["project"]["urls"]["Changelog"].endswith("/CHANGELOG.md")


@pytest.mark.parametrize("folder", [DOCS, DOCS / "ko"], ids=["en", "ko"])
def test_desktop_download_table_links_to_the_version_shown(folder):
    guide = (folder / "desktop.md").read_text(encoding="utf-8")
    links = dict(re.findall(r"^\[([^\]]+)\]: (https://github.com/[^\s]+)$", guide, re.M))
    required = {"mac-arm64.dmg", "mac-arm64.zip", "win-x64.exe", "win-x64.zip"}
    intel = {"mac-x64.dmg", "mac-x64.zip"}
    assert set(links) in (required, required | intel)
    if set(links) == required:
        assert "Intel Mac, macOS 15+ | Not available" in guide
        assert "[Use Python](installation.md#python-installation)" in guide
    versions = set()
    for asset, link in links.items():
        assert f"][{asset}]" in guide
        tag, filename = link.split("/download/")[1].split("/")
        version = tag.removeprefix("v")
        versions.add(version)
        assert filename == f"v_ase-{version}-{asset}"
    assert len(versions) == 1
    rows = [line for line in guide.splitlines() if line.startswith("| ") and "[ZIP]" in line]
    assert len(rows) == (3 if intel <= links.keys() else 2)
    for row in rows:
        shown = row.split("|")[2].strip()
        row_assets = re.findall(r"\]\[([^\]]+)\]", row)
        assert len(row_assets) == 2
        assert all(f"/download/{shown}/" in links[asset] for asset in row_assets)


def test_bundled_desktop_links_follow_the_packaged_files(tmp_path):
    pytest.importorskip("sphinx")
    from runpy import run_path
    from sphinx.errors import ConfigError
    resolve = run_path(str(DOCS / "_ext/desktop_downloads.py"))["local_asset_url"]
    folder = tmp_path / "Intel"
    folder.mkdir()
    name = "v_ase-1.2.3-mac-x64.zip"
    (folder / name).touch()
    (tmp_path / "SHA256SUMS.txt").touch()
    assert resolve(tmp_path, "1.2.3", "mac-x64.zip", tmp_path / "docs") == f"../Intel/{name}"
    assert resolve(tmp_path, "1.2.3", None, tmp_path) == "SHA256SUMS.txt"
    with pytest.raises(ConfigError):
        resolve(tmp_path, "1.2.4", "mac-x64.zip", tmp_path / "docs")


def test_connection_diagram_has_a_pdf_compatible_fallback():
    from PIL import Image
    guide=(DOCS / 'chatgpt-local.md').read_text()
    assert '{figure} assets/chatgpt-local.*' in guide
    assert (DOCS / 'assets/chatgpt-local.svg').is_file()
    with Image.open(DOCS / 'assets/chatgpt-local.png') as image:
        assert image.width >= 920 and image.height >= 294
    assert 'include docs/assets/chatgpt-local.png' in (ROOT / 'MANIFEST.in').read_text()


def test_shared_html_latex_doctrees_use_static_fallbacks(tmp_path):
    pytest.importorskip('sphinx')
    import subprocess
    import sys
    import shutil
    from PIL import Image
    source=tmp_path/'source';source.mkdir()
    shutil.copy2(DOCS/'_ext/vase_demo.py',source/'vase_demo.py')
    (source/'conf.py').write_text("import sys,os\nsys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))\nextensions=['vase_demo']\nmaster_doc='index'\n")
    (source/'index.rst').write_text('Media\n=====\n\n.. vase-animation:: scene.gif\n   :fallback: scene.png\n   :alt: Scientific example\n')
    Image.new('RGB',(20,20),'blue').save(source/'scene.png')
    Image.new('RGB',(20,20),'blue').save(source/'scene.gif')
    # The production copy hook expects the bundled renderer; copying it is
    # unnecessary for this minimal directive fixture, so disable only that hook.
    with (source/'conf.py').open('a') as stream:
        stream.write("\ndef setup(app):\n    app.setup_extension('vase_demo')\n    from vase_demo import _copy_interactive_runtime\n    for event in app.events.listeners['build-finished'][:]:\n        if event.handler is _copy_interactive_runtime: app.disconnect(event.id)\n")
    for builder in ('html','latex'):
        subprocess.run([sys.executable,'-m','sphinx','-W','-b',builder,'-d',str(tmp_path/'shared'),
                        str(source),str(tmp_path/builder)],check=True,capture_output=True,text=True)
    assert 'scene.gif' in (tmp_path/'html/index.html').read_text()
    tex=next((tmp_path/'latex').glob('*.tex')).read_text()
    assert 'scene}.png' in tex and 'scene}.gif' not in tex


def test_published_markdown_animations_require_offline_fallbacks():
    # A raw GIF bypasses vase-animation and can leave a truncated PDF even
    # while Read the Docs marks the overall HTML/ePub build successful.
    raw_gif = re.compile(r"!\[[^\]]*\]\([^)]*\.gif(?:[?#][^)]*)?\)")
    for page in DOCS.rglob('*.md'):
        assert not raw_gif.search(page.read_text()), page.name
    guide = (DOCS / 'water-surface.md').read_text()
    assert ':fallback: assets/water-surface-experiment.png' in guide
    from PIL import Image
    with Image.open(DOCS / 'assets/water-surface-experiment.gif') as animation:
        animation.seek(12)
        with Image.open(DOCS / 'assets/water-surface-experiment.png') as still:
            assert still.convert('RGB').tobytes() == animation.convert('RGB').tobytes()


def test_bilingual_lessons_cover_the_native_tutorial_tree():
    from PIL import Image

    for folder in (DOCS, DOCS / 'ko'):
        assert 'tutorial' in _toctree_entries((folder / 'index.md').read_text())
        chapters = _toctree_entries((folder / 'tutorial.md').read_text())
        assert len(set(chapters)) == len(chapters) == 18
        for number, name in enumerate(chapters, 1):
            assert f'```{{vase-lesson}} {number}\n' in (folder / f'{name}.md').read_text()
    tracks = []
    captions = json.loads((DOCS / "assets/tutorial/captions.json").read_text(encoding="utf-8"))
    for lang in ('en', 'ko'):
        root = DOCS / 'assets/tutorial' / lang
        steps = json.loads((root / 'lessons.json').read_text(encoding='utf-8'))
        assert len(steps) == len({s['id'] for s in steps}) == 76
        assert [s['id'] for s in steps if s['section'] == 10] == [
            'lammps.open', 'lammps.units', 'lammps.attach',
            'lammps.types', 'lammps.partial', 'lammps.export',
        ]
        assert [s['id'] for s in steps if s['section']==14] == ['displacement.show', 'displacement.reference']
        assert not list(root.glob('displacement.scale*.png'))
        assert set(captions) == {s['id'] for s in steps}
        for pair in captions.values():
            assert len(pair[lang]) == len(set(pair[lang])) == 2
            assert not set(pair[lang]) & {'시작 화면', '완료 화면', 'Before', 'After'}
        assert {s['section'] for s in steps} == set(range(1, len(chapters) + 1))
        tracks.append([(s['id'], s['section'], s['number']) for s in steps])
        for step in steps:
            assert not step['overflow'] and step['phases'] and step['result']
            assert not step['result'].startswith(('Done', '완료 ·')) and step['result'] != '완료'
            if step['id'] == 'cdd.slice':
                assert 'Fit offset to selected atoms' in ''.join(step['phases']) or '선택한 원자에 오프셋 맞추기' in ''.join(step['phases'])
            for suffix in ('.png', '-result.png'):
                with Image.open(root / (step['id'] + suffix)) as image:
                    assert image.size == (1440, 940)
                    image.verify()
    assert tracks[0] == tracks[1]


def test_surface_walkthroughs_use_the_same_local_inputs_in_both_languages():
    from zipfile import ZipFile
    import csv

    assets = DOCS / 'assets/surface-analysis'
    with ZipFile(assets / 'CO-Cu-inputs.zip') as archive:
        for directory in ('1_total', '2_slab', '3_CO'):
            assert archive.getinfo(directory + '/POSCAR').file_size > 0
            assert archive.getinfo(directory + '/CHGCAR').file_size > 0
    with (assets / 'cu111-potential.csv').open() as f:
        assert len(list(csv.DictReader(f))) == 504
    for folder in (DOCS, DOCS / 'ko'):
        cdd = (folder / 'charge-density-difference.md').read_text()
        work = (folder / 'work-function.md').read_text()
        assert 'CO-Cu-inputs.zip>' in cdd and '3.19524' in cdd
        assert 'Cu111-LOCPOT.zip>' in work and 'cu111-potential.csv>' in work
        assert 'hands-on/' not in cdd + work
        for stem in ('system-0', 'system-1', 'system-2', 'co-ready-1', 'co-ready-2',
                     'co-ready-3', 'co-iso', 'co-stronger', 'co-cross-section', 'co-contours', 'co-lines'):
            assert f'assets/surface-analysis/{stem}.png' in cdd
        for stem in ('cu-open', 'cu-plain', 'cu-edge', 'cu-lower', 'cu-band', 'cu-vacuum'):
            assert f'assets/surface-analysis/{stem}.png' in work
