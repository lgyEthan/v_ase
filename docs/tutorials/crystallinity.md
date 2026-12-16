# Follow melting in copper

:::{container} lesson-en

Start **Tutorial → Local order**. The middle of this periodic Cu slab was melted first. The two ordered ends touch across the periodic boundary. Follow the same 1,024 atoms for 40 ps. Leave **Averaged bond order**, ℓ = 6 and k = 7 selected for the comparison below.

{download}`Download the Cu trajectory <../../v_ase/data/tutorial/Cu_EMT_interface.traj>`

The sample uses the Cu parameters of [ASE EMT](https://docs.ase-lib.org/_modules/ase/calculators/emt.html). The 4 × 4 × 16 FCC starting cell used a lattice constant of 3.71 Å. The outer layers were held fixed while the middle half was heated to a target of 2,400 K for 6 ps and conditioned for 1.5 ps at the production target. All atoms were released with new velocities at 1,400 K. A Langevin thermostat (0.2 ps damping time) and weak axial pressure feedback (0 GPa target) were used with a 4 fs integration step. The lesson retains one frame per ps. Frame 1 is the prepared configuration. The endpoints have not yet had time to fluctuate.

Use the [definitions and reporting checklist](../crystallinity.md) to compare a second k. In this example, the changing mean tracks a loss of order at one target temperature. Inferring a coexistence temperature would require separate runs.

:::

:::{container} lesson-ko

**튜토리얼 → 국소 질서**를 여세요. 구리 셀의 중앙을 먼저 녹인 예제입니다. 위아래의 규칙적인 층은 주기 경계를 넘어 이어집니다. **Averaged bond order**, ℓ = 6, k = 7을 그대로 두고 원자 1,024개의 배열이 40 ps 동안 어떻게 바뀌는지 살펴보세요.

{download}`Cu 예제 내려받기 <../../v_ase/data/tutorial/Cu_EMT_interface.traj>`

[ASE EMT](https://docs.ase-lib.org/_modules/ase/calculators/emt.html)의 Cu 매개변수를 썼습니다. 격자 상수 3.71 Å인 FCC 셀을 4 × 4 × 16으로 늘린 뒤 양 끝의 원자를 고정하고 중앙 절반을 2,400 K에서 6 ps, 목표 온도에서 1.5 ps 동안 준비했습니다. 고정을 풀고 전체에 새 속도를 부여한 시점이 화면의 첫 프레임입니다. 목표 온도는 1,400 K, 적분 간격은 4 fs, Langevin 감쇠 시간은 0.2 ps입니다. 긴 축의 압력이 0 GPa에 가까워지도록 셀 길이를 조절했습니다. 실습에는 1 ps 간격의 프레임을 담았습니다.

[계산식과 설정 방법](../crystallinity-ko.md)을 읽고 k = 12일 때도 비교해 보세요. 한 온도에서 결정 질서가 약해지는 과정을 보여주는 예제입니다. 평형 녹는점을 구하려면 별도의 공존 계산이 필요합니다.

:::

```{vase-lesson} 18
```
