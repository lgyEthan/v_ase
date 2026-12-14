# 전하 밀도 차이 · Cu 표면에 흡착한 CO

첫 그림에서 CO의 탄소와 바로 아래 Cu 사이를 보세요. CO가 흡착하면서
이 자리에 전자가 모였을까요? 전체 구조의 전자 밀도에서 Cu slab과 CO 분자의
전자 밀도를 각각 빼면 전하 밀도 차이(CDD)를 구할 수 있습니다.
Δn이 양수인 곳은 전자 밀도가 늘었고, 음수인 곳은 줄었습니다.

{download}`POSCAR와 CHGCAR 세 쌍 내려받기 (ZIP, 31 MB) <assets/surface-analysis/CO-Cu-inputs.zip>`
· [예제로 바로 시작](#co-kr-start) · [English](charge-density-difference.md)

::::{container} surface-systems

```{figure} assets/surface-analysis/system-0.png
:alt: 구리 원자 16개로 이루어진 슬래브에 CO가 흡착된 구조

**A · CO on Cu**

`1_total` · 16 Cu + C + O
```

```{figure} assets/surface-analysis/system-1.png
:alt: CO를 제거하고 구리 원자의 좌표를 유지한 슬래브

**B · Cu slab**

`2_slab` · 16 Cu
```

```{figure} assets/surface-analysis/system-2.png
:alt: 구리를 제거하고 원래의 흡착 위치에 남겨 둔 CO

**C · CO molecule**

`3_CO` · C + O
```

::::

**Δn(r) = n<sub>A</sub>(r) − n<sub>B</sub>(r) − n<sub>C</sub>(r)**

## 1. 구조 세 개 준비하기

CO를 Cu 표면에 놓고 함께 최적화한 뒤 최종 CONTCAR를 `1_total/POSCAR`로 복사하세요.
이 파일에서 C와 O만 지우면 B, Cu만 지우면 C가 됩니다.

그림 A와 C를 나란히 보면 Cu를 지워도 CO의 높이는 같습니다.
CO를 셀 중앙으로 옮기면 엉뚱한 자리에서 분자의 전자 밀도를 빼게 됩니다.
세 계산의 셀과 원점을 맞추고 남은 원자는 그 자리에 두세요.

| 폴더 | 남길 원자 | 앱에서 쓸 이름 | 계수 |
| --- | --- | --- | ---: |
| `1_total/` | 구리와 CO 전체 | CO on Cu | +1 |
| `2_slab/` | 구리만 | Cu slab | −1 |
| `3_CO/` | 탄소와 산소만 | CO molecule | −1 |

POSCAR에 적힌 원소 순서대로 POTCAR를 만드세요. 같은 원소에는 같은 PAW 데이터를 쓰고,
세 계산에서 범함수와 cutoff, k점 격자를 맞추세요. Cu만 남긴 경우와 CO만 남긴 경우에는
전자 수와 스핀 상태를 따로 확인하세요. 전체 구조의 `NELECT`를 그대로 쓰면 전자 수가 달라질 수 있습니다.

## 2. 같은 격자에 전자 밀도 기록하기

각 폴더에서 원자 좌표를 고정한 채 SCF 계산을 실행하세요. 아래 INCAR는 예제에서
쓴 FFT 격자 크기를 보여 줍니다. 다른 구조라면 먼저 전체 구조의 계산을 수렴시키세요.
OUTCAR에서 NGXF, NGYF, NGZF를 찾아 나머지 두 계산에도 같은 값을 쓰세요.

```text
IBRION = -1
NSW    = 0
LCHARG = .TRUE.
PREC   = Accurate
EDIFF  = 1E-7
NGXF   = 80
NGYF   = 80
NGZF   = 384
```


세 계산에서 수렴 여부와 전자 수를 확인하세요. 스핀 분극 계산에서는 첫 블록의 총 전자 밀도를 사용합니다.

```bash
for run in 1_total 2_slab 3_CO
do
  echo "$run"
  grep -E 'NELECT|NGXF|EDIFF is reached' "$run/OUTCAR" | tail -5
done
```


(co-kr-start)=
## 3. 전체 구조에서 시작하기

예제 ZIP에는 원본 격자를 복원한 시각화용 CHGCAR가 들어 있습니다. PAW 보강 정보와
POTCAR가 빠져 있으므로 재시작할 때는 원래 계산 파일을 사용하세요.

압축을 풀고 `1_total/POSCAR`를 연 다음 **Style → Volumetric data**로 이동하세요.
앱의 [전하 밀도 차이 튜토리얼](tutorials/cdd.md)에서는 이 구조가 미리 열립니다.

```{figure} assets/surface-analysis/co-start.png
:alt: Cu 위에 CO가 있고 격자 목록은 아직 비어 있습니다.

Cu 위에 CO가 있고 격자 목록은 아직 비어 있습니다.
```

**Import volumetric data…** 버튼을 누르세요. 튜토리얼에서는 아래 예제 탐색기가 열립니다.
일반 편집기에서는 직접 압축을 푼 위치로 이동하세요.

```{figure} assets/surface-analysis/co-folders.png
:alt: 파일 이름이 모두 CHGCAR이므로 폴더 이름으로 구분합니다.

파일 이름이 모두 CHGCAR이므로 폴더 이름으로 구분합니다.
```

## 4. CO on Cu 불러오기

**1_total** 폴더에서 **CHGCAR**를 선택하고 **Open**을 누르세요.
**Name**에 **CO on Cu**를 입력하고 **VASP · CHGCAR**와 **FP64**를 선택한 뒤 **Import**를 누르세요.

::::{container} surface-import

```{figure} assets/surface-analysis/co-choose.png
:alt: 1_total 폴더에서 CHGCAR를 선택한 화면

**1_total** / CHGCAR
```

```{figure} assets/surface-analysis/co-import.png
:alt: CO on Cu의 이름, 파일 형식, 정밀도 설정

**CO on Cu** · VASP · CHGCAR · FP64
```

::::

Cu 원자핵 근처에서는 두 밀도 값이 모두 크고 차이는 작습니다. 뺄셈에서 정밀도를 잃지 않도록 세 파일 모두 FP64로 읽으세요. v_ase가 셀 부피로 나눠 e/Å³로 표시합니다.

```{figure} assets/surface-analysis/co-ready-1.png
:alt: 왼쪽 목록에 CO on Cu가 추가된 화면

**1 / 3** · CO on Cu
```

## 5. Cu slab 불러오기

같은 탭에서 **Import volumetric data…** 버튼을 다시 누르세요. **2_slab** 폴더에서 **CHGCAR**를 선택하고 **Open**을 누르세요.
**Name**에 **Cu slab**을 입력하고 **VASP · CHGCAR**와 **FP64**를 선택한 뒤 **Import**를 누르세요.

::::{container} surface-import

```{figure} assets/surface-analysis/co-slab.png
:alt: 2_slab 폴더에서 CHGCAR를 선택한 화면

**2_slab** / CHGCAR
```

```{figure} assets/surface-analysis/co-import-slab.png
:alt: Cu slab의 이름, 파일 형식, 정밀도 설정

**Cu slab** · VASP · CHGCAR · FP64
```

::::

왼쪽 목록에 **Cu slab**이 추가됩니다. 구조는 처음 연 POSCAR를 쓰므로 Cu 위에 CO가 그대로 보입니다.

```{figure} assets/surface-analysis/co-ready-2.png
:alt: CO on Cu 아래에 Cu slab이 추가된 화면

**2 / 3** · CO on Cu · Cu slab
```

## 6. CO molecule 불러오기

같은 탭에서 **Import volumetric data…** 버튼을 다시 누르세요. **3_CO** 폴더에서 **CHGCAR**를 선택하고 **Open**을 누르세요.
**Name**에 **CO molecule**을 입력하고 **VASP · CHGCAR**와 **FP64**를 선택한 뒤 **Import**를 누르세요.

::::{container} surface-import

```{figure} assets/surface-analysis/co-molecule.png
:alt: 3_CO 폴더에서 CHGCAR를 선택한 화면

**3_CO** / CHGCAR
```

```{figure} assets/surface-analysis/co-import-molecule.png
:alt: CO molecule의 이름, 파일 형식, 정밀도 설정

**CO molecule** · VASP · CHGCAR · FP64
```

::::

세 항목의 **Grid details**를 비교하세요. 모두 **80 × 80 × 384**이며 셀, 원점, 경계 조건, 끝점 포함 방식과 단위가 같아야 합니다.

```{figure} assets/surface-analysis/co-ready-3.png
:alt: 왼쪽 목록에 세 입력 격자가 모두 표시된 화면

**3 / 3** · CO on Cu · Cu slab · CO molecule
```


## 7. 두 조각의 전자 밀도 빼기

**Combine**을 열고 CO on Cu는 **+ Add**, Cu slab과 CO molecule은 각각
**− Subtract**를 고르세요. 배율은 모두 **1**입니다. 다른 데이터는 **Exclude**로 둡니다.

```{figure} assets/surface-analysis/co-combine.png
:alt: 맨 아래 식이 CO on Cu − Cu slab − CO molecule인지 확인하세요.

맨 아래 식이 CO on Cu − Cu slab − CO molecule인지 확인하세요.
```

**Combine datasets**를 누른 뒤 왼쪽 목록에서 새 결과를 선택합니다.

```{figure} assets/surface-analysis/co-result.png
:alt: 목록의 네 번째 항목이 방금 구한 Δn입니다.

목록의 네 번째 항목이 방금 구한 Δn입니다.
```

각 밀도를 적분하면 약 282, 272, 10 e입니다. 이 예제에서 차분의 적분값은 약
2 × 10⁻⁸ e입니다. 중성 조각을 뺐는데 차이가 크다면 부호와 전자 수를 확인하세요.

## 8. 축적과 고갈 비교하기

**Isosurface → Positive + negative**에서 양의 기준값에 **0.006 e/Å³**를
입력하세요. **Negative magnitude**는 비워 두면 양쪽에 같은 절댓값을 적용합니다.

```{figure} assets/surface-analysis/co-iso.png
:alt: 이 예제에서는 전자가 모인 곳을 파란색으로, 빠져나간 곳을 빨간색으로 표시했습니다.

이 예제에서는 전자가 모인 곳을 파란색으로, 빠져나간 곳을 빨간색으로 표시했습니다.
```

isovalue를 **0.012 e/Å³**로 두 배 높여 보세요. 같은 Cu–C 결합 주위에서 어느 부분이 남을까요?

```{figure} assets/surface-analysis/co-stronger.png
:alt: 밀도 변화가 큰 곳만 남습니다. 이동한 전자 수를 구하려면 먼저 영역을 정하고 그 안에서 Δn을 적분하세요.

밀도 변화가 큰 곳만 남습니다. 이동한 전자 수를 구하려면 먼저 영역을 정하고 그 안에서 Δn을 적분하세요.
```

## 9. Cu–C–O를 지나는 2D 단면 그리기

기준값을 **0.006 e/Å³**로 되돌리고 차분 데이터를 선택한 뒤
**Analyze → Volumetric data → 2D slice plots → Add Plane**을 누르세요.

```{figure} assets/surface-analysis/co-plane-add.png
:alt: 왼쪽에서 차분 데이터가 선택됐는지 확인합니다.

왼쪽에서 차분 데이터가 선택됐는지 확인합니다.
```

**(100)** 면을 선택하세요. 셀 중앙은 2.55619 Å이고 C와 O의 분율 좌표는 모두 x = 0.625입니다.
셀 길이를 곱하면 0.625 × 5.112382 Å ≈ **3.19524 Å**입니다.
**Offset / Å**에 **3.19524**를 입력하고 Enter를 누르거나 **Through atom…** 메뉴에서 탄소를 선택하세요.

```{figure} assets/surface-analysis/co-plane.png
:alt: 평면이 탄소와 산소, 바로 아래 구리 원자를 지납니다.

평면이 탄소와 산소, 바로 아래 구리 원자를 지납니다.
```

**Open 2D slice plot**을 누르세요. 색 막대에서 0을 찾고 Cu–C 결합 부근과 산소 위쪽을 비교하세요.

```{figure} assets/surface-analysis/co-cross-section.png
:alt: Cu에서 C를 거쳐 O 쪽으로 커서를 옮기며 Δn의 부호가 어디서 바뀌는지 살펴보세요.

Cu에서 C를 거쳐 O 쪽으로 커서를 옮기며 Δn의 부호가 어디서 바뀌는지 살펴보세요.
```

그래프 설정에서 **Display → Map + contours**를 고르고 **Contour interval**을
**0.006 e/Å³**로 설정하세요. **Atom positions**와 **Element labels**를 켜세요.

```{figure} assets/surface-analysis/co-contours.png
:alt: Cu와 C 사이의 등고선을 따라가면 전자 밀도가 얼마나 변했는지 원자 위치와 함께 볼 수 있습니다.

Cu와 C 사이의 등고선을 따라가면 전자 밀도가 얼마나 변했는지 원자 위치와 함께 볼 수 있습니다.
```

**Display → Contours**로 바꾸면 배경색 없이 등고선만 보입니다.
그림은 **PNG**, 단면의 수치 데이터는 **CSV**로 저장합니다.

```{figure} assets/surface-analysis/co-lines.png
:alt: Signed 스타일에서 실선은 양수, 점선은 음수입니다.

Signed 스타일에서 실선은 양수, 점선은 음수입니다.
```

## 저장된 결과와 비교하기

{download}`CO on Cu 프로젝트 <../v_ase/data/CO-on-Cu.vase>`를 내려받고
**File → Open**으로 여세요. 입력 세 개와 차분 격자, 양·음의 등밀도면,
탄소와 산소를 지나는 **Through CO** 단면이 저장돼 있습니다.
**Scene → Volumetric data**에서 각 격자를 선택해 직접 만든 결과와 비교하세요.

```{vase-animation} assets/readme_charge_density_difference.gif
:fallback: assets/charge_density_difference.png
:alt: 구리 슬래브 위 CO 주변의 전자 밀도 차이와 주기적으로 확장한 단면
```

### 단위와 적분값 확인하기

VASP의 CHGCAR와 CHG는 전자 수 밀도에 셀 전체 부피를 곱해 저장합니다.
앱에서 **VASP · CHGCAR**를 선택하면 부피로 나누어 e/Å³로 변환합니다.
셀 전체의 전자 수는 변환한 값의 합에 격자점 하나가 차지하는 부피를 곱한 값이며,
원래 파일에 저장된 값의 평균과 같습니다. 이 값을 `NELECT`와 비교하세요.
[VASP CHGCAR 형식](https://vasp.at/wiki/index.php/CHGCAR)

Cube나 XSF에서는 같은 형식에도 서로 다른 물리량을 담을 수 있습니다.
**Style → Volumetric data → Source & units**에서 계산 프로그램과 물리량을 확인하세요.
예를 들어 Quantum ESPRESSO의 `pp.x`에서 `plot_num=0`, `spin_component=0`으로
출력한 전자 밀도는 e/bohr³입니다. **Isovalue unit**으로 등밀도면의 단위를 바꿔도
물리적으로 같은 기준값이 유지됩니다. 그래프와 CSV의 단위는 그래프의 **Units**에서 고릅니다.
[다른 계산 프로그램의 단위 안내](charge-density-difference.md#read-the-units-for-your-calculation)

### 단면을 확장하고 저장하기

**Section extent**를 **Unit cell**로 두면 셀 하나가 보입니다. **Viewport repeats**를
고르면 3D 화면에 반복한 셀만큼 보입니다. **Periodic fill**은 주기 경계가 있는 방향으로
단면을 이어 붙여 그래프 창을 채웁니다. 마우스로 끌어 옆 셀을 살펴보고
**Shift**를 누르고 사각형을 그려 관심 영역을 확대하세요.
창 크기를 바꾸거나 일부 구간만 확대해도 *u*축과 *v*축에서 1 Å의 길이는 같습니다.
선택한 영역에 따라 그래프의 가로세로 비율이 달라져도 등고선의 모양은 유지됩니다.

![CO가 놓인 셀 바깥까지 이어지는 단면과 점선으로 표시한 셀 경계](assets/charge_density_periodic.png)

**Reset graph view**를 누르면 선택한 색상과 단위를 유지한 채 처음 범위로 돌아갑니다.
**PNG**에는 화면에 표시된 영역이 저장됩니다. **CSV**에는 확대 배율과 관계없이
셀 안의 전체 단면 표본이 저장됩니다.

[Cu(111) 일함수 계산으로 이어가기](work-function-ko.md)
