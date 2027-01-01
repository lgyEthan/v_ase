"""Turn real tutorial captures into searchable, printable Sphinx sections."""

import csv
import json
import os
from pathlib import Path
from xml.etree import ElementTree as ET

from docutils import nodes
from sphinx.util.docutils import SphinxDirective


def inline(node, tag):
    """Keep keyboard keys and UI labels, discard styles and progress markers."""
    if tag.text:
        node += nodes.Text(tag.text)
    for child in tag:
        if child.tag in ('p', 'span') and len(node) and not node.astext().endswith(' '):
            node += nodes.Text(' ')
        if child.tag == 'kbd':
            node += nodes.literal(text=child.text)
        elif child.tag == 'b' or child.get('class') == 'vg-ui':
            node += nodes.strong(text=''.join(child.itertext()))
        elif child.tag == 'sub':
            node += nodes.subscript(text=child.text)
        else:
            inline(node, child)
        if child.tail:
            node += nodes.Text(child.tail)


def instructions(step):
    seen = set()
    for phase in step['phases']:
        for block in ET.fromstring('<body>' + phase + '</body>'):
            # Mouse diagrams repeat the same four gestures in consecutive steps.
            if block.get('class') == 'vg-mouse':
                continue
            if block.tag in ('ol', 'ul'):
                item = nodes.enumerated_list() if block.tag == 'ol' else nodes.bullet_list()
                for li in block:
                    if block.get('class') == 'vg-checklist':
                        li.remove(li[0])
                    para = nodes.paragraph()
                    inline(para, li)
                    item += nodes.list_item('', para)
                parts = [item]
            else:
                parts = []
                blocks = block if block.get('class') in ('vg-keys', 'vg-compare') else [block]
                for sub in blocks:
                    para = nodes.paragraph()
                    inline(para, sub)
                    if block.get('class') in ('vg-shortcut', 'vg-muted'):
                        para['classes'].append('lesson-tip')
                    parts.append(para)
            for part in parts:
                key = ' '.join(part.astext().split())
                if key and key not in seen:
                    seen.add(key)
                    yield part


class Lesson(SphinxDirective):
    """One tutorial chapter in the language of the manual."""

    required_arguments = 1

    def run(self):
        folder = Path(self.env.app.confdir) / 'assets/tutorial'
        lang = self.env.config.language
        chapter = int(self.arguments[0])
        caption_file = folder / 'captions.json'
        source = folder / lang / 'lessons.json'
        for path in (caption_file, source):
            self.env.note_dependency(str(path))
        captions = json.loads(caption_file.read_text(encoding='utf-8'))
        steps = json.loads(source.read_text(encoding='utf-8'))
        if set(captions) != {step['id'] for step in steps}:
            raise self.error(f'Caption keys no longer match the {lang} tutorial')
        steps = [step for step in steps if step['section'] == chapter]
        if not steps or [step['number'] for step in steps] != list(range(1, len(steps) + 1)):
            raise self.error(f'Incomplete tutorial chapter {chapter}')
        html = self.env.app.builder.format == 'html' and self.env.app.builder.name != 'epub'
        # The lightweight Python source distribution ships text without the PNG set.
        sdist = (folder.parents[2] / 'PKG-INFO').is_file()
        illustrated = not sdist or (folder / 'en/view.rotate.png').is_file()
        result = [nodes.raw('', '<div class="lesson-tools"></div>', format='html')] if html else []
        for step in steps:
            labels = captions[step['id']].get(lang, [])
            if len(labels) != 2 or not all(labels) or labels[0] == labels[1]:
                raise self.error(f'Missing or duplicate captions for {lang}/{step["id"]}')
            if not step['phases'] or step['overflow'] or not step['result']:
                raise self.error(f'Recapture {lang}/{step["id"]}')
            section = nodes.section(ids=[step['id'].replace('.', '-')], classes=['lesson-step'])
            section += nodes.title(text=f"{step['number']}. {step['title']}")
            section.extend(instructions(step))
            if illustrated:
                pair = nodes.container(classes=['lesson-shots'])
                for suffix, label in zip(('', '-result'), labels):
                    path = folder / lang / (step['id'] + suffix + '.png')
                    if not path.is_file():
                        raise self.error(f'Missing screenshot {path.name}')
                    uri = '/' + Path(os.path.relpath(path, self.env.srcdir)).as_posix()
                    fig = nodes.figure()
                    fig += nodes.image(uri=uri, alt=label)
                    fig += nodes.caption(text=label)
                    pair += fig
                section += pair
            section += nodes.paragraph(text=step['result'], classes=['lesson-result'])
            result.append(section)
        return result


class Profile(SphinxDirective):
    def run(self):
        if self.env.app.builder.name not in ('html', 'dirhtml', 'singlehtml'):
            return []
        source = Path(self.env.app.confdir) / 'assets/surface-analysis/cu111-potential.csv'
        self.env.note_dependency(str(source))
        with source.open(encoding='utf-8') as stream:
            rows = csv.reader(stream)
            next(rows)
            samples = [[float(z), float(v)] for z, v in rows]
        data = json.dumps(samples, separators=(',', ':'))
        lang = self.env.config.language
        return [nodes.raw('', f'<div class="vase-profile" lang="{lang}" data-samples="{data}"></div>', format='html')]


def page_scripts(app, name, template, context, tree):
    if name in ('index', 'search'):
        app.add_js_file('offline.js')
    if (name.startswith(('tutorial', 'charge-density-difference', 'work-function'))
            or name in ('trajectories', 'vectors')):
        app.add_js_file('illustrations.js')
    if name == 'work-function':
        app.add_js_file('potential.js')


def downloads(app, name, source):
    docs = Path(app.confdir)
    if name == 'charge-density-difference' and (docs.parent / 'PKG-INFO').is_file():
        # Keep the 31 MB visualization grids out of the Python archives.
        import re
        target = 'assets/surface-analysis/CO-Cu-inputs.zip'
        if not (docs / target).is_file():
            url = f'https://github.com/lgyEthan/v_ase/raw/v{app.config.release}/docs/{target}'
            source[0] = re.sub(r'{download}`([^`]+) <(?:\.\./)?' + re.escape(target) + r'>`',
                               lambda m: f'[{m[1]}]({url})', source[0])


def setup(app):
    app.connect('source-read', downloads)
    app.add_directive('vase-lesson', Lesson)
    app.add_directive('vase-profile', Profile)
    app.connect('html-page-context', page_scripts)
    return {'parallel_read_safe': True, 'parallel_write_safe': True}
