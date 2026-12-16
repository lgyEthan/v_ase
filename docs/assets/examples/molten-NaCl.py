"""Reconstruct the v_ase molten-salt tutorial from the single-rank LAMMPS run.

Run in a fresh directory with the two files downloaded from the manual:
    lmp -in molten-NaCl.in
    python molten-NaCl.py
The ASE trajectory has wrapped coordinates in atom-ID order. The small
reference archive records the matching unwrapped coordinates and the original
first-origin LAMMPS MSD values for independent verification.
"""
from pathlib import Path

from ase import Atoms
from ase.io import write
import numpy as np


def convert():
    frames = []
    unwrapped = []
    all_chloride = []
    with Path("molten-NaCl.dump").open() as source:
        for step in range(0, 20001, 20):
            header = [next(source).strip() for _ in range(9)]
            assert header[:5] == ["ITEM: TIMESTEP", str(step), "ITEM: NUMBER OF ATOMS",
                                  "512", "ITEM: BOX BOUNDS pp pp pp"]
            assert header[8] == "ITEM: ATOMS id type x y z xu yu zu"
            bounds = np.loadtxt(header[5:8])
            assert np.all(bounds[:, 0] == 0)
            raw = np.loadtxt([next(source) for _ in range(512)])
            np.testing.assert_array_equal(raw[:, 0], np.arange(1, 513))
            if not step:
                types = raw[:, 1].astype(int)
                cell = bounds[:, 1]
                np.testing.assert_array_equal(np.bincount(types), [0, 256, 256])
            np.testing.assert_array_equal(raw[:, 1], types)
            np.testing.assert_array_equal(bounds[:, 1], cell)
            all_chloride.append(raw[types == 2, 5:8])
            if step % 500 == 0:
                frames.append(Atoms(numbers=np.where(types == 1, 11, 17),
                                    positions=raw[:, 2:5], cell=cell, pbc=True,
                                    info={"time_fs": step}))
                unwrapped.append(raw[:, 5:8])
        assert not source.read().strip()

    lines = Path("log.lammps").read_text().splitlines()
    start = next(i for i, row in enumerate(lines) if row.split()[-2:] == ["c_NaMSD[4]", "c_ClMSD[4]"]
                 and row.lstrip().startswith("Step"))
    thermo = np.loadtxt(lines[start+1:start+202])
    np.testing.assert_array_equal(thermo[:, 0], np.arange(0, 20001, 100))
    # Compare the raw unwrapped positions with the exact nearest image
    # reconstruction from the coarser, wrapped tutorial frames.
    steps = np.diff([frame.positions for frame in frames], axis=0)
    np.testing.assert_allclose(steps - cell*np.rint(steps/cell),
                               np.diff(unwrapped, axis=0), atol=1e-11, rtol=0)
    np.savez_compressed("molten-NaCl-reference.npz", types=types, xyz=unwrapped,
                        first=thermo[::5, 8:], thermo=thermo,
                        chloride_20fs=all_chloride)
    write("molten-NaCl.traj", frames)


if __name__ == "__main__":
    convert()
