# Skill 설치와 에이전트 연결

에이전트가 v_ase 사용법을 알 수 있도록 먼저 과학 작업용 Skill을 설치하고,
실행 중인 도구를 호출할 수 있도록 MCP를 연결하세요. Skill 설치 프로그램은
과학 계산용 Python 런타임을 설치하지 않으며 MCP 서버도 등록하지 않습니다.

데스크톱 앱과 Python 패키지에는 각 버전에 맞는 안내가 들어 있습니다.
MCP로 연결된 에이전트는 `vase_read_guide(topic="skill")`로 읽을 수 있습니다.

## 런타임과 맞는 Skill 고르기

| v_ase를 실행하는 곳 | Skill이 있는 곳 |
| --- | --- |
| 데스크톱 앱 | 아래 **MCP 등록하기** 절에 나오는 내장 Python 경로를 사용합니다. |
| Python 또는 Jupyter | v_ase를 설치한 Python 환경을 사용합니다. |
| 소스 체크아웃 | 해당 체크아웃의 `v_ase/skills` 디렉터리를 사용합니다. |

## npx로 Skill 설치하기

이 설치 방법은 선택 사항이며 Node.js **22.20 이상**이 필요합니다. v_ase 자체는
Node.js 없이 실행됩니다. 사용하는 코딩 클라이언트를 고르세요. 아래 예시는 세
클라이언트 모두에 설치하고 모든 프로젝트에서 Skill을 쓸 수 있게 합니다.

v_ase를 설치한 Python으로 Skill의 위치를 확인하세요.

```bash
python -c "from importlib.resources import files; print(files('v_ase') / 'skills')"
```

출력된 디렉터리를 `PATH_TO_SKILLS` 자리에 넣으세요. 소스 체크아웃에서는
`./v_ase/skills`를 그대로 쓰면 됩니다.

```bash
npx skills@latest add "PATH_TO_SKILLS" --skill visualizing-atomic-structures-with-v-ase -a claude-code codex cursor -g -y
```

쓰지 않는 클라이언트는 빼세요. 현재 프로젝트에만 설치하려면 `-g`를,
설치 프로그램의 선택 내용을 직접 확인하려면 `-y`를 빼세요.

전역으로 설치해 추적 중인 Skill은 `npx skills@latest update -g -y`로 업데이트합니다.
버전을 고정한 저장소를 쓰는 방법은 설치 프로그램의
[소스 형식, 설치 범위, 클라이언트 옵션](https://github.com/vercel-labs/skills/blob/main/docs/commands.md)에
나와 있습니다. 이 명령은 내 컴퓨터의 코딩 클라이언트에 적용됩니다. ChatGPT 웹과 앱에서는
[MCP/플러그인 연결](chatgpt-local.md)을 사용하세요.

## 맞는 런타임 설치하기

릴리스 버전은 Python 3.10 이상인 환경에 설치하세요.

```bash
python -m pip install "v_ase-gui[mcp]"
v_ase --version
```

개발 버전을 쓰려면 현재 소스를 설치하고 같은 소스의 Skill을 고르세요.

```bash
python -m pip install "v_ase-gui[mcp] @ git+https://github.com/lgyEthan/v_ase.git@main"
```

이미 받아 둔 소스 체크아웃에서는 `python -m pip install '.[mcp]'`를 실행하면 됩니다.
Rhino 내보내기가 필요하면 `rhino` 추가 의존성도 설치하세요. 데스크톱 앱에는 Python과
MCP 어댑터가 들어 있습니다. 데스크톱 앱만 설치했다면 아래의 내장 Python 경로를 사용하세요.

## MCP 등록하기

코딩 클라이언트의 MCP 설정에 서버를 추가하세요. 관계없는 기존 서버는 그대로 둡니다.
Python CLI를 설치했다면 stdio 설정은 다음과 같습니다.

```json
{
  "mcpServers": {
    "v_ase": {
      "command": "v_ase",
      "args": ["mcp", "--discovery", "all"]
    }
  }
}
```

널리 쓰이는 JSON 형식입니다. 설정 형식이 다른 클라이언트에서도 실행 파일과 인수 목록은
같습니다. 클라이언트가 터미널의 PATH를 이어받지 않으면 실행 파일의 절대 경로를 적으세요.
이 설정은 MCP 서버가 직접 관리하는 GUI를 새로 띄우고, 사람이 열 URL을 stderr에 출력합니다.
GUI 연결을 유지하고 MCP 프로세스도 계속 실행해 두세요.

### 이미 열어 둔 문서 공유하기

데스크톱 앱에서 **도움말 → 에이전트 연결 URL 복사**를 선택하거나,
`v_ase gui STRUCTURE --cli`가 출력한 `command_url`을 복사하세요.
URL 전체를 인수 하나로 넣습니다.

```json
{
  "mcpServers": {
    "v_ase": {
      "command": "v_ase",
      "args": ["mcp", "--connect", "COMMAND_URL", "--discovery", "all"]
    }
  }
}
```

`COMMAND_URL`을 실제 값으로 바꾸세요. 어댑터는 열려 있는 문서나 작업 공간에 연결되며
구조를 바꾸지 않습니다. 앱을 다시 시작하면 URL이 달라집니다. 이렇게 연결한 어댑터를
종료해도 기존 GUI는 계속 실행됩니다.

**데스크톱 앱만 설치한 경우** 앱에 내장된 Python 실행 파일을 `command`로 지정하고,
인수 목록에서 `mcp` 앞에 `-m`, `v_ase.cli`를 넣으세요.

```json
{
  "mcpServers": {
    "v_ase": {
      "command": "/Applications/v_ase.app/Contents/Resources/python/bin/python3",
      "args": ["-I", "-B", "-X", "utf8", "-m", "v_ase.cli", "mcp", "--connect", "COMMAND_URL", "--discovery", "all"]
    }
  }
}
```

macOS에서 앱을 별도 사본으로 설치했거나 다른 곳으로 옮겼다면 경로를 그에 맞게 고치세요.
Windows에서는 설치된 앱 디렉터리 안의 `resources\python\python.exe`를 쓰고 인수 목록은
그대로 둡니다. JSON 인수 문자열 안에는 셸용 따옴표를 넣지 마세요. 이렇게 하면 앱 전용
의존성과 소스 버전이 서로 어긋나지 않습니다. [MCP 수명 주기와 전송 방식](ai-tools.md)

## 연결 확인하기

1. 출력된 URL을 브라우저에서 여세요. 이미 열어 둔 GUI가 있다면 그대로 두세요.
2. 클라이언트에 호출 가능한 `vase_…` 도구가 나오는지 확인하세요. 엔드포인트에
   접속된다는 사실만으로는 GUI가 준비됐는지 알 수 없습니다.
3. 에이전트에게 설치된 Skill과 간결한 장면 스냅샷을 읽게 하세요. 클라이언트가 Skill을
   불러오지 않았다면 `vase_read_guide(topic="skill")`로 런타임에 들어 있는 사본을
   읽을 수 있습니다.
4. 시험 삼아 그림을 하나 만들어 보세요. 상태를 살펴보고, 리비전을 확인하면서 표시 설정을
   바꾼 다음 렌더링된 이미지를 확인합니다. 편집할 때는 살펴본 문서의 ID와 리비전을
   그대로 넣으세요.

어댑터가 도구 규약 불일치를 보고하면 검사를 느슨하게 하지 말고 런타임과 어댑터를 함께
업데이트하세요. 클라우드에서 동작하는 ChatGPT는 문서에 나온 터널/플러그인 연결을 써야 합니다.
클라우드의 localhost로는 내 컴퓨터의 데스크톱 앱에 접속할 수 없습니다.

에이전트에게 읽힐 첫 문서로는
[`llms.txt`](https://raw.githubusercontent.com/lgyEthan/v_ase/main/llms.txt)를 사용하세요.
