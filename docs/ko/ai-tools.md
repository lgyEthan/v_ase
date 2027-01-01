# MCP와 네이티브 함수 도구

ChatGPT 웹이나 앱에서는 [개인용 로컬 터널](chatgpt-local.md)을 설정하세요.
ChatGPT는 내 컴퓨터의 루프백 주소에 직접 접속할 수 없습니다.

v_ase는 사람이 함께 쓰는 GUI를 다루는, 형식이 정해진 도구를 제공합니다. 이 도구들은 CLI나
JavaScript 인터페이스와 같은 과학 연산을 실행하고 같은 리비전 기록을 공유합니다.
v_ase는 모델을 실행하지 않으며 모델 API 키도 필요하지 않습니다.

```{contents} 이 페이지의 내용
:local:
:depth: 1
```

## MCP 클라이언트 설치하고 연결하기

Python 환경에 v_ase와 MCP 어댑터를 설치하세요.

```bash
python -m pip install "v_ase-gui[mcp]"
```

이미 데스크톱 앱을 쓰고 있다면 앱에 내장된 Python으로 연결하세요.
[런타임과 Skill 맞추기](agent-setup.md)

MCP 호스트 설정에 아래 stdio 서버를 추가하세요. 호스트가 터미널 환경을 이어받지 않으면
`v_ase`의 절대 경로를 적습니다.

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

MCP 프로세스는 편집할 수 있는 빈 GUI를 시작하고, AI가 처음 사용할 때 다른 창 뒤에서 페이지를
엽니다. 사람이 열 URL은 stderr에 출력하며 stdout에는 MCP 메시지만 나옵니다. GUI를 쓰는 동안 MCP
연결을 유지하세요. MCP 서버가 직접 띄운 GUI는 서버를 멈추면 함께 종료되지만 내보낸 파일은
남습니다. 파일을 열려면 `--file STRUCTURE`를, 편집 모드로 열려면 `--interactive`를 추가하세요.
에이전트나 사용자가 브라우저를 따로 연다면 `--no-browser`를 사용하세요.

이미 실행 중인 GUI를 MCP 호스트와 공유할 수도 있습니다.

```bash
v_ase gui STRUCTURE --cli
v_ase mcp --connect COMMAND_URL --discovery all
```

`COMMAND_URL`을 첫 번째 프로세스가 출력한 JSON 핸드셰이크의 값으로 바꾸고, `human_url`을
브라우저에서 여세요. 첫 번째 프로세스는 계속 실행해 둡니다. 연결된 MCP 어댑터를 닫아도 기존
GUI는 닫히지 않습니다. 작업 공간 전용 동작은 작업 공간에 연결했을 때만 나옵니다. 문서
엔드포인트는 해당 문서만 제어합니다. GUI와 어댑터의 도구 규약은 같아야 하며, 다르면 편집하기
전에 거부합니다.

### 에이전트가 읽을 수 있는 파일

데스크톱 앱에 연결한 에이전트는 직접 고른 폴더의 파일만 읽습니다. 연결하기 전에
**도움말 → AI 파일 폴더 선택…** 메뉴에서 폴더를 고르세요. 앱을 다시 시작해도 선택이
유지되며, **AI 폴더 공유 중지**를 누르면 접근이 취소됩니다. 에이전트에게는 이 폴더를
기준으로 한 상대 경로를 알려 주세요.

[연결 핸드셰이크](ai-cli.md)의 `typed_tools.mcp`에 나온 명령과 인수는 Python 경로까지
그대로 쓰세요.

내보내기 결과에는 저장된 경로가 함께 나옵니다. 기본 폴더에 쓸 수 없으면
`~/v_ase-artifacts`에 저장합니다. 한 폴더만 쓰게 하려면 `--artifact-dir PATH`를 지정하세요.

## 다른 앱에서 계속 일하기

AI는 내 키보드와 마우스를 쓰지 않고, 화면 맨 앞을 차지하지도 않습니다. 문서를 통해 작업하므로
v_ase 창을 최소화하거나 다른 창으로 가려도 됩니다. 클릭과 입력도 v_ase 페이지 안에서만 합니다.

- 튜토리얼처럼 명령이 여는 창은 지금 쓰는 앱 뒤에 나타납니다. v_ase가 최소화되어 있으면 새 창도
  최소화된 상태로 열립니다.
- 전체 화면 전환은 v_ase로 돌아올 때까지 기다립니다.
- MCP 서버가 브라우저에서 자체 페이지를 열 때는 AI가 처음 사용하는 시점에 백그라운드로 엽니다.

## 필요한 도구만 찾기

`v_ase mcp`는 기본적으로 호출 가능한 도구를 모두 등록합니다. 호스트의 스키마 지연 로딩을 쓰고,
`vase_search_tools`로 후보를 찾은 다음 `vase_tool_schema`로 정확한 정의를 한 번에 최대 네 개까지
읽으세요. 검색 결과는 기본 네 개, 최대 여덟 개입니다. 도구 목록을 등록했다고 해서 전체 스키마를
모델 컨텍스트에 출력할 필요는 없습니다.

`--discovery progressive`는 같은 턴 안에서 목록 변경 알림을 받은 뒤 호출 가능한 도구를 다시
구성한다고 확인된 클라이언트에서 쓸 수 있습니다. 실제로 살펴본 한 코딩 호스트에서는 서버 알림만으로
새 `configure_bonds` 함수를 호출할 수 없었습니다. 클라이언트가 나중에 등록된 도구를 처리하는지
확인하지 않았다면 기본값인 `all`을 사용하세요. 검색 결과가 나오거나 서버가 초기화됐다는
사실만으로는 이 기능이 있다고 볼 수 없습니다.

예를 들어 `configure_bonds`를 검색해 스키마를 읽은 다음, `index_pairs`나 레이블 `pairs`를 넣어
`vase_configure_bonds`를 호출하세요. 셸 명령이나 작업 이름을 담은 JSON 래퍼는 필요하지 않습니다.
도구 입력은 `snake_case`를 쓰고, GUI 상태와 호환용 HTTP/JavaScript API는 기존의 `camelCase` 필드
이름을 그대로 씁니다. 사용자가 정한 원자 레이블과 맵 키는 바뀌지 않습니다.

[기능별 도구](ai-tools-reference.md)에서 연구 작업에 해당하는 도구를 찾을 수 있습니다.
도구가 없다고 해서 숨겨진 브라우저 함수를 호출해서는 안 됩니다.

## 읽고, 편집하고, 확인하기

Skill을 사용하는 에이전트는 작업을 시작할 때 표준 Skill을 한 번 읽으세요. MCP 서버를 설치하면 안내
문서를 읽는 도구가 생기지만, Skill이 에이전트의 컨텍스트에 저절로 들어가지는 않습니다.
클라이언트에 설치된 Skill을 쓰거나 `vase_read_guide(topic="skill", max_characters=12000)`으로 읽고,
필요하면 `nextOffset`을 따라 이어서 읽으세요. 추가 참고 문서는 작업과 관련된 기능만 읽으면 됩니다.

그림을 만들 때는 `vase_scene_snapshot()`부터 호출하세요. 간단한 전환에는 `vase_style_scene`을,
서로 관련된 변경에는 `vase_apply_scene`을 사용합니다. 준비 상태, 되돌리기, 실제 적용 스타일,
형상 조회 한도는 [장면 트랜잭션 안내](ai-scene.md)에 있습니다. 물리적 구조를 다룰 때는 구조 상태만
골라서 읽으세요.

기존 방식인 `vase_describe(profile="summary")`에는 `documentId`와 `collaboration.revision`이 들어
있습니다. 편집 도구에는 이 값을 각각 `expected_document_id`와 `expected_revision`으로 넘기세요.
더 필요한 정보는 `structure`, `appearance`, `bonding`, `render`, `analysis` 가운데 골라 읽습니다.
좌표와 물성 배열은 요청해야만 나옵니다.

편집할 때마다 `mutation.changedPaths`, 새 리비전, 상태 지문(fingerprint)이 반환됩니다. GUI에서 한
편집과 에이전트의 편집은 같은 문서에 나타납니다. 판단과 판단 사이에는
`vase_events(after=CURSOR, timeout=0)`으로 새 이벤트를 받으세요. 이벤트 버퍼에 빠진 구간이 있다고
나오면 추측한 편집을 다시 실행하지 말고 현재 상태를 읽으세요.

문서나 작업 공간마다 브라우저 연결은 하나만 유지하세요. 같은 편집이 두 번 실행되지 않도록 중복된
창은 명령을 전달하기 전에 거부합니다.

탭이 바뀌면 새 탭의 리비전 번호가 우연히 같더라도 요청을 거부합니다. 에이전트 여럿이 동시에
편집하면 GUI가 순서대로 줄을 세운 다음 리비전을 검사합니다. 충돌이 나면 상태를 다시 읽고 사람이
무엇을 바꿨는지 확인한 뒤 계획을 다시 세우세요. 일반 편집을 억지로 통과시키려고 리비전 검사를
빼서는 안 됩니다.

재생이나 최적화를 멈추는 것은 중단 명령입니다. 실행 중인 프로세스가 리비전을 계속 올리므로 문서 ID는
필요하지만 리비전은 생략할 수 있습니다. `vase_exit_relaxation_mode`도 마찬가지입니다. 마지막 단계가
끝난 뒤 `keep=false`를 쓰면 사람이 그 후에 한 작업까지 되돌리지 않도록, 지정한 리비전을 검사합니다.
동영상을 분석하기 전에는 `vase_pause_playback`을 사용하세요. 이 예외를 이용해 오래된 리비전으로 좌표나
모양을 편집할 수는 없습니다.

오류에는 결과 상태가 함께 나옵니다. `not_applied`는 아무것도 바뀌지 않았다는 뜻입니다. `unknown`은
오류가 나기 전에 문서가 바뀌었거나, 제한 시간이 지난 명령이 아직 실행 중일 수 있다는 뜻입니다.
시간을 넘긴 경우 `code`는 `timeout`입니다. 같은 명령을 다시 보내기 전에 문서 상태를 읽으세요. 상태
읽기는 실행 중인 명령이 끝날 때까지 기다립니다. 제한 시간이 될 때까지 차례를 기다리던 명령은
취소되고 `not_applied`를 돌려주며, 나중에 실행되지 않습니다.

`request_id`를 넣으면 똑같은 변경 요청을 다시 보냈을 때 보관된 처리 기록을 받을 수 있습니다. 열려 있는
문서의 캐시에는 128개, 8 MiB까지만 보관하며, 다시 불러오거나 다시 시작하거나 한도를 넘어 밀려나면
사라집니다. 내용이나 리비전이 달라지면 새 ID를 쓰세요. 응답이 불확실했다면 새 작업 전에 현재 상태를
확인하세요. 처리 기록이 사람이 편집하기 전의 리비전을 가리킬 수 있습니다.

## 파일과 시각 설정 다시 쓰기

`vase_files`는 GUI를 시작한 디렉터리를 기준으로 상대 경로를 보여 줍니다. `vase_load_structure`는
구조나 프로젝트를 읽어 탭의 내용을 바꿉니다. `path`에는 `vase_files`가 돌려준, GUI 시작 디렉터리
기준의 경로를 그대로 넣으세요. `vase_append_structure`로 프레임이나 스칼라 격자를 추가할 때도 같은
규칙을 따릅니다. `vase_load_settings`는 원자 좌표를 바꾸지 않고 저장된 시각 설정 JSON 파일을 최대
64 MiB까지 불러옵니다. 절대 경로와 기준 디렉터리를 벗어나는 경로는 거부합니다.

`vase_export_settings`는 원본 문서와 과학적 구조를 식별하는 정보를 함께 기록합니다. 이 스냅샷을 바뀌지
않은 같은 문서에 불러오면 시각 상태가 모두 복원됩니다. 다른 문서에서는 옮겨 쓸 수 있는 프리셋만
적용하고, 원자별 스타일과 수동 결합, 격자 데이터 레이어는 그 문서의 것을 유지합니다. 출처 정보가 없는
예전 스냅샷은 원래 구조와 원자 순서가 같은지 확인한 다음에만 `same_document=true`로 지정하세요.

## 렌더링과 내보낸 파일

`vase_render(width=1600, height=1250)`과 모든 `vase_export_*` 도구는 기본적으로 `v_ase-artifacts` 아래에
고유한 이름으로 파일을 저장합니다. 출력 디렉터리는 `--artifact-dir PATH`로 바꿀 수 있습니다.
기존 파일을 덮어쓰지 않습니다.

내보낸 파일은 반환된 경로에서 열 수 있습니다. MCP 클라이언트는 현재 연결에서 만든 파일의 리소스 링크도
읽을 수 있습니다. 클라이언트 안에서 이미지를 미리 보려면 `vase_inspect_image(uri=...)`를 호출하세요.
출판용 모드는 내보낸 그림에서 선택 강조를 빼고 현재 선택은 그대로 유지합니다.

## 로컬 Streamable HTTP 사용하기

HTTP를 쓰는 호스트는 별도의 루프백 MCP 엔드포인트에 연결할 수 있습니다.

```bash
v_ase mcp --connect COMMAND_URL --transport streamable-http --port 8766
```

MCP 호스트를 `http://127.0.0.1:8766/mcp`에 연결하세요. 이 서버는 루프백 주소에만 열리며 SDK의
Host/Origin 검사를 사용합니다. 내 컴퓨터에서 쓰는 로컬 인터페이스이므로 공개 배포용 인증은 없습니다.
클라우드 모델 서비스는 컴퓨터의 루프백 주소에 직접 접속할 수 없습니다. 로컬 함수 실행기나 적절히
인증된 배포 연동을 사용하세요. 비공개 구조가 인터넷에 노출될 수 있으니 GUI의 바인딩 주소를 바꾸지
마세요.

## 네이티브 함수 호출 사용하기

네이티브 어댑터는 일반 v_ase 설치만으로 동작하며 MCP나 모델 SDK가 필요하지 않습니다.

```python
from v_ase.ai_tools import FunctionTools

with FunctionTools(command_url, artifact_dir="figures") as vase:
    # 모델의 함수 호출 API에는 이 정의만 넘깁니다.
    tools = vase.function_tools(["vase_describe", "vase_configure_bonds", "vase_render"])

    # 모델 제공자는 도구 이름과 JSON 인수를 구조화된 필드로 돌려줍니다.
    result = vase.call_function(tool_call.name, tool_call.arguments)
```

`function_tools()`는 `strict=True`인 Responses 형식의 함수 정의를 돌려줍니다. 모델 루프는 사용자의
애플리케이션이 실행하며, `result`를 해당 함수의 출력으로 돌려주면 됩니다. v_ase는 모델의 인증 정보를
다루지 않습니다. 다른 제공자를 쓸 때는 `definitions()`와 `call(name, arguments)`를 활용하세요.

호스트가 도구 로딩을 직접 관리한다면 `initial_definitions()`를 사용하세요. `deferred_function_tools()`는
핵심 함수와 기능별로 나눈 작은 이름공간을 제공합니다. 호스팅된 검색을 지원하는 Responses 호스트에서는
다음과 같이 씁니다.

```python
tools = vase.deferred_function_tools() + [{"type": "tool_search"}]
```

호스트는 도구 검색을 제공하고, 반환된 정의를 불러온 다음 호출을 이어 갑니다. 이름공간마다 지연 로딩
함수 최대 여덟 개와 짧은 기능 설명이 들어 있습니다. 네이티브 이미지 확인 결과가 `delivery="image"`이면
호스트가 검증된 파일의 바이트를 이미지 입력으로 넣어야 합니다. 텍스트로 직렬화하지 마세요.

strict 방식의 제공자는 선언된 필드를 모두 요구합니다. null을 허용하지 않는 선택적 매개변수는 `null`을
넣으면 생략한 것으로 봅니다. null을 허용하는 선택적 필드는 `null`이면 생략, `{"value": null}`이면 값을
비우라는 뜻입니다. 레이블이나 인덱스로 찾는 동적 맵은 `{"key": ..., "value": ...}` 항목의 배열로
적으며 키가 겹치면 안 됩니다. 디스패처는 실행 전에 원래 딕셔너리로 복원하고 모든 조건을 검증합니다.
그래서 ‘바꾸지 않음’과 ‘과학적 값을 명시적으로 null로 지정’이 구별됩니다.

전체 JSON Schema를 그대로 받는 제공자에는 `function_tools(strict=False)`와
`call_function(..., strict=False)`를 사용하세요. 두 방식 모두 로컬에서 검증합니다. 알 수 없는 필드,
길이가 맞지 않는 벡터, 유한하지 않은 수, 빠진 매개변수, 서로 맞지 않는 필드 조합은 실행 전에
오류가 납니다.

## 트래젝토리 분석과 보간

인덱스를 정하기 전에 재생을 일시 정지하고 현재 문서를 확인하세요.
RDF 데이터를 받으려면 `response_profile="analysis"`를 쓰고 반환된 단위를 확인합니다.

| 도구 | 범위와 해석 |
| --- | --- |
| `vase_calculate_rdf`, `vase_export_rdf_csv` | `convention`, `include_coordination`, `group_by`, `frames`를 지정합니다. `frames="range"`이면 `start`와 `end`는 1부터 세며 양 끝을 포함합니다. `stride`도 명시하세요. 부분 RDF와 CN마다 유효한 개수를 비교합니다. 빈 내보내기 요청은 현재 범위, 그룹, 쌍 모드를 유지하며 전체 곡선만 쓰는 `none`도 그대로입니다. |
| `vase_calculate_msd` | 저장된 트래젝토리를 읽습니다. `frame`은 0부터 센 프레임이며, 그 프레임에서 추적할 원자 집합을 정합니다. 피팅 경계는 1부터 세는 시간 간격 지점이고 1이 간격 0에 해당합니다. 곡선만 필요하면 두 경계를 모두 생략하세요. |
| `vase_calculate_crystallinity` | 0부터 센 프레임 인덱스를 최대 32개, `detail=true`이면 최대 16개까지 넘깁니다. 여러 번 나누어 계산할 때는 리비전이 같은지 비교하세요. 기본값은 최근접 이웃 12개와 거리가 같은 이웃을 포함해 평균한 6차 값입니다. |
| `vase_interpolate_frames` | 편집 모드에서 현재 `expected_document_id`와 `expected_revision`을 넘깁니다. `start_frame`과 `end_frame`은 0부터 세며 양 끝을 포함합니다. `images`는 이웃한 프레임 쌍마다 양 끝점까지 센 구조 수입니다. 원자 대응을 확인하고 `mic`을 명시적으로 고르세요. |

보간하면 트래젝토리가 바뀝니다. 실행 취소하면 원본 프레임으로 돌아갑니다. 보간으로 만든 구조는 수송
특성 분석에 넣지 마세요. 국소 질서 통계만으로는 상을 판별할 수 없으며, 별도의 기준 보정이 필요합니다.

## 과학적 해석

인수의 형식을 검사하면 문법과 자료형의 실수는 막을 수 있지만, 물리 모델이 타당한지는 보장하지 못합니다.
PBC, 좌표 기준, 단위, 구속 조건, 프레임을 확인하세요. 반발 배치는 원자가 겹치지 않게 할 뿐 평형 구조를
만들어 주지 않습니다. 정합 셀 찾기는 정해진 범위 안에서 하는 기하학적 탐색이므로, 공통 셀을 찾았다고
해서 에너지가 최소인 것은 아닙니다. RDF 정규화와 스칼라 격자 적분에는 각 기능 안내에서 설명한 가정이
그대로 적용됩니다.

회전과 물리적 간격 조절의 기본 중심은 편집 가능한 선택 원자의 산술 평균 위치입니다. 질량 가중 중심을
쓰던 예전 스크립트를 재현하려면 두 작업 모두 `pivot="com"`을 명시하세요. `origin`, `cell`, `active`,
데카르트 좌표로 직접 정하는 중심도 그대로 쓸 수 있습니다.

이 설계는 공식 [MCP 도구 규약](https://modelcontextprotocol.io/specification/2025-11-25/server/tools),
[공식 Python SDK](https://py.sdk.modelcontextprotocol.io/),
[OpenAI 함수 호출 규약](https://developers.openai.com/api/docs/guides/function-calling)을 따릅니다.

## MCP로 튜토리얼 실습하기

`vase_app_state`로 실습 ID를 찾으세요. 주 문서의 ID와 리비전을 넣어 `vase_start_tutorial`로 실습을
시작합니다. `vase_ui_snapshot(screen="tutorial")`로 화면을 읽고 `vase_ui_act`로 **시작**을 누르세요.
실습 문서는 `vase_describe(practice=true)`로 읽습니다. 문서 도구마다 `practice=true`를 넘기고, 편집할
때는 실습 문서의 ID와 리비전을 사용하세요. **다음**을 누르거나 탭이 바뀌거나 충돌이 나면 두 값을 새로
읽으세요. 이 옵션을 빼면 주 문서가 대상이 됩니다.

화면의 컨트롤을 다룰 때는 `screen="tutorial-editor"`와 함께 주 문서의 ID와 리비전을 넣습니다. 대화
상자에서 저장할 때는 `save_path`를 공유 폴더 기준의 상대 경로로 적으세요. 이미 있는 파일은 덮어쓰기를
명시적으로 허용해야 합니다. `savedTo`나 반환된 결과 파일을 확인하세요. 이미지, 프로젝트, RDF를 저장하는
단계에서는 `step.output`도 확인합니다. 대화 상자를 살펴보기만 해서는 MCP 작업이 완료되지 않습니다.
실제 파일은 `vase_render`와 `vase_export_project`로 만드세요. 평면 평균에서는 그래프가 나타나기를 기다린
다음 편집기 화면의 `#density-graph-plot` 위에 포인터를 올리세요. 그래프를 불러온 뒤 튜토리얼 단계를
확인합니다.

`vase_measure(atoms=[1,2,3,4,5])`는 거리 네 개, 각도 세 개, 비틀림각 두 개를 돌려줍니다. 눈에 보이는
점 2–32개를 순서대로 잇는 경로를 표시하려면 `vase_set_selection`의 `selection` 안에 `intent="measure"`를
넣으세요. LAMMPS dump에서는 이미 알고 있는 단위 스타일과 상대 경로 `data_path`를
`vase_lammps_settings`로 미리 확인합니다. 그런 다음 같은 값을 `vase_configure_lammps`로 적용하고 부분
RDF를 계산하세요.

같은 작업을 하는 명령이 [HTTP와 JavaScript 인터페이스](ai-cli.md)에도 있습니다.
인터페이스에는 `start-tutorial`, `open-panel`, `set-language`, `set-full-screen`을 사용합니다.
`save-document`는 문서를 파일에 연결합니다. `duplicate-frame`과 `delete-frames`는 편집 모드에서
트래젝토리를 편집합니다. `seek-relaxation-frame`은 저장된 최적화 단계를 고릅니다.
`add-structure-overlay`, `change-structure-overlay`, `calculate-overlay-rdf`, `remove-structure-overlay`에는
`vase_structure_overlays`에서 얻은 ID를 사용하세요. `configure-lammps`는 트래젝토리 전체에 설정을
적용합니다.
