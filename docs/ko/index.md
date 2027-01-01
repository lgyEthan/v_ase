# v_ase 사용 설명서

구조 파일을 열어 결합 길이를 재고, 트래젝토리에서 원자를 따라가 보세요.
이 설명서는 **v_ase 0.6.9**를 다룹니다.

```{raw} html
<form class="feature-search" action="features.html" role="search">
  <input type="search" name="q" aria-label="하고 싶은 일 찾기" placeholder="무엇을 하고 싶으세요? 예: 슈퍼셀, RDF, CHGCAR">
  <button>찾기</button>
</form>
```

::::{container} start-paths

:::{container}

```{rubric} 처음이라면
```

1. [데스크톱 앱](desktop.md)이나 [Python 패키지](installation.md) 설치하기
2. [에탄의 결합 길이 재 보기](quickstart.md)
3. [그림을 보며 실습하기](tutorial.md)

:::

:::{container}

```{rubric} 찾는 기능이 있다면
```

- [메뉴와 단축키로 정리한 전체 기능](features.md)
- [지원하는 파일 형식](formats.md)
- [단축키](shortcuts.md)

:::

:::{container}

```{rubric} 논문이나 자동화에 쓴다면
```

- [계산식과 매개변수](methods.md)
- [단위와 계산 규약](calculation-conventions.md)
- [Python](python-api.md) · [명령줄](cli-reference.md) · [AI 에이전트](ai-agents.md)

:::

::::

```{vase-demo} logo
:alt: 돌려 볼 수 있는 v_ase 성
:fallback: ../assets/v_ase-castle.png
:height: 460
:caption: 끌면 성이 돌아가고 스크롤하면 확대됩니다. 깃발은 Pause flag로 멈출 수 있습니다.
```

(find-a-feature)=

## 하고 싶은 일로 찾기

| 하고 싶은 일 | 안내 |
| --- | --- |
| 구조나 트래젝토리 열기 | [파일 열기](data-input.md) · [LAMMPS](lammps.md) · [트래젝토리 재생](trajectories.md) |
| 원자를 선택하고 측정하기 | [선택과 측정](selection.md) |
| 색, 크기, 결합선 바꾸기 | [원자 모양](appearance.md) · [물성 값으로 색 입히기](scalar-colors.md) · [결합](bonds.md) · [다면체](polyhedra.md) |
| 구조를 만들거나 고치기 | [만들기](build-atoms.md) · [이동](move.md) · [회전](rotate.md) · [셀 채우기](atomic-distributions.md) |
| 원자를 고정하고 최적화하기 | [구속 조건](constraints.md) · [구조 최적화](relaxation.md) |
| 셀과 계면 다루기 | [셀과 슈퍼셀](cell-tools.md) · [두 격자 맞추기](commensurate.md) |
| 시뮬레이션 분석하기 | [RDF](rdf.md) · [MSD와 확산계수](diffusion.md) · [국소 결정성](crystallinity.md) · [NEB](data-input.md) |
| VASP, Cube 격자 데이터 보기 | [전하 밀도 차이](charge-density-difference.md) · [일함수](work-function.md) · [Isosurface](isosurfaces.md) · [2D 단면](field-planes.md) |
| 그림이나 동영상 만들기 | [이미지](render-images.md) · [동영상과 GIF](export-video.md) · [Blender](export-structures.md) |
| 저장하고 공유하기 | [프로젝트와 HTML](save-projects.md) |

문제가 생겼다면 [문제 해결](troubleshooting.md)을 보세요.

```{toctree}
:caption: 시작하기
:maxdepth: 1
:hidden:

Python 패키지 설치 <installation>
데스크톱 앱 설치 <desktop>
첫 단계 <quickstart>
화면 둘러보기 <workspace>
그림으로 따라 하는 실습 <tutorial>
작업 예제 <worked-examples>
예제 파일 <example-inputs>
```

```{toctree}
:caption: 기능 찾기
:maxdepth: 1
:hidden:

전체 기능 <features>
키보드와 마우스 <shortcuts>
문제 해결 <troubleshooting>
```

```{toctree}
:caption: 열고 살펴보기
:maxdepth: 1
:hidden:

파일 열기 <data-input>
지원하는 파일 형식 <formats>
LAMMPS 파일 <lammps>
선택과 측정 <selection>
트래젝토리 재생 <trajectories>
```

```{toctree}
:caption: 모양
:maxdepth: 1
:hidden:

원자 모양 <appearance>
물성 값으로 색 입히기 <scalar-colors>
물성 값으로 크기 바꾸기 <property-radius>
결합 <bonds>
배위 다면체 <polyhedra>
물 표면 <water-surface>
변위와 힘 화살표 <vectors>
카메라와 조명 <camera>
```

```{toctree}
:caption: 만들고 편집하기
:maxdepth: 1
:hidden:

원자 추가, 복사, 삭제 <build-atoms>
셀에 원자 채우기 <atomic-distributions>
원자를 놓을 영역 정하기 <insertion-regions>
분자 넣기 <molecules>
원자 이동 <move>
원자 회전 <rotate>
원자 간격 조절 <scale>
구속 조건 <constraints>
구조 최적화 <relaxation>
```

```{toctree}
:caption: 셀과 계면
:maxdepth: 1
:hidden:

셀과 슈퍼셀 <cell-tools>
두 격자 맞추기 <commensurate>
레지스트리 맵과 층 이동 <registry>
비틀림 각도와 공통 셀 <unit_cell_aware_rotate>
격자 맞춤의 원리 <commensurate_validation>
```

```{toctree}
:caption: 분석
:maxdepth: 1
:hidden:

RDF와 배위수 <rdf>
MSD와 확산계수 <diffusion>
국소 결정성 <crystallinity>
```

```{toctree}
:caption: 볼륨 데이터
:maxdepth: 1
:hidden:

격자 데이터 가져오기와 합치기 <field-processing>
Isosurface <isosurfaces>
2D 단면 <field-planes>
전하 밀도 차이 <charge-density-difference>
일함수 <work-function>
```

```{toctree}
:caption: 저장과 내보내기
:maxdepth: 1
:hidden:

프로젝트 저장과 공유 <save-projects>
이미지 저장 <render-images>
동영상과 GIF <export-video>
구조 파일과 3D 장면 <export-structures>
계산 노드에서 렌더링 <server-rendering>
모델이 만든 구조 그리기 <model-output-figures>
```

```{toctree}
:caption: AI와 스크립트
:maxdepth: 1
:hidden:

AI 에이전트 연결 <agent-setup>
AI 에이전트와 작업하기 <ai-agents>
AI 장면 도구 <ai-scene>
ChatGPT <chatgpt-local>
Python <python-api>
명령줄 <cli-reference>
Jupyter와 원격 파일 <notebooks-remote>
API 참고 <api>
```

```{toctree}
:caption: 계산 방법과 한계
:maxdepth: 1
:hidden:

계산식과 매개변수 <methods>
단위와 계산 규약 <calculation-conventions>
결과를 보고할 때 <scientific-validation>
큰 구조와 격자 다루기 <performance>
```
