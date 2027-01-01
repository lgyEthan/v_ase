# Python

Python에서는 ASE 객체, 프레임 시퀀스, 지원하는 파일 경로를 v_ase에 바로 넘길 수 있습니다.
v_ase는 문서를 만들기 전에 넘겨받은 데이터를 복사합니다.

```{contents} 이 페이지의 내용
:local:
:depth: 1
```

## `view()`

```python
from ase.build import molecule
from v_ase import view

# ASE 구조를 열어 살펴봅니다. 브라우저를 닫으면 함수가 끝납니다.
view(molecule("H2O"))
```

먼저 아래의 완성된 예제로 시작하세요. 인수를 찾아볼 수 있도록 전체 시그니처를 이 페이지
끝에 모아 두었습니다. 대부분은 구조만 넘기면 되고, 좌표를 편집할 때 `viz_only=False`를
더하면 됩니다.


같은 공개 객체를 `v_ase`에서도 가져올 수 있습니다. 실제로 쓸 때 로드됩니다.

```python
from v_ase import ASEEditor, view, view_edit, view_file
```

### 넘길 수 있는 입력

`atoms_or_frames_or_path`에는 다음을 넘길 수 있습니다.

- `ase.Atoms` 하나
- 서로 호환되는 `Atoms` 프레임의 시퀀스
- 구조나 트래젝토리 파일의 경로
- `.vase` 또는 프로젝트가 포함된 HTML의 경로
- 지원하는 볼륨 데이터 파일의 경로

v_ase는 원자 배열을 세션으로 복사합니다. 입력에 실제로 계산을 수행하는 ASE 계산기(calculator)가
붙어 있으면 프레임을 불러올 때 에너지와 힘을 요청할 수 있습니다. 계산을 실행하지 않고 보기만
하려면 계산기를 뗀 복사본을 넘기세요. 바로 그 구조에서 얻은 결과를 담은
`SinglePointCalculator`를 붙여도 됩니다.

### 세션과 모드 인수

| 인수 | 의미 |
| --- | --- |
| `viz_only=True` | 대체 계산기 없이 가벼운 보기 모드로 시작 |
| `viz_only=False` | 원자 추가·삭제, 실행 취소, 구속 조건, 구조 최적화를 쓸 수 있는 편집 모드로 시작 |
| `block=True` | 브라우저에서 작업을 마칠 때까지 기다린 뒤 `return_mode`에 따라 반환 |
| `block=False` | `ASEEditor`를 즉시 반환 |
| `close_on_disconnect=True` | 마지막 브라우저 페이지를 닫으면 세션을 끝낼 수 있음 |
| `open_browser=False` | 운영체제의 브라우저를 실행하지 않음. 핸들이나 출력된 URL을 사용 |
| `port=None` | 비어 있는 루프백 포트를 자동으로 선택 |

실행한 뒤에도 위쪽 막대의 보기/편집 스위치로 모드를 바꿀 수 있습니다. 편집으로 들어가면
필요할 때만 읽던 트래젝토리를 메모리에 모두 올린 다음 수정할 수 있게 됩니다.

### 표시 인수

`show_cell`, `show_axes`, `show_bonds`는 처음에 무엇을 보일지 정합니다. 프로젝트나 시각 설정을
복원할 때는 거기에 저장된 값이 일반 기본값보다 우선할 수 있습니다.

`theme="auto"`와 `"system"`은 브라우저나 운영체제의 설정을 따릅니다. `"light"`와 `"dark"`는
처음 화면의 테마를 직접 지정합니다. 그 브라우저에 사용자가 고른 테마가 저장돼 있으면 저장된
테마를 씁니다.

### 구속 조건과 구조 최적화 인수

`respect_constraints=True`이면 위치를 바꿀 때 ASE의 구속 조건 처리를 거칩니다. False로 두어도
구속 조건은 지워지지 않고, 해당 변경에만 적용하지 않습니다. `allow_relax`는 구조 최적화 기능을
쓸 수 있는지 정합니다.

### 반환 형식

`block=True`일 때의 반환값은 다음과 같습니다.

- `return_mode="atoms"`: 독립된 `Atoms` 복사본
- `return_mode="positions"`: 최종 Cartesian 좌표 배열
- `return_mode="none"`: `None`

잘못된 값을 넘기면 세션이 끝난 뒤 `ValueError`가 발생합니다.

### 트래젝토리와 볼륨 데이터 인수

`initial_frame`은 처음에 보일 프레임입니다. `stream_trajectory=True`이면 좌표 전체를 한꺼번에
브라우저에 담지 않고 프레임마다 전송합니다. 보통은 파일 경로를 넘기세요. 인덱스를 쓸지
스트리밍할지는 v_ase가 고릅니다. `trajectory_source`는 이미 만들어 둔 소스 객체를 직접 연결하는
고급 인수입니다.

볼륨 데이터 경로에서 `volumetric_precision`은 `"fp32"`(기본값) 또는 `"fp64"`입니다.
`volumetric_datasets`는 다른 프로그램에 v_ase를 넣을 때 이미 만들어 둔 v_ase 데이터셋을 받습니다.
`initial_design_settings`와 `document_name`으로 처음 시각 상태와 탭 이름을 정합니다.

(to-new-cell)=

## `to_new_cell()`

`to_new_cell(model, decimals=13)`은 셀 벡터 **a**가 +X를 향하고 **b**가 XY 평면에 놓인 새 ASE
`Atoms`를 반환합니다. 원자 좌표도 정렬된 셀을 따라가며, 주기적인 방향에서는 셀 안으로 접힙니다.
셀의 정밀도를 그대로 유지하려면 `decimals=None`을 넘기세요.

```python
from ase import Atoms
from v_ase import to_new_cell

source = Atoms("Si", positions=[[1.0, 0.2, 0.4]],
               cell=[[0, 4, 0], [-3, 1, 0], [0, 1, 5]], pbc=True)
aligned = to_new_cell(source, decimals=None)
```

왼손 좌표계 셀은 반사해서 **c**를 +Z 쪽에 둡니다. 비주기 방향의 **c**가 0이면 0으로 남습니다.
지원하는 구속 조건과 Cartesian 운동량도 함께 변환합니다. 구조가 바뀌면 저장된 계산 결과는
버립니다. 원래 좌표에서 얻은 계산 결과가 필요하면 `source`를 남겨 두세요.

## 편집이 끝날 때까지 기다리기

```python
from ase.build import molecule
from v_ase import view

source = molecule("H2O")
edited = view(source, viz_only=False)

assert edited is not source
print(edited.positions)
```

문서를 닫으면 함수가 끝납니다. 취소하면 처음 문서의 복사본을, 정상적으로 마치면 현재 작업 중인
구조를 반환합니다.

## 기다리지 않고 `ASEEditor` 쓰기

```python
from ase.build import bulk
from v_ase import view

editor = view(bulk("Cu"), block=False, open_browser=False)
print(editor.url)

current = editor.get_atoms()
positions = editor.get_positions()

editor.export_poscar("POSCAR")
editor.export_pickle("atoms.pkl")
editor.close()
```

공개 멤버는 다음과 같습니다.

| 멤버 | 동작 |
| --- | --- |
| `url` | 작업 공간과 문서를 가리키는 전체 루프백 URL |
| `notebook_url` | 노트북 셀 안에 표시할 때 쓰는 보기 주소 |
| `get_atoms()` | 현재 `Atoms`의 독립된 복사본. 닫은 뒤에는 `None` |
| `get_positions()` | 현재 Cartesian 좌표의 독립된 복사본 |
| `set_atoms(atoms)` | 실행 중인 세션의 원자를 바꾸고 실행 취소 기록에 추가 |
| `export_poscar(path)` | 현재 구조를 VASP POSCAR로 저장 |
| `export_pickle(path)` | 현재 구조를 안전한 ASE 교환용 데이터로 저장 |
| `close()` | 문서, 작업 공간, 임시 자원을 정리하고 마지막 사용자라면 서버도 종료 |

`set_atoms()`는 메모리에 올라온 트래젝토리의 현재 프레임을 바꿉니다. 바뀐 구조를 보려면 다른
프레임으로 갔다가 돌아오세요. 편집기에서 실행 취소할 수도 있습니다. 인덱스로 읽는
트래젝토리라면 프레임을 바꾸기 전에 편집 모드로 전환하세요.

`block=False`로 받은 핸들의 세션이 더 필요 없으면 `close()`를 호출하세요. 여러 번 호출해도
괜찮습니다.

## 파일을 여는 간단한 함수

```python
from v_ase import view_file

view_file("trajectory.extxyz")
view_file("project.vase")
```

`view_file()`은 `view()`를 호출하며 같은 방식으로 입력을 읽습니다.

## 이전 코드와 호환되는 편집 함수

```python
from v_ase import view_edit

edited = view_edit(atoms)
```

`view_edit()`는 기존 코드를 위해 남겨 두었으며 `view(atoms, viz_only=False, ...)`와 같습니다.
새 코드에서는 `view()`를 쓰세요. 다른 인수와 함께 모드가 분명히 드러납니다.

## 노트북에 표시하기

Jupyter에서 `notebook=None`은 현재 프로세스의 `%v_ase` 설정과 커널 감지 결과를 따릅니다.
셀 안에 표시하는 방법, 브라우저로 여는 방법, 세션을 정리하는 방법은
[Jupyter와 원격 파일](notebooks-remote.md)을 보세요.

## 레이블

저장용 배열에 직접 접근하지 말고 전용 함수를 쓰세요.

```python
from v_ase.io import atom_labels, set_atom_labels

labels = atom_labels(atoms)
set_atom_labels(atoms, ["Cu_surface", "O_adsorbate", ...])
```

파일에 저장되는 배열 이름은 `v_ase_atom_type`입니다. 전용 함수는 배열 길이를 검사하고
LABEL과 ASE TYPE을 분명히 구분합니다.

## 반발 계산기

```python
from v_ase.calculators import RepulsionCalculator
```

`RepulsionCalculator`, `DefaultRepulsionCalculator`, `Conditioner`,
`VAseRepulsionCalculator`는 모두 v_ase의 겹침 반발 모형을 가리키는 호환용 이름입니다. 너무 가까운
원자를 떼어 놓고 구조를 다듬는 용도입니다. 화학적 성질을 예측하는 퍼텐셜로 쓰지 마세요.

내부에서 쓰는 로컬 HTTP 경로와 계산기 설정은 [API 참고](api.md)에 있습니다.

## `view` 전체 시그니처

이 코드는 인수를 찾아보기 위한 것이며 그대로 실행되지는 않습니다.
`atoms_or_frames_or_path`를 ASE 객체나 파일 경로로 바꾸세요. 인수별 효과는 위의 각 절에서
설명했습니다.

```python
from v_ase.visualize import view

result = view(
    atoms_or_frames_or_path,
    notebook=None,
    block=True,
    port=None,
    show_cell=True,
    show_axes=True,
    show_bonds=True,
    respect_constraints=True,
    allow_relax=True,
    viz_only=True,
    theme="auto",
    return_mode="atoms",
    trajectory_source=None,
    initial_frame=0,
    initial_design_settings=None,
    document_name=None,
    close_on_disconnect=True,
    open_browser=True,
    stream_trajectory=False,
    volumetric_datasets=None,
    volumetric_precision="fp32",
    lammps_units=None,
)
```

## 인덱스로 읽는 트래젝토리 분석하기

[LAMMPS 예제](lammps.md)에는 원자가 128개 있습니다. 숫자 type 2와 3은 모두 산소입니다. 처음
비교할 때는 둘을 나눠 두세요. 아래 반복자는 필요한 프레임만 그때그때 읽습니다.

```python
from pathlib import Path
from v_ase.trajectory_analysis import LammpsFrames
from v_ase.analysis import trajectory_rdf, rdf_csv

frames = LammpsFrames("sample.lammpstrj", units="metal", data="system.data",
                      mapping={"2": {"label": "O_light"}, "3": {"label": "O_heavy"}})
a = frames[0]
print(a.arrays["lammps_type"][:5], a.arrays["masses"][:5])
result = trajectory_rdf(frames, range(len(frames)), cutoff=5.79, bins=58,
                        pair_mode="all", group_by="type", convention="lammps",
                        coordination=True)
Path("types.csv").write_bytes(rdf_csv(result))
```

여기서 `range`와 프레임 번호는 0부터 시작합니다. `edit=True`는 모든 프레임을 메모리에 올리는
리더를 씁니다. 경고가 나오면 미리보기를 확인한 뒤 `confirm=True`를 넘기세요. type에 지정한
원소는 표시용 레이블과 별개로 화학 종을 정합니다. 데이터 파일에서는 dump에 없는 속성을 가져오고,
좌표와 셀은 각 dump 프레임의 값을 씁니다.

```python
from ase.io.trajectory import Trajectory
from v_ase.msd import compute_msd, fit_msd
from v_ase.crystallinity import describe_frame

with Trajectory("molten-NaCl.traj") as salt:
    series = compute_msd(salt, label="Cl", origins="all", mic=True)
    fit = fit_msd(series, axes="xyz", fit_start=3, fit_end=21)
    print(fit["fit"]["d_cm2_s"])
with Trajectory("Cu_EMT_interface.traj") as cu:
    print(describe_frame(cu[0], 0, {})["mean"])
```

기울기를 인용하기 전에 [피팅 진단](diffusion.md)을 확인하세요. 이웃을 고르는 방법은
[국소 결정성](crystallinity.md)에, JSON과 CSV로 저장하는 명령은
[명령줄의 오프라인 계산](cli-reference.md)에 있습니다.
