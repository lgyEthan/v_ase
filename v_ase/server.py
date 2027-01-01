import os
import threading
import asyncio
import hashlib
import uuid
from contextlib import asynccontextmanager, suppress
import pickle
import io
import html
import json
import logging
import re
import tempfile
from collections import Counter
from copy import deepcopy
from dataclasses import replace as replace_dataclass
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path
from typing import Dict, Any, List, Literal
from ase.io.formats import UnknownFileTypeError
from .constraint_projection import set_projected_positions
from .session import (
    append_session_frames,
    copy_atoms_with_calc,
    EditorSession,
    create_workspace,
    create_workspace_session,
    finalize_workspace,
    get_session,
    get_workspace,
    remove_workspace_session,
    move_workspace_session,
    replace_session_frames,
    sessions,
    workspaces,
)
from .serialization import LABEL_APPEARANCE_ARRAY, atoms_to_json, molecule_id_payload
from .project_files import (
    bind_project_source,
    current_project_binding,
    replace_bound_project,
)
from .websocket_manager import ws_manager
from .io import (
    FastLammpsDumpTrajectory,
    IndexedAseTrajectory,
    same_label_storage,
    atom_labels,
    base_symbol_for_atom_type,
    infer_input_format,
    lammps_units_from_format,
    normalize_atom_type_label,
    set_atom_labels,
)
from .repulsion import (
    copy_calculator,
    ensure_default_calculator,
    is_vase_repulsion_calculator,
    repulsion_metadata,
)
from .add_atoms import (
    apply_atom_addition_positions,
    atom_addition_domain_preview,
    atom_addition_summary,
    cancel_atom_addition,
    default_pair_cutoffs,
    finish_atom_addition,
    molecule_catalog,
    molecule_entry_elements,
    normalize_molecule_entries,
    start_atom_addition,
    start_atom_addition_relaxation,
    stop_atom_addition_relaxation,
    update_atom_addition_region,
)
from .commensurate import (
    COMMENSURATE_REFERENCES,
    MAX_LATTICE_MATCH_AREA_RATIO,
    commensurate_csv,
    commensurate_supercell_geometry,
    find_commensurate_angles,
    find_lattice_matches,
    host_guest_supercell_geometry,
    row_rotation_matrix,
)
from .analysis import calculate_rdf, rdf_csv
from .atom_scalars import (
    atom_force_unit,
    atom_force_vectors,
    atom_property_snapshot,
    atom_scalar_catalog,
    atom_scalar_values,
)
from .builders import (
    BulkBuildError,
    build_bulk_atoms,
    bulk_builder_catalog,
    bulk_preview_payload,
)
from .colormaps import colormap_catalog, colormap_lut
from .registry import calculate_registry_map, registry_map_csv
from .registry_relax import (
    cancel_registry_relaxation_mode,
    finish_registry_relaxation_mode,
    registry_relaxation_summary,
    run_registry_relaxation,
    set_registry_translation,
    start_registry_relaxation_mode,
    stop_registry_relaxation,
)
from .ai import AI_PROTOCOL, COLLABORATION_PROTOCOL, ai_skill_path
from .ai_display_schema import RDF_GRAPH_STYLE
from .ai_schema import (
    AI_CONTROL_SCHEMA, AI_OPERATION_PARAMETERS, AI_EXPORT_PARAMETERS,
    AI_DESCRIBE_PROFILES, AI_RENDER_PARAMETERS, ai_schema_payload,
    _AI_COMMAND_METHODS, _AI_COMMAND_DEFAULT_TIMEOUT_SECONDS,
)
from . import structure_overlays as overlays
from .project import (
    read_project_document,
    PROJECT_MIME,
    SETTINGS_SCHEMA,
    normalize_visual_settings,
    read_project_archive,
    read_project_html,
    replace_session_from_project,
    write_project_archive,
)
from .preferences import (
    PREFERENCES_SCHEMA,
    clear_visual_defaults,
    graph_background,
    graph_presets,
    load_visual_defaults,
    save_visual_defaults,
    tutorial_progress,
)
from .trajectory_tools import (
    displacement_correspondence, displacement_length_unit, match_trajectory_indices,
    normalize_energy_style, trajectory_energy_series,
    trajectory_overlay_availability,
)
from ._version import __version__
from .results import discard_stored_results
from .field_units import field_units_catalog, identify_field_units
from .charge_density import (
    charge_density_difference, fit_section, planar_average, planar_density_profile, vacuum_intervals,
)
from .field_units import prepare_import, volumetric_name
from .volumetric import (
    GRID_GEOMETRY_ATOL,
    GRID_GEOMETRY_RTOL,
    combine_volumetric_datasets,
    dataset_by_id,
    generate_isosurface,
    generate_volumetric_plane,
    normalize_volumetric_precision,
    read_volumetric_file,
    resolve_volumetric_format,
    volumetric_frame_assignments,
    volumetric_structure_frames,
)
import numpy as np
from ase import Atom, Atoms
from ase.build import make_supercell
from ase.build.supercells import lattice_points_in_supercell
from ase.calculators.singlepoint import SinglePointCalculator
from ase.geometry import wrap_positions

from ase.constraints import FixAtoms, FixCartesian, FixedLine, FixedPlane, FixScaled, Hookean
from ase.data import atomic_numbers
from .neighbors import find_mic
from ase.io.formats import string2index

try:
    from fastapi import FastAPI, WebSocket, WebSocketDisconnect, BackgroundTasks, HTTPException, Request
    from fastapi.staticfiles import StaticFiles
    from fastapi.responses import HTMLResponse, FileResponse, JSONResponse, Response
    from starlette.background import BackgroundTask
    FASTAPI_AVAILABLE = True
except ModuleNotFoundError:
    FastAPI = None
    WebSocket = Any
    WebSocketDisconnect = Exception
    BackgroundTasks = Any
    BackgroundTask = None
    Request = Any
    StaticFiles = None
    HTMLResponse = None
    FileResponse = None
    JSONResponse = None
    Response = None
    HTTPException = RuntimeError
    FASTAPI_AVAILABLE = False


class _MissingFastAPIApp:
    def mount(self, *args, **kwargs):
        return None

    def on_event(self, *args, **kwargs):
        def decorator(func):
            return func
        return decorator

    def get(self, *args, **kwargs):
        def decorator(func):
            return func
        return decorator

    def post(self, *args, **kwargs):
        def decorator(func):
            return func
        return decorator

    def delete(self, *args, **kwargs):
        def decorator(func):
            return func
        return decorator

    def websocket(self, *args, **kwargs):
        def decorator(func):
            return func
        return decorator


@asynccontextmanager
async def app_lifespan(_app):
    broadcaster = asyncio.create_task(ws_manager.broadcaster_task())
    try:
        yield
    finally:
        for waiter in list(_ai_command_waiters.values()):
            if not waiter.done():
                waiter.cancel()
        _ai_command_waiters.clear()
        broadcaster.cancel()
        with suppress(asyncio.CancelledError):
            await broadcaster


app = FastAPI(lifespan=app_lifespan) if FASTAPI_AVAILABLE else _MissingFastAPIApp()

if FASTAPI_AVAILABLE:
    from .local_access import LocalAccess
    app.add_middleware(LocalAccess, sessions=sessions, workspaces=workspaces)

_SESSION_AUTOCLOSE_GRACE_SECONDS = 1.2
_session_autoclose_timers: Dict[str, threading.Timer] = {}
_session_autoclose_lock = threading.Lock()
_workspace_autoclose_timers: Dict[str, threading.Timer] = {}
_workspace_autoclose_lock = threading.Lock()
_workspace_closing_clients: Dict[str, set[str]] = {}
_AI_COMMAND_MAX_TIMEOUT_SECONDS = 1800.0
# The adapter waits five seconds longer than the time limit of its command.
_AI_COMMAND_CANCEL_SECONDS = 2.5
_AI_READING_METHODS = {"schema", "query", "describe", "capabilities", "ready", "documents"}
_AI_COMMAND_CONNECT_TIMEOUT_SECONDS = 15.0
_ai_command_waiters: Dict[str, asyncio.Future] = {}
LOGGER = logging.getLogger(__name__)


def _remove_temporary_file(path: str) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass


def _root_exception_message(exc: BaseException) -> str:
    """Return the final useful exception line without exposing a traceback."""

    root = exc
    visited: set[int] = set()
    while id(root) not in visited:
        visited.add(id(root))
        nested = root.__cause__ or root.__context__
        if nested is None:
            break
        root = nested
    lines = [line.strip() for line in str(root).splitlines() if line.strip()]
    return lines[-1] if lines else root.__class__.__name__


def _exception_chain_contains(exc: BaseException, kind: type[BaseException]) -> bool:
    current: BaseException | None = exc
    visited: set[int] = set()
    while current is not None and id(current) not in visited:
        if isinstance(current, kind):
            return True
        visited.add(id(current))
        current = current.__cause__ or current.__context__
    return False


def _file_read_error_detail(action: str, display_name: str, exc: BaseException) -> str:
    message = _root_exception_message(exc)
    if _exception_chain_contains(exc, UnknownFileTypeError):
        message = (
            "Could not determine the file format. Choose a Reader explicitly "
            "or use a recognized filename extension."
        )
    elif _exception_chain_contains(exc, FileNotFoundError):
        message = "The selected file no longer exists or is not accessible at that path."
    elif _exception_chain_contains(exc, PermissionError):
        message = "Permission was denied while reading the selected file."
    elif _exception_chain_contains(exc, IsADirectoryError):
        message = "The selected path is a directory, not a structure file."
    elif _exception_chain_contains(exc, UnicodeDecodeError):
        message = (
            "The file is not valid text for the selected Reader. "
            "Choose the matching binary Reader or another file."
        )
    elif _exception_chain_contains(exc, EOFError):
        message = "The file ended unexpectedly and may be empty, incomplete, or damaged."
    return f"Could not {action} {display_name}: {message}"


def _file_read_http_error(action: str, display_name: str, exc: BaseException) -> HTTPException:
    LOGGER.exception("Could not %s %s", action, display_name, exc_info=exc)
    return HTTPException(
        status_code=400,
        detail=_file_read_error_detail(action, display_name, exc),
    )

if FASTAPI_AVAILABLE:
    @app.exception_handler(ValueError)
    async def value_error_handler(request, exc):
        message = str(exc)
        status = 404 if message.startswith("Session ") else 400
        return JSONResponse(status_code=status, content={"detail": message})

# Ensure static mount
static_dir = os.path.join(os.path.dirname(__file__), "static")
if FASTAPI_AVAILABLE:
    class RevalidatedStaticFiles(StaticFiles):
        """Loopback assets are cheap to revalidate. Without an explicit policy,
        browsers apply heuristic freshness, so an updated install could keep
        running stale interface modules imported under an unchanged URL."""

        def file_response(self, *args, **kwargs):
            response = super().file_response(*args, **kwargs)
            response.headers.setdefault("Cache-Control", "no-cache")
            return response

    app.mount("/static", RevalidatedStaticFiles(directory=static_dir), name="static")


def v_ase_license_text() -> str:
    """Return the installed AGPL text in source and wheel installations."""
    source_license = Path(__file__).resolve().parent.parent / "LICENSE"
    if source_license.is_file():
        return source_license.read_text(encoding="utf-8")

    try:
        package = distribution("v_ase-gui")
    except PackageNotFoundError:
        package = None
    if package is not None:
        for record in package.files or ():
            record_path = Path(str(record))
            if record_path.name == "LICENSE" and "licenses" in record_path.parts:
                installed_license = Path(package.locate_file(record))
                if installed_license.is_file():
                    return installed_license.read_text(encoding="utf-8")

    raise FileNotFoundError("The v_ase license text is missing from this installation.")


MAX_INLINE_TRAJECTORY_CACHE_VALUES = 750_000
MAX_BINARY_TRAJECTORY_CACHE_VALUES = 30_000_000
MAX_ATOM_SCALAR_CACHE_VALUES = 20_000_000
MAX_FORCE_VECTOR_CACHE_VALUES = 6_000_000
MAX_UPLOADED_STRUCTURE_BYTES = 64 * 1024 * 1024 * 1024
MAX_UPLOADED_IMAGE_BYTES = 512 * 1024 * 1024
MAX_UPLOADED_VIDEO_BYTES = 2 * 1024 * 1024 * 1024
MAX_LAUNCH_DIRECTORY_ENTRIES = 5000
COLLABORATION_EVENT_CATEGORIES = frozenset({
    "analysis",
    "camera",
    "constraints",
    "display",
    "document",
    "export",
    "frame",
    "mode",
    "selection",
    "state",
    "structure",
    "trajectory",
})


@app.get("/api/vendor/plotly.js", include_in_schema=False)
async def plotly_javascript_bundle():
    """Serve Plotly from the installed Python package without a CDN request."""
    try:
        import plotly
    except ModuleNotFoundError as exc:
        raise HTTPException(
            status_code=503,
            detail="Interactive RDF plots require the plotly package.",
        ) from exc
    bundle = Path(plotly.__file__).resolve().parent / "package_data" / "plotly.min.js"
    if not bundle.is_file():
        raise HTTPException(status_code=503, detail="The installed Plotly bundle is incomplete.")
    return FileResponse(
        bundle,
        media_type="text/javascript",
        headers={"Cache-Control": "public, max-age=86400"},
    )



def trajectory_layout_compatible(session: EditorSession) -> bool:
    """Return whether every frame shares atom identity, cell, and PBC."""
    if session._trajectory_layout_compatible is not None:
        return session._trajectory_layout_compatible
    if session.frame_count <= 1:
        session._trajectory_layout_compatible = False
        return False
    if session.trajectory_source is not None:
        source = session.trajectory_source
        if int(getattr(source, "natoms", -1)) != len(session.working_atoms):
            session._trajectory_layout_compatible = False
            return False
        cells = np.asarray(getattr(source, "cells", []), dtype=float)
        pbc = np.asarray(getattr(source, "pbc", []), dtype=bool)
        origins = getattr(source, "origins", None)
        compatible = bool(
            cells.shape == (session.frame_count, 3, 3)
            and pbc.shape == (session.frame_count, 3)
            and np.all(cells == cells[0])
            and np.all(pbc == pbc[0])
            and (origins is None or np.all(origins == origins[0]))
        )
        session._trajectory_layout_compatible = compatible
        return compatible
    natoms = len(session.working_atoms)
    base_labels = None
    base_numbers = session.working_atoms.numbers
    base_molecules = molecule_id_payload(session.working_atoms).get("molecule_ids")
    base_appearance = session.working_atoms.arrays.get(LABEL_APPEARANCE_ARRAY)
    base_cell = np.asarray(session.working_atoms.cell.array)
    base_pbc = np.asarray(session.working_atoms.pbc, dtype=bool)
    base_origin = np.asarray(session.working_atoms.get_celldisp()).reshape(3)
    unit_metadata = ("v_ase_position_unit", "v_ase_array_units")
    for frame in session.trajectory_frames:
        if any(frame.info.get(key) != session.working_atoms.info.get(key) for key in unit_metadata):
            session._trajectory_layout_compatible = False
            return False
        if len(frame) != natoms:
            session._trajectory_layout_compatible = False
            return False
        if molecule_id_payload(frame).get("molecule_ids") != base_molecules:
            session._trajectory_layout_compatible = False
            return False
        if not np.array_equal(frame.arrays.get(LABEL_APPEARANCE_ARRAY), base_appearance):
            session._trajectory_layout_compatible = False
            return False
        if not np.array_equal(frame.numbers, base_numbers):
            session._trajectory_layout_compatible = False
            return False
        if not same_label_storage(frame, session.working_atoms):
            if base_labels is None:
                base_labels = atom_labels(session.working_atoms)
            if atom_labels(frame) != base_labels:
                session._trajectory_layout_compatible = False
                return False
        if not np.array_equal(np.asarray(frame.pbc, dtype=bool), base_pbc):
            session._trajectory_layout_compatible = False
            return False
        if not np.array_equal(np.asarray(frame.cell.array), base_cell):
            session._trajectory_layout_compatible = False
            return False
        if not np.array_equal(np.asarray(frame.get_celldisp()).reshape(3), base_origin):
            session._trajectory_layout_compatible = False
            return False
    session._trajectory_layout_compatible = True
    return True


def trajectory_identity_compatible(session: EditorSession) -> bool:
    """Return whether stable atom indices have one element sequence in every frame."""
    if session._trajectory_identity_compatible is not None:
        return session._trajectory_identity_compatible
    if session.frame_count <= 1:
        session._trajectory_identity_compatible = True
        return True
    if session.trajectory_source is not None:
        source = session.trajectory_source
        compatible = int(getattr(source, "natoms", -1)) == len(session.working_atoms)
        session._trajectory_identity_compatible = compatible
        return compatible

    atom_count = len(session.working_atoms)
    numbers = session.working_atoms.numbers
    compatible = all(
        len(frame) == atom_count
        and np.array_equal(frame.numbers, numbers)
        for frame in session.trajectory_frames
    )
    session._trajectory_identity_compatible = bool(compatible)
    return bool(compatible)


def trajectory_position_cache(
    session: EditorSession,
    *,
    layout_compatible: bool | None = None,
):
    if bool((session.config or {}).get("stream_trajectory", False)):
        return None
    natoms = len(session.working_atoms)
    if session.frame_count * natoms * 3 > MAX_INLINE_TRAJECTORY_CACHE_VALUES:
        return None
    if layout_compatible is None:
        layout_compatible = trajectory_layout_compatible(session)
    if not layout_compatible:
        return None
    if session.trajectory_source is not None:
        # Virtual trajectories stay off the initial JSON path. The browser
        # requests their compact float32 cache in the background instead.
        return None
    return [frame.positions.tolist() for frame in session.trajectory_frames]


def trajectory_position_array(
    session: EditorSession,
    *,
    layout_compatible: bool | None = None,
    dtype=np.float32,
):
    if bool((session.config or {}).get("stream_trajectory", False)):
        return None
    natoms = len(session.working_atoms)
    value_count = session.frame_count * natoms * 3
    if value_count > MAX_BINARY_TRAJECTORY_CACHE_VALUES:
        return None
    if layout_compatible is None:
        layout_compatible = trajectory_layout_compatible(session)
    if not layout_compatible:
        return None
    source = session.trajectory_source
    if source is not None:
        array = np.empty((session.frame_count, natoms, 3), dtype=dtype)
        # Custom sources and XDATCAR retain their original one-argument API.
        options = {"dtype": dtype} if isinstance(source, (FastLammpsDumpTrajectory, IndexedAseTrajectory)) else {}
        for frame_index in range(session.frame_count):
            array[frame_index] = source.read_positions(frame_index, **options)
        return array
    # np.asarray builds an independent dense array directly from frame views.
    return np.asarray([frame.positions for frame in session.trajectory_frames], dtype=dtype)


def scientific_content_changed(
    session: EditorSession, *, all_frames: bool = False, auxiliary: bool = False,
) -> str:
    """Invalidate affected persisted science and return its new identity."""
    session.invalidate_scientific_content(all_frames=all_frames, auxiliary=auxiliary)
    return session.scientific_content_identity()


def session_atoms_to_json(session: EditorSession, include_inline_trajectory: bool = True):
    data = atoms_to_json(session.working_atoms)
    data["metadata"]["scientific_content_identity"] = session.scientific_content_identity()
    data["metadata"]["project_file_binding"] = current_project_binding(session)
    data["metadata"]["config"] = session.config
    data["metadata"]["structure_overlays"] = session.structure_overlays
    data["metadata"]["frame_count"] = session.frame_count
    data["metadata"]["current_frame"] = session.current_frame
    data["metadata"]["virtual_trajectory"] = session.trajectory_source is not None
    data["metadata"]["trajectory_streaming"] = bool(
        (session.config or {}).get("stream_trajectory", False)
    )
    data["metadata"]["calculator_details"] = repulsion_metadata(session.working_atoms.calc)
    addition = atom_addition_summary(session)
    data["metadata"]["atom_addition"] = addition
    data["metadata"]["registry_relaxation"] = registry_relaxation_summary(session)
    data["metadata"]["relaxation"] = {
        "active": bool(session.relaxation_mode_active),
        "is_relaxing": bool(session.is_relaxing),
        "run_id": session.relax_run_id,
        "status": session.relax_params.get("status"),
        "message": session.relax_params.get("message"),
        "warning": session.relax_params.get("warning"),
    }
    if addition and addition["temporary_fixed_indices"]:
        fixed = set(data["constraints"].get("fixed_indices") or [])
        fixed.update(addition["temporary_fixed_indices"])
        data["constraints"]["fixed_indices"] = sorted(fixed)
    data["metadata"]["volumetric_datasets"] = [
        dataset.summary()
        for dataset in session.volumetric_datasets
    ]
    guest = session.commensurate_guest_atoms
    data["metadata"]["commensurate_guest"] = (
        {
            "name": session.commensurate_guest_name or "Guest structure",
            "natoms": len(guest),
            "cell": np.asarray(guest.cell.array, dtype=float).tolist(),
            "pbc": np.asarray(guest.pbc, dtype=bool).tolist(),
            "labels": atom_labels(guest),
            "chemical_symbols": guest.get_chemical_symbols(),
            "min_z": float(np.min(guest.positions[:, 2])) if len(guest) else 0.0,
            "max_z": float(np.max(guest.positions[:, 2])) if len(guest) else 0.0,
            "default_gap": 3.0,
        }
        if isinstance(guest, Atoms)
        else None
    )
    if is_vase_repulsion_calculator(session.working_atoms.calc):
        data["metadata"]["calculator"] = "Repulsion"
        data["metadata"]["has_calculator"] = True
    layout_compatible = trajectory_layout_compatible(session)
    trajectory_positions = (
        trajectory_position_cache(session, layout_compatible=layout_compatible)
        if include_inline_trajectory
        else None
    )
    source = session.trajectory_source
    molecular_source = bool(source is not None and (
        getattr(source, "mol_column", None) is not None
        or type(source).__name__ == "IndexedAseTrajectory"
        or molecule_id_payload(session.working_atoms)))
    if isinstance(source, FastLammpsDumpTrajectory):
        # This reader enforces a fixed type/element sequence. If H2O cannot
        # occur, preserve its existing binary cache regardless of mol columns.
        numbers = session.working_atoms.numbers
        molecular_source = molecular_source and bool(np.any(numbers == 8) and np.count_nonzero(numbers == 1) >= 2)
    data["metadata"]["water_molecule_topology_dynamic"] = molecular_source
    data["metadata"]["interpolated_frames"] = session.config.get("interpolated_frames", [])
    data["metadata"]["trajectory_positions_cached"] = trajectory_positions is not None
    data["metadata"]["trajectory_identity_compatible"] = trajectory_identity_compatible(session)
    if trajectory_positions is not None:
        data["trajectory_positions"] = trajectory_positions
    data["metadata"]["trajectory_positions_binary"] = (
        not data["metadata"]["trajectory_streaming"]
        and not data["metadata"]["water_molecule_topology_dynamic"]
        and trajectory_positions is None
        and session.frame_count > 1
        and session.frame_count * len(session.working_atoms) * 3 <= MAX_BINARY_TRAJECTORY_CACHE_VALUES
        and layout_compatible
    )
    return data


def session_update_to_json(session: EditorSession):
    """Serialize an update without retransmitting inline trajectory frames."""
    return session_atoms_to_json(session, include_inline_trajectory=False)


def payload_apply_constraint(payload: Dict[str, Any] | None) -> bool:
    if not payload:
        return True
    return bool(payload.get("apply_constraint", True))


def _validated_frame_index(session: EditorSession, value: Any, *, field: str = "frame_index") -> int:
    if not isinstance(value, (int, np.integer)) or isinstance(value, (bool, np.bool_)):
        raise ValueError(f"{field} must be an integer.")
    index = int(value)
    if not 0 <= index < session.frame_count:
        raise IndexError(f"Frame index {index} is out of range for {session.frame_count} frames.")
    return index


def sync_session_frame_from_payload(
    session: EditorSession,
    payload: Dict[str, Any] | None,
) -> int:
    """Synchronize backend state with the frame currently shown in the browser."""
    if not payload or payload.get("frame_index") is None:
        return int(session.current_frame)
    try:
        frame_index = _validated_frame_index(session, payload["frame_index"])
    except (IndexError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if frame_index != session.current_frame:
        session.set_frame(frame_index)
    return frame_index


def is_viz_only(session: EditorSession) -> bool:
    return bool((session.config or {}).get("viz_only", False))


def session_allows_disconnect_autoclose(session: EditorSession) -> bool:
    return bool((session.config or {}).get("auto_close_on_disconnect", False))


def finalize_session_from_browser_close(session_id: str) -> None:
    session = sessions.get(session_id)
    if session is None or session.done_event.is_set():
        return
    if not session_allows_disconnect_autoclose(session):
        return
    if ws_manager.has_session_connection(session_id):
        return
    session.result_atoms = session.working_atoms.copy()
    if session.working_atoms.calc:
        session.result_atoms.calc = copy_calculator(session.working_atoms.calc)
    session.done_event.set()


def cancel_session_autoclose(session_id: str) -> None:
    with _session_autoclose_lock:
        timer = _session_autoclose_timers.pop(session_id, None)
    if timer is not None:
        timer.cancel()


def schedule_session_autoclose(session_id: str, delay: float = _SESSION_AUTOCLOSE_GRACE_SECONDS) -> None:
    session = sessions.get(session_id)
    if session is None or not session_allows_disconnect_autoclose(session):
        return
    cancel_session_autoclose(session_id)

    def close_if_still_disconnected() -> None:
        try:
            finalize_session_from_browser_close(session_id)
        finally:
            with _session_autoclose_lock:
                _session_autoclose_timers.pop(session_id, None)

    timer = threading.Timer(delay, close_if_still_disconnected)
    timer.daemon = True
    with _session_autoclose_lock:
        _session_autoclose_timers[session_id] = timer
    timer.start()


def _workspace_connection_client_ids(workspace_id: str) -> set[str]:
    prefix = f"workspace:{workspace_id}:"
    legacy = f"workspace:{workspace_id}"
    client_ids: set[str] = set()
    for connection_id in list(ws_manager.active_connections.values()):
        if connection_id == legacy:
            client_ids.add("__legacy__")
        elif isinstance(connection_id, str) and connection_id.startswith(prefix):
            client_ids.add(connection_id[len(prefix):])
    return client_ids


def cancel_workspace_autoclose(
    workspace_id: str,
    *,
    connected_client_id: str | None = None,
) -> None:
    with _workspace_autoclose_lock:
        timer = _workspace_autoclose_timers.pop(workspace_id, None)
        if connected_client_id:
            closing = _workspace_closing_clients.get(workspace_id)
            if closing is not None:
                closing.discard(connected_client_id)
                if not closing:
                    _workspace_closing_clients.pop(workspace_id, None)
    if timer is not None:
        timer.cancel()


def schedule_workspace_autoclose(
    workspace_id: str,
    delay: float = _SESSION_AUTOCLOSE_GRACE_SECONDS,
    *,
    closing_client_id: str | None = None,
) -> None:
    workspace = workspaces.get(workspace_id)
    if workspace is None or not bool(
        (workspace.host_session.config or {}).get(
            "workspace_auto_close_on_disconnect",
            True,
        )
    ):
        return

    def close_if_still_disconnected() -> None:
        should_finalize = False
        try:
            with _workspace_autoclose_lock:
                if _workspace_autoclose_timers.get(workspace_id) is not timer:
                    return
                closing_clients = set(
                    _workspace_closing_clients.get(workspace_id, set())
                )
            active_clients = _workspace_connection_client_ids(workspace_id)
            with _workspace_autoclose_lock:
                if _workspace_autoclose_timers.get(workspace_id) is not timer:
                    return
                _workspace_autoclose_timers.pop(workspace_id, None)
                should_finalize = not (active_clients - closing_clients)
            if should_finalize:
                finalize_workspace(workspace_id)
        finally:
            with _workspace_autoclose_lock:
                if _workspace_autoclose_timers.get(workspace_id) is timer:
                    _workspace_autoclose_timers.pop(workspace_id, None)
                if workspace_id not in workspaces:
                    _workspace_closing_clients.pop(workspace_id, None)

    timer = threading.Timer(delay, close_if_still_disconnected)
    timer.daemon = True
    with _workspace_autoclose_lock:
        previous_timer = _workspace_autoclose_timers.pop(workspace_id, None)
        if closing_client_id:
            _workspace_closing_clients.setdefault(workspace_id, set()).add(
                closing_client_id
            )
        _workspace_autoclose_timers[workspace_id] = timer
    if previous_timer is not None:
        previous_timer.cancel()
    timer.start()


def require_editable(
    session: EditorSession,
    action: str = "This operation",
    *,
    allow_atom_addition: bool = False,
    allow_registry_relaxation: bool = False,
):
    if is_viz_only(session):
        raise HTTPException(
            status_code=403,
            detail=(
                f"{action} is disabled in View mode. "
                "Switch the top-bar mode to Edit before modifying atoms."
            ),
        )
    if not allow_atom_addition:
        require_no_atom_addition(session, action)
    if not allow_registry_relaxation:
        require_no_registry_relaxation(session, action)


def require_no_atom_addition(session: EditorSession, action: str = "This operation"):
    if session.atom_addition is not None:
        raise HTTPException(
            status_code=409,
            detail=f"Finish or cancel Add Atoms before {action.lower()}.",
        )


def require_no_registry_relaxation(session: EditorSession, action: str = "This operation"):
    if session.registry_relaxation is not None:
        raise HTTPException(
            status_code=409,
            detail=f"Apply or cancel rigid translation relaxation before {action.lower()}.",
        )


def validate_supercell_atoms(atoms, reps: List[int]):
    if len(reps) != 3 or any(v < 1 for v in reps):
        raise HTTPException(status_code=400, detail="Supercell repetitions must be three positive integers.")
    if atoms.cell.rank == 0:
        raise HTTPException(status_code=400, detail="Set Supercell as Cell requires a defined unit cell.")
    pbc = atoms.pbc
    for axis, value in enumerate(reps):
        if value > 1 and not bool(pbc[axis]):
            raise HTTPException(
                status_code=400,
                detail=f"Supercell axis {axis + 1} requires PBC=True in that direction."
            )


def validate_supercell_request(session: EditorSession, reps: List[int]):
    validate_supercell_atoms(session.working_atoms, reps)


def repeat_atoms_as_supercell(atoms, reps: List[int]):
    validate_supercell_atoms(atoms, reps)
    new_constraints = repeat_supported_constraints(atoms, reps)
    source = atoms.copy()
    source.set_constraint()
    repeated = source.repeat(tuple(reps))
    if new_constraints:
        repeated.set_constraint(new_constraints)
    if atoms.calc:
        repeated.calc = copy_calculator(atoms.calc)
    return repeated


def validate_supercell_matrix_atoms(atoms, matrix):
    try:
        raw = np.array(matrix, dtype=float)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="make_supercell matrix must be numeric.") from exc
    if raw.shape != (3, 3):
        raise HTTPException(status_code=400, detail="make_supercell matrix must be a 3 x 3 integer matrix.")
    if not np.all(np.isfinite(raw)) or not np.allclose(raw, np.round(raw), atol=1e-9):
        raise HTTPException(status_code=400, detail="make_supercell matrix entries must be integers.")
    P = np.array(np.round(raw), dtype=int)
    if atoms.cell.rank == 0:
        raise HTTPException(status_code=400, detail="make_supercell requires a defined unit cell.")
    det = int(round(np.linalg.det(P)))
    if det <= 0:
        raise HTTPException(status_code=400, detail="make_supercell matrix must have a positive non-zero determinant.")
    if det * len(atoms) > 20000:
        raise HTTPException(status_code=400, detail="make_supercell result is too large for interactive editing.")
    identity = np.eye(3, dtype=int)
    for axis, periodic in enumerate(atoms.pbc):
        if not bool(periodic) and (
            not np.array_equal(P[:, axis], identity[:, axis])
            or not np.array_equal(P[axis, :], identity[axis, :])
        ):
            raise HTTPException(
                status_code=400,
                detail=f"make_supercell cannot mix, tilt, or repeat non-periodic axis {axis + 1}."
            )
    return P


def validate_supercell_matrix_request(session: EditorSession, matrix):
    return validate_supercell_matrix_atoms(session.working_atoms, matrix)


def _supercell_image_lookup(matrix, images):
    def cross(left, right):
        return [
            left[1] * right[2] - left[2] * right[1],
            left[2] * right[0] - left[0] * right[2],
            left[0] * right[1] - left[1] * right[0],
        ]

    # Quotient the integer images by the row lattice of the new cell.
    first, second, third = matrix.tolist()
    adjugate = np.array(
        [cross(second, third), cross(third, first), cross(first, second)],
        dtype=object,
    ).T
    determinant = len(images)

    def key(image):
        return tuple((image @ adjugate) % determinant)

    index_by_key = {key(image): index for index, image in enumerate(images)}

    def image_index(image):
        return index_by_key[key(image)]

    return image_index


def _repeat_supercell_constraints(atoms, matrix, images, *, wrap):
    """Lift ASE constraints to the cell-major atom ordering."""
    if not atoms.constraints:
        return []
    cell = atoms.cell.array
    new_cell = matrix @ cell
    count = len(atoms)
    offsets = np.arange(len(images)) * count
    repeated = []
    lookup = None
    for constraint in atoms.constraints:
        kind = type(constraint)
        if kind in (FixAtoms, FixCartesian, FixedLine, FixedPlane, FixScaled):
            indices = (offsets[:, None] + constraint.index).ravel()
            if kind is FixAtoms:
                repeated.append(FixAtoms(indices=indices))
            elif kind is FixCartesian:
                repeated.append(FixCartesian(indices, mask=constraint.mask))
            elif kind is FixScaled:
                fixed = np.any(matrix[:, constraint.mask], axis=1)
                free = np.any(matrix[:, ~constraint.mask], axis=1)
                if np.any(fixed & free):
                    raise HTTPException(
                        status_code=400,
                        detail="This supercell mixes fixed and free FixScaled directions. "
                               "Use a transform that preserves the constrained directions "
                               "or replace the constraint before transforming.",
                    )
                repeated.append(FixScaled(indices, mask=fixed))
            else:
                repeated.append(kind(indices, constraint.dir))
            continue
        if kind is not Hookean:
            raise HTTPException(
                status_code=400,
                detail=f"Supercell cannot preserve the {kind.__name__} constraint. "
                       "Remove or replace that constraint before transforming.",
            )
        if constraint._type == "two atoms":
            first, second = constraint.indices
            delta = atoms.positions[second] - atoms.positions[first]
            nearest, _ = find_mic(delta, cell, pbc=atoms.pbc)
            image_shift = np.zeros(3, dtype=int)
            periodic = atoms.pbc
            if periodic.any():
                coefficients = np.linalg.lstsq(cell[periodic].T, nearest - delta, rcond=None)[0]
                image_shift[periodic] = np.rint(coefficients).astype(int)
            if np.any(image_shift):
                if lookup is None:
                    lookup = _supercell_image_lookup(matrix, images)
                target_offsets = [count * lookup(image + image_shift) for image in images]
            else:
                target_offsets = offsets
            for first_offset, second_offset in zip(offsets, target_offsets):
                repeated.append(Hookean(
                    int(first + first_offset), int(second + second_offset),
                    rt=constraint.threshold, k=constraint.spring,
                ))
            continue
        index = constraint.index
        shifts = images @ cell
        if constraint._type == "point":
            delta = constraint.origin - atoms.positions[index]
            nearest, _ = find_mic(delta, cell, pbc=atoms.pbc)
            anchor = atoms.positions[index] + nearest
            for offset, shift in zip(offsets, shifts):
                repeated.append(Hookean(
                    int(index + offset), anchor + shift, rt=constraint.threshold, k=constraint.spring,
                ))
        elif constraint._type == "plane":
            normal = np.asarray(constraint.plane[:3])
            if wrap:
                # The plane penalty uses the actual Cartesian representative.
                positions = atoms.positions[index] + shifts
                shifts = wrap_positions(positions, new_cell, pbc=atoms.pbc, eps=1e-5) - atoms.positions[index]
            for offset, shift in zip(offsets, shifts):
                plane = [*normal, constraint.plane[3] - float(normal @ shift)]
                repeated.append(Hookean(
                    int(index + offset), plane, rt=constraint.threshold, k=constraint.spring,
                ))
    return repeated


def repeat_supported_constraints_for_matrix(atoms, matrix):
    if not atoms.constraints:
        return []
    matrix = np.asarray(matrix, dtype=int)
    images = np.rint(lattice_points_in_supercell(matrix) @ matrix).astype(int)
    return _repeat_supercell_constraints(atoms, matrix, images, wrap=True)


def make_supercell_atoms(atoms, matrix):
    P = validate_supercell_matrix_atoms(atoms, matrix)
    new_constraints = repeat_supported_constraints_for_matrix(atoms, P)
    source = atoms.copy()
    source.set_constraint()
    transformed = make_supercell(source, P, wrap=True, order="cell-major")
    if new_constraints:
        transformed.set_constraint(new_constraints)
    if atoms.calc:
        transformed.calc = copy_calculator(atoms.calc)
    return transformed


def _commensurate_angular_distance(first: float, second: float) -> float:
    return abs((float(first) - float(second) + 180.0) % 360.0 - 180.0)


def _commensurate_search_signature(session: EditorSession, payload: Dict[str, Any]) -> str:
    guest = overlays.match_guest(session, payload)
    mode = "host-guest" if payload.get("mode") == "host-guest" and guest is not None else "same-lattice"
    host = overlays.match_host(session, payload)
    signature = {
        "overlay_id": payload.get("overlay_id"),
        "cell_basis": payload.get("cell_basis", "displayed"),
        "repeats": overlays.match_repeats(session, payload) if mode == "host-guest" else None,
        "counts": [len(host), len(guest) if guest is not None else 0],
        "ranking": payload.get("ranking", "strain"),
        "strain_metric": payload.get("strain_metric", "principal"),
        "mode": mode,
        "axis": str(payload.get("axis", "Z")).upper(),
        "max_index": int(payload.get("max_index", 32)),
        "max_area_ratio": int(payload.get("max_area_ratio", 16)),
        "strain_tolerance": round(float(payload.get("strain_tolerance", 0.01)), 12),
        "strain_target": str(payload.get("strain_target", "guest")).lower(),
        "selected_indices": sorted(
            int(index)
            for index in payload.get("selected_indices", payload.get("indices", []))
            if isinstance(index, (int, np.integer))
        ),
        "host_cell": np.round(np.asarray(host.cell.array, dtype=float), 10).tolist(),
        "host_pbc": np.asarray(session.working_atoms.pbc, dtype=bool).tolist(),
        "guest_cell": (
            np.round(np.asarray(guest.cell.array, dtype=float), 10).tolist()
            if mode == "host-guest"
            else None
        ),
        "guest_pbc": (
            np.asarray(guest.pbc, dtype=bool).tolist()
            if mode == "host-guest"
            else None
        ),
    }
    return json.dumps(signature, sort_keys=True, separators=(",", ":"))


def _run_commensurate_search(
    session: EditorSession,
    payload: Dict[str, Any],
    progress_callback=None,
) -> Dict[str, Any]:
    if overlays.current(session) and payload.get("mode") != "host-guest":
        raise ValueError("Match periodic cells requires host/guest mode with overlays.")
    axis = str(payload.get("axis", "Z")).upper()
    if axis != "Z":
        raise ValueError(
            "Commensurate atoms is restricted to in-plane rotation about global Z."
        )
    max_index = int(payload.get("max_index", 32))
    strain_tolerance = float(payload.get("strain_tolerance", 0.01))
    max_area_ratio = int(payload.get("max_area_ratio", 16))
    if max_area_ratio < 1 or max_area_ratio > MAX_LATTICE_MATCH_AREA_RATIO:
        raise ValueError(
            "Maximum commensurate area ratio must be between 1 and "
            f"{MAX_LATTICE_MATCH_AREA_RATIO}."
        )
    mode = "host-guest" if payload.get("mode") == "host-guest" else "same-lattice"
    atoms = overlays.match_host(session, payload)
    if mode == "host-guest":
        guest = overlays.match_guest(session, payload)
        if guest is None:
            raise ValueError("Load a guest structure before host/guest lattice matching.")
        result = find_lattice_matches(
            atoms.cell.array,
            atoms.pbc,
            guest.cell.array,
            guest.pbc,
            max_area_ratio=max_area_ratio,
            strain_tolerance=strain_tolerance,
            strain_target=payload.get("strain_target", "guest"),
            ranking=payload.get("ranking", "strain"),
            strain_metric=payload.get("strain_metric", "principal"),
            host_atom_count=len(atoms),
            guest_atom_count=len(guest),
            progress_callback=progress_callback,
        )
        repeats = overlays.match_repeats(session, payload)
        result["cell_basis"] = payload.get("cell_basis", "displayed")
        for candidate in result["candidates"]:
            for side, reps in zip(("host", "guest"), repeats):
                matrix = np.asarray(candidate[f"{side}_matrix_3d"])
                candidate[f"{side}_original_matrix"] = (matrix @ np.diag(reps)).tolist()
    else:
        if progress_callback:
            progress_callback(0.08, "Projecting the periodic host cell")
        result = find_commensurate_angles(
            atoms.cell.array,
            atoms.pbc,
            axis,
            max_index=max_index,
            strain_tolerance=strain_tolerance,
            chemical_symbols=atoms.get_chemical_symbols(),
        )
        result["max_area_ratio"] = max_area_ratio
        selected = {
            int(index)
            for index in payload.get("selected_indices", payload.get("indices", []))
            if isinstance(index, (int, np.integer)) and 0 <= int(index) < len(atoms)
        }
        for candidate in result["candidates"]:
            area = int(candidate.get("area_ratio", 0))
            candidate["host_atom_count"] = (len(atoms) - len(selected)) * area
            candidate["guest_atom_count"] = len(selected) * area
            candidate["total_atom_count"] = len(atoms) * area
        result["suggestion_count"] = sum(
            1
            for candidate in result["candidates"]
            if candidate.get("supercell_supported")
            and int(candidate.get("area_ratio", 0)) <= max_area_ratio
        )
        if progress_callback:
            progress_callback(1.0, "Ranking valid commensurate matches")
    return result


def resolve_commensurate_candidate(session: EditorSession, payload: Dict[str, Any]):
    """Validate a client-selected common-cell candidate against backend search."""

    max_area_ratio = int(payload.get("max_area_ratio", 16))
    requested = payload.get("candidate") or {}
    try:
        requested_guest = np.asarray(
            requested.get("guest_matrix", requested.get("source_matrix")),
            dtype=int,
        )
        requested_host = np.asarray(
            requested.get("host_matrix", requested.get("target_matrix")),
            dtype=int,
        )
        requested_angle = float(requested.get("angle_deg"))
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="Invalid commensurate candidate payload.") from exc
    if requested_guest.shape != (2, 2) or requested_host.shape != (2, 2):
        raise HTTPException(status_code=400, detail="Commensurate candidate needs two 2 x 2 integer matrices.")

    if overlays.current(session) and payload.get("mode") != "host-guest":
        raise HTTPException(400, "Match periodic cells requires host/guest mode with overlays.")
    try:
        signature = _commensurate_search_signature(session, payload)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    cached = session.commensurate_search_cache or {}
    if cached.get("signature") == signature and isinstance(cached.get("result"), dict):
        result = cached["result"]
    else:
        try:
            result = _run_commensurate_search(session, payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        session.commensurate_search_cache = {"signature": signature, "result": result}
    matches = [
        candidate
        for candidate in result["candidates"]
        if np.array_equal(
            np.asarray(candidate.get("guest_matrix", candidate.get("source_matrix")), dtype=int),
            requested_guest,
        )
        and np.array_equal(
            np.asarray(candidate.get("host_matrix", candidate.get("target_matrix")), dtype=int),
            requested_host,
        )
        and _commensurate_angular_distance(candidate["angle_deg"], requested_angle) <= 2e-5
    ]
    if not matches:
        raise HTTPException(
            status_code=400,
            detail="The proposed commensurate cell is not a current low-strain lattice match.",
        )
    candidate = matches[0]
    if int(candidate["area_ratio"]) > max_area_ratio:
        raise HTTPException(
            status_code=400,
            detail=(
                f"The smallest matching cell has area ratio {candidate['area_ratio']}, "
                f"above the configured maximum of {max_area_ratio}."
            ),
        )
    if not candidate.get("supercell_supported", False):
        raise HTTPException(
            status_code=400,
            detail=candidate.get("supercell_reason") or "This match cannot be materialized as a common cell.",
        )
    return candidate, result


def _commensurate_constraint_indices(constraint, natoms: int) -> list[int]:
    return [int(index) for index in _constraint_indices(constraint, natoms)]


def materialize_commensurate_atoms(
    atoms: Atoms,
    geometry: Dict[str, Any],
    candidate: Dict[str, Any],
    selected_indices: List[int],
    pivot,
) -> Atoms:
    """Create one editable common cell while preserving supported constraints."""

    core_rows = [index for index, core in enumerate(geometry["core_mask"]) if core]
    source_indices = [int(geometry["atom_indices"][row]) for row in core_rows]
    source = atoms.copy()
    source.set_constraint()
    transformed = source[source_indices]
    transformed.set_positions(np.asarray([geometry["positions"][row] for row in core_rows], dtype=float))
    transformed.set_cell(np.asarray(geometry["cell"], dtype=float), scale_atoms=False)
    transformed.set_pbc(atoms.pbc)
    origin = np.asarray(transformed.get_celldisp()).reshape(3)
    transformed.positions[:] = origin + wrap_positions(
        transformed.positions - origin, transformed.cell, pbc=transformed.pbc, eps=1e-9
    )

    row_metadata = [
        (
            int(geometry["atom_indices"][row]),
            tuple(int(value) for value in geometry["lattice_indices"][row]),
            str(geometry["components"][row]),
        )
        for row in core_rows
    ]
    index_map: Dict[tuple[int, tuple[int, int, int], str], int] = {
        metadata: new_index for new_index, metadata in enumerate(row_metadata)
    }
    by_atom_component: Dict[tuple[int, str], List[int]] = {}
    for new_index, (old_index, _, component) in enumerate(row_metadata):
        by_atom_component.setdefault((old_index, component), []).append(new_index)

    selected = set(int(index) for index in selected_indices)
    rotation = row_rotation_matrix(
        [1.0 if str(candidate.get("axis", "Z")).upper() == "X" else 0.0,
         1.0 if str(candidate.get("axis", "Z")).upper() == "Y" else 0.0,
         1.0 if str(candidate.get("axis", "Z")).upper() == "Z" else 0.0],
        float(candidate["angle_deg"]),
    )
    deformation = np.asarray(candidate["deformation_matrix"], dtype=float)

    def transformed_direction(values, component: str, *, plane_normal: bool = False):
        direction = np.asarray(values, dtype=float)
        if component == "rotating":
            affine = rotation @ deformation
            direction = (
                np.linalg.solve(affine, direction)
                if plane_normal
                else direction @ affine
            )
        length = float(np.linalg.norm(direction))
        if length <= 1e-12:
            raise HTTPException(status_code=400, detail="A directional constraint became singular.")
        return (direction / length).tolist()

    constraints = []
    for constraint in atoms.constraints or []:
        old_indices = _commensurate_constraint_indices(constraint, len(atoms))
        if isinstance(constraint, FixAtoms):
            mapped = [
                new_index
                for old_index in old_indices
                for component in (("rotating",) if old_index in selected else ("reference",))
                for new_index in by_atom_component.get((old_index, component), [])
            ]
            if mapped:
                constraints.append(FixAtoms(indices=mapped))
        elif isinstance(constraint, FixCartesian):
            for component in ("reference", "rotating"):
                mapped = [
                    new_index
                    for old_index in old_indices
                    for new_index in by_atom_component.get((old_index, component), [])
                ]
                if mapped:
                    constraints.append(FixCartesian(mapped, mask=constraint.mask.tolist()))
        elif isinstance(constraint, FixScaled):
            for component in ("reference", "rotating"):
                mapped = [
                    new_index
                    for old_index in old_indices
                    for new_index in by_atom_component.get((old_index, component), [])
                ]
                if mapped:
                    constraints.append(FixScaled(mapped, mask=constraint.mask.tolist()))
        elif isinstance(constraint, (FixedLine, FixedPlane)):
            constraint_type = FixedLine if isinstance(constraint, FixedLine) else FixedPlane
            for component in ("reference", "rotating"):
                mapped = [
                    new_index
                    for old_index in old_indices
                    for new_index in by_atom_component.get((old_index, component), [])
                ]
                if mapped:
                    constraints.append(constraint_type(
                        mapped,
                        transformed_direction(
                            constraint.dir,
                            component,
                            plane_normal=isinstance(constraint, FixedPlane),
                        ),
                    ))
        elif isinstance(constraint, Hookean):
            if constraint._type != "two atoms":
                raise HTTPException(
                    status_code=400,
                    detail="Hookean point/plane constraints must be removed before applying a commensurate cell.",
                )
            first, second = [int(value) for value in constraint.indices]
            first_component = "rotating" if first in selected else "reference"
            second_component = "rotating" if second in selected else "reference"
            if first_component != second_component:
                raise HTTPException(
                    status_code=400,
                    detail="A Hookean constraint crossing the two commensurate layers cannot be replicated unambiguously.",
                )
            component = first_component
            lattice_points = sorted({
                lattice
                for old_index, lattice, row_component in row_metadata
                if old_index == first and row_component == component
            })
            for lattice in lattice_points:
                first_new = index_map.get((first, lattice, component))
                second_new = index_map.get((second, lattice, component))
                if first_new is not None and second_new is not None:
                    constraints.append(Hookean(
                        first_new,
                        second_new,
                        rt=constraint.threshold,
                        k=constraint.spring,
                    ))
    if constraints:
        transformed.set_constraint(constraints)
    if atoms.calc:
        transformed.calc = copy_calculator(atoms.calc)
    return transformed


def _normalized_affine_line_direction(values, affine: np.ndarray) -> list[float]:
    direction = np.asarray(values, dtype=float) @ affine
    length = float(np.linalg.norm(direction))
    if length <= 1e-12:
        raise HTTPException(
            status_code=400,
            detail="A directional constraint became singular in the common cell.",
        )
    return (direction / length).tolist()


def _normalized_affine_plane_normal(values, affine: np.ndarray) -> list[float]:
    try:
        normal = np.linalg.solve(np.asarray(affine, dtype=float), np.asarray(values, dtype=float))
    except np.linalg.LinAlgError as exc:
        raise HTTPException(
            status_code=400,
            detail="A fixed-plane normal became singular in the common cell.",
        ) from exc
    length = float(np.linalg.norm(normal))
    if length <= 1e-12:
        raise HTTPException(
            status_code=400,
            detail="A fixed-plane normal became singular in the common cell.",
        )
    return (normal / length).tolist()


def _transform_commensurate_constraints(
    atoms: Atoms,
    affine: np.ndarray,
    translation: np.ndarray,
) -> list[Any]:
    transformed: list[Any] = []
    for constraint in atoms.constraints or []:
        indices = _commensurate_constraint_indices(constraint, len(atoms))
        if isinstance(constraint, FixAtoms):
            transformed.append(FixAtoms(indices=indices))
        elif isinstance(constraint, FixCartesian):
            transformed.append(FixCartesian(indices, mask=constraint.mask.tolist()))
        elif isinstance(constraint, FixScaled):
            transformed.append(FixScaled(indices, mask=constraint.mask.tolist()))
        elif isinstance(constraint, FixedLine):
            transformed.append(FixedLine(
                indices,
                _normalized_affine_line_direction(constraint.dir, affine),
            ))
        elif isinstance(constraint, FixedPlane):
            transformed.append(FixedPlane(
                indices,
                _normalized_affine_plane_normal(constraint.dir, affine),
            ))
        elif isinstance(constraint, Hookean) and constraint._type == "two atoms":
            transformed.append(Hookean(
                int(constraint.indices[0]),
                int(constraint.indices[1]),
                rt=constraint.threshold,
                k=constraint.spring,
            ))
        elif isinstance(constraint, Hookean) and constraint._type == "point":
            origin = np.asarray(constraint.origin, dtype=float) @ affine + translation
            transformed.append(Hookean(
                int(constraint.index),
                origin,
                rt=constraint.threshold,
                k=constraint.spring,
            ))
        elif isinstance(constraint, Hookean) and constraint._type == "plane":
            coefficients = np.asarray(constraint.plane[:3], dtype=float)
            try:
                normal = np.linalg.solve(affine, coefficients)
            except np.linalg.LinAlgError as exc:
                raise HTTPException(
                    status_code=400,
                    detail="A Hookean plane became singular in the common cell.",
                ) from exc
            offset = float(constraint.plane[3]) - float(np.dot(translation, normal))
            norm = float(np.linalg.norm(normal))
            if norm <= 1e-12:
                raise HTTPException(status_code=400, detail="A Hookean plane became singular.")
            transformed.append(Hookean(
                int(constraint.index),
                [*(normal / norm), offset / norm],
                rt=constraint.threshold,
                k=constraint.spring,
            ))
    return transformed


def _offset_constraints(constraints: List[Any], offset: int) -> list[Any]:
    shifted: list[Any] = []
    for constraint in constraints:
        if isinstance(constraint, FixAtoms):
            shifted.append(FixAtoms(indices=[int(value) + offset for value in constraint.index]))
        elif isinstance(constraint, FixCartesian):
            shifted.append(FixCartesian(
                [int(value) + offset for value in constraint.index],
                mask=constraint.mask.tolist(),
            ))
        elif isinstance(constraint, FixScaled):
            shifted.append(FixScaled(
                [int(value) + offset for value in constraint.index],
                mask=constraint.mask.tolist(),
            ))
        elif isinstance(constraint, FixedLine):
            shifted.append(FixedLine(
                [int(value) + offset for value in constraint.index],
                constraint.dir,
            ))
        elif isinstance(constraint, FixedPlane):
            shifted.append(FixedPlane(
                [int(value) + offset for value in constraint.index],
                constraint.dir,
            ))
        elif isinstance(constraint, Hookean) and constraint._type == "two atoms":
            shifted.append(Hookean(
                int(constraint.indices[0]) + offset,
                int(constraint.indices[1]) + offset,
                rt=constraint.threshold,
                k=constraint.spring,
            ))
        elif isinstance(constraint, Hookean) and constraint._type == "point":
            shifted.append(Hookean(
                int(constraint.index) + offset,
                constraint.origin,
                rt=constraint.threshold,
                k=constraint.spring,
            ))
        elif isinstance(constraint, Hookean) and constraint._type == "plane":
            shifted.append(Hookean(
                int(constraint.index) + offset,
                constraint.plane,
                rt=constraint.threshold,
                k=constraint.spring,
            ))
    return shifted


def _build_interface(host, guest, candidate, guest_offset, *, guest_gap=None,
                     cell_height=None, vacuum=None):
    """One construction for preview and Apply. Never fold a slab through its back face."""
    from .neighbors import minimum_cross_distance

    def layer(source, side):
        if not len(source):
            raise ValueError("Both layers must contain atoms.")
        # Only translate along integer combinations of the two matched vectors.
        source = source.copy()
        source.pbc = np.isin(np.arange(3), candidate[f"{side}_periodic_axes"])
        return make_supercell_atoms(source, candidate[f"{side}_matrix_3d"])

    host_super = layer(host, "host")
    guest_super = layer(guest, "guest")
    rotation = row_rotation_matrix([0.0, 0.0, 1.0], float(candidate["angle_deg"]))
    host_affine = np.asarray(candidate["host_deformation_matrix"], dtype=float)
    guest_affine = rotation @ np.asarray(candidate["guest_deformation_matrix"], dtype=float)
    offset = np.array(guest_offset, dtype=float, copy=True)
    common_cell = np.array(candidate["suggested_cell"], dtype=float, copy=True)
    if offset.shape != (3,) or not np.isfinite(offset).all():
        raise ValueError("Guest offset must be a finite xyz vector.")
    if cell_height is not None and vacuum is not None:
        raise ValueError("Specify either the final cell height or the total vacuum.")
    for value in (cell_height, vacuum, guest_gap):
        if value is not None and (not np.isfinite(float(value)) or float(value) < 0):
            raise ValueError("Height, vacuum and gap must be finite, nonnegative distances.")

    host_super.set_positions(host_super.get_positions() @ host_affine, apply_constraint=False)
    guest_xyz = guest_super.positions @ guest_affine
    if guest_gap is not None:
        offset[2] = host_super.positions[:, 2].max() - guest_xyz[:, 2].min() + float(guest_gap)
    guest_super.set_positions(guest_xyz + offset, apply_constraint=False)
    gap = float(guest_super.positions[:, 2].min() - host_super.positions[:, 2].max())
    depth = float(np.ptp(np.r_[host_super.positions[:, 2], guest_super.positions[:, 2]]))
    normal_axis, = set(range(3)).difference(candidate["host_periodic_axes"])
    if vacuum is not None:
        cell_height = depth + float(vacuum)
    if cell_height is not None:
        if float(cell_height) <= 0:
            raise ValueError("Cell height must be positive.")
        common_cell[normal_axis, 2] = np.copysign(float(cell_height), common_cell[normal_axis, 2])
    height = abs(float(common_cell[normal_axis, 2]))
    free = height - depth
    periodic = bool(host.pbc[normal_axis])
    closest = minimum_cross_distance(host_super.positions, guest_super.positions, common_cell, host.pbc)
    blocked = None
    warnings = []
    if closest < 1e-5:
        blocked = "Host and guest atoms overlap under final PBC. Adjust the gap or cell height."
    elif periodic and free < -1e-7:
        blocked = "The interface exceeds the periodic cell height. Increase the height or add vacuum."
    if closest < 1.0:
        warnings.append("A host–guest contact is shorter than 1 Å. Check the atomic positions.")
    if periodic and free < max(gap, 1.) - 1e-7:
        warnings.append("Little clearance across the periodic boundary. Check the vacuum.")
    elif not periodic and free < 0:
        warnings.append("The slab extends beyond the nonperiodic cell height.")
    diagnostics = dict(guest_offset=offset.tolist(), guest_gap=gap, cell_height=height,
                       vacuum=free, minimum_distance=closest, periodic_normal=periodic,
                       warnings=warnings, blocked=blocked)
    host_constraints = _transform_commensurate_constraints(
        host_super,
        host_affine,
        np.zeros(3),
    )
    guest_constraints = _transform_commensurate_constraints(
        guest_super,
        guest_affine,
        offset,
    )
    host_labels = atom_labels(host_super)
    guest_labels = atom_labels(guest_super)
    host_super.set_constraint()
    guest_super.set_constraint()
    combined = host_super.copy()
    combined.extend(guest_super)
    combined.set_cell(common_cell, scale_atoms=False)
    combined.set_pbc(host.pbc)
    set_atom_labels(combined, [*host_labels, *guest_labels])
    combined.set_constraint([
        *host_constraints,
        *_offset_constraints(guest_constraints, len(host_super)),
    ])
    if host.calc:
        combined.calc = copy_calculator(host.calc)
    else:
        ensure_default_calculator(combined)
    return combined, diagnostics


def materialize_host_guest_atoms(host, guest, candidate, guest_offset, **options) -> Atoms:
    """Reject an invalid interface before saving history or consuming its overlay."""
    atoms, checks = _build_interface(host, guest, candidate, guest_offset, **options)
    if checks["blocked"]:
        raise ValueError(checks["blocked"])
    return atoms


def _interface_options(payload):
    return {key: payload.get(key) for key in ("guest_gap", "cell_height", "vacuum")}


def _interface_preview(host, guest, candidate, payload):
    mode = payload.get("preview_mode", "matched")
    if mode not in ("matched", "original"):
        raise ValueError("Unknown interface preview mode.")
    original = mode == "original"
    combined, checks = _build_interface(
        host, guest, candidate, payload.get("guest_offset", _suggested_guest_offset(host, guest)),
        **_interface_options(payload),
    )
    show = bool(payload.get("show_atoms", True))
    geometry = host_guest_supercell_geometry(
        host_cell=host.cell.array, host_positions=host.positions,
        guest_cell=guest.cell.array, guest_positions=guest.positions,
        candidate=candidate, guest_offset=checks["guest_offset"],
        padding_cells=1 if original else 0, include_atoms=show,
        display_angle_deg=payload.get("display_angle_deg") if original else None,
        parent_lattice_preview=original,
        parent_grid_radius=max(2, min(64, int(payload.get("parent_grid_radius", 4)))),
    )
    geometry.update(interface=checks, preview_mode=mode, cell=combined.cell.tolist(),
                    common_cell=combined.cell.tolist())
    if show and not original:
        # ASE's cell-major order also carries the labels and replicated constraints.
        geometry["positions"] = combined.positions.tolist()
        geometry["atom_indices"] = (list(range(len(host))) * candidate["host_area_ratio"]
                                    + list(range(len(guest))) * candidate["guest_area_ratio"])
        geometry["components"] = (["host"] * (len(host) * candidate["host_area_ratio"])
                                  + ["guest"] * (len(guest) * candidate["guest_area_ratio"]))
        geometry["core_mask"] = [True] * len(combined)
        geometry["preview_atom_count"] = geometry["core_atom_count"] = len(combined)
    return geometry


def edit_frame_scope(payload, default="current"):
    scope = payload.get("frame_scope", default)
    if not isinstance(scope, str) or scope not in {"current", "all"}:
        raise HTTPException(status_code=400, detail="frame_scope must be 'current' or 'all'.")
    return scope


def edit_atom_indices(value, natoms):
    if not isinstance(value, list) or any(
        isinstance(index, bool) or not isinstance(index, (int, np.integer)) for index in value
    ):
        raise HTTPException(status_code=400, detail="Atom indices must be a list of integers.")
    indices = sorted(set(int(index) for index in value))
    if indices and (indices[0] < 0 or indices[-1] >= natoms):
        raise HTTPException(status_code=400, detail="Atom indices are out of range for the current frame.")
    return indices


def translate_atoms(atoms, vector, coordinate_mode="cartesian", indices=None):
    shift = np.asarray(vector, dtype=float)
    if shift.shape != (3,) or not np.isfinite(shift).all():
        raise HTTPException(status_code=400, detail="Translation must contain three finite numeric components.")
    mode = str(coordinate_mode or "cartesian").strip().lower()
    if mode == "fractional":
        cell = np.asarray(atoms.cell.array, dtype=float)
        if cell.shape != (3, 3) or not np.isfinite(cell).all() or np.linalg.norm(cell) < 1e-12:
            raise HTTPException(
                status_code=400,
                detail="Fractional translation requires a defined unit cell.",
            )
        shift = np.dot(shift, cell)
    elif mode != "cartesian":
        raise HTTPException(
            status_code=400,
            detail="Translation coordinate mode must be 'cartesian' or 'fractional'.",
        )

    translated = atoms.copy()
    if indices is None:
        translated.translate(shift)
    else:
        present = [index for index in indices if index < len(atoms)]
        translated.positions[present] += shift
    if atoms.calc:
        translated.calc = copy_calculator(atoms.calc)
    return translated


def set_current_payload_positions(session: EditorSession, payload: Dict[str, Any]):
    sync_session_frame_from_payload(session, payload)
    if payload and payload.get("positions") is not None:
        set_projected_positions(session.working_atoms, np.array(payload["positions"]), apply_constraint=payload_apply_constraint(payload))
        session.sync_current_frame()


def refresh_working_frame(session: EditorSession):
    if session.trajectory_source is not None:
        session.set_frame(session.current_frame)
        return
    session.working_atoms = session.trajectory_frames[session.current_frame].copy()
    if session.trajectory_frames[session.current_frame].calc:
        session.working_atoms.calc = copy_calculator(session.trajectory_frames[session.current_frame].calc)


def apply_all_frames(session: EditorSession, transform):
    if not session.trajectory_frames:
        session.working_atoms = transform(session.working_atoms)
        session.sync_current_frame()
        return

    session.trajectory_frames = [transform(frame) for frame in session.trajectory_frames]
    refresh_working_frame(session)


def repeat_supported_constraints(atoms, reps: List[int]):
    if not atoms.constraints:
        return []
    images = np.asarray(list(np.ndindex(*reps)), dtype=int)
    return _repeat_supercell_constraints(atoms, np.diag(reps), images, wrap=False)


def _constraint_indices(constraint, natoms: int):
    if not hasattr(constraint, "index"):
        return []
    index = constraint.index
    if isinstance(index, slice):
        return [int(i) for i in np.arange(natoms)[index]]
    return [int(i) for i in np.atleast_1d(index)]


def constraints_after_delete(atoms, delete_indices):
    deleted = {int(i) for i in delete_indices}
    index_map = {
        old_index: new_index
        for new_index, old_index in enumerate(i for i in range(len(atoms)) if i not in deleted)
    }
    remapped = []
    for constraint in atoms.constraints or []:
        if isinstance(constraint, FixAtoms):
            indices = [index_map[i] for i in _constraint_indices(constraint, len(atoms)) if i in index_map]
            if indices:
                remapped.append(FixAtoms(indices=indices))
        elif isinstance(constraint, FixCartesian):
            indices = [index_map[i] for i in _constraint_indices(constraint, len(atoms)) if i in index_map]
            if indices:
                remapped.append(FixCartesian(indices, mask=constraint.mask.tolist()))
        elif isinstance(constraint, FixedLine):
            indices = [index_map[i] for i in _constraint_indices(constraint, len(atoms)) if i in index_map]
            if indices:
                remapped.append(FixedLine(indices, constraint.dir.tolist()))
        elif isinstance(constraint, FixedPlane):
            indices = [index_map[i] for i in _constraint_indices(constraint, len(atoms)) if i in index_map]
            if indices:
                remapped.append(FixedPlane(indices, constraint.dir.tolist()))
        elif isinstance(constraint, FixScaled):
            indices = [index_map[i] for i in _constraint_indices(constraint, len(atoms)) if i in index_map]
            if indices:
                remapped.append(FixScaled(indices, mask=constraint.mask.tolist()))
        elif isinstance(constraint, Hookean):
            if constraint._type == "two atoms":
                i, j = [int(v) for v in constraint.indices]
                if i in index_map and j in index_map:
                    remapped.append(Hookean(index_map[i], index_map[j], rt=constraint.threshold, k=constraint.spring))
            elif constraint._type == "point":
                i = int(constraint.index)
                if i in index_map:
                    remapped.append(Hookean(index_map[i], np.array(constraint.origin), rt=constraint.threshold, k=constraint.spring))
            elif constraint._type == "plane":
                i = int(constraint.index)
                if i in index_map:
                    remapped.append(Hookean(index_map[i], constraint.plane, rt=constraint.threshold, k=constraint.spring))
    return remapped


def delete_indices_from_atoms(atoms, delete_indices):
    indices = sorted({int(i) for i in delete_indices})
    if not indices:
        unchanged = atoms.copy()
        if atoms.calc:
            unchanged.calc = copy_calculator(atoms.calc)
        return unchanged
    if indices[0] < 0 or indices[-1] >= len(atoms):
        raise HTTPException(status_code=400, detail="Delete indices are out of range.")
    new_constraints = constraints_after_delete(atoms, indices)
    new_atoms = atoms.copy()
    new_atoms.set_constraint()
    del new_atoms[indices]
    if new_constraints:
        new_atoms.set_constraint(new_constraints)
    if atoms.calc:
        new_atoms.calc = copy_calculator(atoms.calc)
    return new_atoms


def constraints_for_duplicated_atoms(atoms: Atoms, source_indices: List[int]):
    """Copy constraints whose complete physical subject is duplicated."""

    selected = sorted({int(index) for index in source_indices})
    index_map = {
        old_index: len(atoms) + new_offset
        for new_offset, old_index in enumerate(selected)
    }
    duplicated = []
    for constraint in atoms.constraints or []:
        if isinstance(constraint, FixAtoms):
            indices = [index_map[index] for index in _constraint_indices(constraint, len(atoms)) if index in index_map]
            if indices:
                duplicated.append(FixAtoms(indices=indices))
        elif isinstance(constraint, FixCartesian):
            indices = [index_map[index] for index in _constraint_indices(constraint, len(atoms)) if index in index_map]
            if indices:
                duplicated.append(FixCartesian(indices, mask=constraint.mask.tolist()))
        elif isinstance(constraint, FixedLine):
            indices = [index_map[index] for index in _constraint_indices(constraint, len(atoms)) if index in index_map]
            if indices:
                duplicated.append(FixedLine(indices, constraint.dir.tolist()))
        elif isinstance(constraint, FixedPlane):
            indices = [index_map[index] for index in _constraint_indices(constraint, len(atoms)) if index in index_map]
            if indices:
                duplicated.append(FixedPlane(indices, constraint.dir.tolist()))
        elif isinstance(constraint, FixScaled):
            indices = [index_map[index] for index in _constraint_indices(constraint, len(atoms)) if index in index_map]
            if indices:
                duplicated.append(FixScaled(indices, mask=constraint.mask.tolist()))
        elif isinstance(constraint, Hookean) and constraint._type == "two atoms":
            first, second = [int(value) for value in constraint.indices]
            if first in index_map and second in index_map:
                duplicated.append(Hookean(
                    index_map[first],
                    index_map[second],
                    rt=constraint.threshold,
                    k=constraint.spring,
                ))
        elif isinstance(constraint, Hookean) and constraint._type == "point":
            index = int(constraint.index)
            if index in index_map:
                duplicated.append(Hookean(
                    index_map[index],
                    np.asarray(constraint.origin, dtype=float),
                    rt=constraint.threshold,
                    k=constraint.spring,
                ))
        elif isinstance(constraint, Hookean) and constraint._type == "plane":
            index = int(constraint.index)
            if index in index_map:
                duplicated.append(Hookean(
                    index_map[index],
                    constraint.plane,
                    rt=constraint.threshold,
                    k=constraint.spring,
                ))
    return duplicated


def duplicate_indices_in_atoms(atoms: Atoms, source_indices: List[int]) -> tuple[Atoms, list[int]]:
    """Duplicate atoms in place, retaining every per-atom ASE array and constraint."""

    indices = sorted({int(index) for index in source_indices})
    if not indices:
        return atoms.copy(), []
    if indices[0] < 0 or indices[-1] >= len(atoms):
        raise HTTPException(status_code=400, detail="Duplicate indices are out of range.")

    duplicated_constraints = constraints_for_duplicated_atoms(atoms, indices)
    duplicate = atoms[indices]
    duplicate.set_constraint()
    result = atoms.copy()
    original_constraints = list(result.constraints or [])
    result.set_constraint()
    result.extend(duplicate)
    result.set_constraint([*original_constraints, *duplicated_constraints])
    discard_stored_results(result)
    if atoms.calc and not isinstance(atoms.calc, SinglePointCalculator):
        result.calc = copy_calculator(atoms.calc)
    return result, list(range(len(atoms), len(result)))


def inferred_base_symbol_for_label(label) -> str | None:
    normalized = normalize_atom_type_label(label)
    if normalized in atomic_numbers:
        return normalized
    prefix = normalized.split("_", 1)[0]
    if prefix in atomic_numbers:
        return prefix
    import re
    match = re.match(r"^([A-Z][a-z]?)", normalized)
    if match and match.group(1) in atomic_numbers:
        return match.group(1)
    return None


def update_atom_identity_on_atoms(atoms, indices, label, base_symbol=None):
    indices = sorted({int(i) for i in indices})
    if not indices:
        return atoms.copy()
    if indices[0] < 0 or indices[-1] >= len(atoms):
        raise HTTPException(status_code=400, detail="Atom indices are out of range.")
    normalized = normalize_atom_type_label(label)
    if not normalized:
        raise HTTPException(status_code=400, detail="Atom label cannot be empty.")

    updated = atoms.copy()
    symbols = updated.get_chemical_symbols()
    type_labels = atom_labels(updated)
    base_symbol = base_symbol_for_atom_type(base_symbol) if base_symbol else inferred_base_symbol_for_label(normalized)
    for idx in indices:
        if base_symbol:
            symbols[idx] = base_symbol
        type_labels[idx] = normalized
    updated.set_chemical_symbols(symbols)
    if "masses" in atoms.arrays and base_symbol:
        from ase.data import atomic_masses
        masses = atoms.get_masses()
        for idx in indices:
            old = atoms.numbers[idx]
            # Preserve explicit isotope / simulation masses. Only migrate a
            # standard mass when changing the underlying chemical identity.
            if old != updated.numbers[idx] and np.isclose(masses[idx], atomic_masses[old], rtol=0, atol=1e-8):
                masses[idx] = atomic_masses[updated.numbers[idx]]
        updated.set_masses(masses)
    set_atom_labels(updated, type_labels)
    if atoms.calc:
        updated.calc = copy_calculator(atoms.calc)
    return updated


def indices_present_in_atoms(atoms, indices):
    """Return stable atom indices that exist in this trajectory frame."""
    return sorted({
        int(index)
        for index in indices
        if 0 <= int(index) < len(atoms)
    })


def update_atom_identity_where_present(atoms, indices, label, base_symbol=None):
    valid = indices_present_in_atoms(atoms, indices)
    if not valid:
        return atoms.copy()
    return update_atom_identity_on_atoms(
        atoms,
        valid,
        label,
        base_symbol,
    )


def set_atom_identity_arrays_on_atoms(atoms, labels, base_symbols=None):
    """Apply an exact client identity snapshot without changing coordinates."""
    normalized_labels = [normalize_atom_type_label(label) for label in labels]
    if len(normalized_labels) != len(atoms) or any(not label for label in normalized_labels):
        raise HTTPException(
            status_code=400,
            detail="Atom labels must be non-empty and match the current atom count.",
        )
    if base_symbols is None:
        symbols = atoms.get_chemical_symbols()
    else:
        if len(base_symbols) != len(atoms):
            raise HTTPException(
                status_code=400,
                detail="Chemical symbols must match the current atom count.",
            )
        try:
            symbols = [base_symbol_for_atom_type(symbol) for symbol in base_symbols]
        except (KeyError, TypeError, ValueError) as exc:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid chemical symbol in mode transition: {exc}",
            ) from exc

    updated = atoms.copy()
    updated.set_chemical_symbols(symbols)
    set_atom_labels(updated, normalized_labels)
    if atoms.calc:
        updated.calc = copy_calculator(atoms.calc)
    return updated


def normalized_identity_snapshot_for_atoms(atoms, labels, base_symbols=None):
    """Return an exact identity snapshot, preserving unmatched atoms by index."""
    existing_labels = atom_labels(atoms)
    existing_symbols = atoms.get_chemical_symbols()
    incoming_labels = list(labels or [])
    incoming_symbols = list(base_symbols or [])
    warnings = []

    if len(incoming_labels) != len(atoms):
        warnings.append(
            f"Identity snapshot had {len(incoming_labels)} labels for {len(atoms)} atoms; "
            "matched indices were applied and unmatched atoms were preserved."
        )
    if base_symbols is not None and len(incoming_symbols) != len(incoming_labels):
        warnings.append(
            "Chemical-symbol snapshot length did not match the label snapshot; "
            "existing ASE element types were preserved where needed."
        )

    merged_labels = []
    merged_symbols = []
    for index in range(len(atoms)):
        incoming_label = (
            normalize_atom_type_label(incoming_labels[index])
            if index < len(incoming_labels)
            else ""
        )
        fallback_label = normalize_atom_type_label(existing_labels[index])
        label = incoming_label or fallback_label or existing_symbols[index]
        if not incoming_label and index < len(incoming_labels):
            warnings.append(
                f"Empty atom label at index {index} was replaced with the existing label."
            )
        merged_labels.append(label)

        if base_symbols is None or index >= len(incoming_symbols):
            merged_symbols.append(existing_symbols[index])
            continue
        try:
            merged_symbols.append(base_symbol_for_atom_type(incoming_symbols[index]))
        except (KeyError, TypeError, ValueError):
            merged_symbols.append(existing_symbols[index])
            warnings.append(
                f"Invalid chemical symbol at index {index} was replaced with "
                f"{existing_symbols[index]}."
            )

    return merged_labels, merged_symbols, warnings


def merge_identity_snapshot_on_atoms(atoms, labels, base_symbols=None):
    merged_labels, merged_symbols, warnings = normalized_identity_snapshot_for_atoms(
        atoms,
        labels,
        base_symbols,
    )
    updated = atoms.copy()
    updated.set_chemical_symbols(merged_symbols)
    set_atom_labels(updated, merged_labels)
    if atoms.calc:
        updated.calc = copy_calculator(atoms.calc)
    return updated, warnings


def materialize_virtual_trajectory(session: EditorSession) -> None:
    """Convert the fast read-only trajectory into editable ASE frames."""
    source = session.trajectory_source
    if source is None:
        return
    frames = [source.read_atoms(index) for index in range(session.frame_count)]
    current_frame = session.current_frame
    initial_design_settings = (session.config or {}).get("initial_design_settings")
    initial_design_settings = {**(initial_design_settings or {}), "structureOverlays": session.structure_overlays}
    session.config["viz_only"] = False
    replace_session_frames(
        session,
        frames,
        current_frame=current_frame,
        initial_design_settings=initial_design_settings,
    )
    session.cleanup_temporary_files()


def apply_identity_snapshot_to_session(session: EditorSession, labels, base_symbols=None) -> List[str]:
    """Merge changed browser identities by index, preserving other frame types."""
    warnings = []
    current_labels = atom_labels(session.working_atoms)
    current_symbols = session.working_atoms.get_chemical_symbols()
    requested_labels, requested_symbols, _ = normalized_identity_snapshot_for_atoms(
        session.working_atoms, labels, base_symbols,
    )
    changed_labels = {i for i, value in enumerate(requested_labels) if value != current_labels[i]}
    changed_symbols = {i for i, value in enumerate(requested_symbols) if value != current_symbols[i]}

    def transform(atoms):
        merged_labels, merged_symbols, frame_warnings = normalized_identity_snapshot_for_atoms(atoms, labels, base_symbols)
        frame_labels = atom_labels(atoms)
        frame_symbols = atoms.get_chemical_symbols()
        # A snapshot includes the whole active frame. Merely changing mode (or
        # only styling an atom) must not transmute other trajectory frames.
        merged_labels = [value if i in changed_labels else frame_labels[i] for i, value in enumerate(merged_labels)]
        merged_symbols = [value if i in changed_symbols else frame_symbols[i] for i, value in enumerate(merged_symbols)]
        updated = set_atom_identity_arrays_on_atoms(atoms, merged_labels, merged_symbols)
        warnings.extend(frame_warnings)
        return updated

    session.working_atoms = transform(session.working_atoms)
    session.original_atoms = transform(session.original_atoms)
    session.trajectory_frames = [transform(frame) for frame in session.trajectory_frames]
    session.original_frames = [transform(frame) for frame in session.original_frames]
    source_template = getattr(session.trajectory_source, "template_atoms", None)
    if source_template is not None:
        session.trajectory_source.template_atoms = transform(source_template)
    session.invalidate_trajectory_layout()
    session.refresh_trajectory_identity()
    return list(dict.fromkeys(warnings))


def switch_session_mode(
    session: EditorSession,
    *,
    viz_only: bool,
    labels=None,
    base_symbols=None,
    positions=None,
) -> List[str]:
    """Switch runtime capability while preserving the complete working state."""
    if session.is_relaxing:
        raise HTTPException(
            status_code=409,
            detail="Stop the active relaxation before changing View/Edit mode.",
        )

    if not viz_only and session.trajectory_source is not None:
        materialize_virtual_trajectory(session)

    warnings = []
    if labels is not None:
        warnings.extend(
            apply_identity_snapshot_to_session(session, labels, base_symbols)
        )

    if positions is not None:
        coordinates = np.asarray(positions, dtype=float)
        if coordinates.shape == (len(session.working_atoms), 3) and np.all(np.isfinite(coordinates)):
            session.working_atoms.set_positions(coordinates, apply_constraint=False)
            session.sync_current_frame()
        else:
            warnings.append(
                "Displayed coordinates did not match the active frame topology; "
                "the backend frame coordinates were preserved."
            )

    session.config["viz_only"] = bool(viz_only)
    if not viz_only:
        ensure_default_calculator(session.working_atoms)
        ensure_default_calculator(session.original_atoms)
        for frame in session.trajectory_frames:
            ensure_default_calculator(frame)
        for frame in session.original_frames:
            ensure_default_calculator(frame)
    return list(dict.fromkeys(warnings))


def validate_constraint_vector(values, name="Constraint vector"):
    try:
        vector = np.array(values, dtype=float)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"{name} must be three numeric values.") from exc
    if vector.shape != (3,) or not np.all(np.isfinite(vector)):
        raise HTTPException(status_code=400, detail=f"{name} must be three finite numeric values.")
    norm = float(np.linalg.norm(vector))
    if norm <= 1e-12:
        raise HTTPException(status_code=400, detail=f"{name} cannot be zero.")
    return (vector / norm).tolist()


def update_atom_constraints(atoms, indices, *, fix_atoms=None, directional_kind=None, vector=None):
    selected = sorted({int(i) for i in indices})
    if not selected:
        return atoms.copy()
    if selected[0] < 0 or selected[-1] >= len(atoms):
        raise HTTPException(status_code=400, detail="Constraint indices are out of range.")

    selected_set = set(selected)
    edit_directional = directional_kind is not None
    directional_kind = (directional_kind or "none").lower()
    if edit_directional and directional_kind not in {"none", "fixed_line", "fixed_plane"}:
        raise HTTPException(status_code=400, detail="Directional constraint must be none, fixed_line, or fixed_plane.")
    direction = validate_constraint_vector(vector, "FixedLine direction" if directional_kind == "fixed_line" else "FixedPlane normal") \
        if directional_kind in {"fixed_line", "fixed_plane"} else None

    remapped = []
    for constraint in atoms.constraints or []:
        indices_for_constraint = _constraint_indices(constraint, len(atoms))
        if isinstance(constraint, FixAtoms):
            remaining = [idx for idx in indices_for_constraint if idx not in selected_set] if fix_atoms is not None else indices_for_constraint
            if remaining:
                remapped.append(FixAtoms(indices=remaining))
        elif isinstance(constraint, FixedLine):
            remaining = [idx for idx in indices_for_constraint if idx not in selected_set] if edit_directional else indices_for_constraint
            if remaining:
                remapped.append(FixedLine(remaining, constraint.dir.tolist()))
        elif isinstance(constraint, FixedPlane):
            remaining = [idx for idx in indices_for_constraint if idx not in selected_set] if edit_directional else indices_for_constraint
            if remaining:
                remapped.append(FixedPlane(remaining, constraint.dir.tolist()))
        else:
            remapped.append(constraint)

    if fix_atoms is True:
        remapped.append(FixAtoms(indices=selected))
    if directional_kind == "fixed_line":
        remapped.append(FixedLine(selected, direction))
    elif directional_kind == "fixed_plane":
        remapped.append(FixedPlane(selected, direction))

    updated = atoms.copy()
    updated.set_constraint(remapped)
    if atoms.calc:
        updated.calc = copy_calculator(atoms.calc)
    return updated


def update_atom_constraints_where_present(
    atoms,
    indices,
    *,
    fix_atoms=None,
    directional_kind=None,
    vector=None,
):
    valid = indices_present_in_atoms(atoms, indices)
    if not valid:
        return atoms.copy()
    return update_atom_constraints(
        atoms,
        valid,
        fix_atoms=fix_atoms,
        directional_kind=directional_kind,
        vector=vector,
    )


def configure_repulsion_calculators(
    session: EditorSession,
    *,
    device=None,
    cpu_threads=None,
    cutoff_mode=None,
    cutoff_basis=None,
    cutoff_distance=None,
    cutoff_scale=None,
    pair_cutoffs=None,
    k_repulsion=None,
):
    configured = False
    frames = [session.working_atoms, *session.trajectory_frames, *session.original_frames]
    for atoms in frames:
        if is_vase_repulsion_calculator(atoms.calc):
            atoms.calc.configure(
                device=device,
                cpu_threads=cpu_threads,
                cutoff_mode=cutoff_mode,
                cutoff_basis=cutoff_basis,
                cutoff_distance=cutoff_distance,
                cutoff_scale=cutoff_scale,
                pair_cutoffs=pair_cutoffs,
                k_repulsion=k_repulsion,
            )
            configured = True
    if configured:
        scientific_content_changed(session, all_frames=True)
    return configured

def editor_build_version() -> str:
    label = os.environ.get("V_ASE_BUILD_LABEL", "")
    return label if re.fullmatch(r"\d+\.\d+\.\d+[a-z]", label) else __version__


@app.get("/")
async def get_index():
    with open(os.path.join(static_dir, "index.html"), "r", encoding="utf-8") as f:
        return HTMLResponse(f.read().replace("{{EDITOR_BUILD_VERSION}}", editor_build_version()))


@app.get("/license", include_in_schema=False)
async def get_license():
    try:
        content = v_ase_license_text()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return HTMLResponse(
        """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>v_ase license</title>
  <style>
    body { max-width: 920px; margin: 0 auto; padding: 40px 24px; color: #202523; background: #fff; font: 16px/1.55 system-ui, sans-serif; }
    h1 { margin: 0 0 8px; font-size: 28px; }
    p { margin: 0 0 28px; color: #4f5955; }
    a { color: #167c6b; }
    pre { overflow: auto; white-space: pre-wrap; font: 13px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace; }
  </style>
</head>
<body>
  <h1>v_ase</h1>
  <p>Licensed under AGPL-3.0-or-later. <a href="https://github.com/lgyEthan/v_ase">Get the corresponding source.</a></p>
  <pre>"""
        + html.escape(content)
        + """</pre>
</body>
</html>"""
    )


@app.get("/workspace")
async def get_workspace_index():
    with open(os.path.join(static_dir, "workspace.html"), "r", encoding="utf-8") as f:
        return HTMLResponse(f.read().replace("{{EDITOR_BUILD_VERSION}}", editor_build_version()))


def workspace_session_payload(session: EditorSession) -> Dict[str, Any]:
    return {
        "session_id": session.session_id,
        "title": str((session.config or {}).get("document_name") or "Untitled"),
        "empty": bool((session.config or {}).get("empty_workspace", False)),
        "viz_only": is_viz_only(session),
    }


@app.post("/api/workspace/adopt/{session_id}")
async def adopt_direct_document_workspace(session_id: str):
    """Add tabs around a live direct/notebook editor without reloading it."""
    session = get_session(session_id)
    with session.mode_transition_lock:
        existing = str((session.config or {}).get("workspace_id") or "")
        if existing:
            workspace = get_workspace(existing)
            if workspace.host_session_id != session_id:
                raise HTTPException(status_code=409, detail="Only the original document can adopt this workspace.")
        else:
            workspace = create_workspace(session)
    return {
        "workspace_id": workspace.workspace_id,
        "host_session_id": workspace.host_session_id,
        "documents": [workspace_session_payload(sessions[item])
                      for item in workspace.session_ids if item in sessions],
    }


@app.get("/api/workspace/{workspace_id}")
async def workspace_state(workspace_id: str):
    workspace = get_workspace(workspace_id)
    with workspace.lock:
        documents = [
            workspace_session_payload(sessions[session_id])
            for session_id in workspace.session_ids
            if session_id in sessions
        ]
    return {
        "workspace_id": workspace.workspace_id,
        "host_session_id": workspace.host_session_id,
        "documents": documents,
    }


@app.post("/api/workspace/{workspace_id}/sessions")
async def create_workspace_document(workspace_id: str, payload: Dict[str, Any] | None = None):
    workspace = get_workspace(workspace_id)
    source_session_id = (payload or {}).get("source_session_id")
    try:
        session = create_workspace_session(
            workspace,
            source_session_id=str(source_session_id) if source_session_id else None,
            copy_frame=(payload or {}).get("copy_frame"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return workspace_session_payload(session)


@app.post("/api/workspace/{workspace_id}/close")
async def close_workspace_window(workspace_id: str):
    """Release a native window's documents after its Save/Discard checks."""
    get_workspace(workspace_id)
    finalize_workspace(workspace_id, notify_host=False)
    return {"status": "closed", "workspace_id": workspace_id}


@app.post("/api/workspace/{workspace_id}/sessions/{session_id}/close")
async def close_workspace_document(workspace_id: str, session_id: str):
    workspace = get_workspace(workspace_id)
    with workspace.lock:
        if len(workspace.session_ids) <= 1:
            raise HTTPException(status_code=409, detail="A workspace must keep at least one document tab.")
        remove_workspace_session(workspace, session_id)
    return {"status": "closed", "session_id": session_id}


@app.post("/api/workspace/{workspace_id}/sessions/{session_id}/move")
async def move_workspace_document(workspace_id: str, session_id: str,
                                  payload: Dict[str, Any] | None = None):
    source = get_workspace(workspace_id)
    target_id = (payload or {}).get('target_workspace_id')
    try:
        target = move_workspace_session(source, session_id,
                                        get_workspace(str(target_id)) if target_id else None)
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return {"workspace_id": target.workspace_id, "session_id": session_id,
            "host_session_id": target.host_session_id,
            "source_documents": [workspace_session_payload(sessions[item])
                                 for item in source.session_ids if item in sessions]}


@app.post("/api/workspace/{workspace_id}/browser-close/{client_id}")
async def close_workspace_browser(workspace_id: str, client_id: str):
    get_workspace(workspace_id)
    normalized = str(client_id or "").strip()
    if not normalized or len(normalized) > 128:
        raise HTTPException(status_code=400, detail="Invalid workspace browser client identifier.")
    schedule_workspace_autoclose(
        workspace_id,
        closing_client_id=normalized,
    )
    return {"status": "scheduled"}


# Structure payloads hold several lists per atom. Declaring the response as a
# plain dict lets FastAPI write it with Pydantic's JSON writer instead of
# walking every value through jsonable_encoder (200k atoms: 7.6 s -> 0.2 s).
# The handlers still return ordinary dicts.
STRUCTURE_PAYLOAD = Dict[str, Any]


@app.get("/api/atoms/{session_id}", response_model=STRUCTURE_PAYLOAD)
async def get_atoms(session_id: str):
    session = get_session(session_id)
    return session_atoms_to_json(session)


def normalize_ai_command(payload: Dict[str, Any]) -> tuple[str, Any, float]:
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="AI command must be a JSON object.")
    method = str(payload.get("method") or "").strip()
    if method not in _AI_COMMAND_METHODS:
        supported = ", ".join(sorted(_AI_COMMAND_METHODS))
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported AI command method '{method}'. Supported methods: {supported}.",
        )
    params = payload.get("params", {})
    if method in {"schema", "query", "describe", "capabilities", "apply", "render", "export", "activate",
                  "ui", "closeDocument"} \
            and not isinstance(params, dict):
        raise HTTPException(
            status_code=400,
            detail=f"AI method '{method}' requires params to be a JSON object.",
        )
    try:
        timeout = float(
            payload.get("timeout_seconds", _AI_COMMAND_DEFAULT_TIMEOUT_SECONDS)
        )
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=400,
            detail="timeout_seconds must be a finite positive number.",
        )
    if not np.isfinite(timeout) or timeout <= 0:
        raise HTTPException(
            status_code=400,
            detail="timeout_seconds must be a finite positive number.",
        )
    return method, params, min(timeout, _AI_COMMAND_MAX_TIMEOUT_SECONDS)


async def wait_for_ai_browser_connection(
    *,
    session_id: str | None = None,
    session_prefix: str | None = None,
) -> None:
    deadline = asyncio.get_running_loop().time() + _AI_COMMAND_CONNECT_TIMEOUT_SECONDS
    while True:
        connected = (
            ws_manager.has_session_connection(session_id)
            if session_id is not None
            else ws_manager.has_connection_prefix(str(session_prefix))
        )
        if connected:
            return
        if asyncio.get_running_loop().time() >= deadline:
            scope = session_id or session_prefix or "requested session"
            raise HTTPException(
                status_code=409,
                detail=(
                    f"No live v_ase browser is connected for {scope}. "
                    "Open human_url and wait for the viewport to load before sending commands."
                ),
            )
        await asyncio.sleep(0.05)


async def dispatch_ai_browser_command(
    payload: Dict[str, Any],
    *,
    session_id: str | None = None,
    session_prefix: str | None = None,
) -> Dict[str, Any]:
    method, params, timeout = normalize_ai_command(payload)
    if method == "schema":
        try:
            schema = ai_schema_payload(params)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            "protocol": AI_PROTOCOL,
            "method": method,
            "result": schema,
        }
    await wait_for_ai_browser_connection(
        session_id=session_id,
        session_prefix=session_prefix,
    )
    try:
        connection = ws_manager.command_connection(session_id=session_id, session_prefix=session_prefix)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    command_id = str(uuid.uuid4())
    loop = asyncio.get_running_loop()
    waiter = loop.create_future()
    _ai_command_waiters[command_id] = waiter
    result_url = f"/api/ai/command-result/{command_id}"
    try:
        await connection.send_json({
            "type": "ai_command", "protocol": AI_PROTOCOL,
            "command_id": command_id, "method": method, "params": params,
            "result_url": result_url,
        })
        await asyncio.wait({waiter}, timeout=timeout)
        if not waiter.done():
            # The page gives up a command that still waits in line, and says so.
            # One that is nearly done may still answer.
            try:
                await connection.send_json({"type": "ai_command_cancel", "command_id": command_id})
            except Exception:
                pass  # The page is gone.
            await asyncio.wait({waiter}, timeout=_AI_COMMAND_CANCEL_SECONDS)
        if not waiter.done():
            reading = method in _AI_READING_METHODS
            raise HTTPException(
                status_code=504,
                detail=(
                    f"The live browser did not complete AI method '{method}' "
                    f"within {timeout:g} seconds."
                    + ("" if reading else " It may still be at work, and the document can change until it ends. "
                       "Describe the document before you repeat anything; that waits for the end of this command.")
                ),
                headers={"X-VAse-Code": "timeout", "X-VAse-Outcome": "not_applied" if reading else "unknown"},
            )
        browser_result = waiter.result()
    finally:
        _ai_command_waiters.pop(command_id, None)

    if not isinstance(browser_result, dict):
        raise HTTPException(status_code=502, detail="The browser returned an invalid command result.")
    if not browser_result.get("ok"):
        error = browser_result.get("error") or {}
        message = str(
            error.get("message")
            if isinstance(error, dict)
            else error
        ).strip() or f"AI method '{method}' failed in the live browser."
        if isinstance(error, dict) and error.get("plain"):
            # Callers of the HTTP bridge read a sentence here, as in earlier versions.
            raise HTTPException(status_code=422, detail=message, headers={
                "X-VAse-Code": str(error["code"]), "X-VAse-Outcome": str(error.get("outcome", "unknown"))})
        if isinstance(error, dict) and error.get("code"):
            raise HTTPException(status_code=422, detail={"message": message,
                "code": error["code"], "outcome": error.get("outcome", "unknown")})
        raise HTTPException(status_code=422, detail=message)
    return {
        "protocol": AI_PROTOCOL,
        "command_id": command_id,
        "method": method,
        "result": browser_result.get("result"),
    }


@app.get("/api/ai/schema")
async def ai_control_schema():
    return ai_schema_payload()


@app.post("/api/ai/validate-scene-patch")
async def validate_ai_scene_patch(payload: Dict[str, Any]):
    """Validate the direct browser mirror before it changes visual state."""
    from jsonschema import Draft202012Validator
    from .ai_scene_schema import scene_validation_schema
    errors = sorted(Draft202012Validator(scene_validation_schema(AI_CONTROL_SCHEMA)).iter_errors(payload),
                    key=lambda error: str(list(error.absolute_path)))
    if errors:
        error = errors[0]
        path = ".".join(map(str, error.absolute_path)) or "patch"
        raise HTTPException(status_code=422, detail=f"{path}: {error.message}")
    return {"valid": True}


@app.post("/api/ai/schema")
async def ai_control_schema_scoped(options: Dict[str, Any]):
    try:
        return ai_schema_payload(options)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/ai/command/session/{session_id}")
async def command_ai_document(
    session_id: str,
    payload: Dict[str, Any],
):
    get_session(session_id)
    return await dispatch_ai_browser_command(payload, session_id=session_id)


@app.post("/api/ai/command/workspace/{workspace_id}")
async def command_ai_workspace(
    workspace_id: str,
    payload: Dict[str, Any],
):
    get_workspace(workspace_id)
    return await dispatch_ai_browser_command(
        payload,
        session_prefix=f"workspace:{workspace_id}",
    )


@app.post("/api/ai/command-result/{command_id}")
async def complete_ai_browser_command(
    command_id: str,
    payload: Dict[str, Any],
):
    waiter = _ai_command_waiters.get(str(command_id))
    if waiter is None:
        raise HTTPException(
            status_code=404,
            detail="This AI command is unknown or no longer waiting for a result.",
        )
    if waiter.done():
        raise HTTPException(status_code=409, detail="This AI command already has a result.")
    if not isinstance(payload, dict) or not isinstance(payload.get("ok"), bool):
        raise HTTPException(
            status_code=400,
            detail="AI command result must contain a boolean ok field.",
        )
    waiter.set_result(payload)
    return {"status": "accepted", "command_id": command_id}


@app.get("/api/ai/skill")
async def ai_skill():
    path = Path(ai_skill_path())
    return Response(
        content=path.read_text(encoding="utf-8"),
        media_type="text/markdown; charset=utf-8",
    )


@app.get("/api/ai/state/{session_id}")
async def ai_semantic_state(session_id: str):
    session = get_session(session_id)
    workspace_revision = None
    workspace_id = str((session.config or {}).get("workspace_id") or "").strip()
    if workspace_id:
        try:
            workspace_revision = get_workspace(workspace_id).collaboration_revision
        except ValueError:
            workspace_revision = None
    data = session_update_to_json(session)
    labels = [str(value) for value in data.get("labels", data.get("symbols", []))]
    elements = [str(value) for value in data.get("chemical_symbols", [])]
    data["ai"] = {
        "protocol": AI_PROTOCOL,
        "units": {"length": "angstrom", "angle": "degree"},
        "document_name": str((session.config or {}).get("document_name") or "Untitled"),
        "mode": "view" if is_viz_only(session) else "edit",
        "frame": int(session.current_frame),
        "frame_count": int(session.frame_count),
        "label_counts": dict(Counter(labels)),
        "element_counts": dict(Counter(elements)),
        "browser_control": "window.v_aseAI",
        "collaboration_revision": int(session.collaboration_revision),
        "workspace_collaboration_revision": workspace_revision,
    }
    return data


def normalize_collaboration_event(
    session: EditorSession,
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    """Validate a compact browser-originated collaboration notification."""
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Collaboration event must be an object.")

    source = str(payload.get("source") or "human").strip().lower()
    if source not in {"human", "agent", "system"}:
        raise HTTPException(status_code=400, detail="Event source must be human, agent, or system.")
    event_type = str(payload.get("type") or "state.changed").strip()
    if event_type not in {"state.changed", "session.ready"}:
        raise HTTPException(status_code=400, detail="Unsupported collaboration event type.")

    raw_categories = payload.get("categories") or []
    if not isinstance(raw_categories, list):
        raise HTTPException(status_code=400, detail="Event categories must be an array.")
    categories = []
    for value in raw_categories[:16]:
        category = str(value).strip().lower()
        if category not in COLLABORATION_EVENT_CATEGORIES:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported collaboration category: {category}",
            )
        if category not in categories:
            categories.append(category)
    if not categories:
        categories = ["state"]

    raw_paths = payload.get("changed_paths") or payload.get("changedPaths") or []
    if not isinstance(raw_paths, list):
        raise HTTPException(status_code=400, detail="changed_paths must be an array.")
    changed_paths = []
    for value in raw_paths[:64]:
        path = str(value).strip()[:160]
        if path and path not in changed_paths:
            changed_paths.append(path)

    summary = str(payload.get("summary") or "Session state changed.").strip()
    summary = summary[:320] or "Session state changed."

    def bounded_int(key: str, fallback: int = 0) -> int:
        try:
            return max(0, int(payload.get(key, fallback)))
        except (TypeError, ValueError):
            return fallback

    return {
        "type": event_type,
        "source": source,
        "categories": categories,
        "changed_paths": changed_paths,
        "summary": summary,
        "document": str(
            payload.get("document")
            or (session.config or {}).get("document_name")
            or "Untitled"
        )[:240],
        "frame": bounded_int("frame", session.current_frame),
        "atom_count": bounded_int("atom_count", len(session.working_atoms)),
        "selection_count": bounded_int("selection_count"),
    }


@app.post("/api/ai/events/{session_id}")
async def publish_ai_collaboration_event(
    session_id: str,
    payload: Dict[str, Any],
):
    session = get_session(session_id)
    event = normalize_collaboration_event(session, payload)
    document_event = session.publish_collaboration_event(event)
    workspace_id = str((session.config or {}).get("workspace_id") or "").strip()
    if workspace_id:
        try:
            get_workspace(workspace_id).publish_collaboration_event(document_event)
        except ValueError:
            pass
    return document_event


@app.get("/api/ai/events/{session_id}")
async def poll_ai_collaboration_events(
    session_id: str,
    after: int = 0,
    timeout: float = 20.0,
):
    session = get_session(session_id)
    normalized_after = max(0, int(after))
    normalized_timeout = max(0.0, min(float(timeout), 30.0))
    return await poll_collaboration_source(
        session,
        normalized_after,
        normalized_timeout,
    )


async def poll_collaboration_source(
    source: Any,
    after_revision: int,
    timeout: float,
) -> Dict[str, Any]:
    """Wait without leaving a blocking worker behind during server shutdown."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while source.collaboration_revision <= after_revision:
        remaining = deadline - loop.time()
        if remaining <= 0:
            break
        await asyncio.sleep(min(0.1, remaining))
    return source.collaboration_events_after(after_revision, timeout=0)


@app.get("/api/ai/workspace-events/{workspace_id}")
async def poll_ai_workspace_collaboration_events(
    workspace_id: str,
    after: int = 0,
    timeout: float = 20.0,
):
    workspace = get_workspace(workspace_id)
    normalized_after = max(0, int(after))
    normalized_timeout = max(0.0, min(float(timeout), 30.0))
    return await poll_collaboration_source(
        workspace,
        normalized_after,
        normalized_timeout,
    )


@app.post("/api/mode/{session_id}")
async def update_session_mode(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    require_no_atom_addition(session, "changing View/Edit mode")
    require_no_registry_relaxation(session, "changing View/Edit mode")
    requested = payload.get("viz_only")
    if not isinstance(requested, bool):
        raise HTTPException(status_code=400, detail="viz_only must be true or false.")

    sync_session_frame_from_payload(session, payload)
    labels = payload.get("labels")
    base_symbols = payload.get("chemical_symbols")
    positions = payload.get("positions")
    if labels is not None:
        # Normalize before materialization. Different-topology trajectories are
        # merged by stable atom index instead of rejecting the mode transition.
        normalized_identity_snapshot_for_atoms(
            session.working_atoms,
            labels,
            base_symbols,
        )
    if positions is not None:
        coordinates = np.asarray(positions, dtype=float)
        if coordinates.ndim != 2 or coordinates.shape[1:] != (3,) or not np.all(np.isfinite(coordinates)):
            positions = None

    def switch():
        with session.mode_transition_lock:
            warnings = switch_session_mode(
                session,
                viz_only=requested,
                labels=labels,
                base_symbols=base_symbols,
                positions=positions,
            )
            data = session_update_to_json(session)
            if warnings:
                data["mode_transition_warnings"] = warnings
            return data

    return await asyncio.to_thread(switch)


def _packed_response(array: np.ndarray, headers: dict[str, str]) -> Response:
    """Expose an owned contiguous snapshot without an additional bytes copy."""
    # A byte view makes Content-Length independent of the array's shape and
    # element size. Zero-length dimensions cannot be cast by memoryview.
    payload = memoryview(array).cast("B").toreadonly() if array.size else b""
    try:
        return Response(content=payload, media_type="application/octet-stream", headers=headers)
    except AttributeError:
        # Older Starlette tries to encode memoryviews as text.
        if not isinstance(payload, memoryview):
            raise
        return Response(content=bytes(payload), media_type="application/octet-stream", headers=headers)


@app.get("/api/trajectory/positions/{session_id}")
async def get_trajectory_positions(session_id: str, precision: str = "float32"):
    session = get_session(session_id)
    if precision not in {"float32", "float64"}:
        raise HTTPException(status_code=400, detail="Position precision must be float32 or float64.")
    array = await asyncio.to_thread(trajectory_position_array, session, dtype=np.dtype(precision))
    if array is None:
        raise HTTPException(status_code=404, detail="Trajectory position cache is not available for this session.")
    return _packed_response(
        array,
        headers={
            "X-V-Ase-Frames": str(array.shape[0]),
            "X-V-Ase-Atoms": str(array.shape[1]),
            "X-V-Ase-Dtype": precision,
        },
    )


def loaded_trajectory_frames(session: EditorSession):
    source = session.trajectory_source
    if source is not None:
        return (source.read_atoms(index) for index in range(session.frame_count))
    return tuple(session.working_atoms if index == session.current_frame else frame
                 for index, frame in enumerate(session.trajectory_frames))


@app.get("/api/trajectory/overlay-availability/{session_id}")
async def get_trajectory_overlay_availability(session_id: str):
    session = get_session(session_id)
    try:
        return await asyncio.to_thread(trajectory_overlay_availability, loaded_trajectory_frames(session))
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/trajectory/energy/{session_id}")
async def get_trajectory_energy(session_id: str, neb_images: int | None = None, neb_mic: bool = True):
    session = get_session(session_id)
    if neb_images is not None and neb_images != 0 and not 2 <= neb_images <= session.frame_count:
        raise HTTPException(status_code=400, detail="Choose all frames or a band of at least two loaded frames.")
    try:
        return await asyncio.to_thread(
            trajectory_energy_series, loaded_trajectory_frames(session), neb_images=neb_images, neb_mic=neb_mic
        )
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"Could not read saved trajectory energies: {exc}") from exc


@app.post("/api/trajectory/match/{session_id}")
async def match_loaded_trajectory(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    require_editable(session, "Matching trajectory indices")
    if session.is_relaxing or session.relaxation_mode_active:
        raise HTTPException(status_code=409, detail="Finish the relaxation before matching atom indices.")
    revision = session.scientific_content_identity()
    original_frames = session.trajectory_frames
    try:
        frames = await asyncio.to_thread(
            match_trajectory_indices, tuple(loaded_trajectory_frames(session)), payload.get("mode", "mic")
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    require_editable(session, "Matching trajectory indices")
    if session.is_relaxing or session.relaxation_mode_active:
        raise HTTPException(status_code=409, detail="The trajectory began relaxing while matching.")
    if (session.trajectory_frames is not original_frames
            or session.scientific_content_identity() != revision):
        raise HTTPException(status_code=409, detail="The trajectory changed while matching. Try again.")
    session.push_history(include_trajectory=True)
    session.trajectory_frames = frames
    refresh_working_frame(session)
    session.invalidate_trajectory_layout()
    session.refresh_trajectory_identity()
    scientific_content_changed(session, all_frames=True)
    return session_update_to_json(session)


@app.post("/api/trajectory/duplicate/{session_id}")
async def duplicate_trajectory_frame(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    require_editable(session, "Duplicating a trajectory frame")
    if session.is_relaxing:
        raise HTTPException(status_code=409, detail="Finish the relaxation before duplicating a frame.")
    placement = payload.get("placement", "next")
    if placement not in ("next", "end"):
        raise HTTPException(status_code=400, detail="Choose the next frame or the end of the trajectory.")
    sync_session_frame_from_payload(session, payload)
    if not len(session.working_atoms):
        raise HTTPException(status_code=400, detail="Load or build a structure before adding a frame.")
    copy = session._copy_atoms(session.working_atoms)
    if payload.get("positions") is not None:
        try:
            displayed_positions = np.asarray(payload["positions"], dtype=float)
            if displayed_positions.shape != copy.positions.shape or not np.isfinite(displayed_positions).all():
                raise ValueError
        except (ValueError, TypeError, OverflowError) as exc:
            raise HTTPException(status_code=400, detail="The displayed frame does not match the loaded atoms.") from exc
        if not np.array_equal(displayed_positions, copy.positions):
            copy.set_positions(displayed_positions, apply_constraint=False)
            discard_stored_results(copy)
            if isinstance(copy.calc, SinglePointCalculator):
                copy.calc = None
    if session.relaxation_mode_active:
        # Finish the stopped run on its source frame before activating an
        # independent trajectory frame. Keep its last committed geometry.
        from .relax import exit_relaxation
        await exit_relaxation(session, keep=True)
    index = session.frame_count if placement == "end" else session.current_frame + 1
    session.push_history(include_trajectory=True, include_original=True, include_volumetric=True)
    session.sync_current_frame()
    _rebind_fields(session, {i: i + int(i >= index) for i in range(session.frame_count)})
    overlays.reindex(session, index, insert=True)
    session.trajectory_frames.insert(index, copy)
    session.original_frames.insert(index, session._copy_atoms(copy))
    session.set_frame(index)
    session.invalidate_trajectory_layout()
    session.refresh_trajectory_identity()
    scientific_content_changed(session, all_frames=True)
    return session_update_to_json(session)


def _frame_edit_range(session, payload, action):
    require_editable(session, action)
    if session.is_relaxing or session.relaxation_mode_active:
        raise HTTPException(409, "Finish the relaxation before editing the timeline.")
    if session.trajectory_source is not None:
        raise HTTPException(409, "Load the source frames in Edit mode before editing the timeline.")
    index = payload.get("frame_index", session.current_frame)
    start = payload.get("start", index)
    end = payload.get("end", start)
    if (not all(type(value) is int for value in (index, start, end))
            or not 0 <= start <= end < session.frame_count or not 0 <= index < session.frame_count):
        raise HTTPException(400, "Choose a valid, increasing range of source frames.")
    if payload.get("frame_count", session.frame_count) != session.frame_count:
        raise HTTPException(409, "The timeline changed. Select the range again.")
    return start, end


def _rebind_fields(session, mapping):
    # Preserve original source_frame provenance. Global fields stay global.
    def remap(fields):
        updated = []
        for field in fields:
            old = bindings.get(field.dataset_id)
            if old is None:
                updated.append(field)
            elif old in mapping:
                updated.append(replace_dataclass(field, metadata={
                    **field.metadata, "trajectory_frame": mapping[old]
                }))
        return updated
    all_fields = session.volumetric_datasets + session.original_volumetric_datasets
    bindings = dict(zip((d.dataset_id for d in all_fields),
                        volumetric_frame_assignments([d.metadata for d in all_fields])))
    session.volumetric_datasets = remap(session.volumetric_datasets)
    session.original_volumetric_datasets = remap(session.original_volumetric_datasets)


def _commit_frame_edit(session, frames, originals, indices, active):
    # Every generated image inherits the left endpoint's overlay assignment.
    previous = session.structure_overlays
    assignments = {str(j): previous[str(i)] for j, i in enumerate(indices) if str(i) in previous}
    session.push_history(include_trajectory=True, include_original=True, include_volumetric=True)
    # The first occurrence is the original frame, followed by any new images.
    mapping = {}
    for j, i in enumerate(indices):
        mapping.setdefault(i, j)
    _rebind_fields(session, mapping)
    session.structure_overlays = assignments
    session.trajectory_frames = frames
    session.original_frames = originals
    session.set_frame(active)
    session.original_atoms = session._copy_atoms(originals[active])
    session.invalidate_trajectory_layout()
    session.refresh_trajectory_identity()
    scientific_content_changed(session, all_frames=True)
    return session_update_to_json(session)


@app.post("/api/trajectory/delete-frame/{session_id}")
async def delete_trajectory_frame(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    start, end = _frame_edit_range(session, payload, "Deleting trajectory frames")
    keep = [i for i in range(session.frame_count) if not start <= i <= end]
    if not keep:
        raise HTTPException(400, "Keep at least one structure in the document.")
    frames = loaded_trajectory_frames(session)
    index = payload.get("frame_index", session.current_frame)
    active = keep.index(index) if index in keep else min(start, len(keep)-1)
    return _commit_frame_edit(session, [frames[i] for i in keep],
                              [session.original_frames[i] for i in keep], keep, active)


@app.post("/api/trajectory/interpolate/{session_id}")
async def interpolate_trajectory_frames(session_id: str, payload: Dict[str, Any]):
    from .trajectory_tools import interpolated_segments
    session = get_session(session_id)
    start, end = _frame_edit_range(session, payload, "Interpolating trajectory frames")
    source = session.trajectory_frames
    revision = session.scientific_content_identity()
    current = session.current_frame
    frames = loaded_trajectory_frames(session)
    try:
        segments = await asyncio.to_thread(
            interpolated_segments, frames, start, end, payload.get("images", 5),
            mic=payload.get("mic", False), constraints=payload.get("apply_constraint"))
    except (ValueError, IndexError, RuntimeError, np.linalg.LinAlgError) as exc:
        raise HTTPException(400, str(exc)) from exc
    _frame_edit_range(session, payload, "Interpolating trajectory frames")
    if (session.trajectory_frames is not source or session.current_frame != current
            or session.scientific_content_identity() != revision):
        raise HTTPException(409, "The trajectory changed during interpolation. Try again.")
    new, originals, indices = [], [], []
    for i, atom in enumerate(frames):
        new.append(session._copy_atoms(atom) if i == current else atom)
        originals.append(session.original_frames[i])
        indices.append(i)
        if start <= i < end:
            for image in segments[i-start]:
                session._ensure_session_calculator(image)
                new.append(image)
                originals.append(session._copy_atoms(image))
                indices.append(i)
    return _commit_frame_edit(session, new, originals, indices, start)


def trajectory_appearance_frame(session, payload):
    index = payload.get("frame_index", session.current_frame)
    if type(index) is not int or not 0 <= index < session.frame_count:
        raise HTTPException(status_code=400, detail="The requested frame is outside the trajectory.")
    return index


def trajectory_appearance_inputs(session, payload):
    from .trajectory_labels import effective_labels

    index = trajectory_appearance_frame(session, payload)
    frames = list(loaded_trajectory_frames(session))
    if session.trajectory_source is not None:
        frames[session.current_frame] = session.working_atoms
    return index, frames, effective_labels(frames, payload.get("view_identity_overrides"))


@app.post("/api/trajectory/appearance-scope/{session_id}")
async def get_trajectory_appearance_scope(session_id: str, payload: Dict[str, Any]):
    from .trajectory_labels import appearance_scope_reason

    session = get_session(session_id)

    def assess():
        source = session.trajectory_source
        current = session.current_frame
        working = session.working_atoms
        if source is not None and not payload.get("view_identity_overrides"):
            index = trajectory_appearance_frame(session, payload)
            count = session.frame_count
            reference = working if index == current else source.read_atoms(index)
            reference_labels = atom_labels(reference)
            frames = (working if i == current else source.read_atoms(i) for i in range(count))
            frames_and_labels = ((frame, atom_labels(frame)) for frame in frames)
        else:
            index, frames, labels = trajectory_appearance_inputs(session, payload)
            reference, reference_labels = frames[index], labels[index]
            frames_and_labels = zip(frames, labels)
        indices = edit_atom_indices(payload.get("indices", []), len(reference))
        reason = appearance_scope_reason(reference, reference_labels, frames_and_labels, indices, index)
        return {"all_frames": reason is None, "reason": reason}

    return await asyncio.to_thread(assess)


@app.post("/api/trajectory/labels/{session_id}")
async def update_trajectory_labels(session_id: str, payload: Dict[str, Any]):
    from .trajectory_labels import appearance_scope_reason

    session = get_session(session_id)
    require_no_atom_addition(session, "changing labels")
    require_no_registry_relaxation(session, "changing labels")
    if session.is_relaxing or session.relaxation_mode_active:
        raise HTTPException(status_code=409, detail="Finish the relaxation before changing trajectory labels.")
    current, frames, labels = trajectory_appearance_inputs(session, payload)
    original_labels = [atom_labels(frame) for frame in frames]
    rename = payload.get("rename")
    appearance_indices = []
    if rename is not None:
        if not isinstance(rename, dict):
            raise HTTPException(status_code=400, detail="Supply source and target label names.")
        source = normalize_atom_type_label(rename.get("source", ""))
        target = normalize_atom_type_label(rename.get("target", ""))
        if not source or not target:
            raise HTTPException(status_code=400, detail="Supply source and target label names.")
        labels = [[target if name == source else name for name in frame] for frame in labels]
    else:
        scope = edit_frame_scope(payload)
        try:
            assignments = {int(index): normalize_atom_type_label(label)
                           for index, label in payload.get("assignments", {}).items()}
        except (AttributeError, TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail="Invalid selected label assignments.") from exc
        indices = edit_atom_indices(list(assignments), len(frames[current]))
        if not assignments or any(not label for label in assignments.values()):
            raise HTTPException(status_code=400, detail="Assign a nonempty label to each selected atom.")
        if scope == "all":
            reason = appearance_scope_reason(frames[current], labels[current], zip(frames, labels), indices, current)
            if reason is not None:
                raise HTTPException(status_code=409, detail=reason)
        appearance_indices = edit_atom_indices(payload.get("label_appearance_indices", []), len(frames[current]))
        if set(appearance_indices) - set(indices):
            raise HTTPException(status_code=400, detail="Label appearance can only change for assigned atoms.")
        for frame in labels if scope == "all" else [labels[current]]:
            for index, label in assignments.items():
                frame[index] = label

    changed_frames = []
    for index, (frame, new, old) in enumerate(zip(frames, labels, original_labels)):
        updated = frame if new == old else set_atom_identity_arrays_on_atoms(frame, new)
        if appearance_indices and (scope == "all" or index == current):
            if updated is frame:
                updated = session._copy_atoms(frame)
            mask = np.array(frame.arrays.get(LABEL_APPEARANCE_ARRAY, np.zeros(len(frame))), dtype=bool)
            mask[appearance_indices] = True
            updated.set_array(LABEL_APPEARANCE_ARRAY, mask)
        changed_frames.append(updated)
    if all(new is old for new, old in zip(changed_frames, frames)):
        return {**session_update_to_json(session), "history_unchanged": True}
    if session.trajectory_source is not None:
        session.original_frames = [session._copy_atoms(frame) for frame in frames]
        session.release_trajectory_source()
        session.trajectory_frames = list(frames)
    sync_session_frame_from_payload(session, {"frame_index": current})
    session.push_history(include_trajectory=True, appearance_only=True)
    session.trajectory_frames = changed_frames
    refresh_working_frame(session)
    session.invalidate_trajectory_layout()
    session.refresh_trajectory_identity()
    scientific_content_changed(session, all_frames=True)
    return session_update_to_json(session)


@app.get("/api/frame/positions/{session_id}/{frame_index}")
async def get_frame_positions(session_id: str, frame_index: int, precision: str = "float32"):
    session = get_session(session_id)
    if precision not in {"float32", "float64"}:
        raise HTTPException(status_code=400, detail="Position precision must be float32 or float64.")
    if session.trajectory_source is None:
        raise HTTPException(status_code=404, detail="Virtual trajectory positions are not available for this session.")
    try:
        frame_atoms = await asyncio.to_thread(session.set_frame, frame_index)
    except (IndexError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    positions = frame_atoms.positions
    cell = np.asarray(frame_atoms.cell.array, dtype=float)
    pbc = np.asarray(frame_atoms.pbc, dtype=bool)
    return Response(
        content=np.asarray(positions, dtype=np.dtype(precision)).tobytes(order="C"),
        media_type="application/octet-stream",
        headers={
            "X-V-Ase-Frame": str(frame_index),
            "X-V-Ase-Frames": str(session.frame_count),
            "X-V-Ase-Atoms": str(len(session.working_atoms)),
            "X-V-Ase-Dtype": precision,
            "X-V-Ase-Cell": json.dumps(cell.tolist(), separators=(",", ":")),
            "X-V-Ase-Cell-Origin": json.dumps(np.asarray(frame_atoms.get_celldisp()).reshape(3).tolist()),
            "X-V-Ase-Pbc": json.dumps(pbc.tolist(), separators=(",", ":")),
            "X-V-Ase-Length-Unit": json.dumps(frame_atoms.info.get("v_ase_position_unit", "angstrom")),
        },
    )


def _uploaded_format_hint(filename: str, explicit_format: str | None) -> str | None:
    return infer_input_format(filename, explicit_format)


def _selected_frame_indices(index: str | int | slice | None, frame_count: int) -> list[int]:
    parsed = string2index(":") if index is None else string2index(index) if isinstance(index, str) else index
    available = range(frame_count)
    if isinstance(parsed, slice):
        return list(available[parsed])
    if isinstance(parsed, int):
        try:
            return [available[parsed]]
        except IndexError as exc:
            raise ValueError(f"Frame index {parsed} is out of range") from exc
    return list(available)


def _validated_uploaded_filename(filename: str) -> str:
    display_name = Path(filename).name.strip()
    if not display_name or display_name in {".", ".."}:
        raise HTTPException(status_code=400, detail="The selected file has no valid filename.")
    return display_name


def _session_launch_directory(session: EditorSession) -> Path:
    configured = (session.config or {}).get("launch_directory") or os.getcwd()
    # Only the desktop's native directory picker writes this setting.
    choice = os.environ.get("V_ASE_FOLDER_FILE")
    if choice:
        try:
            configured = json.loads(Path(choice).read_text(encoding="utf-8"))
            if not isinstance(configured, str) or not Path(configured).is_absolute():
                raise ValueError
        except (ValueError, OSError) as exc:
            raise HTTPException(status_code=409, detail="Choose Help > Choose AI files folder… in the app.") from exc
    try:
        root = Path(configured).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise HTTPException(
            status_code=400,
            detail="The terminal launch directory is no longer available.",
        ) from exc
    if not root.is_dir():
        raise HTTPException(
            status_code=400,
            detail="The terminal launch location is not a directory.",
        )
    return root


def _resolve_launch_path(
    session: EditorSession,
    relative_path: str,
    *,
    require_file: bool = False,
    require_directory: bool = False,
) -> Path:
    root = _session_launch_directory(session)
    raw_path = str(relative_path or "")
    candidate_path = Path(raw_path)
    if candidate_path.is_absolute() or "\x00" in raw_path:
        raise HTTPException(
            status_code=403,
            detail="Choose a file or folder from the listing and use its path relative to the terminal launch directory.",
        )
    try:
        candidate = (root / candidate_path).resolve()
        candidate.relative_to(root)
        if not candidate.exists():
            raise HTTPException(status_code=404, detail="File not found.")
        candidate = candidate.resolve(strict=True)
        candidate.relative_to(root)
    except (OSError, RuntimeError, ValueError) as exc:
        raise HTTPException(
            status_code=403,
            detail="The requested path is unavailable or outside the terminal launch directory.",
        ) from exc
    if require_file and not candidate.is_file():
        raise HTTPException(status_code=400, detail="The selected path is not a file.")
    if require_directory and not candidate.is_dir():
        raise HTTPException(status_code=400, detail="The selected path is not a directory.")
    return candidate


def _validate_launch_file_size(source_path: Path) -> None:
    try:
        size = source_path.stat().st_size
    except OSError as exc:
        raise HTTPException(
            status_code=400,
            detail="The selected file is no longer available.",
        ) from exc
    if size > MAX_UPLOADED_STRUCTURE_BYTES:
        raise HTTPException(status_code=413, detail="The selected structure file is too large.")
    if size == 0:
        raise HTTPException(status_code=400, detail="The selected structure file is empty.")


if FASTAPI_AVAILABLE:
    from .agent_files import install as install_agent_files
    install_agent_files(app, _resolve_launch_path, MAX_UPLOADED_VIDEO_BYTES)


@app.get("/api/files/{session_id}")
async def browse_launch_directory(session_id: str, directory: str = ""):
    """List files below the directory where v_ase was launched."""
    session = get_session(session_id)
    root = _session_launch_directory(session)
    current = _resolve_launch_path(session, directory, require_directory=True)
    relative_current = current.relative_to(root)
    entries = []
    truncated = False
    try:
        children = sorted(
            current.iterdir(),
            key=lambda path: (not path.is_dir(), path.name.casefold()),
        )
    except OSError as exc:
        raise HTTPException(
            status_code=403,
            detail=f"Could not read {current.name or current}: {exc}",
        ) from exc

    for child in children:
        if child.name.startswith("."):
            continue
        try:
            resolved = child.resolve(strict=True)
            resolved.relative_to(root)
        except (OSError, RuntimeError, ValueError):
            continue
        if not (resolved.is_dir() or resolved.is_file()):
            continue
        if len(entries) >= MAX_LAUNCH_DIRECTORY_ENTRIES:
            truncated = True
            break
        relative = child.relative_to(root).as_posix()
        item = {
            "name": child.name,
            "path": relative,
            "kind": "directory" if resolved.is_dir() else "file",
        }
        if resolved.is_file():
            try:
                item["size"] = resolved.stat().st_size
            except OSError:
                item["size"] = 0
        entries.append(item)

    relative_text = "" if relative_current == Path(".") else relative_current.as_posix()
    if not relative_text:
        parent = None
    else:
        parent_path = relative_current.parent
        parent = "" if parent_path == Path(".") else parent_path.as_posix()
    return {
        "root": str(root),
        "directory": relative_text,
        "parent": parent,
        "entries": entries,
        "truncated": truncated,
    }


async def _stream_uploaded_file(request: Request, display_name: str) -> str:
    try:
        content_length = int(request.headers.get("content-length", "0") or 0)
    except ValueError:
        content_length = 0
    if content_length > MAX_UPLOADED_STRUCTURE_BYTES:
        raise HTTPException(status_code=413, detail="The selected structure file is too large.")

    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=Path(display_name).suffix)
    tmp_path = tmp.name
    total = 0
    try:
        async for chunk in request.stream():
            if not chunk:
                continue
            total += len(chunk)
            if total > MAX_UPLOADED_STRUCTURE_BYTES:
                raise HTTPException(status_code=413, detail="The selected structure file is too large.")
            tmp.write(chunk)
        tmp.close()
        if total == 0:
            raise HTTPException(status_code=400, detail="The selected structure file is empty.")
        return tmp_path
    except Exception:
        if not tmp.closed:
            tmp.close()
        _remove_temporary_file(tmp_path)
        raise


async def _replace_session_from_file(
    session: EditorSession,
    source_path: Path,
    display_name: str,
    input_format: str | None,
    index: str,
    *,
    source_is_temporary: bool,
    volumetric_precision: str = "float32",
    runtime_mode: str | None = None,
    structure_only: bool = False,
) -> tuple[Dict[str, Any], bool]:
    from .io import (
        read_fast_lammps_dump,
        read_indexed_trajectory,
        read_structure_frames,
        resolve_input_format,
    )

    requested_mode = None
    if not structure_only and runtime_mode is not None and str(runtime_mode).strip():
        requested_mode = str(runtime_mode).strip().lower()
        if requested_mode not in {"view", "edit"}:
            raise HTTPException(
                status_code=400,
                detail="runtime_mode must be 'view' or 'edit'.",
            )
    view_import = is_viz_only(session) if requested_mode is None else requested_mode == "view"

    def install_frames(frames, **options):
        session.cleanup_temporary_files()
        session.config["viz_only"] = view_import
        if structure_only:
            guest, name = session.commensurate_guest_atoms, session.commensurate_guest_name
            options["volumetric_datasets"] = session.volumetric_datasets
            options["initial_design_settings"] = session.config.get("initial_design_settings")
        replace_session_frames(session, frames, **options)
        if structure_only:
            session.commensurate_guest_atoms, session.commensurate_guest_name = guest, name

    suffix = Path(display_name).suffix
    format_hint = _uploaded_format_hint(display_name, input_format)
    resolved_format = resolve_input_format(format_hint)
    volumetric_format = resolve_volumetric_format(
        Path(display_name),
        format_hint or resolved_format,
    )
    is_vase_project = (
        suffix.lower() == ".vase"
        or resolved_format == "vase-project"
    )
    is_html_project = (
        suffix.lower() in {".html", ".htm"}
        or resolved_format == "vase-html-project"
    )
    is_project = is_vase_project or is_html_project
    is_lammps_dump = (
        resolved_format == "lammps-dump-text"
        or (format_hint is None and suffix.lower() in {".lammpstrj", ".dump"})
    )
    units = lammps_units_from_format(format_hint)
    dump_options = {"units": units} if units is not None else {}
    project = None
    keep_source = False

    if is_project:
        project_reader = read_project_html if is_html_project else read_project_archive
        project = await asyncio.to_thread(project_reader, source_path)
        if structure_only:
            selected = _selected_frame_indices(index, len(project.frames))
            if not selected:
                raise ValueError("The selected frame range is empty.")
            install_frames([project.frames[frame] for frame in selected])
            loaded_kind = "trajectory" if len(selected) > 1 else "structure"
            project = None
        else:
            session.cleanup_temporary_files()
            replace_session_from_project(session, project)
            loaded_kind = "project"
    elif volumetric_format:
        datasets = await asyncio.to_thread(
            read_volumetric_file,
            source_path,
            format_hint or volumetric_format,
            normalize_volumetric_precision(volumetric_precision),
            source_name=display_name,
        )
        frames = volumetric_structure_frames(datasets)
        install_frames(frames, volumetric_datasets=datasets)
        loaded_kind = "structure" if structure_only else "volumetric"
    elif view_import and is_lammps_dump:
        try:
            fast = await asyncio.to_thread(read_fast_lammps_dump, source_path, index, **dump_options)
            install_frames(
                [fast.atoms],
                trajectory_source=fast.trajectory,
                current_frame=fast.initial_frame,
            )
            if source_is_temporary:
                source_text = str(source_path)
                session.temporary_files.add(source_text)
                keep_source = True
        except ValueError:
            frames = await asyncio.to_thread(
                read_structure_frames, source_path, index, format_hint
            )
            install_frames(frames)
        loaded_kind = "trajectory" if session.frame_count > 1 else "structure"
    elif view_import:
        try:
            indexed = await asyncio.to_thread(
                read_indexed_trajectory,
                source_path,
                index,
                format_hint,
            )
        except ValueError as exc:
            LOGGER.info(
                "Indexed trajectory loading is unavailable for %s; "
                "falling back to the general ASE reader: %s",
                display_name,
                exc,
            )
            indexed = None
        if indexed is None:
            frames = await asyncio.to_thread(
                read_structure_frames, source_path, index, format_hint
            )
            install_frames(frames)
        else:
            install_frames(
                [indexed.atoms],
                trajectory_source=indexed.trajectory,
                current_frame=indexed.initial_frame,
            )
            if source_is_temporary:
                source_text = str(source_path)
                session.temporary_files.add(source_text)
                keep_source = True
        loaded_kind = "trajectory" if session.frame_count > 1 else "structure"
    else:
        frames = await asyncio.to_thread(
            read_structure_frames, source_path, index, format_hint
        )
        install_frames(frames)
        loaded_kind = "trajectory" if session.frame_count > 1 else "structure"

    if requested_mode is not None:
        switch_session_mode(session, viz_only=requested_mode == "view")
    session.config["empty_workspace"] = False
    if not structure_only:
        session.config["document_name"] = display_name
    data = session_atoms_to_json(session)
    data["loaded_file"] = {
        "filename": display_name,
        "kind": loaded_kind,
        "format": volumetric_format or resolved_format or (
            "vase-html-project" if is_html_project
            else "vase-project" if is_vase_project
            else "auto"
        ),
    }
    if project is not None:
        data["project"] = {
            "schema": project.manifest.get("schema"),
            "settings": project.settings,
        }
    return data, keep_source


def _volumetric_matches_original_structure(
    session: EditorSession,
    dataset,
) -> bool:
    original_cell = np.asarray(session.original_atoms.cell.array, dtype=float)
    original_pbc = np.asarray(session.original_atoms.pbc, dtype=bool)
    return (
        abs(float(np.linalg.det(original_cell))) > 1e-12
        and np.allclose(
            dataset.cell,
            original_cell,
            rtol=GRID_GEOMETRY_RTOL,
            atol=GRID_GEOMETRY_ATOL,
        )
        and np.array_equal(dataset.pbc, original_pbc)
    )


async def _append_session_from_file(
    session: EditorSession,
    source_path: Path,
    display_name: str,
    input_format: str | None,
    index: str,
    volumetric_precision: str = "float32",
    volume_options: dict | None = None,
) -> Dict[str, Any]:
    from .io import read_fast_lammps_dump, read_structure_frames, resolve_input_format

    suffix = Path(display_name).suffix
    was_empty = bool((session.config or {}).get("empty_workspace", False)) and len(session.working_atoms) == 0
    format_hint = _uploaded_format_hint(display_name, input_format)
    resolved_format = resolve_input_format(format_hint)
    volumetric_format = resolve_volumetric_format(
        Path(display_name),
        format_hint or resolved_format,
    )
    is_vase_project = (
        suffix.lower() == ".vase"
        or resolved_format == "vase-project"
    )
    is_html_project = (
        suffix.lower() in {".html", ".htm"}
        or resolved_format == "vase-html-project"
    )
    is_project = is_vase_project or is_html_project
    is_lammps_dump = (
        resolved_format == "lammps-dump-text"
        or (format_hint is None and suffix.lower() in {".lammpstrj", ".dump"})
    )

    units = lammps_units_from_format(format_hint)
    dump_options = {"units": units} if units is not None else {}

    if volume_options is not None:
        if not volumetric_format:
            raise ValueError("Choose a supported volumetric format.")
        is_project = False
    if is_project:
        project_reader = read_project_html if is_html_project else read_project_archive
        project = await asyncio.to_thread(project_reader, source_path)
        selected_indices = _selected_frame_indices(index, len(project.frames))
        frames = [project.frames[frame_index] for frame_index in selected_indices]
        source_kind = "project"
    elif volumetric_format:
        datasets = await asyncio.to_thread(
            read_volumetric_file,
            source_path,
            format_hint or volumetric_format,
            normalize_volumetric_precision(volumetric_precision),
            source_name=display_name,
        )
        if volume_options is not None:
            datasets = await asyncio.to_thread(prepare_import, datasets, volume_options, display_name)
        with session.mode_transition_lock:
            if was_empty:
                frames = volumetric_structure_frames(datasets)
                replace_session_frames(
                    session,
                    frames,
                    volumetric_datasets=datasets,
                )
                session.config["document_name"] = display_name
                session.config["empty_workspace"] = False
            else:
                offsets = volumetric_frame_assignments([dataset.metadata for dataset in datasets])
                target_frames = [session.current_frame + (offset or 0) for offset in offsets]
                if max(target_frames) >= session.frame_count:
                    raise ValueError(
                        "The fields require more trajectory frames than remain in this document. "
                        "Open the field file separately or select an earlier starting frame."
                    )
                reference_frames = {
                    index: _stored_atom_property_frame_atoms(session, index)
                    for index in set(target_frames)
                }
                for i, (dataset, target_frame) in enumerate(zip(datasets, target_frames)):
                    reference = reference_frames[target_frame]
                    reference_cell = np.asarray(reference.cell.array, dtype=float)
                    reference_pbc = np.asarray(reference.pbc, dtype=bool)
                    if dataset.metadata.get("pbc_source") == "assumed_nonperiodic":
                        atoms = dataset.atoms.copy() if dataset.atoms is not None else None
                        if atoms is not None:
                            atoms.set_pbc(reference_pbc)
                        dataset = replace_dataclass(
                            dataset,
                            pbc=reference_pbc,
                            atoms=atoms,
                            metadata={**dataset.metadata, "pbc_source": "attached_structure"},
                        )
                    if (
                        abs(float(np.linalg.det(reference_cell))) <= 1e-12
                        or not np.allclose(dataset.cell, reference_cell,
                                           rtol=GRID_GEOMETRY_RTOL, atol=GRID_GEOMETRY_ATOL)
                        or not np.array_equal(dataset.pbc, reference_pbc)
                    ):
                        raise ValueError(
                            f"Added volumetric data must use the unit cell and periodic "
                            f"boundary conditions of trajectory frame {target_frame + 1}."
                        )
                    if session.frame_count > 1:
                        dataset.metadata["trajectory_frame"] = target_frame
                    datasets[i] = dataset
                session.volumetric_datasets.extend(datasets)
                session.original_volumetric_datasets.extend(
                    dataset
                    for dataset in datasets
                    if _volumetric_matches_original_structure(session, dataset)
                )
                scientific_content_changed(session, auxiliary=True)
        data = session_atoms_to_json(session)
        data["loaded_file"] = {
            "filename": display_name,
            "kind": "append",
            "source_kind": "volumetric",
            "format": volumetric_format,
            "appended_frames": 0,
            "appended_volumetric_datasets": len(datasets),
            "project_settings_ignored": False,
        }
        return data
    elif is_lammps_dump:
        try:
            fast = await asyncio.to_thread(read_fast_lammps_dump, source_path, index, **dump_options)
            selected_indices = _selected_frame_indices(index, fast.trajectory.frame_count)
            frames = await asyncio.to_thread(
                lambda: [
                    fast.trajectory.read_atoms(frame_index)
                    for frame_index in selected_indices
                ]
            )
        except ValueError:
            frames = await asyncio.to_thread(
                read_structure_frames, source_path, index, format_hint
            )
        source_kind = "trajectory" if len(frames) > 1 else "structure"
    else:
        frames = await asyncio.to_thread(
            read_structure_frames, source_path, index, format_hint
        )
        source_kind = "trajectory" if len(frames) > 1 else "structure"

    with session.mode_transition_lock:
        appended_count = append_session_frames(session, frames)
        if was_empty:
            session.config["document_name"] = display_name
        session.config["empty_workspace"] = False

    data = session_atoms_to_json(session)
    data["loaded_file"] = {
        "filename": display_name,
        "kind": "append",
        "source_kind": source_kind,
        "format": resolved_format or (
            "vase-html-project" if is_html_project
            else "vase-project" if is_vase_project
            else "auto"
        ),
        "appended_frames": appended_count,
        "project_settings_ignored": bool(is_project),
    }
    return data


@app.post("/api/file/load/{session_id}", response_model=STRUCTURE_PAYLOAD)
async def load_structure_file(
    session_id: str,
    request: Request,
    filename: str,
    input_format: str | None = None,
    index: str = ":",
    volumetric_precision: str = "float32",
    runtime_mode: str | None = None,
    structure_only: bool = False,
):
    """Stream a browser-selected structure, trajectory, or project into a session."""
    session = get_session(session_id)
    require_no_atom_addition(session, "Loading another file")
    require_no_registry_relaxation(session, "Loading another file")
    display_name = _validated_uploaded_filename(filename)
    tmp_path = await _stream_uploaded_file(request, display_name)
    keep_temporary_file = False
    try:
        data, keep_temporary_file = await _replace_session_from_file(
            session,
            Path(tmp_path),
            display_name,
            input_format,
            index,
            source_is_temporary=True,
            volumetric_precision=volumetric_precision,
            runtime_mode=runtime_mode,
            structure_only=structure_only,
        )
        if not structure_only:
            session.project_file_binding = None
            data["metadata"]["project_file_binding"] = None
        return data
    except HTTPException:
        raise
    except Exception as exc:
        raise _file_read_http_error("load", display_name, exc) from exc
    finally:
        if not keep_temporary_file:
            _remove_temporary_file(tmp_path)


@app.post("/api/file/load-path/{session_id}", response_model=STRUCTURE_PAYLOAD)
async def load_structure_path(session_id: str, payload: Dict[str, Any]):
    """Load a file selected from the terminal launch directory."""
    session = get_session(session_id)
    require_no_atom_addition(session, "Loading another file")
    require_no_registry_relaxation(session, "Loading another file")
    source_path = _resolve_launch_path(
        session,
        str(payload.get("path") or ""),
        require_file=True,
    )
    _validate_launch_file_size(source_path)
    display_name = _validated_uploaded_filename(source_path.name)
    input_format = payload.get("input_format") or None
    index = str(payload.get("index") or ":")
    volumetric_precision = str(payload.get("volumetric_precision") or "float32")
    runtime_mode = payload.get("runtime_mode")
    structure_only = payload.get("structure_only") is True
    try:
        data, _ = await _replace_session_from_file(
            session,
            source_path,
            display_name,
            str(input_format) if input_format else None,
            index,
            source_is_temporary=False,
            volumetric_precision=volumetric_precision,
            runtime_mode=str(runtime_mode) if runtime_mode is not None else None,
            structure_only=structure_only,
        )
        if not structure_only and data.get("loaded_file", {}).get("kind") == "project":
            format = "html" if source_path.suffix.lower() in {".html", ".htm"} else "vase"
            data["loaded_file"]["project_file_binding"] = bind_project_source(
                session, source_path, format,
            )
        elif not structure_only:
            session.project_file_binding = None
        data["metadata"]["project_file_binding"] = current_project_binding(session)
        return data
    except HTTPException:
        raise
    except Exception as exc:
        raise _file_read_http_error("load", display_name, exc) from exc


@app.post("/api/workspace/{workspace_id}/sessions/{session_id}/append-batch/{source_id}")
async def append_staged_trajectory(workspace_id: str, session_id: str, source_id: str):
    """Commit a fully parsed batch with one trajectory history entry."""
    workspace = get_workspace(workspace_id)
    if session_id == source_id or not {session_id, source_id}.issubset(workspace.session_ids):
        raise HTTPException(status_code=400, detail="Select two documents in this workspace.")
    target, source = get_session(session_id), get_session(source_id)
    with source.mode_transition_lock:
        frames = list(loaded_trajectory_frames(source))
    if not frames or source.config.get("empty_workspace"):
        raise HTTPException(status_code=400, detail="No frames to append.")
    with target.mode_transition_lock:
        require_no_atom_addition(target, "Appending trajectory frames")
        require_no_registry_relaxation(target, "Appending trajectory frames")
        count = append_session_frames(target, frames)
        target.config["empty_workspace"] = False
    data = session_atoms_to_json(target)
    data["loaded_file"] = {"kind": "append", "source_kind": "trajectory",
                           "appended_frames": count, "format": "auto"}
    return data


@app.post("/api/file/append/{session_id}")
async def append_structure_file(
    session_id: str,
    request: Request,
    filename: str,
    input_format: str | None = None,
    index: str = ":",
    volumetric_precision: str = "float32",
    volume_options: str | None = None,
):
    """Append uploaded structures as movie frames without replacing visual settings."""
    session = get_session(session_id)
    require_no_atom_addition(session, "Appending trajectory frames")
    require_no_registry_relaxation(session, "Appending trajectory frames")
    display_name = _validated_uploaded_filename(filename)
    tmp_path = await _stream_uploaded_file(request, display_name)
    try:
        return await _append_session_from_file(
            session,
            Path(tmp_path),
            display_name,
            input_format,
            index,
            volumetric_precision,
            json.loads(volume_options) if volume_options else None,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise _file_read_http_error("append", display_name, exc) from exc
    finally:
        _remove_temporary_file(tmp_path)


@app.post("/api/file/append-path/{session_id}")
async def append_structure_path(session_id: str, payload: Dict[str, Any]):
    """Append a file selected from the terminal launch directory."""
    session = get_session(session_id)
    require_no_atom_addition(session, "Appending trajectory frames")
    require_no_registry_relaxation(session, "Appending trajectory frames")
    source_path = _resolve_launch_path(
        session,
        str(payload.get("path") or ""),
        require_file=True,
    )
    _validate_launch_file_size(source_path)
    display_name = _validated_uploaded_filename(source_path.name)
    input_format = payload.get("input_format") or None
    if payload.get("expected_source_kind") == "volumetric" and not resolve_volumetric_format(source_path, input_format):
        raise HTTPException(status_code=400, detail="The requested path is not a supported volumetric format. No frames were appended.")
    index = str(payload.get("index") or ":")
    volumetric_precision = str(payload.get("volumetric_precision") or "float32")
    try:
        return await _append_session_from_file(
            session,
            source_path,
            display_name,
            str(input_format) if input_format else None,
            index,
            volumetric_precision,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise _file_read_http_error("append", display_name, exc) from exc


@app.post("/api/volumetric/difference/{session_id}")
async def create_volumetric_difference(session_id: str, payload: Dict[str, Any]):
    """Create a validated linear combination of loaded scalar fields."""
    session = get_session(session_id)
    dataset_ids = payload.get("dataset_ids") or []
    coefficients = payload.get("coefficients") or []
    if not isinstance(dataset_ids, list) or not isinstance(coefficients, list):
        raise HTTPException(
            status_code=400,
            detail="Volumetric dataset ids and coefficients must be arrays.",
        )
    try:
        with session.mode_transition_lock:
            datasets = [
                dataset_by_id(session.volumetric_datasets, str(dataset_id))
                for dataset_id in dataset_ids
            ]
            assignments = dict(zip(
                (dataset.dataset_id for dataset in session.volumetric_datasets),
                volumetric_frame_assignments([dataset.metadata for dataset in session.volumetric_datasets]),
            ))
            name = str(payload["name"]) if payload.get("name") else None
            frames = [assignments[dataset.dataset_id] for dataset in datasets]
            if payload.get("recipe") == "charge-density-difference":
                combined = charge_density_difference(datasets, name=name, frame_assignments=frames)
            else:
                combined = combine_volumetric_datasets(
                    datasets,
                    coefficients,
                    name=name,
                    assume_compatible=payload.get("assume_compatible") is True,
                    frame_assignments=frames,
                    precision=(
                        normalize_volumetric_precision(payload["precision"])
                        if payload.get("precision")
                        else None
                    ),
                )
            if combined.metadata.get("trajectory_frame", -1) >= session.frame_count:
                raise ValueError("The reference frame for the selected fields is unavailable in this document.")
            session.volumetric_datasets.append(combined)
            if _volumetric_matches_original_structure(session, combined):
                session.original_volumetric_datasets.append(combined)
            identity = scientific_content_changed(session, auxiliary=True)
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "status": "ok",
        "scientific_content_identity": identity,
        "dataset": combined.summary(),
        "volumetric_datasets": [
            dataset.summary()
            for dataset in session.volumetric_datasets
        ],
    }


@app.post("/api/volumetric/isosurface/{session_id}")
async def volumetric_isosurface(session_id: str, payload: Dict[str, Any]):
    """Return a compact binary mesh without transferring the source grid."""
    session = get_session(session_id)
    try:
        dataset = dataset_by_id(
            session.volumetric_datasets,
            str(payload.get("dataset_id") or ""),
        )
        mesh = await asyncio.to_thread(
            generate_isosurface,
            dataset,
            float(payload.get("level")),
            step_size=int(payload.get("step_size", 1)),
            smearing_sigma=float(payload.get("smearing_sigma", 0.0)),
            smoothing_iterations=payload.get("smoothing_iterations", 4),
        )
    except (KeyError, TypeError, ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(
        content=mesh.binary(),
        media_type="application/vnd.v-ase.isosurface",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/volumetric/units/{session_id}")
async def volumetric_units(session_id: str):
    get_session(session_id)
    return field_units_catalog()


@app.post("/api/volumetric/identify-units/{session_id}")
async def volumetric_identify_units(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    try:
        dataset = dataset_by_id(session.volumetric_datasets, str(payload.get("dataset_id") or ""))
        calibrated = await asyncio.to_thread(
            identify_field_units, dataset,
            producer=str(payload.get("producer") or ""),
            output=str(payload.get("output") or ""),
            quantity=str(payload.get("quantity") or ""),
            source_unit=str(payload.get("source_unit") or ""),
            software=str(payload.get("software") or ""),
        )
        with session.mode_transition_lock:
            if not any(field is dataset for field in session.volumetric_datasets):
                raise ValueError("The source scalar field changed while its units were being assigned.")
            session.volumetric_datasets.append(calibrated)
            if _volumetric_matches_original_structure(session, calibrated):
                session.original_volumetric_datasets.append(calibrated)
            identity = scientific_content_changed(session, auxiliary=True)
        return {
            "scientific_content_identity": identity,
            "dataset": calibrated.summary(),
            "volumetric_datasets": [field.summary() for field in session.volumetric_datasets],
        }
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/volumetric/rename/{session_id}")
async def rename_volume(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    try:
        name = volumetric_name(str(payload.get("name") or ""))
        with session.mode_transition_lock:
            dataset = dataset_by_id(session.volumetric_datasets, str(payload.get("dataset_id") or ""))
            for item in session.volumetric_datasets + session.original_volumetric_datasets:
                if item.dataset_id == dataset.dataset_id:
                    item.name = name
            identity = scientific_content_changed(session, auxiliary=True)
        return {"name": name, "scientific_content_identity": identity}
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/volumetric/fit-plane/{session_id}")
async def fit_plane(session_id: str, payload: Dict[str, Any]):
    try:
        dataset = dataset_by_id(get_session(session_id).volumetric_datasets, str(payload.get("dataset_id") or ""))
        return await asyncio.to_thread(fit_section, dataset, payload.get("positions"))
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/volumetric/density-profile/{session_id}")
async def volumetric_density_profile(
    session_id: str, dataset_id: str, axis: int = 2, average: bool = False,
    vacuum: bool = False, width: float = 1.0, threshold: float = 0.002,
):
    session = get_session(session_id)
    try:
        dataset = dataset_by_id(session.volumetric_datasets, dataset_id)
        if average:
            result = await asyncio.to_thread(planar_average, dataset, axis)
            if vacuum:
                result["regions"] = vacuum_intervals(dataset, result, width, threshold)
            return result
        return await asyncio.to_thread(planar_density_profile, dataset, axis)
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/volumetric/plane/{session_id}")
async def volumetric_plane(session_id: str, payload: Dict[str, Any]):
    """Return one compact, cell-clipped scalar plane without the source grid."""
    session = get_session(session_id)
    try:
        dataset = dataset_by_id(
            session.volumetric_datasets,
            str(payload.get("dataset_id") or ""),
        )
        plane = await asyncio.to_thread(
            generate_volumetric_plane,
            dataset,
            payload.get("hkl") or [0, 0, 1],
            float(payload.get("offset_angstrom", 0.0)),
            repetitions=payload.get("repetitions") or [1, 1, 1],
            resolution=int(payload.get("resolution", 256)),
            extent=payload.get("extent", "viewport"),
            window_scale=payload.get("window_scale", 1.0),
            window_bounds=payload.get("window_bounds"),
            smearing_sigma=payload.get("smearing_sigma", 0.0),
            for_export=payload.get("purpose") == "image",
        )
    except (KeyError, TypeError, ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(
        content=plane.binary(),
        media_type="application/vnd.v-ase.volumetric-plane",
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/volumetric/delete/{session_id}")
async def delete_volumetric_dataset(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    dataset_id = str(payload.get("dataset_id") or "")
    with session.mode_transition_lock:
        retained = [
            dataset
            for dataset in session.volumetric_datasets
            if dataset.dataset_id != dataset_id
        ]
        if len(retained) == len(session.volumetric_datasets):
            raise HTTPException(status_code=404, detail="Volumetric dataset was not found.")
        session.volumetric_datasets = retained
        session.original_volumetric_datasets = [
            dataset
            for dataset in session.original_volumetric_datasets
            if dataset.dataset_id != dataset_id
        ]
        identity = scientific_content_changed(session, auxiliary=True)
    return {
        "status": "ok",
        "scientific_content_identity": identity,
        "volumetric_datasets": [
            dataset.summary()
            for dataset in retained
        ],
    }


@app.post("/api/constrain/{session_id}")
async def constrain_positions(session_id: str, payload: Dict[str, Any]):
    """AUTHORITATIVE: Backend correction of proposed positions."""
    session = get_session(session_id)
    sync_session_frame_from_payload(session, payload)
    positions = np.array(payload["positions"])
    
    # Validation step: Apply constraints on a copy
    temp_atoms = session.working_atoms.copy()
    set_projected_positions(temp_atoms, positions, apply_constraint=payload_apply_constraint(payload))
    
    return {"positions": temp_atoms.get_positions().tolist()}


def _suggested_guest_offset(
    host: Atoms,
    guest: Atoms,
    separation: float = 3.0,
) -> list[float]:
    if not len(host) or not len(guest):
        return [0.0, 0.0, 0.0]
    separation = max(0.0, float(separation))
    return [
        0.0,
        0.0,
        float(np.max(host.positions[:, 2]) - np.min(guest.positions[:, 2]) + separation),
    ]


def _read_commensurate_guest_structure(
    source_path: Path,
    display_name: str,
    input_format: str | None = None,
) -> Atoms:
    """Read and validate one independent in-plane guest structure."""

    from .commensurate import project_periodic_lattice
    from .io import read_structure_frames, resolve_input_format

    format_hint = _uploaded_format_hint(display_name, input_format or None)
    resolved = resolve_input_format(format_hint)
    if resolved in {"vase-project", "vase-html-project"}:
        raise ValueError("Load a structure file, not a v_ase project, as the guest lattice.")
    frames = read_structure_frames(source_path, "0", resolved)
    if not frames:
        raise ValueError("The guest file contains no readable structure.")
    guest = frames[0]
    if len(guest) < 1:
        raise ValueError("The guest structure contains no atoms.")
    projected = project_periodic_lattice(guest.cell.array, guest.pbc, "Z")
    if projected.axis_alignment < 0.985:
        raise ValueError(
            "Guest matching requires two periodic cell vectors in the global XY plane."
        )
    return guest


def _set_commensurate_guest(
    session: EditorSession,
    guest: Atoms,
    display_name: str,
) -> Dict[str, Any]:
    session.commensurate_guest_atoms = copy_atoms_with_calc(guest, attach_default=False)
    session.commensurate_guest_name = display_name
    session.commensurate_search_cache = None
    return {
        "status": "ok",
        "guest": {
            "name": display_name,
            "atoms": atoms_to_json(session.commensurate_guest_atoms),
            "min_z": float(np.min(session.commensurate_guest_atoms.positions[:, 2])),
            "max_z": float(np.max(session.commensurate_guest_atoms.positions[:, 2])),
            "default_gap": 3.0,
            "suggested_offset": _suggested_guest_offset(
                session.working_atoms,
                session.commensurate_guest_atoms,
            ),
        },
    }


def _enrich_commensurate_preview_visuals(
    geometry: Dict[str, Any],
    host: Atoms,
    guest: Atoms | None = None,
    radius_mapping: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    if not geometry.get("positions"):
        return geometry
    serialized = {"host": atoms_to_json(host), "reference": atoms_to_json(host), "rotating": atoms_to_json(host)}
    if guest is not None:
        serialized["guest"] = atoms_to_json(guest)
    labels: list[str] = []
    chemical_symbols: list[str] = []
    colors: list[str] = []
    radii: list[float] = []
    bond_radii: list[float] = []
    for atom_index, component in zip(geometry["atom_indices"], geometry["components"]):
        source = serialized.get(str(component), serialized["host"])
        index = int(atom_index)
        labels.append(str(source["symbols"][index]))
        chemical_symbols.append(str(source["chemical_symbols"][index]))
        colors.append(str(source["visual"]["colors"][index]))
        radii.append(float(source["visual"]["radii"][index]))
        bond_radii.append(float(source["visual"]["bond_radii"][index]))
    radius_factors = None
    if radius_mapping is not None:
        from .atom_radius import (
            atom_radius_factors, atom_radius_factors_for_atoms,
            normalize_atom_radius_mapping,
        )
        mapping = normalize_atom_radius_mapping(radius_mapping, strict=True)
        if mapping["enabled"]:
            field = mapping["field"]
            scoped = set(mapping["indices"]) if mapping["scope"] == "indices" else None
            if field in {"position:x", "position:y", "position:z"}:
                axis = {"position:x": 0, "position:y": 1, "position:z": 2}[field]
                values = [float(position[axis]) for position in geometry["positions"]]
                all_scope = {**mapping, "scope": "all", "indices": []}
                radius_factors = atom_radius_factors(values, all_scope).tolist()
            else:
                host_factors = atom_radius_factors_for_atoms(host, mapping)
                guest_factors = (
                    atom_radius_factors_for_atoms(guest, mapping)
                    if guest is not None and scoped is None else None
                )
                radius_factors = [
                    float(guest_factors[index]) if component == "guest" and guest_factors is not None
                    else (1.0 if component == "guest" else float(host_factors[index]))
                    for index, component in zip(geometry["atom_indices"], geometry["components"])
                ]
            if scoped is not None:
                radius_factors = [
                    factor if component != "guest" and int(index) in scoped else 1.0
                    for factor, index, component in zip(
                        radius_factors, geometry["atom_indices"], geometry["components"]
                    )
                ]
    return {
        **geometry,
        "labels": labels,
        "chemical_symbols": chemical_symbols,
        "colors": colors,
        "radii": radii,
        "bond_radii": bond_radii,
        **({"radius_factors": radius_factors} if radius_factors is not None else {}),
    }


@app.post("/api/commensurate/guest/{session_id}")
async def load_commensurate_guest(
    session_id: str,
    request: Request,
    filename: str = "guest.xyz",
    input_format: str = "",
):
    """Load one independent guest structure for interface-cell matching."""

    session = get_session(session_id)
    display_name = _validated_uploaded_filename(filename)
    temporary = await _stream_uploaded_file(request, display_name)
    try:
        guest = await asyncio.to_thread(
            _read_commensurate_guest_structure,
            temporary,
            display_name,
            input_format or None,
        )
        return _set_commensurate_guest(session, guest, display_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        _remove_temporary_file(temporary)


@app.post("/api/commensurate/guest-path/{session_id}")
async def load_commensurate_guest_path(session_id: str, payload: Dict[str, Any]):
    """Load a guest structure from the terminal launch directory for agents."""

    session = get_session(session_id)
    source_path = _resolve_launch_path(
        session,
        str(payload.get("path") or ""),
        require_file=True,
    )
    _validate_launch_file_size(source_path)
    display_name = _validated_uploaded_filename(source_path.name)
    try:
        guest = await asyncio.to_thread(
            _read_commensurate_guest_structure,
            source_path,
            display_name,
            str(payload.get("input_format") or "") or None,
        )
        return _set_commensurate_guest(session, guest, display_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/commensurate/guest/remove/{session_id}")
async def remove_commensurate_guest(session_id: str):
    session = get_session(session_id)
    session.commensurate_guest_atoms = None
    session.commensurate_guest_name = None
    session.commensurate_search_cache = None
    return {"status": "ok", "guest": None}


@app.post("/api/commensurate/{session_id}")
async def commensurate_rotation_candidates(session_id: str, payload: Dict[str, Any]):
    """Return bounded same-lattice or host/guest periodic-cell matches."""
    session = get_session(session_id)
    sync_session_frame_from_payload(session, payload)
    job_id = str(payload.get("job_id") or uuid.uuid4())

    def progress(value: float, stage: str) -> None:
        ws_manager.broadcast_sync({
            "type": "analysis_progress",
            "analysis": "commensurate",
            "job_id": job_id,
            "progress": float(value),
            "stage": str(stage),
        }, session_id=session_id)

    try:
        result = await asyncio.to_thread(
            _run_commensurate_search,
            session,
            payload,
            progress,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    result["job_id"] = job_id
    guest = overlays.match_guest(session, payload)
    row = overlays.match_row(session, payload)
    result["guest"] = (
        {
            "name": row["name"] if row else session.commensurate_guest_name or "Guest structure",
            "natoms": len(guest),
            "min_z": float(np.min(guest.positions[:, 2])),
            "max_z": float(np.max(guest.positions[:, 2])),
            "default_gap": 3.0,
            "suggested_offset": _suggested_guest_offset(
                overlays.match_host(session, payload),
                guest,
            ),
        }
        if guest is not None
        else None
    )
    session.commensurate_search_cache = {
        "signature": _commensurate_search_signature(session, payload),
        "result": result,
    }
    return result


@app.post("/api/commensurate/preview/{session_id}")
async def preview_commensurate_supercell(session_id: str, payload: Dict[str, Any]):
    """Build a separate common-cell preview without mutating ASE state."""

    session = get_session(session_id)
    sync_session_frame_from_payload(session, payload)
    atoms = session.working_atoms.copy()
    if payload.get("positions") is not None:
        positions = np.asarray(payload["positions"], dtype=float)
        if positions.shape != (len(atoms), 3) or not np.all(np.isfinite(positions)):
            raise HTTPException(status_code=400, detail="Preview positions must match the current atom count.")
        atoms.set_positions(positions, apply_constraint=False)
    candidate, search = resolve_commensurate_candidate(session, payload)
    mode = str(search.get("mode") or "same-lattice")
    selected = [int(value) for value in payload.get("selected_indices", [])]
    pivot = payload.get("pivot", [0.0, 0.0, 0.0])
    try:
        if mode == "host-guest":
            guest = overlays.match_guest(session, payload)
            if guest is None:
                raise ValueError("The guest structure is no longer loaded.")
            atoms = overlays.match_host(session, payload, atoms)
            geometry = await asyncio.to_thread(_interface_preview, atoms, guest, candidate, payload)
            geometry = _enrich_commensurate_preview_visuals(
                geometry, atoms, guest, payload.get("radius_mapping")
            )
        else:
            geometry = await asyncio.to_thread(
                commensurate_supercell_geometry,
                cell=atoms.cell.array,
                positions=atoms.get_positions(),
                selected_indices=selected,
                candidate=candidate,
                pivot=pivot,
                padding_cells=1,
                include_atoms=bool(payload.get("show_atoms", False)),
                display_angle_deg=payload.get("display_angle_deg"),
                positions_include_display_rotation=bool(
                    payload.get("positions_include_display_rotation", True)
                ),
                parent_lattice_preview=True,
                parent_grid_radius=max(2, min(64, int(payload.get("parent_grid_radius", 4)))),
            )
            geometry = _enrich_commensurate_preview_visuals(
                geometry, atoms, radius_mapping=payload.get("radius_mapping")
            )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    materialization_reason = geometry.get("interface", {}).get("blocked")
    if not materialization_reason and geometry.get("preview_mode") == "original":
        materialization_reason = "Choose Matched structure to inspect the strained cell before applying."
    if session.frame_count > 1 or session.trajectory_source is not None:
        materialization_reason = (
            "Preview is available, but materialization is disabled for trajectories because "
            "each frame may require an independently validated layer mapping."
        )
    elif session.volumetric_datasets:
        materialization_reason = (
            "Remove volumetric datasets before materializing a layer-specific commensurate cell."
        )
    return {
        "status": "ok",
        "candidate": candidate,
        "search": {
            "axis": search["axis"],
            "mode": mode,
            "lattice_family": search["lattice_family"],
            "strain_tolerance": search["strain_tolerance"],
            "max_area_ratio": int(payload.get("max_area_ratio", 16)),
        },
        "preview": geometry,
        "materialization_supported": materialization_reason is None,
        "materialization_reason": materialization_reason,
    }


@app.post("/api/commensurate/apply/{session_id}")
async def apply_commensurate_supercell(session_id: str, payload: Dict[str, Any]):
    """Materialize a validated two-component common cell as editable ASE atoms."""

    session = get_session(session_id)
    require_editable(session, "Applying a commensurate common cell")
    if session.frame_count > 1 or session.trajectory_source is not None:
        raise HTTPException(
            status_code=400,
            detail=(
                "Commensurate cell materialization currently requires a single structure; "
                "the opaque preview remains available for trajectories."
            ),
        )
    if session.volumetric_datasets:
        raise HTTPException(
            status_code=400,
            detail="Remove volumetric datasets before applying a layer-specific commensurate cell.",
        )
    sync_session_frame_from_payload(session, payload)
    set_current_payload_positions(session, payload)
    atoms = session.working_atoms
    candidate, search = resolve_commensurate_candidate(session, payload)
    selected = [int(value) for value in payload.get("selected_indices", [])]
    pivot = payload.get("pivot", [0.0, 0.0, 0.0])
    mode = str(search.get("mode") or "same-lattice")
    if mode == "host-guest":
        atoms = overlays.match_host(session, payload, atoms)
        guest = overlays.match_guest(session, payload)
        if guest is None:
            raise HTTPException(status_code=400, detail="The guest structure is no longer loaded.")
        if payload.get("preview_mode", "matched") != "matched":
            raise HTTPException(400, "Choose Matched structure before applying.")
        try:
            transformed = await asyncio.to_thread(
                materialize_host_guest_atoms, atoms, guest, candidate,
                payload.get("guest_offset", _suggested_guest_offset(atoms, guest)),
                **_interface_options(payload),
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        session.push_history(include_trajectory=True)
        if overlays.current(session):
            remaining = overlays.consume(overlays.current(session), overlays.match_row(session, payload)["id"])
            session.structure_overlays = {str(session.current_frame): remaining} if remaining else {}
        else:
            session.commensurate_guest_atoms = None
            session.commensurate_guest_name = None
    else:
        try:
            geometry = await asyncio.to_thread(
                commensurate_supercell_geometry,
                cell=atoms.cell.array,
                positions=atoms.get_positions(),
                selected_indices=selected,
                candidate=candidate,
                pivot=pivot,
                padding_cells=0,
                include_atoms=True,
                display_angle_deg=payload.get("display_angle_deg"),
                positions_include_display_rotation=bool(
                    payload.get("positions_include_display_rotation", True)
                ),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        transformed = materialize_commensurate_atoms(atoms, geometry, candidate, selected, pivot)
        session.push_history(include_trajectory=True)
    session.working_atoms = transformed
    session.commensurate_search_cache = None
    session.sync_current_frame()
    session.invalidate_trajectory_layout()
    session.refresh_trajectory_identity()
    return session_update_to_json(session)

@app.post("/api/apply/{session_id}")
async def apply_positions(session_id: str, payload: Dict[str, Any]):
    """COMMIT: Backend state update with authoritative constraints."""
    session = get_session(session_id)
    require_editable(session, "Atom coordinate editing", allow_atom_addition=True)
    sync_session_frame_from_payload(session, payload)
    positions = np.array(payload["positions"])
    if session.atom_addition is not None:
        try:
            apply_atom_addition_positions(session, positions)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return session_update_to_json(session)

    session.push_history()
    # Enforcement: Final coordinates MUST respect ASE constraints
    set_projected_positions(session.working_atoms, positions, apply_constraint=payload_apply_constraint(payload))
    session.sync_current_frame()
    if session.is_relaxing:
        from .relax import request_relax_restart
        request_relax_restart(session)
    
    return session_update_to_json(session)


@app.post("/api/reset/{session_id}")
async def reset(session_id: str, payload: Dict[str, Any] | None = None):
    session = get_session(session_id)
    require_editable(session, "Full reset")
    sync_session_frame_from_payload(session, payload)
    session.push_history(
        include_trajectory=True,
        include_volumetric=bool(session.volumetric_datasets),
    )
    session.reset_all_frames()
    return session_update_to_json(session)


@app.post("/api/reset-coordinates/{session_id}")
async def reset_coordinates(session_id: str, payload: Dict[str, Any] | None = None):
    session = get_session(session_id)
    require_editable(session, "Coordinate reset")
    sync_session_frame_from_payload(session, payload)
    session.push_history(
        include_trajectory=True,
        include_volumetric=bool(session.volumetric_datasets),
    )
    session.reset_all_frames()
    return session_update_to_json(session)


@app.get("/api/settings/read-path/{session_id}")
async def read_visual_settings_path(session_id: str, path: str):
    from .project import normalize_visual_settings
    session = get_session(session_id)
    source = _resolve_launch_path(session, path, require_file=True)
    if source.stat().st_size > 64 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Visual settings exceed the 64 MiB input limit.")
    try:
        settings = normalize_visual_settings(json.loads(source.read_text(encoding="utf-8")))
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=400, detail=f"Could not read visual settings: {exc}") from exc
    return {"settings": settings}


@app.post("/api/settings/save/{session_id}")
async def save_visual_settings(session_id: str, payload: Dict[str, Any]):
    get_session(session_id)
    try:
        settings = normalize_visual_settings(payload.get("settings", payload))
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    data = {
        "schema": SETTINGS_SCHEMA,
        "settings": settings,
    }
    blob = json.dumps(data, ensure_ascii=True, indent=2, sort_keys=True).encode("utf-8")
    return Response(
        content=blob,
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="v_ase_visual_settings.json"'},
    )


@app.post("/api/settings/load/{session_id}")
async def load_visual_settings(session_id: str, request: Request):
    get_session(session_id)
    raw = await request.body()
    if len(raw) > 512 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Visual settings file is too large.")
    stripped = raw.lstrip()
    if stripped.startswith((b"<!doctype html", b"<html")) or b'v-ase-project-data' in raw[:2 * 1024 * 1024]:
        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=".html") as temporary:
                temporary.write(raw)
                temporary_path = temporary.name
            project = read_project_html(temporary_path)
            return {
                "schema": SETTINGS_SCHEMA,
                "settings": normalize_visual_settings(project.settings),
            }
        except (OSError, TypeError, ValueError) as exc:
            raise HTTPException(
                status_code=400,
                detail=f"This HTML file does not contain an importable v_ase project preset: {exc}",
            ) from exc
        finally:
            if temporary_path:
                with suppress(OSError):
                    Path(temporary_path).unlink()
    try:
        data = json.loads(raw.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        class SettingsUnpickler(pickle.Unpickler):
            def find_class(self, module, name):
                raise pickle.UnpicklingError("global objects are not allowed in settings files")

        try:
            data = SettingsUnpickler(io.BytesIO(raw)).load()
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid v_ase visual settings file: {exc}") from exc
    if isinstance(data, dict) and "settings" in data:
        settings = data["settings"]
    if isinstance(data, dict):
        settings = settings if "settings" in data else data
        try:
            settings = normalize_visual_settings(settings)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"schema": SETTINGS_SCHEMA, "settings": settings}
    raise HTTPException(status_code=400, detail="Visual settings file must contain a JSON object.")


TUTORIAL_DATA_DIR = Path(__file__).resolve().parent / "data"
_TUTORIAL_ASSET_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$")


@app.get("/api/tutorial/progress")
async def get_tutorial_progress():
    """Per-OS-user tutorial progress; it survives loopback port changes."""
    return {"version": __version__, **tutorial_progress()}


@app.post("/api/tutorial/progress")
async def update_tutorial_progress(payload: Dict[str, Any]):
    try:
        if payload.get("reset") is True:
            state = tutorial_progress(reset=True)
            update = {key: payload[key] for key in ("completed", "skipped", "last_step", "postponed_version")
                      if key in payload}
            if update:
                state = tutorial_progress(update)
        else:
            state = tutorial_progress(payload)
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"version": __version__, **state}


_TUTORIAL_GRIDS = ("CHGCAR.total", "CHGCAR.slab", "CHGCAR.CO")


def _tutorial_density_sample(name: str) -> bytes:
    """Rebuild the teaching grids from the three frozen, full precision inputs."""
    import zipfile
    from ase.io import read, write

    with zipfile.ZipFile(TUTORIAL_DATA_DIR / "CO-on-Cu.vase") as bundle:
        structure = bundle.read("structure.traj")
        if name == "CO_Cu.traj":
            return structure
        index = _TUTORIAL_GRIDS.index(name)
        atoms = read(io.BytesIO(structure), format="traj")
        if index:
            atoms = atoms[[i for i, atom in enumerate(atoms) if (atom.symbol == "Cu") == (index == 1)]]
        with np.load(io.BytesIO(bundle.read(f"volumetric/{index:04d}.npz")), allow_pickle=False) as grid:
            if not np.allclose(atoms.cell.array, grid["cell"]) or np.any(grid["origin"]):
                raise ValueError("Unexpected tutorial grid geometry.")
            values = grid["values"]
    header = io.StringIO()
    write(header, atoms, format="vasp", direct=True, vasp5=True)
    header.write("\n" + " ".join(map(str, values.shape)) + "\n")
    output = io.BytesIO()
    output.write(header.getvalue().encode("ascii"))
    # VASP stores n(r) times cell volume, with the first grid index fastest.
    flat = values.ravel(order="F") * atoms.get_volume()
    end = flat.size - flat.size % 5
    np.savetxt(output, flat[:end].reshape(-1, 5), fmt="%.16E")
    if end != flat.size:
        np.savetxt(output, flat[end:][None, :], fmt="%.16E")
    return output.getvalue()


def _tutorial_locpot() -> bytes:
    import zipfile

    archive = TUTORIAL_DATA_DIR / "tutorial" / "Cu111-LOCPOT.zip"
    try:
        with zipfile.ZipFile(archive) as bundle:
            return bundle.read("LOCPOT")
    except (OSError, KeyError, zipfile.BadZipFile) as exc:
        raise HTTPException(status_code=404, detail="Cannot read the bundled Cu(111) LOCPOT.") from exc


@app.post("/api/tutorial/locpot/{session_id}", response_model=STRUCTURE_PAYLOAD)
async def load_tutorial_locpot(session_id: str):
    """Open the bundled grid without round-tripping 14 MB through a browser File."""
    session = get_session(session_id)
    require_no_atom_addition(session, "Loading another file")
    require_no_registry_relaxation(session, "Loading another file")
    try:
        with tempfile.TemporaryDirectory(prefix="vase-cu111-") as directory:
            path = Path(directory) / "LOCPOT"
            payload = await asyncio.to_thread(_tutorial_locpot)
            await asyncio.to_thread(path.write_bytes, payload)
            del payload
            data, _ = await _replace_session_from_file(
                session, path, "LOCPOT", "vasp-potential", ":",
                source_is_temporary=True, volumetric_precision="float64", runtime_mode="view",
            )
        session.project_file_binding = None
        data["metadata"]["project_file_binding"] = None
        return data
    except HTTPException:
        raise
    except Exception as exc:
        raise _file_read_http_error("load", "LOCPOT", exc) from exc


@app.get("/api/tutorial/assets/{name}")
async def get_tutorial_asset(name: str):
    """Serve bundled tutorial sample files only; never an arbitrary path."""
    if not _TUTORIAL_ASSET_NAME.match(name or ""):
        raise HTTPException(status_code=404, detail="Unknown tutorial sample.")
    if name in _TUTORIAL_GRIDS or name == "CO_Cu.traj":
        payload = await asyncio.to_thread(_tutorial_density_sample, name)
        return Response(payload, media_type="application/octet-stream", headers={"Cache-Control": "no-store"})
    if name == "LOCPOT":
        return Response(await asyncio.to_thread(_tutorial_locpot), media_type="application/octet-stream",
                        headers={"Cache-Control": "no-store"})
    candidate = TUTORIAL_DATA_DIR / ("CO-on-Cu.vase" if name == "CO-on-Cu.vase" else f"tutorial/{name}")
    try:
        resolved = candidate.resolve(strict=True)
    except OSError:
        raise HTTPException(status_code=404, detail="Unknown tutorial sample.") from None
    if TUTORIAL_DATA_DIR not in resolved.parents or not resolved.is_file():
        raise HTTPException(status_code=404, detail="Unknown tutorial sample.")
    return FileResponse(resolved, media_type="application/octet-stream",
                        headers={"Cache-Control": "no-store"})


@app.get("/api/preferences/visual-defaults/{session_id}")
async def get_user_visual_defaults(session_id: str):
    get_session(session_id)
    settings = load_visual_defaults()
    value = {
        "schema": PREFERENCES_SCHEMA,
        "configured": settings is not None,
        "settings": settings,
    }
    for graph in ("energy", "rdf"):
        background = graph_background(graph)
        if background is not None:
            value[f"{graph}Background"] = background
    return value


@app.get("/api/preferences/{graph}-presets/{session_id}")
async def get_graph_presets(graph: Literal["energy", "rdf"], session_id: str):
    get_session(session_id)
    return graph_presets(graph)


@app.post("/api/preferences/{graph}-presets/{session_id}")
async def change_graph_presets(graph: Literal["energy", "rdf"], session_id: str, payload: Dict[str, Any]):
    from jsonschema import Draft202012Validator

    get_session(session_id)
    name = str(payload.get("name") or "").strip()
    if not name or len(name) > 64:
        raise HTTPException(status_code=400, detail="Enter a preset name of 1–64 characters.")
    style = payload.get("style")
    try:
        if style is not None and graph == "energy":
            style = normalize_energy_style(style)
        elif style is not None:
            error = next(Draft202012Validator(RDF_GRAPH_STYLE).iter_errors(style), None)
            if error is not None:
                field = ".".join(map(str, error.path)) or "style"
                raise ValueError(f"{field}: {error.message}")
        return graph_presets(graph, name, style)
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/preferences/{graph}-background/{session_id}")
async def set_graph_background(graph: Literal["energy", "rdf"], session_id: str, payload: Dict[str, Any]):
    get_session(session_id)
    try:
        style = normalize_energy_style(payload)
        return graph_background(graph, {key: style[key] for key in ("backgroundMode", "background")})
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/preferences/visual-defaults/{session_id}")
async def set_user_visual_defaults(session_id: str, payload: Dict[str, Any]):
    get_session(session_id)
    try:
        settings = normalize_visual_settings(payload.get("settings", payload))
        saved = save_visual_defaults(settings)
    except (OSError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "schema": PREFERENCES_SCHEMA,
        "configured": True,
        "settings": saved,
    }


@app.delete("/api/preferences/visual-defaults/{session_id}")
async def delete_user_visual_defaults(session_id: str):
    get_session(session_id)
    try:
        removed = clear_visual_defaults()
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Could not clear user defaults: {exc}") from exc
    return {
        "schema": PREFERENCES_SCHEMA,
        "configured": False,
        "removed": removed,
        "settings": None,
    }


@app.post("/api/overlays/read/{session_id}")
async def read_structure_overlay(session_id: str, request: Request, filename: str, frame_index: int):
    """Stage a detached snapshot. No host change until the warning is confirmed."""
    session = get_session(session_id)
    suffix = Path(filename).suffix.lower()
    initial = session.structure_overlays
    try:
        _validated_frame_index(session, frame_index)
        with tempfile.TemporaryDirectory(prefix="vase_overlay_") as folder:
            path = Path(folder) / ("source" + suffix)
            with path.open("wb") as output:
                async for chunk in request.stream():
                    if output.tell() + len(chunk) > overlays.MAX_BYTES:
                        raise ValueError("Overlay file exceeds 256 MiB.")
                    output.write(chunk)
            project = await asyncio.to_thread(overlays.read_source, path, filename)
        rows, warnings = await asyncio.to_thread(overlays.import_rows, project, filename)
        overlays.encode(rows)
    except (IndexError, KeyError, TypeError, ValueError, OSError) as exc:
        raise HTTPException(400, f"Cannot add overlay. {exc}") from exc
    if initial is not session.structure_overlays:
        raise HTTPException(409, "The document changed. Choose the overlay again.")
    token = uuid.uuid4().hex
    session.pending_overlay = (token, frame_index, rows, initial)
    return {"token": token, "rows": rows, "warnings": warnings}


@app.post("/api/overlays/discard/{session_id}")
async def discard_structure_overlay(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    if session.pending_overlay and session.pending_overlay[0] == payload.get("token"):
        session.pending_overlay = None
    return {"status": "ok"}


@app.post("/api/overlays/change/{session_id}")
async def change_structure_overlay(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    require_no_atom_addition(session, "Editing structure overlays")
    require_no_registry_relaxation(session, "Editing structure overlays")
    if session.is_relaxing:
        raise HTTPException(409, "Stop relaxation before changing overlays.")
    index = sync_session_frame_from_payload(session, payload)
    if not len(session.working_atoms):
        raise HTTPException(400, "Open a host structure first.")
    rows = overlays.current(session)
    try:
        if "token" in payload:
            staged = session.pending_overlay
            if (not staged or staged[0] != payload["token"] or staged[1] != index
                    or staged[3] is not session.structure_overlays):
                raise ValueError("This import expired. Choose the project again.")
            incoming = staged[2]
            if incoming[0]["atoms"]["metadata"]["units"] != session.working_atoms.info.get("v_ase_position_unit", "angstrom"):
                raise ValueError("The host and overlay must use the same coordinate units.")
            rows = [*rows, dict(incoming[0], offset=overlays.xyz(payload["offset"])), *incoming[1:]]
        else:
            if payload.get("materialize") is True:
                require_editable(session, "Set guest supercell as cell")
            rows = overlays.change(rows, payload)
        frames = {**session.structure_overlays, str(index): rows}
        if not rows:
            del frames[str(index)]
        raw = overlays.encode(frames)
    except (ValueError, TypeError, KeyError, OverflowError) as exc:
        raise HTTPException(400, str(exc)) from exc
    session.push_history(appearance_only=True)
    session.structure_overlays = frames
    session._overlay_digest_cache = (frames, hashlib.sha256(raw).digest())
    session.pending_overlay = None
    session.commensurate_search_cache = None
    return {"rows": rows, "scientific_content_identity": session.scientific_content_identity()}


def _validate_save_snapshot(session, payload):
    """A save cannot transition frames or commit a stale client preview."""
    if payload.get("frame_index", session.current_frame) != session.current_frame:
        raise HTTPException(409, "Frame changed before saving. Refresh the document.")
    if payload.get("positions") is not None and not is_viz_only(session):
        actual = session.working_atoms.positions
        supplied = np.asarray(payload["positions"], dtype=float)
        if supplied.shape != actual.shape or not np.allclose(supplied, actual, atol=1e-8, rtol=0):
            raise HTTPException(409, "Coordinates changed before saving. Commit edits and refresh.")


@app.post("/api/project/save/{session_id}")
async def save_project(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    _validate_save_snapshot(session, payload)
    viz_only = is_viz_only(session)
    settings = payload.get("settings") or {}
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".vase")
    tmp.close()
    try:
        write_project_archive(
            tmp.name,
            session,
            settings,
            current_positions=payload.get("positions") if viz_only else None,
        )
    except (TypeError, ValueError, OSError) as exc:
        _remove_temporary_file(tmp.name)
        raise HTTPException(status_code=400, detail=f"Could not save .vase project: {exc}") from exc
    return FileResponse(
        tmp.name,
        filename="v_ase_project.vase",
        media_type=PROJECT_MIME,
        background=BackgroundTask(_remove_temporary_file, tmp.name),
    )


@app.post("/api/project/write-current/{session_id}")
async def write_current_project(session_id: str, payload: Dict[str, Any]):
    """Save only to the private project path this session explicitly opened."""
    session = get_session(session_id)
    binding = current_project_binding(session)
    binding_id = str(payload.get("binding_id") or "")
    expected_version = str(payload.get("expected_version") or "")
    requested_format = str(payload.get("format") or "")
    if not binding or binding_id != binding["id"] or requested_format != binding["format"]:
        raise HTTPException(status_code=403, detail="No matching opened project target. Use Save As.")
    if expected_version != binding["version"]:
        raise HTTPException(status_code=409, detail="Project binding changed. Reload or Save As.")
    with session.mode_transition_lock:
        if session.is_relaxing or session.atom_addition or session.registry_relaxation:
            raise HTTPException(status_code=409, detail="Finish the active job before saving this project.")
        _validate_save_snapshot(session, payload)
        settings = payload.get("settings") or {}
        artifact_path = None
        try:
            if requested_format == "vase":
                with tempfile.NamedTemporaryFile(delete=False, suffix=".vase") as temp:
                    artifact_path = Path(temp.name)
                write_project_archive(artifact_path, session, settings,
                                      current_positions=payload.get("positions") if is_viz_only(session) else None)
                artifact = artifact_path
            else:
                from .export import export_html_response
                html_payload = dict(payload)
                html_payload["embed_project"] = True
                artifact = export_html_response(session, html_payload).body
            saved = replace_bound_project(
                session, binding_id, expected_version, requested_format, artifact,
            )
            return {**saved, "size": len(artifact)} if isinstance(artifact, bytes) else saved
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except (ValueError, OSError) as exc:
            raise HTTPException(status_code=400, detail=f"Could not write opened project: {exc}") from exc
        finally:
            if artifact_path is not None:
                artifact_path.unlink(missing_ok=True)


@app.post("/api/project/load/{session_id}")
async def load_project(session_id: str, request: Request):
    session = get_session(session_id)
    require_no_atom_addition(session, "Loading a project")
    require_no_registry_relaxation(session, "Loading a project")
    raw = await request.body()
    if not raw:
        raise HTTPException(status_code=400, detail="The .vase project is empty.")
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".vase")
    try:
        tmp.write(raw)
        tmp.close()
        project = read_project_archive(tmp.name)
        session.cleanup_temporary_files()
        replace_session_from_project(session, project)
        session.config["empty_workspace"] = False
    except (TypeError, ValueError, OSError) as exc:
        raise HTTPException(status_code=400, detail=f"Could not load .vase project: {exc}") from exc
    finally:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass
    data = session_atoms_to_json(session)
    data["project"] = {
        "schema": project.manifest.get("schema"),
        "settings": project.settings,
    }
    return data


@app.post("/api/wrap/{session_id}")
async def wrap(session_id: str, payload: Dict[str, Any] | None = None):
    session = get_session(session_id)
    require_editable(session, "Wrap atoms")
    sync_session_frame_from_payload(session, payload)
    session.push_history(include_trajectory=True)
    set_current_payload_positions(session, payload or {})

    def wrap_frame(atoms):
        wrapped = atoms.copy()
        origin = np.asarray(atoms.get_celldisp()).reshape(3)
        wrapped.positions[:] = origin + wrap_positions(
            atoms.positions - origin, atoms.cell, pbc=atoms.pbc
        )
        if atoms.calc:
            wrapped.calc = copy_calculator(atoms.calc)
        return wrapped

    apply_all_frames(session, wrap_frame)
    return session_update_to_json(session)


@app.post("/api/undo/{session_id}")
async def undo(session_id: str):
    session = get_session(session_id)
    if not (is_viz_only(session) and session.history and session.history[-1].appearance_only):
        require_editable(session, "Undo", allow_atom_addition=True)
    else:
        require_no_registry_relaxation(session, "Undo")
    atoms = session.undo()
    if atoms is not None:
        session.sync_current_frame()
    return session_update_to_json(session)


@app.post("/api/redo/{session_id}")
async def redo(session_id: str):
    session = get_session(session_id)
    if not (is_viz_only(session) and session.redo_stack and session.redo_stack[-1].appearance_only):
        require_editable(session, "Redo", allow_atom_addition=True)
    else:
        require_no_registry_relaxation(session, "Redo")
    atoms = session.redo()
    if atoms is not None:
        session.sync_current_frame()
    return session_update_to_json(session)


@app.get("/api/add-session/molecules/{session_id}")
async def atom_addition_molecule_catalog(session_id: str):
    get_session(session_id)
    return {"molecules": [dict(entry) for entry in molecule_catalog()]}


@app.post("/api/add-session/pairs/{session_id}")
async def atom_addition_pair_cutoffs(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    require_editable(session, "Random atom insertion", allow_atom_addition=True)
    elements = list(session.working_atoms.get_chemical_symbols())
    elements.extend(payload.get("elements") or [])
    if payload.get("molecules"):
        try:
            entries = normalize_molecule_entries({"molecules": payload.get("molecules")})
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        elements.extend(molecule_entry_elements(entries))
    if not elements:
        elements = ["H"]
    return {
        "basis": str(payload.get("basis") or "covalent").lower(),
        "scale": float(payload.get("scale", 1.0)),
        "pair_cutoffs": default_pair_cutoffs(
            elements,
            basis=payload.get("basis") or "covalent",
            scale=payload.get("scale", 1.0),
        ),
    }


@app.post("/api/add-session/domain/{session_id}")
async def atom_addition_domain(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    require_editable(session, "Insertion-domain preview", allow_atom_addition=True)
    try:
        return await asyncio.to_thread(
            atom_addition_domain_preview,
            session.working_atoms,
            payload,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/add-session/start/{session_id}")
async def start_random_atom_addition(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    require_editable(session, "Random atom insertion", allow_atom_addition=True)
    sync_session_frame_from_payload(session, payload)
    try:
        addition = await asyncio.to_thread(start_atom_addition, session, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    data = session_update_to_json(session)
    data["metadata"]["atom_addition"].update({
        "sampling": addition.get("sampling") or {},
    })
    return data


@app.post("/api/add-session/relax/{session_id}")
async def relax_random_atom_addition(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    require_editable(session, "Random atom insertion", allow_atom_addition=True)
    try:
        return start_atom_addition_relaxation(session, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.patch("/api/add-session/region/{session_id}")
async def update_random_atom_addition_region(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    require_editable(session, "Random atom insertion", allow_atom_addition=True)
    try:
        summary = update_atom_addition_region(session, payload)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    data = session_update_to_json(session)
    data["metadata"]["atom_addition"] = summary
    return data


@app.post("/api/add-session/stop/{session_id}")
async def stop_random_atom_addition(session_id: str):
    session = get_session(session_id)
    return {"status": "stopping" if stop_atom_addition_relaxation(session) else "idle"}


@app.post("/api/add-session/finish/{session_id}")
async def finish_random_atom_addition(session_id: str):
    session = get_session(session_id)
    require_editable(session, "Random atom insertion", allow_atom_addition=True)
    try:
        result = finish_atom_addition(session)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    data = session_update_to_json(session)
    data["metadata"]["atom_addition_result"] = result
    return data


@app.post("/api/add-session/cancel/{session_id}")
async def cancel_random_atom_addition(session_id: str):
    session = get_session(session_id)
    require_editable(session, "Random atom insertion", allow_atom_addition=True)
    cancel_atom_addition(session)
    return session_update_to_json(session)


@app.post("/api/add/{session_id}")
async def add_atoms(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    require_editable(session, "Adding atoms")
    require_no_atom_addition(session, "adding a separate atom")
    sync_session_frame_from_payload(session, payload)
    symbols = payload.get("symbols")
    positions = payload.get("positions")
    base_symbols = payload.get("base_symbols")
    if symbols is None and "symbol" in payload:
        symbols = [payload["symbol"]]
        positions = [payload["position"]]
        base_symbols = [payload.get("base_symbol")]
    if not symbols or not positions or len(symbols) != len(positions):
        raise HTTPException(status_code=400, detail="symbols and positions must have the same non-zero length")
    if base_symbols is None:
        base_symbols = [None] * len(symbols)
    if len(base_symbols) != len(symbols):
        raise HTTPException(status_code=400, detail="base_symbols must match symbols when provided")

    session.push_history()
    labels = atom_labels(session.working_atoms)
    for symbol, position, base_symbol in zip(symbols, positions, base_symbols):
        label = normalize_atom_type_label(symbol)
        if not label:
            raise HTTPException(status_code=400, detail="Atom type label cannot be empty.")
        labels.append(label)
        atom_symbol = (
            base_symbol_for_atom_type(base_symbol)
            if base_symbol
            else base_symbol_for_atom_type(label)
        )
        session.working_atoms.append(Atom(atom_symbol, position=position))
    set_atom_labels(session.working_atoms, labels)
    session.config["empty_workspace"] = False
    session.invalidate_trajectory_layout()
    session.sync_current_frame()
    session.refresh_trajectory_identity()
    return session_update_to_json(session)


@app.post("/api/delete/{session_id}")
async def delete_atoms(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    require_editable(session, "Deleting atoms")
    sync_session_frame_from_payload(session, payload)
    scope = edit_frame_scope(payload)
    indices = edit_atom_indices(payload.get("indices", []), len(session.working_atoms))
    if not indices:
        return session_update_to_json(session)

    # Prepare all affected frames before committing any mutation or history.
    if scope == "all" and session.trajectory_frames:
        frames = [session.working_atoms if i == session.current_frame else frame
                  for i, frame in enumerate(session.trajectory_frames)]
        changed = [delete_indices_from_atoms(frame, [i for i in indices if i < len(frame)])
                   for frame in frames]
        session.push_history(include_trajectory=True)
        session.trajectory_frames = changed
        refresh_working_frame(session)
    else:
        changed = delete_indices_from_atoms(session.working_atoms, indices)
        session.push_history()
        session.working_atoms = changed
    session.invalidate_trajectory_layout()
    session.sync_current_frame()
    session.refresh_trajectory_identity()
    return session_update_to_json(session)


@app.post("/api/duplicate/{session_id}")
async def duplicate_atoms(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    require_editable(session, "Duplicating atoms")
    require_no_atom_addition(session, "duplicating atoms")
    sync_session_frame_from_payload(session, payload)
    indices = payload.get("indices", [])
    if not indices:
        return session_update_to_json(session)

    session.push_history()
    session.working_atoms, new_indices = duplicate_indices_in_atoms(
        session.working_atoms,
        indices,
    )
    session.config["empty_workspace"] = False
    session.invalidate_trajectory_layout()
    session.sync_current_frame()
    session.refresh_trajectory_identity()
    data = session_update_to_json(session)
    data["duplicated_indices"] = new_indices
    return data


@app.post("/api/atom-identity/{session_id}")
@app.post("/api/atom-types/{session_id}", include_in_schema=False)
async def update_atom_identity(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    require_editable(session, "Atom identity editing")
    # Appearance edits split several element/appearance groups atomically.
    # Unlike chemical identity editing, label assignments never transmute atoms.
    if "label_assignments" in payload:
        try:
            assignments = {
                int(index): normalize_atom_type_label(label)
                for index, label in payload["label_assignments"].items()
            }
        except (AttributeError, TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail="Invalid atom label assignments.") from exc
        # The browser can be editing a longer frame than the backend's last
        # loaded frame. Validate indices against the requested frame.
        sync_session_frame_from_payload(session, payload)
        if any(index < 0 or index >= len(session.working_atoms) or not label
               for index, label in assignments.items()):
            raise HTTPException(status_code=400, detail="Label assignments need valid indices and non-empty labels.")
        if not assignments:
            return session_update_to_json(session)

        def assign_labels(atoms):
            labels = atom_labels(atoms)
            for index, label in assignments.items():
                if index < len(labels):
                    labels[index] = label
            return set_atom_identity_arrays_on_atoms(atoms, labels)

        session.push_history(include_trajectory=True, include_original=True)
        set_current_payload_positions(session, payload)
        apply_all_frames(session, assign_labels)
        session.original_frames = [assign_labels(frame) for frame in session.original_frames]
        session.original_atoms = assign_labels(session.original_atoms)
        session.invalidate_trajectory_layout()
        session.refresh_trajectory_identity()
        return session_update_to_json(session)
    try:
        indices = sorted({int(index) for index in payload.get("indices", [])})
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="Atom indices must be integers.") from exc
    label = payload.get("label", "")
    if not indices:
        return session_update_to_json(session)

    sync_session_frame_from_payload(session, payload)
    session.push_history(include_trajectory=True, include_original=True)
    set_current_payload_positions(session, payload)
    base_symbol = payload.get("base_symbol")
    apply_all_frames(
        session,
        lambda atoms: update_atom_identity_where_present(
            atoms,
            indices,
            label,
            base_symbol,
        ),
    )
    session.original_frames = [
        update_atom_identity_where_present(frame, indices, label, base_symbol)
        for frame in session.original_frames
    ]
    session.original_atoms = update_atom_identity_where_present(
        session.original_atoms,
        indices,
        label,
        base_symbol,
    )
    session.invalidate_trajectory_layout()
    session.refresh_trajectory_identity()
    return session_update_to_json(session)


# Compatibility name for direct imports used before 0.0.78.
update_atom_types = update_atom_identity


@app.post("/api/constraints/{session_id}")
async def update_constraints(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    require_editable(session, "Constraint editing")
    indices = payload.get("indices", [])
    if not indices:
        return session_update_to_json(session)

    sync_session_frame_from_payload(session, payload)
    session.push_history(include_trajectory=True)
    set_current_payload_positions(session, payload)
    fix_atoms = payload.get("fix_atoms", None)
    directional_kind = payload.get("directional_kind", None)
    vector = payload.get("vector", None)
    apply_all_frames(
        session,
        lambda atoms: update_atom_constraints_where_present(
            atoms,
            indices,
            fix_atoms=fix_atoms,
            directional_kind=directional_kind,
            vector=vector,
        )
    )
    return session_update_to_json(session)


@app.post("/api/calculator/{session_id}")
async def update_calculator(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    require_editable(session, "Repulsion calculator settings")
    sync_session_frame_from_payload(session, payload)
    if not is_vase_repulsion_calculator(session.working_atoms.calc):
        raise HTTPException(
            status_code=400,
            detail="These settings are only available for the default repulsion calculator.",
        )
    configure_repulsion_calculators(
        session,
        device=payload.get("device"),
        cpu_threads=payload.get("cpu_threads"),
        cutoff_mode=payload.get("cutoff_mode"),
        cutoff_basis=payload.get("cutoff_basis"),
        cutoff_distance=payload.get("cutoff_distance"),
        cutoff_scale=payload.get("cutoff_scale"),
        pair_cutoffs=payload.get("pair_cutoffs"),
        k_repulsion=payload.get("k_repulsion"),
    )
    session.sync_current_frame()
    return session_update_to_json(session)


@app.post("/api/frame/{session_id}")
async def set_frame(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    require_no_atom_addition(session, "changing trajectory frames")
    require_no_registry_relaxation(session, "changing trajectory frames")
    try:
        frame_index = _validated_frame_index(session, payload.get("index", 0))
        session.set_frame(frame_index)
    except (IndexError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if session.trajectory_source is not None:
        return {
            **molecule_id_payload(session.working_atoms),
            "positions": session.working_atoms.get_positions().astype(float).tolist(),
            "cell": np.asarray(session.working_atoms.cell.array, dtype=float).tolist(),
            "cell_origin": np.asarray(session.working_atoms.get_celldisp()).reshape(3).tolist(),
            "pbc": np.asarray(session.working_atoms.pbc, dtype=bool).tolist(),
            "metadata": {
                "positions_only": True,
                "frame_count": session.frame_count,
                "current_frame": session.current_frame,
                "virtual_trajectory": True,
                "units": session.working_atoms.info.get("v_ase_position_unit", "angstrom"),
            },
        }
    return session_atoms_to_json(session, include_inline_trajectory=False)




def _atom_scalar_frame_atoms(session: EditorSession, frame_index: int):
    # Atoms.copy() drops SinglePointCalculator results. Read-only scalar and
    # force analysis must retain stored results, without running a calculator.
    source = _stored_atom_property_frame_atoms(session, frame_index)
    copied = source.copy()
    # Some analyses replace the copy's positions with the displayed frame.
    # Preserve that isolation while borrowing stored results for read-only
    # property access; do not reconstruct/reset a repulsion calculator here.
    copied.calc = source.calc
    return copied


def _stored_atom_property_frame_atoms(session: EditorSession, frame_index: int):
    """Return a lock-protected frame without dropping its stored calculator."""

    if frame_index < 0 or frame_index >= session.frame_count:
        raise IndexError(
            f"Frame index {frame_index} is out of range for {session.frame_count} frames."
        )
    if frame_index == session.current_frame:
        return session.working_atoms
    if session.trajectory_source is not None:
        return session.trajectory_source.read_atoms(frame_index)
    if session.trajectory_frames:
        return session.trajectory_frames[frame_index]
    if frame_index == 0:
        return session.working_atoms
    raise IndexError("The requested trajectory frame is unavailable.")


def _fast_trajectory_scalar_values(
    session: EditorSession,
    frame_index: int,
    field_id: str,
):
    if frame_index == session.current_frame:
        return None
    reader = getattr(session.trajectory_source, "read_scalar_values", None)
    if not callable(reader):
        return None
    return reader(frame_index, field_id)


def calculate_displacements(session: EditorSession, payload: Dict[str, Any]):
    frame_count = session.frame_count
    if frame_count <= 1:
        return {
            "status": "unavailable",
            "message": "Displacement analysis requires at least two trajectory frames.",
            "frame_count": frame_count,
        }

    current_index = _validated_frame_index(session, payload.get("frame_index", session.current_frame))
    reference_mode = str(payload.get("reference_mode", "previous")).strip().lower()
    if reference_mode == "previous":
        if current_index <= 0:
            return {
                "status": "unavailable",
                "message": "The first frame has no previous-frame displacement.",
                "frame_count": frame_count,
                "current_frame": current_index,
            }
        reference_index = current_index - 1
    elif reference_mode == "frame":
        reference_index = _validated_frame_index(
            session, payload.get("reference_frame", 0), field="reference_frame",
        )
    else:
        raise HTTPException(
            status_code=400,
            detail="reference_mode must be 'previous' or 'frame'.",
        )

    current = _stored_atom_property_frame_atoms(session, current_index)
    reference = _stored_atom_property_frame_atoms(session, reference_index)
    units = displacement_length_unit(current, reference)
    current_positions = np.asarray(current.get_positions(), dtype=float)
    supplied_positions = payload.get("positions")
    if supplied_positions is not None:
        supplied = np.asarray(supplied_positions, dtype=float)
        if supplied.shape != current_positions.shape or not np.all(np.isfinite(supplied)):
            raise ValueError("Displayed positions must contain one finite xyz row per atom.")
        current_positions = supplied

    current_indices, reference_indices, mapping = displacement_correspondence(current, reference)
    warnings = []
    unmatched_current = len(current) - len(current_indices)
    unmatched_reference = len(reference) - len(reference_indices)
    if unmatched_current or unmatched_reference:
        id_name = mapping.removeprefix("particle-id:")
        warnings.append(
            f"Matched {len(current_indices)} particles by {id_name}; "
            f"{unmatched_current} current and {unmatched_reference} reference particles were unmatched."
        )
    current_mapped = current_positions[current_indices]
    reference_mapped = np.asarray(reference.get_positions(), dtype=float)[reference_indices]
    vectors = current_mapped - reference_mapped
    if not np.all(np.isfinite(vectors)):
        raise ValueError("Displacement requires finite positions in both frames.")
    use_mic = payload.get("mic", True)
    if not isinstance(use_mic, (bool, np.bool_)):
        raise ValueError("MIC must be true or false.")
    use_mic = bool(use_mic)
    mic_applied = False
    if use_mic and np.asarray(current.pbc, dtype=bool).any():
        try:
            vectors, _ = find_mic(vectors, current.cell, current.pbc)
            vectors = np.asarray(vectors, dtype=float)
            mic_applied = True
        except (ValueError, np.linalg.LinAlgError):
            warnings.append("MIC was requested but the periodic cell vectors are invalid or dependent.")

    # Vectors describe the physical current-reference displacement, while the
    # glyph anchor is the atom's current position. The renderer may add a
    # visual-only translation or displayed supercell offset to both endpoints.
    starts = current_mapped
    magnitudes = np.linalg.norm(vectors, axis=1)
    return {
        "status": "ok",
        "frame_count": frame_count,
        "current_frame": current_index,
        "reference_frame": reference_index,
        "reference_mode": reference_mode,
        "units": units,
        "mapping": mapping,
        "mapping_note": (
            "Matched by row index because the frames have no common unique particle-ID array."
            if mapping == "index" else None
        ),
        "mic_requested": use_mic,
        "mic_applied": mic_applied,
        "indices": [int(index) for index in current_indices],
        "reference_indices": [int(index) for index in reference_indices],
        "starts": starts.tolist(),
        "vectors": vectors.tolist(),
        "magnitudes": magnitudes.tolist(),
        "matched": len(current_indices),
        "unmatched_current": unmatched_current,
        "unmatched_reference": unmatched_reference,
        "stats": {
            "mean": float(np.mean(magnitudes)),
            "rms": float(np.sqrt(np.mean(magnitudes ** 2))),
            "max": float(np.max(magnitudes)),
        },
        "warnings": warnings,
    }


@app.post("/api/analysis/displacement/{session_id}")
async def displacement_analysis(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    def calculate():
        with session.mode_transition_lock:
            return calculate_displacements(session, payload)

    try:
        return await asyncio.to_thread(calculate)
    except (IndexError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/analysis/msd/{session_id}")
async def msd_analysis(session_id: str, payload: Dict[str, Any]):
    """Read the loaded MD frames only. Never seek or mutate the open structure."""
    import json
    from .msd import compute_msd, fit_msd

    session = get_session(session_id)

    class Frames:
        def __len__(self):
            return session.frame_count

        def __getitem__(self, index):
            return _stored_atom_property_frame_atoms(session, index)

    def calculate():
        with session.mode_transition_lock:
            if session.is_relaxing or session.relaxation_mode_active:
                raise ValueError("Finish relaxation before analyzing the saved MD frames.")
            if session.config.get("interpolated_frames"):
                raise ValueError("Interpolated images are not MD samples. Load the original MD trajectory.")
            revision = session.scientific_content_identity()
            if payload.get("revision") not in (None, revision):
                raise ValueError("The trajectory changed. Reopen the MSD plot.")
            allowed = {"indices", "label", "element", "selection_frame", "mic", "origins",
                       "frame_interval_fs"}
            keys = {"axes", "fit_start", "fit_end"}
            if payload.keys() - allowed - keys - {"revision", "frame_labels"}:
                raise ValueError("Unsupported MSD option.")
            options = {k: payload[k] for k in allowed if k in payload}
            labels = payload.get("frame_labels")
            if labels is not None and (not isinstance(labels, list)
                                       or any(not isinstance(x, str) for x in labels)):
                raise ValueError("Selection frame labels must be a list of strings.")
            if "indices" in options and not isinstance(options["indices"], list):
                raise ValueError("Indices must be a list.")
            for field in ("label", "element"):
                if field in options and not isinstance(options[field], str):
                    raise ValueError("Label and element must be strings.")
            # One compact cache entry per document. Navigation never changes
            # this digest. Editing, replacing, matching or trimming frames does.
            key = (revision, json.dumps([options, labels], sort_keys=True, allow_nan=False))
            cached = getattr(session, "_msd_cache", None)
            if cached is not None and cached[0] == key:
                series = cached[1]
            else:
                series = compute_msd(Frames(), **options,
                                     get_labels=None if labels is None else lambda frame, i: labels)
                if revision != session.scientific_content_identity():
                    raise ValueError("Trajectory changed during analysis. Reopen the MSD plot.")
                session._msd_cache = (key, series)
            return dict(fit_msd(series, **{k: payload[k] for k in keys if k in payload}),
                        revision=revision)

    try:
        return await asyncio.to_thread(calculate)
    except (ValueError, IndexError, TypeError, OSError, ArithmeticError, np.linalg.LinAlgError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/analysis/atom-scalars/catalog/{session_id}")
async def per_atom_scalar_catalog(session_id: str, frame_index: int | None = None):
    session = get_session(session_id)

    def discover():
        with session.mode_transition_lock:
            index = session.current_frame if frame_index is None else int(frame_index)
            atoms = _atom_scalar_frame_atoms(session, index)
            return {
                "frame_index": index,
                "atom_count": len(atoms),
                "fields": atom_scalar_catalog(atoms),
            }

    try:
        return await asyncio.to_thread(discover)
    except (IndexError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/analysis/frame-properties/{session_id}")
async def stored_frame_properties(
    session_id: str, frame_index: int | None = None, include_arrays: bool = False,
):
    """Read exact stored frame properties without evaluating a calculator."""
    session = get_session(session_id)

    def inspect():
        with session.mode_transition_lock:
            index = session.current_frame if frame_index is None else int(frame_index)
            atoms = _stored_atom_property_frame_atoms(session, index)
            forces = atom_force_vectors(atoms)
            arrays = {
                "tags": atoms.get_tags(),
                "charges": atoms.get_initial_charges(),
                "magmoms": atoms.get_initial_magnetic_moments(),
            }
            counts = {
                "tags": len(atoms),
                "charges": int(np.count_nonzero(np.isfinite(arrays["charges"]))),
                "magneticMoments": int(np.count_nonzero(np.isfinite(arrays["magmoms"]))),
                "forces": 0 if forces is None else int(np.count_nonzero(np.all(np.isfinite(forces), axis=1))),
            }
            result = {"frame_index": index, "atom_count": len(atoms), "property_counts": counts}
            if forces is not None:
                result["force_units"] = atom_force_unit(atoms)
                result["force_convention"] = "raw"
            if include_arrays:
                arrays["forces"] = np.full((len(atoms), 3), np.nan) if forces is None else forces
                result["arrays"] = {
                    key: np.where(np.isfinite(value), value, None).tolist()
                    for key, value in arrays.items()
                }
            return result

    try:
        return await asyncio.to_thread(inspect)
    except (IndexError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/analysis/atom-properties/{session_id}/{atom_index}")
async def per_atom_properties(
    session_id: str,
    atom_index: int,
    frame_index: int | None = None,
):
    """Return one atom's stored ASE arrays and calculator results lazily."""

    session = get_session(session_id)

    def inspect():
        with session.mode_transition_lock:
            index = session.current_frame if frame_index is None else int(frame_index)
            atoms = _stored_atom_property_frame_atoms(session, index)
            if atom_index < 0 or atom_index >= len(atoms):
                raise IndexError(
                    f"Atom index {atom_index} is out of range for frame {index} "
                    f"with {len(atoms)} atoms."
                )
            return {
                "frame_index": index,
                "atom_index": int(atom_index),
                "atom_count": len(atoms),
                "properties": atom_property_snapshot(atoms, atom_index),
            }

    try:
        return await asyncio.to_thread(inspect)
    except (IndexError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _session_atom_scalar_values(session: EditorSession, payload: Dict[str, Any]):
    field_id = str(payload.get("field_id") or "").strip()
    if not field_id:
        raise ValueError("field_id is required.")
    requested_frame = _validated_frame_index(session, payload.get("frame_index", session.current_frame))
    requested_all_frames = bool(payload.get("all_frames", False))

    with session.mode_transition_lock:
        current_atoms = None
        atom_count = (
            int(session.trajectory_source.natoms)
            if session.trajectory_source is not None
            and hasattr(session.trajectory_source, "natoms")
            else len(_atom_scalar_frame_atoms(session, requested_frame))
        )
        can_cache_trajectory = (
            requested_all_frames
            and session.frame_count > 1
            and trajectory_layout_compatible(session)
            and session.frame_count * atom_count <= MAX_ATOM_SCALAR_CACHE_VALUES
        )
        if not can_cache_trajectory:
            fast_values = _fast_trajectory_scalar_values(session, requested_frame, field_id)
            if fast_values is not None:
                return requested_frame, np.asarray(fast_values, dtype=np.float32).reshape(1, atom_count)
            current_atoms = _atom_scalar_frame_atoms(session, requested_frame)
            try:
                values = atom_scalar_values(current_atoms, field_id).reshape(1, atom_count)
            except ValueError:
                # A field may be absent from one trajectory frame. Keep its
                # identity/range stable and render that frame as uncolored.
                values = np.full((1, atom_count), np.nan, dtype=np.float32)
            return requested_frame, values

        values = np.full((session.frame_count, atom_count), np.nan, dtype=np.float32)
        for index in range(session.frame_count):
            fast_values = _fast_trajectory_scalar_values(session, index, field_id)
            if fast_values is not None:
                values[index] = fast_values
                continue
            atoms = _atom_scalar_frame_atoms(session, index)
            if len(atoms) != atom_count:
                raise ValueError("Trajectory atom counts differ; this field cannot be cached across frames.")
            try:
                values[index] = atom_scalar_values(atoms, field_id)
            except ValueError:
                # Calculator and custom arrays may be absent from individual frames.
                # NaN keeps those frames explicit instead of substituting misleading data.
                continue
        return 0, values


@app.post("/api/analysis/atom-scalars/values/{session_id}")
async def per_atom_scalar_values(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    try:
        start_frame, values = await asyncio.to_thread(_session_atom_scalar_values, session, payload)
    except (IndexError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    # Frame scalars may alias editable arrays. A trajectory already owns its data.
    packed = (np.array(values, dtype=np.float32, order="C", copy=True)
              if len(values) == 1 else values)
    return _packed_response(
        packed,
        headers={
            "X-V-Ase-Frames": str(packed.shape[0]),
            "X-V-Ase-Atoms": str(packed.shape[1]),
            "X-V-Ase-Start-Frame": str(start_frame),
            "X-V-Ase-Dtype": "float32",
            "X-V-Ase-Cache": "trajectory" if packed.shape[0] > 1 else "frame",
        },
    )


def _session_force_vector_values(session: EditorSession, payload: Dict[str, Any]):
    requested_frame = _validated_frame_index(session, payload.get("frame_index", session.current_frame))
    requested_all_frames = bool(payload.get("all_frames", False))

    with session.mode_transition_lock:
        current_atoms = _atom_scalar_frame_atoms(session, requested_frame)
        atom_count = len(current_atoms)
        can_cache_trajectory = (
            requested_all_frames
            and session.frame_count > 1
            and trajectory_layout_compatible(session)
            and session.frame_count * atom_count * 3 <= MAX_FORCE_VECTOR_CACHE_VALUES
        )
        frame_indices = range(session.frame_count) if can_cache_trajectory else (requested_frame,)
        start_frame = 0 if can_cache_trajectory else requested_frame
        values = np.full((len(frame_indices), atom_count, 3), np.nan, dtype=np.float32)
        for output_index, frame_index in enumerate(frame_indices):
            fast_reader = getattr(session.trajectory_source, "read_force_vectors", None)
            vectors = None
            if callable(fast_reader) and frame_index != session.current_frame:
                vectors = fast_reader(frame_index)
            if vectors is None:
                atoms = current_atoms if frame_index == requested_frame else _atom_scalar_frame_atoms(
                    session, frame_index
                )
                if len(atoms) != atom_count:
                    raise ValueError(
                        "Trajectory atom counts differ; force vectors cannot be cached across frames."
                    )
                vectors = atom_force_vectors(atoms)
            if vectors is not None:
                values[output_index] = vectors
        return start_frame, values


@app.post("/api/analysis/force-vectors/{session_id}")
async def per_atom_force_vectors(session_id: str, payload: Dict[str, Any]):
    """Return stored frame forces as compact float32 Cartesian vectors."""

    session = get_session(session_id)
    try:
        start_frame, values = await asyncio.to_thread(
            _session_force_vector_values, session, payload
        )
    except (IndexError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    packed = np.asarray(values, dtype=np.float32, order="C")
    return _packed_response(
        packed,
        headers={
            "X-V-Ase-Frames": str(packed.shape[0]),
            "X-V-Ase-Atoms": str(packed.shape[1]),
            "X-V-Ase-Start-Frame": str(start_frame),
            "X-V-Ase-Dtype": "float32",
            "X-V-Ase-Cache": "trajectory" if packed.shape[0] > 1 else "frame",
        },
    )


def _session_atom_scalar_range(session: EditorSession, payload: Dict[str, Any]):
    field_id = str(payload.get("field_id") or "").strip()
    if not field_id:
        raise ValueError("field_id is required.")
    requested_frame = _validated_frame_index(session, payload.get("frame_index", session.current_frame))
    requested_all_frames = bool(payload.get("all_frames", False))
    requested_indices = payload.get("indices")

    with session.mode_transition_lock:
        current_atoms = _atom_scalar_frame_atoms(session, requested_frame)
        if requested_indices is None:
            selected = None
        else:
            if not isinstance(requested_indices, list):
                raise ValueError("indices must be a list when a selected-atom range is requested.")
            selected = np.asarray(sorted({int(index) for index in requested_indices}), dtype=np.int64)
            if selected.size == 0:
                raise ValueError("Select at least one atom before fitting a selected-atom color range.")
            if selected[0] < 0 or (not requested_all_frames and selected[-1] >= len(current_atoms)):
                raise ValueError("A selected atom index is outside the current structure.")

        frame_indices = (
            range(session.frame_count)
            if requested_all_frames and session.frame_count > 1
            else (requested_frame,)
        )
        minimum = np.inf
        maximum = -np.inf
        finite_count = 0
        frames_with_values = 0
        missing_frames = 0

        for index in frame_indices:
            fast_values = _fast_trajectory_scalar_values(session, index, field_id)
            if fast_values is not None:
                values = np.asarray(fast_values, dtype=np.float64)
            else:
                atoms = _atom_scalar_frame_atoms(session, index)
                try:
                    values = np.asarray(atom_scalar_values(atoms, field_id), dtype=np.float64)
                except ValueError:
                    missing_frames += 1
                    continue
            if selected is not None:
                valid = selected[selected < values.shape[0]]
                if valid.size == 0:
                    missing_frames += 1
                    continue
                values = values[valid]
            finite = values[np.isfinite(values)]
            if finite.size == 0:
                missing_frames += 1
                continue
            frames_with_values += 1
            finite_count += int(finite.size)
            minimum = min(minimum, float(np.min(finite)))
            maximum = max(maximum, float(np.max(finite)))

        if finite_count == 0:
            target = "trajectory" if requested_all_frames else "current frame"
            raise ValueError(f"The selected per-atom property has no finite values in the {target}.")
        if minimum == maximum:
            padding = max(1e-12, abs(minimum) * 1e-6)
            minimum -= padding
            maximum += padding
        return {
            "field_id": field_id,
            "scope": "selected" if selected is not None else "all",
            "range_mode": "trajectory" if requested_all_frames and session.frame_count > 1 else "current",
            "minimum": minimum,
            "maximum": maximum,
            "finite_values": finite_count,
            "frames_scanned": len(frame_indices),
            "frames_with_values": frames_with_values,
            "missing_frames": missing_frames,
        }


@app.post("/api/analysis/atom-scalars/range/{session_id}")
async def per_atom_scalar_range(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    try:
        return await asyncio.to_thread(_session_atom_scalar_range, session, payload)
    except (IndexError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/analysis/colormaps/{session_id}")
async def registered_colormaps(session_id: str):
    get_session(session_id)
    return await asyncio.to_thread(colormap_catalog)


@app.post("/api/analysis/colormaps/{session_id}")
async def sampled_colormap(session_id: str, payload: Dict[str, Any]):
    get_session(session_id)
    try:
        return await asyncio.to_thread(
            colormap_lut,
            str(payload.get("name") or "viridis"),
            int(payload.get("samples", 256)),
            bool(payload.get("reverse", False)),
        )
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _crystallinity_frames(session, payload):
    from .crystallinity import capabilities, describe_frame

    if payload == {"capabilities": True}:
        return capabilities()
    if payload.get("inspect") is True:
        from .crystallinity import inspect_shells
        with session.mode_transition_lock:
            index = _validated_frame_index(session, payload.get("frame"))
            source = _stored_atom_property_frame_atoms(session, index).copy()
        return inspect_shells(source)
    indices = payload.get("frames")
    detail = payload.get("detail", True)
    options = payload.get("options", {})
    if not isinstance(detail, bool) or not isinstance(options, dict):
        raise ValueError("Invalid analysis request.")
    # Return small maps with their statistics so the GUI can scrub a short
    # trajectory without recomputing each frame. Keep full responses bounded.
    limit = 16 if detail else 32
    if not isinstance(indices, list) or not 1 <= len(indices) <= limit:
        raise ValueError(f"Request between 1 and {limit} frames.")
    if set(options) - {"method", "neighbors", "degree", "k", "cutoff"}:
        raise ValueError("Unknown local crystallinity option.")
    with session.mode_transition_lock:
        revision = session.scientific_content_identity()
        if payload.get("revision") not in (None, revision):
            raise ValueError("Structure changed. Run Local crystallinity again.")
        indices = [_validated_frame_index(session, i) for i in indices]
    rows = []
    sites = 0
    for i in indices:
        with session.mode_transition_lock:
            atoms = _stored_atom_property_frame_atoms(session, i).copy()
        sites += len(atoms)
        if detail and len(indices) > 1 and sites > 150_000:
            raise ValueError("Request smaller batches of local maps.")
        rows.append(describe_frame(atoms, i, options, detail=detail))
    with session.mode_transition_lock:
        if session.scientific_content_identity() != revision:
            raise ValueError("Structure changed during analysis. Run it again.")
    return {"revision": revision, "frames": rows}


@app.post("/api/analysis/crystallinity/{session_id}")
async def crystallinity_analysis(session_id: str, payload: Dict[str, Any]):
    try:
        return await asyncio.to_thread(_crystallinity_frames, get_session(session_id), payload)
    except (ValueError, IndexError, TypeError, RuntimeError, ImportError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/lammps/preview/{session_id}")
@app.post("/api/lammps/apply/{session_id}")
async def lammps_settings(session_id: str, payload: Dict[str, Any], request: Request):
    from .lammps_metadata import configure
    session=get_session(session_id)
    commit="/apply/" in request.url.path
    def run():
        with session.mode_transition_lock:
            if commit:
                require_no_registry_relaxation(session, "Change LAMMPS settings")
                if payload.get("identity")!=session.scientific_content_identity():
                    raise ValueError("The trajectory changed. Review the settings again.")
            report=configure(session,payload,commit=commit)
            if commit:
                return session_atoms_to_json(session)
            report["identity"]=session.scientific_content_identity()
            return report
    try:
        return await asyncio.to_thread(run)
    except (KeyError,IndexError,TypeError,ValueError,OverflowError) as exc:
        raise HTTPException(status_code=400,detail=str(exc)) from exc


def _calculate_session_rdf(session: EditorSession, payload: Dict[str, Any]):
    with session.mode_transition_lock:
        frame_index = _validated_frame_index(session, payload.get("frame_index", session.current_frame))
        if payload.get("scope","current")!="current":
            from .analysis import trajectory_rdf
            if "overlay_id" in payload or session.config.get("interpolated_frames"):
                raise ValueError("Use stored MD frames without overlays or interpolation.")
            first,last,stride=1,session.frame_count,1
            if payload["scope"]=="range":
                first,last,stride=(payload[k] for k in ("start","end","stride"))
                if any(type(v) is not int for v in (first,last,stride)) or not (1<=first<=last<=session.frame_count and stride>0):
                    raise ValueError("Choose a valid inclusive frame range and positive stride.")
            elif payload["scope"]!="all":
                raise ValueError("Unknown RDF scope.")
            class Frames:
                def __getitem__(self,i):
                    return _stored_atom_property_frame_atoms(session,i)
            return trajectory_rdf(Frames(),range(first-1,last,stride),
                **{k:payload[k] for k in ("cutoff","bins","pair_mode","active_pairs","use_pbc","group_by","convention","coordination","reduced") if k in payload})
        # Analysis requests must not move the live editor session. This also
        # permits trajectory RDF frames to be prefetched safely while the GUI
        # remains on the frame chosen by the user.
        if "overlay_id" in payload:
            rows = session.structure_overlays.get(str(frame_index), [])
            row = next((item for item in rows if item["id"] == payload["overlay_id"]), None)
            if row is None:
                raise ValueError("Choose a structure on the current frame.")
            if payload.get("positions") is not None or payload.get("labels") is not None:
                raise ValueError("Overlay distributions use the saved structure coordinates and labels.")
            atoms = overlays.structure(row)
        else:
            atoms = _atom_scalar_frame_atoms(session, frame_index)
    labels = payload.get("labels")
    if labels is not None:
        if not isinstance(labels, list) or len(labels) != len(atoms) or any(
            not isinstance(label, str) or not normalize_atom_type_label(label) for label in labels
        ):
            raise ValueError("Displayed RDF labels must contain one nonempty label per atom.")
        set_atom_labels(atoms, labels)
    supplied_positions = payload.get("positions")
    if supplied_positions is not None:
        positions = np.asarray(supplied_positions, dtype=float)
        if positions.shape != (len(atoms), 3) or not np.all(np.isfinite(positions)):
            raise ValueError("Displayed RDF positions must contain one finite xyz row per atom.")
        atoms.set_positions(positions, apply_constraint=False)
    requested_cutoff = payload.get("cutoff")
    cutoff = (
        None
        if requested_cutoff is None or requested_cutoff == ""
        else float(requested_cutoff)
    )
    return calculate_rdf(
        atoms,
        cutoff=cutoff,
        bins=payload.get("bins", 200),
        pair_mode=str(payload.get("pair_mode") or "active"),
        active_pairs=payload.get("active_pairs") or [],
        frame_index=frame_index,
        use_pbc=payload.get("use_pbc", True),
        **{k:payload[k] for k in ("group_by","convention","coordination","reduced") if k in payload}
    )


@app.post("/api/analysis/rdf/{session_id}")
async def radial_distribution_analysis(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    try:
        result = await asyncio.to_thread(_calculate_session_rdf, session, payload)
    except (IndexError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result.payload()


@app.post("/api/analysis/rdf-csv/{session_id}")
async def radial_distribution_csv(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    try:
        result = await asyncio.to_thread(_calculate_session_rdf, session, payload)
    except (IndexError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(
        content=rdf_csv(result),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="v_ase_rdf.csv"'},
    )


@app.post("/api/analysis/commensurate-csv/{session_id}")
async def commensurate_candidate_csv(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    try:
        signature = _commensurate_search_signature(session, payload)
        cached = session.commensurate_search_cache or {}
        result = (
            cached["result"]
            if cached.get("signature") == signature and isinstance(cached.get("result"), dict)
            else await asyncio.to_thread(_run_commensurate_search, session, payload)
        )
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(
        content=commensurate_csv(result),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="v_ase_commensurate.csv"'},
    )


def _calculate_session_registry(
    session: EditorSession,
    payload: Dict[str, Any],
    progress_callback=None,
):
    with session.mode_transition_lock:
        sync_session_frame_from_payload(session, payload)
        active_mode = session.registry_relaxation
        atoms = (
            copy_atoms_with_calc(active_mode.baseline_atoms)
            if active_mode is not None
            else session.working_atoms.copy()
        )
        positions = payload.get("positions")
        if positions is not None and active_mode is None:
            coordinates = np.asarray(positions, dtype=float)
            if coordinates.shape != (len(atoms), 3) or not np.all(np.isfinite(coordinates)):
                raise ValueError("Registry-map positions must match the current atom count.")
            atoms.set_positions(coordinates, apply_constraint=False)
    return calculate_registry_map(
        atoms,
        payload.get("selected_indices") or [],
        grid_x=int(payload.get("grid_x", 32)),
        grid_y=int(payload.get("grid_y", 32)),
        metric=str(payload.get("metric") or "short-contact"),
        pair_cutoffs=payload.get("pair_cutoffs") or {},
        hkl=payload.get("hkl") or [0, 0, 1],
        progress_callback=progress_callback,
    )


@app.post("/api/analysis/registry/{session_id}")
async def registry_analysis(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    job_id = str(payload.get("job_id") or uuid.uuid4())

    def progress(value: float, stage: str) -> None:
        ws_manager.broadcast_sync({
            "type": "analysis_progress",
            "analysis": "registry",
            "job_id": job_id,
            "progress": float(value),
            "stage": str(stage),
        }, session_id=session_id)

    try:
        result = await asyncio.to_thread(
            _calculate_session_registry,
            session,
            payload,
            progress,
        )
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    response = result.payload()
    response["job_id"] = job_id
    return response


@app.post("/api/analysis/registry-csv/{session_id}")
async def registry_analysis_csv(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    try:
        result = await asyncio.to_thread(_calculate_session_registry, session, payload)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(
        content=registry_map_csv(result),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="v_ase_registry_map.csv"'},
    )


@app.post("/api/registry-relax/start/{session_id}")
async def start_registry_relaxation(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    require_editable(session, "rigid translation relaxation")
    sync_session_frame_from_payload(session, payload)
    positions = payload.get("positions")
    if positions is not None:
        coordinates = np.asarray(positions, dtype=float)
        if coordinates.shape != (len(session.working_atoms), 3) or not np.all(np.isfinite(coordinates)):
            raise HTTPException(status_code=400, detail="Registry positions must match the current atom count.")
        session.working_atoms.set_positions(coordinates, apply_constraint=False)
        session.sync_current_frame()
    try:
        summary = start_registry_relaxation_mode(
            session,
            payload.get("selected_indices") or [],
            payload.get("hkl") or [0, 0, 1],
            payload.get("translation_space") or payload.get("space") or "plane",
            float(payload.get("max_displacement", payload.get("maxDisplacement", 5.0))),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    data = session_update_to_json(session)
    data["metadata"]["registry_relaxation"] = summary
    return data


@app.post("/api/registry-relax/run/{session_id}")
async def run_registry_relaxation_endpoint(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    require_editable(
        session,
        "rigid translation relaxation",
        allow_registry_relaxation=True,
    )
    calculator = payload.get("calculator") or {}
    if is_vase_repulsion_calculator(session.working_atoms.calc):
        configure_repulsion_calculators(
            session,
            device=calculator.get("device"),
            cpu_threads=calculator.get("cpu_threads"),
            cutoff_mode=calculator.get("cutoff_mode"),
            cutoff_distance=calculator.get("cutoff_distance"),
            cutoff_scale=calculator.get("cutoff_scale"),
            pair_cutoffs=calculator.get("pair_cutoffs"),
            k_repulsion=calculator.get("k_repulsion"),
        )
        mode = session.registry_relaxation
        if mode is not None and is_vase_repulsion_calculator(mode.baseline_atoms.calc):
            mode.baseline_atoms.calc.configure(
                device=calculator.get("device"),
                cpu_threads=calculator.get("cpu_threads"),
                cutoff_mode=calculator.get("cutoff_mode"),
                cutoff_distance=calculator.get("cutoff_distance"),
                cutoff_scale=calculator.get("cutoff_scale"),
                pair_cutoffs=calculator.get("pair_cutoffs"),
                k_repulsion=calculator.get("k_repulsion"),
            )
    try:
        return run_registry_relaxation(session, payload)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/api/registry-relax/stop/{session_id}")
async def stop_registry_relaxation_endpoint(session_id: str):
    session = get_session(session_id)
    return {"status": "stopping" if stop_registry_relaxation(session) else "idle"}


@app.post("/api/registry-relax/translate/{session_id}")
async def translate_registry_relaxation_endpoint(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    require_editable(
        session,
        "rigid translation",
        allow_registry_relaxation=True,
    )
    try:
        summary = set_registry_translation(session, payload.get("coordinates") or [])
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    data = session_update_to_json(session)
    data["metadata"]["registry_relaxation"] = summary
    return data


@app.post("/api/registry-relax/finish/{session_id}")
async def finish_registry_relaxation_endpoint(session_id: str):
    session = get_session(session_id)
    require_editable(
        session,
        "rigid translation relaxation",
        allow_registry_relaxation=True,
    )
    try:
        result = finish_registry_relaxation_mode(session)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    data = session_update_to_json(session)
    data["metadata"]["registry_relaxation_result"] = result
    return data


@app.post("/api/registry-relax/cancel/{session_id}")
async def cancel_registry_relaxation_endpoint(session_id: str):
    session = get_session(session_id)
    require_editable(
        session,
        "rigid translation relaxation",
        allow_registry_relaxation=True,
    )
    cancel_registry_relaxation_mode(session)
    return session_update_to_json(session)


@app.post("/api/done/{session_id}")
async def done(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    require_no_atom_addition(session, "closing the editor")
    require_no_registry_relaxation(session, "closing the editor")
    sync_session_frame_from_payload(session, payload)
    if not is_viz_only(session):
        positions = np.array(payload["positions"])
        set_projected_positions(session.working_atoms, positions, apply_constraint=payload_apply_constraint(payload))
        session.sync_current_frame()
    session.result_atoms = session.working_atoms.copy()
    if session.working_atoms.calc:
        session.result_atoms.calc = copy_calculator(session.working_atoms.calc)
        
    session.done_event.set()
    return {"status": "ok"}


@app.post("/api/supercell/apply/{session_id}")
async def apply_supercell(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    require_editable(session, "Setting a supercell as the editable cell")
    sync_session_frame_from_payload(session, payload)
    reps = [int(v) for v in payload.get("reps", [1, 1, 1])]
    validate_supercell_request(session, reps)
    repeated_volumes = [
        dataset.replicated(reps)
        for dataset in session.volumetric_datasets
    ]
    _commit_supercell_frames(session, payload, lambda atoms: repeat_atoms_as_supercell(atoms, reps))
    session.volumetric_datasets = repeated_volumes
    session.invalidate_trajectory_layout()
    return session_update_to_json(session)


def _commit_supercell_frames(session, payload, transform):
    # A constraint can make one frame incompatible. Validate and stage the
    # whole trajectory before updating the working coordinates or undo stack.
    current = copy_atoms_with_calc(session.working_atoms, attach_default=False)
    if payload.get("positions") is not None:
        set_projected_positions(current, np.array(payload["positions"]), apply_constraint=payload_apply_constraint(payload))
    frames = [
        transform(current if index == session.current_frame else frame)
        for index, frame in enumerate(session.trajectory_frames)
    ]
    working = frames[session.current_frame] if frames else transform(current)
    session.push_history(
        include_trajectory=True,
        include_volumetric=bool(session.volumetric_datasets),
    )
    if frames:
        session.trajectory_frames = frames
        refresh_working_frame(session)
    else:
        session.working_atoms = working
        session.sync_current_frame()


@app.get("/api/build/bulk/catalog/{session_id}")
async def ase_bulk_catalog(session_id: str):
    """Describe the installed ASE bulk builder without mutating the session."""
    get_session(session_id)
    return bulk_builder_catalog()


@app.post("/api/build/bulk/preview/{session_id}")
async def preview_ase_bulk(session_id: str, payload: Dict[str, Any]):
    """Validate one bulk request and return its exact generated geometry summary."""
    get_session(session_id)
    try:
        return bulk_preview_payload(payload)
    except BulkBuildError as exc:
        return exc.as_dict()


def _session_has_replaceable_content(session: EditorSession) -> bool:
    if len(session.working_atoms):
        return True
    cell = np.asarray(session.working_atoms.cell.array, dtype=float)
    return bool(cell.shape == (3, 3) and abs(float(np.linalg.det(cell))) > 1e-12)


def _replace_session_with_built_atoms(session: EditorSession, atoms: Atoms) -> None:
    """Install a generated single frame while keeping the replacement undoable."""
    attach_default = not is_viz_only(session)
    session.push_history(include_trajectory=True, include_original=True)
    original = copy_atoms_with_calc(atoms, attach_default=attach_default)
    working = copy_atoms_with_calc(atoms, attach_default=attach_default)
    session.original_atoms = copy_atoms_with_calc(
        original,
        attach_default=attach_default,
    )
    session.working_atoms = working
    session.original_frames = [copy_atoms_with_calc(
        original,
        attach_default=attach_default,
    )]
    session.trajectory_frames = [copy_atoms_with_calc(
        working,
        attach_default=attach_default,
    )]
    session.trajectory_source = None
    session.current_frame = 0
    session.structure_overlays = {}
    session.pending_overlay = None
    session.result_atoms = None
    session.commensurate_search_cache = None
    session.stop_relax = False
    session.is_relaxing = False
    session.relax_restart_requested = False
    session.relax_run_id += 1
    session.relax_params.clear()
    session.relaxation_baseline = None
    session.relaxation_mode_active = False
    session.config["empty_workspace"] = False
    session.invalidate_trajectory_layout()
    session.refresh_trajectory_identity()


@app.post("/api/build/bulk/apply/{session_id}")
async def apply_ase_bulk(session_id: str, payload: Dict[str, Any]):
    """Replace the active Edit document with a validated ASE bulk structure."""
    session = get_session(session_id)
    require_editable(session, "Building an ASE bulk structure")
    if session.volumetric_datasets:
        raise HTTPException(
            status_code=409,
            detail="Remove loaded volumetric data before replacing the structure.",
        )
    if session.commensurate_guest_atoms is not None:
        raise HTTPException(
            status_code=409,
            detail="Remove the commensurate guest structure before replacing the document.",
        )
    if session.is_relaxing or session.relaxation_mode_active:
        raise HTTPException(
            status_code=409,
            detail="Exit the active Relaxation mode before replacing the structure.",
        )
    if _session_has_replaceable_content(session) and payload.get("replace_existing") is not True:
        raise HTTPException(
            status_code=409,
            detail=(
                "This build replaces the current structure and trajectory. "
                "Confirm the replacement and retry with replace_existing=true."
            ),
        )
    try:
        atoms, normalized = build_bulk_atoms(payload)
    except BulkBuildError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    _replace_session_with_built_atoms(session, atoms)
    data = session_update_to_json(session)
    data["generated_structure"] = {
        "generator": "ase.build.bulk",
        "formula": normalized["formula"],
        "crystalstructure": normalized["effective_crystalstructure"],
        "cell_mode": normalized["cell_mode"],
    }
    return data


@app.post("/api/cell/{session_id}")
async def set_unit_cell(session_id: str, payload: Dict[str, Any]):
    """Set one explicit Cartesian 3 x 3 cell on every editable frame."""
    session = get_session(session_id)
    require_editable(session, "Setting the unit cell")
    if session.volumetric_datasets:
        raise HTTPException(
            status_code=409,
            detail="Remove loaded volumetric data before replacing its unit cell.",
        )
    try:
        cell = np.asarray(payload.get("cell"), dtype=float)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="Cell entries must be numeric.") from exc
    if cell.shape != (3, 3) or not np.all(np.isfinite(cell)):
        raise HTTPException(
            status_code=400,
            detail="Cell must be a 3 x 3 matrix of finite Cartesian values in angstrom.",
        )
    determinant = float(np.linalg.det(cell))
    if abs(determinant) <= 1e-12:
        raise HTTPException(status_code=400, detail="Cell vectors must span a non-zero volume.")
    raw_pbc = payload.get("pbc", [True, True, True])
    if not isinstance(raw_pbc, (list, tuple)) or len(raw_pbc) != 3:
        raise HTTPException(status_code=400, detail="PBC must contain three boolean values.")
    pbc = np.asarray([bool(value) for value in raw_pbc], dtype=bool)
    scale_atoms = bool(payload.get("scale_atoms", False))

    def transform(atoms):
        if scale_atoms and not np.array_equal(atoms.cell.array, cell):
            from .cell_transform import _affine_cell_change
            try:
                updated = _affine_cell_change(atoms, cell)
            except (ValueError, np.linalg.LinAlgError) as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        else:
            updated = atoms.copy()
            updated.set_cell(cell, scale_atoms=False)
        updated.set_pbc(pbc)
        if atoms.calc:
            updated.calc = copy_calculator(atoms.calc)
        return updated

    # Validate every frame before changing either the history or the session.
    if session.trajectory_frames:
        frames = [transform(frame) for frame in session.trajectory_frames]
        session.push_history(include_trajectory=True)
        session.trajectory_frames = frames
        refresh_working_frame(session)
    else:
        updated = transform(session.working_atoms)
        session.push_history(include_trajectory=True)
        session.working_atoms = updated
        session.sync_current_frame()
    session.config["empty_workspace"] = False
    session.invalidate_trajectory_layout()
    return session_update_to_json(session)


@app.post("/api/to-new-cell/{session_id}")
async def apply_to_new_cell(session_id: str, payload: Dict[str, Any]):
    """Align every frame to its own conventional cell in a single edit."""
    from .cell_transform import _align_cell

    session = get_session(session_id)
    with session.mode_transition_lock:
        require_editable(session, "Aligning the unit cell")
        if session.trajectory_source is not None:
            raise HTTPException(status_code=409, detail="Materialize the trajectory in Edit mode before aligning its cell.")
        if session.is_relaxing or session.relaxation_mode_active:
            raise HTTPException(status_code=409, detail="Finish the relaxation before aligning the unit cell.")
        if session.volumetric_datasets:
            raise HTTPException(status_code=409, detail="Remove loaded volumetric data before aligning the unit cell.")

        index = session.current_frame
        if payload.get("frame_index") is not None:
            try:
                index = _validated_frame_index(session, payload["frame_index"])
            except (IndexError, ValueError) as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

        frames = list(session.trajectory_frames)
        frames[session.current_frame] = session.working_atoms
        if payload.get("positions") is not None:
            try:
                current = copy_atoms_with_calc(frames[index], attach_default=False)
                coordinates = np.asarray(payload["positions"], dtype=float)
                if coordinates.shape != current.positions.shape or not np.all(np.isfinite(coordinates)):
                    raise ValueError("Displayed positions must be a finite N × 3 array for the active frame.")
                set_projected_positions(current, coordinates, apply_constraint=payload_apply_constraint(payload))
                frames[index] = current
            except (TypeError, ValueError, OverflowError) as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

        decimals = payload.get("decimals", 13)
        aligned_frames = []
        reflected_frames = []
        for frame_index, frame in enumerate(frames):
            try:
                aligned, reflected = _align_cell(frame, decimals)
                if aligned.calc is None and frame.calc is not None:
                    if is_vase_repulsion_calculator(frame.calc):
                        raise ValueError("An active Cartesian repulsion region cannot follow this cell alignment.")
                    if not isinstance(frame.calc, SinglePointCalculator):
                        aligned.calc = copy_calculator(frame.calc)
            except (TypeError, ValueError, OverflowError, np.linalg.LinAlgError) as exc:
                raise HTTPException(status_code=400, detail=f"Frame {frame_index + 1}: {exc}") from exc
            aligned_frames.append(aligned)
            if reflected:
                reflected_frames.append(frame_index)

        session.push_history(include_trajectory=True)
        session.trajectory_frames = aligned_frames
        session.set_frame(index)
        session.invalidate_trajectory_layout()
        session.commensurate_search_cache = None
        data = session_update_to_json(session)
        data["cell_alignment"] = {"reflected_frames": reflected_frames}
        return data


@app.post("/api/supercell/matrix/{session_id}")
async def apply_supercell_matrix(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    require_editable(session, "Applying a cell transformation")
    sync_session_frame_from_payload(session, payload)
    matrix = payload.get("matrix")
    P = validate_supercell_matrix_request(session, matrix)
    repeated_volumes = None
    if session.volumetric_datasets:
        diagonal = np.diag(np.diag(P))
        if not np.array_equal(P, diagonal) or np.any(np.diag(P) < 1):
            raise HTTPException(
                status_code=400,
                detail=(
                    "A non-diagonal cell transform cannot preserve the loaded "
                    "volumetric grid exactly. Remove the volumetric dataset or "
                    "use diagonal supercell repetitions."
                ),
            )
        repeated_volumes = [
            dataset.replicated(np.diag(P).tolist())
            for dataset in session.volumetric_datasets
        ]
    _commit_supercell_frames(session, payload, lambda atoms: make_supercell_atoms(atoms, P))
    if repeated_volumes is not None:
        session.volumetric_datasets = repeated_volumes
    session.invalidate_trajectory_layout()
    return session_update_to_json(session)


@app.post("/api/translate/{session_id}")
async def apply_translation(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    require_editable(session, "Atom translation")
    sync_session_frame_from_payload(session, payload)
    vector = payload.get("vector", [0, 0, 0])
    coordinate_mode = payload.get("coordinate_mode", "cartesian")
    scope = edit_frame_scope(payload, "all")
    indices = None if payload.get("indices") is None else edit_atom_indices(
        payload["indices"], len(session.working_atoms)
    )
    current = session.working_atoms.copy()
    current.calc = session.working_atoms.calc
    if payload.get("positions") is not None:
        set_projected_positions(current, np.asarray(payload["positions"], dtype=float), apply_constraint=payload_apply_constraint(payload))
    if scope == "all" and session.trajectory_frames:
        frames = [current if i == session.current_frame else frame
                  for i, frame in enumerate(session.trajectory_frames)]
        changed = [translate_atoms(frame, vector, coordinate_mode, indices) for frame in frames]
        session.push_history(include_trajectory=True)
        session.trajectory_frames = changed
        refresh_working_frame(session)
    else:
        changed = translate_atoms(current, vector, coordinate_mode, indices)
        session.push_history()
        session.working_atoms = changed
        session.sync_current_frame()
    session.invalidate_trajectory_layout()
    return session_update_to_json(session)


@app.post("/api/cancel/{session_id}")
async def cancel(session_id: str):
    session = get_session(session_id)
    session.cancelled = True
    session.done_event.set()
    return {"status": "ok"}

@app.websocket("/ws/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str):
    await ws_manager.connect(websocket, session_id)
    cancel_session_autoclose(session_id)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
        schedule_session_autoclose(session_id)


@app.websocket("/ws/workspace/{workspace_id}")
async def workspace_websocket_endpoint(websocket: WebSocket, workspace_id: str):
    get_workspace(workspace_id)
    client_id = str(websocket.query_params.get("client_id") or "").strip()
    connection_id = (
        f"workspace:{workspace_id}:{client_id}"
        if client_id
        else f"workspace:{workspace_id}"
    )
    cancel_workspace_autoclose(
        workspace_id,
        connected_client_id=client_id or None,
    )
    try:
        await ws_manager.connect(websocket, connection_id)
    except Exception:
        schedule_workspace_autoclose(workspace_id)
        raise
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        ws_manager.disconnect(websocket)
        schedule_workspace_autoclose(workspace_id)

# Modular endpoints for scientific features
if FASTAPI_AVAILABLE:
    from .relax import (
        clear_relaxation_trajectory,
        exit_relaxation,
        start_relaxation,
        stop_relaxation,
    )
    from .export import (
        OptionalExportDependencyError,
        VideoExportError,
        export_3dm_response,
        export_blender_response,
        export_html_response,
        export_obj_response,
        export_pickle_response,
        export_poscar_response,
        encode_export_image,
        transcode_video_file,
    )

    @app.get("/api/notebook/view/{session_id}")
    async def api_notebook_view(session_id: str):
        """Return a standalone view-only document for an inline notebook frame."""
        session = get_session(session_id)
        config = session.config or {}
        settings = config.get("initial_design_settings") or {
            "schema": "v_ase.visual_settings.v3",
            "display": {
                "showBonds": config.get("show_bonds", True) is not False,
                "showCell": config.get("show_cell", True) is not False,
                "showAxes": config.get("show_axes", True) is not False,
                "showGrid": False,
                "showOverlays": True,
                "projectionMode": "orthographic",
                "viewportBackground": "white",
                "atomRadiusScale": 0.6,
                "bondThickness": 0.25,
            },
            "applyConstraints": config.get("apply_constraint", True) is not False,
            "antiAliasing": True,
            "sphereQuality": "auto",
        }
        response = await asyncio.to_thread(
            export_html_response,
            session,
            {
                "positions": None,
                "settings": settings,
                "selection": [],
                "document_name": config.get("document_name") or "v_ase notebook view",
                "embed_project": False,
                "export_profile": {
                    "kind": "html",
                    "width": 1280,
                    "height": 720,
                    "options": {
                        "includeGrid": False,
                        "includeAxes": config.get("show_axes", True) is not False,
                        "includeCell": config.get("show_cell", True) is not False,
                        "transparentBackground": False,
                        "backgroundColor": "#ffffff",
                    },
                },
            },
        )
        response.headers["Content-Disposition"] = 'inline; filename="v_ase-notebook-view.html"'
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.post("/api/export/poscar/{session_id}")
    async def api_export_poscar(session_id: str, payload: Dict[str, Any]):
        session = get_session(session_id)
        sync_session_frame_from_payload(session, payload)
        return export_poscar_response(session, payload)

    @app.post("/api/export/pickle/{session_id}")
    async def api_export_pickle(session_id: str, payload: Dict[str, Any]):
        session = get_session(session_id)
        sync_session_frame_from_payload(session, payload)
        return export_pickle_response(session, payload)

    @app.post("/api/export/blender/{session_id}")
    async def api_export_blender(session_id: str, payload: Dict[str, Any]):
        session = get_session(session_id)
        sync_session_frame_from_payload(session, payload)
        return export_blender_response(session, payload)

    @app.post("/api/export/3dm/{session_id}")
    async def api_export_3dm(session_id: str, payload: Dict[str, Any]):
        session = get_session(session_id)
        sync_session_frame_from_payload(session, payload)
        try:
            return export_3dm_response(session, payload)
        except OptionalExportDependencyError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/export/obj/{session_id}")
    async def api_export_obj(session_id: str, payload: Dict[str, Any]):
        session = get_session(session_id)
        sync_session_frame_from_payload(session, payload)
        try:
            return export_obj_response(session, payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/export/html/{session_id}")
    async def api_export_html(session_id: str, payload: Dict[str, Any]):
        session = get_session(session_id)

        def export():
            with session.mode_transition_lock:
                sync_session_frame_from_payload(session, payload)
                return export_html_response(session, payload)

        try:
            return await asyncio.to_thread(export)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/render/cycles")
    async def api_cycles_available():
        from .cycles_render import CyclesUnavailable, cycles_executable
        try:
            cycles_executable()
        except CyclesUnavailable:
            return {"installed": False}
        return {"installed": True}

    @app.get("/api/render/cycles/devices")
    async def api_cycles_devices(request: Request):
        from .cycles_render import CyclesUnavailable, cycles_executable, gpu_models
        if request.client and request.client.host not in ("127.0.0.1", "::1", "testclient"):
            raise HTTPException(status_code=403, detail="Local workspace only.")
        try:
            return await asyncio.to_thread(gpu_models, cycles_executable())
        except CyclesUnavailable:
            return {}

    @app.post("/api/render/cycles")
    async def api_render_cycles(request: Request, progress: bool = False):
        from .cycles_render import CyclesUnavailable, MAX_REQUEST_BYTES, render_scene
        if request.client and request.client.host not in ("127.0.0.1", "::1", "testclient"):
            raise HTTPException(status_code=403, detail="Cycles is available to the local workspace.")
        body = bytearray()
        async for block in request.stream():
            body.extend(block)
            if len(body) > MAX_REQUEST_BYTES:
                raise HTTPException(status_code=413, detail="This scene exceeds the Cycles input limit.")
        try:
            document = json.loads(body)
            if not isinstance(document, dict):
                raise ValueError("Invalid Cycles scene.")
            if progress:
                from fastapi.responses import StreamingResponse
                from .cycles_render import stream_render
                return StreamingResponse(stream_render(document), media_type="application/x-v-ase-render",
                                         headers={"Cache-Control": "no-store"})
            result, device = await render_scene(document, request.is_disconnected)
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise HTTPException(status_code=400, detail=f"Invalid Cycles scene. {exc}") from exc
        except CyclesUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except InterruptedError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return Response(content=result, media_type="image/png", headers={"X-V-Ase-Render-Device": device})

    @app.post("/api/export/image/{session_id}")
    async def api_export_image(
        session_id: str,
        request: Request,
        format: str = "png",
    ):
        """Encode a rendered PNG without changing its dimensions or RGBA pixels."""
        get_session(session_id)
        declared_size = request.headers.get("content-length")
        if declared_size:
            try:
                if int(declared_size) > MAX_UPLOADED_IMAGE_BYTES:
                    raise HTTPException(status_code=413, detail="Rendered PNG exceeds the 512 MB optimization limit.")
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid PNG content length.")

        payload = bytearray()
        async for chunk in request.stream():
            payload.extend(chunk)
            if len(payload) > MAX_UPLOADED_IMAGE_BYTES:
                raise HTTPException(status_code=413, detail="Rendered PNG exceeds the 512 MB optimization limit.")
        if not payload:
            raise HTTPException(status_code=400, detail="Rendered PNG is empty.")
        try:
            encoded, media_type = await asyncio.to_thread(
                encode_export_image,
                bytes(payload),
                format,
            )
        except OptionalExportDependencyError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return Response(
            content=encoded,
            media_type=media_type,
            headers={
                "X-V-Ase-Source-Bytes": str(len(payload)),
                "X-V-Ase-Encoded-Bytes": str(len(encoded)),
                "X-V-Ase-Image-Format": str(format).lower(),
            },
        )

    @app.post("/api/export/video-frames/{session_id}/start")
    async def start_video_frames(session_id: str, payload: Dict[str, Any]):
        from .video_frames import VideoFrameEncoder
        session = get_session(session_id)
        with session.mode_transition_lock:
            if session.video_exports:
                raise HTTPException(status_code=409, detail="A video export is already active for this document.")
            if session.is_relaxing:
                raise HTTPException(status_code=409, detail="Stop optimization before exporting a trajectory.")
            try:
                encoder = VideoFrameEncoder(payload.get("width"), payload.get("height"),
                                            payload.get("fps", 12), payload.get("frames"),
                                            str(payload.get("format") or "mov"),
                                            loop=payload.get("loop", True))
            except OptionalExportDependencyError as exc:
                raise HTTPException(status_code=503, detail=str(exc)) from exc
            except VideoExportError as exc:
                raise HTTPException(status_code=502, detail=str(exc)) from exc
            except (TypeError, ValueError) as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            export_id = str(uuid.uuid4())
            session.video_exports[export_id] = encoder
        return {"export_id": export_id, "width": encoder.width, "height": encoder.height,
                "fps": encoder.fps, "frames": encoder.frames}

    def video_frame_encoder(session_id: str, export_id: str):
        session = get_session(session_id)
        encoder = session.video_exports.get(export_id)
        if encoder is None:
            raise HTTPException(status_code=404, detail="This video export is unknown or already closed.")
        return session, encoder

    @app.post("/api/export/video-frames/{session_id}/{export_id}/frame/{index}")
    async def append_video_frame(session_id: str, export_id: str, index: int, request: Request):
        _, encoder = video_frame_encoder(session_id, export_id)
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > MAX_UPLOADED_IMAGE_BYTES:
                raise HTTPException(status_code=413, detail="Video frame exceeds the 512 MiB input limit.")
        try:
            return await asyncio.to_thread(encoder.append, index, bytes(data))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except VideoExportError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @app.post("/api/export/video-frames/{session_id}/{export_id}/finish")
    async def finish_video_frames(session_id: str, export_id: str):
        session, encoder = video_frame_encoder(session_id, export_id)
        try:
            path, filename, mime = await asyncio.to_thread(encoder.finish)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except VideoExportError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        finally:
            if encoder.closed:
                session.video_exports.pop(export_id, None)
        return FileResponse(path, filename=filename, media_type=mime,
                            headers={"X-V-Ase-Frames": str(encoder.count),
                                     "X-V-Ase-Width": str(encoder.width), "X-V-Ase-Height": str(encoder.height)},
                            background=BackgroundTask(_remove_temporary_file, path))

    @app.post("/api/export/video-frames/{session_id}/{export_id}/abort")
    async def abort_video_frames(session_id: str, export_id: str):
        session = get_session(session_id)
        encoder = session.video_exports.pop(export_id, None)
        if encoder is not None:
            await asyncio.to_thread(encoder.abort)
        return {"aborted": encoder is not None}

    @app.post("/api/export/video/{session_id}")
    async def api_export_video(
        session_id: str,
        request: Request,
        format: str = "mov",
        fps: int = 12,
        frames: int | None = None,
        export_id: str = "",
    ):
        get_session(session_id)
        if fps < 1 or fps > 60:
            raise HTTPException(status_code=400, detail="Video FPS must be between 1 and 60.")
        if frames is not None and (frames < 1 or frames > 10_000_000):
            raise HTTPException(status_code=400, detail="Invalid expected video frame count.")
        declared_size = request.headers.get("content-length")
        if declared_size:
            try:
                if int(declared_size) > MAX_UPLOADED_VIDEO_BYTES:
                    raise HTTPException(status_code=413, detail="Recorded video exceeds the 2 GB export limit.")
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid video content length.")

        source = tempfile.NamedTemporaryFile(delete=False, suffix=".webm")
        source_path = source.name
        total = 0
        normalized_export_id = str(export_id or "").strip()[:128]

        def report_progress(ratio: float, eta_seconds: float | None, frame: int) -> None:
            if not normalized_export_id:
                return
            ws_manager.broadcast_sync(
                {
                    "type": "video_export_progress",
                    "export_id": normalized_export_id,
                    "phase": "encoding",
                    "progress": max(0.0, min(1.0, float(ratio))),
                    "eta_seconds": (
                        None
                        if eta_seconds is None
                        else max(0.0, float(eta_seconds))
                    ),
                    "frame": max(0, int(frame)),
                    "frame_count": frames,
                },
                session_id,
            )

        try:
            async for chunk in request.stream():
                total += len(chunk)
                if total > MAX_UPLOADED_VIDEO_BYTES:
                    raise HTTPException(status_code=413, detail="Recorded video exceeds the 2 GB export limit.")
                source.write(chunk)
            source.close()
            if total == 0:
                raise HTTPException(status_code=400, detail="Recorded video is empty.")
            report_progress(0.0, None, 0)
            target_path, filename, media_type = await asyncio.to_thread(
                transcode_video_file,
                source_path,
                format,
                fps,
                frames,
                report_progress if normalized_export_id else None,
            )
        except HTTPException:
            source.close()
            raise
        except OptionalExportDependencyError as exc:
            source.close()
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            source.close()
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except VideoExportError as exc:
            source.close()
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        finally:
            source.close()
            _remove_temporary_file(source_path)

        return FileResponse(
            target_path,
            filename=filename,
            media_type=media_type,
            background=BackgroundTask(_remove_temporary_file, target_path),
        )

    @app.post("/api/relax/start/{session_id}")
    async def api_relax_start(session_id: str, payload: Dict[str, Any], bt: BackgroundTasks):
        session = get_session(session_id)
        require_no_atom_addition(session, "starting structure relaxation")
        require_no_registry_relaxation(session, "starting structure relaxation")
        sync_session_frame_from_payload(session, payload)
        return await start_relaxation(session, payload, bt)

    @app.post("/api/relax/stop/{session_id}")
    async def api_relax_stop(session_id: str):
        session = get_session(session_id)
        return await stop_relaxation(session)

    @app.post("/api/relax/trajectory/clear/{session_id}")
    async def api_relax_trajectory_clear(session_id: str, payload: Dict[str, Any]):
        session = get_session(session_id)
        try:
            result = clear_relaxation_trajectory(session, payload)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        data = session_update_to_json(session)
        data["relaxation_trajectory"] = result
        return data

    @app.post("/api/relax/exit/{session_id}")
    async def api_relax_exit(session_id: str, payload: Dict[str, Any]):
        session = get_session(session_id)
        result = await exit_relaxation(session, keep=bool(payload.get("keep", True)))
        data = session_update_to_json(session)
        data["relaxation_exit"] = result
        return data


def _calculate_session_polyhedra(session, payload):
    import hashlib
    from .polyhedra import automatic_rules, calculate_polyhedra, normalize_rules
    rules = normalize_rules(payload.get('rules', []))
    with session.mode_transition_lock:
        frame = payload.get('frame_index', session.current_frame)
        if isinstance(frame, bool) or not isinstance(frame, int):
            raise ValueError('Polyhedra frame_index must be an integer.')
        atoms = _atom_scalar_frame_atoms(session, frame).copy()
    if payload.get('positions') is not None:
        positions = np.asarray(payload['positions'], dtype=float)
        if positions.shape != (len(atoms), 3) or not np.isfinite(positions).all():
            raise ValueError('Polyhedra positions require one finite xyz row per atom.')
        atoms.set_positions(positions, apply_constraint=False)
    labels = payload.get('labels')
    if labels is None:
        labels = atom_labels(atoms)
    if payload.get('cell') is not None:
        cell = np.asarray(payload['cell'], dtype=float)
        if cell.shape != (3, 3) or not np.isfinite(cell).all():
            raise ValueError('Polyhedra cell must be a finite 3 x 3 matrix.')
        atoms.set_cell(cell, scale_atoms=False)
    if payload.get('pbc') is not None:
        pbc = payload['pbc']
        if not isinstance(pbc, list) or len(pbc) != 3 or any(type(x) is not bool for x in pbc):
            raise ValueError('Polyhedra pbc must contain three booleans.')
        atoms.pbc = pbc
    if payload.get('automatic') is True:
        rules = normalize_rules(automatic_rules(atoms))
    bonded_only = payload.get('bondedOnly', False)
    if type(bonded_only) is not bool:
        raise ValueError('Polyhedra bondedOnly must be a boolean.')
    bond_settings = payload.get('bondSettings', {}) if bonded_only else None
    if bond_settings is not None and not isinstance(bond_settings, dict):
        raise ValueError('Polyhedra bondSettings must be an object.')
    digest = hashlib.blake2b(digest_size=20)
    for value in (atoms.positions, atoms.cell.array, atoms.pbc, atoms.numbers):
        digest.update(np.ascontiguousarray(value).tobytes())
    style_fields = {'name','color','opacity','showFaces','showEdges','edgeColor','edgeRadius'}
    geometry_rules = [{k:v for k,v in rule.items() if k not in style_fields} for rule in rules]
    constraint_state=[constraint.todict() for constraint in atoms.constraints] if bonded_only else None
    digest.update(json.dumps([geometry_rules, labels, bond_settings, constraint_state], sort_keys=True, allow_nan=False,default=lambda x:np.asarray(x).tolist()).encode())
    key = digest.hexdigest()
    cached = getattr(session, '_polyhedra_cached', None)
    if cached and cached[0] == key:
        styles = {rule['id']:{k:rule[k] for k in style_fields if k in rule} for rule in rules}
        names = {rule['id']:rule.get('name') or rule['id'] for rule in rules}
        return {**cached[1], 'frame':frame, 'rules':rules,
                'ruleSummaries':[{**item,'name':names[item['ruleId']]} for item in cached[1].get('ruleSummaries',[])],
                'polyhedra':[{**poly, 'style':{**poly['style'], **styles[poly['ruleId']]}}
                                       for poly in cached[1]['polyhedra']]}
    result = calculate_polyhedra(atoms, rules, labels=labels, bond_settings=bond_settings)
    result.update(frame=frame, fingerprint=key)
    session._polyhedra_cached = (key, result)
    return result


@app.post('/api/analysis/polyhedra/{session_id}')
async def polyhedra_analysis(session_id: str, payload: Dict[str, Any]):
    session = get_session(session_id)
    try:
        return await asyncio.to_thread(_calculate_session_polyhedra, session, payload)
    except (ValueError, IndexError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
