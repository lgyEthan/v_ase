# Python API

The primary Python API accepts ASE objects, sequences of frames, and supported
paths. It copies caller-owned data before creating a document.

```{contents} On this page
:local:
:depth: 1
```

## `view()`

```python
from ase.build import molecule
from v_ase import view

# Open an ASE structure for inspection; close the browser to return.
view(molecule("H2O"))
```

Start with a complete example below. The full signature is collected at the
end of this page for argument lookup. Most calls need only the structure and,
for coordinate editing, `viz_only=False`.


The same public objects are lazily available from `v_ase`:

```python
from v_ase import ASEEditor, view, view_edit, view_file
```

### Accepted input

`atoms_or_frames_or_path` can be:

- one `ase.Atoms`;
- a sequence of compatible `Atoms` frames;
- a structure or trajectory path;
- a `.vase` or project-embedded HTML path; or
- a supported volumetric path.

v_ase copies the atom arrays into the session. If an input carries a live ASE
calculator, loading a frame can request its energy and forces. For inspection
without invoking a live calculator, pass a copy with no calculator or a
`SinglePointCalculator` containing the results for that exact geometry.

### Session and mode arguments

| Argument | Meaning |
| --- | --- |
| `viz_only=True` | Start in lightweight View mode without the fallback calculator |
| `viz_only=False` | Start in Edit with topology/history/constraint/relaxation workflows |
| `block=True` | Wait until browser finalization and return according to `return_mode` |
| `block=False` | Return an `ASEEditor` immediately |
| `close_on_disconnect=True` | Final browser-page close can finalize the session |
| `open_browser=False` | Do not invoke the OS browser launcher; use the handle/printed URL |
| `port=None` | Select a free loopback port automatically |

The top-bar View/Edit switch can change capability after launch. Entering Edit
can materialize a lazy trajectory before enabling mutation.

### Display arguments

`show_cell`, `show_axes`, and `show_bonds` select initial visibility. Explicit
project or visual-settings state can override generic defaults when restored.

`theme="auto"` and `"system"` follow the browser/OS preference. `"light"` and
`"dark"` request an explicit initial interface theme unless that browser has a
persisted user choice.

### Constraint and relaxation arguments

`respect_constraints=True` commits positions through ASE constraint logic. It
does not remove constraints when false; it only disables enforcement for the
relevant commits. `allow_relax` controls availability of relaxation workflows.

### Return modes

With `block=True`:

- `return_mode="atoms"` returns a detached `Atoms`;
- `return_mode="positions"` returns the final Cartesian array;
- `return_mode="none"` returns `None`.

An invalid value raises `ValueError` after session finalization.

### Trajectory and volumetric arguments

`initial_frame` selects the first displayed frame. `stream_trajectory=True`
requests per-frame browser transfer rather than a complete inline coordinate
cache. Normal users should pass a file path and let v_ase select its indexed or
streaming source; `trajectory_source` is the advanced hook for an already
constructed source object.

For volumetric paths, `volumetric_precision` is `"fp32"` (default) or
`"fp64"`. `volumetric_datasets` accepts already constructed v_ase datasets for
advanced embedding. `initial_design_settings` and `document_name` provide an
initial visual state and tab label.

(to-new-cell)=

## `to_new_cell()`

`to_new_cell(model, decimals=13)` returns a new ASE `Atoms` with cell vector
**a** along +X and **b** in XY. Atom coordinates follow the aligned cell and wrap
in periodic directions. Pass `decimals=None` to keep full cell precision.

```python
from ase import Atoms
from v_ase import to_new_cell

source = Atoms("Si", positions=[[1.0, 0.2, 0.4]],
               cell=[[0, 4, 0], [-3, 1, 0], [0, 1, 5]], pbc=True)
aligned = to_new_cell(source, decimals=None)
```

A left-handed cell is reflected to place **c** on the +Z side. A zero,
nonperiodic **c** remains zero. The function transforms supported constraints
and Cartesian momenta. It drops stored calculator results when the geometry
changes. Retain `source` for any calculation results tied to its coordinates.

## Blocking edit example

```python
from ase.build import molecule
from v_ase import view

source = molecule("H2O")
edited = view(source, viz_only=False)

assert edited is not source
print(edited.positions)
```

Closing the document finalizes the call. Cancel returns the original document
copy; normal finalization returns the current working structure.

## Non-blocking `ASEEditor`

```python
from ase.build import bulk
from v_ase import view

editor = view(bulk("Cu"), block=False, open_browser=False)
print(editor.url)

current = editor.get_atoms()
positions = editor.get_positions()

editor.export_poscar("POSCAR")
editor.export_pickle("atoms.pkl")
editor.close()
```

Public members:

| Member | Behavior |
| --- | --- |
| `url` | Full workspace/document loopback URL |
| `notebook_url` | Inline view endpoint for rich display |
| `get_atoms()` | Detached current `Atoms`, or `None` after close |
| `get_positions()` | Detached current Cartesian coordinates |
| `set_atoms(atoms)` | Replace working atoms and add history in the live session |
| `export_poscar(path)` | Write the current structure as VASP POSCAR |
| `export_pickle(path)` | Write safe current ASE interchange data |
| `close()` | Release document, workspace, temporary resources, and final server owner |

`set_atoms()` replaces the active materialized trajectory frame. Navigate
away and back to see the replacement, or undo it in the editor. Switch an
indexed trajectory to Edit mode before replacing a frame.

Call `close()` when a non-blocking handle no longer needs its session. It is
idempotent.

## File convenience API

```python
from v_ase import view_file

view_file("trajectory.extxyz")
view_file("project.vase")
```

`view_file()` forwards to `view()` and uses the same canonical input pipeline.

## Compatibility edit alias

```python
from v_ase import view_edit

edited = view_edit(atoms)
```

`view_edit()` is retained for existing code and is equivalent to
`view(atoms, viz_only=False, ...)`. New code should use `view()` so the mode is
explicit alongside the other arguments.

## Notebook display

Inside Jupyter, `notebook=None` follows the process-local `%v_ase` preference
and active-kernel detection. See [Notebooks and remote systems](notebooks-remote.md)
for inline/browser examples and lifecycle details.

## Labels

Use the canonical helper instead of accessing the storage array directly:

```python
from v_ase.io import atom_labels, set_atom_labels

labels = atom_labels(atoms)
set_atom_labels(atoms, ["Cu_surface", "O_adsorbate", ...])
```

The archive-compatible array name is `v_ase_atom_type`, but helper functions
validate length and keep the LABEL/ASE TYPE distinction clear.

## Repulsion calculator exports

```python
from v_ase.calculators import RepulsionCalculator
```

`RepulsionCalculator`, `DefaultRepulsionCalculator`, `Conditioner`, and
`VAseRepulsionCalculator` are compatibility names for the v_ase overlap-
repulsion implementation. It is intended for resolving short contacts and
interactive conditioning, not as a predictive chemical potential.

For the underlying local HTTP routes and calculator configuration details, see
[Public API](api.md).

## Complete view signature

This is an argument reference, not a runnable example: replace
`atoms_or_frames_or_path` with your ASE object or file path. The sections above
explain the effect of each group of arguments.

```python
from v_ase.visualize import view

result = view(
    atoms_or_frames_or_path,
    notebook=None,
    block=True,
    port=None,
    show_cell=True,
    show_axes=True,
    show_bonds=True,
    respect_constraints=True,
    allow_relax=True,
    viz_only=True,
    theme="auto",
    return_mode="atoms",
    trajectory_source=None,
    initial_frame=0,
    initial_design_settings=None,
    document_name=None,
    close_on_disconnect=True,
    open_browser=True,
    stream_trajectory=False,
    volumetric_datasets=None,
    volumetric_precision="fp32",
    lammps_units=None,
)
```

## Analyze indexed trajectories

The [LAMMPS example](lammps.md) has 128 atoms. Its numeric types 2 and 3 both represent oxygen. Keep them separate for the first comparison. The iterator loads scientific frames on demand.

```python
from pathlib import Path
from v_ase.trajectory_analysis import LammpsFrames
from v_ase.analysis import trajectory_rdf, rdf_csv

frames = LammpsFrames("sample.lammpstrj", units="metal", data="system.data",
                      mapping={"2": {"label": "O_light"}, "3": {"label": "O_heavy"}})
a = frames[0]
print(a.arrays["lammps_type"][:5], a.arrays["masses"][:5])
result = trajectory_rdf(frames, range(len(frames)), cutoff=5.79, bins=58,
                        pair_mode="all", group_by="type", convention="lammps",
                        coordination=True)
Path("types.csv").write_bytes(rdf_csv(result))
```

`range` and frame indices here start at zero. `edit=True` uses the in-memory reader. Review the preview before passing `confirm=True` for warnings. A type assignment sets a chemical identity independently of its display label. The data file supplies missing properties while each dump frame supplies its own geometry.

```python
from ase.io.trajectory import Trajectory
from v_ase.msd import compute_msd, fit_msd
from v_ase.crystallinity import describe_frame

with Trajectory("molten-NaCl.traj") as salt:
    series = compute_msd(salt, label="Cl", origins="all", mic=True)
    fit = fit_msd(series, axes="xyz", fit_start=3, fit_end=21)
    print(fit["fit"]["d_cm2_s"])
with Trajectory("Cu_EMT_interface.traj") as cu:
    print(describe_frame(cu[0], 0, {})["mean"])
```

See [fit diagnostics](diffusion.md) before quoting the slope, [local order](crystallinity.md) for neighborhood choices, and [offline commands](cli-reference.md#offline-trajectory-calculations) for JSON and CSV output.
