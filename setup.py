"""Use checkout-relative README links on GitHub and public links in package metadata."""

import re
from pathlib import Path
from runpy import run_path


ROOT = Path(__file__).resolve().parent
REPOSITORY = 'lgyEthan/v_ase'
RELATIVE_TARGET = re.compile(r'(?P<prefix>\]\(|\bsrc=")(?P<path>[\w./-]+(?:#[\w.-]+)?)(?=[)"])')


def index_readme(source, version, citation):
    """Resolve repository-relative links for Python package indexes."""
    artifact = f'https://pypi.org/project/v-ase-gui/{version}/'
    ref = f'v{version}' if artifact in citation else 'main'

    def public_link(match):
        path = match['path']
        if path.startswith('docs/assets/'):
            base = f'https://raw.githubusercontent.com/{REPOSITORY}/{ref}/'
        else:
            base = f'https://github.com/{REPOSITORY}/blob/{ref}/'
        return match['prefix'] + base + path

    return RELATIVE_TARGET.sub(public_link, source)


if __name__ == '__main__':
    from setuptools import setup

    setup(
        long_description=index_readme(
            (ROOT / 'README.md').read_text(encoding='utf-8'),
            run_path(str(ROOT / 'v_ase/_version.py'))['__version__'],
            (ROOT / 'CITATION.cff').read_text(encoding='utf-8'),
        ),
        long_description_content_type='text/markdown',
    )
