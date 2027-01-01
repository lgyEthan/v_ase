"""Sphinx directive and build hook for embedded v_ase demonstrations."""

from __future__ import annotations

import html
import json
import os
import re
import shutil
from pathlib import Path
from urllib.parse import quote

from docutils import nodes
from docutils.parsers.rst import Directive, directives
from sphinx.errors import ExtensionError
from sphinx.util.osutil import relative_uri


SCENE_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
HTML_BUILDERS = {"html", "dirhtml", "singlehtml"}
RUNTIME_FILES = (
    "renderer.js",
    "viewport_grid.js",
    "polyhedra_bsp.js",
    "water_geometry.js",
    "water_layer.js", "render_quality.js", "surface_refinement.js",
    "label_pairs.js",
    "trajectory.js",
    "standalone.js",
    "standalone.css",
    "distribution_plot.js",
    "trajectory_energy.js",
    "trajectory_energy.css",
)


class VaseDemoDirective(Directive):
    """Render a live v_ase iframe in HTML and an image in offline formats."""

    required_arguments = 1
    has_content = False
    option_spec = {
        "alt": directives.unchanged_required,
        "fallback": directives.path,
        "height": directives.positive_int,
        "caption": directives.unchanged,
    }

    def run(self):
        scene_id = self.arguments[0].strip()
        if not SCENE_ID.fullmatch(scene_id):
            raise self.error(f"Invalid v_ase demo scene id: {scene_id!r}")

        env = self.state.document.settings.env
        source_root = Path(env.app.confdir)
        scene_path = source_root / "_interactive" / "scenes" / f"{scene_id}.json"
        if not scene_path.is_file():
            raise self.error(f"Missing interactive v_ase scene: {scene_path}")

        fallback = self.options.get("fallback")
        if not fallback:
            raise self.error("The vase-demo directive requires :fallback: for PDF/ePub output.")
        # Korean sources sit one folder deeper than the assets they share.
        fallback_path = Path(env.srcdir) / fallback
        if not fallback_path.is_file():
            raise self.error(f"Missing v_ase demo fallback image: {fallback_path}")

        alt = self.options.get("alt", scene_id.replace("-", " "))
        caption = self.options.get(
            "caption",
            "Drag to rotate, Shift-drag to pan, and use the wheel to zoom.",
        )
        height = self.options.get("height", 520)
        builder_name = env.app.builder.name

        if os.environ.get("V_ASE_OFFLINE_MATH") and scene_id == "logo":
            return [nodes.image(uri=fallback, alt="v_ase castle")]

        if builder_name in HTML_BUILDERS:
            current_uri = env.app.builder.get_target_uri(env.docname)
            viewer_path = relative_uri(current_uri, "_static/interactive/viewer.html")
            viewer = f"{viewer_path}?scene={quote(scene_id)}"
            markup = f"""
<figure class="vase-demo" data-vase-scene="{html.escape(scene_id, quote=True)}">
  <div class="vase-demo-frame" style="--vase-demo-height:{height}px">
    <iframe
      src="{viewer}"
      title="{html.escape(alt, quote=True)}"
      loading="lazy"
      allow="fullscreen"
      sandbox="allow-scripts allow-same-origin"
    ></iframe>
  </div>
  <figcaption>
    {html.escape(caption)}
    <a href="{viewer}" target="_blank" rel="noopener">{"전체 화면으로 보기" if env.config.language == "ko" else "Open full screen"}</a>
  </figcaption>
</figure>
"""
            return [nodes.raw("", markup, format="html")]

        return [nodes.image(uri=fallback, alt=alt)]


def _copy_interactive_runtime(app, exception) -> None:
    """Copy the tested package renderer once, avoiding one copy per scene."""

    if exception is not None or app.builder.name not in HTML_BUILDERS:
        return
    repository_root = Path(app.confdir).parent
    runtime_root = Path(os.environ.get("V_ASE_DOCS_RUNTIME_ROOT", repository_root))
    package_static = runtime_root / "v_ase" / "static"
    interactive_source = Path(app.confdir) / "_interactive"
    target_root = Path(app.outdir) / "_static" / "interactive"
    runtime_target = target_root / "runtime"
    poster_target = target_root / "posters"
    scene_target = target_root / "scenes"
    runtime_target.mkdir(parents=True, exist_ok=True)
    poster_target.mkdir(parents=True, exist_ok=True)
    scene_target.mkdir(parents=True, exist_ok=True)

    viewer_source = interactive_source / "viewer.html"
    if not viewer_source.is_file():
        raise ExtensionError(f"Missing v_ase interactive viewer: {viewer_source}")
    shutil.copy2(viewer_source, target_root / "viewer.html")

    for filename in RUNTIME_FILES:
        source = package_static / filename
        if not source.is_file():
            raise ExtensionError(f"Missing v_ase interactive runtime file: {source}")
        shutil.copy2(source, runtime_target / filename)

    three_source = package_static / "vendor" / "three.module.js"
    three_target = runtime_target / "vendor" / "three.module.js"
    three_target.parent.mkdir(parents=True, exist_ok=True)
    if not three_source.is_file():
        raise ExtensionError(f"Missing bundled Three.js module: {three_source}")
    shutil.copy2(three_source, three_target)

    scene_dir = interactive_source / "scenes"
    for scene_path in sorted(scene_dir.glob("*.json")):
        shutil.copy2(scene_path, scene_target / scene_path.name)
        scene = json.loads(scene_path.read_text(encoding="utf-8"))
        poster_name = str(scene.get("referenceImage") or "").strip()
        if not poster_name:
            continue
        poster_source = Path(app.confdir) / "assets" / poster_name
        if not poster_source.is_file():
            raise ExtensionError(
                f"Interactive scene {scene_path.name} references missing poster {poster_source}"
            )
        shutil.copy2(poster_source, poster_target / poster_source.name)


class VaseAnimationDirective(Directive):
    """Keep original animations online, exact stills in the lightweight sdist."""

    required_arguments = 1
    has_content = True
    option_spec = {"alt": directives.unchanged_required, "fallback": directives.path}

    def run(self):
        env = self.state.document.settings.env
        source = self.arguments[0]
        fallback = self.options.get("fallback")
        if not fallback or not (Path(env.srcdir) / fallback).is_file():
            raise self.error("An existing exact-frame fallback is required.")
        available = (Path(env.srcdir) / source).is_file()
        use_animation = available and env.app.builder.name in HTML_BUILDERS
        target = source if use_animation else fallback
        env.note_dependency(str(Path(env.srcdir) / target))
        figure = nodes.figure()
        figure += nodes.image(uri=target, alt=self.options.get("alt", "Atomic structure example"))
        caption = " ".join(self.content)
        if not use_animation:
            caption += (" 정지 화면입니다. 온라인 문서에서는 움직이는 그림으로 볼 수 있습니다."
                        if env.config.language == "ko" else
                        " Static preview; the online manual includes the original animation.")
        if caption.strip():
            figure += nodes.caption(text=caption.strip())
        return [figure]


def _reread_for_builder(app, env, added, changed, removed):
    """Read the Docs shares doctrees across HTML, PDF and ePub builders.

    Directives resolve media for their output format during parsing. Reparse
    on a builder switch, rather than exporting an HTML-cached GIF into LaTeX.
    """
    previous = getattr(env, '_vase_media_builder', None)
    env._vase_media_builder = app.builder.name
    if previous != app.builder.name:
        return sorted(env.found_docs - set(removed))
    return []


def setup(app):
    app.add_directive("vase-demo", VaseDemoDirective)
    app.add_directive("vase-animation", VaseAnimationDirective)
    app.connect("build-finished", _copy_interactive_runtime)
    app.connect("env-get-outdated", _reread_for_builder)
    return {
        "version": "1.1",
        "parallel_read_safe": True,
        "parallel_write_safe": True,
    }
