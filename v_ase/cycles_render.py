"""Standalone Cycles rendering for the local desktop workspace."""

import asyncio
import json
from functools import lru_cache
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from xml.etree import ElementTree as ET

import numpy as np

from .render_batch import cpu_budget, cycles_display_rgba, render_environment

MAX_REQUEST_BYTES = 32 * 1024 * 1024
MAX_PIXELS = 16_777_216
MAX_TRIANGLES = 850_000
GPU_DEVICES = ("METAL", "OPTIX", "CUDA", "HIP", "ONEAPI")
AUTO_ACTIVATION_SECONDS = 1.0
AUTO_CPU_PROBE_SECONDS = 0.4
AUTO_MAX_PROBE_PIXELS = 48_000
AUTO_SPEED_MARGIN = 0.15
_renderer_lock = asyncio.Lock()
_auto_choices = {}


class CyclesUnavailable(RuntimeError):
    pass


def cycles_executable():
    from .cycles_addon import installed_executable, selected_executable

    configured = os.environ.get("V_ASE_CYCLES_EXECUTABLE")
    directory = os.environ.get("V_ASE_CYCLES_ADDON_DIR")
    installed = installed_executable(directory) if directory else None
    selected = selected_executable(directory) if directory else None
    packaged = None
    if sys.platform == "darwin":
        for library in (Path.home() / "Library", Path("/Library")):
            candidate = library / "Application Support/v_ase/renderers/cycles/cycles"
            if candidate.is_file() and not candidate.is_symlink():
                packaged = candidate
                break
    included = os.environ.get("V_ASE_BUNDLED_CYCLES")
    if not (directory and (Path(directory) / "bundled-enabled").is_file()):
        included = None
    component = Path("/Library/Application Support/org.v-ase.desktop/Cycles/cycles")
    if sys.platform == "darwin" and component.is_file() and not component.is_symlink():
        packaged = component
    program = configured or installed or selected or included or packaged or shutil.which("cycles")
    if not program or not Path(program).is_file():
        raise CyclesUnavailable("The standalone Cycles engine is unavailable in this installation.")
    return str(Path(program).resolve())


def _device_list(program, timeout):
    try:
        result = subprocess.run(
            [program, "--list-devices"], capture_output=True, text=True, timeout=timeout,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return ()
    devices = {}
    for line in result.stdout.splitlines():
        match = re.match(r"^\s*([A-Z0-9]+)\s+(.+)$", line)
        if match and match[1] in GPU_DEVICES and "driver outdated" not in line.lower():
            devices.setdefault(match[1], []).append(match[2].strip()[:192])
    return devices


def _read_gpu_devices(program, timeout):
    detected = _device_list(program, timeout)
    return tuple(device for device in GPU_DEVICES if device in detected)


@lru_cache(maxsize=4)
def gpu_models(program):
    return dict(_device_list(program, 12))


@lru_cache(maxsize=4)
def gpu_devices(program):
    return _read_gpu_devices(program, 12)


def _number(value, low, high, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"Invalid {name}.")
    if not low <= value <= high:
        raise ValueError(f"{name.capitalize()} is outside the supported range.")
    return value


def _integer(value, low, high, name):
    if type(value) is not int:
        raise ValueError(f"Invalid {name}.")
    return _number(value, low, high, name)


def _floats(values, length, name):
    if not isinstance(values, list) or len(values) != length:
        raise ValueError(f"Invalid {name}.")
    numbers = np.asarray(values, dtype=np.float64)
    if numbers.shape != (length,) or not np.isfinite(numbers).all() or np.max(np.abs(numbers), initial=0) > 1e7:
        raise ValueError(f"Invalid {name}.")
    return numbers


def _values(array):
    return " ".join(format(value, ".8g") for value in array)


def _camera(root, payload, width, height):
    projection = payload.get("projection")
    if projection not in ("orthographic", "perspective"):
        raise ValueError("Unknown path tracing projection.")
    matrix = _floats(payload.get("matrix"), 16, "camera matrix").reshape((4, 4), order="F")
    projection_matrix = _floats(payload.get("perspective"), 16, "projection matrix")
    xscale, yscale = projection_matrix[0], projection_matrix[5]
    if min(xscale, yscale) <= 0 or not np.allclose(matrix[3], (0, 0, 0, 1)):
        raise ValueError("Invalid camera projection.")
    near = _number(payload.get("near"), -1e6, 1e6, "camera near")
    far = _number(payload.get("far"), 0.01, 1e7, "camera far")
    if far <= near:
        raise ValueError("Invalid camera clipping planes.")
    # Three.js looks along -Z. The standalone Cycles camera looks along +Z.
    matrix[:3, 2] *= -1
    aspect = width / height
    viewplane_x, viewplane_y = max(1, aspect), max(1, 1 / aspect)
    focal = 2 * math.atan(1 / max(xscale, yscale))
    if projection == "orthographic":
        matrix[:3, 3] += (
            -projection_matrix[12] / xscale * matrix[:3, 0]
            - projection_matrix[13] / yscale * matrix[:3, 1]
            + near * matrix[:3, 2]
        )
        matrix[:3, 0] /= xscale * viewplane_x
        matrix[:3, 1] /= yscale * viewplane_y
    else:
        right, up = matrix[:3, 0].copy(), matrix[:3, 1].copy()
        matrix[:3, 2] += projection_matrix[8] / xscale * right + projection_matrix[9] / yscale * up
        matrix[:3, 0] *= max(xscale, yscale) / (xscale * viewplane_x)
        matrix[:3, 1] *= max(xscale, yscale) / (yscale * viewplane_y)
    transform = ET.SubElement(root, "transform", matrix=_values(matrix.ravel(order="F")))
    ET.SubElement(
        transform, "camera", width=str(width), height=str(height),
        camera_type="orthograph" if projection == "orthographic" else projection,
        fov=str(focal), nearclip=str(0.001 if projection == "orthographic" else max(0.001, near)),
        farclip=str(far - near if projection == "orthographic" else far),
    )


def _materials(root, values):
    if not isinstance(values, list) or not 1 <= len(values) <= 4096:
        raise ValueError("Invalid Cycles materials.")
    for i, material in enumerate(values):
        color = np.clip(_floats(material["color"], 3, "material color"), 0, 1)
        attrs = {
            name: str(_number(material.get(name, default), 0, 1, name))
            for name, default in (
                ("roughness", 0.5), ("metallic", 0), ("alpha", 1),
                ("transmission_weight", 0), ("coat_weight", 0), ("coat_roughness", 0.1),
            )
        }
        shader = ET.SubElement(root, "shader", name=f"material_{i}")
        ET.SubElement(shader, "principled_bsdf", name="surface", base_color=_values(color), **attrs)
        ET.SubElement(shader, "connect", {"from": "surface bsdf", "to": "output surface"})


def _mesh_nodes(root, geometries, objects, material_count, store_mesh=None):
    references = {}
    if not isinstance(geometries, list) or not isinstance(objects, list) or not objects or (store_mesh is None and len(objects) > 16000):
        raise ValueError("Invalid Cycles geometry.")
    if len(geometries) > 4096:
        raise ValueError("There are too many geometries for Cycles.")
    packed = []
    for geometry in geometries:
        raw = geometry["positions"]
        if not isinstance(raw, list) or not len(raw) or len(raw) % 3 or len(raw) > MAX_TRIANGLES * 9:
            raise ValueError("Invalid vertex count.")
        positions = _values(_floats(raw, len(raw), "mesh vertices"))
        indices = np.asarray(geometry["indices"])
        if (indices.ndim != 1 or indices.dtype.kind not in "iu" or len(indices) % 3
                or len(indices) > MAX_TRIANGLES * 3 or np.min(indices, initial=0) < 0
                or np.max(indices, initial=0) >= len(raw) // 3):
            raise ValueError("Invalid mesh triangles.")
        normals = geometry.get("normals")
        normals = _values(_floats(normals, len(raw), "mesh normals")) if normals is not None else None
        packed.append((positions, indices, normals))

    triangles = 0
    for item in objects:
        geometry = _integer(item["geometry"], 0, len(packed) - 1, "mesh index")
        material = _integer(item["material"], 0, material_count - 1, "material index")
        points, indices, normals = packed[geometry]
        start = _integer(item["start"], 0, len(indices), "mesh start")
        count = _integer(item["count"], 0, len(indices) - start, "mesh count")
        if start % 3 or count % 3:
            raise ValueError("Mesh selection must follow triangle boundaries.")
        triangles += count // 3
        if store_mesh is None and triangles > MAX_TRIANGLES:
            raise ValueError("Lower the mesh resolution or the number of repeated cells for Cycles.")
        transform = _floats(item["matrix"], 16, "mesh transformation")
        group = ET.SubElement(root, "transform", matrix=_values(transform))
        geometry_state = ET.SubElement(
            group, "state", shader=f"material_{material}",
            interpolation="flat" if item.get("flat") else "smooth",
        )
        key = geometry, start, count, bool(item.get("flat"))
        if store_mesh and key in references:
            ET.SubElement(geometry_state, "include", src=references[key])
            continue
        parent = ET.Element("cycles") if store_mesh else geometry_state
        mesh = ET.SubElement(parent, "mesh", P=points, verts=" ".join(map(str, indices[start:start + count])),
                             nverts="3 " * (count // 3))
        if normals is not None and not item.get("flat"):
            mesh.set("N", normals)
        if store_mesh:
            references[key] = store_mesh(ET.tostring(parent, encoding="utf-8"))
            ET.SubElement(geometry_state, "include", src=references[key])
    if not triangles:
        raise ValueError("Cycles needs visible 3D surfaces.")


def scene_xml(payload, *, store_mesh=None):
    width = _integer(payload["width"], 1, 8192, "image width")
    height = _integer(payload["height"], 1, 8192, "image height")
    if width * height > MAX_PIXELS:
        raise ValueError("Cycles supports up to 16,777,216 output pixels.")
    root = ET.Element("cycles")
    _camera(root, payload["camera"], width, height)
    _materials(root, payload["materials"])
    _mesh_nodes(root, payload["geometries"], payload["objects"], len(payload["materials"]), store_mesh)
    world = ET.SubElement(root, "background", transparent="true")
    ET.SubElement(world, "background", name="fill", color="0.70 0.70 0.70", strength="0.48")
    ET.SubElement(world, "connect", {"from": "fill background", "to": "output surface"})
    light = payload["light"]
    matrix = _floats(light["matrix"], 16, "light transformation")
    color = np.clip(_floats(light["color"], 3, "light color"), 0, 1)
    intensity = _number(light["intensity"], 0, 1000, "light strength")
    if intensity:
        shader = ET.SubElement(root, "shader", name="vase_sun")
        ET.SubElement(shader, "emission", name="key", color="1 1 1", strength="1")
        ET.SubElement(shader, "connect", {"from": "key emission", "to": "output surface"})
        transform = ET.SubElement(root, "transform", matrix=_values(matrix))
        state = ET.SubElement(transform, "state", shader="vase_sun")
        ET.SubElement(state, "light", light_type="sun", strength=_values(color * intensity), angle="0.18")
    ET.SubElement(root, "integrator", max_bounce="8", use_adaptive_sampling="false")
    return ET.tostring(root, encoding="utf-8")


def cpu_threads():
    return cpu_budget()


def _cycles_progress(data, samples):
    # The standalone CLI overwrites one terminal line with carriage returns.
    # On tiled renders Sample n/m can restart, so use overall Progress for the bar.
    latest = None
    for match in re.finditer(rb"(?:^|[\r\n])Progress\s+(\d+(?:\.\d+)?)\s+([^\r\n]*)", data):
        ratio = float(match[1]) / 100
        if not 0 <= ratio <= 1:
            continue
        detail = match[2].strip()
        pair = re.search(rb"\bSample\s+(\d{1,4})/(\d{1,4})\b", detail)
        event = {"phase": "trace-samples", "ratio": ratio}
        if pair and int(pair[2]) == samples and abs(int(pair[1]) / samples - ratio) < .0001:
            event.update(samples=int(pair[1]), total=samples)
        elif b"Loading render kernels" in detail:
            event["phase"] = "trace-kernels"
        elif ratio == 0:
            event["phase"] = "trace-scene"
        latest = event
    return latest


def _display_png(data):
    from io import BytesIO
    from PIL import Image

    with Image.open(BytesIO(data)) as raw, cycles_display_rgba(raw) as rgba:
        result = BytesIO()
        rgba.save(result, format="PNG", compress_level=2)
        return result.getvalue()


async def _run_cycles(program, device, xml, width, height, samples, timeout, disconnected=None,
                      progress=None):
    threads = cpu_threads()
    if progress:
        progress(phase="trace-start", device=device, threads=threads if device == "CPU" else None)
    previous = None
    log_size = 0
    loop = asyncio.get_running_loop()
    started = loop.time()
    environment = render_environment(threads)
    if device == "METAL":
        environment.setdefault("CYCLES_METAL_SPECIALIZATION_LEVEL", "0")
        environment.setdefault("CYCLES_METALRT", "0")
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    with tempfile.TemporaryDirectory(prefix="vase-cycles-") as temporary:
        scene = Path(temporary) / "scene.xml"
        output = Path(temporary) / "image.png"
        await asyncio.to_thread(scene.write_bytes, xml)
        with (Path(temporary) / "cycles.log").open("wb") as log:
            launch = asyncio.create_task(asyncio.create_subprocess_exec(
                program, "--background", *([] if progress else ["--quiet"]), "--device", device, "--samples", str(samples),
                "--width", str(width), "--height", str(height),
                "--threads", str(threads), "--output", str(output), str(scene),
                cwd=temporary, stdout=log, stderr=log, env=environment, creationflags=flags,
            ))
            process = None
            try:
                process = await asyncio.shield(launch)
                wait = asyncio.create_task(process.wait())
                while not wait.done():
                    if disconnected is not None and await disconnected():
                        raise InterruptedError("Cycles render cancelled.")
                    remaining = timeout - (loop.time() - started)
                    if remaining <= 0:
                        raise TimeoutError
                    await asyncio.wait((wait,), timeout=min(0.15, remaining))
                    if progress:
                        # Read a bounded tail. Never forward raw engine logs or paths.
                        with open(log.name, "rb") as reader:
                            size = reader.seek(0, os.SEEK_END)
                            if size == log_size:
                                continue
                            log_size = size
                            reader.seek(max(0, size - 8192))
                            event = _cycles_progress(reader.read(8192), samples)
                        if event and event != previous:
                            progress(**event, device=device, threads=threads if device == "CPU" else None)
                            previous = event
                if process.returncode == 0 and output.is_file():
                    image = await asyncio.to_thread(output.read_bytes)
                    if (len(image) >= 24 and image.startswith(b"\x89PNG\r\n\x1a\n")
                            and struct.unpack_from(">II", image, 16) == (width, height)):
                        return image, loop.time() - started
                return None, loop.time() - started
            finally:
                if process is None and not launch.cancelled():
                    process, = await asyncio.gather(launch, return_exceptions=True)
                if isinstance(process, asyncio.subprocess.Process) and process.returncode is None:
                    try:
                        process.kill()
                    except ProcessLookupError:
                        pass
                    await process.wait()


def _activation_key(program, activation):
    if activation is None:
        return None
    if not isinstance(activation, str) or not re.fullmatch(r"[0-9a-f-]{36}", activation):
        raise ValueError("Invalid renderer activation.")
    return program, Path(program).stat().st_mtime_ns, activation


def _remember_choice(key, device):
    if len(_auto_choices) >= 32 and key not in _auto_choices:
        _auto_choices.pop(next(iter(_auto_choices)))
    _auto_choices[key] = device


async def _measure_auto(program, xml, width, height, samples, disconnected):
    loop = asyncio.get_running_loop()
    deadline = loop.time() + AUTO_ACTIVATION_SECONDS
    gpus = await asyncio.to_thread(_read_gpu_devices, program, 0.3)
    if await disconnected():
        raise InterruptedError("Cycles render cancelled.")
    if not gpus:
        return "CPU"

    scale = min(1.0, math.sqrt(AUTO_MAX_PROBE_PIXELS / (width * height)))
    probe = (xml, max(1, round(width * scale)), max(1, round(height * scale)), min(samples, 8))
    cpu_budget = min(AUTO_CPU_PROBE_SECONDS, deadline - loop.time())
    if cpu_budget <= 0:
        return "CPU"
    try:
        image, cpu_seconds = await _run_cycles(program, "CPU", *probe, cpu_budget, disconnected)
        if not image:
            return "CPU"
    except InterruptedError:
        raise
    except TimeoutError:
        cpu_seconds = cpu_budget
    except OSError:
        return "CPU"

    faster_than = cpu_seconds * (1 - AUTO_SPEED_MARGIN)
    gpu_budget = min(faster_than, deadline - loop.time())
    if gpu_budget <= 0:
        return "CPU"
    try:
        image, gpu_seconds = await _run_cycles(program, gpus[0], *probe, gpu_budget, disconnected)
    except InterruptedError:
        raise
    except OSError:
        return "CPU"
    return gpus[0] if image and gpu_seconds < faster_than else "CPU"


async def render_scene(payload, disconnected, progress=None):
    program = cycles_executable()
    selection = payload.get("device", "auto")
    if selection not in ("auto", "cpu", "gpu"):
        raise ValueError("Choose Auto, CPU, or GPU for Cycles.")
    samples = _integer(payload["samples"], 1, 256, "samples per pixel")
    width, height = payload["width"], payload["height"]
    if progress:
        progress(phase="trace-scene")
    if selection == "gpu":
        devices = (await asyncio.to_thread(gpu_devices, program))[:1]
        if not devices:
            raise CyclesUnavailable("No compatible GPU is available to this Cycles build. Choose CPU or Auto.")
    else:
        devices = ("CPU",)

    if progress and _renderer_lock.locked():
        progress(phase="trace-queued")
    async with _renderer_lock:
        if await disconnected():
            raise InterruptedError("Cycles render cancelled.")
        xml = await asyncio.to_thread(scene_xml, payload)
        if await disconnected():
            raise InterruptedError("Cycles render cancelled.")
        key = _activation_key(program, payload.get("rendererActivation")) if selection == "auto" else None
        if key is not None:
            preferred = _auto_choices.get(key)
            if preferred is None:
                if progress:
                    progress(phase="trace-benchmark")
                preferred = await _measure_auto(program, xml, width, height, samples, disconnected)
                _remember_choice(key, preferred)
            if preferred != "CPU":
                devices = (preferred, "CPU")
        for device in devices:
            timeout = 3600 if progress else (1200 if selection == "gpu" and device == "METAL" else 300)
            try:
                image, _ = await _run_cycles(program, device, xml, width, height, samples, timeout,
                                             disconnected, progress)
            except InterruptedError:
                raise
            except TimeoutError as exc:
                if device == "CPU" or selection == "gpu":
                    raise CyclesUnavailable("Cycles reached its render time limit. Reduce samples or image size.") from exc
                image = None
            except OSError as exc:
                raise CyclesUnavailable("The Cycles executable or one of its libraries could not be loaded.") from exc
            if image:
                return await asyncio.to_thread(_display_png, image), device
            if key is not None and device != "CPU":
                _remember_choice(key, "CPU")
        raise CyclesUnavailable("Cycles could not render this scene on the selected device.")


async def stream_render(payload):
    """Stream small JSON records, then one length-delimited binary PNG."""
    changed = asyncio.Event()
    pending = []

    def notify(**event):
        pending.append(event)
        changed.set()

    async def connected():
        # StreamingResponse owns the ASGI disconnect listener. Its cancellation
        # propagates to the child in finally, including while waiting for the lock.
        return False

    def record(**event):
        return json.dumps(event, separators=(",", ":")).encode() + b"\n"

    job = asyncio.create_task(render_scene(payload, connected, notify))
    job.add_done_callback(lambda _: changed.set())
    try:
        while not job.done():
            try:
                await asyncio.wait_for(changed.wait(), 1.0)
            except asyncio.TimeoutError:
                yield record(phase="heartbeat")
            changed.clear()
            while pending:
                yield record(**pending.pop(0))
        try:
            image, device = job.result()
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            yield record(phase="error", detail=f"Invalid Cycles scene. {exc}")
            return
        except (CyclesUnavailable, InterruptedError) as exc:
            yield record(phase="error", detail=str(exc))
            return
        yield record(phase="image", device=device, size=len(image))
        yield image
    finally:
        if not job.done():
            job.cancel()
        await asyncio.shield(asyncio.gather(job, return_exceptions=True))
