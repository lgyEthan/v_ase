# 예제 파일

아래에서 예제를 골라 v_ase로 여세요. 안내 링크를 누르면 그 구조로 따라 할 단계가
나옵니다. 원자 인덱스는 **0**부터 시작하며 내려받은 파일의 순서를 따릅니다.

| 예제 | 입력 파일 | 그림 안내 |
| --- | --- | --- |
| 루틸 IrO2 | {download}`IrO2_polyhedra.extxyz <../assets/examples/IrO2_polyhedra.extxyz>` | [다면체](polyhedra.md) |
| 입방정 SrTiO3 | {download}`SrTiO3_polyhedra.traj <../assets/examples/SrTiO3_polyhedra.traj>` | [다면체](polyhedra.md) |
| 용융 NaCl의 염화 이온 확산 | [molten-NaCl.traj](../assets/examples/molten-NaCl.traj) | [MSD 실습](tutorials/msd.md), [피팅과 시뮬레이션 입력](diffusion.md) |
| 페로센 | {download}`ferrocene.traj <../assets/examples/ferrocene.traj>` | [회전](rotate.md), [간격 조절](scale.md) |
| 탄소 나노튜브 속 Li | {download}`fixedline.traj <../assets/examples/fixedline.traj>` | [이동](move.md) |
| Cu(111) 위의 Li | {download}`fixedplane.traj <../assets/examples/fixedplane.traj>` | [구속 조건](constraints.md) |
| 표면 C–O 거리 구속 | {download}`hookean.traj <../assets/examples/hookean.traj>` | [Hookean 예제](constraints.md) |
| 포스포린 시트 | {download}`phosphorene_nanosheet.extxyz <../assets/examples/phosphorene_nanosheet.extxyz>` | [조금씩 비틀기](rotate.md) |
| Cu5O4 표면 | {download}`cu5o4-labeled.extxyz <../assets/examples/cu5o4-labeled.extxyz>` · {download}`그룹 인덱스 <../assets/examples/cu5o4-groups.json>` | [원자 모양](appearance.md) |
| 산화물/지지체 계면 | {download}`cu2o111_on_cu111_pairwise_bonds.extxyz <../assets/examples/cu2o111_on_cu111_pairwise_bonds.extxyz>` | [결합](bonds.md) |
| 그래핀/hBN | {download}`graphene_hbn_commensurate.traj <../assets/examples/graphene_hbn_commensurate.traj>` | [셀 도구](cell-tools.md), [레지스트리](registry.md) |
| 그래핀/MoS2 | {download}`호스트 <../assets/examples/graphene_host.extxyz>` · {download}`게스트 <../assets/examples/mos2_guest.extxyz>` | [정합 셀](commensurate.md) |
| 에탄 | {download}`ethane_measurement.cif <../assets/examples/ethane_measurement.cif>` | [선택과 측정](selection.md) |
| Cu 표면에 저장된 힘 | {download}`stored-forces.extxyz <../assets/examples/stored-forces.extxyz>` | [벡터](vectors.md), [물성 값으로 색 입히기](scalar-colors.md) |
| Cu–Zr 쌍 통계 | {download}`cuzr-rdf.extxyz <../assets/examples/cuzr-rdf.extxyz>` | [RDF](rdf.md) |
| 해석식으로 만든 그래핀 격자 데이터 | {download}`graphene-pi.cube <../assets/examples/graphene-pi.cube>` | [Isosurface](isosurfaces.md), [단면](field-planes.md) |
| 원자가 빽빽한 C60 | {download}`crowded_c60_relaxation.traj <../assets/examples/crowded_c60_relaxation.traj>` | [트래젝토리](trajectories.md), [구조 최적화](relaxation.md) |
| 원자를 넣을 Cu(111) 호스트 | {download}`cu111_oxygen_add_atoms.extxyz <../assets/examples/cu111_oxygen_add_atoms.extxyz>` | [원자를 놓을 영역 정하기](insertion-regions.md) |
| 용매를 넣을 산화 그래핀 호스트 | {download}`layered_water_channel.extxyz <../assets/examples/layered_water_channel.extxyz>` | [분자 넣기](molecules.md) |

## 출처와 한계

* [용융 NaCl](diffusion.md)은 이온 512개가 든 주기 셀을 한 번 계산한 결과입니다. 입력
  조건은 LAMMPS 22 Jul 2025 Update 4, 랭크 1개, 속도 시드 20271215, 1.50 g/cm³, 1 fs
  간격입니다. 20 ps NVE 기록의 평균은 약 1205 K, 2308 atm입니다. 염화 이온의 피팅 구간을
  1–10 ps에서 5–15 ps로 바꾸면 $D$가 $10^{-5}$ cm²/s 단위로 7.70986에서 7.64394로
  달라집니다. 두 값은 서로 상관된 추정값입니다. 이 결과만으로 신뢰 구간을 정하거나 상압
  실험과 일치한다고 말할 수 없습니다.
* [Cu–EMT 대조 계산](crystallinity.md)은 고체와 액체를 짝지어 세 번 준비했습니다. 튜토리얼에
  쓰는 41프레임 계면 트래젝토리는 이와 별개의 예제입니다. 시드 109, 127, 143에서 이웃
  12개로 평균한 점수는 고체가 0.45666–0.45764, 액체가 0.15531–0.15610입니다. 이 범위는
  [대조 계산 표](crystallinity.md)에 있는 시드별 평균 세 개의 최솟값과 최댓값입니다. 평균
  하나에는 원자 1,024개의 91프레임이 들어갑니다. 원자와 프레임의 조합으로 센 점수
  93,184개는 서로 상관되어 있습니다. 계산 사이의 편차를 알려 주는 표본은 짝지은 세 쌍뿐입니다.
* [CO/Cu 학습용 격자](charge-density-difference.md)는 `CO-on-Cu.vase`에 저장된 고정 좌표와
  격자 세 개로 다시 만들었습니다. 함께 제공하는 ZIP에는 PAW augmentation 기록과 POTCAR가
  없습니다. 뺄셈과 단위를 확인하는 데 쓰세요. DFT 계산을 이어 가거나 독립적으로 재현하려면
  원래 전자 구조 계산의 입력과 로그가 필요합니다. v_ase 라이선스는 소프트웨어에만
  적용됩니다. 계산 입력을 재배포하려면 먼저 저자에게 문의하세요.
* [Cu(111) slab](work-function.md)에는 LOCPOT, POSCAR, INCAR, KPOINTS, OSZICAR가 있습니다.
  퍼텐셜 분포로 평면 평균의 수치를 점검할 수 있습니다. 일함수를 보고하려면 같은 계산에서
  페르미 에너지를 구하세요.

## 내려받은 파일 열기

파일을 저장한 폴더에서 실행하세요.

```bash
v_ase gui ferrocene.traj
```

구조를 고치려면 GUI에서 **구조 편집**으로 바꾸거나, 처음부터 편집 모드로 여세요.

```bash
v_ase gui ferrocene.traj --interactive
```

ASE `.traj`에는 지원하는 구속 조건과 저장된 계산 결과가 남습니다. Extended XYZ에는 그림
안내에서 쓰는 사용자 레이블 배열이 남습니다. 모양을 꾸민 뒤에는 `.vase`로 저장해야 장면
전체가 보존됩니다.

## 예제로 알 수 있는 것

그림은 시각화와 구조 조작 방법을 보여 줍니다. 그래핀 격자 데이터와 탐침 힘
트래젝토리는 해석식으로 만든 예제이며 DFT 결과가 아닙니다. Cu–Zr 입력은 정해진 시드로
만든 강체 구 분포이며 평형 상태의 유리가 아닙니다. 반발력 최적화는 좌표를 다듬을 뿐,
물질의 안정성을 보여 주지는 않습니다. 문헌에서 가져온 예제의 출처는
[작업 예제](worked-examples.md)에 적혀 있습니다.

완성된 그림을 만드는 예제는 [프로젝트 저장과 공유](save-projects.md)에서 따라 해 보세요.
