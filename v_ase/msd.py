"""Tracer MSD and Einstein diffusivity for uniformly sampled trajectories.

He et al., npj Comput. Mater. 4, 18 (2018), doi:10.1038/s41524-018-0074-y.
Coordinates in Å. Python atom indices are zero based. The GUI fit bounds are
inclusive one-based movie frame numbers, so frame 1 corresponds to lag 0.
"""

from __future__ import annotations

from numbers import Integral, Real

import numpy as np
from scipy.fft import irfft, next_fast_len, rfft

from .io import atom_labels
from .neighbors import _mic_geometry, find_mic
from .trajectory_tools import displacement_correspondence, displacement_length_unit

AXES = ("x", "y", "z", "xy", "xz", "yz", "xyz")


def _index(value, size, name):
    if (
        isinstance(value, bool)
        or not isinstance(value, Integral)
        or not 0 <= value < size
    ):
        raise ValueError(f"{name} must be an integer from 0 to {size - 1}.")
    return int(value)


def _positive(value, name):
    if (
        isinstance(value, bool)
        or not isinstance(value, Real)
        or not np.isfinite(value)
        or value <= 0
    ):
        raise ValueError(f"{name} must be finite and positive.")
    return float(value)


def _time_grid(times, supplied):
    # A LAMMPS timestep counter is not a duration. Do not infer units for
    # unqualified time/Time, either. Use such fields only for spacing checks.
    inferred = None
    for key, scale in (
        ("time_fs", 1.0),
        ("time_ps", 1000.0),
        ("time_ns", 1e6),
        ("time", None),
        ("Time", None),
        ("step", None),
        ("timestep", None),
    ):
        values = [t.get(key) for t in times]
        if not any(key in t for t in times):
            continue
        if any(isinstance(v, bool) or not isinstance(v, Real) for v in values):
            raise ValueError(f"Incomplete or nonnumeric {key} timestamps.")
        # Preserve the exact counter origin, even beyond binary64's integer
        # range. Subtract Python integers to avoid unsigned wraparound.
        integral = all(isinstance(v, Integral) for v in values)
        if integral:
            differences = [int(b) - int(a) for a, b in zip(values, values[1:])]
            if key in {"step", "timestep"} and any(d != differences[0] for d in differences):
                raise ValueError(f"{key} must increase uniformly. Split restarts or resample first.")
            try:
                delta = np.asarray(differences, dtype=float)
            except OverflowError as exc:
                raise ValueError(f"{key} interval is out of range.") from exc
        else:
            if any(isinstance(v, Integral) and abs(int(v)) >= 2**53 for v in values):
                raise ValueError(f"Mixed {key} timestamps would lose integer precision.")
            delta = np.diff(np.asarray(values, dtype=float))
        if (
            not np.all(np.isfinite(delta))
            or delta.min() <= 0
            or not np.allclose(delta, delta.mean(), rtol=1e-6, atol=0)
        ):
            raise ValueError(
                f"{key} must increase uniformly. Split restarts or resample first."
            )
        if scale is not None:
            measured = _positive(
                float(delta.mean() * scale), "Saved frame interval (fs)"
            )
            if inferred is not None and not np.isclose(
                inferred, measured, rtol=1e-6, atol=0
            ):
                raise ValueError(
                    "Time fields disagree about the interval between frames."
                )
            inferred = measured
    if supplied is None:
        return inferred
    interval = _positive(supplied, "Saved frame interval (fs)")
    if inferred is not None and not np.isclose(interval, inferred, rtol=1e-6, atol=0):
        raise ValueError(f"Stored timestamps imply {inferred:g} fs per saved frame.")
    return interval


def _msd_components(path, origins):
    """Return three <Δr²> columns. Bounded FFT blocks, zero padding and T-k normalization."""
    n, m, _ = path.shape
    if origins == "first":
        return np.einsum("tij,tij->tj", path, path) / m
    if n < 96:
        return np.array(
            [np.zeros(3)]
            + [np.mean((path[k:] - path[:-k]) ** 2, axis=(0, 1)) for k in range(1, n)]
        )
    # Sum over atoms before subtracting correlations. Center each path to
    # reduce cancellation. Recompute delicate components by direct differences.
    size = next_fast_len(2 * n - 1, real=True)
    terms = np.zeros((n, 3))
    corr = np.zeros_like(terms)
    chunk = max(1, 250_000 // n)
    for start in range(0, m, chunk):
        x = path[:, start : start + chunk]
        x = x - x.mean(axis=0)
        sums = np.einsum("tij,tij->tj", x, x)
        terms += np.cumsum(sums, axis=0)[::-1] + np.cumsum(sums[::-1], axis=0)[::-1]
        f = rfft(x, n=size, axis=0)
        power = np.einsum("tij,tij->tj", f.real, f.real) + np.einsum(
            "tij,tij->tj", f.imag, f.imag
        )
        corr += irfft(power, n=size, axis=0)[:n]
    msd = (terms - 2 * corr) / ((n - np.arange(n))[:, None] * m)
    msd[0] = 0
    # Exact zeros in constant directions, including immobile tracers.
    for j in range(3):
        if terms[0, j] == 0:
            msd[:, j] = 0
            continue
        small = np.flatnonzero(
            msd[:, j] * m * np.arange(n, 0, -1) <= 1e-10 * terms[0, j]
        )
        # Avoid quadratic work on exact periodic repeats (zero every pth lag).
        period = None
        for k in small[1:]:
            if period is not None and k % period == 0:
                msd[k, j] = 0
                continue
            diff = path[k:, :, j] - path[:-k, :, j]
            msd[k, j] = np.mean(diff**2)
            if period is None and not np.any(diff):
                period = k
    return msd


def compute_msd(
    frames,
    *,
    indices=None,
    label=None,
    element=None,
    selection_frame=0,
    mic=True,
    origins="all",
    frame_interval_fs=None,
    get_labels=None,
):
    """Follow a fixed cohort, resolving identifiers relative to selection_frame.

    frames is a random-access sequence of ASE Atoms. get_labels, if supplied,
    returns the effective labels for the selection frame. Laboratory-frame displacements include drift.
    Explicit LAMMPS paths take precedence over nearest-image inference.
    """
    n = len(frames)
    if n < 2:
        raise ValueError("MSD needs at least two saved frames.")
    ref_index = _index(selection_frame, n, "Selection frame")
    ref = frames[ref_index]
    if not isinstance(mic, (bool, np.bool_)):
        raise ValueError("MIC must be true or false.")
    if origins not in ("all", "first"):
        raise ValueError("Unknown time origin mode.")
    if displacement_length_unit(ref, ref) != "A":
        raise ValueError(
            "MSD requires coordinates in Å. Convert the source units first."
        )
    if not len(ref):
        raise ValueError("No atoms to follow.")
    chosen = np.ones(len(ref), dtype=bool)
    if indices is not None:
        ids = [_index(i, len(ref), "Atom index") for i in indices]
        if len(set(ids)) != len(ids):
            raise ValueError("An atom index occurs more than once.")
        chosen[:] = False
        chosen[ids] = True
    if label is not None:
        labels = atom_labels(ref) if get_labels is None else get_labels(ref, ref_index)
        if len(labels) != len(ref):
            raise ValueError("The label list no longer matches the selection frame.")
        chosen &= np.asarray(labels) == label
    if element is not None:
        chosen &= np.asarray(ref.get_chemical_symbols()) == element
    if not chosen.any():
        raise ValueError("No particles match the requested selection.")
    keep = np.flatnonzero(chosen)
    pbc = np.asarray(ref.pbc, dtype=bool)
    periodic = pbc.any()
    def path_kind(frame):
        if not frame.info.get("lammps_dump"):
            return "positions"
        if frame.info.get("lammps_unwrapped"):
            return "unwrapped"
        flags = [k in frame.arrays for k in ("ix", "iy", "iz")]
        if any(flags):
            if not all(flags):
                raise ValueError("Incomplete LAMMPS image flags. Supply ix, iy and iz.")
            return "images"
        return "positions"

    kind = path_kind(ref)
    use_mic = bool(mic and periodic and kind == "positions")
    if n * len(keep) > 12_000_000 or n > 250_000:
        raise ValueError(
            "This trajectory exceeds the interactive MSD limit. Select fewer atoms or frames."
        )
    if use_mic:
        if not np.isfinite(ref.cell.array).all():
            raise ValueError("The periodic cell contains invalid values.")
        _, _, shifts = _mic_geometry(tuple(ref.cell.array.ravel()), tuple(pbc))
        shifts = shifts[np.any(shifts != 0, axis=1)]
        boundary = 2 * shifts / np.sum(shifts**2, axis=1)[:, None]
    notes = []
    times = []
    path = np.zeros((n, len(keep), 3))
    previous = None
    mapping = None
    near = False
    variable = False
    for t in range(n):
        frame = ref if t == ref_index else frames[t]
        if path_kind(frame) != kind:
            raise ValueError("Trajectory mixes wrapped and unwrapped coordinate conventions.")
        if frame.info.get("v_ase_geometric_match"):
            raise ValueError("Geometric matching can exchange particle identities. Use the original MD trajectory.")
        if frame.info.get("v_ase_interpolated"):
            raise ValueError(
                "Interpolated structures are not MD samples. Use the saved MD frames."
            )
        displacement_length_unit(frame, ref)
        if not np.array_equal(frame.pbc, pbc):
            raise ValueError(f"Periodic axes changed at frame {t + 1}.")
        if not np.allclose(
            frame.cell.array[pbc], ref.cell.array[pbc], atol=1e-8, rtol=0
        ):
            if use_mic:
                raise ValueError(
                    "A changing periodic cell requires an NPT unwrapping convention. "
                    "Supply pre-unwrapped Cartesian positions and disable MIC."
                )
            variable = True
        cur, base, method = displacement_correspondence(frame, ref)
        if (
            len(cur) != len(ref)
            or len(cur) != len(frame)
            or (mapping and mapping != method)
        ):
            raise ValueError(
                f"Particle identities changed at frame {t + 1}. Check IDs and atom order."
            )
        mapping = method
        # Invert the existing displacement map. Every row now follows one physical particle.
        order = np.empty(len(ref), dtype=np.intp)
        order[base] = cur
        pos = np.asarray(frame.positions[order[keep]], dtype=float)
        if kind == "images":
            flags = [frame.arrays["i" + k] for k in "xyz"]
            if any(f.shape != (len(frame),) or f.dtype.kind not in "iuf"
                   or np.any(f > 2**53 - 1) or np.any(f < -(2**53 - 1)) for f in flags):
                raise ValueError("Invalid or out-of-range LAMMPS image flags.")
            images = np.column_stack(flags)[order[keep]].astype(float, copy=False)
            if not np.isfinite(images).all() or np.any(images != np.rint(images)) or np.any(images[:, ~pbc]):
                raise ValueError("Invalid LAMMPS image flags for periodic axes.")
            # Subtract a constant image offset per particle before adding
            # Cartesian positions. Retain its affine drift for changing cells.
            if t == 0:
                base_images = images
                base_cell = frame.cell.array.copy()
            pos += (images - base_images) @ frame.cell.array
            if not np.array_equal(frame.cell.array, base_cell):
                pos += base_images @ (frame.cell.array - base_cell)
        if not np.all(np.isfinite(pos)):
            raise ValueError(f"Nonfinite coordinates at frame {t + 1}.")
        times.append(
            {
                k: frame.info[k]
                for k in (
                    "time_fs",
                    "time_ps",
                    "time_ns",
                    "time",
                    "Time",
                    "timestep",
                    "step",
                )
                if k in frame.info
            }
        )
        if previous is not None:
            delta = pos - previous
            if use_mic:
                delta = find_mic(delta, ref.cell, pbc)[0]
                # A tie on a Wigner-Seitz face has no unique unwrapping.
                for start in range(0, len(delta), 8192):
                    ratio = np.max(delta[start : start + 8192] @ boundary.T)
                    if ratio >= 1 - 1e-10:
                        raise ValueError(
                            f"Ambiguous nearest image at frame {t + 1}. "
                            "Use more frequent snapshots or unwrapped coordinates."
                        )
                    near |= bool(ratio >= 0.9)
            path[t] = path[t - 1] + delta
        previous = pos
    interval = _time_grid(times, frame_interval_fs)
    if frame_interval_fs is not None:
        for key in ("timestep", "step"):
            steps = [t.get(key) for t in times]
            if all(isinstance(t, Real) and not isinstance(t, bool) for t in steps):
                stride = (int(steps[1]) - int(steps[0]) if all(isinstance(t, Integral) for t in steps)
                          else steps[1] - steps[0])
                if stride > 1:
                    notes.append(
                        f"Saved every {stride:g} steps. Check that {interval:g} fs is "
                        "the MD time step multiplied by this stride."
                    )
                    break
    if interval is not None and (
        interval / 1000 == 0 or not np.isfinite(interval * ((n - 1) / 1000))
    ):
        raise ValueError("Saved interval is out of range.")
    if mapping == "index":
        notes.append(
            "No particle IDs. Atom order must stay fixed, including atoms of the same element."
        )
    if near:
        notes.append(
            "Some steps approach the minimum-image boundary. Check the sampling interval."
        )
    if kind != "positions":
        notes.append("Using LAMMPS unwrapped coordinates." if kind == "unwrapped" else
                     "Reconstructed LAMMPS positions from image flags and cell vectors.")
    elif periodic and not use_mic:
        notes.append("MIC off. Periodic crossings must already be unwrapped.")
    if variable:
        notes.append("Cell changes contribute to laboratory-frame Cartesian motion.")
    if origins == "first":
        notes.append("Each point uses just the first frame as its origin.")
    if interval is None:
        notes.append("Enter the time between saved frames to get D in physical units.")
    components = _msd_components(path, origins)
    if not np.isfinite(components).all():
        raise ValueError("Nonfinite MSD. Check the trajectory scale.")
    return dict(
        components=components,
        frame_count=n,
        atom_count=len(keep),
        mapping=mapping,
        indices=keep.tolist(),
        selection_frame=ref_index,
        label=label,
        element=element,
        mic=bool(mic),
        mic_applied=use_mic,
        coordinate_source=kind,
        near_boundary=near,
        origins=origins,
        frame_interval_fs=interval,
        warnings=notes,
    )


def fit_msd(series, *, axes="xyz", fit_start=None, fit_end=None):
    """Project a cached series and fit MSD = intercept + 2 d D τ by OLS.

    No automatic ballistic cutoff, no positive clipping and no OLS error bars
    on correlated lag samples. A negative slope is reported diagnostically.
    """
    if axes not in AXES:
        raise ValueError("Choose x, y, z, xy, xz, yz or xyz.")
    n = series["frame_count"]
    components = series["components"]
    msd = components[:, ["xyz".index(a) for a in axes]].sum(axis=1)
    notes = list(series["warnings"])
    result = {k: v for k, v in series.items() if k != "components"}
    interval = series["frame_interval_fs"]
    result.update(
        msd=msd.tolist(),
        rmsd=np.sqrt(msd).tolist(),
        axes=axes,
        warnings=notes,
        n_origins=(
            np.arange(n, 0, -1) if series["origins"] == "all" else np.ones(n, int)
        ).tolist(),
        fit=None,
        flags=["near_mic_boundary"] if series.get("near_boundary") else [],
    )
    if fit_start is None and fit_end is None:
        return result
    start = _index(fit_start, n + 1, "Start frame")
    end = _index(fit_end, n + 1, "End frame")
    if start < 1 or end - start < 2:
        raise ValueError("Fit at least three points, starting at frame 1 or later.")
    lag = np.arange(start - 1, end, dtype=float)
    y = msd[start - 1 : end]
    # Fit in centered frame units. Changing the time unit must not affect R².
    dx = lag - lag.mean()
    slope_frame = float(dx @ (y - y.mean()) / (dx @ dx))
    slope = slope_frame if interval is None else slope_frame / (interval / 1000)
    intercept = float(y.mean() - slope_frame * lag.mean())
    if not np.isfinite([slope, intercept]).all():
        raise ValueError("Fit outside representable range. Check units.")
    rss = np.sum((y - (slope_frame * dx + y.mean())) ** 2)
    tss = np.sum((y - y.mean()) ** 2)
    r2 = float(1 - rss / tss) if tss > 0 else None
    d = slope / (2 * len(axes)) if slope > 0 and interval is not None else None
    nonzero = (lag > 0) & (y > 0)
    alpha = None
    if nonzero.sum() >= 3:
        u, v = np.log(lag[nonzero]), np.log(y[nonzero])
        u -= u.mean()
        alpha = float(u @ (v - v.mean()) / (u @ u))
    if slope <= 0:
        notes.append(
            "The slope is not positive. No physical diffusivity can be inferred."
        )
    if start == 1:
        result["flags"].append("zero_lag")
        notes.append("Lag zero included. Check for ballistic or vibrational motion.")
    if end - 1 >= 0.7 * (n - 1) and series["origins"] == "all":
        result["flags"].append("long_lags")
        notes.append(
            "Long lags have fewer time origins. Check the stability of the fit."
        )
    if alpha is not None and abs(alpha - 1) > 0.25:
        result["flags"].append("nonlinear_log_slope")
        notes.append(
            "The log–log slope departs from 1. Inspect the local slope before interpreting D."
        )
    if d is not None:
        notes.append("D is a finite-window estimate. Fit precision is not uncertainty. "
                     "Check independent time blocks, trajectories and system sizes.")
        # A return well below the fitted segment is evidence against sustained
        # growth. This diagnostic does not prove diffusion when it is absent.
        tail = np.asarray(result["msd"][end:], float)
        if len(tail) and np.max(y) > 0 and np.min(tail) < 0.5 * np.max(y):
            result["flags"].append("msd_reversal")
            notes.append("MSD later falls below half the fitted peak. Check for bounded or oscillatory motion.")
    result["fit"] = dict(
        start=start,
        end=end,
        points=len(y),
        slope=slope,
        intercept=intercept,
        r_squared=r2,
        log_slope=alpha,
        dimensions=len(axes),
        slope_unit="Å²/ps" if interval is not None else "Å²/frame",
        d_A2_ps=d,
        d_cm2_s=None if d is None else d * 1e-4,
        d_m2_s=None if d is None else d * 1e-8,
    )
    return result
