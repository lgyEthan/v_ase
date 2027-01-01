import copy
import os
import hashlib
import json
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from ase import Atoms
from ase.calculators.singlepoint import SinglePointCalculator
import numpy as np

from .constraint_projection import editor_copy
from .io import atom_labels, same_label_storage
from .repulsion import (copy_calculator, ensure_default_calculator,
                        is_vase_repulsion_calculator, portable_repulsion_config)
from .results import cached_calculator_results, record_stored_result_state


def _content_value(value):
    """Stable, lossless-enough input for persisted non-array metadata."""
    if isinstance(value, np.ndarray):
        return [_content_value(item) for item in value.tolist()]
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, dict):
        return {str(key): _content_value(item) for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))}
    if isinstance(value, (list, tuple)):
        return [_content_value(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _digest_value(digest, value):
    if isinstance(value, np.ndarray):
        array = np.ascontiguousarray(value)
        digest.update(f"array:{array.dtype.str}:{array.shape}:".encode())
        if array.dtype.kind == "O":
            _digest_value(digest, array.tolist())
        elif array.size:
            digest.update(memoryview(array).cast('B'))
        return
    digest.update(json.dumps(_content_value(value), sort_keys=True, separators=(",", ":"),
                             ensure_ascii=False, allow_nan=True).encode("utf-8"))
    digest.update(b"\0")


def _atoms_content_digest(atoms: Atoms) -> str:
    digest = hashlib.sha256()
    for key, value in sorted(atoms.arrays.items()):
        _digest_value(digest, key)
        _digest_value(digest, np.asarray(value))
    for value in (np.asarray(atoms.cell), np.asarray(atoms.pbc),
                  np.asarray(atoms.get_celldisp()), atoms.info,
                  [constraint.todict() for constraint in atoms.constraints]):
        _digest_value(digest, value)
    calculator = atoms.calc
    results = getattr(calculator, "results", None)
    # A live repulsion calculator fills its cache merely when a frame is viewed.
    # Its portable parameters are persisted; cache population is not an edit.
    if isinstance(results, dict) and calculator.__class__.__name__ != "VAseRepulsionCalculator":
        for key, value in sorted(results.items()):
            _digest_value(digest, key)
            _digest_value(digest, np.asarray(value))
    if calculator is not None and calculator.__class__.__name__ == "VAseRepulsionCalculator":
        _digest_value(digest, portable_repulsion_config(calculator))
    return digest.hexdigest()


@dataclass
class SessionHistoryState:
    working_atoms: Atoms
    current_frame: int
    trajectory_frames: Optional[List[Atoms]] = None
    trajectory_source: Any = None
    original_atoms: Optional[Atoms] = None
    original_frames: Optional[List[Atoms]] = None
    volumetric_datasets: Optional[List[Any]] = None
    original_volumetric_datasets: Optional[List[Any]] = None
    includes_atom_addition: bool = False
    atom_addition: Any = None
    appearance_only: bool = False
    structure_overlays: dict = field(default_factory=dict)


@dataclass
class EditorSession:
    session_id: str
    original_atoms: Atoms
    working_atoms: Atoms
    result_atoms: Optional[Atoms] = None
    original_frames: List[Atoms] = field(default_factory=list)
    trajectory_frames: List[Atoms] = field(default_factory=list)
    trajectory_source: Any = None
    current_frame: int = 0
    # Scalar grids are immutable by convention. History stores references only
    # for operations that replace them, avoiding copies of large arrays.
    volumetric_datasets: List[Any] = field(default_factory=list)
    original_volumetric_datasets: List[Any] = field(default_factory=list)
    # Copy-on-write frame map. History shares immutable geometry and display records.
    structure_overlays: dict = field(default_factory=dict)
    pending_overlay: Any = None
    _overlay_digest_cache: tuple = field(default=(None, None), init=False, repr=False)
    # Optional second structure used only by the commensurate host/guest
    # workspace until a validated common cell is materialized.
    commensurate_guest_atoms: Optional[Atoms] = None
    commensurate_guest_name: Optional[str] = None
    commensurate_search_cache: Optional[Dict[str, Any]] = field(
        default=None,
        repr=False,
    )
    # Active random insertion workflow.  The concrete dataclass lives in
    # v_ase.add_atoms to keep the session core independent of optimizer code.
    atom_addition: Any = field(default=None, repr=False)
    # Active rigid periodic-plane translation workflow. Stored as Any for the same reason.
    registry_relaxation: Any = field(default=None, repr=False)
    
    # History
    history: List[SessionHistoryState] = field(default_factory=list)
    redo_stack: List[SessionHistoryState] = field(default_factory=list)
    
    # Events & Controls
    done_event: threading.Event = field(default_factory=threading.Event)
    cancelled: bool = False
    stop_relax: bool = False
    is_relaxing: bool = False
    relax_restart_requested: bool = False
    relax_run_id: int = 0
    relax_params: Dict[str, Any] = field(default_factory=dict)
    # A general relaxation is an explicit mode.  Keep one complete baseline so
    # leaving the mode can either commit the current geometry as one undoable
    # change or restore the exact pre-relaxation document.
    relaxation_baseline: Optional[SessionHistoryState] = field(
        default=None,
        repr=False,
    )
    relaxation_mode_active: bool = False
    
    # Communication
    websockets: List[Any] = field(default_factory=list)
    config: Dict[str, Any] = field(default_factory=dict)
    # Never serialized into project settings or exposed as an absolute path.
    project_file_binding: Optional[Dict[str, str]] = field(default=None, repr=False)
    temporary_files: Set[str] = field(default_factory=set, repr=False)
    video_exports: Dict[str, Any] = field(default_factory=dict, repr=False)
    mode_transition_lock: threading.RLock = field(
        default_factory=threading.RLock,
        repr=False,
    )
    collaboration_revision: int = 0
    collaboration_events: deque = field(
        default_factory=lambda: deque(maxlen=512),
        repr=False,
    )
    collaboration_condition: threading.Condition = field(
        default_factory=threading.Condition,
        repr=False,
    )
    _trajectory_layout_compatible: Optional[bool] = field(
        default=None,
        repr=False,
    )
    _trajectory_identity_compatible: Optional[bool] = field(
        default=None,
        repr=False,
    )
    _content_frame_digests: Optional[List[str]] = field(default=None, repr=False)
    _content_aux_digest: Optional[str] = field(default=None, repr=False)
    _content_source_digest: Optional[str] = field(default=None, repr=False)
    _content_source_version: Optional[tuple] = field(default=None, repr=False)

    def _attach_default_calculator(self) -> bool:
        return not bool((self.config or {}).get("viz_only", False))

    def _ensure_session_calculator(self, atoms: Atoms):
        if atoms.calc is None and self._attach_default_calculator():
            ensure_default_calculator(atoms)

    def _copy_atoms(self, atoms: Atoms) -> Atoms:
        return copy_atoms_with_calc(atoms, attach_default=self._attach_default_calculator())

    def __post_init__(self):
        if type(self.working_atoms) is Atoms and len(self.working_atoms.constraints) > 1:
            model = editor_copy(self.working_atoms)
            model.calc = self.working_atoms.calc
            self.working_atoms = model
        for frame in (self.original_atoms, self.working_atoms, *self.original_frames, *self.trajectory_frames):
            record_stored_result_state(frame)
        self._ensure_session_calculator(self.original_atoms)
        if self.working_atoms.calc is None and self.original_atoms.calc:
            self.working_atoms.calc = copy_calculator(self.original_atoms.calc)
        else:
            self._ensure_session_calculator(self.working_atoms)
        if not self.original_frames:
            self.original_frames = [self._copy_atoms(self.original_atoms)]
        if self.trajectory_source is None and not self.trajectory_frames:
            self.trajectory_frames = [self._copy_atoms(self.working_atoms)]
        for frame in self.original_frames:
            self._ensure_session_calculator(frame)
        if self.trajectory_source is None:
            for frame in self.trajectory_frames:
                self._ensure_session_calculator(frame)
        if not self.original_volumetric_datasets:
            self.original_volumetric_datasets = list(self.volumetric_datasets)
        initial = self.config.get("initial_design_settings")
        if initial and "structureOverlays" in initial:
            self.structure_overlays = initial["structureOverlays"]
            self.config["initial_design_settings"] = {k: v for k, v in initial.items() if k != "structureOverlays"}
        self.refresh_trajectory_identity()

    def invalidate_scientific_content(self, *, all_frames: bool = False,
                                      auxiliary: bool = False) -> None:
        if all_frames:
            self._content_frame_digests = None
            self._content_source_digest = None
            self._content_source_version = None
        elif self._content_frame_digests is not None and 0 <= self.current_frame < len(self._content_frame_digests):
            self._content_frame_digests[self.current_frame] = ""
        if auxiliary:
            self._content_aux_digest = None

    def scientific_content_identity(self) -> str:
        """Digest persisted scientific content, independent of the displayed frame.

        Noncurrent frame digests are reused between mutations. The active frame
        is checked on each response so direct Python/agent edits cannot leave a
        stale clean identity; viewport-only frame navigation does not dirty it.
        """
        source = self.trajectory_source
        if hasattr(source, "check_source"):
            source.check_source()
        source_path = getattr(source, "path", None)
        source_digest = None
        if source is not None and source_path and Path(source_path).is_file():
            stat = Path(source_path).stat()
            version = (str(Path(source_path).resolve()), stat.st_size, stat.st_mtime_ns)
            if self._content_source_digest is None or self._content_source_version != version:
                source_hash = hashlib.sha256()
                with open(source_path, "rb", buffering=1024 * 1024) as handle:
                    for block in iter(lambda: handle.read(1024 * 1024), b""):
                        source_hash.update(block)
                _digest_value(source_hash, type(source).__name__)
                _digest_value(source_hash, getattr(source, "source_indices", None))
                _digest_value(source_hash, getattr(source, "metadata_plan", None))
                _digest_value(source_hash, self.frame_count)
                self._content_source_digest = source_hash.hexdigest()
                self._content_source_version = version
            source_digest = self._content_source_digest
            # The archive overlays the active working frame on the indexed source.
            source_frame = source.read_atoms(self.current_frame)
            source_frame_digest = _atoms_content_digest(source_frame)
            working_digest = _atoms_content_digest(self.working_atoms)
            if source_frame_digest != working_digest:
                source_digest = f"{source_digest}:{self.current_frame}:{working_digest}"
        else:
            if self._content_frame_digests is None or len(self._content_frame_digests) != self.frame_count:
                self._content_frame_digests = [""] * self.frame_count
            for index in range(self.frame_count):
                if index == self.current_frame:
                    frame = self.working_atoms
                elif source is not None:
                    if self._content_frame_digests[index]:
                        continue
                    frame = source.read_atoms(index)
                else:
                    if self._content_frame_digests[index]:
                        continue
                    frame = self.trajectory_frames[index]
                self._content_frame_digests[index] = _atoms_content_digest(frame)
        if self._content_aux_digest is None:
            auxiliary = hashlib.sha256()
            for dataset in self.volumetric_datasets:
                for key in ("name", "values", "cell", "origin", "pbc", "quantity",
                            "units", "source_format", "component", "endpoint_inclusive",
                            "metadata", "precision"):
                    _digest_value(auxiliary, key)
                    _digest_value(auxiliary, getattr(dataset, key, None))
                if isinstance(getattr(dataset, "atoms", None), Atoms):
                    _digest_value(auxiliary, _atoms_content_digest(dataset.atoms))
            self._content_aux_digest = auxiliary.hexdigest()
        combined = hashlib.sha256()
        if source_digest is not None:
            _digest_value(combined, source_digest)
        else:
            for frame_digest in self._content_frame_digests:
                _digest_value(combined, frame_digest)
        _digest_value(combined, self._content_aux_digest)
        if self.structure_overlays:
            if self._overlay_digest_cache[0] is not self.structure_overlays:
                from .structure_overlays import encode
                raw = encode(self.structure_overlays)
                self._overlay_digest_cache = (self.structure_overlays, hashlib.sha256(raw).digest())
            combined.update(self._overlay_digest_cache[1])
        else:
            self._overlay_digest_cache = (None, None)
        _digest_value(combined, self.commensurate_guest_name)
        if isinstance(self.commensurate_guest_atoms, Atoms):
            _digest_value(combined, _atoms_content_digest(self.commensurate_guest_atoms))
        return combined.hexdigest()

    def publish_collaboration_event(
        self,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Append one compact GUI/agent change event and wake CLI listeners."""
        with self.collaboration_condition:
            self.collaboration_revision += 1
            event = {
                "protocol": "v_ase.collaboration.v1",
                "type": str(payload.get("type") or "state.changed"),
                "revision": self.collaboration_revision,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "source": str(payload.get("source") or "human"),
                "categories": list(payload.get("categories") or []),
                "changed_paths": list(payload.get("changed_paths") or []),
                "summary": str(payload.get("summary") or "Session state changed."),
                "session_id": self.session_id,
                "document": str(
                    payload.get("document")
                    or (self.config or {}).get("document_name")
                    or "Untitled"
                ),
                "frame": int(payload.get("frame") or 0),
                "atom_count": int(payload.get("atom_count") or 0),
                "selection_count": int(payload.get("selection_count") or 0),
                "state_path": f"/api/ai/state/{self.session_id}",
            }
            self.collaboration_events.append(event)
            self.collaboration_condition.notify_all()
            return dict(event)

    def collaboration_events_after(
        self,
        after_revision: int,
        *,
        timeout: float = 20.0,
    ) -> Dict[str, Any]:
        """Long-poll compact collaboration events newer than a revision."""
        after = max(0, int(after_revision))
        wait_seconds = max(0.0, min(float(timeout), 30.0))
        deadline = time.monotonic() + wait_seconds
        with self.collaboration_condition:
            while (
                self.collaboration_revision <= after
                and wait_seconds > 0
            ):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                self.collaboration_condition.wait(timeout=remaining)

            events = [
                dict(event)
                for event in self.collaboration_events
                if int(event["revision"]) > after
            ]
            earliest_revision = (
                int(self.collaboration_events[0]["revision"])
                if self.collaboration_events
                else self.collaboration_revision + 1
            )
            return {
                "protocol": "v_ase.collaboration.v1",
                "session_id": self.session_id,
                "revision": self.collaboration_revision,
                "events": events,
                "gap": bool(after < earliest_revision - 1),
            }

    def _history_state(
        self,
        *,
        frame_index: Optional[int] = None,
        include_trajectory: bool = False,
        include_original: bool = False,
        include_volumetric: bool = False,
        include_atom_addition: bool = True,
    ) -> SessionHistoryState:
        addition_snapshot = None
        if include_atom_addition:
            from .add_atoms import snapshot_atom_addition_session

            addition_snapshot = snapshot_atom_addition_session(self.atom_addition)
        snapshot_frame = int(self.current_frame if (
            frame_index is None or include_trajectory
            or not 0 <= int(frame_index) < self.frame_count
        ) else frame_index)
        frame_atoms = self.working_atoms if snapshot_frame == self.current_frame else (
            self.trajectory_frames[snapshot_frame] if self.trajectory_source is None
            else self.trajectory_source.read_atoms(snapshot_frame)
        )
        return SessionHistoryState(
            trajectory_source=self.trajectory_source if include_trajectory else None,
            structure_overlays=self.structure_overlays,
            working_atoms=self._copy_atoms(frame_atoms),
            current_frame=snapshot_frame,
            trajectory_frames=(
                [self._copy_atoms(frame) for frame in self.trajectory_frames]
                if include_trajectory
                else None
            ),
            original_atoms=(
                self._copy_atoms(self.original_atoms)
                if include_original
                else None
            ),
            original_frames=(
                [self._copy_atoms(frame) for frame in self.original_frames]
                if include_original
                else None
            ),
            original_volumetric_datasets=list(self.original_volumetric_datasets) if include_volumetric else None,
            volumetric_datasets=(
                list(self.volumetric_datasets)
                if include_volumetric
                else None
            ),
            includes_atom_addition=include_atom_addition,
            atom_addition=addition_snapshot,
        )

    def _restore_history_state(self, state: SessionHistoryState) -> None:
        # Invalidate every worker before restoring geometry. Their callbacks
        # check these run ids and cannot overwrite the restored document.
        self.stop_relax = True
        self.relax_restart_requested = False
        self.relax_run_id += 1
        self.is_relaxing = False
        self.relaxation_mode_active = False
        self.relaxation_baseline = None
        self.relax_params.clear()
        active_addition = self.atom_addition
        if active_addition is not None:
            lock = getattr(active_addition, "lock", None)
            if lock is not None:
                with lock:
                    active_addition.stop_requested = True
                    active_addition.run_id += 1
                    active_addition.is_relaxing = False
        if self.registry_relaxation is not None:
            self.registry_relaxation.stop_requested = True
            self.registry_relaxation.run_id += 1
        if state.includes_atom_addition:
            from .add_atoms import snapshot_atom_addition_session

            self.atom_addition = snapshot_atom_addition_session(state.atom_addition)
        self.structure_overlays = state.structure_overlays
        self.commensurate_search_cache = None
        if state.trajectory_frames is not None:
            self.trajectory_frames = [
                self._copy_atoms(frame)
                for frame in state.trajectory_frames
            ]
            self.trajectory_source = state.trajectory_source
        if state.original_atoms is not None:
            self.original_atoms = self._copy_atoms(state.original_atoms)
        if state.original_frames is not None:
            self.original_frames = [
                self._copy_atoms(frame)
                for frame in state.original_frames
            ]
        if state.original_volumetric_datasets is not None:
            self.original_volumetric_datasets = list(state.original_volumetric_datasets)
        if state.volumetric_datasets is not None:
            self.volumetric_datasets = list(state.volumetric_datasets)
        frame_count = max(1, self.frame_count)
        self.current_frame = max(0, min(int(state.current_frame), frame_count - 1))
        self.working_atoms = self._copy_atoms(state.working_atoms)
        if state.trajectory_frames is None and self.trajectory_source is None and self.trajectory_frames:
            self.trajectory_frames[self.current_frame] = self._copy_atoms(
                self.working_atoms
            )
        self.invalidate_trajectory_layout()
        self.refresh_trajectory_identity()
        self.invalidate_scientific_content(
            all_frames=state.trajectory_frames is not None,
            auxiliary=state.volumetric_datasets is not None,
        )
        self.stop_relax = False

    def push_history(
        self,
        *,
        include_trajectory: bool = False,
        include_original: bool = False,
        include_volumetric: bool = False,
        include_atom_addition: bool = True,
        appearance_only: bool = False,
    ):
        """Save the mutation's complete affected scope for Undo."""
        self.invalidate_scientific_content(
            all_frames=include_trajectory or include_original,
            auxiliary=include_volumetric,
        )
        self.history.append(self._history_state(
            include_trajectory=include_trajectory,
            include_original=include_original,
            include_volumetric=include_volumetric,
            include_atom_addition=include_atom_addition,
        ))
        self.history[-1].appearance_only = appearance_only
        if len(self.history) > 50:
            # An Add Atoms session owns one baseline entry that Cancel must be
            # able to restore even after many placement/region actions. Keep
            # that entry pinned while evicting the oldest intermediate state.
            addition = self.atom_addition
            protected_index = getattr(addition, "history_index", None)
            remove_index = 0
            if (
                isinstance(protected_index, int)
                and 0 <= protected_index < len(self.history)
                and protected_index == 0
            ):
                remove_index = 1
            self.history.pop(remove_index)
            if (
                isinstance(protected_index, int)
                and remove_index < protected_index
            ):
                addition.history_index -= 1
                for state in self.history:
                    snapshot = state.atom_addition
                    snapshot_index = getattr(snapshot, "history_index", None)
                    if isinstance(snapshot_index, int) and snapshot_index > 0:
                        snapshot.history_index -= 1
        self.redo_stack.clear()

    def undo(self) -> Optional[Atoms]:
        if not self.history:
            return None

        state = self.history.pop()
        self.redo_stack.append(self._history_state(
            frame_index=state.current_frame,
            include_trajectory=state.trajectory_frames is not None,
            include_original=state.original_frames is not None,
            include_volumetric=state.volumetric_datasets is not None,
            include_atom_addition=state.includes_atom_addition,
        ))
        self.redo_stack[-1].appearance_only = state.appearance_only
        self._restore_history_state(state)
        return self.working_atoms

    def redo(self) -> Optional[Atoms]:
        if not self.redo_stack:
            return None

        state = self.redo_stack.pop()
        self.history.append(self._history_state(
            frame_index=state.current_frame,
            include_trajectory=state.trajectory_frames is not None,
            include_original=state.original_frames is not None,
            include_volumetric=state.volumetric_datasets is not None,
            include_atom_addition=state.includes_atom_addition,
        ))
        self.history[-1].appearance_only = state.appearance_only
        self._restore_history_state(state)
        return self.working_atoms

    def preserve_calculator(self, new_atoms: Atoms):
        """Helper to ensure calculator follows structure changes."""
        if self.working_atoms.calc:
            new_atoms.calc = copy_calculator(self.working_atoms.calc)
        else:
            self._ensure_session_calculator(new_atoms)
        self.working_atoms = new_atoms
        self.invalidate_trajectory_layout()

    @property
    def frame_count(self) -> int:
        if self.trajectory_source is not None:
            return int(self.trajectory_source.frame_count)
        return len(self.trajectory_frames)

    def invalidate_trajectory_layout(self) -> None:
        self._trajectory_layout_compatible = None
        self._trajectory_identity_compatible = None

    def refresh_trajectory_identity(self) -> Dict[str, Any]:
        """Cache ordered labels and their ASE elements for the whole trajectory."""
        from .trajectory_tools import trajectory_match_compatible

        if self.trajectory_source is not None:
            template = getattr(self.trajectory_source, "template_atoms", None)
            frames = [template] if isinstance(template, Atoms) else [self.working_atoms]
        else:
            frames = self.trajectory_frames or [self.working_atoms]

        labels: List[str] = []
        elements: Dict[str, List[str]] = {}
        counts: Dict[str, int] = {}
        # Reuse the composition of adjacent MD frames inside this refresh
        # only. A later edit or relabeling always starts from the live arrays.
        previous = None
        frame_counts = {}
        for frame in frames:
            if not isinstance(frame, Atoms):
                continue
            if (previous is not None and np.array_equal(previous.numbers, frame.numbers)
                    and same_label_storage(previous, frame)):
                for label, count in frame_counts.items():
                    counts[label] += count
                continue
            previous = frame
            frame_counts = {}
            frame_labels = atom_labels(frame)
            frame_elements = frame.get_chemical_symbols()
            for label, element in zip(frame_labels, frame_elements):
                frame_counts[label] = frame_counts.get(label, 0) + 1
                counts[label] = counts.get(label, 0) + 1
                if label not in elements:
                    labels.append(label)
                    elements[label] = []
                if element not in elements[label]:
                    elements[label].append(element)

        payload = {"labels": labels, "elements": elements, "counts": counts}
        self.config["interpolated_frames"] = [
            i for i, frame in enumerate(frames)
            if isinstance(frame, Atoms) and frame.info.get("v_ase_interpolated") is True
        ] if self.trajectory_source is None else []
        self.config["trajectory_identity"] = payload
        self.config["trajectory_match_compatible"] = trajectory_match_compatible(frames)
        return payload

    def sync_current_frame(self):
        if self.trajectory_source is not None:
            return
        if not self.trajectory_frames:
            return
        self.trajectory_frames[self.current_frame] = self._copy_atoms(self.working_atoms)

    def set_frame(self, frame_index: int) -> Atoms:
        if self.trajectory_source is not None:
            if frame_index < 0 or frame_index >= self.frame_count:
                raise IndexError(f"Frame index {frame_index} is out of range")
            # Reading can reject changed identity/species or malformed data.
            # Keep the previous frame intact until the new frame is valid.
            next_atoms = self.trajectory_source.read_atoms(frame_index)
            record_stored_result_state(next_atoms)
            if next_atoms.calc is None:
                if self.original_atoms.calc and not isinstance(self.original_atoms.calc, SinglePointCalculator):
                    next_atoms.calc = copy_calculator(self.original_atoms.calc)
                else:
                    self._ensure_session_calculator(next_atoms)
            self.working_atoms = next_atoms
            self.current_frame = frame_index
            return self.working_atoms
        if not self.trajectory_frames:
            return self.working_atoms
        if frame_index < 0 or frame_index >= len(self.trajectory_frames):
            raise IndexError(f"Frame index {frame_index} is out of range")
        self.current_frame = frame_index
        self.working_atoms = self._copy_atoms(self.trajectory_frames[frame_index])
        return self.working_atoms

    def reset_current_frame(self):
        if self.trajectory_source is not None:
            self.set_frame(self.current_frame)
            return
        source = self.original_frames[self.current_frame] if self.current_frame < len(self.original_frames) else self.original_atoms
        self.working_atoms = self._copy_atoms(source)
        self.invalidate_trajectory_layout()
        self.sync_current_frame()

    def reset_all_frames(self):
        """Restore every trajectory frame to the originally loaded coordinates/cell."""
        if self.trajectory_source is not None:
            self.set_frame(self.current_frame)
            self.volumetric_datasets = list(self.original_volumetric_datasets)
            return
        if self.original_frames:
            self.trajectory_frames = [self._copy_atoms(frame) for frame in self.original_frames]
        else:
            self.trajectory_frames = [self._copy_atoms(self.original_atoms)]
        self.current_frame = min(self.current_frame, len(self.trajectory_frames) - 1)
        self.working_atoms = self._copy_atoms(self.trajectory_frames[self.current_frame])
        self.volumetric_datasets = list(self.original_volumetric_datasets)
        self.invalidate_trajectory_layout()

    def cleanup_temporary_files(self):
        for path in tuple(self.temporary_files):
            try:
                os.unlink(path)
            except OSError:
                pass
        self.temporary_files.clear()

    def release_trajectory_source(self) -> None:
        source = self.trajectory_source
        self.trajectory_source = None
        close = getattr(source, "close", None)
        if callable(close):
            try:
                close()
            except Exception:
                pass

    def stop_background_operations(self) -> None:
        """Invalidate all workers without waiting on daemon-thread teardown."""
        for encoder in list(self.video_exports.values()):
            encoder.abort()
        self.video_exports.clear()
        self.stop_relax = True
        self.relax_restart_requested = False
        self.relax_run_id += 1
        self.is_relaxing = False
        self.relaxation_mode_active = False
        addition = self.atom_addition
        if addition is not None:
            lock = getattr(addition, "lock", None)
            if lock is None:
                addition.stop_requested = True
                addition.run_id += 1
                addition.is_relaxing = False
            else:
                with lock:
                    addition.stop_requested = True
                    addition.run_id += 1
                    addition.is_relaxing = False
        registry = self.registry_relaxation
        if registry is not None:
            lock = getattr(registry, "lock", None)
            if lock is None:
                registry.stop_requested = True
                registry.run_id += 1
                registry.is_relaxing = False
            else:
                with lock:
                    registry.stop_requested = True
                    registry.run_id += 1
                    registry.is_relaxing = False

    def release_resources(self) -> None:
        """Release process resources and large references owned by a closed tab."""
        self.stop_background_operations()
        self.release_trajectory_source()
        self.cleanup_temporary_files()
        self.websockets.clear()
        self.history.clear()
        self.redo_stack.clear()
        self.trajectory_frames.clear()
        self.original_frames.clear()
        self.volumetric_datasets.clear()
        self.original_volumetric_datasets.clear()
        self.commensurate_guest_atoms = None
        self.commensurate_search_cache = None
        self.atom_addition = None
        self.registry_relaxation = None
        self.relaxation_baseline = None
        self.relax_params.clear()
        self.collaboration_events.clear()

sessions: Dict[str, EditorSession] = {}


@dataclass
class EditorWorkspace:
    """A browser workspace containing independent editor documents."""

    workspace_id: str
    host_session: EditorSession
    session_ids: List[str] = field(default_factory=list)
    closed: bool = False
    lock: threading.RLock = field(default_factory=threading.RLock, repr=False)
    collaboration_revision: int = 0
    collaboration_events: deque = field(
        default_factory=lambda: deque(maxlen=1024),
        repr=False,
    )
    collaboration_condition: threading.Condition = field(
        default_factory=threading.Condition,
        repr=False,
    )

    @property
    def host_session_id(self) -> str:
        return self.host_session.session_id

    def publish_collaboration_event(
        self,
        document_event: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Append one document event to the workspace-wide CLI stream."""
        with self.collaboration_condition:
            self.collaboration_revision += 1
            event = {
                **dict(document_event),
                "revision": self.collaboration_revision,
                "document_revision": int(document_event["revision"]),
                "workspace_id": self.workspace_id,
            }
            self.collaboration_events.append(event)
            self.collaboration_condition.notify_all()
            return dict(event)

    def collaboration_events_after(
        self,
        after_revision: int,
        *,
        timeout: float = 20.0,
    ) -> Dict[str, Any]:
        """Long-poll all document changes in this workspace."""
        after = max(0, int(after_revision))
        wait_seconds = max(0.0, min(float(timeout), 30.0))
        deadline = time.monotonic() + wait_seconds
        with self.collaboration_condition:
            while (
                self.collaboration_revision <= after
                and wait_seconds > 0
            ):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                self.collaboration_condition.wait(timeout=remaining)
            events = [
                dict(event)
                for event in self.collaboration_events
                if int(event["revision"]) > after
            ]
            earliest_revision = (
                int(self.collaboration_events[0]["revision"])
                if self.collaboration_events
                else self.collaboration_revision + 1
            )
            return {
                "protocol": "v_ase.collaboration.v1",
                "workspace_id": self.workspace_id,
                "revision": self.collaboration_revision,
                "events": events,
                "gap": bool(after < earliest_revision - 1),
            }


workspaces: Dict[str, EditorWorkspace] = {}
_workspaces_lock = threading.RLock()


def create_workspace(host_session: EditorSession) -> EditorWorkspace:
    workspace_id = str(uuid.uuid4())
    host_session.config["workspace_id"] = workspace_id
    host_session.config["workspace_auto_close_on_disconnect"] = bool(
        host_session.config.get(
            "workspace_auto_close_on_disconnect",
            host_session.config.get("auto_close_on_disconnect", True),
        )
    )
    # Document sockets must never finalize the host independently. The
    # workspace socket owns browser-close behavior through the preserved flag.
    host_session.config["auto_close_on_disconnect"] = False
    host_session.config.setdefault("document_name", "Untitled")
    workspace = EditorWorkspace(
        workspace_id=workspace_id,
        host_session=host_session,
        session_ids=[host_session.session_id],
    )
    with _workspaces_lock:
        workspaces[workspace_id] = workspace
    return workspace


def get_workspace(workspace_id: str) -> EditorWorkspace:
    with _workspaces_lock:
        workspace = workspaces.get(workspace_id)
    if workspace is None or workspace.closed:
        raise ValueError(f"Workspace {workspace_id} not found")
    return workspace


def create_workspace_session(
    workspace: EditorWorkspace,
    *,
    source_session_id: str | None = None,
    copy_frame: int | None = None,
) -> EditorSession:
    """Create a blank document or an independent editable source-frame copy."""
    with workspace.lock:
        if source_session_id and source_session_id not in workspace.session_ids:
            raise ValueError("The source document is outside this workspace.")
        source = sessions.get(source_session_id or "") or workspace.host_session
        source_config = source.config or {}
        config = {
            key: source_config.get(key)
            for key in (
                "show_cell",
                "show_axes",
                "show_bonds",
                "apply_constraint",
                "allow_relax",
                "viz_only",
                "theme",
                "launch_directory",
            )
            if key in source_config
        }
        config.update({
            "initial_design_settings": None,
            "viz_only": False,
            "empty_workspace": True,
            "auto_close_on_disconnect": False,
            "workspace_id": workspace.workspace_id,
            "document_name": "Untitled",
        })
        session_id = str(uuid.uuid4())
        if copy_frame is None:
            original, working = Atoms(), Atoms()
        else:
            if not source_session_id or source.session_id != source_session_id:
                raise ValueError("The trajectory is no longer open.")
            if type(copy_frame) is not int or not 0 <= copy_frame < source.frame_count:
                raise ValueError("Choose a valid source frame.")
            if source.is_relaxing or source.atom_addition is not None:
                raise ValueError("Finish the active operation before copying a frame.")
            # Do not switch the source frame or materialize a lazy trajectory.
            atoms = source.working_atoms if copy_frame == source.current_frame else (
                source.trajectory_source.read_atoms(copy_frame) if source.trajectory_source is not None
                else source.trajectory_frames[copy_frame])
            original = source._copy_atoms(atoms)
            working = source._copy_atoms(original)
            config.update(empty_workspace=False, document_name=f"Frame {copy_frame + 1} · Copy")
        session = EditorSession(
            session_id=session_id,
            original_atoms=original,
            working_atoms=working,
            original_frames=[source._copy_atoms(original)],
            trajectory_frames=[source._copy_atoms(working)],
            config=config,
        )
        sessions[session_id] = session
        workspace.session_ids.append(session_id)
        return session


def remove_workspace_session(workspace: EditorWorkspace, session_id: str) -> None:
    """Remove one document without finalizing the surrounding workspace."""
    with workspace.lock:
        if session_id not in workspace.session_ids:
            raise ValueError(f"Session {session_id} is not part of workspace {workspace.workspace_id}")
        workspace.session_ids.remove(session_id)
        session = sessions.get(session_id)
        if session is None:
            return
        session.stop_background_operations()
        if session_id != workspace.host_session_id:
            sessions.pop(session_id, None)
            session.release_resources()


def move_workspace_session(source: EditorWorkspace, session_id: str,
                           target: EditorWorkspace | None = None) -> EditorWorkspace:
    """Move the live session, including history/jobs/resources; never copy atoms.

    A source window keeps a blank document when its last tab is detached.
    Moving its original tab also transfers host ownership, so closing the old
    window cannot release the detached document's trajectories or calculators.
    """
    from contextlib import ExitStack
    with _workspaces_lock, ExitStack() as stack:
        for workspace in sorted({w.workspace_id: w for w in (source, target) if w}.values(),
                                key=lambda w: w.workspace_id):
            stack.enter_context(workspace.lock)
        if source.closed or session_id not in source.session_ids:
            raise ValueError("The document is no longer in this workspace")
        if target is source or (target and target.closed):
            raise ValueError("Choose a different open workspace")
        session = get_session(session_id)
        if len(source.session_ids) == 1:
            create_workspace_session(source)
        source.session_ids.remove(session_id)
        if source.host_session_id == session_id:
            source.host_session = get_session(source.session_ids[0])
        if target is None:
            target = create_workspace(session)
        else:
            target.session_ids.append(session_id)
            session.config['workspace_id'] = target.workspace_id
        session.config['auto_close_on_disconnect'] = False
        return target


def finalize_workspace(workspace_id: str, *, notify_host: bool = True) -> None:
    """Close all child documents and release the blocking host session."""
    with _workspaces_lock:
        workspace = workspaces.get(workspace_id)
    if workspace is None:
        return
    with workspace.lock:
        if workspace.closed:
            return
        workspace.closed = True
        host = workspace.host_session
        host.stop_background_operations()
        host.result_atoms = copy_atoms_with_calc(
            host.working_atoms,
            attach_default=not bool((host.config or {}).get("viz_only", False)),
        )
        for session_id in tuple(workspace.session_ids):
            session = sessions.get(session_id)
            if session is None:
                continue
            session.stop_background_operations()
            if session_id != workspace.host_session_id:
                sessions.pop(session_id, None)
                session.release_resources()
        workspace.session_ids.clear()
        host.release_resources()
        if notify_host:
            host.done_event.set()
        else:
            # A native window is one of several owners of a single process.
            # Its original ASEEditor watcher must not stop their shared server.
            sessions.pop(host.session_id, None)
    with _workspaces_lock:
        workspaces.pop(workspace_id, None)

def copy_atoms_with_calc(atoms: Atoms, attach_default: bool = True) -> Atoms:
    copied = editor_copy(atoms)
    record_stored_result_state(copied)
    if isinstance(atoms.calc, SinglePointCalculator):
        # Copy the original calculator snapshot, even when it is stale for this
        # frame. Returning to its geometry can then recover the true results.
        copied.calc = copy.copy(atoms.calc)
        if atoms.calc.atoms is not None:
            copied.calc.atoms = atoms.calc.atoms.copy()
        copied.calc.results = copy.deepcopy(atoms.calc.results)
    elif atoms.calc:
        copied.calc = copy_calculator(atoms.calc)
        if is_vase_repulsion_calculator(atoms.calc):
            results = cached_calculator_results(atoms)
            if results:
                copied.calc.atoms = atoms.calc.atoms.copy()
                copied.calc.results = copy.deepcopy(results)
    elif attach_default:
        ensure_default_calculator(copied)
    return copied

def get_session(session_id: str) -> EditorSession:
    if session_id not in sessions:
        raise ValueError(f"Session {session_id} not found")
    return sessions[session_id]


def replace_session_frames(
    session: EditorSession,
    frames: List[Atoms],
    *,
    trajectory_source=None,
    current_frame: int = 0,
    initial_design_settings: Optional[Dict[str, Any]] = None,
    volumetric_datasets: Optional[List[Any]] = None,
) -> None:
    """Replace the loaded document while preserving the session's UI mode."""
    if not frames or not all(isinstance(frame, Atoms) for frame in frames):
        raise ValueError("A loaded document must contain at least one ASE Atoms frame.")

    attach_default = not bool((session.config or {}).get("viz_only", False))
    original_frames = [copy_atoms_with_calc(frame, attach_default=attach_default) for frame in frames]
    working_frames = [copy_atoms_with_calc(frame, attach_default=attach_default) for frame in frames]
    available_frames = (
        int(trajectory_source.frame_count)
        if trajectory_source is not None
        else len(working_frames)
    )
    frame_index = max(0, min(int(current_frame), available_frames - 1))

    session.release_trajectory_source()
    session.original_frames = original_frames
    session.trajectory_frames = working_frames
    session.trajectory_source = trajectory_source
    session.volumetric_datasets = list(volumetric_datasets or [])
    session.original_volumetric_datasets = list(volumetric_datasets or [])
    session.commensurate_guest_atoms = None
    session.commensurate_guest_name = None
    session.commensurate_search_cache = None
    session.atom_addition = None
    session.registry_relaxation = None
    session.current_frame = frame_index
    session.original_atoms = copy_atoms_with_calc(original_frames[0], attach_default=attach_default)
    source_atoms = (
        trajectory_source.read_atoms(frame_index)
        if trajectory_source is not None and frame_index >= len(working_frames)
        else working_frames[frame_index]
    )
    session.working_atoms = copy_atoms_with_calc(source_atoms, attach_default=attach_default)
    session.result_atoms = None
    session.history.clear()
    session.redo_stack.clear()
    session.stop_relax = False
    session.is_relaxing = False
    session.relax_restart_requested = False
    session.relax_run_id += 1
    session.relax_params.clear()
    session.relaxation_baseline = None
    session.relaxation_mode_active = False
    session.invalidate_trajectory_layout()
    session.pending_overlay = None
    session.structure_overlays = (initial_design_settings or {}).get("structureOverlays", {})
    session.config["initial_design_settings"] = None if initial_design_settings is None else {
        k: v for k, v in initial_design_settings.items() if k != "structureOverlays"
    }
    session.refresh_trajectory_identity()
    session.invalidate_scientific_content(all_frames=True, auxiliary=True)


def append_session_frames(session: EditorSession, frames: List[Atoms]) -> int:
    """Append frames while preserving the active frame and its working edits."""
    if not frames or not all(isinstance(frame, Atoms) for frame in frames):
        raise ValueError("At least one ASE Atoms frame is required for trajectory append.")

    attach_default = not bool((session.config or {}).get("viz_only", False))
    is_empty = bool((session.config or {}).get("empty_workspace", False)) and len(session.working_atoms) == 0

    if is_empty:
        existing_original: List[Atoms] = []
        existing_working: List[Atoms] = []
        current_frame = 0
    elif session.trajectory_source is not None:
        existing_original = [
            copy_atoms_with_calc(
                session.trajectory_source.read_atoms(index),
                attach_default=attach_default,
            )
            for index in range(session.frame_count)
        ]
        existing_working = [
            copy_atoms_with_calc(frame, attach_default=attach_default)
            for frame in existing_original
        ]
        current_frame = max(0, min(session.current_frame, len(existing_working) - 1))
        existing_working[current_frame] = copy_atoms_with_calc(
            session.working_atoms,
            attach_default=attach_default,
        )
    else:
        session.sync_current_frame()
        existing_working = [
            copy_atoms_with_calc(frame, attach_default=attach_default)
            for frame in (session.trajectory_frames or [session.working_atoms])
        ]
        existing_original = [
            copy_atoms_with_calc(frame, attach_default=attach_default)
            for frame in (session.original_frames or [session.original_atoms])
        ]
        if len(existing_original) < len(existing_working):
            existing_original.extend(
                copy_atoms_with_calc(frame, attach_default=attach_default)
                for frame in existing_working[len(existing_original):]
            )
        current_frame = max(0, min(session.current_frame, len(existing_working) - 1))

    appended_original = [
        copy_atoms_with_calc(frame, attach_default=attach_default)
        for frame in frames
    ]
    appended_working = [
        copy_atoms_with_calc(frame, attach_default=attach_default)
        for frame in frames
    ]
    session.release_trajectory_source()
    session.original_frames = existing_original + appended_original
    session.trajectory_frames = existing_working + appended_working
    session.invalidate_scientific_content(all_frames=True, auxiliary=True)
    session.current_frame = current_frame
    session.original_atoms = copy_atoms_with_calc(
        session.original_frames[0],
        attach_default=attach_default,
    )
    session.working_atoms = copy_atoms_with_calc(
        session.trajectory_frames[current_frame],
        attach_default=attach_default,
    )
    session.result_atoms = None
    session.atom_addition = None
    session.registry_relaxation = None
    session.history.clear()
    session.redo_stack.clear()
    session.stop_relax = False
    session.is_relaxing = False
    session.relax_restart_requested = False
    session.relax_run_id += 1
    session.relax_params.clear()
    session.relaxation_baseline = None
    session.relaxation_mode_active = False
    session.invalidate_trajectory_layout()
    session.config["empty_workspace"] = False
    session.refresh_trajectory_identity()
    session.cleanup_temporary_files()
    return len(appended_working)
