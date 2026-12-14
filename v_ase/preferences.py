"""Per-user v_ase preferences stored outside structure and project files."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
import sys
import tempfile
import threading
from typing import Any


PREFERENCES_SCHEMA = "v_ase.user_preferences.v1"
MAX_PREFERENCES_BYTES = 8 * 1024 * 1024
_PREFERENCES_FILENAME = "preferences.json"
_preferences_lock = threading.RLock()


def preferences_directory() -> Path:
    """Return the platform-native directory for the current OS user's settings."""
    override = os.environ.get("V_ASE_CONFIG_DIR")
    if override:
        return Path(override).expanduser()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "v_ase"
    if os.name == "nt":
        root = os.environ.get("APPDATA")
        return (Path(root) if root else Path.home() / "AppData" / "Roaming") / "v_ase"
    root = os.environ.get("XDG_CONFIG_HOME")
    return (Path(root).expanduser() if root else Path.home() / ".config") / "v_ase"


def preferences_path() -> Path:
    return preferences_directory() / _PREFERENCES_FILENAME


def _empty_preferences() -> dict[str, Any]:
    return {"schema": PREFERENCES_SCHEMA}


def _read_preferences() -> dict[str, Any]:
    path = preferences_path()
    try:
        if not path.is_file() or path.stat().st_size > MAX_PREFERENCES_BYTES:
            return _empty_preferences()
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError):
        return _empty_preferences()
    if not isinstance(value, dict) or value.get("schema") != PREFERENCES_SCHEMA:
        return _empty_preferences()
    return value


def _write_preferences(preferences: dict[str, Any]) -> None:
    payload = json.dumps(
        preferences,
        ensure_ascii=True,
        allow_nan=False,
        indent=2,
        sort_keys=True,
    ).encode("utf-8")
    if len(payload) > MAX_PREFERENCES_BYTES:
        raise ValueError("User preferences are too large to save.")
    directory = preferences_directory()
    directory.mkdir(parents=True, exist_ok=True)
    temporary_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=directory,
            prefix=".preferences-",
            suffix=".tmp",
            delete=False,
        ) as temporary:
            temporary_name = temporary.name
            temporary.write(payload)
            temporary.flush()
            os.fsync(temporary.fileno())
        try:
            os.chmod(temporary_name, 0o600)
        except OSError:
            pass
        os.replace(temporary_name, preferences_path())
        temporary_name = None
    finally:
        if temporary_name:
            try:
                os.unlink(temporary_name)
            except OSError:
                pass


def load_visual_defaults() -> dict[str, Any] | None:
    """Return a detached visual-default payload, or ``None`` when unset."""
    with _preferences_lock:
        settings = _read_preferences().get("visual_defaults")
        if not isinstance(settings, dict):
            return None
        return json.loads(json.dumps(settings, ensure_ascii=True, allow_nan=False))


def save_visual_defaults(settings: dict[str, Any]) -> dict[str, Any]:
    """Replace the current user's visual defaults and return a detached copy."""
    if not isinstance(settings, dict):
        raise ValueError("Visual defaults must be a JSON object.")
    detached = json.loads(json.dumps(settings, ensure_ascii=True, allow_nan=False))
    with _preferences_lock:
        preferences = _read_preferences()
        preferences["visual_defaults"] = detached
        _write_preferences(preferences)
    return json.loads(json.dumps(detached))


def clear_visual_defaults() -> bool:
    """Delete only saved visual defaults and report whether they existed."""
    with _preferences_lock:
        preferences = _read_preferences()
        existed = isinstance(preferences.pop("visual_defaults", None), dict)
        if len(preferences) == 1 and preferences.get("schema") == PREFERENCES_SCHEMA:
            try:
                preferences_path().unlink()
            except FileNotFoundError:
                pass
            except OSError:
                _write_preferences(preferences)
        else:
            _write_preferences(preferences)
        return existed


def graph_presets(graph, name=None, style=None):
    """Read, save, or remove a named chart style in the current user profile."""
    key = "trajectory_energy_presets" if graph == "energy" else "rdf_presets"
    with _preferences_lock:
        preferences = _read_preferences()
        presets = preferences.get(key)
        if not isinstance(presets, dict):
            presets = {}
        if name is not None:
            if style is None:
                presets.pop(name, None)
            else:
                presets[name] = style
            preferences[key] = presets
            _write_preferences(preferences)
        return presets


_TUTORIAL_KEY = "tutorial_progress"
_TUTORIAL_ID = re.compile(r"^[a-z0-9][a-z0-9.:_-]{0,79}$")
_TUTORIAL_MAX_IDS = 2000


def _tutorial_ids(values) -> list[str]:
    if not isinstance(values, (list, tuple)):
        return []
    return [value for value in values if isinstance(value, str) and _TUTORIAL_ID.match(value)]


def _tutorial_state(preferences: dict[str, Any]) -> dict[str, Any]:
    stored = preferences.get(_TUTORIAL_KEY)
    stored = stored if isinstance(stored, dict) else {}
    return {
        "completed": _tutorial_ids(stored.get("completed"))[:_TUTORIAL_MAX_IDS],
        "skipped": _tutorial_ids(stored.get("skipped"))[:_TUTORIAL_MAX_IDS],
        "last_step": stored.get("last_step") if isinstance(stored.get("last_step"), str)
        and _TUTORIAL_ID.match(stored.get("last_step")) else None,
        "postponed_version": str(stored.get("postponed_version") or "")[:40] or None,
        "updated": stored.get("updated") if isinstance(stored.get("updated"), (int, float)) else None,
    }


def tutorial_progress(update: dict[str, Any] | None = None, *, reset: bool = False) -> dict[str, Any]:
    """Read or merge the current OS user's in-app tutorial progress.

    Progress is keyed by stable step identifiers, never by counts, so a later
    release that adds steps resumes at the first step this user has not seen.
    """
    with _preferences_lock:
        preferences = _read_preferences()
        state = _tutorial_state(preferences)
        if reset:
            state = _tutorial_state({})
        if update is not None:
            if not isinstance(update, dict):
                raise ValueError("Tutorial progress must be a JSON object.")
            for key in ("completed", "skipped"):
                added = [item for item in _tutorial_ids(update.get(key)) if item not in state[key]]
                state[key] = (state[key] + added)[-_TUTORIAL_MAX_IDS:]
            # A completed step is no longer merely skipped.
            state["skipped"] = [item for item in state["skipped"] if item not in state["completed"]]
            if "last_step" in update:
                value = update.get("last_step")
                state["last_step"] = value if isinstance(value, str) and _TUTORIAL_ID.match(value) else None
            if "postponed_version" in update:
                state["postponed_version"] = str(update.get("postponed_version") or "")[:40] or None
        if update is not None or reset:
            import time

            state["updated"] = time.time()
            preferences[_TUTORIAL_KEY] = state
            _write_preferences(preferences)
        return json.loads(json.dumps(state))


def graph_background(graph, background=None):
    """Read or update the user's default graph background."""
    key = "trajectory_energy_background" if graph == "energy" else "rdf_background"
    with _preferences_lock:
        preferences = _read_preferences()
        if background is not None:
            preferences[key] = background
            _write_preferences(preferences)
        stored = preferences.get(key)
        return stored if isinstance(stored, dict) else None
