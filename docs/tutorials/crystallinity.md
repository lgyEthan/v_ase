# Follow melting in copper

Start **Tutorial → Local order**. The middle of this periodic Cu slab was melted first. The two ordered ends touch across the periodic boundary. Follow the same 1,024 atoms for 40 ps. Leave **Averaged bond order**, ℓ = 6 and k = 12 selected for the comparison below.

{download}`Download the Cu trajectory <../../v_ase/data/tutorial/Cu_EMT_interface.traj>`

The sample uses the Cu parameters of [ASE EMT](https://docs.ase-lib.org/_modules/ase/calculators/emt.html). The 4 × 4 × 16 FCC starting cell used a lattice constant of 3.71 Å. The outer layers were held fixed while the middle half was heated to a target of 2,400 K for 6 ps and conditioned for 1.5 ps at the production target. All atoms were released with new velocities at 1,400 K. A Langevin thermostat (0.2 ps damping time) and weak axial pressure feedback (0 GPa target) were used with a 4 fs integration step. The lesson retains one frame per ps. Frame 1 is the prepared configuration. The endpoints have not yet had time to fluctuate.

With k = 12 the mean falls from 0.3981 to 0.1521. Use the [definitions and reporting checklist](../crystallinity.md) to compare a second k. In this example, the changing mean tracks a loss of order at one target temperature. Inferring a coexistence temperature would require separate runs.

```{vase-lesson} 18
```
