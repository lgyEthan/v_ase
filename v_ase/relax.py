import threading
import traceback

import numpy as np
from ase.optimize import QuasiNewton

from .constraint_projection import _intersect_constraints, set_projected_positions
from .repulsion import is_vase_repulsion_calculator, prepare_relaxation_calculator
from .session import copy_atoms_with_calc
from .websocket_manager import ws_manager


_STOP_SIGNAL = "OPTIMIZATION_STOPPED"


def _set_payload_positions(session, payload):
    if "positions" not in payload:
        return
    set_projected_positions(
        session.working_atoms, np.array(payload["positions"]),
        apply_constraint=bool(payload.get("apply_constraint", True)),
    )
    session.sync_current_frame()


def _configure_default_calculator(session, payload):
    settings = payload.get("calculator") or {}
    calc = session.working_atoms.calc
    if not is_vase_repulsion_calculator(calc):
        return
    calc.configure(
        device=settings.get("device"),
        cpu_threads=settings.get("cpu_threads"),
        cutoff_mode=settings.get("cutoff_mode"),
        cutoff_basis=settings.get("cutoff_basis"),
        cutoff_distance=settings.get("cutoff_distance"),
        cutoff_scale=settings.get("cutoff_scale"),
        pair_cutoffs=settings.get("pair_cutoffs"),
        k_repulsion=settings.get("k_repulsion"),
    )
    for frame in session.trajectory_frames:
        if is_vase_repulsion_calculator(frame.calc):
            frame.calc.configure(
                device=settings.get("device"),
                cpu_threads=settings.get("cpu_threads"),
                cutoff_mode=settings.get("cutoff_mode"),
                cutoff_basis=settings.get("cutoff_basis"),
                cutoff_distance=settings.get("cutoff_distance"),
                cutoff_scale=settings.get("cutoff_scale"),
                pair_cutoffs=settings.get("pair_cutoffs"),
                k_repulsion=settings.get("k_repulsion"),
            )


def _launch_relax_thread(session, fmax, steps, run_id):
    thread = threading.Thread(
        target=run_opt_thread,
        args=(session, fmax, steps, run_id),
        daemon=True,
        name=f"v_ase-relax-{session.session_id[:8]}",
    )
    thread.start()
    return thread


async def start_relaxation(session, payload, background_tasks=None):
    fmax = float(payload.get("fmax", 0.05))
    steps = int(payload.get("steps", 200))
    if not np.isfinite(fmax) or fmax <= 0:
        raise ValueError("fmax must be greater than 0.")
    if steps < 0 or steps > 100_000:
        raise ValueError("steps must be from 0 through 100000.")

    entering_mode = not session.relaxation_mode_active
    if entering_mode:
        session.push_history()
        session.relaxation_baseline = session.history[-1]
        session.relaxation_mode_active = True

    try:
        warning = prepare_relaxation_calculator(session.working_atoms)
        _set_payload_positions(session, payload)
        _configure_default_calculator(session, payload)
    except Exception:
        if entering_mode:
            baseline = session.relaxation_baseline
            if session.history and session.history[-1] is baseline:
                session.history.pop()
            if baseline is not None:
                session._restore_history_state(baseline)
            session.relaxation_baseline = None
            session.relaxation_mode_active = False
        raise

    if not session.working_atoms.calc:
        return {"status": "error", "message": "No calculator attached"}

    session.relax_params = {
        "warning": warning or session.relax_params.get("warning"),
        "status": "running",
        "message": None,
        "fmax": fmax,
        "steps": steps,
        "apply_constraint": bool(payload.get("apply_constraint", True)),
    }

    if session.is_relaxing:
        request_relax_restart(session)
        return {"status": "restarting", "run_id": session.relax_run_id}

    session.is_relaxing = True
    session.stop_relax = False
    session.relax_restart_requested = False
    session.relax_run_id += 1
    _launch_relax_thread(session, fmax, steps, session.relax_run_id)
    return {"status": "started", "run_id": session.relax_run_id,
            "warning": session.relax_params.get("warning")}


def request_relax_restart(session):
    if not session.is_relaxing:
        return False
    session.relax_restart_requested = True
    session.stop_relax = True
    return True


def _publish_optimizer_geometry(session, atoms, constraints):
    # Preserve the definitions for editing. The editor projects on demand.
    from copy import copy
    source = copy(atoms)
    source.set_constraint(constraints)
    published = copy_atoms_with_calc(source)
    session.working_atoms = published
    session.sync_current_frame()


def _publish_current_step(session, atoms, dyn, run_id, constraints):
    if run_id != session.relax_run_id:
        return
    forces = atoms.get_forces()
    energy = atoms.get_potential_energy()
    current_fmax = float(np.sqrt((forces**2).sum(axis=1).max())) if len(forces) else 0.0
    _publish_optimizer_geometry(session, atoms, constraints)
    ws_manager.broadcast_sync(
        {
            "type": "relax_step",
            "run_id": run_id,
            "session_id": session.session_id,
            "step": dyn.nsteps,
            "energy": float(energy),
            "fmax": current_fmax,
            "positions": atoms.get_positions().tolist(),
        },
        session.session_id,
    )


def _restart_if_requested(session):
    if not session.relax_restart_requested:
        return False
    params = session.relax_params or {}
    fmax = float(params.get("fmax", 0.05))
    steps = int(params.get("steps", 200))
    session.relax_restart_requested = False
    session.stop_relax = False
    session.is_relaxing = True
    session.relax_run_id += 1
    _launch_relax_thread(session, fmax, steps, session.relax_run_id)
    return True


def run_opt_thread(session, fmax, steps, run_id):
    def finish(status, message=None, **details):
        if run_id != session.relax_run_id:
            return
        session.relax_params.update(status=status, message=message)
        ws_manager.broadcast_sync({
            "type": "relax_finished", "run_id": run_id,
            "status": status, "message": message,
            "warning": session.relax_params.get("warning"), **details,
        }, session.session_id)

    stopped_for_restart = False
    try:
        atoms = copy_atoms_with_calc(session.working_atoms)
        prepare_relaxation_calculator(atoms)
        constraints = atoms.constraints
        _intersect_constraints(atoms)
        dyn = QuasiNewton(atoms, logfile=None)

        def callback():
            if session.stop_relax or run_id != session.relax_run_id:
                raise RuntimeError(_STOP_SIGNAL)
            _publish_current_step(session, atoms, dyn, run_id, constraints)

        dyn.attach(callback, interval=1)
        converged = dyn.run(fmax=fmax, steps=steps)
        if session.stop_relax or run_id != session.relax_run_id:
            raise RuntimeError(_STOP_SIGNAL)
        if run_id == session.relax_run_id:
            _publish_optimizer_geometry(session, atoms, constraints)
            forces = atoms.get_forces()
            energy = atoms.get_potential_energy()
            current_fmax = float(np.sqrt((forces**2).sum(axis=1).max())) if len(forces) else 0.0
            finish("converged" if converged else "steps", step=dyn.nsteps,
                   energy=float(energy), fmax=current_fmax, positions=atoms.get_positions().tolist())

    except Exception as exc:
        stopped_for_restart = str(exc) == _STOP_SIGNAL and session.relax_restart_requested
        if str(exc) == _STOP_SIGNAL:
            if not stopped_for_restart:
                finish("stopped")
        elif run_id == session.relax_run_id:
            finish("error", f"Calculator Failure: {exc}")
            print(traceback.format_exc())
    finally:
        if stopped_for_restart and _restart_if_requested(session):
            return
        if run_id == session.relax_run_id:
            session.is_relaxing = False
            session.stop_relax = False


async def stop_relaxation(session):
    session.relax_restart_requested = False
    session.stop_relax = True
    return {"status": "stopping"}


def clear_relaxation_trajectory(session, payload):
    """Stop the active optimizer and retain one chosen trajectory frame.

    Optimization frames are streamed by the browser rather than retained as a
    second backend trajectory. The client submits the initial, displayed, or final frame; this method commits that choice without leaving the active
    Relaxation, Add Atoms, or rigid-translation mode.
    """
    kind = str(payload.get("kind") or "relaxation").strip().lower()
    if kind not in {"relaxation", "add-atoms", "registry"}:
        raise ValueError("Relaxation trajectory kind is not supported.")
    retain = payload.get("retain", "final" if payload.get("use_latest", True) else "displayed")
    if retain not in {"initial", "displayed", "final"}:
        raise ValueError("Retain must be initial, displayed, or final.")
    positions = np.asarray(payload.get("positions"), dtype=float)
    if positions.shape != session.working_atoms.positions.shape or not np.all(np.isfinite(positions)):
        raise ValueError("The retained relaxation frame must be a finite N x 3 array.")

    if kind == "add-atoms":
        addition = session.atom_addition
        if addition is None:
            raise ValueError("There is no active Add Atoms mode.")
        with addition.lock:
            if addition.molecule_groups and not addition.rigid_molecules:
                images = payload.get("molecule_images")
                if "molecule_images" not in payload and retain != "initial":
                    if not np.allclose(positions, session.working_atoms.positions, rtol=0, atol=1e-10):
                        raise ValueError("Supply molecule images for the retained placement frame.")
                    images = addition.molecule_images
                if images is not None:
                    members = {i for group in addition.molecule_groups for i in group}
                    seen = set()
                    if not isinstance(images, list):
                        raise ValueError("Invalid molecule image list.")
                    for row in images:
                        if (not isinstance(row, list) or len(row) != 4
                                or any(type(x) is not int or abs(x) >= 2**53 for x in row)
                                or row[0] not in members or row[0] in seen
                                or any(n and not p for n, p in zip(row[1:], session.working_atoms.pbc))):
                            raise ValueError("Invalid molecule image or nonperiodic shift.")
                        seen.add(row[0])
                addition.molecule_images = images
            addition.stop_requested = True
            addition.run_id += 1
            addition.is_relaxing = False
            addition.step = 0
            addition.max_steps = 0
            session.working_atoms.set_positions(positions, apply_constraint=False)
            session.sync_current_frame()
            addition.stop_requested = False
    elif kind == "registry":
        registry = session.registry_relaxation
        if registry is None:
            raise ValueError("There is no active rigid translation mode.")
        with registry.lock:
            registry.stop_requested = True
            registry.run_id += 1
            registry.is_relaxing = False
            registry.status, registry.message = "preview", None
            session.working_atoms.set_positions(positions, apply_constraint=False)
            session.sync_current_frame()
            registry.stop_requested = False
    else:
        session.relax_restart_requested = False
        session.stop_relax = True
        session.relax_run_id += 1
        session.is_relaxing = False
        session.relax_params.update(status="cleared", message=None)
        session.working_atoms.set_positions(positions, apply_constraint=False)
        session.sync_current_frame()
        session.stop_relax = False

    return {
        "status": "cleared",
        "kind": kind,
        "retained": retain,
    }


async def exit_relaxation(session, *, keep: bool):
    """Leave general relaxation mode, keeping or restoring its baseline."""
    baseline = session.relaxation_baseline
    if not session.relaxation_mode_active or baseline is None:
        session.relaxation_mode_active = False
        session.relaxation_baseline = None
        return {"status": "inactive", "kept": bool(keep)}

    # Invalidate the worker before touching geometry.  A stale callback checks
    # this run id and can neither publish nor overwrite the chosen exit state.
    session.relax_restart_requested = False
    session.stop_relax = True
    session.relax_run_id += 1
    session.is_relaxing = False

    if keep:
        session.redo_stack.clear()
        session.sync_current_frame()
    else:
        if session.history and session.history[-1] is baseline:
            session.history.pop()
        session._restore_history_state(baseline)

    session.relaxation_baseline = None
    session.relaxation_mode_active = False
    session.stop_relax = False
    session.relax_params.clear()
    return {"status": "exited", "kept": bool(keep)}
