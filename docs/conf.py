"""Sphinx configuration for the v_ase user guide.

English:  sphinx-build -b html docs OUT
Korean:   sphinx-build -b html -c docs -t ko docs/ko OUT/ko
"""

from __future__ import annotations

import os
import runpy
import sys
from pathlib import Path


DOCS_DIR = Path(__file__).resolve().parent
REPOSITORY_ROOT = DOCS_DIR.parent
sys.path.insert(0, str(DOCS_DIR / "_ext"))
release = runpy.run_path(REPOSITORY_ROOT / "v_ase" / "_version.py")["__version__"]

korean = tags.has("ko")  # noqa: F821 (Sphinx defines tags)
project = "v_ase"
author = "v_ase contributors"
copyright = "2026, v_ase contributors"
version = release

extensions = [
    "myst_parser",
    "sphinx_rtd_theme",
    "bilingual",
    "vase_demo",
    "hands_on",
    "desktop_downloads",
]

source_suffix = {
    ".rst": "restructuredtext",
    ".md": "markdown",
}
root_doc = "index"
exclude_patterns = [
    "_build",
    "_interactive",
    "design",
    "ko",
    "Thumbs.db",
    ".DS_Store",
]

myst_enable_extensions = [
    "colon_fence",
    "dollarmath",
    "deflist",
    "fieldlist",
    "tasklist",
]
myst_heading_anchors = 4

language = "ko" if korean else "en"
templates_path = ["_templates"]
nitpicky = True

html_theme = "sphinx_rtd_theme"
html_title = f"v_ase {release} 사용 설명서" if korean else f"v_ase {release} documentation"
html_logo = "assets/v_ase-logo.png"
html_favicon = "assets/v_ase-logo.png"
html_static_path = ["_static"]
html_show_sphinx = not korean
html_css_files = ["custom.css"]
html_js_files = ["copy-code.js", "language.js", "features.js"]
html_theme_options = {
    "collapse_navigation": True,
    "navigation_depth": 3,
    "prev_next_buttons_location": "bottom",
    "sticky_navigation": True,
    "titles_only": True,
}
html_context = {
    "display_github": True,
    "github_user": "lgyEthan",
    "github_repo": "v_ase",
    "github_version": os.environ.get("READTHEDOCS_GIT_IDENTIFIER", "main"),
    "conf_py_path": "/docs/ko/" if korean else "/docs/",
}

pygments_style = "sphinx"
pygments_dark_style = "monokai"

latex_documents = [
    ("index", "v_ase.tex", r"v\_ase Documentation", r"v\_ase contributors", "manual"),
]
latex_engine = "xelatex"
# FreeSerif Bold lacks the macOS Command symbol used throughout the shortcuts.
# xetexko provides Hangul line breaking and separate heading, body and code
# fonts. The standard Sphinx XeLaTeX fonts have no Hangul glyphs.
latex_elements = {"preamble": r"""
\usepackage{newunicodechar}
\newunicodechar{⌘}{Cmd+}
\usepackage{xetexko}
\newunicodechar{⋯}{\ldots{}}
\newunicodechar{▸}{\ensuremath{\triangleright}}
\newunicodechar{ᵀ}{\textsuperscript{T}}
"""}
epub_title = "v_ase Documentation"
epub_author = author
epub_exclude_files = ["search.html"]

linkcheck_ignore = [
    r"http://127\.0\.0\.1(:\d+)?/.*",
    r"http://localhost(:\d+)?/.*",
    r"https://ase-lib\.org/.*",
    # These DOI resolvers redirect automated HEAD/GET checks to publisher
    # bot-protection pages even though the DOI records are valid.
    r"https://doi\.org/10\.1073/pnas\.1108174108",
    r"https://doi\.org/10\.1103/PhysRevB\.86\.155449",
    r"https://doi\.org/10\.1103/PhysRevLett\.28\.738",
    # The page returns 200 to direct clients but repeatedly times out through
    # Sphinx's linkcheck requests on the release runner.
    r"https://docs\.scipy\.org/doc/scipy/reference/generated/scipy\.ndimage\.gaussian_filter\.html",
    # Verified through a browser-backed reader on 2026-11-23; this exact
    # editorial page rejects Sphinx's automated client with HTTP 403.
    r"https://www\.androidauthority\.com/dia-browser-hands-on-3568966/$",
]

if os.environ.get("V_ASE_OFFLINE_MATH"):
    html_context["display_github"] = False
    mathjax_path = "mathjax/es5/tex-chtml.js"
