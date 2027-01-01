"""Two manuals from one configuration: English at the root, Korean under ko/.

Every page exists in both trees under the same name. The switch beside the
search box therefore always opens the same page in the other language.
"""

from html import escape
import json
import os
from pathlib import Path
import re
from string import Template

from docutils import nodes
from sphinx.locale import _ as translate
from sphinx.search import SearchLanguage
from sphinx.util import logging
from sphinx.util.docutils import SphinxDirective


log = logging.getLogger(__name__)

# Addresses published before the manual was split by language or the combined
# reference pages were folded into the feature guides.
MOVED = {
    "automation": "ai-agents",
    "constraints-relaxation": "constraints",
    "development": "troubleshooting",
    "editing": "selection",
    "periodic-interfaces": "commensurate",
    "projects-export": "save-projects",
    "reference": "features",
    "start": "index",
    "trajectories-analysis": "trajectories",
    "visualization": "appearance",
    "volumetric-guide": "field-processing",
    "whats-new": "index",
    "workflows": "features",
    "charge-density-difference-ko": "ko/charge-density-difference",
    "crystallinity-ko": "ko/crystallinity",
    "diffusion-ko": "ko/diffusion",
    "lammps-ko": "ko/lammps",
    "methods-ko": "ko/methods",
    "rdf-ko": "ko/rdf",
    "work-function-ko": "ko/work-function",
}
THEME = {
    "Search docs": "문서 검색",
    "Edit on GitHub": "GitHub에서 고치기",
    "Previous": "이전",
    "Next": "다음",
    "Home": "처음으로",
    "Logo": "로고",
    "Navigation menu": "문서 메뉴",
    "Mobile navigation menu": "문서 메뉴",
    "Page navigation": "쪽 이동",
    "Footer": "꼬리말",
}
MOVED_PAGE = Template("""<!doctype html>
<meta charset="utf-8">
<title>v_ase</title>
<link rel="canonical" href="$target">
<meta name="robots" content="noindex">
<script>location.replace("$target" + location.hash)</script>
<noscript><meta http-equiv="refresh" content="0; url=$target"></noscript>
<p><a href="$target">$target</a></p>
""")


def pages(root):
    """Guide names in one language. GitHub shows the same files as the site."""
    return {
        path.relative_to(root).with_suffix("").as_posix()
        for folder in (root, root / "tutorials")
        for path in folder.glob("*.md")
    }


class FeatureFilter(SphinxDirective):
    """The box above the feature tables. Print editions list every feature."""

    def run(self):
        if self.env.app.builder.format != "html" or self.env.app.builder.name == "epub":
            return []
        korean = self.env.config.language == "ko"
        hint = "기능 이름, 메뉴, 단축키로 찾기" if korean else "Filter by task, menu or shortcut"
        empty = "찾는 기능이 없습니다. 왼쪽 검색창에서 본문까지 찾아보세요." if korean else \
            "No feature matches. Use the search box on the left to search every page."
        return [nodes.raw("", f'<div class="feature-filter"><input type="search" '
                          f'aria-label="{hint}" placeholder="{hint}" autocomplete="off">'
                          f'<p role="status" hidden>{empty}</p></div>', format="html")]


class Features(SphinxDirective):
    """Searchable feature tables built from docs/features.json."""

    def run(self):
        source = Path(self.env.app.confdir) / "features.json"
        labels = source.parents[1] / "v_ase/static/i18n/ko.json"
        for path in (source, labels):
            self.env.note_dependency(str(path))
        korean = self.env.config.language == "ko"
        interface = json.loads(labels.read_text(encoding="utf-8"))["text"] if korean else {}
        columns = (("하고 싶은 일", "앱에서 찾기", "단축키·명령", "AI 도구") if korean else
                   ("I want to…", "In the app", "Key or command", "AI tool"))
        html = self.env.app.builder.format == "html" and self.env.app.builder.name != "epub"
        text = []
        for number, (en, ko, rows) in enumerate(json.loads(source.read_text(encoding="utf-8"))):
            text += ["", "## " + (ko if korean else en), "", "```{list-table}", ":header-rows: 1",
                     ":widths: 31 29 16 24", ":class: feature-table", ""]
            text += [("* - " if i == 0 else "  - ") + name for i, name in enumerate(columns)]
            for name, ko_name, where, keys, guide, tools, words in rows:
                place = " → ".join(f"**{interface.get(label, label)}**" for label in where)
                task = f"[{ko_name if korean else name}]({guide}.md)"
                if html:
                    # Both languages match: an English term is often all a reader remembers.
                    task += f'<span class="feature-words" hidden>{escape(" ".join((name, ko_name, words)))}</span>'
                text += [f"* - {task}", f"  - {place}", f"  - {keys}",
                         "  - " + "<br>".join(f"`{tool}`" for tool in tools) if html else
                         "  - " + " ".join(f"`{tool}`" for tool in tools)]
            text += ["```"]
        return self.parse_text_to_nodes("\n".join(text), allow_section_headings=True)


class Korean(SearchLanguage):
    """Index Hangul by letter pairs so 결합 also finds 결합을 and 결합선."""

    lang = "ko"
    language_name = "Korean"
    words = re.compile(r"[가-힣]+|[^\W가-힣]+")
    js_splitter_code = r"""
function splitQuery(query) {
  return (query.match(/[가-힣]+|[\p{L}\p{N}_]+/gu) || []).flatMap(word =>
    /[가-힣]/.test(word) && word.length > 2
      ? Array.from({length: word.length - 1}, (_, i) => word.slice(i, i + 2)) : [word]);
}
"""

    def split(self, text):
        for word in self.words.findall(text):
            if not "가" <= word[0] <= "힣":
                yield word
                continue
            yield word[0]
            yield from (word[i:i + 2] for i in range(len(word) - 1))

    def word_filter(self, stemmed_word):
        return bool(stemmed_word) and not stemmed_word.isdigit()


def check_pairs(app):
    docs = Path(app.confdir)
    for name in sorted(pages(docs) ^ pages(docs / "ko")):
        log.warning("%s.md is missing in one of the two languages", name)


def context(app, name, template, values, tree):
    korean = app.config.language == "ko"
    up = "../" * name.count("/")
    page = name + app.builder.link_suffix
    values["other_language"] = up + ("../" if korean else "ko/") + page
    values["korean"] = korean
    if korean:
        # The theme has no Korean catalog.
        values["_"] = lambda text, *args: THEME.get(text) or translate(text, *args)


def leave_forwarding_pages(app, exception):
    if exception or app.builder.name != "html" or app.config.language == "ko":
        return
    for old, new in MOVED.items():
        Path(app.outdir, old + ".html").write_text(
            MOVED_PAGE.substitute(target=new + ".html"), encoding="utf-8")


def setup(app):
    app.add_directive("vase-feature-filter", FeatureFilter)
    app.add_directive("vase-features", Features)
    app.add_search_language(Korean)
    app.connect("builder-inited", check_pairs)
    app.connect("html-page-context", context)
    app.connect("build-finished", leave_forwarding_pages)
    return {"parallel_read_safe": True, "parallel_write_safe": True}
