"""The manual is complete in English and in Korean, and each keeps to itself."""

from __future__ import annotations

import html
import json
import re
import subprocess
import sys
from pathlib import Path
from runpy import run_path

import pytest


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
HANGUL = re.compile("[가-힣]")


def pages(folder):
    return {path.relative_to(folder).as_posix() for path in folder.rglob("*.md")
            if path.relative_to(folder).parts[0] not in {"_build", "design", "ko"}}


def titles(text):
    return [line.strip() for block in re.findall(r"^```\{toctree\}\n(.*?)^```", text, re.M | re.S)
            for line in block.splitlines() if line.strip()]


def outline(text):
    """Headings, pictures, tables and examples that both languages must share."""
    examples = re.findall(r"^```(?!\{)[a-z]*\n.*?^```", text, re.M | re.S)
    prose = re.sub(r"^```(?!\{)[a-z]*\n.*?^```", "", text, flags=re.M | re.S)
    return {
        "headings": [len(mark) for mark in re.findall(r"^(#+) ", prose, re.M)],
        "pictures": sorted(re.findall(r"assets/[\w./-]+\.(?:png|gif|svg)", prose)),
        "table rows": len(re.findall(r"^\|", prose, re.M)),
        "examples": len(examples),
    }


def test_every_page_has_its_counterpart():
    assert pages(DOCS) == pages(DOCS / "ko")


@pytest.mark.parametrize("name", sorted(pages(DOCS)))
def test_both_languages_cover_the_same_ground(name):
    english = (DOCS / name).read_text(encoding="utf-8")
    korean = (DOCS / "ko" / name).read_text(encoding="utf-8")
    assert outline(english) == outline(korean)
    assert HANGUL.search(korean)


def test_each_sidebar_uses_one_language():
    for page in ("index.md", "tutorial.md"):
        english = titles((DOCS / page).read_text(encoding="utf-8"))
        assert not [line for line in english if HANGUL.search(line)]
    for page in sorted(pages(DOCS)):
        heading = re.search(r"^# (.+)$", (DOCS / page).read_text(encoding="utf-8"), re.M)[1]
        assert not HANGUL.search(heading), page


def test_feature_index_names_real_guides_and_tools():
    from v_ase.ai_tools import tool_catalog

    tools = set(tool_catalog())
    groups = json.loads((DOCS / "features.json").read_text(encoding="utf-8"))
    features = [feature for _, _, rows in groups for feature in rows]
    assert len(features) > 50
    for english, korean, _, _, guide, used, _ in features:
        assert HANGUL.search(korean) and not HANGUL.search(english)
        assert (DOCS / f"{guide}.md").is_file(), (english, guide)
        assert set(used) <= tools, (english, set(used) - tools)
    assert len({feature[0] for feature in features}) == len(features)


def test_old_addresses_point_to_current_pages():
    moved = run_path(str(DOCS / "_ext/bilingual.py"))["MOVED"]
    for old, new in moved.items():
        assert not (DOCS / f"{old}.md").exists(), old
        assert (DOCS / f"{new.split('#')[0]}.md").is_file(), (old, new)


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    pytest.importorskip("sphinx_rtd_theme")
    pytest.importorskip("myst_parser")
    out = tmp_path_factory.mktemp("site")
    for command in (["docs", str(out)], ["-c", "docs", "-t", "ko", "docs/ko", str(out / "ko")]):
        cache = tmp_path_factory.mktemp("cache")
        built = subprocess.run([sys.executable, "-m", "sphinx", "-W", "--keep-going", "-q", "-b", "html",
                                "-d", str(cache), *command], cwd=ROOT, capture_output=True, text=True)
        assert built.returncode == 0, built.stderr[-4000:]
    return out


def test_language_switch_opens_the_same_page(site):
    for name in ("index.html", "rdf.html", "tutorials/cdd.html", "features.html"):
        for page, other in ((site / name, site / "ko" / name), (site / "ko" / name, site / name)):
            links = re.findall(r'<a[^>]+hreflang="[a-z]+"[^>]+href="([^"#?]+)|<a[^>]+href="([^"#?]+)"[^>]+hreflang=',
                               page.read_text(encoding="utf-8"))
            targets = {(page.parent / html.unescape(a or b)).resolve() for a, b in links}
            assert other.resolve() in targets, page


def test_each_menu_stays_in_its_language(site):
    for name in ("index.html", "rdf.html", "tutorials/cdd.html"):
        for folder, korean in ((site, False), (site / "ko", True)):
            text = (folder / name).read_text(encoding="utf-8")
            menu = re.search(r'<div class="wy-menu wy-menu-vertical".*?</div>\s*</div>', text, re.S)[0]
            links = re.findall(r'<a class="[^"]*reference internal"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', menu, re.S)
            assert links
            for target, label in links:
                where = (folder / name).parent / target.split("#")[0]
                assert where.resolve().is_relative_to(folder.resolve())
                assert korean or "ko" not in where.resolve().relative_to(site.resolve()).parts
                assert korean or not HANGUL.search(label), label


def test_old_addresses_forward_readers(site):
    for old in ("rdf-ko", "editing", "periodic-interfaces"):
        page = (site / f"{old}.html").read_text(encoding="utf-8")
        target = re.search(r'url=([^"#]+)', page)[1]
        assert (site / target).is_file()


def test_bold_text_is_not_printed_as_asterisks(site):
    # CommonMark leaves **…)** before a Hangul letter as it is.
    for page in site.rglob("*.html"):
        text = re.sub(r"<(code|pre|script)\b.*?</\1>", "", page.read_text(encoding="utf-8"), flags=re.S)
        assert "**" not in text, page.relative_to(site)
