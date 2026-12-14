# Cu(111) 일함수

금속의 페르미 준위에 있는 전자를 표면 밖 진공으로 꺼내는 데 드는 에너지가 일함수입니다.
아래 그래프에서 Cu 층 양옆으로 전위가 평평한 구간을 찾아보세요. 관심 있는 면의
진공 준위에서 같은 계산의 페르미 에너지를 빼면 그 면의 일함수를 구할 수 있습니다.

**Φ = E<sub>vac</sub> − E<sub>F</sub>** (eV)

{download}`Cu(111) 예제 내려받기 (ZIP, 3.5 MB) <../examples/cu111_locpot/Cu111-LOCPOT.zip>`
· [LOCPOT부터 시작하기](#cu-kr-open) · [English](work-function.md)

```{vase-profile} ko
```

## 1. 슬래브와 진공 준비하기

예제 파일을 받았다면 [LOCPOT 열기](#cu-kr-open)부터 시작하세요. 압축 파일에는
LOCPOT와 POSCAR, KPOINTS, INCAR, OSZICAR가 들어 있습니다. 여기서 진공 준위까지
구할 수 있습니다. 실제 일함수를 계산하려면 같은 계산에서 나온 OUTCAR나 vasprun.xml도 필요합니다.

예제에서는 1 × 1 셀에 Cu를 여섯 층 쌓고 양쪽에 각각 약 12 Å의 진공을 두었습니다.
최종 좌표를 고정한 채 PBE와 Γ 중심의 15 × 15 × 1 k점 격자로 SCF 계산을 했습니다.
직접 계산할 때는 층수와 진공 두께, k점 수를 늘려도 일함수가 안정적인지 확인하세요.

```text
PREC   = Accurate
GGA    = PE
ENCUT  = 500
EDIFF  = 1E-7
ISMEAR = 1
SIGMA  = 0.1
IBRION = -1
NSW    = 0
LVHAR  = .TRUE.
```


[LVHAR](https://vasp.at/wiki/LVHAR)는 이온과 하트리 항의 합을 LOCPOT에 eV로 기록합니다.
이 설정에서는 LVTOT를 생략합니다. 비대칭 슬래브는 표면의 법선 방향으로
[쌍극자 보정](https://vasp.at/wiki/LDIPOL)과 잔류 전기장을 점검하세요.

## 2. 같은 계산에서 페르미 에너지 읽기

직접 계산했다면 LOCPOT를 만든 폴더에서 아래 명령 중 하나로 마지막 값을 읽으세요.
전자 상태의 수렴을 확인하고 부호까지 eV로 기록하세요.

```bash
grep 'name="efermi"' vasprun.xml | tail -1
grep 'E-fermi' OUTCAR | tail -1
```


벌크 계산과 slab 계산은 전위의 기준점이 다를 수 있습니다. LOCPOT를 만든
slab 계산에서 페르미 에너지를 읽으세요. OSZICAR에 있는 총에너지는 이 식에 쓸 수 없습니다.

[VASP 일함수 계산 안내](https://vasp.at/wiki/Computing_the_work_function)

(cu-kr-open)=
## 3. LOCPOT 열기

`LOCPOT`를 열어 구조와 격자를 함께 읽으세요. 슬래브가 이미 열려 있다면
**Style → Volumetric data → Import volumetric data…** 버튼을 사용하세요.
**VASP · LOCPOT**, **LVHAR**, **FP64**를 선택하고 단위가 eV인지 확인하세요.

```{figure} assets/surface-analysis/cu-open.png
:alt: LOCPOT를 선택하고 Analyze → Volumetric data를 여세요.

LOCPOT를 선택하고 Analyze → Volumetric data를 여세요.
```

## 4. ab 평면에 대해 평균 내기

**Planar average → Open planar average**에서 법선을 **c\* · (001)** 방향으로 정하세요.
각 높이에서 ab 평면 전체의 평균을 구합니다. 이 셀의 법선은 z 방향이지만
기울어진 셀에서는 c*와 c의 방향이 다를 수 있습니다.

```{figure} assets/surface-analysis/cu-plain.png
:alt: 전위가 깊게 내려간 곳을 세어 보세요. 여섯 골이 Cu 여섯 층과 하나씩 대응합니다.

전위가 깊게 내려간 곳을 세어 보세요. 여섯 골이 Cu 여섯 층과 하나씩 대응합니다.
```

그래프에서 **30 Å** 근처를 클릭한 뒤 **Front**로 보세요. 검은 세로선과 청록색
평면은 같은 높이에 있습니다. 고정한 선 위의 빨간 −를 누르면 해제됩니다.

```{figure} assets/surface-analysis/cu-edge.png
:alt: 그래프에서 짚은 30 Å 지점은 맨 위 Cu 층을 지나 진공 쪽에 있습니다.

그래프에서 짚은 30 Å 지점은 맨 위 Cu 층을 지나 진공 쪽에 있습니다.
```

## 5. 표면 양쪽의 진공 준위 비교하기

**Vacuum level**에서 **Min. width**를 1 Å, **ΔE**를 격자 간격당 0.002 eV로
두고 **Region → Lower**를 고르세요.

```{figure} assets/surface-analysis/cu-lower.png
:alt: 왼쪽 주황색 띠는 아래쪽 표면 바깥의 진공 구간입니다.

왼쪽 주황색 띠는 아래쪽 표면 바깥의 진공 구간입니다.
```

윗면은 **Upper**로 바꿔 확인합니다. **Select region…** 항목으로 돌아가면
고정한 평면은 유지되고 띠가 사라집니다.

```{figure} assets/surface-analysis/cu-band.png
:alt: 윗면에서 읽은 진공 준위는 **4.526339 eV**입니다. 아래 입력란에 페르미 에너지로
**−0.40 eV**를 넣어 보세요. 음수를 빼므로 **4.526339 − (−0.40) ≈ 4.93 eV**가 됩니다.

여기서 −0.40 eV는 계산 방법을 보여 주려고 가정한 값입니다. 직접 구한 일함수를
보고할 때는 같은 slab 계산에서 읽은 페르미 에너지를 넣으세요.

```

구조를 돌려 평면이 원하는 표면 바깥에 놓였는지 확인하세요.

```{figure} assets/surface-analysis/cu-vacuum.png
:alt: 평면을 이동해도 선택한 진공 구간은 유지됩니다.

평면을 이동해도 선택한 진공 구간은 유지됩니다.
```

구간을 찾을 때는 5점 이동 평균을 사용하고, 평균값은 원래 표본으로 구합니다.
기울기가 남아 있다면 진공 두께와 쌍극자 보정을 확인하세요.

![Cu(111)의 평면 평균 전위와 위쪽 진공 구간 확대도. 안쪽 경계의 기울기와 구간 평균을 비교하세요.](assets/surface-analysis/cu111-potential.png)

| 표면 | 구간 (Å) | 평균 전위 (eV) | 최댓값과 최솟값의 차이 (eV) |
| --- | ---: | ---: | ---: |
| 아래 | 0.000–8.814 | 4.526314 | 0.01151 |
| 위 | 25.622–34.367 | 4.526339 | 0.01147 |

두 평균의 차이는 약 0.03 meV입니다. 각 구간 내부의 변화가 더 크기 때문에
표시된 자릿수를 그대로 물리적 정확도로 해석하면 안 됩니다.
{download}`504개 표본 내려받기 (CSV) <assets/surface-analysis/cu111-potential.csv>`

## 6. 일함수 계산하기

윗면의 진공 준위는 실제 LOCPOT에서 얻은 **4.526339 eV**입니다.
연습을 위해 페르미 에너지를 **−0.40 eV**로 가정하면 **4.526339 − (−0.40) ≈ 4.93 eV**입니다.
이 일함수는 뺄셈 연습값입니다. 예제 파일만으로는 실제 일함수를 확정할 수 없습니다.

```{raw} html

<div class="vase-practice" lang="ko"></div>
```

깨끗한 Cu(111)의 실험값은 **4.94 ± 0.03 eV**입니다.
[Gartland, Berge와 Slagsvold, Physical Review Letters 28, 738 (1972)](https://doi.org/10.1103/PhysRevLett.28.738).
계산과 비교할 때는 표면 처리 조건과 흡착 여부를 함께 확인하세요.

[CO 흡착 전후의 전자 밀도 차이 보기](charge-density-difference-ko.md)
