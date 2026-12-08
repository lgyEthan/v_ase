"""Attach flag motion from a v_ase project to the documentation's castle scene."""

import argparse
import json
from pathlib import Path

import numpy as np

from v_ase.project import read_project_archive


def add_flag_animation(project_path, scene_path, fps):
    project = read_project_archive(project_path)
    scene = json.loads(scene_path.read_text())
    display = project.settings["display"]
    frames = project.frames
    first = frames[0]
    labels = first.arrays["v_ase_atom_type"]
    visible = np.array([display.get("labelVisible", {}).get(str(label), True) for label in labels])
    first_positions = first.positions[visible]
    if not np.array_equal(first_positions, scene["frames"][0]["positions"]):
        raise ValueError("The visible starting geometry must match the docs castle.")
    if len(frames) < 2 or any(not np.array_equal(frame.numbers, first.numbers) for frame in frames):
        raise ValueError("The animation requires a fixed atom order.")
    positions = np.stack([frame.positions[visible] for frame in frames])
    changed = np.flatnonzero(np.any(np.abs(positions - first_positions) > 1e-8, axis=(0, 2)))
    if not changed.size:
        raise ValueError("The input contains no flag motion.")

    scene["settings"]["display"]["lightingMode"] = "studio-shadow"
    scene["exportProfile"]["options"].update(
        renderMode="studio-shadow",
        sunPosition=display["sunPosition"],
        sunTarget=display["sunTarget"],
        sunIntensity=display["sunIntensity"],
    )
    scene["flagAnimation"] = dict(
        fps=fps,
        atomIndices=changed.tolist(),
        frames=np.round(positions[:, changed].reshape(len(frames), -1), 5).tolist(),
    )
    scene_path.write_text(json.dumps(scene, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("scene", type=Path)
    parser.add_argument("--fps", type=int, default=24, choices=range(1, 61), metavar="1–60")
    args = parser.parse_args()
    add_flag_animation(args.project, args.scene, args.fps)
