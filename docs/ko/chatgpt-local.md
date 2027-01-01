# 내 컴퓨터의 v_ase에 ChatGPT 연결하기

**ChatGPT 대화**에서 내 컴퓨터에 열린 v_ase 문서를 다룰 수 있습니다.
장면을 살펴보고, 그림을 바꾸고, 이미지를 렌더링하는 동안에도 같은 GUI에서
직접 편집할 수 있습니다.

**개인용 연결 · macOS와 Linux용 로컬 실행기, Windows용 로컬 확인**

```{figure} ../assets/chatgpt-local.*
:alt: ChatGPT가 비공개 터널을 거쳐 로컬 v_ase MCP 어댑터와 공유 GUI에 연결되는 모습
```

[설치](#1-install-a-private-local-runtime) · [계정 설정](#3-create-and-associate-your-tunnel) · [평소 사용법](#daily-use-one-launcher) · [다른 컴퓨터](#a-second-computer-or-another-person)

## 준비물

| 내 컴퓨터 | 내 계정 |
| --- | --- |
| Python 3.10 이상, MCP 의존성을 포함한 v_ase | ChatGPT 개발자 모드(Developer mode) 사용 권한 |
| OpenAI의 `tunnel-client` 프로그램 | 내 ChatGPT 작업 공간과 연결된 터널 |
| 열려 있는 v_ase GUI와 실행 중인 터미널 | 권한이 있는 터널 런타임 API 키 |

터널 클라이언트를 설치해도 **터널, 키, ChatGPT 연결은 생기지 않습니다**. 플러그인을 설치해도
**Python은 설치되지 않습니다**. 아래의 컴퓨터 설정과 계정 설정을 한 번 마치면 다음부터는
실행기만 켜면 됩니다.

아래 경로는 모두 일반적인 기본값입니다. `YOUR_TUNNEL_ID`와 `YOUR_REGISTERED_APP_ID`는 본인의
값으로 바꿔 넣을 자리입니다. 제작자의 연결 정보는 들어 있지 않습니다. 명령 블록마다
**복사** 버튼이 있습니다.

(1-install-a-private-local-runtime)=
## 1. 전용 로컬 런타임 설치하기

새 설정 폴더에서 터미널을 열고 Python 3.10 이상이 있는지 확인하세요.

```bash
python3 --version
```

연결에서 접근할 구조 파일을 둘 폴더를 만드세요.

```bash
mkdir -p "$HOME/vase-workspace"
```

[v_ase 릴리스](https://github.com/lgyEthan/v_ase/releases)에서 사용할 버전의
**Source code (zip)** 파일을 내려받아 압축을 푸세요. `pyproject.toml`이 있는 디렉터리에서 설치
프로그램을 실행합니다.

```bash
python3 v_ase/chatgpt_bootstrap.py --workspace "$HOME/vase-workspace"
```

버전이 맞는 wheel이 있다면 `--source /path/to/package.whl`을 추가해 그 파일을 전용 환경에 설치할
수 있습니다.

**예상 결과:** `~/.local/share/v_ase/chatgpt/` 아래에 격리된 런타임과 실행기가 생깁니다. 기존
conda/DFT 환경은 바뀌지 않습니다. 이 단계에서 `awaiting_tunnel_id`가 나올 수 있습니다. 터널 ID는
3단계에서 넣습니다. ChatGPT에게 구조 파일을 찾으라고 하기 전에 `vase-workspace`에 파일을 복사해
두세요.

## 2. 터널 클라이언트 설치하기

**macOS**에서는 Homebrew로 공식 클라이언트를 설치하세요.

```bash
brew install openai/tools/tunnel-client
```

제대로 설치됐는지 확인합니다.

```bash
tunnel-client --version
```

**Linux**에서는 [공식 Secure MCP Tunnel 안내](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels)에서
환경에 맞는 설치 방법을 따르세요. Windows에서는 v_ase를 설치한 Python 환경의 터미널에서
`v_ase chatgpt start --local-only`를 실행하세요. Ctrl+C를 누르면 실행기가 띄운 프로세스가 멈춥니다.
이 명령은 로컬 MCP만 확인합니다. 원격으로 연결하려면 호환되는 공식 `tunnel-client`가 PATH에 있어야
합니다. 이 페이지의 셸 예시는 macOS/Linux 문법입니다.

(3-create-and-associate-your-tunnel)=
## 3. 터널 만들고 연결하기

1. [Platform → Tunnels](https://platform.openai.com/settings/organization/tunnels)에 로그인하세요.
2. **Create tunnel**을 누르고 아래 항목을 채우세요.
3. 터널을 만든 다음 생성된 `tunnel_…` ID를 복사하세요.

| 항목 | 예시 또는 선택할 값 |
| --- | --- |
| Name | `v_ase-local` |
| Description | `Private MCP connection to my local visualizer` |
| Organizations | 사용할 Platform 조직 |
| ChatGPT workspaces | 이 연결을 사용할 작업 공간 |

**ChatGPT 작업 공간**은 접근 권한을 받을 ChatGPT 계정 또는 작업 공간을 뜻하며, Platform 조직과는
별개입니다. 이름이 “Personal”인 Platform 조직이 있다고 해서 알맞은 ChatGPT 작업 공간이 저절로
정해지지는 않습니다. 선택 창에 알아보기 쉬운 이름 대신 ID가 나올 수도 있습니다. 짐작해서 고르거나
다른 사람의 ID를 쓰지 마세요. 필요한 항목이 없으면 맞는 계정으로 로그인했는지, 그 작업 공간에 접근할
권한이 있는지 확인하세요.

자리표시자를 바꿔 터널 ID를 내 컴퓨터에 저장하세요.

```bash
"$HOME/.local/share/v_ase/chatgpt/runtime/bin/python" \
  "$HOME/.local/share/v_ase/chatgpt/chatgpt_bridge.py" configure \
  --tunnel-id YOUR_TUNNEL_ID
```

**예상 결과:** 로컬 연결 설정에 터널 ID가 들어갑니다. 이 명령은 API 키를 저장하지 않습니다.

## 4. 터널 접근용 키 만들기

1. [Platform → API keys](https://platform.openai.com/settings/organization/api-keys)를 여세요.
2. 터널 사용 권한이 있는 프로젝트에서 비밀 키를 만드세요.
3. 권한은 **Restricted**로 고르세요. 터널 런타임 권한만 켜고 모델, 파일, 학습처럼 관계없는 권한은
   꺼 둡니다.
4. 실행기를 켤 때 다시 입력할 수 있도록 비밀 키를 안전한 곳에 보관하세요.

공식 권한 이름은 런타임 접근용이 **Tunnels: Read + Use**, 터널 생성과 관리용이 **Read + Manage**입니다.
v_ase를 실행하는 키에는 모델 생성 권한이 필요하지 않습니다. 현재 키 편집 화면에 나오는 선택지와
[공식 권한 설명](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels)을 따르세요. 편집
화면에 필요한 터널 권한이 없다면 관계없는 권한을 켜지 말고 프로젝트의 접근 권한을 확인하세요.

비밀 키는 보통 만들 때 한 번만 보입니다. 유효하고 권한이 있는 기존 키는 다시 쓸 수 있으므로 실행할
때마다 새로 만들지 않아도 됩니다. 키는 입력이 보이지 않는 실행기의 터미널 프롬프트에만 입력하세요.
이 안내서나 대화, 저장소에는 절대 적지 마세요.

## 5. v_ase와 터널 시작하기

다음 명령을 실행하세요.

```bash
"$HOME/.local/share/v_ase/chatgpt/start-vase-chatgpt.command"
```

프롬프트에 런타임 키를 입력하고 Enter를 누르세요. 입력하는 동안 화면에는 아무것도 나타나지 않습니다.
실행기는 로컬 MCP 어댑터와 GUI를 먼저 켜고 바깥으로 나가는 터널을 시작합니다. 키는 저장하지 않습니다.

| 화면에 보이는 것 | 의미 |
| --- | --- |
| `local_ready` | MCP와 버전이 맞는 GUI 백엔드에 접속할 수 있습니다 |
| `tunnel_ready` | 공식 터널 클라이언트의 준비 상태 검사를 통과했습니다 |
| v_ase 브라우저 탭 | 장면을 다루고 렌더링하려면 계속 열어 두세요 |

**터미널을 계속 켜 두고 컴퓨터가 잠들지 않게 하세요.** `Ctrl+C`를 누르면 이 실행기가 띄운 프로세스가
멈춥니다. GUI 탭을 닫아도 백엔드는 계속 실행됩니다. 출력된 사용자용 URL을 다시 열면 브라우저 렌더러가
다시 연결됩니다. 터널이 준비됐다는 표시만으로 장면을 렌더링할 수 있다고 볼 수는 없습니다.

## 6. ChatGPT에 연결 추가하기

1. ChatGPT에서 **Settings → Security and login → Developer mode**를 여세요.
2. [ChatGPT Plugins](https://chatgpt.com/plugins)를 열고 더하기 버튼을 누르세요.
3. `v_ase Local` 같은 이름과 짧은 설명을 입력하세요.
4. **Connection**에서 **Tunnel**을 고른 다음 터널 ID를 선택하거나 입력하세요.
5. 연결을 만들고 발견된 도구를 확인하세요.

3단계에서 연결한 것과 같은 ChatGPT 작업 공간을 사용하세요. 개발자 모드를 쓸 수 있는지는 계정이나 작업
공간의 정책에 따라 다릅니다. 현재 화면의 정확한 이름은
[OpenAI 연결 안내](https://developers.openai.com/plugins/deploy/connect-chatgpt)에서 확인하세요.

## 7. 실제 구조로 시험하기

{download}`페로센 예제 <../assets/examples/ferrocene.traj>`를 `vase-workspace`에 내려받고 로컬 GUI에서
여세요. ChatGPT에서 새 **Chat** 대화를 시작하고 v_ase 연결을 켠 다음 이렇게 보내세요.

```text
현재 v_ase 장면을 살펴보고 원자 수와 리비전을 알려 줘.
좌표는 그대로 두고, 배경을 흰색으로 바꾸고 결합을 표시해서
1000 × 800 이미지로 렌더링해 줘. 렌더링한 결과도 확인해 줘.
```

**예상 결과:** 페로센 파일에는 원자가 **21개** 있습니다. ChatGPT는 구조화된 장면 상태를 읽고 열려 있는
GUI에서 렌더링한 이미지를 만듭니다. 이미지 크기가 요청과 같은지, GUI에도 같은 모양으로 보이는지
확인하세요.

구조를 실제로 바꾸려면 편집해 달라고 분명히 말하고 [회전 예제](rotate.md)를 따라 해 보세요. 도구의 처리
기록이나 저장 경로만으로는 렌더링한 이미지를 확인했다고 볼 수 없습니다.
[MCP로 장면 다루기](ai-scene.md)

(daily-use-one-launcher)=
## 평소에는 실행기 하나만

처음 설정을 마친 뒤에는 같은 실행기를 켜고 기존 키를 입력하세요. GUI를 열고 ChatGPT에서 연결을 켜면
됩니다. 쓸 때마다 새 터널을 만들거나 플러그인을 다시 등록할 필요는 **없습니다**.

```bash
"$HOME/.local/share/v_ase/chatgpt/start-vase-chatgpt.command"
```

터미널에 다른 conda 환경이 활성화되어 있어도 v_ase는 전용 환경에서 실행됩니다. 시뮬레이션 환경은 그곳에
설치된 계산기(calculator)를 GUI에서 써야 할 때만 필요합니다.

(a-second-computer-or-another-person)=
## 다른 컴퓨터나 다른 사람이 쓸 때

| 항목 | 내가 두 번째 컴퓨터에서 쓸 때 | 다른 사람이 처음 시작할 때 |
| --- | --- | --- |
| v_ase 런타임과 터널 클라이언트 | 그 컴퓨터에 설치 | 그 컴퓨터에 설치 |
| 터널 ID | 권한이 있는 내 터널을 이어서 사용 | 권한이 있는 본인 터널을 새로 생성 |
| 런타임 키 | 유효하고 권한이 있는 키를 다시 쓰거나 그 기기용으로 발급 | 권한이 있는 본인 키 사용 |
| ChatGPT 연결 | 같은 작업 공간의 기존 연결 사용 | 본인 작업 공간에 등록 |
| 로컬 설정 | ID와 그 컴퓨터의 구조 폴더 설정 | 본인 값으로 설정 |

다른 컴퓨터로 옮길 때는 **이전 컴퓨터의 실행기를 먼저 멈추세요**. 이 안내에서는 호출이 항상 같은 문서에
닿도록 터널 하나에 컴퓨터 한 대만 켜 둡니다. 두 컴퓨터를 따로 제어하려면 터널과 ChatGPT 연결을 각각
만드세요.

새 컴퓨터에서 1–2단계를 마치고 3단계의 방법으로 기존 ID를 설정한 뒤 5단계를 실행하세요. 터널이나
플러그인을 설치해도 기존 컴퓨터의 파일과 Python 환경은 옮겨지지 않습니다.

## 선택: 기존 과학 계산 환경 사용하기

기존 GUI를 그 환경의 ASE 계산기(calculator)와 함께 실행해야 할 때만 이 방법을 쓰세요. 먼저 그 환경에
호환되는 v_ase를 설치합니다. 구조 파일이 있는 디렉터리에서 그 환경의 GUI를 시작하세요.

```bash
v_ase gui ferrocene.traj --cli --interactive
```

프로세스를 계속 실행해 두고 출력된 `human_url`을 여세요. 이전 터널 실행기는 멈춥니다. 두 번째 터미널에서
자리표시자를 출력된 `command_url`로 바꿔 보조 프로그램을 연결하세요.

```bash
"$HOME/.local/share/v_ase/chatgpt/runtime/bin/python" \
  "$HOME/.local/share/v_ase/chatgpt/chatgpt_bridge.py" configure \
  --connect YOUR_GUI_COMMAND_URL
```

실행기를 다시 시작하세요. API 키와 터널 등록은 그대로입니다. GUI와 MCP 어댑터의 도구 규약은 서로
호환되어야 합니다. 파일은 연결된 GUI의 작업 공간에서 찾습니다.

## 선택: 개인용 Skill 묶음 만들기

등록한 MCP 연결은 도구를 제공합니다. 개인용 묶음에는 과학 작업용 Skill과 설치 프로그램도 함께 넣을 수
있습니다. 아래 명령은 묶음을 만들 뿐, ChatGPT 웹에 Skill을 설치하지는 않습니다.

등록한 연결에서 `plugin_asdk_app…`으로 시작하는 기술용 앱 ID를 복사해 아래 자리표시자를 바꾸세요.

```bash
"$HOME/.local/share/v_ase/chatgpt/runtime/bin/python" \
  "$HOME/.local/share/v_ase/chatgpt/chatgpt_bridge.py" plugin \
  --app-id YOUR_REGISTERED_APP_ID
```

`~/plugins/` 아래에 결과가 생기며, 등록한 앱 ID는 `.app.json`에 들어 있습니다. API 키와 Python 환경은
들어 있지 않지만 **여전히 개인용 파일입니다**. 사용할 호스트에 맞는
[플러그인 패키징 및 설치 절차](https://developers.openai.com/plugins/build/plugins)를 따르세요. 이 ZIP을
누구나 쓸 수 있는 연결인 것처럼 배포하지 마세요. 함께 복사된 설치 프로그램은 PyPI에서 호환되는 최신
v_ase 패키지를 받습니다. 특정 로컬 체크아웃이나 wheel을 설치할 때만 `--source`를 사용하세요.

## 문제 해결

로컬 진단을 실행하세요.

```bash
"$HOME/.local/share/v_ase/chatgpt/runtime/bin/python" \
  "$HOME/.local/share/v_ase/chatgpt/chatgpt_bridge.py" doctor
```

| 증상 | 확인할 것 |
| --- | --- |
| `awaiting_tunnel_id` | 3단계를 마치세요. 설치만으로는 터널이 생기지 않습니다 |
| ChatGPT에 터널이 없음 | 계정/작업 공간 연결과 터널 접근 권한 |
| `local_ready`만 나오고 `tunnel_ready`가 없음 | 런타임 키 권한, 네트워크, `tunnel.log` |
| `gui_unavailable` | 맞는 GUI 백엔드를 다시 시작하거나 연결하세요 |
| 도구는 연결되지만 장면 작업이 실패함 | 브라우저에서 GUI를 열고 로딩이 끝날 때까지 기다리세요 |
| 파일을 찾지 못함 | 설정한 작업 폴더 안에 파일을 넣으세요 |
| 런타임이 이미 실행 중 | 그 터미널을 쓰거나, 멈춘 다음 새로 시작하세요 |
| 키를 더는 볼 수 없음 | 새 키를 발급하세요. 대화 기록에서 찾지 마세요 |

로그는 로컬 런타임 디렉터리에 저장됩니다. 공유하기 전에 내용을 직접 확인하세요. 환경에 런타임 키가 이미
있다면 `doctor --online`으로 공식 클라이언트까지 확인할 수 있습니다. 마지막으로는 ChatGPT에서 의도한
문서의 도구를 호출해 성공하는지 확인해야 합니다.

## 개인정보, 배포, 사용량

| 공유해도 되는 것 | 개인이 보관할 것 |
| --- | --- |
| 일반 v_ase 소스, wheel, 설치 프로그램 | 비밀 API 키 |
| 이 안내와 예제 입력 | `connection.json`, 터널 설정, 로컬 경로 |
| 계정 정보가 연결되지 않은 일반 Skill | 등록한 앱 ID가 들어 있는 생성된 묶음 |

런타임 키는 터널을 인증하는 데 쓰입니다. **실행기는 모델 API를 호출하지 않습니다.** 다만 ChatGPT는
프롬프트, 도구 결과, 이미지를 모델 컨텍스트로 처리합니다. “토큰을 쓴다”는 말이 “API 요금이 따로
청구된다”는 뜻은 아닙니다. 일반 **Chat**과 **Work**는 사용량 규칙이 다르니 실제로 쓰는 모드의 한도를
확인하세요. [Chat/Work 모드](https://learn.chatgpt.com/docs/use-chatgpt)와
[사용량 안내](https://learn.chatgpt.com/docs/pricing)를 참고하세요. 터널 요금에 관해 공개적으로 확인되지
않은 내용은 이 안내에서도 보장하지 않습니다.

터널은 바깥으로 나가는 연결만 사용합니다. MCP 서버는 루프백에 머물지만, 도구 결과와 요청한 좌표,
렌더링한 이미지는 ChatGPT로 전송될 수 있습니다. 이 연결로는 데이터를 읽는 것뿐 아니라 허용된 편집과
내보내기도 할 수 있습니다.

Secure MCP Tunnel은 비공개 개발용 연결을 위한 기능이며, 공개 플러그인 디렉터리 배포용이 아닙니다. 각자
본인 계정을 설정할 수 있도록 일반 설치 프로그램을 공유하세요. 공개 플러그인을 만들려면 외부에서 접속할
수 있는 적절한 HTTPS MCP 서비스가 필요합니다.
[공식 터널 적용 범위](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels)

## 도구 업그레이드하기

v_ase를 업그레이드한 뒤에는 로컬 GUI/MCP 프로세스를 다시 시작하세요. ChatGPT에 새 도구가 보이지 않으면
연결에서 발견된 도구 목록을 새로 고치세요. v_ase를 업데이트해도 터널 ID와 키는 그대로 쓸 수 있습니다.
