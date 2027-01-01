"""Typed controls for tutorial practice, files, panels, trajectories and LAMMPS."""
from copy import deepcopy

NUMBER = {"type": "number"}
POSITIVE = {"type": "number", "exclusiveMinimum": 0}
BOOLEAN = {"type": "boolean"}
STRING = {"type": "string", "minLength": 1}
INDEX = {"type": "integer", "minimum": 0}
INDICES = {"type": "array", "items": INDEX, "uniqueItems": True, "minItems": 1}
ATOM_POINTS = {"type": "array", "minItems": 2, "maxItems": 32, "description": "An index, or index and cellOffset for a periodic copy.",
               "items": {"anyOf": [INDEX, {"type": "object", "properties": {"index": INDEX, "cellOffset": {"type": "array", "items": {"type": "integer"}, "minItems": 3, "maxItems": 3}},
                                           "required": ["index", "cellOffset"], "additionalProperties": False}]}}
VECTOR = {"type": "array", "items": NUMBER, "minItems": 3, "maxItems": 3}
PAIR = {"type": "array", "items": NUMBER, "minItems": 2, "maxItems": 2}
PATH = {"type": "string", "minLength": 1, "description": "Relative path in the shared folder, as vase_files returns it."}


def note(schema, text):
    return {**deepcopy(schema), "description": text}


def choice(*values, text=None, default=None):
    return {"enum": list(values), **({"default": default} if default is not None else {}), **({"description": text} if text else {})}


# The panels of the editor, as in EDITOR_ROUTES of main.js.
PANELS = [
    "structure-info", "selection", "appearance", "bonding", "cell-replication", "polyhedra", "water", "scene-vectors",
    "view", "add-atoms", "transform", "cell-transform", "constraints",
    "scientific-tools", "build-match", "build-rigid", "crystallinity", "rdf",
    "displacement", "trajectory-energy", "forces", "isosurfaces", "volumetric", "registry-map", "export",
    "render-image", "render-video", "render-html", "render-geometry", "project", "settings", "save-guide",
]

LAMMPS = {
    "dataPath": note(PATH, "LAMMPS data file of the same system."),
    "inputPath": note(PATH, "LAMMPS input script. Only literal pair_coeff, mass and units lines are read; nothing runs."),
    "detachData": BOOLEAN,
    "units": choice("metal", "real", "si", "cgs", "electron", "micro", "nano", "lj", "unknown"),
    "atomStyle": choice("auto", "atomic", "charge", "molecular", "full", "bond", "angle"),
    "types": {"type": "object", "additionalProperties": {"type": "object", "additionalProperties": False, "properties": {
        "element": STRING, "label": {"type": "string", "maxLength": 100}, "mass": {"type": ["number", "null"]}, "resetMass": BOOLEAN}},
        "description": "By LAMMPS type number, for example {\"1\": {\"element\": \"O\"}}."},
    "properties": {"type": "array", "uniqueItems": True, "items": {"enum": ["masses", "types", "charges", "molecules", "bonds"]},
                   "description": "What to take from the data file."},
}

OVERLAY_PARTS = {
    "visible": BOOLEAN, "showAtoms": BOOLEAN, "showBonds": BOOLEAN, "showCell": BOOLEAN,
}


def _operations():
    edit, view = "edit", "view-or-edit"
    return {
        # ---- files and tabs ---------------------------------------------------
        "save-document": (view, {
            "path": note(PATH, "New file in the shared folder. Omit to save to the file this document already has."),
            "format": choice("vase", "html", text="vase: compact project. html: project with an offline 3D view. Default: from the file name, else vase."),
            "overwrite": note(BOOLEAN, "Replace an existing file. Only when the person asked for it.")}, [],
            "Save the editable project like Save and Save As. Afterwards the document has no unsaved changes and later saves, also by the person, go to that file. Use vase_export_project for a separate copy."),
        "open-panel": (view, {"panel": {"enum": PANELS}}, ["panel"],
            "Open a tool panel for the person, for example to show where a setting is. It changes no data."),
        "set-language": (view, {"language": choice("ko", "en", "system")}, ["language"], "Language of the interface, for every tab."),
        "set-full-screen": (view, {"on": BOOLEAN}, ["on"],
            "Full screen of the v_ase window on or off. Only when the person asks for it, because it covers their screen. While they use another app it waits until they come back to v_ase. A browser allows it only to the person."),
        "start-tutorial": (view, {"lesson": note(STRING, "Lesson ID from vase_app_state lessons, or continue.")}, ["lesson"],
            "Open the guided tutorial in its own window with practice documents, when the person wants a tutorial, or go to another lesson there. Then screen tutorial shows and uses it, step by step with the person."),
        # ---- trajectories -----------------------------------------------------
        "duplicate-frame": (edit, {"placement": choice("next", "end", default="next"), "frame": note(INDEX, "Default: the current frame.")}, [],
            "Copy a frame after itself or to the end of the trajectory."),
        "delete-frames": (edit, {"startFrame": INDEX, "endFrame": INDEX}, ["startFrame", "endFrame"],
            "Delete an inclusive range of source frames. At least one frame stays. Undo restores them."),
        "seek-relaxation-frame": (view, {"frame": INDEX}, ["frame"], "Show one step of the kept relaxation movie."),
        "add-structure-overlay": (view, {"path": PATH, "offset": note(VECTOR, "Angstrom. Default: beside this structure.")}, ["path"],
            "Show a second, independent structure in the same view. It takes no part in edits or exports of the host."),
        "change-structure-overlay": (view, {"id": STRING, "offset": VECTOR, **OVERLAY_PARTS,
            "supercell": {"type": "array", "items": {"type": "integer", "minimum": 1}, "minItems": 3, "maxItems": 3},
            "makeSupercellCell": note(BOOLEAN, "Edit mode: the repeated structure becomes the unit cell of the overlay.")}, ["id"],
            "Move, show, hide or repeat an overlay."),
        "remove-structure-overlay": (view, {"id": STRING}, ["id"], "Remove an overlay and its nested structures. Undo restores it."),
        "calculate-overlay-rdf": (view, {"id": STRING, "cutoff": {"type": ["number", "null"], "exclusiveMinimum": 0}, "bins": {"type": "integer", "minimum": 8, "maximum": 5000},
            "pairMode": choice("active", "all", "none"), "usePbc": BOOLEAN}, ["id"], "Radial distribution of an overlay, with its graph in the view."),
        "configure-lammps": (view, {**LAMMPS, "confirmWarnings": note(BOOLEAN, "Set after reading the warnings of vase_lammps_settings.")}, [],
            "Set units, elements, masses and data of a LAMMPS dump for every frame. Preview the same fields with vase_lammps_settings first."),
    }


def _queries():
    return {
        "app-state": {"description": "What the person sees now: document file and unsaved changes, open panel and dialog, recent messages, language, theme, running work, lessons.", "properties": {}},
        "measure": {"description": "Distance, bond angle and torsion (dihedral) between atoms of the current frame, direct and with the minimum image. Lengths in Angstrom, angles in degrees. Changes nothing, not even the selection.",
                    "properties": {"atoms": {**ATOM_POINTS, "description": "Atoms in order: an index, or index and cellOffset for a periodic copy. Three give an angle at the middle one, four a torsion."}}, "required": ["atoms"]},
        "structure-overlays": {"description": "Further structures shown in the current frame with offsets, repeats and visibility.", "properties": {}},
        "lammps-settings": {"description": "Preview of LAMMPS types, elements, masses, units and warnings for the given choices. Nothing is applied.", "properties": LAMMPS},

    }


SCREEN = choice("editor", "tabs", "tutorial", "tutorial-editor", default="editor",
                text="editor: the active document. tabs: the window around the document, with its tabs and the Scene sidebar. tutorial: the guide in the window of the tutorial. tutorial-editor: its practice document.")
SPOT = {**PAIR, "items": {"type": "number", "minimum": 0, "maximum": 1}, "description": "Place inside the control, as fractions from its left and top. Default: the middle."}
UI_STEP = {"type": "object", "additionalProperties": False, "required": ["action"], "properties": {
    "action": choice("click", "double-click", "right-click", "set", "press", "drag", "wheel", "hover", "files",
                     text="set: text, number, choice, switch or slider. press: keys. files: give shared files to a file chooser, or drop them on view3d. "),
    "ref": note(STRING, "Control from vase_ui_snapshot. view3d is the 3D view. Omit for press to use the focused control."),
    "value": {"type": ["string", "number", "boolean"], "description": "For set. A choice takes its value or its visible text."},
    "keys": note(STRING, "For press: one key such as Escape or Mod+Shift+Z, or several with spaces, such as G X 0.5 Enter. A number is typed digit by digit. Mod is Command on a Mac and Control elsewhere."),
    "at": SPOT, "to": {**SPOT, "description": "End of a drag, as fractions."},
    "atom": note(INDEX, "3D view only: act at this atom instead of at."),
    "toAtom": note(INDEX, "3D view only: end the drag at this atom."),
    "toRef": note(STRING, "End the drag on this control. On screen tutorial, view3d is the practice document."),
    "button": choice("left", "middle", "right", default="left"),
    "modifiers": {"type": "array", "uniqueItems": True, "items": {"enum": ["Shift", "Control", "Alt", "Meta"]}},
    "delta": note(NUMBER, "Wheel distance in pixels. Positive scrolls down and zooms out."),
    "paths": {"type": "array", "minItems": 1, "maxItems": 20, "items": PATH, "description": "For files."},
}}
UI_ACTIONS = {
    "snapshot": ({
        "screen": SCREEN,
        "query": note(STRING, "Only controls whose name, group or value contains this text."),
        "limit": {"type": "integer", "minimum": 1, "maximum": 400, "default": 120}, "offset": INDEX,
        "includeText": note(BOOLEAN, "Also return the text of the open panel, such as results and notes."),
    }, [], "Read the interface as the person sees it: every visible control with its name, state, value and choices, plus the open panel, dialog and messages. Use it only when no dedicated tool does the task, and then act with vase_ui_act."),
    "act": ({
        "expectedDocumentId": note(STRING, "Required documentId from describe or vase_ui_snapshot."),
        "expectedRevision": note(INDEX, "Optional revision from describe. Refuses when somebody changed the document since."),
        "screen": SCREEN,
        "steps": {"type": "array", "minItems": 1, "maxItems": 20, "items": UI_STEP},
        "savePath": note(PATH, "Where a file that these steps save goes in the shared folder. Without it a saved file is returned as an artifact."),
        "overwrite": note(BOOLEAN, "Replace an existing file at savePath. Only when the person asked for it."),
        "includeControls": note(BOOLEAN, "Return the visible controls afterwards."),
    }, ["expectedDocumentId", "steps"], "Use the interface like the person: click, type, choose, press keys, drag and scroll. The steps run in order and stop at the first one that is not possible. Prefer a dedicated tool: it checks units and revisions. All keys are checked before the first step. The answer tells the controls used with their new values, the open dialog and new messages."),
    "picture": ({
        "screen": SCREEN, "maxWidth": {"type": "integer", "minimum": 320, "maximum": 3840, "default": 1600},
    }, [], "Picture of the whole interface with its panels, as an image artifact. For figures use vase_render."),
}


def install_app_contracts(control, operations, queries, exports):
    operation = control["properties"]["operation"]["oneOf"][1]
    for name, (mode, fields, required, text) in _operations().items():
        operations[name] = {"mode": mode, "required": required,
                            "optional": [key for key in fields if key not in required], "notes": text}
        operation["properties"]["name"]["enum"].append(name)
        then = {"properties": deepcopy(fields), "required": list(required)}
        if not required and name not in {"duplicate-frame", "show-crystallinity"}:
            then["minProperties"] = 1
        operation["allOf"].append({"if": {"required": ["name"], "properties": {"name": {"const": name}}}, "then": then})
    queries.update(deepcopy(_queries()))

