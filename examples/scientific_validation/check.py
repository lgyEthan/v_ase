"""Reproduce three published scientific regression cases with synthetic inputs."""

import numpy as np
from ase import Atoms
from ase.calculators.singlepoint import SinglePointCalculator

from v_ase.trajectory_tools import match_trajectory_indices, trajectory_energy_series
from v_ase.volumetric import VolumetricData, combine_volumetric_datasets


def check_neb():
    first = Atoms("Cu2", positions=[[0, 0, 0], [3, 0, 0]])
    first.new_array("id", np.array([7, 9]))
    last = first.copy()
    last.positions[0, 0] = 1
    last = last[[1, 0]]
    for frame, energy in ((first, 0), (last, 1)):
        frame.calc = SinglePointCalculator(frame, energy=energy, forces=np.zeros((2, 3)))

    rejected = trajectory_energy_series([first, last], neb_images=2, neb_mic=False)
    if "different particle ID order" not in rejected.get("nebError", ""):
        raise AssertionError("The shuffled particle rows must be diagnosed.")

    frames = match_trajectory_indices([first, last], mode="cartesian")
    fit = trajectory_energy_series(frames, neb_images=2, neb_mic=False)["neb"]
    np.testing.assert_allclose(fit["path"], [0, 1], rtol=0, atol=1e-12)
    path = np.asarray(fit["fitPath"])
    # Zero endpoint slopes define this Hermite cubic on the 1 Å interval.
    np.testing.assert_allclose(fit["fitEnergies"], 3 * path**2 - 2 * path**3, rtol=0, atol=1e-12)


def check_spin():
    def field(component, value):
        return VolumetricData(
            name=component, values=np.full((2, 2, 2), value, dtype=float),
            cell=np.diag([2., 3., 4.]), quantity="magnetization_density",
            component=component, units="1/angstrom^3", metadata={"spin_basis": np.eye(3).tolist()},
        )

    a, b = field("magnetization_x", 3), field("magnetization_x", 1)
    derived = combine_volumetric_datasets([a, b], [1, -1])
    np.testing.assert_allclose(derived.values, 2, rtol=0, atol=1e-12)
    np.testing.assert_allclose(derived.summary()["integral"], 48, rtol=0, atol=1e-12)

    incompatible = field("magnetization_y", 1)
    try:
        combine_volumetric_datasets([a, incompatible], [1, -1], assume_compatible=True)
    except ValueError as exc:
        if "same field component" not in str(exc):
            raise
    else:
        raise AssertionError("Distinct spin components must be diagnosed.")


if __name__ == "__main__":
    check_neb()
    check_spin()
    print("NEB trajectory identity, Hermite fit and spin-field checks passed.")
