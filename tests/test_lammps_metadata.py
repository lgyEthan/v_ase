"""Scientific checks against source tokens, analytic pairs and LAMMPS rerun."""

from pathlib import Path
import numpy as np
import pytest

from v_ase.analysis import calculate_rdf, trajectory_rdf, rdf_csv
from v_ase.io import read_custom_lammps_dump, read_fast_lammps_dump
from v_ase.lammps_metadata import configure, parse_input, parse_data, atom_labels
from v_ase.project import read_project_archive, write_project_archive
from v_ase.session import EditorSession
from v_ase.msd import compute_msd

D = Path(__file__).resolve().parents[1] / "v_ase/data/tutorial"
SAMPLE = D / "sample.lammpstrj"
DATA = (D / "system.data").read_text()
KW = dict(
    data=DATA,
    name="data.system",
    units="metal",
    mapping={"2": {"label": "O_light"}, "3": {"label": "O_heavy"}},
)


def dump(lines, columns="id type x y z", step=0, box="0 10\n0 10\n0 10"):
    return (
        f"ITEM: TIMESTEP\n{step}\nITEM: NUMBER OF ATOMS\n{len(lines)}\nITEM: BOX BOUNDS pp pp pp\n{box}\nITEM: ATOMS {columns}\n"
        + "\n".join(lines)
        + "\n"
    )


def session(path, fast):
    frames = []
    source = None
    if fast:
        result = read_fast_lammps_dump(path)
        a, source = result.atoms, result.trajectory
    else:
        frames = read_custom_lammps_dump(path)
        a = frames[0]
    return EditorSession(
        "meta",
        a.copy(),
        a.copy(),
        trajectory_source=source,
        trajectory_frames=frames,
        config={"viz_only": fast},
    )


@pytest.mark.parametrize("fast", [False, True])
def test_transaction(tmp_path, fast):
    s = session(SAMPLE, fast)
    s.set_frame(5)
    a = s.working_atoms
    assert a.get_chemical_formula() == "X128"
    assert set(atom_labels(a)) == {"1", "2", "3"}
    assert a.info["lammps_units"] == "unknown"
    with pytest.raises(ValueError):
        calculate_rdf(a)
    preview = configure(s, KW)
    assert preview["matched"] and preview["table"][2]["custom"]
    assert not a.has("masses")
    configure(s, KW, commit=True)
    assert s.current_frame == 5 and s.frame_count == 11
    if fast:
        assert s.trajectory_source is not None and not s.trajectory_frames
    for i in [0, 2, 10]:
        s.set_frame(i)
        b = s.working_atoms
        np.testing.assert_allclose(b.cell.lengths(), 12 + 0.09 * i, atol=1e-6)
        assert b.info["lammps_settings"]["filename"] == "data.system"
        assert b.get_chemical_formula() == "O64Si64"
        assert np.all(b.get_masses()[-16:] == 500)
        assert set(b.arrays["lammps_element_source"]) == {"mass_comment"}
        assert b.arrays["lammps_type"][-1] == 3
        assert atom_labels(b)[-1] == "O_heavy"
    s.undo()
    assert s.current_frame == 5 and not s.working_atoms.has("masses")
    s.redo()
    assert s.current_frame == 10
    out = tmp_path / "roundtrip.vase"
    write_project_archive(out, s, {})
    restored = read_project_archive(out).frames
    assert len(restored) == 11
    for f in restored:
        assert f.info["lammps_settings"]["attachment"]["masses"]["3"] == 500
        assert f.arrays["lammps_id"][-1] == 128
        assert f.arrays["lammps_type"][-1] == 3 and atom_labels(f)[-1] == "O_heavy"
        assert f.arrays["lammps_element_source"][-1] == "mass_comment"
        assert f.get_masses()[-1] == 500
    configure(s, dict(mapping={"3": dict(element="C", label="tag")}), commit=True)
    assert s.working_atoms[-1].mass == 500 and s.working_atoms[-1].symbol == "C"
    configure(s, dict(mapping={"3": dict(reset=True)}), commit=True)
    from ase.data import atomic_masses

    assert s.working_atoms[-1].mass == atomic_masses[6]
    configure(s, dict(mapping={"3": dict(element="N")}), commit=True)
    assert s.working_atoms[-1].mass == atomic_masses[6]
    s.undo()
    s.undo()
    s.undo()
    configure(s, dict(detach=True), commit=True)
    assert not s.working_atoms.has("masses")
    assert s.working_atoms.get_chemical_formula() == "X128"


def test_reference_lammps():
    frames = read_custom_lammps_dump(SAMPLE, units="metal")
    path = D.parents[2] / "docs/assets/examples/lammpstrj/rdf.dat"
    ref = np.loadtxt(
        [
            l
            for l in path.read_text().splitlines()
            if not l.startswith("#") and len(l.split()) == 16
        ]
    ).reshape(-1, 58, 16)
    options = dict(
        group_by="type",
        convention="lammps",
        coordination=True,
        pair_mode="all",
        bins=58,
        cutoff=5.79,
    )

    def curves(r):
        return np.column_stack(
            [
                v
                for k in ["1|1", "1|2", "1|3", "2|2", "2|3", "3|3", "total"]
                for v in (r.total if k == "total" else r.partial[k], r.coordination[k])
            ]
        )

    assert len(frames) == len(ref) == 11
    for a, gold in zip(frames, ref):
        np.testing.assert_allclose(
            curves(calculate_rdf(a, **options)), gold[:, 2:], atol=1e-12, rtol=0
        )
    avg = trajectory_rdf(frames, [1, 3, 5, 7, 9], **options)
    np.testing.assert_allclose(
        curves(avg), ref[1::2].mean(axis=0)[:, 2:], atol=1e-12, rtol=0
    )
    assert b"CN 1|2" in rdf_csv(avg)


def test_three_groupings():
    s = session(SAMPLE, False)
    configure(s, KW, commit=True)

    def rdf(group):
        return calculate_rdf(
            s.working_atoms, group_by=group, cutoff=5.79, bins=58, pair_mode="all"
        )

    r = rdf("type")
    e = rdf("element")
    l = rdf("label")
    assert len(e.partial) == 3 and len(l.partial) == len(r.partial) == 6
    np.testing.assert_array_equal(l.partial["O_heavy|O_light"], r.partial["2|3"])
    np.testing.assert_allclose(
        e.partial["O|Si"], 0.75 * r.partial["1|2"] + 0.25 * r.partial["1|3"]
    )
    np.testing.assert_allclose(e.total, l.total)
    configure(s, dict(mapping={"3": dict(label="O_label", mass=321)}), commit=True)
    np.testing.assert_array_equal(rdf("type").partial["2|3"], r.partial["2|3"])


BIG = 9007199254740993
PAIR = f"""Illustrative atom IDs

2 atoms
2 atom types

Masses

1 350 # OW
2 500 # O

Atoms # full

{BIG} 9 2 -0.5 90 90 90
7 5 1 0.5 70 70 70

Bonds

1 1 7 {BIG}
"""


@pytest.mark.parametrize("fast", [True, False])
def test_match(tmp_path, fast):
    path = tmp_path / "pair.dump"
    path.write_text(
        dump([f"{BIG} 2 1 2 3", "7 1 3 4 5"])
        + dump(["7 1 4 5 6", f"{BIG} 2 2 3 4"], step=5)
    )
    s = session(path, fast)
    options = dict(
        data=PAIR,
        units="real",
        properties=["types", "masses", "bonds", "molecules", "charges"],
    )
    with pytest.raises(ValueError):
        configure(
            s, {**options, "data": PAIR.replace(str(BIG), str(BIG - 1))}, commit=True
        )
    assert not s.working_atoms.has("masses")
    configure(s, options, commit=True)
    s.set_frame(1)
    a = s.working_atoms
    assert a.arrays["lammps_id"].tolist() == [7, BIG]
    assert a.arrays["mol"].tolist() == [5, 9]
    assert a.info["lammps_static_bonds"] == [["1", "7", str(BIG)]]
    assert a.get_chemical_symbols() == ["X", "O"]
    np.testing.assert_allclose(a.get_initial_charges(), [0.5, -0.5])
    np.testing.assert_allclose(a.get_masses(), [350, 500])
    np.testing.assert_allclose(a.positions, [[4, 5, 6], [2, 3, 4]])
    assert calculate_rdf(a, cutoff=4, bins=8).total[6] == pytest.approx(
        1000 / 2 / (4 * np.pi / 3 * (3.5**3 - 3**3))
    )


def test_dynamic_and_missing_ids(tmp_path):
    path = tmp_path / "change.dump"
    path.write_text(dump(["1 0 1 2", "2 1 2 3"], "type x y z"))
    s = session(path, False)
    options = dict(data=PAIR, units="real", confirm=True)
    assert not configure(s, options)["matched"]
    with pytest.raises(ValueError):
        configure(s, dict(options, properties=["charges"]), commit=True)
    configure(s, options, commit=True)
    assert s.working_atoms.get_chemical_symbols() == ["X", "O"]
    assert "initial_charges" not in s.working_atoms.arrays
    col = "id type x y z q mass"
    path.write_text(
        dump(["7 1 1 2 3 0.1 21", f"{BIG} 2 3 4 5 0.2 22"], col)
        + dump(["7 2 1 2 3 0.3 23"], col, step=2)
    )
    s = session(path, False)
    assert configure(s, options)["dynamic"]
    configure(s, options, commit=True)
    s.set_frame(1)
    a = s.working_atoms
    assert len(a) == 1 and a.arrays["lammps_type"][0] == 2
    assert a[0].charge == pytest.approx(0.3) and a[0].mass == 23


@pytest.mark.parametrize("fast", [False, True])
def test_physics(tmp_path, fast):
    path = tmp_path / "nph"
    col = "id type element xu yu zu mass vx vy vz q fx fy fz pe c_raw"
    raw = dump(
        [
            "7 29 Si 14 2 3 500 4 0 0 0.5 1 2 3 1 42",
            "9 8 C 6 7 8 12 0 0 0 1 0 0 0 2 21",
        ],
        col,
        box="1 11\n0 10\n0 10",
    )
    path.write_text("ITEM: TIME\n2\n" + raw)
    s = session(path, fast)
    a = s.working_atoms
    assert a.get_chemical_symbols() == ["Si", "C"]
    for unit, ratio in [
        ("si", 1e10),
        ("cgs", 1e8),
        ("micro", 1e4),
        ("nano", 10),
        ("electron", 0.52917721),
        ("real", 1),
        ("metal", 1),
        ("lj", 1),
        ("si", 1e10),
        ("unknown", 1),
    ]:
        configure(s, dict(units=unit), commit=True)
        a = s.working_atoms
        np.testing.assert_allclose(
            a.positions[0], [14 * ratio, 2 * ratio, 3 * ratio], rtol=2e-7
        )
        np.testing.assert_allclose(a.cell.lengths(), 10 * ratio, rtol=2e-7)
        np.testing.assert_allclose(np.ravel(a.get_celldisp()), [ratio, 0, 0], rtol=2e-7)
        assert a.arrays["c_raw"][0] == 42
        if unit in ("metal", "real", "si"):
            energy = {"real": 0.043364104, "metal": 1, "si": 1 / 1.602176634e-19}[unit]
            assert a.arrays["pe"][0] == pytest.approx(energy, rel=1e-6)
            assert a.arrays["forces"][0, 0] == pytest.approx(energy / ratio, rel=1e-6)
            assert a.arrays["vx"][0] == pytest.approx(
                {"metal": 0.004, "real": 4, "si": 4e-5}[unit], rel=1e-6
            )
            assert a.info["time_fs"] == pytest.approx(
                {"metal": 2000, "real": 2, "si": 2e15}[unit], rel=1e-6
            )
            assert a[0].charge == pytest.approx(
                0.5 / (1.602176634e-19 if unit == "si" else 1), rel=1e-6
            )
        if unit == "lj":
            assert b"r_over_sigma" in rdf_csv(
                calculate_rdf(a, cutoff=4, bins=8, reduced=True)
            )
            with pytest.raises(ValueError):
                compute_msd([a, a])
    assert a.positions[0, 0] == 14
    assert not a.has("momenta")


def test_script_and_labels():
    for instruction in (
        "shell touch test",
        "include input",
        "variable t equal 3",
        "pair_style hybrid eam tersoff",
        "units $u",
    ):
        with pytest.raises(ValueError):
            parse_input(instruction)
    assert (
        parse_input(
            "units metal\natom_style atomic\nread_data system.data\npair_style sw\npair_coeff * * Si.sw Si O O"
        )["pair_coeff"]["3"]
        == "O"
    )
    assert parse_data(PAIR)["comments"] == {"2": "O"}
    with pytest.raises(ValueError):
        parse_data(PAIR.replace(str(BIG), "7"))


def test_indexed_501_frames(tmp_path, monkeypatch):
    path = tmp_path / "large.dump"
    path.write_text(
        "".join(
            dump([f"7 1 {i/100} 1 2", f"{BIG} 2 3 4 5"], step=i) for i in range(501)
        )
    )
    s = session(path, True)
    s.set_frame(468)
    source = s.trajectory_source
    original = s.working_atoms.positions.copy()
    original_read = type(source).read_atoms
    import weakref

    live = weakref.WeakValueDictionary()

    def bounded(self, index):
        result = original_read(self, index)
        live[id(result)] = result
        assert len(live) < 8
        return result

    monkeypatch.setattr(type(source), "read_atoms", bounded)
    configure(s, dict(units="metal", data=PAIR), commit=True)
    assert s.current_frame == 468 and s.frame_count == 501
    assert not s.trajectory_frames
    np.testing.assert_allclose(original, s.working_atoms.positions)
    assert s.working_atoms[-1].mass == 500
    s.undo()
    assert s.current_frame == 468 and s.working_atoms.info["lammps_units"] == "unknown"
    s.redo()
    assert s.current_frame == 468 and s.working_atoms[-1].mass == 500


def test_conflict_precedence(tmp_path):
    path = tmp_path / "conflict"
    path.write_text(dump([f"{BIG} 2 N 1 2 3", "7 1 C 3 4 5"], "id type element x y z"))
    s = session(path, False)
    opts = dict(data=PAIR, units="metal")
    assert configure(s, opts)["warnings"]
    with pytest.raises(ValueError):
        configure(s, opts, commit=True)
    assert s.working_atoms.info["lammps_units"] == "unknown"
    configure(s, dict(opts, confirm=True), commit=True)
    assert s.working_atoms[-1].symbol == "N"
    configure(s, dict(mapping={"2": {"element": "O"}}, confirm=True), commit=True)
    assert s.working_atoms[-1].symbol == "O" and s.working_atoms[-1].mass == 500


@pytest.mark.parametrize("fast", [False, True])
def test_electron_velocity_matches_free_particle_dump(tmp_path, fast):
    """LAMMPS 22 Jul 2025 Update 4, fix nve, 10 steps of 0.1 fs, no forces."""
    path = tmp_path / "electron.dump"
    path.write_text("ITEM: UNITS\nelectron\n" + "".join(
        f"ITEM: TIME\n{t}\n" + dump(
            [f"1 1 {2+t} 3 4 1 0 0 1"], "id type x y z vx vy vz mass", step=t*10
        ) for t in (0, 1)
    ))
    s = session(path, fast)
    a = s.working_atoms.copy()
    s.set_frame(1)
    b = s.working_atoms
    assert b.info["time_fs"] - a.info["time_fs"] == pytest.approx(1)
    assert b.positions[0, 0] - a.positions[0, 0] == pytest.approx(0.52917721)
    assert a.arrays["vx"][0] == pytest.approx(b.positions[0, 0] - a.positions[0, 0])
    for unit in ("metal", "electron"):
        configure(s, dict(units=unit, confirm=True), commit=True)
    assert s.working_atoms.arrays["vx"][0] == pytest.approx(0.52917721)


@pytest.mark.parametrize("fast", [False, True])
def test_all_unit_factors_against_si_definitions(tmp_path, fast):
    from scipy.constants import Avogadro, atomic_mass, elementary_charge, physical_constants

    bohr = physical_constants["Bohr radius"][0]
    hartree = physical_constants["Hartree energy"][0]
    # SI length, time, mass, energy, charge per native unit.
    factors = {
        "real": (1e-10, 1e-15, atomic_mass, 4184 / Avogadro, elementary_charge),
        "metal": (1e-10, 1e-12, atomic_mass, elementary_charge, elementary_charge),
        "electron": (bohr, 1e-15, atomic_mass, hartree, elementary_charge),
        "si": (1, 1, 1, 1, 1),
        "cgs": (1e-2, 1, 1e-3, 1e-7, 1 / 2997924580),
        "micro": (1e-6, 1e-6, 1e-15, 1e-15, 1e-12),
        "nano": (1e-9, 1e-9, 1e-21, 1e-21, elementary_charge),
    }
    path = tmp_path / "all-units.dump"
    path.write_text("ITEM: TIME\n1\n" + dump(
        ["9 2 O 1 2 3 1 1 2 3 1 1 2 3 1 1.25"],
        "id type element x y z mass vx vy vz q fx fy fz pe c_unassigned",
    ))
    s = session(path, fast)
    for style, (l, t, m, e, q) in factors.items():
        configure(s, dict(units=style), commit=True)
        a = s.working_atoms
        assert a.arrays["c_unassigned"][0] == 1.25
        np.testing.assert_allclose(
            [a.positions[0, 0], a.info["time_fs"], a.get_masses()[0], a.arrays["pe"][0],
             a.arrays["vx"][0], a.arrays["forces"][0, 0], a.arrays["initial_charges"][0]],
            [l*1e10, t*1e15, m/atomic_mass, e/elementary_charge, l/t*1e-5,
             e/l*1e-10/elementary_charge, q/elementary_charge],
            rtol=1e-6, atol=0, err_msg=style,
        )
