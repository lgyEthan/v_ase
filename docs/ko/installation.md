# Python 패키지 설치

구조를 열어 보는 것이 목적이라면 데스크톱 앱을 내려받으세요. 스크립트나 노트북에서 ASE 객체를 다루려면 Python 패키지를 설치하세요.

| v_ase를 쓸 환경 | 설치 안내 |
| --- | --- |
| Mac이나 Windows 데스크톱 앱 | [데스크톱 앱 설치](desktop.md). Python이 함께 들어 있습니다. |
| Python, Jupyter, 또는 Linux의 브라우저 | 아래 순서대로 Python 패키지를 설치하세요. |
| 원격 워크스테이션이나 클러스터 | [원격 설정](notebooks-remote.md) |

(pypi-installation)=

## Python으로 설치하기

Python **3.10 이상**이 필요합니다. 패키지를 설치하고 구조를 열어 보세요.

```bash
python -m pip install v_ase-gui
v_ase gui POSCAR
```

wheel 파일을 내려받아 설치할 때는 `python -m pip install` 뒤에 `.whl` 파일의
경로를 적으세요. 소스에서 실행하는 방법은 [기여 안내](https://github.com/lgyEthan/v_ase/blob/main/CONTRIBUTING.md)에 있습니다.

파일 이름 없이 `v_ase gui`만 실행하면 빈 작업 공간이 열립니다. 브라우저에서
작업하는 동안에는 터미널을 닫지 마세요. ASE를 비롯해 필요한 과학 패키지는
자동으로 설치됩니다. Node.js나 온라인 계정은 필요 없습니다.

### 가상 환경 사용하기

환경을 따로 만들면 다른 과학 패키지와 버전이 충돌하지 않습니다.

```bash
python -m venv .venv
```

macOS와 Linux에서는 이렇게 활성화합니다.

```bash
source .venv/bin/activate
```

Windows PowerShell에서는 이렇게 활성화합니다.

```powershell
.\.venv\Scripts\Activate.ps1
```

이제 패키지를 설치하고 버전을 확인하세요.

```bash
python -m pip install v_ase-gui
v_ase --version
```

## Conda 또는 Mamba

```bash
conda create -n vase python=3.12 -y
conda activate vase
python -m pip install v_ase-gui
```

활성화한 환경에서 `python -m pip`를 쓰세요. 그래야 v_ase와 다른 과학 패키지가
같은 Python을 사용합니다.

## Rhino 내보내기 추가하기

Python으로 설치한 v_ase에서 Rhino `.3dm` 파일을 내보내려면 다음을 실행하세요.

```bash
python -m pip install "v_ase-gui[rhino]"
```

데스크톱 앱에는 이 기능이 이미 들어 있습니다. Blender와 OBJ로 내보낼 때는
추가 패키지가 필요 없습니다. [내보내기 안내](export-structures.md)

## 브라우저와 네트워크

Python으로 설치하면 편집기는 브라우저에서 열리고, 데이터는 내 컴퓨터에서
처리됩니다. 브라우저가 자동으로 열리지 않으면 다음과 같이 실행하세요.

```bash
v_ase gui POSCAR --no-browser
```

터미널에 나온 로컬 URL을 같은 컴퓨터에서 여세요. 원격으로 작업한다면
[Jupyter와 원격 파일](notebooks-remote.md)을 참고하세요.

## 운영체제별 참고 사항

WebGL을 켠 브라우저가 필요합니다. 데스크톱 환경이 없는 Linux 서버에서는 원격
작업 방식을 쓰세요. WSL에서 브라우저가 자동으로 열리지 않으면 터미널에 나온 로컬
URL을 직접 여세요. [문제 해결](troubleshooting.md)

## 업그레이드와 제거

```bash
python -m pip install --upgrade v_ase-gui
python -m pip uninstall v_ase-gui
```

원격 컴퓨터를 함께 쓴다면 양쪽을 같은 버전으로 맞추세요.
데스크톱 앱을 업데이트하는 방법은 [데스크톱 앱 설치](desktop.md)에 있습니다.

## 다음 단계

구조를 하나 열고 [첫 단계](quickstart.md)를 따라 해 보세요. 소스 체크아웃과 개발용 패키지는 [기여 안내](https://github.com/lgyEthan/v_ase/blob/main/CONTRIBUTING.md)를 참고하세요.
