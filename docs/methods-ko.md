# 계산식과 매개변수 선택

[English](methods.md) · [수치 검증과 재현 방법](scientific-validation.md)

원자 사이 거리가 2.8이라고 할 때 단위가 Å인지, LAMMPS의 환산 길이인지부터 확인합니다. 궤적이라면 프레임 사이에 같은 원자를 따라갈 수 있는지도 중요합니다. 아래에서는 좌표와 셀 벡터를 행벡터로 씁니다. 물리 단위로 변환한 구조의 길이, 에너지, 힘은 각각 Å, eV, eV/Å입니다.

| 알고 싶은 내용 | 관련 계산과 실습 |
|---|---|
| 원소, 질량, ID가 어디서 왔나? | [LAMMPS 파일과 단위](lammps-ko.md) |
| 원자 하나에 이웃은 몇 개인가? | [부분 RDF와 배위수](rdf-ko.md) |
| 이 정도 움직임으로 확산계수를 구할 수 있나? | [MSD, 시간 원점과 Einstein 확산계수](diffusion-ko.md) |
| 어느 영역에서 원자 배열의 방향이 비슷한가? | [국소 결정성, 구면조화함수와 구조 비교](crystallinity-ko.md) |
| 두 층을 맞출 때 얼마나 늘어나나? | [두 계면의 검증 결과와 변형률 비교](commensurate_validation.md) |

## 좌표와 주기 경계

셀 벡터 세 개를 쌓은 행렬을 $A$, 원점을 $\mathbf o$, 분율 좌표를 $\mathbf s$라고 하면 $\mathbf r=\mathbf o+\mathbf s A$입니다. 역행렬이 있으면 $\mathbf s=(\mathbf r-\mathbf o)A^{-1}$로 되돌릴 수 있습니다. 두 위치의 원점이 같을 때는 차를 구하면 원점 항이 사라집니다.

$$
\mathbf d_{\mathbf n}=\mathbf r_j-\mathbf r_i+\mathbf n A,\qquad
d_{\mathrm{MIC}}=\min_{\mathbf n}\|\mathbf d_{\mathbf n}\|_2 .
$$

정수 벡터 $\mathbf n$은 주기적인 방향에서만 값을 바꿀 수 있습니다. **Minimum image**는 이 중 가장 짧은 거리를 고릅니다. 비스듬한 셀에서는 분율 좌표를 축마다 반올림하면 더 가까운 이미지를 놓칠 수 있습니다. 반복 셀 여러 칸에 걸친 길이를 잴 때는 측정하려는 이미지를 직접 지정하세요. [ASE의 기하 계산](https://docs.ase-lib.org/ase/geometry.html)도 참고하세요. [RDF](rdf-ko.md)는 반경 안에 들어온 여러 이미지를 셀 수 있습니다.

세 원자의 각도는 가운데 원자에서 양쪽으로 향하는 벡터 $\mathbf u,\mathbf v$를 써서 $\cos^{-1}[(\mathbf u\cdot\mathbf v)/(|\mathbf u||\mathbf v|)]$로 구합니다. 네 원자의 이면각은 가운데 결합에 수직인 평면에 양 끝의 결합을 투영하고 내적과 외적으로 방향을 구합니다. 궤적 전체에서 원자 순서와 각도 표기 범위를 맞추세요. 길이나 투영 벡터가 0인 경우에는 해당 각도를 정의할 수 없습니다.

## 회전 중심과 질량

선택한 원자의 위치를 $\mathbf r_i$, 가중치를 $w_i$, 회전 행렬을 $Q$, 확대 배율을 $s$라고 합시다. 회전 중심 $\mathbf p$와 변환한 좌표는 다음과 같습니다.

$$
\mathbf p=\frac{\sum_i w_i\mathbf r_i}{\sum_i w_i},\qquad
\mathbf r_i'=\mathbf p+s(\mathbf r_i-\mathbf p)Q .
$$

기본값 **Selection centroid**는 모든 $w_i=1$입니다. 질량중심은 각 원자의 시뮬레이션 질량 $m_i$를 씁니다. 고리를 움직일 때는 고리 중심을, 질량에 따른 움직임을 비교할 때는 질량중심을 쓰면 됩니다. 분자가 셀 경계에서 나뉘었다면 먼저 이어 붙이세요. $s=1$이면 회전해도 길이가 같고, 회전 없이 $s=2$로 두면 선택한 원자 사이 거리가 두 배가 됩니다. 화면만 옮기는 옵션과 좌표를 바꾸는 [Move](move.md), [Rotate](rotate.md), [Scale](scale.md)를 구분하세요.

내보낸 ASE 배열에서 질량을 검산할 때는 `atoms.arrays["masses"]`를 확인하세요. 셀 전체의 밀도는 $\rho=\sum_i m_i/V$입니다. u와 Å³로 구한 값에 1.66054를 곱하면 g/cm³가 됩니다. 셀에 진공이 길면 이 값이 작아집니다. $\mathbf x_i=\mathbf r_i-\mathbf p$일 때 질량중심에 대한 관성 텐서는 $\sum_i m_i[(\mathbf x_i\cdot\mathbf x_i)I-\mathbf x_i^\mathsf T\mathbf x_i]$입니다. 두 식 모두 실제 질량이 필요합니다. Type 번호만으로 질량을 정할 수 없습니다.

## Supercell과 계면 정합

정수 행렬 $M$으로 셀을 바꾸면 $A'=MA$이고 원자 수는 $N'=|\det M|N$입니다. 화면에서만 반복한 구조는 원래 원자 수를 유지합니다. 반복한 전체를 편집하려면 먼저 실제 셀로 바꾸세요. Guest의 offset을 옮기면 원점과 원자가 함께 움직이고 셀 벡터는 그대로입니다.

**Match cells**에서 host와 guest의 후보 경계를 같은 2차원 좌표계에서 $H,G$로 씁니다. Guest를 회전한 경계가 $GQ$일 때 공통 경계 $C$를 정하면 양쪽 변환이 결정됩니다.

$$
D_h=H^{-1}C,\qquad D_g=(GQ)^{-1}C,\qquad
\epsilon_{\max}=\max_{D\in\{D_h,D_g\},i}|\sigma_i(D)-1|.
$$

특잇값 $\sigma_i$는 주방향의 길이 비입니다. 0.99이면 그 방향으로 1% 줄어든 것입니다. **Guest**는 $C=H$, **Host**는 $C=GQ$, **Shared**는 두 경계의 산술평균입니다. Shared는 층별 탄성계수를 고려하지 않습니다. 변형률 상한은 양쪽 모두에 적용합니다. 허용 변형을 늘리기 전에 우선 탐색 면적을 키워 보세요. 큰 셀은 더 좋은 정합을 찾을 여지가 있는 대신 원자 수와 계산 비용이 늘어납니다.

성분 평균은 $e=(D+D^\mathsf T)/2-I$에서 $(|e_{xx}|+|e_{yy}|+|e_{xy}|)/3$을 구하므로 축에 따라 달라집니다. CellMatch 비교값 $\|(DD^\mathsf T-I)/2\|_F/3$은 논문 예제와 대조한 재구성식입니다. [검증에 쓴 행렬과 원논문](commensurate_validation.md) · [*Comput. Phys. Commun.* **197**, 324 (2015)](https://doi.org/10.1016/j.cpc.2015.08.038) · [*J. Phys. Condens. Matter* **29**, 185901 (2017)](https://doi.org/10.1088/1361-648X/aa66f3)

[Registry map](registry.md)은 선택 영역을 통째로 옮기며 계면을 가로지르는 거리를 비교합니다. $d$는 가장 가까운 이미지까지의 거리, $r_0$는 두 공유결합 반지름의 합입니다. 이 합이 0.2 Å보다 작으면 0.2 Å를 씁니다.

$$
S_{\rm contact}=\frac{1}{N_{\rm sel}}\sum_{i\in{\rm sel},j\in{\rm host}}
e^{-(d_{ij}/r_{0,ij})^6},\qquad
S_{\rm bond}=\sqrt{\left\langle(d_{ij}/r_{0,ij}-1)^2\right\rangle_{\rm initial\ bonds}} .
$$

첫 값이 작으면 지나치게 가까운 접촉이 적습니다. 둘째 값은 처음에 결합 범위 안에 있던 쌍만 추적합니다. 값이 클수록 기준 거리에서 많이 벗어난 것입니다. 격자점 수를 늘려도 최솟값의 위치가 비슷한지 확인하세요. 두 값 모두 무차원이라 결합 에너지로 쓸 수 없습니다.

## 배위 다면체

거리 cutoff를 늘리면 두 번째 껍질까지 들어올 수 있습니다. 해당 쌍의 RDF에서 첫 골을 찾은 뒤 cutoff를 조금씩 바꿔 이웃 수가 안정적인지 확인하세요. 여러 리간드가 섞이면 필요한 종류를 모두 모아 convex hull을 만듭니다. 내부에 있는 이웃은 배위수에만 들어가므로 꼭짓점 수와 다를 수 있습니다. 중심이 외부에 있다는 경고도 확인하세요.

거리 $l_i$가 $n$개이고 평균이 $\bar l$일 때 왜곡 지수는 $n^{-1}\sum_i |l_i-\bar l|/\bar l$입니다. 거리가 전부 같으면 결합각이 달라도 0입니다. [*Acta Crystallogr. B* **30**, 1195 (1974)](https://doi.org/10.1107/S0567740874004560)

대응하는 정다면체가 있을 때만 같은 부피의 정다면체 외접 반지름 $l_0$와 인접 꼭짓점 사이의 이상적인 중심각 $\theta_0$를 사용합니다. $m$은 실제 모서리 수입니다.

$$
\lambda=\frac{1}{n}\sum_i(l_i/l_0)^2,\qquad
\sigma_\theta^2=\frac{\sum_{e=1}^m(\theta_e-\theta_0)^2}{m-1}.
$$

중심이 정확히 가운데인 정팔면체라면 $\lambda=1$이고 각도 분산은 0도²입니다. 열두 모서리만 셉니다. 평면을 그릴 때 생긴 대각선은 제외합니다. 참조 도형이 없으면 빈칸으로 표시합니다. [Polyhedra](polyhedra.md) · [*Science* **172**, 567 (1971)](https://doi.org/10.1126/science.172.3983.567)

## 원자 대응과 경로 보간

프레임마다 유지되는 고유 ID가 있으면 먼저 사용하세요. ID가 없을 때 **Match atoms…**의 거리 방식은 같은 원소 안에서 $\sum_i d_{i,\pi(i)}$가 최소인 순열 $\pi$를 구합니다. 고립된 분자에는 Cartesian, 같은 주기 셀에는 MIC가 적합합니다. 이온 두 개가 자리를 맞바꿨을 때 가까운 자리끼리 연결하면 이동을 놓칠 수 있습니다. 확산 계산에서는 입자의 정체성을 먼저 확인하세요.

**SOAP + translation**은 주변의 같은 원소 $Z$를 가우시안으로 펼칩니다. 간단히 쓰면 $\rho_i^Z(\mathbf r)=\sum_{j\in Z}\exp[-|\mathbf r-\mathbf r_{ij}|^2/(2\sigma^2)]$입니다. DScribe가 이를 반경 함수와 구면조화함수로 전개해 회전에 불변인 벡터를 만듭니다. 구현값은 $r_{\rm cut}=5$ Å, $\sigma=0.5$ Å, $n_{\max}=4$, $\ell_{\max}=4$로 고정돼 있습니다. 폭이 넓으면 작은 변위에 둔감해지고, 반경이 크면 더 먼 이웃까지 들어갑니다. 차수를 높이면 세부 구조를 더 잘 구별하는 대신 연산량이 늘어납니다.

벡터를 $\max(\|\mathbf p\|,10^{-15})$로 나눈 뒤 벡터 사이의 제곱거리로 이동 후보를 만듭니다. 공간에서 원자를 다시 대응시킬 때도 거리를 제곱합니다. 후보마다 원소별 잔차 제곱 평균을 구한 뒤 원소마다 같은 비중으로 평균합니다. 대칭적으로 같은 환경이 여럿이라면 직접 대응을 확인하세요. [DScribe SOAP](https://singroup.github.io/dscribe/latest/tutorials/descriptors/soap.html) · [*Phys. Rev. B* **87**, 184115 (2013)](https://doi.org/10.1103/PhysRevB.87.184115) · [*Comput. Phys. Commun.* **247**, 106949 (2020)](https://doi.org/10.1016/j.cpc.2019.106949)

두 프레임 사이에 $m$개를 삽입하면 제약을 걸기 전의 선형 보간은 $\mathbf R_k=\mathbf R_0+k\Delta\mathbf R/(m+1)$입니다. 가장 짧은 경로로 셀 경계를 건널 때 MIC를 켜세요. 이미지를 늘려도 직선 경로 위의 점만 늘어납니다. 원자끼리 겹치는지 살펴보고 별도로 경로를 최적화하세요.

힘을 저장한 경우 [Energy graph](data-input.md#neb-fits-and-force-tangents)는 $3N$차원 좌표의 거리 $s_{k+1}-s_k=\|\mathbf R_{k+1}-\mathbf R_k\|_2$를 더합니다. ASE `fit_raw`는 단위 접선 $\hat{\mathbf t}_k$에 대해 기울기 $-\mathbf F_k\cdot\hat{\mathbf t}_k$를 구하고 각 구간의 양 끝 에너지와 기울기를 만족하는 3차식을 만듭니다. 이미지가 성기면 곡선이 과도하게 솟을 수 있으니 계산한 최고 에너지와 보간값을 함께 확인하세요. [ASE NEB](https://docs.ase-lib.org/ase/neb.html) · [*J. Chem. Phys.* **113**, 9901 (2000)](https://doi.org/10.1063/1.1329672)

## 배치와 구조 최적화

Allow 상자들의 합집합에서 Reject 상자들의 합집합을 뺍니다. 남은 분율 공간이 $f$이면 부피는 $f|\det A|$이고, 넣은 입자 수를 이 부피로 나누면 명목 수밀도가 됩니다. 겹친 부분은 한 번만 셉니다. 상자가 좁거나 최소 거리가 길면 충분한 자리를 찾지 못할 수 있습니다. [영역과 seed](insertion-regions.md)를 기록하고 여러 seed에서 결과를 비교하세요.

[내장 반발 모형](relaxation.md)은 접촉 거리 $r_c$와 강도 $k$를 씁니다. 두 원자가 거리 $r$만큼 떨어져 있을 때 $x=\max(0,r_c-r)$로 두면 다음과 같습니다.

$$
E_{\rm pair}=\tfrac12 kx^2,\qquad |F_{\rm pair}|=kx\quad(r>0).
$$

$r_c$를 키우면 힘이 작용하는 쌍이 늘어납니다. $k$를 키우면 같은 겹침에도 더 강하게 밀어냅니다. 먼저 가장 짧은 거리를 확인하세요. 배치 과정은 FIRE, 일반 고정 셀 최적화는 ASE QuasiNewton을 씁니다. 힘 허용값을 낮추면 제약 조건 적용 후 남은 최대 힘이 더 작아야 수렴합니다. 최대 단계 수에 도달했다면 실제 힘을 확인하세요. 물리적인 에너지 차이를 구하려면 해당 계에서 검증한 계산기가 필요합니다. [ASE 최적화](https://docs.ase-lib.org/ase/optimize.html) · [*Phys. Rev. Lett.* **97**, 170201 (2006)](https://doi.org/10.1103/PhysRevLett.97.170201)

## 전자 밀도와 시각화

Miller 지수 $\mathbf h=(h,k,l)$의 면 법선은 $\mathbf g=A^{-1}\mathbf h^\mathsf T$와 평행합니다. 여기서는 $2\pi$를 넣지 않습니다. 인접한 위상면의 간격은 $1/|\mathbf g|$입니다. [단면](field-planes.md)의 Offset은 단위 법선 방향의 거리입니다. 해상도를 높여도 원래 격자에 없는 정보가 생기지는 않습니다. 등고선 모양을 읽을 때는 두 축의 길이 눈금을 같게 유지하세요.

같은 격자에 정렬된 장은 $f=\sum_i c_i f_i$로 합칩니다. [전하 밀도 차이](charge-density-difference-ko.md)는 전체, 고정한 기판, 고정한 흡착종 순으로 계수 $(+1,-1,-1)$을 씁니다. 전자 수밀도 차이가 양수면 전자가 늘어난 영역입니다. 적분은 $V\sum_j f_j/N_{\rm grid}$로 근사합니다. 셀과 원점, 단위, 전자 수와 스핀 채널을 먼저 맞추세요.

높이별 격자가 균일하면 평면 평균은 $\bar V(z)=\sum_{xy}V(x,y,z)/(N_xN_y)$입니다. [일함수](work-function-ko.md)는 $\Phi=V_{\rm vac}-E_F$입니다. 슬래브에 의한 진동과 쌍극자 보정의 불연속점을 피해 평평한 구간을 고르세요. 창을 옮겨 보고 슬래브 양쪽을 비교하세요. 진공 전체가 기울어져 있으면 한 가지 진공값을 고르기 어렵습니다.

[물 표면](water-surface.md)은 O–H cutoff 안에서 가장 가까운 O에 H를 할당하고 H가 두 개 붙은 O만 중심 $\mathbf c_i$로 삼습니다. 각 축으로 약 $3\sigma$까지의 상자에서 $\sum_i\exp[-|\mathbf r-\mathbf c_i|^2/(2\sigma^2)]$를 더합니다. 폭이 커지면 이웃한 영역이 이어지고 등값을 높이면 영역이 줄어듭니다. 격자 간격을 줄여 경계를 비교하세요. 정규화하지 않은 시각화용 값이므로 밀도 단위를 붙이지 않습니다.

[속성별 반지름](property-radius.md)은 $t=\mathrm{clip}[(x-x_{\min})/(x_{\max}-x_{\min}),0,1]$로 두고 기존 반지름에 $f_{\min}+(f_{\max}-f_{\min})t^p$를 곱합니다. 배율이 증가하도록 설정하면 $p>1$은 중간값을 작게, $0<p<1$은 크게 보여 줍니다. 1부터 시작하고 프레임마다 같은 범위를 쓰세요. 색과 반지름, 화살표 배율은 표시 방식만 바꿉니다.

## 논문에 기록할 내용

v_ase 버전, 자료 출처, 단위, 경계 조건, 원자 ID, 그룹 정의, 프레임 범위, 매개변수, 수렴 확인 방법을 함께 기록하세요. 실제 사용한 방법과 자료를 각각 인용하세요. 원자 구조와 기준값, 기하 계산, 최적화에는 ASE를 사용합니다. [*J. Phys. Condens. Matter* **29**, 273002 (2017)](https://doi.org/10.1088/1361-648X/aa680e). [용융 NaCl](diffusion-ko.md)과 [Cu](crystallinity-ko.md) 예제에서 각 궤적의 계산 조건과 출처를 확인할 수 있습니다. 예제에서 구한 수치는 해당 입력과 설정에 한정됩니다.
