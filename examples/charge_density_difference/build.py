"""Build the CO/Cu example from the three original frozen-geometry CHGCAR files."""

import argparse
import hashlib
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment
from ase.geometry import find_mic

from v_ase.charge_density import charge_density_difference, planar_density_profile
from v_ase.project import write_project_archive
from v_ase.session import EditorSession
from v_ase.volumetric import read_volumetric_file


def build(reference: Path, output: Path) -> Path:
    sources = []
    for directory, name in zip(
        ("1_total", "2_A", "3_B"), ("CO on Cu", "Cu slab", "CO molecule"), strict=True
    ):
        path = reference / directory / "CHGCAR"
        field = next(
            field for field in read_volumetric_file(path, precision="float64")
            if field.quantity == "charge_density" and field.component == "total"
        )
        field.name = name
        with path.open("rb") as stream:
            field.metadata["source_sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
        sources.append(field)
    difference = charge_density_difference(sources, name="Δn · CO on Cu")
    atoms = sources[0].atoms
    fragments = sources[1].atoms + sources[2].atoms
    if sorted(atoms.numbers) != sorted(fragments.numbers):
        raise ValueError("The two fragments must contain the same atoms as the total system.")
    displacements = atoms.positions[:, None] - fragments.positions[None, :]
    _, distances = find_mic(displacements.reshape(-1, 3), atoms.cell, atoms.pbc)
    distances = distances.reshape(len(atoms), len(atoms))
    distances[atoms.numbers[:, None] != fragments.numbers[None, :]] = np.inf
    rows, columns = linear_sum_assignment(distances)
    if float(distances[rows, columns].max()) > 1e-5:
        raise ValueError("The fragment geometry is not frozen at the total-system coordinates.")
    fields = [*sources, difference]
    for field in fields:
        print(f"{field.name:14s}  {field.values.shape}  {field.integral:+.9f} e integrated")
    profile = planar_density_profile(difference, 2)
    np.testing.assert_allclose(profile["cumulative_electrons"][-1], difference.integral, atol=1e-10)
    carbon = atoms.positions[atoms.symbols == "C"][0]
    normal = np.linalg.inv(difference.cell)[:, 0]
    normal /= np.linalg.norm(normal)
    offset = float((carbon - difference.origin) @ normal)
    session = EditorSession("co-on-cu", atoms.copy(), atoms.copy(), config={"viz_only": True})
    session.volumetric_datasets = fields
    return write_project_archive(output, session, {"display": {
        "showVolumetric": True,
        "volumetricDatasetId": difference.dataset_id,
        "volumetricSurfaceMode": "signed",
        "volumetricLevel": 0.012,
        "volumetricOpacity": 0.82,
        "volumetricPositiveColor": "#d45b34",
        "volumetricNegativeColor": "#3269be",
        "volumetricPlanes": [{
            "id": "co-section", "name": "Through CO", "datasetId": difference.dataset_id,
            "hkl": [1, 0, 0], "offsetAngstrom": offset, "visible": True,
            "autoRange": False, "vmin": -0.065, "vmax": 0.065, "opacity": 0.45,
            "colormap": "coolwarm", "plot": {"open": True, "mode": "section",
            "style": "contours", "atoms": True, "step": 0.005, "axis": 2,
            "v": [32, 72]},
        }],
    }})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference_directory", type=Path)
    parser.add_argument("project", type=Path)
    arguments = parser.parse_args()
    print(build(arguments.reference_directory, arguments.project))
