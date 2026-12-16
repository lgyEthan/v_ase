# LAMMPS 궤적의 원소와 단위 확인하기

[English](lammps.md) · [화면으로 따라 하기](tutorials/lammps.md) · [RDF 계산식](rdf-ko.md)

처음에는 파일 하나만 열어 보세요. 숫자 type만 있는 dump도 재생할 수 있습니다. 원자 사이의 거리를 Å로 읽으려면 계산에 쓴 단위가 필요합니다. 특정 원소의 이웃을 세려면 그 원소가 어떤 type에 해당하는지도 알아야 합니다.

## 재생 중에 설정 다시 열기

아래는 일반 작업 창의 폭을 1,100픽셀로 줄인 모습입니다. 화면 아래에 원소와 단위 중 어떤 정보가 빠졌는지 표시됩니다. **Dismiss**로 안내를 닫아도 프레임 번호 옆 **LAMMPS…**에서 다시 설정할 수 있습니다. **Cancel**을 누르면 바꾸기 전 상태가 유지됩니다.

![작은 창에서도 타임라인 위에 보이는 설정과 닫기 버튼](assets/examples/lammpstrj/notice.png)

## 질량이 다른 산소 두 종류 구분하기

[궤적](assets/examples/lammpstrj/sample.lammpstrj), [data 파일](assets/examples/lammpstrj/system.data), [입력 파일](assets/examples/lammpstrj/example.in)을 같은 폴더에 두세요. 두 부분 격자로 구성한 예제입니다. 한 변이 12 Å에서 12.9 Å까지 늘어나는 동안 11개 프레임을 저장했습니다. Si 64개와 O 64개가 있습니다. 그중 산소 16개의 질량을 의도적으로 500 u로 바꿨습니다. 상호작용을 끈 검산용 구조라서 여기서 얻은 피크를 실제 산화물의 결합 길이로 해석할 수는 없습니다.

1. **Dump 열기**. 빈 창에 `sample.lammpstrj`를 끌어오세요. Frames는 `:`, Unit style은 Read from file로 두고 View를 고릅니다. 재생하면 숫자 1, 2, 3으로 표시되는 원자가 보입니다. 파일에 원소 정보가 없어 type ID를 그대로 쓴 것입니다.
2. **단위 지정**. 입력 파일 첫 줄에 `units metal`이 있습니다. Analyze → Distributions에서 metal을 고르고 Apply를 누르세요. 그 자리에서 전체 RDF를 계산할 수 있습니다. real과 metal은 길이가 같아도 힘과 시간의 단위가 다릅니다.
3. **Data 파일 연결**. 같은 탭에 `system.data`를 놓고 Attach LAMMPS data를 선택하세요. 처음부터 두 파일을 함께 놓거나 Open File에서 Browse로 고를 수도 있습니다. 각각의 구조를 따로 보려면 Separate tabs를 쓰세요.
4. **ID와 원소 비교**. 128개 ID가 모두 맞는지 확인하세요. Masses의 주석에 따르면 type 2와 3은 모두 산소입니다. 예를 들어 Label을 `O_light`와 `O_heavy`로 구분하면 원본 type을 바꾸지 않고 두 집단을 따로 볼 수 있습니다.
   - **질량 확인**. Type 3의 500 u는 그대로 두세요. 오른쪽 ASE 값은 비교용입니다. 시뮬레이션 질량을 교체할 때만 Reset to ASE mass를 누르세요. 동위원소나 질량을 조정한 계산도 같은 방식으로 다룹니다.
   - **전체 적용**. 원자 질량과 type을 선택하고 Apply를 누르세요. 뒤쪽 프레임을 열면 셀이 여전히 커지는 것을 볼 수 있습니다. 타임라인 옆 LAMMPS…에서 파일을 바꾸거나 연결을 해제할 수 있습니다. Restore settings는 적용 전 수정 내용을 되돌립니다. 적용한 뒤에는 Undo 한 번으로 복원합니다. 연결 정보까지 보관하려면 `.vase`로 저장하세요.
5. **부분 RDF 비교**. Atom type, All frames, LAMMPS · finite N, All pairs를 고르고 배위수를 켜세요. 아래 기준 계산은 5.79 Å, 58 bins를 사용합니다. 1|2와 1|3을 비교해 보세요. Element로 바꾸면 두 종류의 산소가 합쳐집니다.
6. **내보내기**. 그래프에서 다운로드 아이콘을 누르세요. CSV에서 RDF의 거리는 구간 중앙, 누적 배위수의 거리는 `r_outer`입니다. [재계산용 입력](assets/examples/lammpstrj/rerun.in)과 [기준 출력](assets/examples/lammpstrj/rdf.dat)을 함께 제공합니다.

## 두 파일이 일치하지 않을 때

원자 개수가 같아도 ID가 다르면 전하나 분자 ID, 결합을 행 순서대로 복사하면 안 됩니다. ID가 없는 파일에서는 type이 일치할 때 원소와 질량만 연결할 수 있습니다. 반응 중에 type이 바뀌거나 원자가 생기고 사라지면 Edit로 여세요. View에서는 파일 안의 위치를 기록해 두고 필요한 프레임을 읽습니다. ID를 대조할 때는 전체 파일을 한 번 훑을 수 있습니다. 독립적인 프로젝트 저장이나 Edit 전환에는 궤적 전체를 담을 메모리가 필요할 수 있습니다.

- 좌표, 셀, 원점, PBC, 시간은 각 dump 프레임에서 가져옵니다. 전하, 질량, 분자 ID도 프레임에 기록된 값이 우선입니다. 직접 입력한 질량은 해당 type 전체에 적용됩니다.
- 원소는 직접 지정한 값, dump의 element, Atom Type Labels의 명확한 원소 기호, Masses의 원소 주석, 지원하는 포텐셜의 원소 순서, 물리 단위가 확인된 질량 추정 순으로 검토합니다. 근거가 없으면 X로 남습니다. `OW`, `CA`, `C_sp2`는 힘장에 따라 뜻이 달라질 수 있습니다.
- 초기 결합 정보는 원자 ID로 보관합니다. 화면에서 거리에 따라 그리는 결합과 별개입니다. 반응계에서는 초기 결합이 끝까지 유지되는지 확인하세요.
- 연결 가능한 atom style은 atomic, charge, molecular, bond, angle, full입니다. 열이 여섯 개라면 charge와 molecular를 구분하기 어려울 수 있습니다. 입력 파일의 atom_style을 확인하세요.
- Read input은 단순한 선언문만 읽습니다. 입력 파일을 실행하거나 read_data가 가리키는 파일을 따라가지 않습니다. 변수, include, shell, hybrid 조합이 있으면 직접 설정하세요.

## 좌표와 물리량은 어떻게 변환하나요?

셀 벡터를 행으로 쌓은 행렬을 $H$, 셀 원점을 $\mathbf o$, 분율 좌표를 $\mathbf s$라 하면 실제 좌표는 $\mathbf r=\mathbf o+\mathbf sH$입니다. 경계를 풀어 저장한 분율 좌표는 0과 1 사이를 벗어날 수 있습니다. 기울어진 셀의 바깥 경계와 셀 원점은 다릅니다. 예를 들어 restricted triclinic 셀의 x 원점은 하한에서 $\min(0,xy,xz,xy+xz)$를 뺀 값입니다. [dump 형식](https://docs.lammps.org/dump.html)과 [시간 및 단위 출력](https://docs.lammps.org/dump_modify.html)을 참고하세요.

물리량마다 원본 값에 해당 환산 계수를 곱합니다. 셀과 원점은 좌표와 같은 비율로 바뀝니다. 에너지 계수를 $c_E$, 길이 계수를 $c_L$이라 하면 힘의 계수는 $c_E/c_L$입니다. real에서는 1 kcal/mol이 입자당 약 0.0433641 eV입니다. metal에서 1 Å/ps는 0.001 Å/fs입니다. electron의 속도 단위는 Bohr/fs입니다. LAMMPS 22 Jul 2025 Update 4에서 힘이 없는 원자에 속도 1을 주면 1 fs 동안 2 Bohr에서 3 Bohr로 이동합니다. 따라서 속도는 약 0.529177 Å/fs입니다. [모든 단위의 대응표](lammps.md#positions-time-and-units)와 [LAMMPS 원문](https://docs.lammps.org/units.html)을 함께 확인하세요.

lj는 축소 단위입니다. $r/\sigma$를 그대로 보고, 길이 $\sigma$, 에너지 $\epsilon$, 질량 $m_0$를 확보하기 전에는 시간 단위 $\tau=\sigma\sqrt{m_0/\epsilon}$를 초로 환산하지 마세요. `ITEM: TIMESTEP`은 스텝 번호입니다. [확산계수](diffusion-ko.md)를 구할 때는 실제 저장 간격이 필요합니다. 사용자가 정의한 숫자 열은 단위를 추정하지 않고 보관합니다.

[read_data](https://docs.lammps.org/read_data.html)와 [atom_style](https://docs.lammps.org/atom_style.html)이 입력 규칙의 기준입니다. [ASE data](https://docs.ase-lib.org/_modules/ase/io/lammpsdata.html)와 [ASE dump](https://docs.ase-lib.org/_modules/ase/io/lammpsrun.html)의 처리 방식도 참고했습니다.
