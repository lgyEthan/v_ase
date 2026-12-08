"""Pack an editable v_ase scene for offline batch rendering."""

import argparse
import base64
import hashlib
import json
from pathlib import Path
import tempfile
import sys
import zipfile

from .render_batch import frame_numbers, render_environment


def pack(args):
    from playwright.sync_api import sync_playwright
    from .cycles_render import scene_xml
    from .viewer import find_free_port, view

    if args.output.exists():
        raise FileExistsError(args.output)
    metadata = dict(schema=1, width=args.width, height=args.height, fps=args.fps, frames=[])
    if not (0 < args.width <= 8192 and 0 < args.height <= 8192 and
            args.width * args.height <= 16777216 and 0 < args.fps <= 240):
        raise ValueError("Use 1–8192 pixels per side, at most 16,777,216 pixels and 0 < fps ≤ 240.")
    with tempfile.TemporaryDirectory(dir=args.output.parent) as temp:
        packed = Path(temp) / 'job.zip'
        editor = view(str(args.project.resolve()), notebook=True, open_browser=False, block=False,
                      port=find_free_port(), close_on_disconnect=False)
        try:
            with sync_playwright() as pw, zipfile.ZipFile(packed, 'w', zipfile.ZIP_DEFLATED) as out:
                mesh_files = set()

                def store_mesh(data):
                    name = 'mesh-' + hashlib.sha256(data).hexdigest() + '.xml'
                    if name not in mesh_files:
                        out.writestr(name, data)
                        mesh_files.add(name)
                    return name

                flags = ['--num-raster-threads=1', '--renderer-process-limit=2', '--enable-gpu']
                if sys.platform == 'darwin':
                    flags.extend(['--use-angle=metal', '--disable-software-rasterizer'])
                browser = pw.chromium.launch(env=render_environment(1), args=flags)
                page = browser.new_page(viewport={'width': 1450, 'height': 900})
                page.set_default_timeout(120000)
                page.goto(editor.url)
                page.wait_for_function("() => window.__ASE_APP__?.collaborationReady && window.__ASE_APP__.state.atoms")
                count, current = page.evaluate("""() => {
                    const a=window.__ASE_APP__;
                    a.renderer.pathTracingEnabled=false;
                    a.renderer.cancelPathTracePreview();
                    return [a.loadedFrameCount(), a.api.currentFrameIndex()];
                }""")
                numbers = [current] if args.frames == 'current' else frame_numbers(args.frames, range(count))
                for i in numbers:
                    print(f"Packing frame {i} of {count} (zero-based)", flush=True)
                    data = json.loads(page.evaluate("""async params => {
                        const a=window.__ASE_APP__;
                        if (a.api.currentFrameIndex() !== params.index) await a.loadFrame(params.index);
                        if (a.api.currentFrameIndex() !== params.index) throw new Error('Frame load failed');
                        a.renderer.renderNow();
                        return JSON.stringify(await a.captureServerFrame(params));
                    }""", dict(index=i, width=args.width, height=args.height, graphs=not args.no_graphs,
                               transparent=args.transparent)))
                    scene = data.pop('scene')
                    out.writestr(f'frame-{i:06}.xml', scene_xml(scene, store_mesh=store_mesh))
                    out.writestr(f'layer-{i:06}.png', base64.b64decode(data.pop('guides').split(',', 1)[1], validate=True))
                    metadata['frames'].append(dict(index=i, **data))
                browser.close()
                out.writestr('job.json', json.dumps(metadata, indent=2, allow_nan=False))
                out.write(Path(__file__).with_name('render_batch.py'), 'render.py')
                for file in ('render_gpu.cu', 'render_spheres.py', 'render.slurm', 'render.pbs'):
                    out.write(Path(__file__).with_name(file), file)
        finally:
            editor.close()
        packed.rename(args.output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--frames', default='current', help='current, all, 3, or 0:24:2 (zero-based, stop exclusive)')
    parser.add_argument('--width', type=int, default=1920)
    parser.add_argument('--height', type=int, default=1080)
    parser.add_argument('--fps', type=float, default=24)
    parser.add_argument('--no-graphs', action='store_true')
    parser.add_argument('--transparent', action='store_true')
    pack(parser.parse_args())


if __name__ == '__main__':
    main()
