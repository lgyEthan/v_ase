"""PTM runs with its own NumPy on the bundled Python 3.11 runtime."""

from pathlib import Path
import json
import sys


def match(positions, cell):
    import mdapy
    from mdapy.identify import PolyhedralTemplateMatching
    import numpy as np

    system = mdapy.System(
        positions=np.asarray(positions, float), box=np.asarray(cell, float)
    )
    fit = PolyhedralTemplateMatching(
        rmsd_cutoff=0.0, structures=["fcc", "hcp", "bcc"]
    ).compute(system)
    code = np.asarray(fit.structure, int)
    return code, np.where(code == 0, np.nan, fit.rmsd)


if __name__ == "__main__":
    if not sys.flags.isolated or not sys.flags.no_site:
        raise SystemExit("PTM worker requires an isolated interpreter.")
    sys.path.insert(0, str(Path(sys.prefix).resolve() / "ptm"))
    code, values = match(*json.load(sys.stdin))
    json.dump(
        [code.tolist(), [float(v) if int(c) else None for c, v in zip(code, values)]],
        sys.stdout,
        allow_nan=False,
    )
