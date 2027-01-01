"""Offline trajectory analysis. Run python -m v_ase.trajectory_analysis --help."""

import argparse
import json
from pathlib import Path

from .analysis import rdf_csv, trajectory_rdf
from .crystallinity import describe_frame
from .io import read_fast_lammps_dump, read_custom_lammps_dump
from .lammps_metadata import configure
from .msd import compute_msd, fit_msd
from .session import EditorSession


class LammpsFrames:
    """Random access in View mode. Pass edit=True for dynamic ID or type sets."""

    def __init__(
        self,
        path,
        *,
        units=None,
        data=None,
        mapping=None,
        edit=False,
        atom_style=None,
        properties=("types", "masses"),
        confirm=False,
    ):
        if edit or str(path).lower().endswith(".gz"):
            frames = read_custom_lammps_dump(path, units=units)
            source, initial = None, frames[0]
        else:
            result = read_fast_lammps_dump(path, units=units)
            source, initial, frames = result.trajectory, result.atoms, []
        self.session = EditorSession(
            "analysis",
            initial.copy(),
            initial.copy(),
            trajectory_frames=frames,
            trajectory_source=source,
            config={"viz_only": not edit},
        )
        self.report = None
        if data or mapping:
            request = dict(
                mapping=mapping or {},
                properties=list(properties),
                atom_style=atom_style,
                confirm=confirm,
            )
            if data:
                request.update(
                    data=Path(data).read_text(encoding="utf-8"), name=Path(data).name
                )
            report = configure(self.session, request)
            if report["warnings"] and not confirm:
                raise ValueError(" ".join(report["warnings"]))
            self.report = configure(self.session, request, commit=True)

    def __len__(self):
        return self.session.frame_count

    def __getitem__(self, index):
        if index < 0:
            index += len(self)
        if not 0 <= index < len(self):
            raise IndexError(index)
        source = self.session.trajectory_source
        if source is not None:
            return source.read_atoms(index)
        return self.session.trajectory_frames[index].copy()


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("kind", choices=("rdf", "msd", "order"))
    p.add_argument("path", type=Path, help="LAMMPS text dump or ASE .traj")
    p.add_argument(
        "-o", "--output", type=Path, required=True, help="New CSV (RDF) or JSON file"
    )
    p.add_argument(
        "--units", choices="real metal si cgs electron micro nano lj".split()
    )
    p.add_argument("--data", type=Path)
    p.add_argument("--mapping", type=Path, help="JSON object keyed by LAMMPS type")
    p.add_argument(
        "--edit", action="store_true", help="Read changing ID/type sets into memory"
    )
    p.add_argument(
        "--atom-style", choices="atomic charge molecular bond angle full".split()
    )
    p.add_argument("--start", type=int, default=1)
    p.add_argument("--end", type=int)
    p.add_argument(
        "--stride",
        type=int,
        default=1,
        help="RDF/order sampling. Start and end are one-based, inclusive.",
    )
    p.add_argument("--group-by", choices=("type", "label", "element"), default="label")
    p.add_argument("--cutoff", type=float)
    p.add_argument("--bins", type=int, default=100)
    p.add_argument("--norm", choices=("lammps", "density"), default="density")
    p.add_argument("--cn", action="store_true")
    p.add_argument("--label")
    p.add_argument("--axes", default="xyz")
    p.add_argument("--origins", choices=("first", "all"), default="all")
    p.add_argument("--dt-fs", type=float)
    p.add_argument("--fit", type=int, nargs=2)
    p.add_argument("--unwrapped", action="store_true")
    p.add_argument("--k", type=int, default=12)
    args = p.parse_args(argv)
    if args.path.suffix.lower() == ".traj":
        if any([args.units, args.data, args.mapping, args.edit, args.atom_style]):
            p.error("LAMMPS reader options require a dump.")
        from ase.io.trajectory import Trajectory

        frames = Trajectory(str(args.path))
    else:
        frames = LammpsFrames(
            args.path,
            units=args.units,
            data=args.data,
            edit=args.edit,
            atom_style=args.atom_style,
            mapping=json.loads(args.mapping.read_text()) if args.mapping else None,
        )
    end = len(frames) if args.end is None else args.end
    if args.stride < 1 or not 1 <= args.start <= end <= len(frames):
        p.error("Invalid one-based frame range.")
    indices = range(args.start - 1, end, args.stride)
    if args.kind == "rdf":
        result = trajectory_rdf(
            frames,
            indices,
            group_by=args.group_by,
            convention=args.norm,
            pair_mode="all",
            cutoff=args.cutoff,
            bins=args.bins,
            coordination=args.cn,
            reduced=frames[0].info.get("lammps_units") == "lj",
        )
        import sys

        for message in result.warnings:
            print(message, file=sys.stderr)
        content = rdf_csv(result)
    else:
        if args.kind == "msd":
            if len(indices) != len(frames) or args.stride != 1:
                p.error(
                    "MSD uses consecutive samples. Select the fit interval with --fit."
                )
            series = compute_msd(
                frames,
                label=args.label,
                origins=args.origins,
                frame_interval_fs=args.dt_fs,
                mic=not args.unwrapped,
            )
            start, stop = args.fit or (None, None)
            result = fit_msd(
                series,
                axes=args.axes,
                fit_start=start,
                fit_end=stop,
            )
        else:
            result = [
                describe_frame(
                    frames[i],
                    i,
                    {"degree": 6, "k": args.k, "method": "averaged"},
                    detail=False,
                )
                for i in indices
            ]
        content = json.dumps(result, allow_nan=False, indent=2).encode()
    with args.output.open("xb") as f:
        f.write(content)


if __name__ == "__main__":
    main()
