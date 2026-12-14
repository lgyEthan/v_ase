"""Render a packed v_ase job on a compute node using standalone Cycles and Pillow."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent


def cpu_budget(requested=None):
    """Bound a render to its process affinity, job allocation and configured ceiling."""
    count = getattr(os, 'process_cpu_count', os.cpu_count)() or 1
    if hasattr(os, 'sched_getaffinity'):
        try:
            count = min(count, len(os.sched_getaffinity(0)))
        except OSError:
            pass
    for key in ('SLURM_CPUS_PER_TASK', 'PBS_NCPUS'):
        if key in os.environ:
            value = os.environ[key]
            count = min(count, int(value) if value.isdecimal() else 1)
    if os.environ.get('SLURM_JOB_ID') and not os.environ.get('SLURM_CPUS_PER_TASK'):
        count = 1
    if os.environ.get('PBS_JOBID') and not os.environ.get('PBS_NCPUS'):
        value = os.environ.get('NCPUS', '')
        count = min(count, int(value) if value.isdecimal() else 1)
    try:
        quota, period = Path('/sys/fs/cgroup/cpu.max').read_text().split()
        if quota.isdecimal():
            count = min(count, int(quota) // int(period))
    except (OSError, ValueError, ZeroDivisionError):
        pass
    if requested is None:
        requested = min(4, max(1, count // 2))
    ceiling = os.environ.get('V_ASE_RENDER_THREADS')
    if ceiling is not None:
        count = min(count, int(ceiling) if ceiling.isdecimal() else 1)
    return max(1, min(requested, count))


def render_environment(threads):
    env = os.environ.copy()
    for key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS',
                'VECLIB_MAXIMUM_THREADS', 'NUMEXPR_NUM_THREADS', 'OIIO_THREADS'):
        env[key] = '1'
    env['OMP_THREAD_LIMIT'] = str(threads)
    return env


def frame_numbers(spec, available):
    if spec == 'first' and available:
        return [next(iter(available))]
    if spec == 'all':
        return list(available)
    if not re.fullmatch(r'\d+(?::\d+(?::[1-9]\d*)?)?', spec):
        raise ValueError('Expected first, all, a zero-based frame number, or start:stop[:step].')
    args = list(map(int, spec.split(':')))
    numbers = args if len(args) == 1 else range(*args)
    if not numbers or len(numbers) > len(available) or any(i not in available for i in numbers):
        raise ValueError('The requested frame range is empty or contains unavailable frames.')
    return list(numbers)


def render_frame(args, job, entry, target, engine):
    from PIL import Image

    i = entry['index']
    if args.engine == 'spheres':
        from render_spheres import render_spheres
        raw_image = render_spheres(engine, ROOT / f'frame-{i:06}.xml', job['width'], job['height'], args.samples)
    else:
        raw_image = cycles_image(args, job, engine, i, target)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        raw = Path(tmp) / 'composed.png'
        size = (job['width'], job['height'])
        image = Image.new('RGBA', size, entry['background'] or (0, 0, 0, 0))
        with raw_image as result:
            if result.size != size:
                raise ValueError('Cycles returned an unexpected image size.')
            image.alpha_composite(result.convert('RGBA'), (entry['offsetX'], size[1]-entry['offsetY']-result.height))
        with Image.open(ROOT / f'layer-{i:06}.png') as layer:
            if layer.size != size:
                raise ValueError('The v_ase overlay does not match the output resolution.')
            image.alpha_composite(layer.convert('RGBA'))
        image.save(raw)
        raw.replace(target)


def cycles_display_rgba(image):
    """Convert the standalone engine's linear RGB samples to display sRGB once.

    The bundled binary writes linear bytes even when the PNG contains an
    sRGB tag. Alpha represents coverage and must remain linear.
    """
    def encode(byte):
        x = byte / 255
        return round(255 * (12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055))

    rgb = [encode(i) for i in range(256)]
    return image.convert('RGBA').point(rgb * 3 + list(range(256)))


def cycles_image(args, job, engine, i, target):
    from PIL import Image

    xml = (ROOT / f'frame-{i:06}.xml').read_bytes()
    xml = xml.replace(b'max_bounce="8"', f'max_bounce="{args.bounces}"'.encode())
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        raw = Path(tmp) / 'raw.png'
        # Cycles resolves included meshes relative to the scene XML.
        with tempfile.NamedTemporaryFile(suffix='.xml', dir=ROOT, delete=False) as f:
            f.write(xml)
        try:
            subprocess.run([engine, '--background', '--device', args.device, '--threads', str(args.threads),
                            '--width', str(job['width']), '--height', str(job['height']),
                            '--samples', str(args.samples), '--output', str(raw), f.name], cwd=ROOT, check=True, env=render_environment(args.threads))
        finally:
            Path(f.name).unlink(missing_ok=True)
        with Image.open(raw) as image:
            return cycles_display_rgba(image)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--engine', choices=['cycles','spheres'], default='cycles')
    parser.add_argument('--cycles', default=os.environ.get('CYCLES', 'cycles'))
    parser.add_argument('--device', type=str.upper, choices=['CPU','CUDA','OPTIX','HIP','METAL','ONEAPI'], default='CPU')
    parser.add_argument('--threads', type=int, default=None, help='CPU threads per frame, bounded by the job allocation')
    parser.add_argument('--samples', type=int, default=64)
    parser.add_argument('--bounces', type=int, default=8)
    parser.add_argument('--frames', default='all', help='first, all, a frame number, or start:stop[:step]')
    parser.add_argument('--out', type=Path, default=Path('frames'))
    parser.add_argument('--webp', type=Path, help='Assemble selected PNG frames into a lossless animation')
    parser.add_argument('--assemble-only', action='store_true')
    parser.add_argument('--fps', type=float)
    args = parser.parse_args()
    job = json.loads((ROOT / 'job.json').read_text())
    if job['schema'] != 1:
        parser.error('Unsupported job format.')
    fps = job['fps'] if args.fps is None else args.fps
    if (args.threads is not None and args.threads < 1) or args.samples < 1 or not 0 <= args.bounces <= 1024 or not 0 < fps <= 240:
        parser.error('Use positive thread/sample counts, 0–1024 bounces and 0 < fps ≤ 240.')
    args.threads = cpu_budget(args.threads)
    print(f'CPU thread budget: {args.threads}, one frame at a time', flush=True)
    frames = {item['index']:item for item in job['frames']}
    indices = frame_numbers(args.frames, frames)
    args.out = args.out.resolve()
    args.out.mkdir(exist_ok=True, parents=True)
    files = [args.out / f'frame-{i:06}.png' for i in indices]
    if not args.assemble_only and args.engine == 'spheres':
        environment = render_environment(args.threads)
        os.environ.update(environment)
        from render_spheres import build_kernel
        with tempfile.TemporaryDirectory() as directory:
            kernel = build_kernel(args.device, directory, environment)
            for n, (i, target) in enumerate(zip(indices, files), 1):
                print(f'[{n}/{len(files)}] {args.device} frame {i}', flush=True)
                render_frame(args, job, frames[i], target, kernel)
    elif not args.assemble_only:
        engine = shutil.which(args.cycles)
        if not engine:
            parser.error('Set CYCLES to a standalone Cycles executable or pass --cycles PATH.')
        engine = str(Path(engine).resolve())
        devices = subprocess.check_output([engine, '--list-devices'], text=True, env=render_environment(args.threads))
        if not any(line.strip().split()[:1] == [args.device] and 'driver outdated' not in line.lower()
                   for line in devices.splitlines()):
            parser.error(f'{args.device} unavailable on this node. Detected devices:\n{devices}')
        for n, (i, target) in enumerate(zip(indices, files), 1):
            print(f'[{n}/{len(files)}] {args.device} frame {i}', flush=True)
            render_frame(args, job, frames[i], target, engine)
    elif not args.webp:
        parser.error('--assemble-only requires --webp')
    if args.webp:
        from PIL import Image

        def images():
            for path in files:
                with Image.open(path) as image:
                    yield image.convert('RGBA')

        stream = images()
        next(stream).save(args.webp, format='WEBP', save_all=True, append_images=stream, lossless=True,
                          duration=[round(1000*(i+1)/fps)-round(1000*i/fps) for i in range(len(files))], loop=0)


if __name__ == '__main__':
    main()
