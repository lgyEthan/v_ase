# Jupyter와 원격 파일

Jupyter 안에 가벼운 대화형 모델을 띄우거나 외부 브라우저에서 전체 작업 공간을 열 수 있습니다.
데이터가 SSH 호스트에 있다면 파일 읽기와 분석을 그 호스트에서 실행할 수도 있습니다.

```{contents} 이 페이지의 내용
:local:
:depth: 1
```

## Jupyter 자동 감지

실행 중인 Jupyter 커널에서 `view(atoms)`를 부르면 셀 아래에 보기 전용 iframe이 나타납니다.

```python
from ase.build import molecule
from v_ase import view

view(molecule("H2O"))
```

셀 안의 화면에서는 궤도 회전, 이동, 확대와 트래젝토리 재생을 할 수 있습니다. 전체 편집 작업
공간은 들어 있지 않습니다. Jupyter 밖에서는 같은 기본값으로 일반 브라우저 앱이 열립니다.

## `%v_ase`로 표시 방식 정하기

IPython 셸에서 `v_ase`를 import하면 line magic이 등록됩니다.

```python
%v_ase inline
view(atoms)

%v_ase browser
editor = view(atoms, block=False)

%v_ase auto
```

- `inline`: 이후 기본 호출이 iframe으로 표시할 수 있는 핸들을 반환합니다.
- `browser`: 외부 브라우저에서 전체 화면을 엽니다.
- `auto`: 커널 감지 방식으로 돌아갑니다.
- `%v_ase` 또는 `%v_ase status`: 현재 방식을 출력합니다.

자동으로 등록되지 않았다면 직접 등록하세요.

```python
%load_ext v_ase.notebook
```

## 호출마다 표시 방식 바꾸기

`notebook` 인수는 그 호출 한 번에만 우선 적용됩니다.

```python
view(atoms, notebook="inline")   # 또는 True
view(atoms, notebook="browser")  # 또는 False
```

inline 핸들을 셀의 마지막 값으로 두지 않고 변수에 담았다면 직접 표시하세요.

```python
from IPython.display import display

editor = view(atoms, notebook="inline")
display(editor)
```

inline 핸들에는 `notebook_url`이 있고, 일반 작업 공간 핸들에는 전체 `url`이 있습니다.
`block=False`로 오래 쓴 핸들은 직접 닫아 주세요.

## 노트북으로 편집한 구조 받기

외부 전체 편집기를 열면 브라우저 문서의 작업을 마칠 때까지 셀이 기다리게 할 수 있습니다.

```python
edited = view(atoms, notebook="browser", viz_only=False, block=True)
```

노트북을 계속 실행하면서 필요할 때 핸들에서 구조를 읽고 닫을 수도 있습니다.

```python
editor = view(atoms, notebook="browser", viz_only=False, block=False)
current = editor.get_atoms()
editor.close()
```

## 명령 하나로 원격 파일 열기

로컬과 SSH 호스트에 같은 버전의 v_ase를 설치한 뒤 로컬 터미널에서 실행하세요.

```bash
v_ase gui USER@SERVER:/absolute/path/to/STRUCTURE
```

SSH 설정의 별칭도 쓸 수 있습니다.

```bash
v_ase gui physics:/data/run-42/trajectory.extxyz
```

v_ase는 비공개 루프백 주소를 고르고 원격 백엔드를 시작합니다. 백엔드와 포트 포워딩은 SSH 연결
하나로 처리하고, 브라우저는 로컬에서 엽니다. 클러스터 별칭이 로그인을 여러 노드로 나눌 때는
시작과 포워딩이 같은 연결에 있어야 서로 다른 노드로 갈라지지 않습니다.

## 어느 컴퓨터에서 처리하나

| 원격 호스트 | 로컬 컴퓨터 |
| --- | --- |
| 원본 파일 읽기와 ASE 파싱 | 브라우저 화면 |
| 인덱스를 쓰거나 필요할 때만 읽는 트래젝토리 접근 | WebGL 렌더링 |
| 볼륨 데이터 샘플링과 isosurface | 카메라와 마우스 조작 |
| RDF, 레지스트리, 구조 최적화 등 백엔드 계산 | 인코딩하기 전 최종 브라우저 화면 캡처 |

원본 파일은 로컬에 일반 파일로 내려받지 않습니다. 원격 세션은 요청한 프레임이나 계산 결과만
암호화된 터널로 보냅니다. 원격 백엔드가 만든 내보내기 파일은 출력 형식이 지원하는 방식에 따라
로컬 브라우저나 명령으로 저장할 수 있습니다.

## 원격 Python 지정하기

비대화형 SSH 세션은 `.bashrc`를 읽지 않거나 Conda 환경을 활성화하지 않을 수 있습니다. 이번 실행에
쓸 Python 실행 파일을 정확히 지정하세요.

```bash
v_ase gui physics:/data/POSCAR \
  --remote-python /home/user/miniconda3/envs/vase/bin/python
```

같은 호스트 이름에 계속 쓰려면 저장해 두세요.

```bash
v_ase remote configure physics \
  --python /home/user/miniconda3/envs/vase/bin/python

v_ase remote show physics
v_ase gui physics:/data/POSCAR
```

실행 파일은 절대 경로로 적고, 그 환경에 호환되는 v_ase가 설치돼 있어야 합니다. 새로 추가된
백엔드 기능이나 브라우저 스키마를 쓰려면 양쪽을 모두 업데이트하세요.

## 중계 호스트와 SSH 설정

키, 별칭, `ProxyJump`, 호스트 확인 같은 접속 설정은 `~/.ssh/config`에 두세요. v_ase는 `:` 왼쪽에
적은 호스트 이름을 그대로 SSH에 넘깁니다. 비밀번호나 개인 키는 저장하지 않습니다.

예를 들면 다음과 같습니다.

```text
Host compute
    HostName compute.internal.example
    User researcher
    ProxyJump login.example
```

```bash
v_ase gui compute:/scratch/run/POSCAR
```

## 화면 없는 환경에서 직접 연결하기

화면이 없는 로컬 세션이거나 접속 경로를 직접 관리한다면 다음과 같이 실행하세요.

```bash
v_ase gui /absolute/path/to/FILE --no-browser
```

출력된 URL은 루프백에서만 열립니다. 신뢰할 수 없는 네트워크에 연결하거나 공개하지 마세요. 직접
터널을 만들어야 한다면 인증된 SSH 연결로 해당 포트를 포워딩하세요.

## 큰 트래젝토리 다루기

원격 세션은 트래젝토리 크기와 관계없이 프레임을 스트리밍합니다. 보기 모드에서는 인덱스를 쓰는
XDATCAR 리더와 ASE 기본 `.traj` 리더가 필요한 프레임만 요청합니다. 호환되는 숫자형 LAMMPS dump는
바이트 위치 인덱스를 씁니다. 편집 모드로 들어가면 모든 프레임을 메모리에 올릴 수 있습니다. 원자
구성이나 트래젝토리를 실제로 바꾸려면 편집할 수 있는 객체가 필요하기 때문입니다.

아주 큰 원격 트래젝토리는 보기 모드에서 살펴보고 분석하세요. 원자를 추가하거나 삭제해야 한다면
대상 프레임만 별도의 편집 문서로 여세요.

## 실패했을 때와 정리

브라우저가 자동으로 열리지 않아도 쓸 수 있는 로컬 URL은 화면에 남습니다. 연결된 마지막 작업
공간을 정상적으로 닫으면 SSH 연결과 원격 프로세스도 정리됩니다. 기다리지 않는 세션이나 화면 없는
세션은 `Ctrl+C`로 중단하세요.

원격 실행 파일을 찾지 못하는 경우, 버전 불일치, 쓸 수 없는 포워딩 포트, 호스트 키 문제,
로드밸런서 때문에 터널이 어긋나는 경우는 [문제 해결](troubleshooting.md)에서 다룹니다.
