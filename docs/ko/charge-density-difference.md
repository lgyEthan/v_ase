# 전하 밀도 차이

첫 그림에서 CO의 탄소와 바로 아래 Cu 사이를 보세요. CO가 흡착하면서
이 자리에 전자가 모였을까요? 전체 구조의 전자 밀도에서 Cu slab과 CO 분자의
전자 밀도를 각각 빼면 전하 밀도 차이(CDD)를 구할 수 있습니다.
Δn이 양수인 곳은 전자 밀도가 늘었고, 음수인 곳은 줄었습니다.

{download}`POSCAR와 CHGCAR 세 쌍 내려받기 (ZIP, 31 MB) <../assets/surface-analysis/CO-Cu-inputs.zip>`
· [예제로 바로 시작](#open-combined)

세 격자는 `CO-on-Cu.vase`에 저장된 구조와 밀도로 재구성했습니다. PAW 보강 기록과 POTCAR가 없으므로 시각화와 수치 검산에만 사용하세요. 다른 곳에 쓰기 전에 [예제 파일](example-inputs.md)에서 출처를 확인하세요.

::::{container} surface-systems

```{figure} ../assets/surface-analysis/system-0.png
:alt: 구리 원자 16개로 이루어진 슬래브에 CO가 흡착된 구조

**A · CO on Cu**

`1_total` · 16 Cu + C + O
```

```{figure} ../assets/surface-analysis/system-1.png
:alt: CO를 제거하고 구리 원자의 좌표를 유지한 슬래브

**B · Cu slab**

`2_slab` · 16 Cu
```

```{figure} ../assets/surface-analysis/system-2.png
:alt: 구리를 제거하고 원래의 흡착 위치에 남겨 둔 CO

**C · CO molecule**

`3_CO` · C + O
```

::::

**Δn(r) = n<sub>A</sub>(r) − n<sub>B</sub>(r) − n<sub>C</sub>(r)**

그림 A와 C를 나란히 보면 Cu를 지워도 CO의 높이는 같습니다.
CO를 빈 셀의 중앙으로 옮기면 엉뚱한 자리에서 분자의 전자 밀도를 빼게 됩니다.

## 직접 계산한 CHGCAR로 구하기

ZIP의 압축을 풀면 폴더마다 POSCAR와 CHGCAR가 하나씩 있습니다. 예제로 연습할 때는
[3단계](#open-combined)로 건너뛰세요. VASP 계산을 재시작하려면 원래 계산 파일을 써야 합니다.
직접 계산하려면 아래부터 시작하세요.

### 1. 구조 세 개 고정하기

CO를 Cu 표면에 놓고 함께 최적화한 뒤 최종 CONTCAR를 `1_total/POSCAR`로 복사하세요.
이 파일에서 C와 O만 지우면 B, Cu만 지우면 C가 됩니다. 세 계산의 셀과 진공, 원점을 맞추고
남은 원자는 그 자리에 두세요. 조각을 다시 최적화하면 원자가 움직인 효과가 밀도 차이에 섞입니다.

| 폴더 | 남길 원자 | 앱에서 쓸 이름 | 계수 |
| --- | --- | --- | ---: |
| `1_total/` | 구리와 CO 전체 | CO on Cu | +1 |
| `2_slab/` | 구리만 | Cu slab | −1 |
| `3_CO/` | 탄소와 산소만 | CO molecule | −1 |

POSCAR에 적힌 원소 순서대로 POTCAR를 만드세요. 같은 원소에는 같은 PAW 데이터를 쓰고,
세 계산에서 범함수와 cutoff, k점 격자를 맞추세요. Cu만 남긴 경우와 CO만 남긴 경우에는
전자 수와 스핀 상태를 따로 확인하세요. 전체 구조의 `NELECT`를 그대로 쓰면 전자 수가 달라질 수 있습니다.

### 2. 같은 격자에 전자 밀도 기록하기

각 폴더에서 원자 좌표를 고정한 채 SCF 계산을 실행하세요. 아래 INCAR는 예제에서
쓴 FFT 격자 크기를 보여 줍니다. 다른 구조라면 먼저 전체 구조의 계산을 수렴시키세요.
OUTCAR에서 NGXF, NGYF, NGZF를 찾아 나머지 두 계산에도 같은 값을 쓰세요. 에너지 cutoff와 k점 격자, 수렴 기준은 계에 맞게 정합니다.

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


세 계산에서 실제 격자 크기와 수렴 여부, 전자 수를 확인하세요. 스핀 분극 계산에서는 첫 블록의 총 전자 밀도를 사용합니다.

```bash
for run in 1_total 2_slab 3_CO
do
  echo "$run"
  grep -E 'NELECT|NGXF|EDIFF is reached' "$run/OUTCAR" | tail -5
done
```


결과를 옮길 때 `CHGCAR`는 원래 폴더에 그대로 두세요. 세 격자를 같은 구조 위에 그리려면
`1_total/POSCAR`도 함께 가져오세요.

(open-combined)=
### 3. 전체 구조 열기

압축을 풀고 `1_total/POSCAR`를 연 다음 **스타일 → 볼륨 데이터**로 이동하세요.
앱의 [전하 밀도 차이 튜토리얼](tutorials/cdd.md)에서는 이 구조가 미리 열립니다.

```{figure} ../assets/surface-analysis/co-start.png
:alt: Cu 위에 CO가 있고 격자 목록은 아직 비어 있습니다.

Cu 위에 CO가 있고 격자 목록은 아직 비어 있습니다.
```

**볼륨 데이터 가져오기…** 버튼을 누르세요. 튜토리얼에서는 아래 예제 탐색기가 열립니다.
일반 편집기에서는 직접 압축을 푼 위치로 이동하세요.

```{figure} ../assets/surface-analysis/co-folders.png
:alt: 파일 이름이 모두 CHGCAR이므로 폴더 이름으로 구분합니다.

파일 이름이 모두 CHGCAR이므로 폴더 이름으로 구분합니다.
```

(import-total)=
### 4. CO on Cu 불러오기

**1_total** 폴더에서 **CHGCAR**를 선택하고 **열기**를 누르세요.
**이름**에 **CO on Cu**를 입력하고 **VASP · CHGCAR**와 **FP64**를 선택한 뒤 **가져오기**를 누르세요.

::::{container} surface-import

```{figure} ../assets/surface-analysis/co-choose.png
:alt: 1_total 폴더에서 CHGCAR를 선택한 화면

**1_total** / CHGCAR
```

```{figure} ../assets/surface-analysis/co-import.png
:alt: CO on Cu의 이름, 파일 형식, 정밀도 설정

**CO on Cu** · VASP · CHGCAR · FP64
```

::::

Cu 원자핵 근처에서는 두 밀도 값이 모두 크고 차이는 작습니다. 뺄셈에서 정밀도를 잃지 않도록 세 파일 모두 FP64로 읽으세요. v_ase가 셀 부피로 나눠 e/Å³로 표시합니다.

```{figure} ../assets/surface-analysis/co-ready-1.png
:alt: 왼쪽 목록에 CO on Cu가 추가된 화면

**1 / 3** · CO on Cu
```

### 5. Cu slab 불러오기

같은 탭에서 **볼륨 데이터 가져오기…** 버튼을 다시 누르세요. **2_slab** 폴더에서 **CHGCAR**를 선택하고 **열기**를 누르세요.
**이름**에 **Cu slab**을 입력하고 **VASP · CHGCAR**와 **FP64**를 선택한 뒤 **가져오기**를 누르세요.

::::{container} surface-import

```{figure} ../assets/surface-analysis/co-slab.png
:alt: 2_slab 폴더에서 CHGCAR를 선택한 화면

**2_slab** / CHGCAR
```

```{figure} ../assets/surface-analysis/co-import-slab.png
:alt: Cu slab의 이름, 파일 형식, 정밀도 설정

**Cu slab** · VASP · CHGCAR · FP64
```

::::

왼쪽 목록에 **Cu slab**이 추가됩니다. 구조는 처음 연 POSCAR를 쓰므로 Cu 위에 CO가 그대로 보입니다.

```{figure} ../assets/surface-analysis/co-ready-2.png
:alt: CO on Cu 아래에 Cu slab이 추가된 화면

**2 / 3** · CO on Cu · Cu slab
```

### 6. CO molecule 불러오기

같은 탭에서 **볼륨 데이터 가져오기…** 버튼을 다시 누르세요. **3_CO** 폴더에서 **CHGCAR**를 선택하고 **열기**를 누르세요.
**이름**에 **CO molecule**을 입력하고 **VASP · CHGCAR**와 **FP64**를 선택한 뒤 **가져오기**를 누르세요.

::::{container} surface-import

```{figure} ../assets/surface-analysis/co-molecule.png
:alt: 3_CO 폴더에서 CHGCAR를 선택한 화면

**3_CO** / CHGCAR
```

```{figure} ../assets/surface-analysis/co-import-molecule.png
:alt: CO molecule의 이름, 파일 형식, 정밀도 설정

**CO molecule** · VASP · CHGCAR · FP64
```

::::

세 항목의 **그리드 세부 정보**를 비교하세요. 모두 **80 × 80 × 384**이며 셀, 원점, 경계 조건, 끝점 포함 방식과 단위가 같아야 합니다. 격자 크기가 같다는 것만으로는 표본의 위치가 일치한다고 볼 수 없습니다.

```{figure} ../assets/surface-analysis/co-ready-3.png
:alt: 왼쪽 목록에 세 입력 격자가 모두 표시된 화면

**3 / 3** · CO on Cu · Cu slab · CO molecule
```


### 7. 두 조각의 전자 밀도 빼기

**합치기**를 열고 CO on Cu는 **+ 더하기**, Cu slab과 CO molecule은 각각
**− 빼기**를 고르세요. 배율은 모두 **1**입니다. 다른 데이터는 **제외**로 둡니다.

```{figure} ../assets/surface-analysis/co-combine.png
:alt: 맨 아래 식이 CO on Cu − Cu slab − CO molecule인지 확인하세요.

맨 아래 식이 CO on Cu − Cu slab − CO molecule인지 확인하세요.
```

**데이터셋 합치기**를 누른 뒤 **씬 → 볼륨 데이터**에서 새 결과를 선택합니다.

```{figure} ../assets/surface-analysis/co-result.png
:alt: 목록의 네 번째 항목이 방금 구한 Δn입니다.

목록의 네 번째 항목이 방금 구한 Δn입니다. 앞의 세 항목은 A, B, C의 밀도입니다.
```

각 밀도를 적분하면 약 282, 272, 10 e입니다. 이 예제에서 차분의 적분값은 약
2 × 10⁻⁸ e입니다. 결합 주변의 밀도가 크게 바뀌어도 중성 조각을 뺐다면 적분값은 0에
가까워야 합니다. 차이가 크다면 부호와 전자 수를 확인하세요. 전하를 띤 조각이라면 지정한 전자 수의 차이와 비교합니다.

### 8. 축적과 고갈 비교하기

**Isosurface → 양수 + 음수**에서 양의 기준값에 **0.006 e/Å³**를
입력하세요. **음 크기**는 비워 두면 양쪽에 같은 절댓값을 적용합니다.

```{figure} ../assets/surface-analysis/co-iso.png
:alt: 저장된 CO-on-Cu 예제에서 전자 축적은 주황색(#d45b34), 고갈은 파란색(#3269be)입니다. 그림과 색이 다를 때는 등위면의 색 설정과 부호를 확인하세요.

저장된 CO-on-Cu 예제에서 전자 축적은 주황색(#d45b34), 고갈은 파란색(#3269be)입니다. 그림과 색이 다를 때는 등위면의 색 설정과 부호를 확인하세요.
```

isovalue를 **0.012 e/Å³**로 두 배 높여 보세요. 같은 Cu–C 결합 주위에서 어느 부분이 남을까요?

```{figure} ../assets/surface-analysis/co-stronger.png
:alt: 밀도 변화가 큰 곳만 남습니다. 이동한 전자 수를 구하려면 먼저 영역을 정하고 그 안에서 Δn을 적분하세요.

밀도 변화가 큰 곳만 남습니다. 이동한 전자 수를 구하려면 먼저 영역을 정하고 그 안에서 Δn을 적분하세요.
```

(slice-co)=
### 9. Cu–C–O를 지나는 2D 단면 그리기

기준값을 **0.006 e/Å³**로 되돌리고 차분 데이터를 선택한 뒤
**분석 → 볼륨 데이터 → 2D 단면 플롯 → 평면 추가**를 누르세요.

```{figure} ../assets/surface-analysis/co-plane-add.png
:alt: 왼쪽에서 차분 데이터가 선택됐는지 확인합니다.

왼쪽에서 차분 데이터가 선택됐는지 확인합니다.
```

**(100)** 면을 선택하세요. 셀 중앙은 2.55619 Å이고 C와 O의 분율 좌표는 모두 x = 0.625입니다.
셀 길이를 곱하면 0.625 × 5.112382 Å ≈ **3.19524 Å**입니다.
구조에서 탄소를 클릭하고 Shift를 누른 채 산소를 클릭한 뒤 **선택한 원자에 오프셋 맞추기**를 누르세요.
(100) 방향은 그대로이고 **오프셋 / Å**만 3.195239로 바뀝니다.

```{figure} ../assets/surface-analysis/co-plane.png
:alt: 평면이 탄소와 산소, 바로 아래 구리 원자를 지납니다.

평면이 탄소와 산소, 바로 아래 구리 원자를 지납니다.
```

**2D 단면 플롯 열기**를 누르세요. 색 막대에서 0을 찾고 Cu–C 결합 부근과 산소 위쪽을 비교하세요.
이 지도는 평면 위 각 점의 밀도를 보여 줍니다. 평면 평균을 내면 이 무늬가 값 하나로 줄어듭니다.

```{figure} ../assets/surface-analysis/co-cross-section.png
:alt: Cu에서 C를 거쳐 O 쪽으로 커서를 옮기며 Δn의 부호가 어디서 바뀌는지 살펴보세요.

Cu에서 C를 거쳐 O 쪽으로 커서를 옮기며 Δn의 부호가 어디서 바뀌는지 살펴보세요.
```

그래프 설정에서 **표시 → 맵 + 등고선**을 고르고 **등고선 간격**을
**0.006 e/Å³**로 설정하세요. **원자 위치**와 **원소 레이블**을 켜세요.

```{figure} ../assets/surface-analysis/co-contours.png
:alt: Cu와 C 사이의 등고선을 따라가면 전자 밀도가 얼마나 변했는지 원자 위치와 함께 볼 수 있습니다.

Cu와 C 사이의 등고선을 따라가면 전자 밀도가 얼마나 변했는지 원자 위치와 함께 볼 수 있습니다. 간격을 줄이면 선이 늘어납니다.
```

**표시 → 등고선**으로 바꾸면 배경색 없이 등고선만 보입니다.
그림은 **PNG**, 단면의 수치 데이터는 **CSV**로 저장합니다. 저장하기 전에 양수와 음수의 선 모양을 확인하세요.

```{figure} ../assets/surface-analysis/co-lines.png
:alt: 부호 포함 선 스타일에서 실선은 양수, 점선은 음수입니다.

부호 포함 선 스타일에서 실선은 양수, 점선은 음수입니다.
```

단면 설정은 [2D 단면](field-planes.md)에서, 진공 퍼텐셜은 [Cu(111) 일함수](work-function.md)에서 더 볼 수 있습니다.

## CO on Cu 예제 열기

{download}`CO on Cu 프로젝트 <../../v_ase/data/CO-on-Cu.vase>`를 내려받고
**파일 → 열기**로 여세요. 80 × 80 × 384 격자 네 개(입력 세 개와 차분)와 양·음의 등밀도면,
탄소와 산소를 지나는 (100) 단면 **Through CO**가 저장돼 있습니다.
**씬 → 볼륨 데이터**에서 각 격자를 선택해 직접 만든 결과와 비교하세요.

```{vase-animation} ../assets/readme_charge_density_difference.gif
:fallback: ../assets/charge_density_difference.png
:alt: 구리 슬래브 위 CO 주변의 전자 밀도 차이와 주기적으로 확장한 단면
```

## 계산 프로그램별 단위 읽기

VASP의 CHGCAR와 CHG는 전자 수 밀도에 셀 전체 부피를 곱해 저장합니다. 앱에서
**VASP · CHGCAR**를 선택하면 Å³ 단위의 셀 부피로 나누어 e/Å³로 변환합니다. 셀 전체의 전자 수는
변환한 값의 합에 격자점 하나가 차지하는 부피 V/N을 곱한 값이며, 원래 파일에 저장된 값의 평균과
같습니다. 이 값을 `NELECT`와 비교하세요. VASP 밀도를 e/Å³로 읽을 때 Bohr 환산은 필요 없습니다.
참고로 1 e/bohr³는 약 6.7483 e/Å³입니다. LOCPOT는 eV, ELF는 무차원입니다.
[VASP CHGCAR 형식](https://vasp.at/wiki/index.php/CHGCAR) ·
[VASP LOCPOT 형식](https://vasp.at/wiki/LOCPOT)

Cube와 XSF는 격자의 기하를 적는 형식이라 서로 다른 물리량을 담을 수 있습니다.
**스타일 → 볼륨 데이터 → 원본 및 단위**에서 계산 프로그램과 물리량을 고른 뒤 환산한 사본을
추가하세요. Quantum ESPRESSO `pp.x`에서는 실제로 쓴 `plot_num`을 고릅니다. 예를 들어 전체 전자
밀도(`plot_num=0`, `spin_component=0`)는 e/bohr³이고 전체 퍼텐셜(`plot_num=1`)은 Ry입니다.
CP2K에서는 `E_DENSITY_CUBE`의 전자 밀도를 고르고, GPW의 원자가 밀도와 GAPW의 전전자 hard + soft
밀도를 구분하세요. GPAW의 전전자 밀도는 배열을 그대로 내보낸 것(e/Å³)인지, `Bohr**3`을 곱하는
Bader용 방법으로 쓴 것(e/bohr³)인지 구분하세요. 프리셋에 없는 프로그램이나 물리량은
**기타 · 단위 지정**을 고릅니다. 좌표를 고정한 세 계산에는 같은 전자구조 설정과 같은 밀도 정의를
쓰세요.
[Quantum ESPRESSO pp.x 출력 단위](https://www.quantum-espresso.org/Doc/INPUT_PP.html) ·
[CP2K E_DENSITY_CUBE](https://manual.cp2k.org/trunk/CP2K_INPUT/FORCE_EVAL/DFT/PRINT/E_DENSITY_CUBE.html) ·
[GPAW 밀도 내보내기](https://gpaw.readthedocs.io/tutorialsexercises/wavefunctions/charge/charge.html)

**Isovalue 단위**는 기준값을 입력하고 표시하는 단위를 바꿉니다. 그래프의 **단위**에서는 플롯과 CSV에
쓸 거리와 물리량의 단위를 따로 고릅니다. 단위를 바꿔도 물리적으로 같은 기준값이 유지됩니다.

## 단면 살펴보고 내보내기

**분석 → 볼륨 데이터**를 여세요. **평면 추가**를 누르면 (h k l)과, 격자 원점에서 법선을 따라 잰 부호
있는 거리를 정할 수 있습니다. 한 직선 위에 있지 않은 원자 세 개를 고르고 **선택한 원자를 지나는 단면**을
눌러도 됩니다. 원자가 더 많으면 평면은 원자들의 중심을 지나고, 수직 거리의 제곱합이 가장 작아지는
방향을 택합니다. 뷰포트에서 평면을 선택하고 `G`를 누르면 이동하고 `R`을 누르면 회전합니다.

**2D 단면 플롯**에서 **2D 단면 플롯 열기**를 누르세요. 평면마다 그래프가 따로 있습니다. 평면을 더
추가해 비교하거나 **평면 평균**을 옆에 함께 여세요. 그래프 머리글의 아이콘으로 플롯을 뷰포트로
옮기거나, 구조 옆에 도킹하거나, 오른쪽에 설정을 열 수 있습니다.

**단면 범위 → 단위 셀**은 셀 하나를 보여 줍니다. **뷰포트 반복**을 고르면 3D 화면에 반복한 셀만큼
보입니다. **주기 채우기**는 주기 경계가 있는 방향으로 같은 단면을 이어 붙여 그래프 창을 채웁니다.
처음 범위는 **창 배율**로 정하고, 그래프를 끌어 옆 셀을 살펴보세요. 어느 방식이든 주기성이 없는
경계에서는 잘립니다.

![CO가 놓인 셀 바깥까지 이어지는 단면과 점선으로 표시한 셀 경계](../assets/charge_density_periodic.png)

평면 설정의 **색상 범위**로 그래프에 표시할 값의 범위를 정합니다. **등고선 및 주석**에서는 등고선 간격,
선 모양과 굵기, 색, 배경을 고르세요. **단위 셀**을 켜면 셀 경계가 점선으로 나오고, 주기 채우기에서도
보입니다. **원자 위치**와 **원소 레이블**은 따로 켜고 끕니다. *u*와 *v* 창은 처음에 보일 범위를 단면 전체에
대한 백분율로 정합니다. 사각형을 그리면 그 영역이 확대됩니다. 사각형의 두 변은 따로 움직이므로 넓은
띠나 높은 기둥도 그대로 고를 수 있습니다. 그래프는 선택한 모양을 따르고 남는 자리는 비워 둡니다.
창 크기를 바꾸거나 일부 구간만 확대해도 *u*축과 *v*축에서 1 Å의 길이는 같으므로 등고선의 모양이
유지됩니다. **주기 채우기**에서는 끌면 이동하고, **Shift** 키를 누른 채 사각형을 그리면 확대됩니다.
**그래프 보기 초기화**를 누르면 색과 단위, 주석을 유지한 채 처음 범위로 돌아갑니다.

그래프 축에는 Å나 bohr를 쓸 수 있습니다. 등고선 색은 처음에 양수와 음수 isosurface의 색을 따릅니다.
**PNG**에는 화면에 보이는 영역이 저장됩니다. **CSV**에는 표시 범위나 확대 배율과 관계없이 셀 안의 전체
단면 표본이 저장됩니다.

전자 밀도라면 **평면 평균**(e/Å³), **단면 적분**(e/Å), **누적 전하**(e)도 그릴 수 있습니다. 법선은
(100), (010), (001) 중에서 고릅니다. 기울어진 셀에서도 거리는 역격자 방향을 따라 잽니다. 단면 적분은
평균에 셀 단면 하나의 넓이를 곱한 값이며 단위는 거리 단위에 따라 e/Å나 e/bohr입니다. 누적 전하는 단면
적분을 격자 원점에서부터 더한 값이고 전자 수의 변화로 표시합니다. 분자 Cube처럼 유한하고 끝점을
포함하지 않는 격자에서는 실제 격자점과 복셀의 왼쪽 값으로 적분합니다. 주기적이거나 끝점을 포함하는
프로파일에서는 사다리꼴 적분을 씁니다. 마지막 값은 셀 전체의 알짜 전하 차이입니다. 그래서 중성 조각을
기준으로 삼으면 전하가 많이 재분포해도 0에 가까울 수 있습니다. 프로파일 CSV에는 세 가지 양이 모두
들어갑니다.

## Slab 계산에서 진공 준위 찾기

전체 과정은 [Cu(111) 일함수](work-function.md)에서 따라 할 수 있습니다.

{download}`Cu(111) LOCPOT 예제 <../../examples/cu111_locpot/Cu111-LOCPOT.zip>`를 내려받아 압축을 풀고
`LOCPOT`를 여세요. 1×1 표면 셀에 Cu가 여섯 층 있고 양쪽에 진공이 12 Å씩 있습니다. VASP 6.4.3에서
15×15×1 Γ 중심 격자, 500 eV cutoff, 전자 수렴 기준 10⁻⁷ eV로 수행한 정적 PBE 계산입니다. ZIP에는 구조와
계산 설정이 들어 있습니다.

**LOCPOT**를 가져오고 계산에서 쓴 퍼텐셜을 고르세요. `LVHAR`에는 이온과 하트리 항이 들어 있고,
`LVTOT`에는 교환·상관 항도 들어 있습니다. 둘 다 단위는 eV입니다. 계산이 퍼텐셜을 두 개 썼다면 알맞은
스핀 채널을 고르세요. [VASP LOCPOT](https://vasp.at/wiki/LOCPOT)

**분석 → 볼륨 데이터 → 평면 평균 → 평면 평균 열기**를 누르고 이 slab에서는 **c\* · (001)** 방향을
고르세요. 그래프 안에서 포인터를 움직이면 세로선과 3D의 평면이 함께 움직입니다. 한 번 클릭하면 둘 다
고정됩니다. 고정한 선 가까이에서 위쪽의 빨간 −를 누르면 지워집니다. 이 기준선을 그림에 남기려면
그래프를 뷰포트에 놓고 이미지나 HTML을 내보낼 때 그래프를 포함하세요. 다른 격자 방향으로 평균을 내려면
그래프 설정에서 **법선**을 바꿉니다. 사각형을 그려 확대하고 **그래프 보기 초기화**로 처음 범위로
돌아가세요.

```{vase-animation} ../assets/readme_cu111_locpot.gif
:fallback: ../assets/readme_cu111_locpot.png
:alt: 진공의 평탄 구간과 움직이는 탐침 평면이 보이는 Cu(111) 평면 평균 퍼텐셜(eV)
```

VASP 격자가 N층이고 셀의 수직 높이가 H이면 i번째 표본은 iH/N에 있습니다(i = 0, …, N − 1).

**진공 준위**를 펼쳐 원자 위아래의 후보를 살펴보세요. **영역**을 고르면 그래프에 주황색 띠가 생기고, 띠의
폭이 평균 구간입니다. 검은 선과 청록색 평면은 한 높이를 나타냅니다. 기본 설정은 기울기의 절댓값이
0.002 eV/Å보다 작은 원본 표본이 1 Å 이상 이어지는 구간을 찾습니다. 가장 큰 주기 간격이 구조의 진공과
맞는지 확인하세요. 공유된 평탄 구간 하나로 두 표면을 따로 구분할 수는 없습니다. 단면 CSV에는 적용한
가우시안 폭이 복셀 단위로 기록됩니다. 평면 평균과 전하 적분은 항상 원본 격자를 씁니다.
