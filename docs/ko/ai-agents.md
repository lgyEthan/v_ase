# AI 에이전트와 작업하기

연구자가 보고 편집하는 바로 그 문서를 외부 AI 에이전트도 형식이 정해진 도구로 다룰 수
있습니다. 도구를 호출할 수 있는 호스트에는 MCP를 기본으로 권합니다. 애플리케이션을 직접
개발한다면 네이티브 함수 도구를 쓰세요. CLI, HTTP JSON 브리지, JavaScript 인터페이스도
계속 지원합니다.

```{contents} 이 페이지의 내용
:local:
:depth: 1
```

## 연결 방식 고르기

[Skill 설치와 런타임 맞추기](agent-setup.md)부터 시작하세요. Skill 설치와 MCP 등록은
서로 다른 단계입니다.

| 에이전트 환경 | 인터페이스 | 안내 |
| --- | --- | --- |
| MCP를 지원하는 데스크톱 또는 코딩 호스트 | stdio MCP, 필요하면 점진적 도구 탐색 | [MCP 설정](ai-tools.md) |
| 로컬 모델 애플리케이션 | 엄격한(strict) 네이티브 함수 스키마와 디스패처 | [네이티브 함수](ai-tools.md) |
| 같은 컴퓨터에 있는 HTTP MCP 호스트 | 루프백 Streamable HTTP | [HTTP 전송](ai-tools.md) |
| 셸 자동화, HPC, MCP를 지원하지 않는 호스트 | Skill + CLI/HTTP | [CLI로 협업하기](ai-cli.md) |

v_ase는 LLM을 실행하지 않으며 모델 API 키도 필요하지 않습니다. 자연어는 사람과 외부
에이전트 사이에서 오가고, v_ase는 구조화된 요청을 실행합니다.

## 문서 하나를 함께 쓰기

```{figure} ../assets/readme_ai_collaboration.png
:alt: 사람의 지시, 형식이 정해진 AI 작업, 수동 편집이 함께 이루어지는 하나의 v_ase GUI

열려 있는 문서 하나가 사람과 에이전트, 내보낸 결과를 이어 줍니다.
```

```text
Human <-------------- natural language -------------> AI agent
  |                                                       |
  | live GUI                                      typed tools
  |                                                       |
  +---------------- v_ase live document <------------------+
                            |
                 CLI / HTTP / JavaScript adapters
```

사람과 AI는 **같은 GUI**에서 작업합니다. 원시 API에서는 `expectedRevision`과
`expectedDocumentId`로 그사이 문서가 바뀌었는지 확인한 뒤 편집합니다.

상태 프로필은 구조, 모양, 결합, 카메라, 분석 가운데 다음 판단에 필요한 정보만 보여 줍니다.
편집 도구에는 살펴본 문서의 ID와 리비전을 반드시 넣어야 합니다. 편집이 끝나면 실제로 바뀐
경로를 돌려줍니다. 이후 사람이 편집하면 새 리비전이 생기고, 에이전트는 그 내용을 다시
확인해야 합니다. 렌더링은 마지막에 눈으로 확인할 때 쓰고, 과학적 상태는 구조화된 값으로
읽습니다.

[함께 제공하는 작업 Skill](https://github.com/lgyEthan/v_ase/tree/main/v_ase/skills/visualizing-atomic-structures-with-v-ase)에는
과학적 해석과 검증, 오류 복구 방법이 정리되어 있습니다. 실제 매개변수는 도구 스키마가
알려 줍니다. 그래서 과학 작업에 관한 지식과 전송 문법이 섞이지 않습니다.

## 연구 작업별 안내 찾기

[기능별 도구](ai-tools-reference.md)에서 필요한 작업을 찾으세요. 결과를 해석할 때는
[원자 분포](atomic-distributions.md), [구속 조건](constraints.md),
[구조 최적화](relaxation.md), [트래젝토리](trajectories.md), [RDF](rdf.md),
[볼륨 데이터](field-processing.md), [계면 맞추기](commensurate.md),
[이미지](render-images.md), [동영상](export-video.md), [프로젝트](save-projects.md),
[구조 내보내기](export-structures.md) 가운데 해당하는 안내를 따르세요.

## 결과 확인하기

편집할 때마다 관련 상태를 읽으세요. 시각화만 바꿨다면 구조가 그대로인지 확인하고, 물리적
구조를 편집했다면 ASE 위치와 구속 조건을 확인합니다. 프레임에 따라 달라지는 값을 읽기 전에는
재생 중인 동영상을 일시 정지하세요. 저장한 이미지는 직접 살펴보고, 내보낸 프로젝트나 독립형
HTML은 다시 열어 보세요.

과학 계산 결과를 쓰기 전에는 좌표 기준, 단위, 주기 경계, 현재 프레임을 확인하세요.
[과학적 방법과 한계](scientific-validation.md)

```{toctree}
:maxdepth: 1

ai-tools
ai-tools-reference
ai-cli
```
