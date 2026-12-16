"""Scientific parity checks run by each bundled interpreter, including after installation."""
from pathlib import Path
import tempfile


def main():
    import numpy as np
    from ase.build import bulk
    from ase.io import read
    import v_ase
    from v_ase.crystallinity import describe_frame, local_crystallinity
    from v_ase.io import read_custom_lammps_dump
    from v_ase.lammps_metadata import configure, atom_labels
    from v_ase.msd import compute_msd, fit_msd
    from v_ase.server import _tutorial_locpot
    from v_ase.session import EditorSession
    from v_ase.volumetric import read_volumetric_file

    data = Path(v_ase.__file__).parent / "data/tutorial"
    frames = read_custom_lammps_dump(data / "sample.lammpstrj")
    session = EditorSession("smoke", frames[0].copy(), frames[0].copy(), trajectory_frames=frames)
    configure(session, dict(data=(data / "system.data").read_text(), name="system.data",
                            units="metal", mapping={"2": {"label": "O_light"},
                                                    "3": {"label": "O_heavy"}}), commit=True)
    assert session.frame_count == 11
    session.set_frame(10)
    atoms = session.working_atoms
    assert set(atoms.arrays["lammps_element_source"]) == {"mass_comment"}
    assert list(atom_labels(atoms)).count("O_light") == 48
    assert list(atom_labels(atoms)).count("O_heavy") == 16
    np.testing.assert_allclose(atoms.get_masses()[-16:], 500)
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "LOCPOT"
        path.write_bytes(_tutorial_locpot())
        grid, = read_volumetric_file(path, precision="float64")
        assert grid.values.shape == (40, 40, 504)
        np.testing.assert_allclose(grid.values[:, :, 0].mean(), 4.5268756790, rtol=0, atol=1e-9)

    salt = read(data / "molten-NaCl.traj", index=":")
    series = fit_msd(compute_msd(salt, label="Cl", origins="all", mic=True))
    assert series["atom_count"] == 256 and len(series["msd"]) == 41
    assert np.all(np.diff(series["msd"]) > 0)
    np.testing.assert_allclose(series["msd"][-1], 97.05171562, rtol=0, atol=1e-6)
    copper = read(data / "Cu_EMT_interface.traj", index=":")
    assert len(copper) == 41
    means = [describe_frame(copper[i], i, {}, detail=False)["mean"] for i in (0, 10, 32, 40)]
    np.testing.assert_allclose(means, [0.427961187, 0.276198708, 0.226454543, 0.227240290], atol=1e-7)

    ideal = bulk("Cu", "fcc", a=3.61, cubic=True) * (3, 3, 3)
    for neighbors in ("nearest", "area", "voronoi"):
        result = local_crystallinity(ideal, method="averaged", k=12, neighbors=neighbors)
        np.testing.assert_allclose(result["values"], np.sqrt(169 / 512), atol=3e-6)
    result = local_crystallinity(ideal, method="ptm")
    assert np.all(result["templates"] == 1) and np.max(result["values"]) < 1e-5
    print("Verified LAMMPS, Cu LOCPOT, Cl MSD, Cu order, Voronoi and PTM")


if __name__ == "__main__":
    main()
