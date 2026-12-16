# Illustrated tutorials

<div class="lesson-tools" data-ko="구조별 실습 안내"></div>

::::{container} lesson-en

Open **Tutorial** in the desktop app and pick a number along the bottom.
Each lesson loads its own examples, so you can go straight to the structure
or calculation you need. Click a screenshot to read the settings at full size.
The screenshots show the macOS shortcuts.

If you lose track of the pointer, choose **Show me** to replay the action.
**Next** skips ahead. To see more of the structure, click **×** to tuck the
instructions away until the next step. **Exit tutorial** closes the session.

:::{rubric} Basics
:::

1. [View Cu₂O on Cu(111) from the side](tutorials/view.md) and along a lattice vector.
2. [Give the substrate its own label](tutorials/appearance.md) to distinguish its Cu atoms from those in the oxide.
3. [Rotate a ferrocene ring](tutorials/edit.md) about its center, then about the iron atom.
4. [Open eight XYZ files as one trajectory](tutorials/open.md) and copy a C₆₀ frame to a new tab.
5. [Light and frame a surface](tutorials/export.md) for a figure. Check the camera position from outside the frame.

:::{rubric} Advanced
:::

6. [Show the Cu–O bonds](tutorials/bonds.md) and hide contacts between Cu atoms.
7. [Repeat a cell](tutorials/supercell.md) and see which copies respond when you select an atom.
8. [Overlay CO on Cu(111)](tutorials/overlay.md) to check the adsorption site.
9. [Plot the radial distribution function](tutorials/rdf.md) of a Cu–Zr glass and locate the first peak.
10. [Attach a LAMMPS data file](tutorials/lammps.md) and compare the pair curves for two oxygen types.
11. [Read a planar average](tutorials/planar.md) and find the corresponding height in the cell.
12. [Map the charge density difference](tutorials/cdd.md) in a slice through CO and the surface.
13. [Place water in a cell](tutorials/create.md), then use **Allow** and **Reject** to place oxygen over part of a slab.
14. [Compare two reference frames](tutorials/displacement.md) for the motion of carbon atoms as C₆₀ contracts.
15. [Trace chloride diffusion in molten NaCl](tutorials/msd.md) and test how much the fit depends on the time interval.
16. [Measure a bond angle and a dihedral](tutorials/measure.md) along one ring of ferrocene.
17. [Build an initial NEB path](tutorials/path.md) from two relaxed structures in a blank tab. Follow the Cu atom between adsorption sites.
18. [Watch the Cu interface move](tutorials/crystallinity.md) · 40 ps of Cu under EMT

:::{rubric} Surface calculations with VASP files
:::

- [CO on Cu](charge-density-difference.md) — Which three CHGCAR files do you need, and what do the two signs of Δn mean?
- [Cu(111) work function](work-function.md) — Find the vacuum level on each side of the slab and subtract the Fermi energy.

::::

::::{container} lesson-ko

데스크톱 앱에서 **튜토리얼**을 열고 아래쪽 번호를 고르세요.
각 실습에 필요한 예제 파일이 함께 열리니 관심 있는 주제부터 시작해도 됩니다.
그림을 누르면 설정값을 크게 볼 수 있습니다. 단축키는 macOS 기준입니다.

어디를 눌러야 할지 헷갈리면 **시연 보기**를 눌러 마우스 움직임을 따라가 보세요.
안내창이 구조를 가리면 **×** 버튼을 눌러 잠시 접어 두세요. 다음 단계에서 다시 열립니다.
단계를 건너뛰려면 **다음**, 실습을 마치려면 **튜토리얼 종료**를 누르세요.

:::{rubric} 기본 조작
:::

1. [Cu(111) 위의 Cu₂O를 옆에서 보기](tutorials/view.md) · 좌표축과 격자 벡터를 따라 시점 바꾸기
2. [기판의 Cu에만 이름 붙이기](tutorials/appearance.md) · 산화물의 Cu와 구분하기
3. [페로센 고리 돌리기](tutorials/edit.md) · 고리 중심과 Fe를 기준으로 돌렸을 때의 차이
4. [XYZ 파일 여덟 개를 한 궤적으로 열기](tutorials/open.md) · C₆₀ 한 프레임을 새 탭으로 복사하기
5. [표면 구조를 그림으로 저장하기](tutorials/export.md) · 빛의 방향을 정하고 카메라 밖에서 구도 확인하기

:::{rubric} 심화 실습
:::

6. [Cu–O 결합만 보기](tutorials/bonds.md) · Cu–Cu 결합선 숨기기
7. [셀을 반복해 supercell 만들기](tutorials/supercell.md) · 원자 하나를 선택했을 때 함께 선택되는 자리 확인하기
8. [Cu(111)에 CO 겹쳐 보기](tutorials/overlay.md) · overlay로 흡착 자리 찾기
9. [Cu–Zr 금속 유리의 RDF 그리기](tutorials/rdf.md) · 첫 번째 피크 읽기
10. [LAMMPS data 연결하기](tutorials/lammps.md) · 질량이 다른 산소 두 종류의 쌍별 RDF 비교하기
11. [LOCPOT의 평면 평균 구하기](tutorials/planar.md) · 그래프에서 짚은 높이를 구조에서 찾기
12. [전하 밀도 차이(CDD) 그리기](tutorials/cdd.md) · CO와 표면을 지나는 단면에서 전자 밀도의 증감 비교하기
13. [셀 안에 물 분자 넣기](tutorials/create.md) · Cu 표면에서는 Allow와 Reject로 산소를 놓을 영역 정하기
14. [C₆₀가 수축할 때 탄소의 변위 재기](tutorials/displacement.md) · 직전 프레임과 첫 프레임을 각각 기준으로 비교하기
15. [용융 NaCl에서 염화 이온의 확산 추적하기](tutorials/msd.md) · 피팅 구간에 따라 확산계수가 얼마나 달라지는지 확인하기
16. [페로센의 결합각과 이면각 재기](tutorials/measure.md) · 고리를 따라 탄소 원자 짚기
17. [NEB 초기 경로 만들기](tutorials/path.md) · 빈 탭에 최적화한 두 구조를 열고 Cu가 이웃 자리로 이동하는 경로 보간하기
18. [Cu 용융 과정 따라가기](tutorials/crystallinity.md) · 40 ps 동안의 원자별 배향 질서와 평균 비교하기

:::{rubric} VASP 파일로 따라 하는 표면 계산
:::

- [Cu에 흡착한 CO의 전하 밀도 차이](charge-density-difference-ko.md)를 구하려면 어떤 CHGCAR 파일 세 개가 필요할까요? Δn의 부호를 따라 전자가 모인 곳과 빠져나간 곳을 찾습니다.
- [Cu(111)의 일함수](work-function-ko.md)를 구할 때는 slab 양쪽의 진공 준위를 따로 읽습니다. 각 값에서 페르미 에너지를 빼고 두 면의 결과를 비교해 보세요.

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
tutorials/lammps
tutorials/planar
tutorials/cdd
tutorials/create
tutorials/displacement
tutorials/msd
tutorials/measure
tutorials/path
tutorials/crystallinity
```
