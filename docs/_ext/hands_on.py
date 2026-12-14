"""Turn real tutorial captures into searchable, printable Sphinx sections."""

import csv
from html import escape
import json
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
    required_arguments = 1

    def run(self):
        folder = Path(self.env.srcdir) / 'assets/tutorial'
        chapter = int(self.arguments[0])
        caption_file = folder / 'captions.json'
        self.env.note_dependency(str(caption_file))
        captions = json.loads(caption_file.read_text(encoding='utf-8'))
        tracks = []
        for lang in ('en', 'ko'):
            source = folder / lang / 'lessons.json'
            self.env.note_dependency(str(source))
            steps = json.loads(source.read_text(encoding='utf-8'))
            if set(captions) != {step['id'] for step in steps}:
                raise self.error(f'Caption keys no longer match the {lang} tutorial')
            tracks.append([step for step in steps if step['section'] == chapter])
        if not tracks[0] or len(tracks[0]) != len(tracks[1]):
            raise self.error(f'Unmatched tutorial chapter {chapter}')
        html = self.env.app.builder.format == 'html' and self.env.app.builder.name != 'epub'
        # The lightweight Python source distribution ships text without the PNG set.
        sdist = (Path(self.env.srcdir).parent / 'PKG-INFO').is_file()
        illustrated = not sdist or (folder / 'en/view.rotate.png').is_file()
        result = []
        if html:
            korean = escape(tracks[1][0]['lesson'], quote=True)
            result.append(nodes.raw('', f'<div class="lesson-tools" data-ko="{korean}"></div>', format='html'))
        for number, (en, ko) in enumerate(zip(*tracks), 1):
            if en['id'] != ko['id'] or en['number'] != number or ko['number'] != number:
                raise self.error(f'Unmatched capture {en["id"]}')
            section = nodes.section(ids=[en['id'].replace('.', '-')], classes=['lesson-step'])
            title = nodes.title()
            section += title
            for lang, step in [('en', en), ('ko', ko)]:
                labels = captions[step['id']].get(lang, [])
                if len(labels) != 2 or not all(labels) or labels[0] == labels[1]:
                    raise self.error(f'Missing or duplicate captions for {lang}/{step["id"]}')
                if not step['phases'] or step['overflow'] or not step['result']:
                    raise self.error(f'Recapture {lang}/{step["id"]}')
                if not html and lang == 'ko':
                    continue
                title += nodes.inline(text=f"{number}. {step['title']}", classes=['lesson-' + lang])
                body = nodes.container(classes=['lesson-' + lang])
                body.extend(instructions(step))
                if illustrated:
                    pair = nodes.container(classes=['lesson-shots'])
                    for suffix, label in zip(('', '-result'), labels):
                        path = folder / lang / (step['id'] + suffix + '.png')
                        if not path.is_file():
                            raise self.error(f'Missing screenshot {path.name}')
                        uri = '/' + path.relative_to(self.env.srcdir).as_posix()
                        fig = nodes.figure()
                        fig += nodes.image(uri=uri, alt=label)
                        fig += nodes.caption(text=label)
                        pair += fig
                    body += pair
                body += nodes.paragraph(text=step['result'], classes=['lesson-result'])
                section += body
            result.append(section)
        return result


class Profile(SphinxDirective):
    optional_arguments = 1

    def run(self):
        if self.env.app.builder.name not in ('html', 'dirhtml', 'singlehtml'):
            return []
        source = Path(self.env.srcdir) / 'assets/surface-analysis/cu111-potential.csv'
        self.env.note_dependency(str(source))
        with source.open(encoding='utf-8') as stream:
            rows = csv.reader(stream)
            next(rows)
            samples = [[float(z), float(v)] for z, v in rows]
        lang = 'ko' if self.arguments == ['ko'] else 'en'
        data = json.dumps(samples, separators=(',', ':'))
        return [nodes.raw('', f'<div class="vase-profile" lang="{lang}" data-samples="{data}"></div>', format='html')]


def page_scripts(app, name, template, context, tree):
    if name in ('index', 'search'):
        app.add_js_file('offline.js')
    if name == 'tutorial' or name.startswith('tutorials/'):
        # Embed a small label map. A file:// preview cannot fetch lesson data.
        folder = Path(app.srcdir) / 'assets/tutorial'
        labels = []
        for lang in ('en', 'ko'):
            steps = json.loads((folder / lang / 'lessons.json').read_text(encoding='utf-8'))
            labels.append({s['section']: s['lesson'] for s in steps if s['number'] == 1})
        titles = {title: labels[1][key] for key, title in labels[0].items()}
        titles['Illustrated tutorials'] = '구조별 실습 안내'
        app.add_js_file('illustrations.js', **{'data-lessons': json.dumps(titles, ensure_ascii=False)})
    elif name.startswith(('charge-density-difference', 'work-function')) or name in ('trajectories', 'vectors'):
        app.add_js_file('illustrations.js')
    if name.startswith('work-function'):
        app.add_js_file('potential.js')


def downloads(app, name, source):
    if name.startswith('charge-density-difference') and (Path(app.srcdir).parent / 'PKG-INFO').is_file():
        # Keep the 31 MB visualization grids out of the Python archives.
        import re
        target = 'assets/surface-analysis/CO-Cu-inputs.zip'
        if not (Path(app.srcdir) / target).is_file():
            url = f'https://github.com/lgyEthan/v_ase/raw/v{app.config.release}/docs/{target}'
            source[0] = re.sub(r'{download}`([^`]+) <' + re.escape(target) + r'>`',
                               lambda m: f'[{m[1]}]({url})', source[0])


def setup(app):
    app.connect('source-read', downloads)
    app.add_directive('vase-lesson', Lesson)
    app.add_directive('vase-profile', Profile)
    app.connect('html-page-context', page_scripts)
    return {'parallel_read_safe': True, 'parallel_write_safe': True}
