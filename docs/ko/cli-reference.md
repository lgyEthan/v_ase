# 명령줄

`v_ase` 실행 파일에는 `gui`, `remote`, `api`, `mcp`, `chatgpt` 명령이 있습니다.
설치한 버전의 옵션은 `v_ase COMMAND --help`로 확인하세요.

```{contents} 이 페이지의 내용
:local:
:depth: 1
```

## 기본 문법

```text
v_ase [-h] [--version] {mcp,chatgpt,gui,remote,api} ...
```

ASE-GUI처럼 쓸 수 있도록, 첫 인수가 옵션이 아니면 `gui`가 생략된 것으로 봅니다.

```bash
v_ase POSCAR
# 다음과 같습니다
v_ase gui POSCAR
```

## `v_ase gui`

```text
v_ase gui [FILE] [OPTIONS]
```

파일을 주지 않으면 편집할 수 있는 빈 작업 공간이 열립니다. 로컬 파일은 `--interactive`가 없으면
보기 모드로 열립니다. `HOST:/absolute/path`는 SSH 호스트에서 백엔드를 시작하고, 화면은 로컬
브라우저에 그립니다.

### 입력과 출력

| 옵션 | 의미 |
| --- | --- |
| `FILE` | 구조, 트래젝토리, `.vase`, 프로젝트 HTML, 볼륨 데이터 파일 또는 원격 대상(생략 가능) |
| `-i INDEX`, `--index INDEX` | ASE 읽기 인덱스. `:` 모든 프레임(기본값), `-1` 마지막 프레임, 정수 한 프레임 |
| `-o PATH`, `--output PATH` | 편집을 마친 구조를 저장 |
| `--format FORMAT`, `--input-format FORMAT` | 자동으로 고른 입력 형식을 대신 지정 |
| `--output-format FORMAT` | 자동으로 고른 ASE 출력 형식을 대신 지정 |
| `--volumetric-precision fp32\|fp64` | 스칼라 격자의 메모리와 정밀도 선택. 기본값 `fp32` |

자주 쓰는 형식 이름은 `POSCAR`, `XDATCAR`, `vasprun.xml`, `lammpstrj`, `data`, `traj`, `xyz`,
`extxyz`, `CHG`, `CHGCAR`, `PARCHG`, `LOCPOT`, `ELFCAR`, `cube`, `xsf`, `vase`, `html`입니다.
`vasp-xml`, `lammps-data` 같은 ASE 형식 이름도 그대로 쓸 수 있습니다.

### 브라우저와 실행 방식

| 옵션 | 의미 |
| --- | --- |
| `--port PORT` | 빈 포트를 자동으로 고르지 않고 지정한 루프백 포트를 사용 |
| `--no-browser` | 브라우저를 열지 않고 URL을 출력 |
| `--no-block` | 문서가 닫히기를 기다리지 않음. 로컬 프로세스와 서버는 중단할 때까지 유지 |
| `--stream-frames` | 트래젝토리 좌표를 브라우저에 미리 담지 않고 프레임마다 전송 |

서버는 항상 `127.0.0.1`에만 열립니다. 기본 방식에서는 연결된 마지막 v_ase 브라우저 페이지를
닫을 때 결과를 저장하고 프로세스를 끝냅니다.

### 첫 화면과 편집 모드

| 옵션 | 의미 |
| --- | --- |
| `--show-bonds` | 추정한 결합을 표시한 채 시작(기본값) |
| `--hide-bonds` | 결합을 숨긴 채 시작 |
| `--hide-cell` | 단위 셀을 숨긴 채 시작 |
| `--hide-axes` | 축을 숨긴 채 시작 |
| `--interactive` | 수정, 실행 취소, 구속 조건, 구조 최적화를 쓸 수 있는 편집 모드로 시작 |

프로젝트나 가져온 시각 설정에 값이 저장돼 있으면 그 값을 따를 수 있습니다.

### 프로그램과 함께 쓰기

`--cli`는 브라우저를 자동으로 열지 않고 다음을 출력합니다.

1. stdout 첫 줄에 접속 정보를 담은 JSON 핸드셰이크 하나
2. 이후 변경 이벤트를 담은 `v_ase.collaboration.v1` NDJSON

자연어를 해석하거나 stdin으로 명령을 받지는 않습니다. 외부 에이전트는 핸드셰이크에 있는 루프백
`command_url`로 구조화된 JSON을 보냅니다. 보통 `v_ase api`를 씁니다. 상태 메시지는 stderr에
기록하므로 stdout은 프로그램이 그대로 읽을 수 있습니다.

```bash
v_ase gui structure.vasp --interactive --cli
```

핸드셰이크의 `human_url`을 열면 같은 문서에서 함께 작업할 수 있습니다.

## 원격 경로와 실행 환경

원격 세션을 시작합니다.

```bash
v_ase gui USER@HOST:/absolute/path/to/trajectory.extxyz
```

원격 컴퓨터에도 같은 버전의 v_ase를 설치해야 합니다. 비대화형 SSH 셸이 원하는 실행 파일을 찾지
못하면 이번 실행에 쓸 Python을 지정하세요.

```bash
v_ase gui physics:/data/POSCAR \
  --remote-python /home/user/miniconda3/envs/vase/bin/python
```

## `v_ase remote`

호스트 이름마다 쓸 Python 실행 파일을 저장합니다.

```bash
v_ase remote configure physics \
  --python /home/user/miniconda3/envs/vase/bin/python

v_ase remote show
v_ase remote show physics
v_ase remote remove physics
```

실행할 때 준 `--remote-python`이 저장된 값보다 우선합니다. 설정에는 호스트 이름과 Python의 절대
경로만 들어가며, 로컬 사용자 설정 폴더에 저장됩니다. SSH 인증 정보나 연구 파일은 복사하지
않습니다.

## `v_ase api`

```text
v_ase api COMMAND_URL METHOD [OPTIONS]
```

`COMMAND_URL`은 `v_ase gui ... --cli`가 출력한 첫 줄에 있습니다. 쓸 수 있는 메서드는 다음과
같습니다.

| 메서드 | 용도 |
| --- | --- |
| `ready` | 실행 중인 브라우저 문서와 연결될 때까지 대기 |
| `schema` | 간략한 작업·내보내기 목록이나 특정 작업의 입력 형식 읽기 |
| `describe` | 상태 프로필 하나와 현재 리비전 읽기 |
| `capabilities` | 현재 기능 목록을 간략히 읽기. 전체 목록은 연동을 점검할 때만 요청 |
| `documents` | 작업 공간의 문서 목록 |
| `activate` | 다음 명령을 실행할 문서 활성화 |
| `newDocument` | 빈 문서 만들기 |
| `apply` | 표시, 선택, 카메라, 구조 작업 적용 |
| `render` | 이미지 저장과 같은 경로로 화면 캡처 |
| `export` | 지정한 형식으로 과학 데이터, 미디어, 프로젝트 내보내기 |

### 매개변수

JSON 값을 직접 넘기거나 UTF-8 파일에서 읽습니다.

```bash
v_ase api "$COMMAND_URL" schema --operation-schema move-selection
v_ase api "$COMMAND_URL" describe --profile structure --include-positions

v_ase api "$COMMAND_URL" apply \
  --params-file command.json
```

옵션 없이 `schema`나 `describe`를 부르면 간략한 요약을 반환합니다. 필요한 스키마만 읽는 옵션은
`--operation-schema NAME`, `--export-schema FORMAT`, `--schema-method apply|describe|render`이며
여러 번 쓸 수 있습니다. `--full-schema`는 연동을 점검할 때만 쓰세요. `describe`의 프로필은
`summary`, `structure`, `appearance`, `bonding`, `render`, `analysis`, `full`입니다. 필요하면
`--include-positions`, `--include-properties`, `--include-overrides`를 더하세요. 명령줄의 `apply`는
기본으로 요약과 `mutation.changedPaths`를 반환합니다. 다른 프로필은 `--response-profile`로 고릅니다.

`--timeout SECONDS`의 기본값은 300이고 최댓값은 1800입니다.

### 반환된 데이터 저장하기

`render`와 `export`는 data URL을 반환할 수 있습니다. 파일로 바로 저장하려면 다음과 같이 하세요.
저장이 중간에 끊겨도 불완전한 파일이 남지 않습니다.

```bash
v_ase api "$COMMAND_URL" render \
  --params-file render.json \
  --save figure.webp
```

`--save`는 이미 있는 파일을 덮어쓰지 않습니다. 저장할 위치를 확인했고 정말 바꿀 생각일 때만
`--force`를 더하세요.

`--save`가 없으면 render/export의 `dataUrl` 값은 stdout에서 빠집니다. Base64가 터미널이나 AI
컨텍스트에 들어가지 않게 하기 위해서입니다. 연동 프로그램에 원본 URL이 꼭 필요할 때만
`--print-data-url`을 쓰세요.

### 리비전을 확인하며 수정하기

`describe`에서 현재 collaboration 리비전을 읽고, 다음 `apply`에 `expectedRevision`으로 넣으세요.
그 사이 연구자가 GUI에서 먼저 수정했다면 오래된 명령은 적용되기 전에 거부됩니다. 상태를 다시
읽고 새 리비전을 기준으로 작업을 정하세요.

전체 작업 순서와 JSON 형식은 [AI 에이전트와 작업하기](ai-agents.md)에 있습니다.

## 종료 코드와 오류

구문·JSON 오류나 실패한 명령은 0이 아닌 코드를 반환하고 stderr에 짧은 원인을 기록합니다.
`api --params`는 JSON 오류의 줄과 열을 알려 줍니다. `--save`가 실패해도 바이너리 데이터가 stdout에
텍스트로 쏟아지지 않습니다.

시작할 때 NumPy/SciPy/matscipy 바이너리가 서로 맞지 않으면, 파일을 읽기 전에 환경을 고치는
명령을 바로 보여 줍니다. [문제 해결](troubleshooting.md)을 보세요.

(offline-trajectory-calculations)=

## 오프라인 트래젝토리 계산

v_ase를 설치한 Python에서 `python -m v_ase.trajectory_analysis --help`를 실행하세요.
[dump와 데이터 파일](lammps.md), [용융 NaCl 트래젝토리](diffusion.md),
[Cu 트래젝토리](crystallinity.md)를 작업 폴더에 저장합니다. 출력 파일 이름은 아직 쓰지 않은
것으로 고르세요.

```bash
python -m v_ase.trajectory_analysis rdf sample.lammpstrj --units metal --data system.data --group-by type --norm lammps --bins 58 --cutoff 5.79 --cn -o pairs.csv
python -m v_ase.trajectory_analysis msd molten-NaCl.traj --label Cl --fit 3 21 -o fit.json
python -m v_ase.trajectory_analysis order Cu_EMT_interface.traj --k 12 -o order.json
```

첫 명령은 저장된 프레임마다 정규화한 곡선을 평균합니다. 묶는 기준은 `--group-by label`이나
`--group-by element`로 바꿀 수 있습니다. RDF와 order에서 `--start`와 `--end`는 1부터 세며 양 끝을
포함합니다. `--stride`는 그 범위에서 프레임을 일정 간격으로 고릅니다. MSD에는 연속으로 저장된
프레임이 필요하고, `--fit`은 시간 지연(lag) 구간을 정합니다. 이때 1이 지연 0입니다. 저장된 표본
사이의 실제 시간을 알고 있을 때만 `--dt-fs`를 넣으세요. 경계를 넘은 이동이 이미 반영된 연속
Cartesian 경로라면 `--unwrapped`를 쓰세요.

기본 dump 리더는 호환되는 텍스트 트래젝토리의 인덱스를 만듭니다. ID나 type 구성이 프레임마다
바뀌면 `--edit`로 선택한 입력 프레임을 모두 메모리에 올리세요. `--mapping`은 type을 키로 쓰는 JSON
파일을 받습니다. 예: `{"2":{"element":"O","label":"O_light"}}`. 서로 어긋나는 지정이 있으면
적용하기 전에 GUI에서 경고를 확인하세요. 입력 스크립트는 실행하지 않습니다.
