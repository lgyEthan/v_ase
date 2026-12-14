# Illustrated tutorials

<div class="lesson-tools" data-ko="화면으로 따라 하는 튜토리얼"></div>

::::{container} lesson-en

Open **Tutorial** in the desktop app. Pick a category along the bottom, then
try an action or select **Show me** to watch it. Each of the 65 steps
pairs the starting view with the result. Select a picture to enlarge it.
The screenshots and shortcuts were recorded on macOS.

Use **Next** to skip a step. The × minimizes the instructions in the lower left
until the next step. **Exit tutorial** ends the session.

:::{rubric} Basics
:::

1. [View & camera](tutorials/view.md). Rotate, zoom and pan. Look along Cartesian axes and cell vectors.
2. [Atom appearance & labels](tutorials/appearance.md). Select atoms on the substrate, assign a label and adjust the atom size and material.
3. [Edit structure: move, rotate, scale](tutorials/edit.md). Move the top ring with G, use axis locks and rotate about a chosen center.
4. [Files, tabs & playback](tutorials/open.md). Open structures, play a movie and copy a chosen frame to its own tab.
5. [Lighting, rendering & saving](tutorials/export.md). Aim the sun, choose a fixed or viewport-following camera and save an image.

:::{rubric} Advanced
:::

6. [Bonds](tutorials/bonds.md). Display bonds and adjust their appearance.
7. [Supercell & replica selection](tutorials/supercell.md). Set all three repeat counts and inspect a periodic copy.
8. [Several structures in one viewport](tutorials/overlay.md). Bring a second structure into the viewport and control its visibility.
9. [RDF graph](tutorials/rdf.md). Plot a radial distribution and move its graph.
10. [Planar average of a grid](tutorials/planar.md). Check a height in a planar average against the same plane in 3D.
11. [Charge density difference](tutorials/cdd.md). Load three CHGCAR files, combine the grids and cut through the signed result.
12. [Place atoms and molecules in a cell](tutorials/create.md). Compare whole-cell placement with Allow and Reject regions. Review repulsion and its separate timeline.
13. [Displacements between frames](tutorials/displacement.md). Follow the contraction of C₆₀ relative to a reference frame.
14. [Distances, angles & dihedrals](tutorials/measure.md). Select atoms in order and read an angle, a dihedral and longer paths.
15. [Prepare an initial path for NEB](tutorials/path.md). Load optimized endpoints, interpolate intermediate frames and trim a range.

:::{rubric} Two surface calculations
:::

- [Charge density difference for CO on Cu](charge-density-difference.md).
  Import three grids, check both signs and trace the Cu–C–O axis in a 2D slice.
- [Work function of Cu(111)](work-function.md).
  Probe the LOCPOT profile, compare the two surfaces and practice the subtraction.

::::

::::{container} lesson-ko

데스크톱 앱에서 **튜토리얼**을 열고 아래쪽 진행 막대에서 원하는 주제를 고르세요.
직접 조작하거나 **시연 보기**를 눌러 동작을 확인할 수 있습니다.
총 65단계의 시작 화면과 완료 화면을 나란히 실었습니다. 사진을 누르면 크게 볼 수 있습니다.
화면과 단축키는 macOS 기준입니다.

**다음**을 누르면 현재 단계를 건너뜁니다. ×를 누르면 안내창이 왼쪽 아래로 접혔다가
다음 단계에서 다시 열립니다. 실습을 마치려면 **튜토리얼 종료**를 누르세요.

:::{rubric} 기본 조작
:::

1. [보기와 카메라](tutorials/view.md)에서 구조를 돌리고 확대하거나 화면을 이동합니다. 좌표축과 셀 벡터를 따라 구조를 봅니다.
2. [원자 모양과 레이블](tutorials/appearance.md)에서 기판의 원자를 선택해 이름을 붙이고 크기와 재질을 바꿉니다.
3. [구조 편집](tutorials/edit.md)에서 위쪽 고리를 G 키로 옮깁니다. 이동할 축을 제한하고 원하는 지점을 중심으로 회전합니다.
4. [파일 열기와 탭, 재생](tutorials/open.md)에서 궤적을 재생하고 원하는 프레임을 새 탭에 복사합니다.
5. [조명, 렌더링, 저장](tutorials/export.md)에서 광원의 방향과 카메라를 맞추고 이미지를 저장합니다.

:::{rubric} 심화 실습
:::

6. [결합](tutorials/bonds.md)을 표시하고 결합선의 모양을 바꿉니다.
7. [슈퍼셀과 복제본 선택](tutorials/supercell.md)에서 세 방향의 반복 횟수를 정하고 주기적으로 복제된 원자를 살펴봅니다.
8. [한 뷰포트에 여러 구조](tutorials/overlay.md)를 겹쳐 놓고 두 번째 구조를 숨기거나 다시 표시합니다.
9. [RDF 그래프](tutorials/rdf.md)로 방사 분포 함수를 그린 뒤 그래프의 위치를 바꿉니다.
10. [격자 데이터의 평면 평균](tutorials/planar.md)에서 그래프의 한 점이 3차원 구조의 어느 높이에 해당하는지 확인합니다.
11. [전하 밀도 차이](tutorials/cdd.md)에서 CHGCAR 세 개를 불러와 전자 밀도의 차이를 구하고 단면에서 증감 영역을 비교합니다.
12. [셀 안에 원자와 분자 배치하기](tutorials/create.md)에서 허용·제외 영역을 설정하고 반발력에 따라 원자가 이동하는 과정을 재생합니다.
13. [프레임 간 변위 분석](tutorials/displacement.md)에서 기준 프레임과 비교하며 C₆₀가 수축하는 방향을 확인합니다.
14. [거리와 각도, 이면각 측정](tutorials/measure.md)에서 원자를 순서대로 선택하고 여러 결합을 잇는 경로의 길이도 확인합니다.
15. [NEB 초기 경로 준비하기](tutorials/path.md)에서 최적화한 시작·끝 구조를 불러와 중간 구조를 보간하고 필요한 구간을 남깁니다.

:::{rubric} 표면 계산 예제
:::

- [Cu 표면에 흡착한 CO의 전하 밀도 차이](charge-density-difference-ko.md)에서 세 격자를 불러와 전자 밀도가 늘고 줄어든 곳을 찾고 Cu–C–O 축을 지나는 단면을 그립니다.
- [Cu(111) 일함수](work-function-ko.md)에서 LOCPOT 그래프를 움직여 양쪽 진공 준위를 비교하고 일함수를 계산해 봅니다.

::::

```{toctree}
:maxdepth: 1
:hidden:

tutorials/view
tutorials/appearance
tutorials/edit
tutorials/open
tutorials/export
tutorials/bonds
tutorials/supercell
tutorials/overlay
tutorials/rdf
tutorials/planar
tutorials/cdd
tutorials/create
tutorials/displacement
tutorials/measure
tutorials/path
```
