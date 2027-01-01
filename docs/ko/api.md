# API 참고

```{contents} 이 페이지의 내용
:local:
:depth: 1
```

## AI용 도구

`from v_ase import FunctionTools`로 모델에 상관없이 쓸 수 있는 도구 정의와 실행 기능을 가져옵니다.
`FunctionTools(command_url, artifact_dir="figures", timeout=300)`을 컨텍스트 매니저로 쓰세요.
`definitions(names=None)`은 MCP 형식의 스키마를, `function_tools(names=None, strict=True)`는 모델
API에 바로 넣을 수 있는 함수 정의를 반환합니다. 실행할 때는 각각 `call(name, arguments)`와
`call_function(name, arguments, strict=True)`를 쓰세요.

처음에 작은 목록만 주려면 `initial_definitions()`를 쓰세요. 도구를 나중에 검색해 불러오는
호스트에서는 `deferred_function_tools(namespace="vase", strict=True)`를 씁니다. 스냅샷, 트랜잭션,
안내, 이미지 확인 도구는 [AI 장면 도구](ai-scene.md)에 있습니다.

세션을 여닫는 방법, strict 모드의 선택 인수와 맵 규칙, 리소스, 오류 복구는
[MCP와 함수 도구 설정](ai-tools.md)을 보세요. 자동 생성한 전체 목록은
[기능별 도구](ai-tools-reference.md)에 있습니다. 명령줄로 대신하는 방법은
[CLI/HTTP 협업](ai-cli.md)에서 따로 설명합니다.

## Python

### `view`

```python
from v_ase.visualize import view

viewer_result = view(
    atoms_or_frames,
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

넘길 수 있는 입력은 다음과 같습니다.

- ASE `Atoms` 하나
- `Atoms` 프레임의 시퀀스
- 지원하는 구조나 트래젝토리 파일의 경로
- `.vase` 또는 프로젝트가 포함된 HTML의 경로
- 지원하는 CHG/CHGCAR, PARCHG, LOCPOT, ELFCAR, Cube, XSF의 경로

주요 옵션은 다음과 같습니다.

- `notebook=None`은 현재 프로세스의 `%v_ase` 표시 설정을 따릅니다. 그 설정이 `auto`이면 실행 중인
  Jupyter 커널이 있는지 확인합니다. `%v_ase inline`, `%v_ase browser`, `%v_ase auto`로 커널을 다시
  시작하지 않고 이후의 `view()` 호출 방식을 바꿀 수 있습니다. 한 번만 바꾸려면 `True` / `"inline"` 또는
  `False` / `"browser"`를 넘기세요. inline은 셀 아래에 보기 전용 iframe을 띄우고, browser는 외부
  브라우저에서 전체 화면을 엽니다. inline 핸들을 변수에 담았다면 `display(editor)`를 직접 호출하세요.
- `viz_only=True`는 가벼운 뷰어를 열며 대체 계산기를 붙이지 않습니다.
- `theme="auto"`와 `theme="system"`은 로컬 브라우저나 운영체제의 밝기 설정을 따릅니다.
  `theme="light"`와 `theme="dark"`는 처음 화면의 테마를 지정합니다. 그 브라우저에서 사용자가 이미 고른
  테마가 있으면 그것을 씁니다.
- `viz_only=False`이면 원자와 구속 조건 편집, 실행 취소, 복사/붙여넣기, 삭제, 생성, 구조 최적화를 할 수
  있습니다.
- 브라우저 위쪽 막대의 **보기 / 편집** 스위치로 같은 세션에서 모드를 바꿀 수 있습니다. 편집으로
  들어가면 아직 읽지 않은 트래젝토리 프레임을 메모리에 모두 올린 뒤 편집을 허용합니다.
- `block=True`는 브라우저 문서를 닫거나 로컬 API로 세션을 끝낼 때까지 기다립니다.
- `block=False`는 `ASEEditor` 핸들을 반환합니다.
- `return_mode`는 `atoms`, `positions`, `none` 중 하나입니다.
- `respect_constraints=True`이면 좌표를 바꿀 때 ASE의 구속 조건 처리를 거칩니다.
- `close_on_disconnect=True`이면 브라우저 문서를 닫았을 때 기다리던 Python이나 CLI 호출이 끝납니다.
- `close_on_disconnect=False`이면 작업 공간 탭의 연결이 끊겨도 직접 끝낼 때까지 API 세션과 로컬 서버를
  유지합니다.
- `show_bonds=True`가 기본값입니다. 처음에 원자만 보이려면 `False`를 넘기세요.
- `open_browser=False`는 운영체제의 브라우저를 실행하지 않고 루프백 세션만 열어 둡니다.
- `stream_trajectory=True`는 좌표 전체를 미리 담지 않고 프레임마다 브라우저로 보냅니다.
- `volumetric_precision`은 `fp32`(메모리를 덜 쓰는 기본값) 또는 `fp64`입니다.

넘겨받은 객체는 복사해서 쓰며 원본은 절대 바꾸지 않습니다.

### 호환용 함수

```python
from v_ase import view_edit

edited = view_edit(atoms)
```

`view_edit()`는 호환을 위해 남겨 두었으며 `view(atoms, viz_only=False, ...)`와 같습니다.
새 코드에서는 `view()`를 쓰세요.

### `view_file`

```python
from v_ase import view_file

view_file("trajectory.extxyz")
view_file("saved_project.vase")
```

`view_file()`은 `view()`를 호출하며 v_ase의 표준 입력 과정을 그대로 씁니다. 지원하는 큰 숫자형
LAMMPS dump는 바이트 인덱스를 만들어 필요한 프레임만 읽는 방식으로 자동으로 엽니다.

### `ASEEditor`

`view(..., block=False)`가 반환하는 객체입니다.

```python
editor.url
editor.get_atoms()
editor.get_positions()
editor.set_atoms(atoms)
editor.export_poscar("POSCAR")
editor.export_pickle("atoms.pkl")
editor.close()
```

`get_atoms()`는 독립된 복사본을 반환합니다. `close()`는 세션, 임시 파일, 작업 공간의 문서를 정리합니다.
마지막 사용자라면 v_ase가 띄운 로컬 서버도 종료합니다.

`view(..., open_browser=False)`는 브라우저를 자동으로 열지 않습니다. `block=False`라면 `ASEEditor.url`에서
주소를 확인하세요. 기다리는 CLI에서는 브라우저 문서가 닫히기를 기다리기 전에 URL을 출력합니다. 서버는
항상 `127.0.0.1`에만 열립니다. CLI의 `HOST:/path` 형식은 SSH 포워딩 연결을 자동으로 만들고 관리합니다.
Python으로 직접 구성한 환경에서는 전송 경로를 직접 관리해야 합니다.

## CLI

```bash
v_ase gui
v_ase gui FILE
v_ase gui HOST:/REMOTE/FILE
v_ase gui FILE --interactive
v_ase gui FILE --cli
v_ase gui AMBIGUOUS --format FORMAT
v_ase gui FILE --no-browser
```

기본은 보기 모드입니다. `--interactive`를 주면 편집 모드로 시작합니다. 실행한 뒤에도 파일을 다시 열지
않고 위쪽 막대의 스위치로 모드를 바꿀 수 있습니다. `HOST:/REMOTE/FILE`은 scp처럼 적는 원격 대상입니다.
로컬 v_ase가 양쪽 루프백 주소를 정한 다음, SSH 연결 하나로 원격 백엔드와 포워딩을 함께 시작합니다.
클러스터 별칭이 로그인을 여러 노드로 나누더라도 양쪽이 같은 로그인 노드에 머무릅니다. 브라우저도
열어 주며, 브라우저를 닫으면 연결을 정리합니다.

```bash
v_ase gui physics:/data/trajectory.lammpstrj
```

파일 리더, ASE 객체, 세션 상태, 트래젝토리 캐시, 볼륨 데이터 처리, 백엔드의 과학 계산은 모두 원격
호스트에서 실행됩니다. 원본 파일은 로컬 컴퓨터로 복사하지 않습니다. 브라우저는 화면 조작과 WebGL
렌더링을 맡습니다. 원격 트래젝토리에서는 좌표 전체를 브라우저에 담는 캐시를 끄고, 프레임을 바꿀 때
필요한 프레임만 암호화된 터널로 요청합니다.

화면 없는 로컬 세션에는 `--no-browser`를 쓸 수 있습니다. `--stream-frames`는 로컬 트래젝토리에도
프레임마다 전송하는 방식을 적용합니다. `--port`는 다른 프로그램과 연동하려고 로컬 포트를 미리 정할 때
쓰는 고급 옵션입니다. `HOST:/REMOTE/FILE`에는 두 옵션이 모두 필요 없습니다.

`--cli`는 터미널에서 쓰는 로컬 API 모드이며 AI 모델이 들어 있는 것은 아닙니다. 자동화 에이전트가 직접
실행합니다. 브라우저를 자동으로 열지 않고, stdout 첫 줄에 JSON 핸드셰이크 하나를 출력한 뒤 확정된
작업 공간 변경을 NDJSON으로 계속 내보냅니다. 상태를 의미 단위로 읽고 브라우저를 스키마로 조작하므로
화면 픽셀로 구조를 알아낼 필요가 없습니다. 핸드셰이크의 `human_url`을 열면 사람이 같은 문서를 평소처럼
쓰고 다듬을 수 있습니다.

CLI는 자연어나 stdin 명령을 받지 않습니다. stdout 첫 줄은 접속 정보이고, 그다음 줄은
`v_ase.collaboration.v1` 이벤트입니다. 상태 메시지는 stderr에 씁니다. 외부 에이전트는 `human_url`을 열고
`command_url`로 구조화된 HTTP JSON을 보냅니다. 보통 `v_ase api`를 씁니다. 핸드셰이크에는
`command_transport="http-json-bridge"`, `accepts_natural_language=false`, `stdin_commands=false`와 함께
`events_url`, `event_protocol`, `event_delivery`, `event_scope`가 명시됩니다.

터미널 클라이언트는 기본적으로 필요한 정보만 단계별로 읽고 짧게 응답합니다.

```bash
v_ase api "$COMMAND_URL" schema
v_ase api "$COMMAND_URL" schema --operation-schema compose-view \
  --operation-schema style-atoms --operation-schema configure-bonds
v_ase api "$COMMAND_URL" describe --profile summary
v_ase api "$COMMAND_URL" describe --profile structure --include-positions
v_ase api "$COMMAND_URL" describe --profile render
v_ase api "$COMMAND_URL" apply --params-file command.json
v_ase api "$COMMAND_URL" render --params-file render.json --save result.png
```

옵션 없는 `schema`는 작업과 내보내기 목록을 반환합니다. `--full-schema`는 연동을 점검할 때만 쓰세요.
상태 프로필은 `summary`, `structure`, `appearance`, `bonding`, `render`, `analysis`, `full`입니다. CLI의
`apply`는 `--response-profile`로 다른 프로필을 고르지 않으면 요약을 붙여 응답하고, 바뀐 항목을
`mutation.changedPaths`에 정확히 적습니다. 렌더 결과에는 `effectiveRender.source`와 실제로 쓴 카메라가
들어갑니다. 덕분에 쓰지 않는 결합 표, 전체 원자별 배열, Base64 이미지가 꼭 필요하지 않은 한 에이전트의
컨텍스트에 들어가지 않습니다.

### ASE 벌크 만들기

실행 중인 세션마다 설치된 ASE가 지원하는 결정 목록과, 구조를 바꾸지 않는 미리보기를 쓸 수 있습니다.

```text
GET  /api/build/bulk/catalog/{session_id}
POST /api/build/bulk/preview/{session_id}
POST /api/build/bulk/apply/{session_id}
```

catalog는 쓸 수 있는 기준 물질, 결정 원형, 셀 방식, 조건에 따라 필요한 인수를 알려 줍니다. preview는
실제로 만들어질 셀과 원자 수를 반환하거나, 빠진 값을 `missing_fields` 목록으로 알려 줍니다. apply는 편집
모드에서만 쓸 수 있으며 현재 구조를 주기 프레임 하나로 바꿉니다. 문서가 비어 있지 않으면
`replace_existing: true`가 필요합니다. 클라이언트는 먼저 사용자에게 확인받아야 합니다.

같은 작업을 리비전 검사와 함께 `build-bulk`로 실행할 수도 있습니다.

```json
{
  "expectedRevision": 12,
  "mode": "edit",
  "operation": {
    "name": "build-bulk",
    "formula": "CuO",
    "crystalStructure": "rocksalt",
    "cellMode": "cubic",
    "a": 4.27,
    "confirmReplace": true
  }
}
```

선택 항목은 `b`, `c`, `alpha`, `covera`, `u`, 그리고 `N x 3` 크기의 분율 좌표 `basis`입니다. `c`와
`covera`는 함께 쓸 수 없습니다. `capabilities().bulkBuilder.catalogUrl`을 읽고, 실행할 요청을 그대로
미리보기 하세요. 기준 격자 값을 추측하지 마세요.

편집 모드의 무작위 원자 삽입도 외부 에이전트가 같은 문서와 리비전 규칙으로 쓸 수 있습니다.

```bash
v_ase api "$COMMAND_URL" apply --params '{
  "expectedRevision": 12,
  "mode": "edit",
  "operation": {
    "name": "scatter-atoms",
    "entries": [
      {"element": "Li", "label": "Li_mobile", "count": 12},
      {"element": "H", "label": "H_probe", "count": 8}
    ],
    "regionMode": "regions",
    "regionMic": true,
    "regions": [
      {"id": "left", "role": "allow", "bounds": [1, 4, 0.5, 7.5, 0, 12]},
      {"id": "right", "role": "allow", "bounds": [5, 8, 0.5, 7.5, 0, 12]},
      {"id": "core", "role": "reject", "bounds": [3.5, 5.5, 3, 5, 2, 10]}
    ],
    "constrainToDomain": false,
    "seed": 2021,
    "freezeExisting": true,
    "cutoffBasis": "covalent",
    "cutoffScale": 1.0
  }
}'
v_ase api "$COMMAND_URL" apply --params '{
  "expectedRevision": 13,
  "operation": {
    "name": "relax-added-atoms",
    "strength": 2.5,
    "fmax": 0.01,
    "steps": 180,
    "constrainToDomain": false
  }
}'
v_ase api "$COMMAND_URL" apply --params '{
  "expectedRevision": 14,
  "operation": {"name": "finish-add-atoms"}
}'
```

위의 리비전 번호는 예시입니다. 수정할 때마다 `describe`를 호출하고, 가장 최근의
`collaboration.revision`을 다음 `expectedRevision`에 쓰세요. GUI를 함께 쓰고 있으므로 번호가 차례대로
늘어난다고 가정하면 안 됩니다.

`stop-added-atoms`는 최적화를 멈추지만 삽입 작업은 그대로 둡니다. `cancel-add-atoms`는 삽입한 원자를
모두 지우고 작업을 시작하기 전의 구조로 정확히 되돌립니다.

영역을 여러 개 쓸 때는 바뀌지 않는 영역 ID, Allow/Reject 역할, 하한과 상한을 번갈아 적은 여섯 개 경계
값을 넣습니다. 영역마다 a, b, c 셀 분율은 `basis: "fractional"`, Å 단위 x, y, z는 `basis: "cartesian"`으로
지정합니다. 한 배열 안에서는 같은 basis를 쓰세요. 생략하면 Cartesian 경계로 읽습니다. ab 평면과 나란한
층은 예를 들어
`{"id":"slab","role":"allow","basis":"fractional","bounds":[0,1,0,1,0.6,0.8]}`처럼 지정합니다. 간격 옵션
`coordinateBasis`는 영역 좌표와 별개입니다.

실제 삽입 영역은 유한한 셀과 Allow 합집합이 겹치는 부분에서 Reject 합집합을 뺀 곳입니다. Allow가 없으면
셀 전체에서 시작합니다. `regionMic`은 삼사정 격자 전체를 고려해 경계를 넘어간 이미지를 연결합니다. 유한한
셀이 없으면 Allow 영역이 적어도 하나 필요합니다. 영역은 처음 뿌릴 위치를 정하는 것이므로
`constrainToDomain`의 기본값은 false입니다. true로 두면 반발력으로 자리를 잡는 동안에도 모든 원자가
Allow 합집합 안, Reject 영역 밖에 머무릅니다. 강체 분자는 계산을 줄이기 위해 ASE 템플릿의 원점으로
영역을 판정합니다. 예전 필드 `allowEscape`는 이 값을 뒤집은 호환용 필드입니다.

`update-add-atoms-region`은 영역 배열 전체나 ID 하나를 받아 이미 놓인 원자를 움직이지 않고 영역만
바꿉니다. GUI에서는 여러 영역을 선택해 `G`로 옮길 수 있고 `R`은 받지 않습니다. 분자를 넣을 때는
`quantityMode:"density"`와 `targetDensityGcm3`도 쓸 수 있습니다. 이때 개수 값은 정수 조성비를 뜻하며,
가장 간단한 비로 줄인 다음 온전한 묶음의 수를 정합니다. 상태에는 실제로 쓸 수 있는 부피로 계산한 목표
밀도와 실제 밀도가 나옵니다. `update-add-atoms-region`으로 `regionMic`도 바꿀 수 있습니다. 바꾼 값은 경계를
넘는 미리보기와 영역 제한에 바로 적용됩니다. 매개변수 이름과 허용 범위는 `schema`를 기준으로 하세요.

```bash
v_ase api "$COMMAND_URL" describe --profile summary
v_ase api "$COMMAND_URL" apply --params-file command.json
v_ase api "$COMMAND_URL" render --params-file render.json --save figure.png
```

`--print-data-url`을 직접 주지 않으면 터미널 클라이언트가 render/export의 `dataUrl` 값을 가립니다.
인코딩된 픽셀이 AI 컨텍스트에 들어가지 않도록 `--save`를 쓰세요.

브라우저의 **열기** 대화상자에서는 현재 문서를 바꾸거나, 고른 프레임을 트래젝토리에 덧붙이거나, 별도의
작업 공간 탭으로 열 수 있습니다. 문서를 바꾸거나 새 탭으로 열 때는 `.vase`의 설정을 복원합니다.
트래젝토리에 덧붙일 때는 설정을 일부러 무시합니다.

자주 쓰는 형식 이름은 다음과 같습니다.

| 이름 | 리더 |
| --- | --- |
| `POSCAR`, `CONTCAR`, `vasp` | VASP 구조 |
| `XDATCAR` | VASP 트래젝토리 |
| `vasprun.xml`, `vasp-xml` | VASP XML |
| `lammpstrj` | LAMMPS 텍스트 dump |
| `data` | LAMMPS data |
| `xyz`, `extxyz` | XYZ/확장 XYZ |
| `traj` | ASE 트래젝토리 |
| `vase` | v_ase 프로젝트 |

`--index :`는 모든 프레임을, `--index -1`은 마지막 프레임을, 정수는 프레임 하나를 읽습니다.

LAMMPS의 정수 type은 GUI에서 서로 다른 레이블로 유지됩니다. 원자 번호로 쓸 수 있는 정수면 처음 원소의
기본값으로 쓰고, 쓸 수 없는 값이면 내부적으로 수소를 쓰되 원래 레이블을 그대로 둡니다. `H_type5` 같은
사용자 extxyz 레이블은 레이블을 잃지 않고 ASE가 인식하는 원소 기호에 연결합니다.

## 계산기

사용자가 붙인 ASE 계산기(calculator)는 그대로 유지합니다. 편집 모드에서는 입력에 계산기가 없을 때만
내장된 부드러운 반발 계산기를 붙입니다. 보기 모드에서는 붙이지 않습니다.

```python
from v_ase.calculators import RepulsionCalculator
from v_ase.io import set_atom_labels

labels = [f"{symbol}_{index}" for index, symbol in enumerate(atoms.get_chemical_symbols())]
set_atom_labels(atoms, labels)
atoms.calc = RepulsionCalculator(
    device="cpu",
    cpu_threads=4,
    cutoff_mode="absolute",
    cutoff_basis="covalent",
    pair_cutoffs={"|".join(sorted((labels[0], labels[1]))): 2.00},
    k_repulsion=1.0,
)
energy = atoms.get_potential_energy()
forces = atoms.get_forces()
```

Torch는 없어도 됩니다. torch가 없으면 NumPy를 쓰고, 있으면 torch의 CPU나 CUDA를 쓸 수 있습니다.
브라우저의 DEVICE/CPU 설정은 이 내장 계산기에만 적용됩니다. 반발 거리는 화면에 보이는 결합과
무관합니다. 기본값인 `cutoff_mode="absolute"`에서 `pair_cutoffs`의 값은 순서 없는 레이블 쌍마다 반발이
시작되는 실제 거리(Å)입니다. 0이면 그 쌍을 끕니다. 표를 생략하면 ASE 공유결합 반지름의 합을 쓰고,
`cutoff_basis="vdw"`이면 van der Waals 반지름의 합을 씁니다. 기준 거리를 한꺼번에 늘리거나 줄이려면
`cutoff_mode="scaled"`와 단위 없는 `cutoff_scale`을 쓰세요. 모든 쌍에 같은 거리를 쓸 수도 있습니다.

```python
atoms.calc = RepulsionCalculator(
    cutoff_mode="absolute",
    cutoff_distance=1.50,  # Angstrom
    k_repulsion=1.0,
)
```

`r < r_cut`일 때 두 방식 모두
`E_pair = 0.5 * k_repulsion * (r_cut - r)**2`를 씁니다. `r_cut` 이상에서는 쌍의 에너지와 힘이 정확히
0입니다. 따라서 `r_cut`은 반발이 시작되는 거리이며, 그보다 가까워지지 못하게 막는 최소 거리는 아닙니다.
모든 설정은 **구성 → 구조 최적화**에서 바꿀 수 있고, 지원하는 계산기 상태와 함께 저장됩니다.

호환을 위해 `v_ase`, `v_ase.calculator`, `v_ase.repulsion`에서도 가져올 수 있습니다. `Conditioner`는 같은
클래스의 다른 이름입니다.

## 저장 형식

### ASE Pickle

현재 프레임을 Python에서 주고받는 형식입니다. 다음을 보존합니다.

- 좌표, 원소 기호, 레이블, 셀, PBC
- ASE 구속 조건과 옮길 수 있는 배열
- 유효한 `SinglePointCalculator`의 저장된 결과

시각 설정, 다른 트래젝토리 프레임, 임의로 실행되는 계산기 구현은 담지 않습니다.

### 시각 설정 JSON

다시 쓸 수 있는 표시 프리셋이며 다음을 담습니다.

- 레이블별 모양과 표시 여부
- 결합 설정
- 카메라, 투영, 원자 크기 배율
- 조명, 품질, 오버레이
- 표시용 슈퍼셀과 Cartesian/분율 기준의 절대 시각적 이동

좌표는 절대 들어가지 않습니다. 불러올 때는 레이블별 값을 새 구조에 맞춥니다. 없는 레이블은 무시하고,
새 레이블과 쌍에는 기본값을 만듭니다.

### 개인 시각 기본값

GUI는 운영체제 사용자마다 시작 스타일을 프로젝트나 구조 파일과 따로 저장할 수 있습니다. 다시 쓸 수
있는 모양, 결합, 조명, 뷰포트, 반복 표시, 시각적 이동, 렌더 품질, 이미지 내보내기 설정이 들어갑니다.
원자 좌표, 트래젝토리 프레임, 셀 내용, 카메라의 절대 위치, 원자별 지정값은 들어가지 않습니다.

**스타일 → 시각 프리셋 → 개인 기본값 → 현재 설정을 기본값으로** 버튼으로 저장하세요. **앱 기본값 복원** 버튼을 누르면
내장된 값으로 돌아갑니다. 확인 창에서 **계속** 버튼을 눌러야 저장된 설정이 지워집니다. 파일로 주고받는
시각 설정 JSON은 이와 별개의 형식입니다.

### `.vase`

필요한 내용을 모두 담은 프로젝트 파일입니다.

- 모든 트래젝토리 프레임과 현재 프레임
- 편집한 좌표, 셀/PBC, 구속 조건, 레이블, 안전한 배열, 메타데이터
- 저장된 표준 계산기 결과와 지원하는 내장 계산기 설정
- 전체 시각 설정

ZIP을 바탕으로 하며 압축을 풀기 전에 내용을 검증합니다. 실행 가능한 Python 객체를 unpickle하지 않습니다.

### 독립 실행형 HTML 뷰

보기 전용 브라우저 문서 하나에 다음이 들어갑니다.

- 내장된 Three.js, 렌더러 코드, 스타일, 장면 데이터, 트래젝토리 프레임
- 저장된 카메라, 표시 설정, 결합, 구속 조건, 분석 오버레이, 슈퍼셀, 시각적 이동
- 원하면 검증을 거친 `.vase` 전체를 Base64 메타데이터로 포함

서버나 네트워크 요청 없이 `file://`로 열리며, 카메라 조작과 트래젝토리 재생만 할 수 있습니다.
`embed_project`의 기본값은 `false`라서 전달하기 좋은 작은 보기 전용 파일이 만들어집니다. `true`로 두면
`.vase`를 내려받을 수 있고 `v_ase gui FILE.html`로 손실 없이 다시 열 수 있습니다.
**프로젝트 저장** 대화상자에서 **대화형 렌더링 뷰 포함** 설정을 켜면 출력이 HTML로 바뀌고 프로젝트 전체가
항상 들어갑니다.

HTML, 이미지, 동영상은 모두 렌더 영역의 카메라 범위와 가로세로 비율을 같이 씁니다. HTML의 크기는 렌더
영역을 따르며 해상도를 따로 정하지 않습니다. 가이드의 기본값은 객체 표시 설정을 따릅니다. 렌더링한
프레임을 최적화한 고해상도 이미지로 넣어 두므로, macOS Finder의 훑어보기에서는 JavaScript를 실행하지
않고 구조 프레임만 보입니다. 브라우저에서는 이 포스터와 기기 픽셀 비율에 맞춘 WebGL 캔버스가 정수
크기의 같은 사각형을 차지합니다. 첫 실시간 프레임이 완성되면 카메라 입력을 받기 전에 포스터 위로 자동으로
서서히 겹쳐 나타납니다. 이때 장면의 위치와 크기는 바뀌지 않습니다. 보기 전용 조작 버튼은 움직임이 있을 때
나타나며 화면 배치에서 공간을 차지하지 않습니다.

생성된 프로젝트 태그는 크기를 제한해 Base64로 해독합니다. 꺼낸 ZIP은 `.vase` 파일을 직접 열 때와 같은
경로, 스키마, 크기, 무결성 검사를 거칩니다. HTML에는 브라우저에서 바로 쓸 장면 데이터와 실행 코드가
들어가므로 `.vase`보다 큽니다. 프로젝트를 포함하면 Base64 파일만큼 더 커집니다.

## 로컬 애플리케이션 API

브라우저는 `127.0.0.1`에 열린 FastAPI 서버하고만 통신합니다. 엔드포인트는 다음과 같이 나뉩니다.

- 세션과 작업 공간의 시작과 종료
- 구조 불러오기와 덧붙이기, 프레임 전환, 셀 안으로 접기, 초기화, 실행 취소, 복사/붙여넣기, 추가/삭제
- 좌표 반영과 구속 조건 편집
- 계산기와 구조 최적화 제어
- POSCAR, ASE Pickle, 무손실 WebP와 최적화한 PNG 이미지, 동영상, Blender, 3DM, OBJ, 독립 실행형 HTML
  내보내기
- 시각 설정과 `.vase` 저장/불러오기
- 현재 프레임과 전체 트래젝토리 좌표의 바이너리 전송
- AI용 스키마, 작업과 내보내기 매개변수 찾기, 스킬 안내, 현재 프레임 상태

구조를 직접 편집하거나 구조/3D 장면을 내보낼 때는 화면에 보이는 프레임을 `frame_index`에
**0부터 세는 정수**로 넘기세요. 서버는 그 프레임으로 바꾼 뒤에 좌표를 반영합니다. 생략하면 백엔드의 현재
프레임을 씁니다. 소수, 숫자로 된 문자열, 불리언은 거부합니다.

원자의 식별 정보를 바꾸는 표준 경로는 다음과 같습니다.

```text
POST /api/atom-identity/{session_id}
```

올린 구조를 시각 상태를 바꾸지 않고 덧붙입니다.

```text
POST /api/file/append/{session_id}
```

서로 호환되는 큰 트래젝토리의 좌표를 연속된 float32로 받습니다.

```text
GET /api/trajectory/positions/{session_id}
GET /api/frame/positions/{session_id}/{frame}
```

트래젝토리의 변위를 분석합니다.

```text
POST /api/analysis/displacement/{session_id}
```

요청에는 현재 프레임, 기준 프레임, MIC 사용 여부를 넣습니다. 두 프레임에 공통으로 있는 고유 입자 ID를
먼저 씁니다. ID가 없고 원자 수가 같으면 원자 인덱스로 대응시킵니다. ID 없이 원자 수가 다르면 원자를
대응시킬 수 없다는 오류를 반환합니다. 반환된 `vectors`는 현재 위치에서 기준 위치를 뺀 값이며, 요청했다면
MIC를 적용합니다. `starts`에는 현재 원자 위치가 들어 있습니다. 렌더러는 기본적으로 화살표의 꼬리를 현재
위치에 둡니다. `displacementAnchor: "reference"`이면 화면에 보이는 현재 위치에서 배율을 곱하지 않은
벡터를 빼므로, 1×일 때 화살표의 끝이 그 위치와 일치합니다. 시각적 이동과 반복은 양 끝에 똑같이
적용됩니다.

원자 하나의 속성 전체는 필요할 때만 읽습니다.

```text
GET /api/analysis/atom-properties/{session_id}/{atom_index}?frame_index=N
```

응답에는 요청한 프레임의 표준 ASE 원자 속성, 저장된 모든 원자별 `Atoms.arrays` 항목, 이미 저장된 원자별
계산기 결과가 들어 있습니다. 붙어 있는 계산기를 새로 실행하지는 않습니다. 표시용 슈퍼셀의 복제본을
선택하면 원본 인덱스의 데이터를 쓰되, 브라우저가 화면에 보이는 복제본의 Cartesian 좌표와 분율 좌표를
유지합니다. GUI 상태 막대는 레이블, Cartesian XYZ, 사용자 속성, 저장된 계산기 결과를 보여 줍니다.
원소, 질량, 분율 좌표는 표시에서 뺐을 뿐 API로는 받을 수 있습니다.

볼륨 데이터는 일반 파일/경로 열기나 덧붙이기로 불러옵니다. VASP 스칼라 격자, Cube, XSF는 ASE 구조 리더로
넘기기 전에 구분합니다. 브라우저의 파일/경로 엔드포인트는 `volumetric_precision`으로 `float32`나
`float64`를 받습니다. `load-volumetric` 작업은 `precision`으로 FP32/FP64를 받습니다. 데이터셋 정보에는
정밀도와 백엔드 메모리의 바이트 수가 나옵니다. 가장 최근에 불러온 격자 가운데 값이 일정하지 않은 것을
골라, 범위 안의 기본 등값으로 바로 표시합니다. 표면의 색과 불투명도를 바꿀 때는 현재 브라우저의 메시만
다시 칠하며 marching cubes를 다시 요청하지 않습니다.

`view("CHGCAR", volumetric_precision="fp64")`는 Python에서 경로로 불러올 때도 같은 정밀도를 적용하고,
실행 중인 GUI에서 다음에 가져올 때의 정밀도로 기록합니다. 그다음 현재 문서에서 아래 경로를 쓸 수
있습니다.

```text
POST /api/volumetric/difference/{session_id}
POST /api/volumetric/isosurface/{session_id}
POST /api/volumetric/delete/{session_id}
```

difference는 고정된 데이터셋 ID와 유한한 계수를 받습니다. 격자 크기, 셀, 원점, PBC, 끝점 규약, 단위가
모두 같아야 합니다. isosurface에는 선택 항목으로 격자 복셀 단위의 `smearing_sigma`를 `0`부터 `8`까지,
`smoothing_iterations`를 `0`부터 `30`까지 넣을 수 있습니다. 번짐(smearing)은 주기 축에서는 반대쪽
경계로 이어지고, 비주기 축에서는 경계에서 반사됩니다. 표시용 복사본만 걸러 내며 저장된 FP32나 FP64
격자는 바꾸지 않습니다. 메시 평활화는 marching cubes 다음에 적용하고 셀 경계의 꼭짓점은 고정합니다.
엔드포인트는 인덱스로 연결된 꼭짓점과 면을 반환하고, 적용한 값을 바이너리 헤더에 적습니다. 원본 격자
전체는 백엔드에 남습니다. 대각 슈퍼셀을 실제로 적용하면 저장된 격자도 모두 반복하며, 원자와 트래젝토리
프레임과 함께 실행 취소 항목 하나로 기록합니다.

`show-volumetric` 작업도 같은 범위를 검사하며, 벗어난 값을 몰래 잘라 맞추지 않습니다. 부호 있는 모드는
`+abs(level)`과 `-abs(level)`을 쓰고 0이 아닌 값이 필요합니다. 번짐 때문에 한쪽 부호가 표시되는 값의
범위를 벗어나면 다른 쪽만 남을 수 있습니다. `describe()`는 메시 크기, 그려진 등값, 번짐을 적용한 뒤의
범위, 세부 설정을 `analysis.volumetricSurface`에 보여 줍니다. 원본 격자 배열은 보내지 않습니다.

RDF 엔드포인트는 다음과 같습니다.

```text
POST /api/analysis/rdf/{session_id}
POST /api/analysis/rdf-csv/{session_id}
```

요청 항목은 `cutoff`, `bins`, `pair_mode`, `active_pairs`, `use_pbc`(기본값 `true`) 등입니다. `pair_mode`는
`active`, `selected`, `all`, `none`을 받습니다. 브라우저는 `selected`를, 양 끝 원자가 모두 선택된 활성
결합의 레이블 쌍으로 바꿉니다. 세 방향이 모두 주기적이면 벌크 `g(r)`을 구합니다. 일부 방향만 주기적이면
주기 이미지를 포함해 원자당 Å당 이웃 수를 구합니다. PBC를 끄거나 유한한 구조를 쓰면 순서 없는 쌍의 거리
확률 밀도를 구합니다. 응답에는 정규화 방법, 축 이름, 컷오프, 이미지 범위와 폭, 전체 곡선과 부분 곡선이
들어 있습니다. CSV도 같은 계산을 거칩니다. 3D 벌크 그래프에는 `g(r) = 1` 기준선을 더합니다.

에이전트가 기능을 찾고 상태를 읽는 경로는 다음과 같습니다.

```text
GET /api/ai/schema
GET /api/ai/skill
GET /api/ai/state/{session_id}
POST /api/ai/events/{session_id}
GET /api/ai/events/{session_id}?after={revision}&timeout={seconds}
GET /api/ai/workspace-events/{workspace_id}?after={revision}&timeout={seconds}
```

브라우저가 보내는 이벤트는 짧은 알림이며 상태를 고치는 패치가 아닙니다. 출처, 분류, 바뀐 항목, 문서와
프레임 정보, 계속 커지는 리비전이 들어 있습니다. 작업 공간 이벤트에는 해당 `session_id`와
`document_revision`도 들어갑니다. 위치 배열은 일부러 뺐습니다. 에이전트는 해당 문서를 활성화하고
`describe()`를 호출해야 합니다.

이미지는 다음 경로로 인코딩합니다.

```text
POST /api/export/image/{session_id}?format=webp
POST /api/export/image/{session_id}?format=png
POST /api/export/image/{session_id}?format=jpg
POST /api/export/image/{session_id}?format=pdf
```

이 엔드포인트는 브라우저가 렌더링한 PNG 바이트를 그대로 받습니다. WebP 변환은 무손실이고, PNG는
IDAT를 손실 없이 다시 압축합니다. JPEG와 PDF는 투명한 부분을 흰색으로 채웁니다. 모든 결과는 원래 픽셀
크기를 유지합니다. 브라우저 화면과 AI용 API의 기본 형식은 PNG입니다.

사람이 이미지를 내보낼 때는 렌더링하기 전에 저장할 위치를 먼저 고릅니다. 브라우저 렌더링, 픽셀 캡처,
업로드, 서버 인코딩, 응답 다운로드, 파일 쓰기까지 진행률이 한 번도 뒤로 가지 않고 이어집니다. 남은 시간은
끝난 작업량으로 추정합니다. 출력 파일이 완성된 뒤에 100%가 한 번만 표시됩니다.

명령 브리지는 `schema`, `ready`, `capabilities`, `describe`, `apply`, `render`, `export`를 제공합니다. 작업
공간 범위에서는 `documents`, `activate`, `newDocument`도 쓸 수 있습니다. 문서에 있는 `window.v_aseAI` 객체도
필요한 부분만 읽는 `schema(options)`를 포함해 같은 메서드를 제공합니다. 일반적인 에이전트 작업에서는
페이지의 JavaScript에 의존하지 않도록 별도의 `v_ase api` 클라이언트를 쓰세요.

`capabilities()`는 `apply` 항목에 `expectedRevision`이 있음을 알려 주고, `describe()`는 현재 문서의
collaboration 리비전을 보여 줍니다. `apply()`는 이 리비전으로 낙관적 동시성 검사를 합니다. 사람이 GUI에서
더 최근에 수정했다면 오래된 명령이 그 내용을 덮어쓰기 전에 거부합니다. 프레임과 모드 전환, 품질, 표시와
카메라 상태, 선택, 구속 조건을 지키는 변형, 식별 정보와 구속 조건 편집, 셀 안으로 접기, 실제 이동, 원자
생성/삭제, 원자 일괄 삽입과 그 영역, 슈퍼셀, 실행 취소, 초기화, 구조 최적화, 주기 평면의 강체 이동, 변위
분석을 모두 `apply()`로 할 수 있습니다. 시각적 이동과 표시용 슈퍼셀은 보기와 편집 모드 모두에서 쓰는 일반
`display` 설정입니다. `rotate-selection`은 `pivot: "active"`를 받으며, 이때 직접 적은 마지막 원자 인덱스가
고정된 회전 중심입니다.

참고 그림과 같은 구도를 만들 때는 `set-visual-label`, `style-atoms`, `configure-bonds`, `compose-view`를
씁니다. 이 작업들은 ASE 원소를 바꾸지 않고 인덱스나 층별 역할을 나누고, 최종 반지름을 적용하고, 시각용
레이블이나 정확한 인덱스 쌍으로 결합 규칙을 정합니다. `cellOffset`을 명시한 기준 원자와 가운데를 맞춘 반복
표시로 주기 모티프를 정렬할 수도 있습니다. `configure-bonds`에 빈 쌍 목록과 `disableUnspecified:true`를
주면 결합을 모두 끄겠다는 뜻입니다. `clearEndpointOverrides:true`는 원자별로 남아 있던 예전 결합 스타일보다
요청한 쌍의 모양을 우선합니다. `compose-view`에서 `fit:"references"`와 정확한 원자/복제본을 함께 쓰면,
나머지 구조를 바꾸거나 숨기지 않고도 제한된 그림 칸에 보이는 모티프 수를 맞출 수 있습니다.
`configure-bonds.indexPairs`는 0부터 센 시각 원자 인덱스로 결합을 정확히 고릅니다. 사슬 하나나 일부 모티프만
강조할 때 쓰세요. `pairs` 없이 보내면 레이블 쌍마다 정한 컷오프, 범위, 모양 설정이 모두 유지됩니다. 자르는
범위만 다듬을 때 `preserveOrientation:true`를 쓰면 현재 카메라의 방향과 기울기를 유지합니다.
`atomDisplayMode:"2d"`는 화면 전체를 조명 없는 평면 2D 도형으로 바꾸고, `"3d"`는 재질이 적용된 입체로
되돌립니다.

정합 셀 찾기와 만들기, 선택 사항인 `(hkl)` 이동 맵, 볼륨 데이터 불러오기, 호환되는 격자의 합성, isosurface
설정과 제거, RDF 계산도 할 수 있습니다. `describe().analysis`는 정합과 레지스트리 모드 상태, 볼륨 데이터셋
정보, 현재 RDF 요약을 반환합니다. 큰 수치 격자를 에이전트 컨텍스트에 넣지는 않습니다.
`export()`는 이미지, 동영상, POSCAR, ASE Pickle, Blender, Rhino 3DM, OBJ, 독립 실행형 HTML, `.vase`, 시각
설정과 RDF, 정합, 레지스트리 CSV를 내보냅니다. 렌더링과 이미지 내보내기는 사람이 쓰는 내보내기 화면과 같은
캡처 과정을 거칩니다.

`describe()`는 프로그램이 상태를 읽을 때 가장 먼저 쓰는 출력입니다. 문서, 모드, 프레임, 원자 식별 정보,
요청했을 때의 위치, 셀/PBC, 구속 조건, 속성, 선택, 측정, 표시, 카메라, 이미지 내보내기 상태가 들어 있습니다.
볼륨 데이터셋의 메타데이터와 RDF의 곡선 이름, 컷오프 정보, 경고, 프레임도 나옵니다. `apply()`는 바뀐 상태와
리비전을 반환합니다. 사람과 에이전트의 수정은 따로 분류합니다. 화면의 변경이 확정되면 하나로 묶어 문서와
작업 공간 스트림에 알리고, 정해진 길이의 기록에 남깁니다. `render()`와 `export()`는 data URL과 함께 파일
이름, MIME 형식, 바이트 수, 형식, 해당하면 크기를 반환합니다.

WebSocket은 구조 최적화의 진행 상황을 보내고 브라우저 문서와 작업 공간이 열려 있는 동안을 관리합니다.
연결된 마지막 브라우저 문서를 닫으면 잠시 재연결을 기다린 뒤 대기 중인 호출을 끝냅니다.
