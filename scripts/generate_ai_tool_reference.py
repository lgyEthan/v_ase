"""Regenerate the feature-oriented typed tool reference from canonical schemas."""
from pathlib import Path
import sys
import re

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from v_ase.ai_tools import tool_catalog
from v_ase._version import __version__


def section(spec):
    name = spec.name
    if spec.method == 'local': return 'Discovery, guides and image inspection'
    if 'scene' in name or name == 'vase_select_volumetric_planes': return 'Rendered scene and visual transactions'
    if spec.export_format or spec.method == 'render': return 'Render and export'
    if any(word in name for word in ('commensurate', 'registry')): return 'Periodic interfaces'
    if any(word in name for word in ('volumetric', 'insertion_domain')) and 'insertion' not in name: return 'Volumetric data'
    if any(word in name for word in ('scatter', 'added_atoms', 'add_atoms', 'molecule', 'insertion')): return 'Atomic and molecular distributions'
    if any(word in name for word in ('relaxation', 'calculator', 'constraints')): return 'Constraints and relaxation'
    if any(word in name for word in ('rdf', 'scalar', 'properties', 'force_vectors', 'colormap', 'displacements')): return 'Analysis and stored properties'
    if any(word in name for word in ('playback', 'set_frame')): return 'Trajectory playback'
    if any(word in name for word in ('camera', 'compose_view', 'render_area', 'quality')): return 'Camera and framing'
    if any(word in name for word in ('style', 'bonds', 'color', 'display', 'visual', 'theme')): return 'Appearance and bonds'
    if spec.method in {'ready', 'describe', 'capabilities', 'documents', 'activate', 'newDocument', 'events'}: return 'Connection and collaboration'
    if any(word in name for word in ('structure', 'files')): return 'File input'
    return 'Structure editing and construction'


KOREAN = {
    'Discovery, guides and image inspection': '도구 찾기, 안내서, 이미지 확인',
    'Rendered scene and visual transactions': '화면에 그려진 장면과 모양 편집',
    'Connection and collaboration': '연결과 공동 작업',
    'Structure editing and construction': '구조 편집과 만들기',
    'Trajectory playback': '트래젝토리 재생',
    'Constraints and relaxation': '구속 조건과 구조 최적화',
    'Camera and framing': '카메라와 구도',
    'Appearance and bonds': '모양과 결합',
    'File input': '파일 열기',
    'Atomic and molecular distributions': '원자와 분자 채우기',
    'Analysis and stored properties': '분석과 저장된 물성',
    'Periodic interfaces': '주기 셀과 계면',
    'Volumetric data': '볼륨 데이터',
    'Render and export': '렌더링과 내보내기',
}


def render(korean=False):
    groups = {}
    for spec in tool_catalog().values():
        groups.setdefault(section(spec), []).append(spec)
    lines = ['# 기능별 도구', '',
             f'v_ase {__version__}의 MCP 도구 목록입니다. 장면을 간단히 읽고 모양을 바꾸는',
             '순서는 [장면 작업](ai-scene.md)에 있습니다.', '',
             'MCP와 함수 도구가 쓰는 스키마에서 만든 목록이라 이름과 설명이 AI가 읽는',
             '영어 원문과 같습니다. 입력 이름은 snake_case로 씁니다. 길이의 기본 단위는 Å,',
             '각도는 도(°)입니다. 원자와 프레임 번호는 0부터 셉니다. RDF의 프레임 구간과',
             'MSD의 피팅 구간만 1부터 세고 양 끝을 포함합니다. 전체 타입, 범위, 조건은',
             '도구 스키마에서 확인하세요.', '',
             '```{contents} 이 페이지의 내용', ':local:', ':depth: 1', '```', '',
             '편집 도구에는 `expected_document_id`와 `expected_revision`도 필요합니다.',
             '두 값과 선택 항목인 `request_id`, `response_profile`은 표에서 뺐습니다.',
             '작업을 멈추는 도구는 리비전 없이 부를 수 있습니다. [연결과 복구](ai-tools.md)', ''
             ] if korean else ['# Tools by feature', '',
             f'This reference describes the v_ase {__version__} tool catalog.',
             'See [scene workflows](ai-scene.md) for compact inspection and visual edits.', '',
             'The catalog below is generated from the same schemas used by MCP and native',
             'function tools. Inputs use snake_case. Lengths default to Å and angles to',
             'degrees. Atom and frame indices start at zero. RDF frame ranges and MSD',
             'fit points start at one and include both endpoints. Tool discovery provides',
             'complete nested types, bounds and conditions.', '',
             '```{contents} On this page', ':local:', ':depth: 1', '```', '',
             'Ordinary editing tools also require `expected_document_id` and',
             '`expected_revision`; these guards, optional `request_id` and `response_profile` are',
             'omitted from the tables for readability. Interrupt controls may omit the',
             'revision. See [connection and recovery](ai-tools.md#read-edit-verify).', '']
    for group, specs in groups.items():
        lines += ['## ' + (KOREAN[group] if korean else group), '', '```{list-table}', ':header-rows: 1',
                  ':widths: 45 55', '', '* - 도구' if korean else '* - Tool', '  - 하는 일 (원문)' if korean else '  - Purpose']
        for spec in specs:
            text = re.sub(r'^\S+\. Mode: [^.]+\. ', '', spec.description).replace('|', '\\|').replace('\n', ' ').strip()
            if len(text) > 240:
                text = text[:235].rsplit(' ', 1)[0] + '…'
            lines += [f'* - `{spec.name}`', f'  - {text}']
        lines += ['```', '']
    return '\n'.join(lines)


if __name__ == '__main__':
    for target, korean in ((ROOT / 'docs/ai-tools-reference.md', False), (ROOT / 'docs/ko/ai-tools-reference.md', True)):
        content = render(korean)
        if '--check' in sys.argv:
            if not target.exists() or target.read_text(encoding='utf-8') != content:
                raise SystemExit('Run python scripts/generate_ai_tool_reference.py')
        else:
            target.write_text(content, encoding='utf-8')
