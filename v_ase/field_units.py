"""Scalar units and provenance for volumetric fields.

ASE reads geometry in Angstrom. Scalar values from Cube and XSF have a
separate convention supplied by the producing calculation.
"""

from __future__ import annotations

from dataclasses import replace
import re
from typing import TYPE_CHECKING
from uuid import uuid4

import numpy as np
from ase.units import Bohr, Hartree, Rydberg

if TYPE_CHECKING:
    from .volumetric import VolumetricData


# Factors convert one source unit to the canonical unit used in v_ase.
UNITS = {
    "1/angstrom^3": ("number-density", "1/angstrom^3", 1.0),
    "1/bohr^3": ("number-density", "1/angstrom^3", Bohr ** -3),
    "eV": ("energy", "eV", 1.0),
    "Ry": ("energy", "eV", Rydberg),
    "Ha": ("energy", "eV", Hartree),
    "dimensionless": ("dimensionless", "dimensionless", 1.0),
}
QUANTITIES = {
    "charge_density": "number-density",
    "charge_density_difference": "number-density",
    "partial_charge_density": "number-density",
    "electron_localization": "dimensionless",
    "electrostatic_potential": "energy",
}
# Explicitly selected producer and output. An extension never selects a preset.
PRODUCER_FIELDS = {
    "quantum-espresso": {
        "pp-0": ("charge_density", "1/bohr^3", "pseudized-electron-density"),
        "pp-1": ("electrostatic_potential", "Ry", None),
        "pp-2": ("electrostatic_potential", "Ry", None),
        "pp-8": ("electron_localization", "dimensionless", None),
        "pp-9": ("charge_density_difference", "1/bohr^3", "atomic-superposition-difference"),
        "pp-11": ("electrostatic_potential", "Ry", None),
        "pp-17": ("charge_density", "1/bohr^3", "all-electron-valence"),
        "pp-21": ("charge_density", "1/bohr^3", "all-electron-valence-and-core"),
    },
    "gpaw": {
        "gpaw-ae-direct": ("charge_density", "1/angstrom^3", "all-electron-valence-and-core"),
        "gpaw-ae-bader": ("charge_density", "1/bohr^3", "all-electron-valence-and-core"),
    },
    "cp2k": {
        "e-density-cube": ("charge_density", "1/bohr^3", "gpw-valence-electron-density"),
        "e-density-cube-soft": ("charge_density", "1/bohr^3", "gapw-soft-density"),
        "e-density-cube-gapw": ("charge_density", "1/bohr^3", "all-electron-valence-and-core"),
    },
}


def field_units_catalog() -> dict:
    return {
        "units": {name: {"dimension": dimension, "canonical": canonical, "to_canonical": scale}
                  for name, (dimension, canonical, scale) in UNITS.items()},
        "quantities": QUANTITIES,
        "producers": PRODUCER_FIELDS,
        "bohr_angstrom": Bohr,
    }


def identify_field_units(
    dataset: VolumetricData,
    *,
    producer: str,
    output: str = "",
    quantity: str = "",
    source_unit: str = "",
    software: str = "",
    precision: str = "float64",
) -> VolumetricData:
    """Make a calibrated copy of a raw scalar grid; never recalibrate a known grid."""
    if dataset.source_format not in {"cube", "xsf"} or dataset.units != "file_native":
        raise ValueError("Only Cube or XSF fields with unspecified scalar units can be assigned source units.")
    definition = None
    producer = producer.strip()
    if producer == "cp2k" and dataset.source_format != "cube":
        raise ValueError("The CP2K E_DENSITY_CUBE preset requires the original Cube output.")
    if producer in PRODUCER_FIELDS:
        try:
            quantity, source_unit, definition = PRODUCER_FIELDS[producer][output]
        except KeyError:
            raise ValueError("Choose the output used to produce the scalar samples.") from None
        provenance = producer
    elif producer == "manual":
        software = " ".join(software.split())
        if not software or len(software) > 80:
            raise ValueError("Specify the DFT software or exporter that wrote this field (up to 80 characters).")
        provenance = re.sub(r"[\s_]+", "-", software.casefold())
    else:
        raise ValueError("Choose a supported DFT producer or specify the scalar units manually.")
    unit = UNITS.get(source_unit)
    if unit is None or QUANTITIES.get(quantity) != unit[0]:
        raise ValueError("The source unit does not match the physical quantity.")
    _, storage_unit, factor = unit
    # The raw file may already have been rounded on import. FP64 prevents
    # another storage rounding at the calibration stage.
    values = np.multiply(dataset.values, factor, dtype=np.float64)
    component = dataset.component
    if quantity == "charge_density" and component != "total":
        # A single named XSF grid can be explicitly identified as total.
        if component.startswith("component_") or dataset.metadata.get("source_grid_count", 1) != 1:
            raise ValueError("Select a standalone total-density grid; a component is ambiguous.")
        component = "total"
    metadata = {
        **dataset.metadata,
        "scalar_units": storage_unit,
        "source_units": source_unit,
        "unit_conversion_factor": factor,
        "source_dataset_id": dataset.dataset_id,
        "source_precision": dataset.precision,
        "dft_code": provenance,
        "dft_software": software if producer == "manual" else None,
        "dft_output": output if producer != "manual" else None,
        "density_definition": definition,
    }
    return replace(
        dataset, name=f"{dataset.name} · {storage_unit}", values=values,
        quantity=quantity, units=storage_unit, component=component,
        precision=precision, metadata=metadata,
        dataset_id=str(uuid4()),
    )

def volumetric_name(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("Enter a dataset name.")
    name = " ".join(value.split())
    if not 1 <= len(name) <= 100:
        raise ValueError("Enter a dataset name of 1–100 characters.")
    return name


def prepare_import(datasets, options, filename):
    """Resolve units and labels before attaching any part of an upload."""
    if not isinstance(options, dict):
        raise ValueError("Invalid volumetric import options.")
    base = volumetric_name(options.get("name") or filename)
    prepared = []
    for dataset in datasets:
        if dataset.source_format == "vasp-potential":
            definition = options.get("potential", "unknown")
            if definition not in {"unknown", "LVHAR", "LVTOT", "other"}:
                raise ValueError("Select the potential written by VASP.")
            if definition != "unknown":
                dataset.metadata["potential_definition"] = definition
        elif dataset.source_format in {"cube", "xsf"} and options.get("producer", "raw") != "raw":
            calibration = {key: str(options.get(key, "")) for key in
                           ("producer", "output", "quantity", "source_unit", "software")}
            dataset = identify_field_units(dataset, precision=dataset.precision, **calibration)
            dataset.metadata.pop("source_dataset_id", None)
        dataset.metadata["source_file"] = filename
        suffix = ""
        if len(datasets) > 1:
            frame = dataset.metadata.get("trajectory_frame")
            if frame is not None:
                suffix += f" · {frame + 1}"
            suffix += " · " + dataset.component.replace("_", " ")
        dataset.name = base[:100 - len(suffix)] + suffix
        prepared.append(dataset)
    return prepared
