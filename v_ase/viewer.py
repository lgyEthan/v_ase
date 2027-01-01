import os
import platform
import shutil
import socket
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from dataclasses import dataclass
from typing import Any, Optional, Sequence, Union

from ase import Atoms

from .io import read_fast_lammps_dump, read_structure_frames
from .session import (
    EditorSession,
    copy_atoms_with_calc,
    create_workspace,
    finalize_workspace,
    sessions,
)


@dataclass
class _LocalServer:
    server: Any
    thread: threading.Thread
    owners: int = 1


_local_servers: dict[int, _LocalServer] = {}
_local_servers_lock = threading.RLock()
_notebook_display_mode = "auto"
_notebook_display_mode_lock = threading.RLock()


def _running_under_wsl() -> bool:
    return bool(
        os.environ.get("WSL_INTEROP")
        or os.environ.get("WSL_DISTRO_NAME")
        or "microsoft" in platform.release().lower()
    )


def _spawn_browser_command(command: list[str]) -> bool:
    try:
        subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        return False
    return True


def open_browser_url(url: str) -> bool:
    """Open a local viewer URL without routing WSL through Linux gio."""
    if _running_under_wsl():
        candidates: list[list[str]] = []
        wslview = shutil.which("wslview")
        if wslview:
            candidates.append([wslview, url])
        powershell = shutil.which("powershell.exe")
        if powershell:
            candidates.append([
                powershell,
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                "Start-Process -FilePath $args[0]",
                url,
            ])
        explorer = shutil.which("explorer.exe")
        if explorer:
            candidates.append([explorer, url])
        command_prompt = shutil.which("cmd.exe")
        if command_prompt:
            candidates.append([command_prompt, "/C", "start", "", f'"{url}"'])
        return any(_spawn_browser_command(command) for command in candidates)

    if (
        sys.platform.startswith("linux")
        and not os.environ.get("DISPLAY")
        and not os.environ.get("WAYLAND_DISPLAY")
    ):
        return False
    try:
        return bool(webbrowser.open(url, new=2))
    except webbrowser.Error:
        return False


def open_browser_behind(url: str) -> bool:
    """Open the page for an AI without taking the screen from the person."""
    try:
        if sys.platform == "darwin":
            return subprocess.run(["/usr/bin/open", "-g", url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL, timeout=20).returncode == 0 or open_browser_url(url)
        if sys.platform == "win32":
            os.startfile(url, show_cmd=7)  # SW_SHOWMINNOACTIVE
            return True
    except (OSError, subprocess.SubprocessError):
        pass
    return open_browser_url(url)


def announce_viewer_url(url: str) -> None:
    """Print one terminal-clickable fallback before a blocking GUI launch."""
    print(
        "v_ase viewer URL (Ctrl+click or copy into a browser):\n"
        f"{url}",
        file=sys.stderr,
        flush=True,
    )


def find_free_port() -> int:
    """Return an available local TCP port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('', 0))
        return s.getsockname()[1]


def running_in_notebook() -> bool:
    """Return True only for an active IPython kernel, not a terminal shell."""
    try:
        from IPython import get_ipython
    except ModuleNotFoundError:
        return False
    shell = get_ipython()
    if shell is None:
        return False
    if shell.__class__.__name__ == "ZMQInteractiveShell":
        return True
    config = getattr(shell, "config", None)
    try:
        return bool(config and config.get("IPKernelApp"))
    except (AttributeError, TypeError):
        return False


def set_notebook_display_mode(mode: str) -> str:
    """Set the default Jupyter display target and return the normalized mode."""
    normalized = str(mode or "").strip().lower()
    if normalized not in {"auto", "inline", "browser"}:
        raise ValueError("Notebook display mode must be auto, inline, or browser")
    global _notebook_display_mode
    with _notebook_display_mode_lock:
        _notebook_display_mode = normalized
    return normalized


def get_notebook_display_mode() -> str:
    """Return the process-local Jupyter display preference."""
    with _notebook_display_mode_lock:
        return _notebook_display_mode


def resolve_notebook_display(notebook: Optional[bool | str]) -> bool:
    """Resolve an explicit value, Jupyter magic preference, or kernel detection."""
    if isinstance(notebook, str):
        normalized = notebook.strip().lower()
        if normalized == "auto":
            return running_in_notebook()
        if normalized == "inline":
            return True
        if normalized == "browser":
            return False
        raise ValueError("notebook must be True, False, auto, inline, or browser")
    if notebook is not None:
        return bool(notebook)
    mode = get_notebook_display_mode()
    if mode == "inline":
        return True
    if mode == "browser":
        return False
    return running_in_notebook()


def wait_for_local_server(port: int, timeout: float = 5.0) -> None:
    """Wait until the local HTTP server accepts connections."""
    deadline = time.monotonic() + timeout
    last_error: OSError | None = None
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                return
        except OSError as exc:
            last_error = exc
            time.sleep(0.01)
    raise RuntimeError(
        f"v_ase local server did not start on port {port} within {timeout:.1f}s"
    ) from last_error


def acquire_local_server(app, port: int) -> _LocalServer:
    """Start or retain one managed Uvicorn server for a local port."""
    with _local_servers_lock:
        existing = _local_servers.get(port)
        if existing and existing.thread.is_alive():
            existing.owners += 1
            wait_for_local_server(port)
            return existing

        import uvicorn

        config = uvicorn.Config(
            app,
            host="127.0.0.1",
            port=port,
            log_level="error",
            timeout_graceful_shutdown=1,
        )
        server = uvicorn.Server(config)
        thread = threading.Thread(
            target=server.run,
            name=f"v_ase-server-{port}",
            daemon=True,
        )
        handle = _LocalServer(server=server, thread=thread)
        _local_servers[port] = handle
        thread.start()

    try:
        wait_for_local_server(port)
    except Exception:
        release_local_server(port, expected_handle=handle, force=True)
        raise
    return handle


def release_local_server(
    port: int,
    *,
    expected_handle: _LocalServer | None = None,
    force: bool = False,
) -> None:
    """Release an owner and stop the server after its final session closes."""
    with _local_servers_lock:
        handle = _local_servers.get(port)
        if handle is None:
            return
        if expected_handle is not None and handle is not expected_handle:
            return
        if not force:
            handle.owners -= 1
            if handle.owners > 0:
                return
        _local_servers.pop(port, None)
        handle.server.should_exit = True

    if handle.thread is threading.current_thread():
        return
    handle.thread.join(timeout=3)
    if handle.thread.is_alive():
        handle.server.force_exit = True
        handle.thread.join(timeout=1)


def normalize_atoms_input(atoms_or_frames, *, attach_default: bool = True) -> list[Atoms]:
    """Accept an Atoms object, an Atoms sequence, or an ASE-readable trajectory file."""
    if isinstance(atoms_or_frames, (str, os.PathLike)):
        frames = read_structure_frames(os.fspath(atoms_or_frames), index=":")
    elif isinstance(atoms_or_frames, Atoms):
        frames = [atoms_or_frames]
    elif isinstance(atoms_or_frames, Sequence):
        frames = list(atoms_or_frames)
    else:
        raise TypeError("view() expects an ase.Atoms object, an Atoms sequence, or an ASE-readable trajectory file path")

    if not frames or not all(isinstance(frame, Atoms) for frame in frames):
        raise TypeError("Trajectory input must contain one or more ase.Atoms objects")
    return [copy_atoms_with_calc(frame, attach_default=attach_default) for frame in frames]


class ASEEditor:
    """Handle for non-blocking viewer sessions."""
    def __init__(
        self,
        session_id: str,
        port: int,
        workspace_id: str | None = None,
        server_handle: _LocalServer | None = None,
    ):
        self.session_id = session_id
        self.port = port
        self.workspace_id = workspace_id
        self._server_handle = server_handle
        self._closed = False
        self._close_lock = threading.Lock()
        if workspace_id and session_id in sessions:
            done_event = sessions[session_id].done_event
            threading.Thread(
                target=self._close_after_workspace_finishes,
                args=(done_event,),
                name=f"v_ase-session-watch-{session_id[:8]}",
                daemon=True,
            ).start()

    def _close_after_workspace_finishes(self, done_event: threading.Event) -> None:
        done_event.wait()
        self.close()

    @property
    def url(self) -> str:
        if self.workspace_id:
            return (
                f"http://127.0.0.1:{self.port}/workspace"
                f"?workspace_id={self.workspace_id}&session_id={self.session_id}"
            )
        return f"http://127.0.0.1:{self.port}/?session_id={self.session_id}"

    @property
    def notebook_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/api/notebook/view/{self.session_id}"

    def get_atoms(self) -> Optional[Atoms]:
        if self.session_id in sessions:
            session = sessions[self.session_id]
            attach_default = not bool((session.config or {}).get("viz_only", False))
            return copy_atoms_with_calc(session.working_atoms, attach_default=attach_default)
        return None

    def get_positions(self):
        atoms = self.get_atoms()
        return atoms.get_positions() if atoms is not None else None

    def set_atoms(self, atoms: Atoms):
        if self.session_id not in sessions:
            return
        if not isinstance(atoms, Atoms):
            raise TypeError("set_atoms expects an ASE Atoms structure.")
        session = sessions[self.session_id]
        with session.mode_transition_lock:
            if session.trajectory_source is not None:
                raise ValueError("Open the indexed trajectory in Edit mode before replacing a frame.")
            if session.relaxation_mode_active or session.atom_addition is not None or session.registry_relaxation is not None:
                raise ValueError("Finish the current operation before replacing the frame.")
            replacement = session._copy_atoms(atoms)
            session.push_history()
            session.working_atoms = replacement
            session.sync_current_frame()
            session.invalidate_trajectory_layout()
            session.refresh_trajectory_identity()
            session.invalidate_scientific_content()

    def close(self):
        with self._close_lock:
            if self._closed:
                return
            self._closed = True
        if self.workspace_id:
            finalize_workspace(self.workspace_id)
        if self.session_id in sessions:
            session = sessions.pop(self.session_id)
            session.release_resources()
        release_local_server(self.port, expected_handle=self._server_handle)

    def export_poscar(self, filename="POSCAR"):
        from ase.io import write
        atoms = self.get_atoms()
        if atoms is None:
            raise RuntimeError("Editor session is closed")
        write(filename, atoms, format="vasp")
        return filename

    def export_pickle(self, filename="atoms.pkl", include_calculator=False):
        import pickle
        from .export import atoms_for_pickle_export

        atoms = self.get_atoms()
        if atoms is None:
            raise RuntimeError("Editor session is closed")
        atoms = atoms_for_pickle_export(atoms)
        with open(filename, "wb") as handle:
            pickle.dump(atoms, handle)
        return filename

    def _repr_html_(self):
        return (
            f'<iframe src="{self.notebook_url}" title="v_ase interactive structure view" '
            'width="100%" height="700" style="border:0;background:#fff" '
            'loading="lazy" allow="fullscreen"></iframe>'
        )

def view(
    atoms: Atoms | Sequence[Atoms] | str | os.PathLike,
    *,
    notebook: Optional[bool | str] = None,
    block: bool = True,
    port: Optional[int] = None,
    show_cell: bool = True,
    show_axes: bool = True,
    show_bonds: bool = True,
    respect_constraints: bool = True,
    allow_relax: bool = True,
    viz_only: bool = True,
    theme: str = "auto",
    return_mode: str = "atoms",
    trajectory_source=None,
    initial_frame: int = 0,
    initial_design_settings: Optional[dict[str, Any]] = None,
    document_name: str | None = None,
    close_on_disconnect: bool = True,
    open_browser: bool = True,
    stream_trajectory: bool = False,
    volumetric_datasets: Optional[Sequence[Any]] = None,
    volumetric_precision: str = "fp32",
    lammps_units: str | None = None,
    _project_source_path: str | os.PathLike | None = None,
) -> Union[Atoms, ASEEditor, None]:
    """
    Open the v_ase structure viewer/editor.
    
    Parameters:
    -----------
    atoms : ase.Atoms, sequence of ase.Atoms, or path
        The structure or trajectory to visualize/edit.
    notebook : bool, str, or None
        Render inside a Jupyter IFrame when True or ``"inline"``. Use False or
        ``"browser"`` for an external browser. The default, None, follows the
        ``%v_ase`` Jupyter preference and otherwise detects the active kernel.
    block : bool
        If True, block execution until the browser document is closed or the
        session is finalized through the local API.
    volumetric_precision : str
        Scalar-grid precision used when ``atoms`` is a CHGCAR, LOCPOT, PARCHG,
        Cube, or XSF path. Use ``"fp32"`` for lower memory or ``"fp64"`` to
        preserve double-precision values.
    theme : str
        Interface theme: ``"system"``/``"auto"`` follows the local browser,
        while ``"light"`` and ``"dark"`` select an explicit appearance.
    ...
    """
    notebook = resolve_notebook_display(notebook)
    theme = str(theme or "system").strip().lower()
    if theme == "auto":
        theme = "system"
    if theme not in {"system", "light", "dark"}:
        raise ValueError("theme must be system, auto, light, or dark")
    launch_directory = os.path.abspath(os.getcwd())
    source_path = os.fspath(atoms) if isinstance(atoms, (str, os.PathLike)) else None
    if document_name is None:
        document_name = os.path.basename(source_path) if source_path else "Untitled"

    if source_path:
        from .volumetric import (
            normalize_volumetric_precision,
            read_volumetric_file,
            resolve_volumetric_format,
            volumetric_structure_frames,
        )

        volumetric_format = resolve_volumetric_format(source_path)
    else:
        volumetric_format = None

    if source_path and volumetric_format:
        normalized_precision = normalize_volumetric_precision(
            volumetric_precision
        )
        loaded_volumetric = read_volumetric_file(
            source_path,
            volumetric_format,
            precision=normalized_precision,
        )
        volumetric_datasets = loaded_volumetric
        atoms = volumetric_structure_frames(loaded_volumetric)
        settings = dict(initial_design_settings or {})
        display = dict(settings.get("display") or {})
        display["volumetricPrecision"] = normalized_precision
        settings["display"] = display
        initial_design_settings = settings
    elif source_path and source_path.lower().endswith((".vase", ".html", ".htm")):
        from .project import project_viz_only, read_project_document

        project = read_project_document(atoms)
        viz_only = project_viz_only(project.settings)
        atoms = project.frames
        volumetric_datasets = project.volumetric_datasets
        initial_frame = project.current_frame
        if initial_design_settings is None:
            initial_design_settings = project.settings
    elif source_path and viz_only and trajectory_source is None:
        suffix = os.path.splitext(source_path)[1].lower()
        if suffix in {".lammpstrj", ".dump"}:
            try:
                dump_options = {"units": lammps_units} if lammps_units is not None else {}
                fast = read_fast_lammps_dump(source_path, ":", **dump_options)
            except ValueError:
                pass
            else:
                atoms = [fast.atoms]
                trajectory_source = fast.trajectory
                initial_frame = fast.initial_frame

    if source_path and lammps_units is not None and isinstance(atoms, (str, os.PathLike)):
        atoms = read_structure_frames(source_path, lammps_units=lammps_units)

    session_id = str(uuid.uuid4())
    attach_default = not viz_only
    frames = normalize_atoms_input(atoms, attach_default=attach_default)
    
    # normalize_atoms_input() already owns independent copies. Keep those as
    # immutable reset sources and create only the separate working trajectory.
    original_frames = frames
    working_frames = [copy_atoms_with_calc(frame, attach_default=attach_default) for frame in frames]
    original_atoms = original_frames[0]
    frame_count = trajectory_source.frame_count if trajectory_source is not None else len(working_frames)
    initial_frame = max(0, min(int(initial_frame), frame_count - 1))
    working_atoms = (
        working_frames[initial_frame] if initial_frame < len(working_frames)
        else copy_atoms_with_calc(trajectory_source.read_atoms(initial_frame), attach_default=attach_default)
    )
        
    session = EditorSession(
        session_id=session_id,
        original_atoms=original_atoms,
        working_atoms=working_atoms,
        original_frames=original_frames,
        trajectory_frames=working_frames,
        trajectory_source=trajectory_source,
        current_frame=initial_frame,
        volumetric_datasets=list(volumetric_datasets or []),
        config={
            "show_cell": show_cell,
            "show_axes": show_axes,
            "show_bonds": show_bonds,
            "apply_constraint": respect_constraints,
            "allow_relax": allow_relax,
            "viz_only": viz_only,
            "theme": theme,
            "initial_design_settings": initial_design_settings,
            "empty_workspace": len(frames) == 1 and len(frames[0]) == 0,
            "auto_close_on_disconnect": bool(close_on_disconnect and not notebook),
            # Notebook sessions normally use an iframe without a workspace.
            # If a caller later wraps one in a workspace, retain the established
            # workspace-close behavior instead of inheriting the iframe flag.
            "workspace_auto_close_on_disconnect": bool(close_on_disconnect or notebook),
            "document_name": document_name or "Untitled",
            "launch_directory": launch_directory,
            "stream_trajectory": bool(stream_trajectory),
        }
    )
    opened_project_path = _project_source_path or (
        source_path if source_path and source_path.lower().endswith((".vase", ".html", ".htm"))
        else None
    )
    if opened_project_path is not None:
        from .project_files import bind_project_source

        project_format = "html" if str(opened_project_path).lower().endswith((".html", ".htm")) else "vase"
        bind_project_source(session, opened_project_path, project_format)
    sessions[session_id] = session
    workspace = None
    
    server_enabled = True
    if port is None:
        try:
            port = find_free_port()
        except PermissionError:
            server_enabled = False
            port = 0

    server_handle = None
    if server_enabled:
        try:
            from .server import app
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "v_ase web mode requires 'fastapi' and 'uvicorn'. "
                "Install them with: pip install fastapi uvicorn"
            ) from exc

        server_handle = acquire_local_server(app, port)
    
    if server_enabled and not notebook:
        workspace = create_workspace(session)
        url = (
            f"http://127.0.0.1:{port}/workspace"
            f"?workspace_id={workspace.workspace_id}&session_id={session_id}"
        )
    else:
        url = f"http://127.0.0.1:{port}/?session_id={session_id}"
    
    if notebook:
        return ASEEditor(session_id, port, server_handle=server_handle)
    else:
        if server_enabled:
            # Browser launchers, especially Windows interop commands under
            # WSL, can exit successfully without opening a visible tab. Keep
            # the loopback URL available before waiting for browser close.
            if block:
                announce_viewer_url(url)
            if open_browser:
                if not open_browser_url(url):
                    if not block:
                        announce_viewer_url(url)
                    print(
                        "v_ase could not open a browser automatically; "
                        "use the URL above.",
                        file=sys.stderr,
                        flush=True,
                    )
        elif not block:
            raise RuntimeError("Cannot open v_ase because this environment does not allow local sockets.")
        
        if block:
            try:
                session.done_event.wait()
            except KeyboardInterrupt:
                pass
            try:
                if session.cancelled:
                    res = copy_atoms_with_calc(
                        session.original_atoms,
                        attach_default=attach_default,
                    )
                else:
                    res = session.result_atoms if session.result_atoms else session.working_atoms
                    res = copy_atoms_with_calc(res, attach_default=attach_default)

                if return_mode == "atoms":
                    return res
                if return_mode == "positions":
                    return res.get_positions()
                if return_mode == "none":
                    return None
                raise ValueError(
                    "return_mode must be one of: 'atoms', 'positions', 'none'"
                )
            finally:
                if workspace is not None:
                    finalize_workspace(workspace.workspace_id)
                closed_session = sessions.pop(session_id, None)
                if closed_session is not None:
                    closed_session.release_resources()
                release_local_server(port, expected_handle=server_handle)
        else:
            return ASEEditor(
                session_id,
                port,
                workspace_id=workspace.workspace_id if workspace else None,
                server_handle=server_handle,
            )


def view_edit(
    atoms: Atoms | Sequence[Atoms] | str | os.PathLike,
    *,
    notebook: Optional[bool | str] = None,
    block: bool = True,
    port: Optional[int] = None,
    show_cell: bool = True,
    show_axes: bool = True,
    show_bonds: bool = True,
    respect_constraints: bool = True,
    allow_relax: bool = True,
    export: bool = True,
    return_mode: str = "atoms",
    close_on_disconnect: bool = True,
    open_browser: bool = True,
):
    """Compatibility alias for opening v_ase in interactive mode."""
    return view(
        atoms,
        notebook=notebook,
        block=block,
        port=port,
        show_cell=show_cell,
        show_axes=show_axes,
        show_bonds=show_bonds,
        respect_constraints=respect_constraints,
        allow_relax=allow_relax,
        viz_only=False,
        return_mode=return_mode,
        close_on_disconnect=close_on_disconnect,
        open_browser=open_browser,
    )


def view_file(filename, **kwargs):
    """Open an ASE-readable structure or trajectory file."""
    return view(filename, **kwargs)
